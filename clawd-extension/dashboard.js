// ─── Magic Vand - AI Dashboard Controller ───

const SERVER_URL = 'http://localhost:5000';

document.addEventListener('DOMContentLoaded', () => {
  // DOM Elements - Sidebar navigation
  const navManual = document.getElementById('navManual');
  const navHistory = document.getElementById('navHistory');
  const navInfo = document.getElementById('navInfo');
  
  const pageManualSection = document.getElementById('pageManualSection');
  const pageHistorySection = document.getElementById('pageHistorySection');
  const pageInfoSection = document.getElementById('pageInfoSection');

  const pageTitle = document.getElementById('pageTitle');
  const pageDescription = document.getElementById('pageDescription');

  // DOM Elements - Sidebar Server Status
  const serverDot = document.getElementById('serverDot');
  const serverText = document.getElementById('serverText');
  const serverDetails = document.getElementById('serverDetails');

  // DOM Elements - Workspace Panel
  const dropzone = document.getElementById('dropzone');
  const fileInput = document.getElementById('fileInput');
  const processingLoader = document.getElementById('processingLoader');
  const previewContainer = document.getElementById('previewContainer');
  
  const previewImgBox = document.getElementById('previewImgBox');
  const previewDocBox = document.getElementById('previewDocBox');
  const cleanedImage = document.getElementById('cleanedImage');
  const cleanedDocName = document.getElementById('cleanedDocName');
  const cleanedDocMeta = document.getElementById('cleanedDocMeta');
  
  const btnReset = document.getElementById('btnReset');
  const btnDownload = document.getElementById('btnDownload');
  
  const statOrigSize = document.getElementById('statOrigSize');
  const statOps = document.getElementById('statOps');

  // DOM Elements - History Table
  const historyTableBody = document.getElementById('historyTableBody');
  const btnClearHistory = document.getElementById('btnClearHistory');

  // DOM Elements - Diagnostic Info
  const diagServer = document.getElementById('diagServer');
  const diagVisible = document.getElementById('diagVisible');
  const diagMetadata = document.getElementById('diagMetadata');
  const diagInvisible = document.getElementById('diagInvisible');

  // State
  let currentFile = null;
  let cleanedBlob = null;
  let cleanedFileName = '';

  // ─── Navigation Logic ───

  function setPage(activeNav, sectionToShow, title, description) {
    [navManual, navHistory, navInfo].forEach(btn => btn.classList.remove('active'));
    [pageManualSection, pageHistorySection, pageInfoSection].forEach(section => section.classList.add('hidden'));

    activeNav.classList.add('active');
    sectionToShow.classList.remove('hidden');
    pageTitle.textContent = title;
    pageDescription.textContent = description;

    if (sectionToShow === pageHistorySection) {
      loadHistory();
    }
  }

  navManual.addEventListener('click', () => {
    setPage(navManual, pageManualSection, 'Manual Cleaner', 'Drag & drop or upload any image/document to remove AI watermarks instantly.');
  });

  navHistory.addEventListener('click', () => {
    setPage(navHistory, pageHistorySection, 'Processing History', 'Detailed list of files cleaned during this session.');
  });

  navInfo.addEventListener('click', () => {
    setPage(navInfo, pageInfoSection, 'Diagnostics & Information', 'Verify server integrity, model availability, and view engine specs.');
  });

  // ─── Server Health check & Diagnostic Diagnostics ───

  async function checkDiagnostics() {
    try {
      const response = await fetch(`${SERVER_URL}/api/health`);
      if (response.ok) {
        const health = await response.json();
        setServerOnline(true, health);
      } else {
        setServerOnline(false);
      }
    } catch {
      setServerOnline(false);
    }
  }

  function setServerOnline(online, health = null) {
    if (online) {
      serverDot.className = 'status-dot online';
      serverText.textContent = 'Server Connected';
      serverText.style.color = 'var(--success)';
      
      if (health && health.capabilities) {
        const caps = health.capabilities;
        serverDetails.textContent = caps.invisible ? `Localhost:5000 (GPU Enabled)` : `Localhost:5000`;
        
        // Diags page
        diagServer.textContent = 'Online';
        diagServer.className = 'diag-val success';
        
        diagVisible.textContent = caps.visible ? 'Available' : 'Not Installed';
        diagVisible.className = caps.visible ? 'diag-val success' : 'diag-val';
        
        diagMetadata.textContent = caps.metadata ? 'Available' : 'Not Installed';
        diagMetadata.className = caps.metadata ? 'diag-val success' : 'diag-val';
        
        diagInvisible.textContent = caps.invisible ? `Available (${caps.gpu || 'GPU'})` : 'Not Available (No CUDA)';
        diagInvisible.className = caps.invisible ? 'diag-val success' : 'diag-val';
      }
    } else {
      serverDot.className = 'status-dot offline';
      serverText.textContent = 'Server Offline';
      serverText.style.color = 'var(--danger)';
      serverDetails.textContent = 'Offline (Run start_server.bat)';
      
      // Diags page
      diagServer.textContent = 'Offline';
      diagServer.className = 'diag-val';
      
      diagVisible.textContent = 'Offline';
      diagVisible.className = 'diag-val';
      
      diagMetadata.textContent = 'Offline';
      diagMetadata.className = 'diag-val';
      
      diagInvisible.textContent = 'Offline';
      diagInvisible.className = 'diag-val';
    }
  }

  // Poll server status
  checkDiagnostics();
  setInterval(checkDiagnostics, 5000);

  // ─── Drag & Drop Workspace Handlers ───

  ['dragenter', 'dragover'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.classList.add('dragover');
    }, false);
  });

  ['dragleave', 'drop'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.classList.remove('dragover');
    }, false);
  });

  dropzone.addEventListener('drop', (e) => {
    const dt = e.dataTransfer;
    const files = dt.files;
    if (files.length > 0) {
      handleSelectedFile(files[0]);
    }
  });

  fileInput.addEventListener('change', (e) => {
    if (fileInput.files.length > 0) {
      handleSelectedFile(fileInput.files[0]);
    }
  });

  function handleSelectedFile(file) {
    currentFile = file;
    processFileLive(file);
  }

  // ─── Live Processing ───

  async function processFileLive(file) {
    const healthy = await checkServerHealth();
    if (!healthy) {
      alert('Error: Local Python server is offline! Please start it by double-clicking start_server.bat in your Extension directory.');
      return;
    }

    // Toggle panels
    dropzone.classList.add('hidden');
    processingLoader.classList.remove('hidden');

    const mode = document.querySelector('input[name="dashMode"]:checked').value;
    
    // File specifications
    const ext = '.' + file.name.split('.').pop().toLowerCase();
    const isDoc = ['.pdf', '.docx', '.doc'].includes(ext);

    // Build form data
    const formData = new FormData();
    formData.append('file', file, file.name);
    formData.append('mode', isDoc ? 'metadata' : mode);
    formData.append('type', isDoc ? 'document' : 'image');

    try {
      const response = await fetch(`${SERVER_URL}/api/remove`, {
        method: 'POST',
        body: formData
      });

      if (!response.ok) {
        const err = await response.json().catch(() => ({ error: 'Error processing file on local server' }));
        throw new Error(err.error || 'Server error');
      }

      cleanedBlob = await response.blob();
      cleanedFileName = getCleanFilename(file.name);
      
      // Load results in preview panel
      statOrigSize.textContent = formatBytes(file.size);
      statOps.textContent = isDoc ? 'Strips AI signature metadata' : `Watermark removal (${mode})`;

      if (isDoc) {
        previewImgBox.classList.add('hidden');
        previewDocBox.classList.remove('hidden');
        cleanedDocName.textContent = cleanedFileName;
        cleanedDocMeta.textContent = `Clean file successfully generated (${formatBytes(cleanedBlob.size)}). Metadata entries cleaned.`;
      } else {
        previewDocBox.classList.add('hidden');
        previewImgBox.classList.remove('hidden');
        
        const previewUrl = URL.createObjectURL(cleanedBlob);
        cleanedImage.src = previewUrl;
      }

      // Log success to history
      logToLocalHistory({
        filename: file.name,
        cleanFilename: cleanedFileName,
        type: isDoc ? 'document' : 'image',
        mode: mode,
        timestamp: Date.now()
      });

      // Show preview panel
      processingLoader.classList.add('hidden');
      previewContainer.classList.remove('hidden');

    } catch (err) {
      console.error(err);
      alert(`Watermark removal failed: ${err.message}`);
      resetWorkspace();
    }
  }

  // ─── Reset / Download Actions ───

  function resetWorkspace() {
    currentFile = null;
    cleanedBlob = null;
    cleanedFileName = '';
    
    previewContainer.classList.add('hidden');
    processingLoader.classList.add('hidden');
    dropzone.classList.remove('hidden');
    fileInput.value = '';
  }

  btnReset.addEventListener('click', resetWorkspace);

  btnDownload.addEventListener('click', () => {
    if (!cleanedBlob || !cleanedFileName) return;

    const url = URL.createObjectURL(cleanedBlob);
    const a = document.createElement('a');
    a.href = url;
    a.download = cleanedFileName;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  });

  // ─── Local History ───

  function logToLocalHistory(entry) {
    // Add to background history list using Chrome extension storage
    chrome.storage.local.get(['history', 'processedCount'], (data) => {
      const history = data.history || [];
      history.unshift(entry);
      if (history.length > 50) history.length = 50;

      const newCount = (data.processedCount || 0) + 1;
      
      chrome.storage.local.set({ 
        history: history,
        processedCount: newCount 
      });
    });
  }

  function loadHistory() {
    chrome.storage.local.get(['history'], (data) => {
      const history = data.history || [];
      renderHistoryTable(history);
    });
  }

  function renderHistoryTable(history) {
    if (history.length === 0) {
      historyTableBody.innerHTML = `
        <tr>
          <td colspan="6" style="text-align: center; color: var(--text-muted); padding: 40px;">
            No files have been processed in this session.
          </td>
        </tr>
      `;
      return;
    }

    historyTableBody.innerHTML = history.map(item => {
      const icon = item.type === 'document' ? '📄' : '🖼️';
      const formattedDate = new Date(item.timestamp).toLocaleString();
      return `
        <tr>
          <td>${icon} ${item.type}</td>
          <td style="font-weight: 500;">${escapeHtml(item.filename)}</td>
          <td style="color: var(--accent); font-weight: 500;">${escapeHtml(item.cleanFilename)}</td>
          <td><code>${item.mode || 'standard'}</code></td>
          <td style="color: var(--text-muted);">${formattedDate}</td>
          <td><span class="status-badge">Cleaned</span></td>
        </tr>
      `;
    }).join('');
  }

  btnClearHistory.addEventListener('click', () => {
    if (confirm('Are you sure you want to clear your processing history?')) {
      chrome.storage.local.set({ history: [] }, () => {
        loadHistory();
      });
    }
  });

  // ─── Helper Functions ───

  async function checkServerHealth() {
    try {
      const response = await fetch(`${SERVER_URL}/api/health`);
      return response.ok;
    } catch {
      return false;
    }
  }

  function getCleanFilename(originalName) {
    const dotIndex = originalName.lastIndexOf('.');
    if (dotIndex === -1) return originalName + '_clean';
    const name = originalName.substring(0, dotIndex);
    const ext = originalName.substring(dotIndex);
    return name + '_clean' + ext;
  }

  function formatBytes(bytes, decimals = 2) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const dm = decimals < 0 ? 0 : decimals;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
  }

  function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }
});
