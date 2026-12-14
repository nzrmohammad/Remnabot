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
    const validPacks = ['fluent', 'solar', 'lucide', 'phosphor', 'mingcute', 'telegram'];
    const normPack = validPacks.includes(savedPack) ? savedPack : 'telegram';
    root.classList.remove('iconpack-fluent', 'iconpack-solar', 'iconpack-lucide', 'iconpack-phosphor', 'iconpack-mingcute', 'iconpack-telegram');
    root.classList.add(`iconpack-${normPack}`);

    const savedAccent = String(localStorage.getItem('remna_user_accent') || '').toLowerCase();
    if (['emerald', 'purple', 'amber', 'rose'].includes(savedAccent)) {
      root.setAttribute('data-accent', savedAccent);
    } else {
      root.removeAttribute('data-accent');
    }

    const savedSurface = String(localStorage.getItem('remna_user_surface') || '').toLowerCase();
    if (savedSurface === 'glass') {
      root.setAttribute('data-surface', 'glass');
    } else {
      root.removeAttribute('data-surface');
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
