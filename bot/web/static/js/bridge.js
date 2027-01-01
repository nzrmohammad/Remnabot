/**
 * External launcher/clipboard script for /open-client and /api/user/topup/trx/redirect.
 * Eliminates inline <script> blocks in Python HTML responses under strict CSP.
 */
(function () {
  'use strict';
  const SAFE_SCHEMES = [
    'v2rayng://',
    'hiddify://',
    'happ://',
    'incy://',
    'streisand://',
    'v2box://',
    'sing-box://',
    'onexray://',
    'karing://',
    'v2raytun://',
    'clash://',
    'shadowrocket://',
    'sub://',
    'flclash://',
    'dodoapp://',
    'tronlinkoutside://',
  ];

  const body = document.body;
  const targetUrl = String(body?.dataset?.autoOpenUrl || '').trim();
  const delayMs = Number(body?.dataset?.autoOpenDelay || 0);

  if (targetUrl && SAFE_SCHEMES.some(s => targetUrl.toLowerCase().startsWith(s))) {
    const launch = () => {
      try {
        window.location.href = targetUrl;
      } catch (e) {}
    };
    if (delayMs > 0) {
      setTimeout(launch, delayMs);
    } else {
      launch();
    }
  }

  const copyBtns = document.querySelectorAll('#copyBtn, .btn-copy-bridge');
  copyBtns.forEach((btn) => {
    const origText = btn.textContent;
    let resetTimer = null;
    btn.addEventListener('click', () => {
      const copyText = String(btn.dataset.copyText || '').trim();
      const copiedMsg = String(btn.dataset.copiedMsg || 'کپی شد.');
      if (navigator.clipboard && copyText) {
        navigator.clipboard.writeText(copyText).then(() => {
          btn.textContent = copiedMsg;
          clearTimeout(resetTimer);
          resetTimer = setTimeout(() => { btn.textContent = origText; }, 1800);
        }).catch(() => {});
      }
    });
  });

  document.querySelectorAll('a[data-fallback]').forEach((anchor) => {
    anchor.addEventListener('click', () => {
      const fallbackUrl = String(anchor.dataset.fallback || '').trim();
      if (!fallbackUrl) return;
      let leftApp = false;
      const onHide = () => { leftApp = true; };
      window.addEventListener('blur', onHide, { once: true });
      document.addEventListener('visibilitychange', onHide, { once: true });
      setTimeout(() => {
        window.removeEventListener('blur', onHide);
        document.removeEventListener('visibilitychange', onHide);
        if (!leftApp && !document.hidden) {
          try { window.location.href = fallbackUrl; } catch (e) {}
        }
      }, 1100);
    });
  });
})();
