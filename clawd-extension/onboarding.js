// ─── Magic Vand - AI Onboarding Script ───

const SERVER_URL = 'http://localhost:5000';

document.addEventListener('DOMContentLoaded', () => {
  const consentCheck = document.getElementById('consentCheck');
  const btnNext = document.getElementById('btnNext');
  const btnBack = document.getElementById('btnBack');
  const btnFinish = document.getElementById('btnFinish');

  const step1Indicator = document.getElementById('step1-indicator');
  const step2Indicator = document.getElementById('step2-indicator');
  const step1Content = document.getElementById('step1-content');
  const step2Content = document.getElementById('step2-content');

  const connLoader = document.getElementById('connLoader');
  const connBadge = document.getElementById('connBadge');
  const connDetail = document.getElementById('connDetail');
  const connInstructions = document.getElementById('connInstructions');

  let connectionPollInterval = null;
  let isConnected = false;

  // ─── Step 1: Consent ───
  consentCheck.addEventListener('change', () => {
    btnNext.disabled = !consentCheck.checked;
  });

  btnNext.addEventListener('click', () => {
    // Transition to Step 2
    step1Content.classList.add('hidden');
    step2Content.classList.remove('hidden');
    step1Indicator.classList.remove('active');
    step2Indicator.classList.add('active');

    // Start checking server connection
    startServerCheck();
  });

  // ─── Step 2: Server Verification ───
  btnBack.addEventListener('click', () => {
    // Stop check
    clearInterval(connectionPollInterval);
    
    // Transition back to Step 1
    step2Content.classList.add('hidden');
    step1Content.classList.remove('hidden');
    step2Indicator.classList.remove('active');
    step1Indicator.classList.add('active');
  });

  btnFinish.addEventListener('click', () => {
    if (!isConnected) return;

    // Save terms accepted in extension local storage
    chrome.storage.local.set({ termsAccepted: true }, () => {
      // Notify background to report installation metrics
      chrome.runtime.sendMessage({ type: 'onboardingCompleted' }, () => {
        // Close setup tab
        window.close();
        // Fallback in case window.close() is blocked
        alert('Magic Vand - AI is now fully activated! You can close this tab.');
      });
    });
  });

  function startServerCheck() {
    checkServerConnection();
    connectionPollInterval = setInterval(checkServerConnection, 3000);
  }

  async function checkServerConnection() {
    try {
      const response = await fetch(`${SERVER_URL}/api/health`, {
        method: 'GET',
        signal: AbortSignal.timeout(2000)
      });
      
      if (response.ok) {
        setServerStatus(true);
      } else {
        setServerStatus(false);
      }
    } catch (e) {
      setServerStatus(false);
    }
  }

  function setServerStatus(online) {
    isConnected = online;
    if (online) {
      connLoader.classList.add('hidden');
      connBadge.className = 'status-badge-big online';
      connBadge.textContent = 'Server Connected';
      connDetail.textContent = 'Verification successful! Local Python backend is active.';
      connDetail.style.color = 'var(--success)';
      connInstructions.classList.add('hidden');
      btnFinish.disabled = false;
    } else {
      connLoader.classList.remove('hidden');
      connBadge.className = 'status-badge-big offline';
      connBadge.textContent = 'Server Offline';
      connDetail.textContent = 'Waiting for connection to http://localhost:5000...';
      connDetail.style.color = 'var(--danger)';
      connInstructions.classList.remove('hidden');
      btnFinish.disabled = true;
    }
  }
});
