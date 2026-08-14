// ─── Clawd AI — Popup Controller ───

document.addEventListener('DOMContentLoaded', () => {
  const enableToggle = document.getElementById('enableToggle');
  const statusDot = document.getElementById('statusDot');
  const statusText = document.getElementById('statusText');
  const processedCount = document.getElementById('processedCount');
  const sessionCount = document.getElementById('sessionCount');
  const historyList = document.getElementById('historyList');
  const modeBtns = document.querySelectorAll('.mode-btn');
  const btnOpenDashboard = document.getElementById('btnOpenDashboard');

  let sessionProcessed = 0;

  // ─── Open Dashboard ───
  btnOpenDashboard.addEventListener('click', () => {
    chrome.tabs.create({ url: chrome.runtime.getURL('dashboard.html') });
  });

  // ─── Load State ───
  
  function loadState() {
    chrome.runtime.sendMessage({ type: 'getState' }, (state) => {
      if (chrome.runtime.lastError || !state) {
        setServerStatus(false);
        return;
      }

      enableToggle.checked = state.isEnabled;
      processedCount.textContent = state.processedCount || 0;
      setServerStatus(state.serverOnline);
      setActiveMode(state.removalMode);
    });

    loadHistory();
  }

  // ─── Server Status ───

  function setServerStatus(online) {
    statusDot.className = 'status-dot ' + (online ? 'online' : 'offline');
    statusText.textContent = online ? 'Connected' : 'Offline';
    statusText.style.color = online ? 'var(--success)' : 'var(--danger)';
  }

  // Refresh server status every 5 seconds
  setInterval(() => {
    chrome.runtime.sendMessage({ type: 'checkHealth' }, (response) => {
      if (chrome.runtime.lastError) return;
      setServerStatus(response?.serverOnline || false);
    });
  }, 5000);

  // ─── Toggle ───

  enableToggle.addEventListener('change', () => {
    chrome.runtime.sendMessage({ type: 'setEnabled', value: enableToggle.checked });
  });

  // ─── Mode Selection ───

  modeBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      const mode = btn.dataset.mode;
      setActiveMode(mode);
      chrome.runtime.sendMessage({ type: 'setMode', value: mode });
    });
  });

  function setActiveMode(mode) {
    modeBtns.forEach(b => {
      b.classList.toggle('active', b.dataset.mode === mode);
    });
  }

  // ─── History ───

  function loadHistory() {
    chrome.runtime.sendMessage({ type: 'getHistory' }, (response) => {
      if (chrome.runtime.lastError || !response) return;
      renderHistory(response.history || []);
    });
  }

  function renderHistory(history) {
    if (history.length === 0) {
      historyList.innerHTML = `
        <div class="history-empty">
          <span class="history-empty-icon">📭</span>
          <span>No files processed yet</span>
        </div>
      `;
      return;
    }

    historyList.innerHTML = history.slice(0, 10).map(item => {
      const icon = item.type === 'document' ? '📄' : '🖼';
      const timeAgo = formatTimeAgo(item.timestamp);
      return `
        <div class="history-item">
          <span class="history-icon">${icon}</span>
          <div class="history-info">
            <div class="history-filename">${escapeHtml(item.filename)}</div>
            <div class="history-meta">${timeAgo} · ${item.mode || 'standard'}</div>
          </div>
          <span class="history-badge">Cleaned</span>
        </div>
      `;
    }).join('');
  }

  function formatTimeAgo(timestamp) {
    const diff = Date.now() - timestamp;
    const seconds = Math.floor(diff / 1000);
    const minutes = Math.floor(seconds / 60);
    const hours = Math.floor(minutes / 60);

    if (seconds < 60) return 'Just now';
    if (minutes < 60) return `${minutes}m ago`;
    if (hours < 24) return `${hours}h ago`;
    return new Date(timestamp).toLocaleDateString();
  }

  function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  // ─── Init ───
  
  loadState();

  // Refresh history every 3 seconds (in case background processes files)
  setInterval(loadHistory, 3000);
});
