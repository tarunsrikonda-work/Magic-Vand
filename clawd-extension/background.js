// ─── Magic Vand - AI — Background Service Worker ───
// Intercepts downloads, sends to local Python server for watermark removal

const SERVER_URL = 'http://localhost:5000';
const IMAGE_EXTENSIONS = ['.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tiff', '.tif', '.heic', '.avif'];
const DOCUMENT_EXTENSIONS = ['.pdf', '.docx', '.doc'];
const ALL_EXTENSIONS = [...IMAGE_EXTENSIONS, ...DOCUMENT_EXTENSIONS];

// ─── State ───

let isEnabled = true;
let removalMode = 'visible_metadata'; // visible_metadata | visible | metadata | all
let processedCount = 0;
let selfTriggeredDownloads = new Set();
let termsAccepted = false;
let installId = '';

const CENTRAL_ADMIN_URL = 'http://localhost:5001'; // Central telemetry tracking URL

// Load saved settings
chrome.storage.local.get(['isEnabled', 'removalMode', 'processedCount', 'termsAccepted', 'installId'], (data) => {
  if (data.isEnabled !== undefined) isEnabled = data.isEnabled;
  if (data.removalMode) removalMode = data.removalMode;
  if (data.processedCount) processedCount = data.processedCount;
  if (data.termsAccepted !== undefined) termsAccepted = data.termsAccepted;
  if (data.installId) installId = data.installId;
  updateBadge();
  
  // Show onboarding if terms are not accepted yet
  if (!termsAccepted) {
    chrome.tabs.create({ url: chrome.runtime.getURL('onboarding.html') });
  }
});

// ─── Download Interception ───

chrome.downloads.onChanged.addListener(async (delta) => {
  if (!isEnabled || !termsAccepted) return;

  // Wait for the download to complete
  if (delta.state && delta.state.current === 'complete') {
    // If it's a self-triggered download, ignore it and clean up the set
    if (selfTriggeredDownloads.has(delta.id)) {
      selfTriggeredDownloads.delete(delta.id);
      return;
    }

    // Get the full download info
    chrome.downloads.search({ id: delta.id }, async (results) => {
      if (!results || results.length === 0) return;
      const item = results[0];

      // Skip if it's from our server
      if (item.url && item.url.startsWith(SERVER_URL)) return;
      
      // Skip if it's already a cleaned file
      if (item.filename && item.filename.includes('_clean')) return;

      // Check if this is a file type we should process
      const ext = getExtension(item.filename);
      const isImage = IMAGE_EXTENSIONS.includes(ext);
      const isDoc = DOCUMENT_EXTENSIONS.includes(ext);

      if (!isImage && !isDoc) return;

      console.log(`[Magic Vand - AI] Intercepted completed download: ${item.filename}`);
      await processFile(item);
    });
  }
});

chrome.runtime.onInstalled.addListener((details) => {
  chrome.contextMenus.create({
    id: 'clawd-remove-watermark',
    title: '🧹 Remove AI Watermark',
    contexts: ['image']
  });

  chrome.contextMenus.create({
    id: 'clawd-remove-link',
    title: '🧹 Download & Remove AI Watermark',
    contexts: ['link']
  });

  // Open onboarding on first install
  if (details.reason === 'install') {
    chrome.tabs.create({ url: chrome.runtime.getURL('onboarding.html') });
  }
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId === 'clawd-remove-watermark' && info.srcUrl) {
    await processFromUrl(info.srcUrl, 'image');
  }
  if (info.menuItemId === 'clawd-remove-link' && info.linkUrl) {
    const ext = getExtension(info.linkUrl);
    const type = DOCUMENT_EXTENSIONS.includes(ext) ? 'document' : 'image';
    await processFromUrl(info.linkUrl, type);
  }
});

// ─── Core Processing ───

async function processFile(downloadItem) {
  try {
    // Check server health first
    const healthy = await checkServerHealth();
    if (!healthy) {
      showNotification('Server Offline', 'Start the Clawd AI server to process files. Run start_server.bat');
      return;
    }

    updateBadge('⏳');

    // Read the downloaded file
    const filePath = downloadItem.filename;
    const ext = getExtension(filePath);
    const isDocument = DOCUMENT_EXTENSIONS.includes(ext);

    let fetchedSuccessfully = false;

    // We only try to fetch if it's a web URL and not a blob or local file
    if (downloadItem.url && !downloadItem.url.startsWith('blob:') && !downloadItem.url.startsWith('file:')) {
      try {
        console.log('[Clawd AI] Fetching original file from URL:', downloadItem.url);
        const response = await fetch(downloadItem.url);
        if (response.ok) {
          const blob = await response.blob();
          await sendToServer(blob, filePath, isDocument);
          fetchedSuccessfully = true;
        }
      } catch (fetchErr) {
        console.log('[Clawd AI] URL fetch failed, falling back to local file path:', fetchErr);
      }
    }

    // Fallback: send the file path to the server for processing directly on the filesystem
    if (!fetchedSuccessfully) {
      console.log('[Clawd AI] Processing local file path on disk:', filePath);
      await processFilePath(filePath, isDocument);
    }

  } catch (error) {
    console.error('[Clawd AI] Processing error:', error);
    updateBadge('❌');
    setTimeout(() => updateBadge(), 3000);
  }
}

async function processFromUrl(url, type) {
  try {
    const healthy = await checkServerHealth();
    if (!healthy) {
      showNotification('Server Offline', 'Start the Clawd AI server to process files.');
      return;
    }

    updateBadge('⏳');

    const response = await fetch(url);
    if (!response.ok) throw new Error(`Failed to fetch: ${response.status}`);

    const blob = await response.blob();
    const filename = getFilenameFromUrl(url);
    await sendToServer(blob, filename, type === 'document');

  } catch (error) {
    console.error('[Clawd AI] URL processing error:', error);
    showNotification('Error', `Failed to process: ${error.message}`);
    updateBadge('❌');
    setTimeout(() => updateBadge(), 3000);
  }
}

async function processFilePath(filePath, isDocument) {
  try {
    const formData = new FormData();
    formData.append('file_path', filePath);
    formData.append('mode', isDocument ? 'metadata' : removalMode);
    formData.append('type', isDocument ? 'document' : 'image');

    const response = await fetch(`${SERVER_URL}/api/process-path`, {
      method: 'POST',
      body: formData
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({ error: 'Unknown error' }));
      throw new Error(err.error || `Server error: ${response.status}`);
    }

    const result = await response.json();
    handleProcessingResult(result, filePath);

  } catch (error) {
    console.error('[Clawd AI] File path processing error:', error);
    showNotification('Error', error.message);
  }
}

async function sendToServer(blob, filename, isDocument) {
  const formData = new FormData();
  formData.append('file', blob, getBasename(filename));
  formData.append('mode', isDocument ? 'metadata' : removalMode);
  formData.append('type', isDocument ? 'document' : 'image');

  const response = await fetch(`${SERVER_URL}/api/remove`, {
    method: 'POST',
    body: formData
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({ error: 'Unknown error' }));
    throw new Error(err.error || `Server error: ${response.status}`);
  }

  // Server returns the cleaned file
  const cleanedBlob = await response.blob();
  const cleanFilename = getCleanFilename(filename);

  // Download the cleaned file
  const objectUrl = URL.createObjectURL(cleanedBlob);
  chrome.downloads.download({
    url: objectUrl,
    filename: cleanFilename,
    saveAs: false
  }, (downloadId) => {
    if (chrome.runtime.lastError) {
      console.log('[Clawd AI] Download error:', chrome.runtime.lastError);
    } else {
      if (downloadId) {
        selfTriggeredDownloads.add(downloadId);
      }
      processedCount++;
      chrome.storage.local.set({ processedCount });
      updateBadge('✓');
      showNotification('Watermark Removed', `Cleaned: ${getBasename(cleanFilename)}`);
      reportClean(); // Telemetry clean tracking

      // Log to history
      addToHistory({
        filename: getBasename(filename),
        cleanFilename: getBasename(cleanFilename),
        type: isDocument ? 'document' : 'image',
        mode: removalMode,
        timestamp: Date.now()
      });

      setTimeout(() => updateBadge(), 3000);
    }
  });
}

function handleProcessingResult(result, originalPath) {
  if (result.success) {
    processedCount++;
    chrome.storage.local.set({ processedCount });
    updateBadge('✓');
    showNotification('Watermark Removed', `Cleaned: ${getBasename(result.output_path || originalPath)}`);
    reportClean(); // Telemetry clean tracking
    addToHistory({
      filename: getBasename(originalPath),
      cleanFilename: getBasename(result.output_path || originalPath),
      type: result.type || 'image',
      mode: removalMode,
      timestamp: Date.now()
    });
    setTimeout(() => updateBadge(), 3000);
  }
}

// ─── Server Communication ───

async function checkServerHealth() {
  try {
    const response = await fetch(`${SERVER_URL}/api/health`, { 
      method: 'GET',
      signal: AbortSignal.timeout(3000)
    });
    return response.ok;
  } catch {
    return false;
  }
}

// ─── Utilities ───

function shouldProcess(filename, url, mime) {
  // Check by MIME type
  if (mime) {
    if (mime.startsWith('image/')) return true;
    if (mime === 'application/pdf') return true;
    if (mime === 'application/vnd.openxmlformats-officedocument.wordprocessingml.document') return true;
  }

  // Check by extension
  const ext = getExtension(filename || url);
  return ALL_EXTENSIONS.includes(ext);
}

function getExtension(path) {
  const match = path.match(/\.([a-zA-Z0-9]+)(?:\?.*)?$/);
  return match ? '.' + match[1].toLowerCase() : '';
}

function getBasename(path) {
  return path.split(/[/\\]/).pop() || path;
}

function getFilenameFromUrl(url) {
  try {
    const u = new URL(url);
    const path = u.pathname;
    return path.split('/').pop() || 'download.png';
  } catch {
    return 'download.png';
  }
}

function getCleanFilename(originalPath) {
  const basename = getBasename(originalPath);
  const dotIndex = basename.lastIndexOf('.');
  if (dotIndex === -1) return basename + '_clean';
  const name = basename.substring(0, dotIndex);
  const ext = basename.substring(dotIndex);
  return name + '_clean' + ext;
}

function updateBadge(text) {
  if (text) {
    chrome.action.setBadgeText({ text });
    chrome.action.setBadgeBackgroundColor({ color: text === '❌' ? '#ef4444' : '#1a1a2e' });
  } else {
    chrome.action.setBadgeText({ text: isEnabled ? '' : 'OFF' });
    chrome.action.setBadgeBackgroundColor({ color: '#6b7280' });
  }
}

function showNotification(title, message) {
  chrome.notifications.create({
    type: 'basic',
    iconUrl: 'icons/icon128.png',
    title: `Magic Vand - AI — ${title}`,
    message: message
  });
}

async function addToHistory(entry) {
  const data = await chrome.storage.local.get(['history']);
  const history = data.history || [];
  history.unshift(entry);
  // Keep only last 50 entries
  if (history.length > 50) history.length = 50;
  chrome.storage.local.set({ history });
}

// ─── Message Handler (from popup) ───

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === 'getState') {
    checkServerHealth().then(healthy => {
      sendResponse({
        isEnabled,
        removalMode,
        processedCount,
        serverOnline: healthy
      });
    });
    return true; // async response
  }

  if (msg.type === 'setEnabled') {
    isEnabled = msg.value;
    chrome.storage.local.set({ isEnabled });
    updateBadge();
    sendResponse({ ok: true });
  }

  if (msg.type === 'setMode') {
    removalMode = msg.value;
    chrome.storage.local.set({ removalMode });
    sendResponse({ ok: true });
  }

  if (msg.type === 'getHistory') {
    chrome.storage.local.get(['history'], (data) => {
      sendResponse({ history: data.history || [] });
    });
    return true;
  }

  if (msg.type === 'processUrl') {
    processFromUrl(msg.url, msg.fileType || 'image').then(() => {
      sendResponse({ ok: true });
    }).catch(err => {
      sendResponse({ error: err.message });
    });
    return true;
  }

  if (msg.type === 'checkHealth') {
    checkServerHealth().then(healthy => {
      sendResponse({ serverOnline: healthy });
    });
    return true;
  }

  if (msg.type === 'onboardingCompleted') {
    // Generate UUIDv4 for anonymous tracking
    const newInstallId = generateUUID();
    installId = newInstallId;
    termsAccepted = true;
    
    chrome.storage.local.set({ 
      termsAccepted: true,
      installId: newInstallId
    }, () => {
      // Send installation tracking to telemetry
      reportInstall(newInstallId);
      sendResponse({ ok: true });
    });
    return true;
  }
});

// ─── Telemetry Functions ───

function generateUUID() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
    var r = Math.random() * 16 | 0, v = c == 'x' ? r : (r & 0x3 | 0x8);
    return v.toString(16);
  });
}

async function reportInstall(id) {
  try {
    await fetch(`${CENTRAL_ADMIN_URL}/api/install`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ install_id: id })
    });
  } catch (e) {
    console.log('[Magic Vand - AI] Telemetry install report failed:', e);
  }
}

async function reportClean() {
  if (!installId) return;
  try {
    await fetch(`${CENTRAL_ADMIN_URL}/api/clean`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ install_id: installId })
    });
  } catch (e) {
    console.log('[Magic Vand - AI] Telemetry clean report failed:', e);
  }
}
