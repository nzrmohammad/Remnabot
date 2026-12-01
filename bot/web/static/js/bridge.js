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

  const copyBtn = document.getElementById('copyBtn');
  if (copyBtn) {
    copyBtn.addEventListener('click', () => {
      const copyText = String(copyBtn.dataset.copyText || '').trim();
      const copiedMsg = String(copyBtn.dataset.copiedMsg || 'کپی شد.');
      if (navigator.clipboard && copyText) {
        navigator.clipboard.writeText(copyText).then(() => alert(copiedMsg));
      }
    });
  }
})();
