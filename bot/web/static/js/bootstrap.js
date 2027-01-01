/**
 * Pre-paint theme/locale bootstrap and splash screen fail-safe dismissal.
 * Replaces inline <script> blocks in app.html and admin.html for strict CSP.
 */
(function () {
  'use strict';
  const root = document.documentElement;
  const themeKey = root.getAttribute('data-theme-key') || 'remna_user_theme';
  const langKey = root.getAttribute('data-lang-key') || '';

  try {
    const savedTheme = localStorage.getItem(themeKey);
    let isDarkTheme = true;
    if (savedTheme) {
      isDarkTheme = savedTheme === 'dark';
    } else if (window.Telegram?.WebApp?.colorScheme) {
      isDarkTheme = window.Telegram.WebApp.colorScheme === 'dark';
    } else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) {
      isDarkTheme = false;
    }
    if (!isDarkTheme) {
      root.classList.remove('dark');
      root.classList.add('theme-light');
    }

    if (langKey) {
      const savedLang = localStorage.getItem(langKey) || 'fa';
      const normLang = String(savedLang).trim().toLowerCase().split(/[-_]/)[0];
      if (normLang === 'en') {
        root.lang = 'en';
        root.dir = 'ltr';
      }
    }

    if (localStorage.getItem('remna_user_font') === 'vazirmatn') {
      root.classList.remove('font-dastkhat');
      root.classList.add('font-vazirmatn');
    } else {
      root.classList.add('font-dastkhat');
    }

    const savedPack = String(localStorage.getItem('remna_user_icon_pack') || '').toLowerCase();
    const validPacks = ['telegram', 'solar', 'lucide'];
    const normPack = validPacks.includes(savedPack) ? savedPack : 'telegram';
    root.classList.remove('iconpack-fluent', 'iconpack-solar', 'iconpack-lucide', 'iconpack-phosphor', 'iconpack-mingcute', 'iconpack-telegram');
    root.classList.add(`iconpack-${normPack}`);
    root.classList.toggle('reduce-motion', localStorage.getItem('user_reduce_motion') === '1');

    const savedAccent = String(localStorage.getItem('remna_user_accent') || '').toLowerCase();
    if (['emerald', 'purple', 'amber', 'rose'].includes(savedAccent)) {
      root.setAttribute('data-accent', savedAccent);
    } else {
      root.removeAttribute('data-accent');
    }

    const isIosClient = () => {
      const tgPlat = String(window.Telegram?.WebApp?.platform || '').toLowerCase();
      if (tgPlat === 'ios') return true;
      const ua = (typeof navigator !== 'undefined' && navigator.userAgent) || '';
      if (/iphone|ipad|ipod/i.test(ua)) return true;
      return typeof navigator !== 'undefined' && navigator.platform === 'MacIntel' && Number(navigator.maxTouchPoints || 0) > 1;
    };
    window.__remnaIsIosClient = isIosClient;
    const defaultSurface = isIosClient() ? 'glass' : 'classic';
    const rawSurface = localStorage.getItem('remna_user_surface');
    const isManualSurface = localStorage.getItem('remna_user_surface_manual') === '1';
    const savedSurface = String((isManualSurface && rawSurface) || (rawSurface === 'glass' ? 'glass' : defaultSurface)).toLowerCase();
    if (savedSurface === 'glass') {
      root.setAttribute('data-surface', 'glass');
    } else {
      root.removeAttribute('data-surface');
    }
    const savedGlassLevel = String(localStorage.getItem('remna_user_glass_opacity') || '').toLowerCase();
    if (savedGlassLevel === 'balanced' || savedGlassLevel === 'frosted') {
      root.setAttribute('data-glass-level', savedGlassLevel);
    } else {
      root.removeAttribute('data-glass-level');
    }
  } catch (e) {}

  // Fail-safe dismissal only when API/cache hydration takes abnormally long
  setTimeout(() => {
    const splash = document.getElementById('splashScreen');
    if (splash && !splash.classList.contains('hidden')) {
      splash.style.opacity = '0';
      splash.style.pointerEvents = 'none';
      setTimeout(() => splash.classList.add('hidden'), 220);
    }
  }, 2400);
})();
