// ─── Magic Vand - AI — Content Script ───
// Runs on AI platforms to add watermark removal capabilities

(function() {
  'use strict';

  const CLAWD_CLASS = 'clawd-ai-overlay';

  // Observe DOM changes to catch dynamically loaded images
  const observer = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      for (const node of mutation.addedNodes) {
        if (node.nodeType !== 1) continue;
        
        // Check images in added nodes
        const images = node.tagName === 'IMG' 
          ? [node] 
          : node.querySelectorAll ? [...node.querySelectorAll('img')] : [];
        
        for (const img of images) {
          maybeAddOverlay(img);
        }

        // Check download links
        const links = node.tagName === 'A'
          ? [node]
          : node.querySelectorAll ? [...node.querySelectorAll('a[download], a[href$=".png"], a[href$=".jpg"], a[href$=".jpeg"], a[href$=".webp"], a[href$=".pdf"]')] : [];

        for (const link of links) {
          maybeInterceptLink(link);
        }
      }
    }
  });

  observer.observe(document.body, {
    childList: true,
    subtree: true
  });

  // Process existing images on page load
  document.querySelectorAll('img').forEach(maybeAddOverlay);

  function maybeAddOverlay(img) {
    // Skip tiny images (icons, avatars)
    if (img.naturalWidth > 0 && img.naturalWidth < 100) return;
    if (img.closest('.' + CLAWD_CLASS)) return;
    if (img.dataset.clawdProcessed) return;

    img.dataset.clawdProcessed = 'true';

    // Only add overlay to substantial images (likely AI-generated content)
    img.addEventListener('load', function() {
      if (this.naturalWidth < 200 || this.naturalHeight < 200) return;
      addOverlayButton(this);
    });

    // If already loaded
    if (img.complete && img.naturalWidth >= 200 && img.naturalHeight >= 200) {
      addOverlayButton(img);
    }
  }

  function addOverlayButton(img) {
    // Ensure parent is positioned
    const parent = img.parentElement;
    if (!parent) return;

    const existingOverlay = parent.querySelector('.' + CLAWD_CLASS);
    if (existingOverlay) return;

    const computedStyle = getComputedStyle(parent);
    if (computedStyle.position === 'static') {
      parent.style.position = 'relative';
    }

    const btn = document.createElement('button');
    btn.className = CLAWD_CLASS;
    btn.innerHTML = '🧹';
    btn.title = 'Remove AI Watermark (Magic Vand - AI)';
    
    Object.assign(btn.style, {
      position: 'absolute',
      top: '8px',
      right: '8px',
      width: '32px',
      height: '32px',
      borderRadius: '8px',
      border: 'none',
      background: 'rgba(26, 26, 46, 0.85)',
      color: '#fff',
      fontSize: '16px',
      cursor: 'pointer',
      zIndex: '10000',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      opacity: '0',
      transition: 'opacity 0.2s ease',
      backdropFilter: 'blur(8px)',
      boxShadow: '0 2px 8px rgba(0,0,0,0.3)'
    });

    parent.addEventListener('mouseenter', () => { btn.style.opacity = '1'; });
    parent.addEventListener('mouseleave', () => { btn.style.opacity = '0'; });

    btn.addEventListener('click', async (e) => {
      e.preventDefault();
      e.stopPropagation();

      btn.innerHTML = '⏳';
      btn.style.opacity = '1';

      const imgUrl = img.src || img.currentSrc;
      if (!imgUrl) {
        btn.innerHTML = '❌';
        return;
      }

      try {
        chrome.runtime.sendMessage({
          type: 'processUrl',
          url: imgUrl,
          fileType: 'image'
        }, (response) => {
          if (response && response.ok) {
            btn.innerHTML = '✓';
            btn.style.background = 'rgba(34, 197, 94, 0.85)';
          } else {
            btn.innerHTML = '❌';
            btn.title = response?.error || 'Failed to process';
          }
          setTimeout(() => {
            btn.innerHTML = '🧹';
            btn.style.background = 'rgba(26, 26, 46, 0.85)';
            btn.style.opacity = '0';
          }, 3000);
        });
      } catch (err) {
        btn.innerHTML = '❌';
        console.error('[Magic Vand - AI]', err);
      }
    });

    parent.appendChild(btn);
  }

  function maybeInterceptLink(link) {
    if (link.dataset.clawdProcessed) return;
    link.dataset.clawdProcessed = 'true';

    // Add a visual indicator that this link will be processed
    const href = link.href || '';
    const isImage = /\.(png|jpe?g|webp|bmp|tiff?|heic|avif)(\?|$)/i.test(href);
    const isDoc = /\.(pdf|docx?)(\?|$)/i.test(href);

    if (!isImage && !isDoc && !link.hasAttribute('download')) return;

    link.title = (link.title || '') + ' (Magic Vand - AI will clean this on download)';
  }
})();
