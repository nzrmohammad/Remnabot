/**
 * Remnabot Centralized Icon System (Remix Icon Standard)
 * Single Source of Truth for frontend iconography, sizing scales, and cache busting.
 */
(function() {
  'use strict';

  const ICON_VERSION = 'ri4';
  const ICON_BASE_PATH = '/static/img/icons';
  const VALID_ICON_PACKS = new Set(['telegram', 'solar', 'lucide']);
  const SHARED_UNIVERSAL_ICONS = new Set([
    'bnb', 'doge', 'polygon', 'sol', 'ton', 'tron', 'xlm', 'xrp',
  ]);
  const ICON_ALIASES = {
    alert: 'warning',
    info: 'lightbulb',
    birthday: 'cake',
    play_btn: 'play-btn',
    cart: 'shop',
    image: 'photo',
    lightning: 'zap',
    plans: 'package',
    cross: 'close',
    award: 'trophy',
    antenna: 'signal',
    route: 'nodes',
    sparkles: 'star',
    credit_card: 'credit-card',
    lock_shield: 'lock-shield',
    pie_chart: 'pie-chart',
    medal_gold: 'medal-gold',
    medal_silver: 'medal-silver',
    medal_bronze: 'medal-bronze',
  };

  function normalizeIconName(name) {
    const clean = String(name || 'star').trim().toLowerCase().replace('.svg', '');
    return ICON_ALIASES[clean] || clean;
  }

  function getUserIconPack() {
    try {
      const p = String(localStorage.getItem('remna_user_icon_pack') || '').trim().toLowerCase();
      return VALID_ICON_PACKS.has(p) ? p : 'telegram';
    } catch (_) {
      return 'telegram';
    }
  }

  const _SOLID_CTA_SEL = '.btn-primary, .btn-danger, .btn-metamask, .btn-solana, .topup-method-tab.bg-blue-600, #startSpeedTestBtn, .bg-blue-600, .bg-emerald-600, .bg-indigo-600, .bg-pink-600, .bg-sky-600, .bg-rose-600, .bg-cyan-600, .bg-teal-600, .bg-red-600, .bg-purple-600, .bg-violet-600, [class*="from-blue-600"], [class*="from-indigo-600"], [class*="from-emerald-600"], [class*="from-teal-600"], [class*="from-cyan-600"], [class*="from-sky-600"], [class*="from-pink-600"], [class*="from-rose-600"], [class*="from-red-600"], [class*="from-purple-600"], [class*="from-violet-600"]';
  const _KEEP_SQUIRCLE_SEL = '.modal-close-btn, .admin-subtab-btn, #themeToggle, #openSupportBtn, #reloadBtn, [id^="shopCategoryBtn-"], [id^="repSub"], [id^="profileTabBtn-"], [id^="appShowcaseTab_"]';
  const _GLASS_CHROME_MONO_SEL = '#themeToggle, #openSupportBtn, #reloadBtn, #openAuditLogsHeaderBtn, #adminThemeToggle, .modal-close-btn, #navBottom .nav-icon-pill, #adminNavBottom .nav-icon-pill';

  function _needsGlassLineChrome(img) {
    if (!img || typeof img.closest !== 'function') return false;
    const isGlass = typeof document !== 'undefined' && document.documentElement?.getAttribute?.('data-surface') === 'glass';
    return Boolean(isGlass && img.closest(_GLASS_CHROME_MONO_SEL));
  }

  function _needsTelegramMonoGlyph(img) {
    if (!img || typeof img.closest !== 'function') return false;
    if (img.classList?.contains('brightness-0') || img.classList?.contains('icon-white')) return true;
    if (img.closest(_KEEP_SQUIRCLE_SEL)) return false;
    return Boolean(img.closest(_SOLID_CTA_SEL));
  }

  function resolveUiIconSrc(name, version = ICON_VERSION) {
    const clean = normalizeIconName(name);
    const pack = getUserIconPack();
    const v = encodeURIComponent(pack === 'telegram' ? 'tg5' : (version || ICON_VERSION));
    if (pack !== 'fluent' && !SHARED_UNIVERSAL_ICONS.has(clean)) {
      return `${ICON_BASE_PATH}/${pack}/${clean}.svg?v=${v}`;
    }
    return `${ICON_BASE_PATH}/${clean}.svg?v=${v}`;
  }

  function applyIconPackToRoot(rootEl) {
    const scope = rootEl && rootEl.querySelectorAll ? rootEl : document;
    if (!scope || !scope.querySelectorAll) return;
    const pack = getUserIconPack();
    const imgs = [];
    if (scope.tagName === 'IMG' && String(scope.getAttribute('src') || '').includes('/static/img/icons/')) {
      imgs.push(scope);
    }
    scope.querySelectorAll('img[src*="/static/img/icons/"]').forEach(el => imgs.push(el));
    imgs.forEach((img) => {
      if (img.getAttribute('data-icon-fixed') === '1') return;
      const curSrc = img.getAttribute('src') || '';
      const m = curSrc.match(/^(?:https?:\/\/[^/]+)?(\/static\/img\/icons\/)(?:(?:solar|lucide|telegram(?:\/mono)?)\/)?([a-zA-Z0-9_-]+)\.svg(?:\?([^#]*))?/);
      if (!m) return;
      const file = normalizeIconName(m[2]);
      if (SHARED_UNIVERSAL_ICONS.has(file)) return;
      const useGlassLine = pack === 'telegram' && _needsGlassLineChrome(img);
      const verSuffix = useGlassLine ? '?v=ri4' : (pack === 'telegram' ? '?v=tg5' : (m[3] ? `?${m[3]}` : ''));
      const subDir = useGlassLine ? 'lucide' : (pack === 'telegram' && _needsTelegramMonoGlyph(img) ? 'telegram/mono' : pack);
      const targetSrc = pack === 'fluent'
        ? `/static/img/icons/${file}.svg${verSuffix}`
        : `/static/img/icons/${subDir}/${file}.svg${verSuffix}`;
      if (curSrc !== targetSrc) {
        img.setAttribute('src', targetSrc);
      }
    });
  }

  let _iconPackObserver = null;
  function ensureIconPackObserver() {
    if (getUserIconPack() === 'fluent') return;
    if (!_iconPackObserver && typeof MutationObserver !== 'undefined' && document.body) {
      _iconPackObserver = new MutationObserver((mutations) => {
        if (getUserIconPack() === 'fluent') return;
        for (const mut of mutations) {
          for (const node of mut.addedNodes) {
            if (node && node.nodeType === 1) {
              applyIconPackToRoot(node);
            }
          }
        }
      });
      _iconPackObserver.observe(document.body, { childList: true, subtree: true });
    }
  }

  function _initIconPackDom() {
    applyIconPackToRoot(document);
    ensureIconPackObserver();
  }
  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', _initIconPackDom, { once: true });
    } else {
      _initIconPackDom();
    }
  }

  // Standardized typography-to-icon sizing scale
  const SIZE_SCALE = {
    xs: 'w-3.5 h-3.5', // 14px - For micro badges, pills, 10-11px text
    sm: 'w-4 h-4',     // 16px - For buttons, form items, 12px text
    md: 'w-5 h-5',     // 20px - For card titles, subheaders, 14-16px text
    lg: 'w-6 h-6',     // 24px - For bottom nav tabs, key cards
    xl: 'w-8 h-8',     // 32px - For hero illustrations, empty states
  };

  /**
   * Render an optimized Remix Icon img tag with automatic cache-busting.
   * @param {string} name - The semantic icon identifier (e.g. 'dashboard', 'wallet', 'shop')
   * @param {string} sizeOrClass - Preset ('xs', 'sm', 'md', 'lg', 'xl') or arbitrary Tailwind classes
   * @param {Object} [options] - Additional attributes
   * @returns {string} HTML string
   */
  function renderIcon(name, sizeOrClass = 'sm', options = {}) {
    const cleanName = normalizeIconName(name);
    const sizeClass = SIZE_SCALE[sizeOrClass] || sizeOrClass || SIZE_SCALE.sm;
    const extraClass = options.class || '';
    const alt = options.alt || '';
    const loading = options.loading || 'eager';
    const ariaHidden = options.ariaHidden !== false ? 'true' : 'false';

    const src = resolveUiIconSrc(cleanName, ICON_VERSION);
    const classes = `ui-icon ui-icon-img shrink-0 ${sizeClass} ${extraClass}`.trim();
    return `<img src="${src}" class="${classes}" alt="${alt}" aria-hidden="${ariaHidden}" loading="${loading}" />`;
  }

  // Export to window
  window.getUserIconPack = getUserIconPack;
  window.resolveUiIconSrc = resolveUiIconSrc;
  window.applyIconPackToRoot = applyIconPackToRoot;
  window.ensureIconPackObserver = ensureIconPackObserver;
  window.IconSystem = {
    version: ICON_VERSION,
    basePath: ICON_BASE_PATH,
    sizes: SIZE_SCALE,
    render: renderIcon,
  };

  // Re-link window.uiIcon to point to the centralized system
  window.uiIcon = function(name, sizeOrClass = 'w-4 h-4') {
    return renderIcon(name, sizeOrClass);
  };
})();
