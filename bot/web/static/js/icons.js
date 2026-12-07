/**
 * Remnabot Centralized Icon System (Remix Icon Standard)
 * Single Source of Truth for frontend iconography, sizing scales, and cache busting.
 */
(function() {
  'use strict';

  const ICON_VERSION = 'ri4';
  const ICON_BASE_PATH = '/static/img/icons';
  const SHARED_UNIVERSAL_ICONS = new Set([
    'android', 'ios', 'macos', 'windows', 'linux', 'github',
    'bnb', 'doge', 'polygon', 'sol', 'ton', 'tron', 'xlm', 'xrp',
    'medal-bronze', 'medal-gold', 'medal-silver',
    'medal_bronze', 'medal_gold', 'medal_silver',
  ]);

  function getUserIconPack() {
    try {
      const p = String(localStorage.getItem('remna_user_icon_pack') || '').trim().toLowerCase();
      return (p === 'solar' || p === 'lucide') ? p : 'fluent';
    } catch (_) {
      return 'fluent';
    }
  }

  function resolveUiIconSrc(name, version = ICON_VERSION) {
    const clean = String(name || 'sparkles').trim().toLowerCase().replace('.svg', '');
    const pack = getUserIconPack();
    const v = encodeURIComponent(version || ICON_VERSION);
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
      const curSrc = img.getAttribute('src') || '';
      const m = curSrc.match(/^(?:https?:\/\/[^/]+)?(\/static\/img\/icons\/)(?:(?:solar|lucide)\/)?([a-zA-Z0-9_-]+)\.svg(?:\?([^#]*))?/);
      if (!m) return;
      const file = m[2];
      if (SHARED_UNIVERSAL_ICONS.has(file.toLowerCase())) return;
      const verSuffix = m[3] ? `?${m[3]}` : '';
      const targetSrc = pack === 'fluent'
        ? `/static/img/icons/${file}.svg${verSuffix}`
        : `/static/img/icons/${pack}/${file}.svg${verSuffix}`;
      if (curSrc !== targetSrc) {
        img.setAttribute('src', targetSrc);
      }
    });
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
    const cleanName = String(name || 'sparkles').trim().toLowerCase().replace('.svg', '');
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
