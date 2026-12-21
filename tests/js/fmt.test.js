/**
 * Unit tests for fmtTraffic and fmtTrafficValue helper.
 * Run with: node tests/js/fmt.test.js
 */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const {
  fmtTraffic,
  fmtTrafficValue,
  formatPlanTitle,
  fmtMoney,
  fmtCompact,
  escapeHtml,
  registerEscapeHandler,
  _dispatchEscapeHandlers,
  parseDeviceMeta,
  hapticFeedback,
  getUserHapticProfile,
  syncTelegramThemeParams,
  syncTelegramChromeColors,
  syncSlidingNavIndicator,
  nativeConfirm,
  formatDisplayMoneyParts,
  getEffectiveDisplayCurrency,
  convertTomanToDisplayNumber,
  convertDisplayNumberToToman,
  buildCurrencyInputConfig,
  setupAccordion,
  syncAccordionChevrons,
  resolveIranianBankFromCard,
  flashCopyIconFeedback,
  flashSaveFeedback,
  formatDateToJalali,
  formatLocalizedDate,
  gregorianToJalali,
  animateCountUpOnce,
  triggerMicroAnim,
  renderSkeletonCards,
  applyStaggerReveal,
} = require('../../bot/web/static/js/utils.js');
const {
  normalizeAppLang,
  getAppLanguage,
  isAppEn,
  trText,
  applyAppLocale,
  translateUiPhrase,
  t: i18nT,
} = require('../../bot/web/static/js/i18n.js');

const testsQueue = [];
let passCount = 0;
function test(name, fn) {
  testsQueue.push({ name, fn });
}

console.log('Testing fmtTraffic & fmtTrafficValue:');

test('null and undefined return placeholder with num-bidi', () => {
  assert.strictEqual(fmtTraffic(null), '<span class="num-bidi">-- GB</span>');
  assert.strictEqual(fmtTraffic(undefined), '<span class="num-bidi">-- GB</span>');
  assert.strictEqual(fmtTraffic(null, { html: false }), '-- GB');
});

test('0 GB returns clean 0 GB', () => {
  assert.strictEqual(fmtTraffic(0, { html: false }), '0 GB');
  assert.strictEqual(fmtTraffic(0), '<span class="num-bidi">0 GB</span>');
});

test('decimal values without trailing zero', () => {
  assert.strictEqual(fmtTraffic(0.5, { html: false }), '0.5 GB');
  assert.strictEqual(fmtTraffic(25.0, { html: false }), '25 GB');
  assert.strictEqual(fmtTraffic(25.5, { html: false }), '25.5 GB');
  assert.strictEqual(fmtTraffic(25.543, { html: false }), '25.54 GB');
});

test('1023 GB stays GB', () => {
  assert.strictEqual(fmtTraffic(1023, { html: false }), '1023 GB');
});

test('1024 GB auto-converts to 1 TB', () => {
  assert.strictEqual(fmtTraffic(1024, { html: false }), '1 TB');
});

test('1500 GB auto-converts to 1.46 TB', () => {
  assert.strictEqual(fmtTraffic(1500, { html: false }), '1.46 TB');
});

test('Pre-formatted strings are safely parsed and wrapped', () => {
  assert.strictEqual(fmtTraffic('25.50 GB', { html: false }), '25.5 GB');
  assert.strictEqual(fmtTraffic('-- GB', { html: false }), '-- GB');
  assert.strictEqual(fmtTraffic('—', { html: false }), '-- GB');
});

test('Raw bytes formatting with isBytes: true', () => {
  assert.strictEqual(fmtTraffic(1073741824, { isBytes: true, html: false }), '1 GB');
  assert.strictEqual(fmtTraffic(524288000, { isBytes: true, html: false }), '500 MB');
  assert.strictEqual(fmtTraffic(1099511627776, { isBytes: true, html: false }), '1 TB');
});

test('English digits forced even when persianDigits option passed', () => {
  assert.strictEqual(fmtTraffic(25, { persianDigits: true, html: false }), '25 GB');
});

test('Persian unit translation with English digits', () => {
  assert.strictEqual(fmtTraffic(25, { persianDigits: true, persianUnit: true, html: false }), '25 گیگابایت');
  assert.strictEqual(fmtTraffic(1024, { persianUnit: true, html: false }), '1 ترابایت');
});

test('formatPlanTitle plainText mode for canvas and charts', () => {
  assert.strictEqual(formatPlanTitle('💎 پلن ویژه', { plainText: true }), '💎 پلن ویژه');
  assert.strictEqual(formatPlanTitle('💎 پلن ویژه', { plainText: true, iconPosition: 'left' }), 'پلن ویژه 💎');
  assert.strictEqual(formatPlanTitle('🚀 توربو 2 ماهه', { plainText: true }), '🚀 توربو 2 ماهه');
  assert.strictEqual(formatPlanTitle('پلن بدون آیکون', { plainText: true }), '💎 پلن بدون آیکون');
  assert.strictEqual(formatPlanTitle('', { plainText: true }), '💎 پلن');
});

test('Unicode LRI/PDI isolation mode for canvas and tooltips', () => {
  assert.strictEqual(fmtTraffic(25, { html: false, isolate: true }), '\u206625 GB\u2069');
});

test('fmtMoney formats amounts with currency', () => {
  assert.strictEqual(fmtMoney(50000), '50,000 تومان');
  assert.strictEqual(fmtMoney(1250000), '1,250,000 تومان');
  assert.strictEqual(fmtMoney(0), '0 تومان');
  assert.strictEqual(fmtMoney(null), '0 تومان');
});

test('fmtCompact formats large numbers concisely', () => {
  assert.strictEqual(fmtCompact(500), '500');
  assert.strictEqual(fmtCompact(1000), '1K');
  assert.strictEqual(fmtCompact(15000), '15K');
  assert.strictEqual(fmtCompact(1000000), '1.0M');
  assert.strictEqual(fmtCompact(2500000), '2.5M');
});

test('fmtTrafficValue strips server-side BiDi isolation from preformatted strings', () => {
  assert.deepStrictEqual(fmtTrafficValue('\u2066500.00 MB\u2069'), { num: 500, unit: 'MB' });
  assert.deepStrictEqual(fmtTrafficValue('\u20661.50 TB\u2069'), { num: 1.5, unit: 'TB' });
});

test('parseDeviceMeta removes redundant 10.0 from Windows 10 / 11 OS labels', () => {
  assert.strictEqual(parseDeviceMeta({ platform: 'Windows 10', osVersion: '10.0' }).resolvedOs, 'Windows 10');
  assert.strictEqual(parseDeviceMeta({ platform: 'windows 10', osVersion: '10.0' }).resolvedOs, 'windows 10');
  assert.strictEqual(parseDeviceMeta({ platform: 'Windows 10', osVersion: '10.0.19045' }).resolvedOs, 'Windows 10');
  assert.strictEqual(parseDeviceMeta({ platform: 'Windows 11', osVersion: '10.0' }).resolvedOs, 'Windows 11');
  assert.strictEqual(parseDeviceMeta({ platform: 'Windows 10 10.0' }).resolvedOs, 'Windows 10');
  assert.strictEqual(parseDeviceMeta({ platform: 'Windows', osVersion: '10.0' }).resolvedOs, 'Windows 10');
  assert.strictEqual(parseDeviceMeta({ platform: 'Android', osVersion: '14' }).resolvedOs, 'Android 14');
  assert.strictEqual(parseDeviceMeta({ platform: 'iOS', osVersion: '17.5' }).resolvedOs, 'iOS 17.5');
});

test('syncTelegramThemeParams validates hex colors and viewportStableHeight', () => {
  const props = {};
  global.document = {
    documentElement: {
      style: {
        setProperty: (k, v) => { props[k] = v; },
      },
    },
  };
  try {
    syncTelegramThemeParams({
      themeParams: {
        accent_text_color: '#38bdf8',
        button_color: 'javascript:evil()',
        button_text_color: '#ffffff',
      },
      viewportStableHeight: 742.4,
    });
    assert.strictEqual(props['--tg-accent-color'], '#38bdf8');
    assert.strictEqual(props['--tg-button-color'], undefined);
    assert.strictEqual(props['--tg-button-text-color'], '#ffffff');
    assert.strictEqual(props['--tg-viewport-stable-height'], '742px');
  } finally {
    delete global.document;
  }
});

test('nativeConfirm delegates to tg.showConfirm when supported else window.confirm', async () => {
  global.window = {
    Telegram: {
      WebApp: {
        isVersionAtLeast: (v) => v === '6.2',
        showConfirm: (_msg, cb) => cb(true),
      },
    },
    confirm: () => false,
  };
  try {
    assert.strictEqual(await nativeConfirm('Proceed?'), true);
    global.window.Telegram.WebApp = null;
    assert.strictEqual(await nativeConfirm('Fallback?'), false);
  } finally {
    delete global.window;
  }
});

test('i18n runtime normalizes locale codes, translates strings, and switches RTL/LTR', () => {
  assert.strictEqual(normalizeAppLang('en-US'), 'en');
  assert.strictEqual(normalizeAppLang('fa_IR'), 'fa');
  assert.strictEqual(normalizeAppLang('fr'), 'fa');

  const navDash = { dataset: {}, textContent: 'داشبورد' };
  const store = {};
  global.localStorage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
  };
  global.document = {
    documentElement: { lang: 'fa', dir: 'rtl' },
    getElementById: () => null,
    querySelector: (sel) => (sel.includes('tab-dashboard') ? navDash : null),
    querySelectorAll: () => [],
  };
  global.window = { getAppLanguage };
  try {
    applyAppLocale('en');
    assert.strictEqual(document.documentElement.lang, 'en');
    assert.strictEqual(document.documentElement.dir, 'ltr');
    assert.strictEqual(navDash.textContent, 'Dashboard');
    assert.strictEqual(i18nT('traffic_alert_sub', { percent: 85 }), 'Alert before quota ends (85%)');
    assert.strictEqual(translateUiPhrase('تنظیمات با موفقیت ذخیره شد.'), 'Settings saved successfully.');
    assert.strictEqual(fmtMoney(25000), '25,000 Toman');

    applyAppLocale('fa');
    assert.strictEqual(document.documentElement.lang, 'fa');
    assert.strictEqual(document.documentElement.dir, 'rtl');
    assert.strictEqual(navDash.textContent, 'داشبورد');
    assert.strictEqual(fmtMoney(25000), '25,000 تومان');
  } finally {
    delete global.window;
    delete global.document;
    delete global.localStorage;
  }
});

test('i18n round-trip restores data-i18n* attributes and partial compound labels cleanly', () => {
  const mkEl = (attrs = {}, textContent = '', innerHTML = '') => {
    const attrMap = { ...attrs };
    return {
      dataset: {},
      textContent,
      innerHTML,
      getAttribute: (k) => (k in attrMap ? attrMap[k] : null),
      setAttribute: (k, v) => { attrMap[k] = String(v); },
    };
  };
  const textEl = mkEl({ 'data-i18n': 'settings_wallet_title' }, 'ظاهر برنامه و کیف پول');
  const htmlEl = mkEl({ 'data-i18n-html': 'prof_ref_note_default' }, '', 'متن فارسی');
  const phEl = mkEl({ 'data-i18n-placeholder': 'voucher_placeholder', placeholder: 'کد هدیه' });
  const titleEl = mkEl({ 'data-i18n-title': 'refresh_title', title: 'به‌روزرسانی' });
  const ariaEl = mkEl({ 'data-i18n-aria': 'nav_shop_aria', 'aria-label': 'تب فروشگاه' });
  const partialRow = {
    dataset: {},
    firstChild: { nodeType: 3, nodeValue: 'تخفیف باشگاه مشتریان (' },
    lastChild: { nodeType: 3, nodeValue: '):' },
  };
  const headerUsername = { dataset: {}, textContent: 'ali_vip' };
  const chatInput = { dir: 'rtl' };
  const store = {};
  global.localStorage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
  };
  const selectorMap = {
    '[data-i18n]': [textEl],
    '[data-i18n-html]': [htmlEl],
    '[data-i18n-placeholder]': [phEl],
    '[data-i18n-title]': [titleEl],
    '[data-i18n-aria]': [ariaEl],
  };
  global.document = {
    documentElement: { lang: 'fa', dir: 'rtl' },
    getElementById: (id) => (id === 'chatInput' ? chatInput : null),
    querySelector: (sel) => {
      if (sel === '#customPlanDiscountRow > span:first-child') return partialRow;
      if (sel === '#headerUsername') return headerUsername;
      return null;
    },
    querySelectorAll: (sel) => selectorMap[sel] || [],
  };
  global.window = { getAppLanguage };
  try {
    applyAppLocale('en');
    assert.strictEqual(isAppEn(), true);
    assert.strictEqual(trText('سلام', 'Hello'), 'Hello');
    assert.strictEqual(headerUsername.textContent, 'ali_vip');
    assert.strictEqual(chatInput.dir, 'ltr');
    assert.strictEqual(textEl.textContent, 'Appearance & Display');
    assert.notStrictEqual(htmlEl.innerHTML, 'متن فارسی');
    assert.strictEqual(phEl.getAttribute('placeholder'), 'Enter gift or voucher code...');
    assert.strictEqual(titleEl.getAttribute('title'), 'Refresh');
    assert.strictEqual(ariaEl.getAttribute('aria-label'), 'Shop tab');
    assert.strictEqual(partialRow.firstChild.nodeValue, 'Loyalty Club Discount (');
    assert.strictEqual(partialRow.lastChild.nodeValue, '):');

    applyAppLocale('fa');
    assert.strictEqual(isAppEn(), false);
    assert.strictEqual(trText('سلام', 'Hello'), 'سلام');
    assert.strictEqual(headerUsername.textContent, 'ali_vip');
    assert.strictEqual(chatInput.dir, 'rtl');
    assert.strictEqual(textEl.textContent, 'ظاهر برنامه و کیف پول');
    assert.strictEqual(htmlEl.innerHTML, 'متن فارسی');
    assert.strictEqual(phEl.getAttribute('placeholder'), 'کد هدیه');
    assert.strictEqual(titleEl.getAttribute('title'), 'به‌روزرسانی');
    assert.strictEqual(ariaEl.getAttribute('aria-label'), 'تب فروشگاه');
    assert.strictEqual(partialRow.firstChild.nodeValue, 'تخفیف باشگاه مشتریان (');
    assert.strictEqual(partialRow.lastChild.nodeValue, '):');
  } finally {
    delete global.window;
    delete global.document;
    delete global.localStorage;
  }
});

test('SSOT display currency converts Toman cleanly for EN/TON and manual currency overrides', () => {
  const store = {};
  global.localStorage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
  };
  global.window = {
    isAppEn: () => true,
    getAppLanguage: () => 'en',
    storeSettings: { ton_rate_toman: 500000, usdt_rate_toman: 75000, stars_rate_toman: 1500 },
  };
  try {
    assert.strictEqual(getEffectiveDisplayCurrency(), 'ton');
    const tonZero = formatDisplayMoneyParts(0);
    assert.strictEqual(tonZero.fullText, '0 TON');
    const tonPlan = formatDisplayMoneyParts(150000);
    assert.strictEqual(tonPlan.valueText, '0.3');
    assert.strictEqual(tonPlan.unit, 'TON');
    assert.strictEqual(tonPlan.fullText, '0.3 TON');
    const tonWhole = formatDisplayMoneyParts(500000);
    assert.strictEqual(tonWhole.fullText, '1 TON');

    global.window.isAppEn = () => false;
    global.window.getAppLanguage = () => 'fa';
    assert.strictEqual(getEffectiveDisplayCurrency(), 'toman');
    assert.strictEqual(formatDisplayMoneyParts(150000).valueText, '150,000');
    assert.strictEqual(formatDisplayMoneyParts(150000).unit, 'تومان');

    store.user_wallet_currency_manual = '1';
    store.user_wallet_currency = 'usdt';
    assert.strictEqual(getEffectiveDisplayCurrency(), 'usdt');
    assert.strictEqual(formatDisplayMoneyParts(150000).fullText, '2 USDT');
  } finally {
    delete global.window;
    delete global.localStorage;
  }
});

test('Accordion chevrons point right in LTR and rotate down cleanly when expanded', () => {
  const mkClassList = (initiallyHidden) => {
    const set = new Set(initiallyHidden ? ['hidden'] : []);
    return {
      contains: (c) => set.has(c),
      toggle: (c) => (set.has(c) ? set.delete(c) : set.add(c)),
    };
  };
  let clickFn = null;
  const btn = { dataset: {}, addEventListener: (_e, fn) => { clickFn = fn; } };
  const body = { classList: mkClassList(true) };
  const chevron = { textContent: '◀', style: { transform: '' } };
  global.document = {
    documentElement: { dir: 'ltr', lang: 'en' },
    getElementById: (id) => ({ testBtn: btn, testBody: body, testChev: chevron }[id] || null),
  };
  try {
    setupAccordion('testBtn', 'testBody', 'testChev');
    assert.strictEqual(chevron.textContent, '▶');
    assert.strictEqual(chevron.style.transform, 'rotate(0deg)');
    clickFn();
    assert.strictEqual(chevron.style.transform, 'rotate(90deg)');
    global.document.documentElement.dir = 'rtl';
    syncAccordionChevrons();
    assert.strictEqual(chevron.textContent, '◀');
    assert.strictEqual(chevron.style.transform, 'rotate(-90deg)');
  } finally {
    delete global.document;
  }
});

test('wallet.js getTxPurchaseInfo & renderWalletTransactions render cleanly in EN without ReferenceError', () => {
  const walletCode = fs.readFileSync(path.join(__dirname, '../../bot/web/static/js/wallet.js'), 'utf8');
  const noop = () => {};
  const listEl = { innerHTML: '', parentNode: { appendChild: noop } };
  const tabEls = {
    txFilterAll: { className: '' },
    txFilterDeposits: { className: '' },
    txFilterOrders: { className: '' },
  };
  const sandboxWindow = {
    isAppEn: () => true,
    getAppLanguage: () => 'en',
    trText: (_fa, en) => en,
    escapeHtml,
    formatDisplayMoneyParts,
    toEnglishDigits: (v) => String(v ?? ''),
    uiEmojiIcon: (e) => `[${e}]`,
    uiIcon: (n) => `[icon:${n}]`,
    lastUserData: {
      transactions: [
        { type: 'order', id: 42, title: 'Gold VIP', amount: 150000, status: 'Paid', created_at: '2026-11-28T00:00:00Z' },
      ],
    },
  };
  const sandbox = {
    window: sandboxWindow,
    document: {
      head: { appendChild: noop },
      body: { appendChild: noop },
      documentElement: { lang: 'en', dir: 'ltr' },
      getElementById: (id) => (id === 'walletTransactionsList' ? listEl : (tabEls[id] || null)),
      querySelectorAll: () => [],
      querySelector: () => null,
      createElement: () => ({
        style: {},
        dataset: {},
        classList: { add: noop, remove: noop, toggle: noop, contains: () => false },
        appendChild: noop,
        setAttribute: noop,
        addEventListener: noop,
        querySelectorAll: () => [],
      }),
      addEventListener: noop,
    },
    localStorage: { getItem: () => null, setItem: noop },
    escapeHtml,
    toEnglishDigits: (v) => String(v ?? ''),
    uiEmojiIcon: (e) => `[${e}]`,
    uiIcon: (n) => `[icon:${n}]`,
    console,
    setTimeout,
    clearTimeout,
  };
  sandboxWindow.window = sandboxWindow;
  vm.runInNewContext(walletCode, sandbox);
  assert.strictEqual(typeof sandboxWindow.renderWalletTransactions, 'function');
  sandboxWindow.renderWalletTransactions(sandboxWindow.lastUserData.transactions);
  assert(listEl.innerHTML.includes('Gold VIP'));
  assert(listEl.innerHTML.includes('[medal-gold]'));
});

test('user.bundle.min.js boots cleanly without recursion and keeps tabs, accordions, and TON display responsive', async () => {
  const bundleCode = fs.readFileSync(path.join(__dirname, '../../bot/web/static/js/dist/user.bundle.min.js'), 'utf8');
  const noop = () => {};
  const byId = new Map();
  const evMap = new Map();
  const docEv = {};
  const mkEl = (id = '') => {
    const cls = new Set();
    const el = {
      id,
      tagName: 'DIV',
      style: {},
      dataset: {},
      value: '',
      textContent: '',
      innerText: '',
      innerHTML: '',
      children: [],
      scrollTo: noop,
      remove: noop,
      focus: noop,
      click: () => {
        const key = `${id}:click`;
        const fn = evMap.get(key) || el.onclick;
        if (fn) fn({ target: el, currentTarget: el, preventDefault: noop, stopPropagation: noop });
      },
      classList: {
        add: (...a) => a.forEach((x) => cls.add(x)),
        remove: (...a) => a.forEach((x) => cls.delete(x)),
        toggle: (x, f) => {
          if (f === true) { cls.add(x); return true; }
          if (f === false) { cls.delete(x); return false; }
          return cls.has(x) ? (cls.delete(x), false) : (cls.add(x), true);
        },
        contains: (x) => cls.has(x),
      },
      getAttribute: () => null,
      setAttribute: noop,
      removeAttribute: noop,
      addEventListener: (ev, fn) => { evMap.set(`${id}:${ev}`, fn); },
      appendChild: noop,
      querySelector: () => null,
      querySelectorAll: () => [],
      closest: () => null,
    };
    return el;
  };
  const getEl = (id) => { if (!byId.has(id)) byId.set(id, mkEl(id)); return byId.get(id); };
  const navTabs = ['tab-dashboard', 'tab-reports', 'tab-shop', 'tab-wallet', 'tab-profile'];
  const navBtns = navTabs.map((t) => {
    const b = mkEl(`nav_${t}`);
    b.getAttribute = (k) => (k === 'data-tab' ? t : null);
    return b;
  });
  const panes = navTabs.map((t) => {
    const p = getEl(t);
    if (t !== 'tab-dashboard') p.classList.add('hidden');
    return p;
  });
  const store = {};
  const win = {
    location: { origin: 'http://localhost', href: 'http://localhost/', search: '', pathname: '/' },
    addEventListener: noop,
    removeEventListener: noop,
    matchMedia: () => ({ matches: false, addEventListener: noop }),
    scrollTo: noop,
    Telegram: {
      WebApp: {
        ready: noop,
        expand: noop,
        initData: 'auth=1',
        initDataUnsafe: { user: { id: 123, first_name: 'Ali' } },
        BackButton: { hide: noop, show: noop, onClick: noop },
        HapticFeedback: { impactOccurred: noop, selectionChanged: noop, notificationOccurred: noop },
        MainButton: { hide: noop },
      },
    },
    navigator: { userAgent: 'Mozilla' },
  };
  const doc = {
    readyState: 'loading',
    documentElement: Object.assign(mkEl('html'), { lang: 'fa', dir: 'rtl' }),
    head: mkEl('head'),
    body: mkEl('body'),
    getElementById: getEl,
    querySelector: () => null,
    querySelectorAll: (sel) => (sel === '.nav-btn' ? navBtns : (sel === '.tab-pane' ? panes : [])),
    createElement: () => mkEl(),
    addEventListener: (e, f) => { (docEv[e] = docEv[e] || []).push(f); },
  };
  const sandbox = {
    window: win,
    document: doc,
    localStorage: {
      getItem: (k) => (k in store ? store[k] : null),
      setItem: (k, v) => { store[k] = String(v); },
      removeItem: (k) => { delete store[k]; },
    },
    navigator: win.navigator,
    performance: { now: () => Date.now() },
    MutationObserver: function () { this.observe = noop; },
    getComputedStyle: () => ({}),
    FormData: function () {},
    fetch: async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        ok: true,
        data: {
          user: { id: 123, first_name: 'Ali', wallet_balance: 500000, language: 'en', referral_earned_commission: 25000 },
          referral_commission_percent: 10,
          plans: [{ id: 1, name: 'Plan 1', price: 150000, traffic_gb: 30, duration_days: 30 }],
          wallet_transactions: [{ type: 'order', id: 1, title: 'Gold VIP', amount: 150000, status: 'Paid' }],
          has_active_sub: false,
          loyalty: { enabled: true, tier_id: 'gold', icon: '🥇', total_spent: 500000, discount_percent: 5 },
        },
      }),
    }),
    console,
    setTimeout,
    clearTimeout,
    setInterval: () => 0,
    clearInterval: noop,
    URLSearchParams,
    URL,
    CustomEvent: function () {},
    Event: function () {},
  };
  win.window = win;
  win.document = doc;
  win.localStorage = sandbox.localStorage;
  const ctx = vm.createContext(sandbox);
  vm.runInContext(bundleCode, ctx, { filename: 'user.bundle.min.js' });

  let localeCalls = 0;
  let syncCurrencyCalls = 0;
  const origApply = win.applyAppLocale;
  const origSync = win.syncAllCurrencyViews;
  win.applyAppLocale = (...a) => { localeCalls++; return origApply(...a); };
  win.syncAllCurrencyViews = (...a) => { syncCurrencyCalls++; return origSync(...a); };

  getEl('subAccordionBody').classList.add('hidden');
  for (const fn of (docEv.DOMContentLoaded || [])) fn();
  await new Promise((r) => setTimeout(r, 120));

  assert(localeCalls <= 5, `Unexpected excessive applyAppLocale calls: ${localeCalls}`);
  assert(syncCurrencyCalls <= 5, `Unexpected excessive syncAllCurrencyViews calls: ${syncCurrencyCalls}`);
  navBtns[2].click();
  assert.strictEqual(getEl('tab-shop').classList.contains('hidden'), false);
  getEl('toggleSubAccordionBtn').click();
  assert.strictEqual(getEl('subChevron').style.transform, 'rotate(90deg)');
  assert.strictEqual(getEl('shopWalletBalanceAmount').innerText, '1');
  assert.strictEqual(getEl('shopWalletBalanceUnit').innerText, 'TON');
  assert.strictEqual(getEl('profileReferralCommissionTotal').innerText, '0.05');
  assert.strictEqual(getEl('profileReferralCommissionUnit').innerText, 'TON');
});

test('Currency input converters round-trip TON <-> Toman accurately and applyAppLocale resets manual Toman on fa -> en', () => {
  const store = {
    remna_user_lang: 'fa',
    user_wallet_currency: 'toman',
    user_wallet_currency_manual: '1',
  };
  global.localStorage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
    removeItem: (k) => { delete store[k]; },
  };
  global.window = {
    isAppEn: () => store.remna_user_lang === 'en',
    getAppLanguage: () => store.remna_user_lang || 'fa',
    storeSettings: { ton_rate_toman: 500000, stars_rate_toman: 1500 },
  };
  global.document = {
    documentElement: { lang: 'fa', dir: 'rtl' },
    getElementById: () => null,
    querySelector: () => null,
    querySelectorAll: () => [],
  };
  try {
    // Switching language from 'fa' to 'en' clears manual Toman override and moves to 'ton'
    applyAppLocale('en');
    assert.strictEqual(store.user_wallet_currency, 'ton');
    assert.strictEqual(store.user_wallet_currency_manual, undefined);
    assert.strictEqual(getEffectiveDisplayCurrency(), 'ton');

    // Converting presets & user entries
    assert.strictEqual(convertTomanToDisplayNumber(100000), 0.2);
    assert.strictEqual(convertDisplayNumberToToman('0.2'), 100000);
    const cfg = buildCurrencyInputConfig([20000, 50000, 100000, 200000], 10000);
    assert.strictEqual(cfg.unit, 'TON');
    assert.strictEqual(cfg.presets[1].label, '0.1 TON');
    assert.strictEqual(cfg.stepAttr, 'any');

    // Switching back to Persian restores 'toman'
    applyAppLocale('fa');
    assert.strictEqual(store.user_wallet_currency, 'toman');
    assert.strictEqual(getEffectiveDisplayCurrency(), 'toman');
  } finally {
    delete global.window;
    delete global.document;
    delete global.localStorage;
  }
});

test('CSP declarative action dispatcher & applyDataStyles work securely without inline handlers or style=', async () => {
  const { applyDataStyles, initDeclarativeActions, _invokeDeclarativeAction, _lookupActionTarget } = require('../../bot/web/static/js/utils.js');
  const listeners = {};
  const called = [];
  const bar = {
    nodeType: 1,
    style: {},
    attrs: { 'data-style-w': '140', 'data-style-grad': '#38bdf8|#6366f1' },
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
    querySelectorAll: () => [],
  };
  const unsafeBar = {
    nodeType: 1,
    style: {},
    attrs: { 'data-style-grad': 'url(javascript:alert(1))|#000' },
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
    querySelectorAll: () => [],
  };
  applyDataStyles(bar);
  applyDataStyles(unsafeBar);
  assert.strictEqual(bar.style.width, '100%');
  assert.strictEqual(bar.style.background, 'linear-gradient(135deg, #38bdf8, #6366f1)');
  assert.strictEqual(unsafeBar.style.background, undefined);

  global.window = {
    eval: () => { throw new Error('must never run'); },
    fetch: () => { throw new Error('must never run'); },
    demoFn: (a, b, selfEl) => { called.push([a, b, selfEl?.id]); },
    adminActions: { ping: (x) => { called.push(['admin', x]); } },
  };
  global.document = {
    documentElement: { dataset: {} },
    addEventListener: (ev, fn, cap) => { listeners[`${ev}:${Boolean(cap)}`] = fn; },
    getElementById: () => null,
  };
  try {
    assert.strictEqual(_lookupActionTarget('eval'), null);
    assert.strictEqual(_lookupActionTarget('fetch'), null);
    assert.strictEqual(_lookupActionTarget('constructor'), null);
    initDeclarativeActions();
    assert.strictEqual(typeof listeners['click:false'], 'function');
    assert.strictEqual(typeof listeners['error:true'], 'function');

    const btnEl = {
      id: 'b1',
      getAttribute: (k) => ({ 'data-act': 'demoFn', 'data-args': '["hi", 7, "$this"]' }[k] ?? null),
    };
    await _invokeDeclarativeAction(btnEl, 'data-act', {});
    const admEl = {
      getAttribute: (k) => ({ 'data-act': 'adminActions.ping', 'data-arg': 'ok' }[k] ?? null),
    };
    await _invokeDeclarativeAction(admEl, 'data-act', {});
    assert.deepStrictEqual(called, [['hi', 7, 'b1'], ['admin', 'ok']]);
  } finally {
    delete global.window;
    delete global.document;
  }
});

test('User & Admin bundles load cleanly alongside all lazy modules with zero lexical collisions', () => {
  const mkClassList = () => {
    const s = new Set();
    return {
      add: (...c) => c.forEach(x => s.add(x)),
      remove: (...c) => c.forEach(x => s.delete(x)),
      toggle: (x, force) => (force === undefined ? (s.has(x) ? (s.delete(x), false) : (s.add(x), true)) : (force ? (s.add(x), true) : (s.delete(x), false))),
      contains: x => s.has(x),
    };
  };
  const mkCtx = () => {
    const noopEl = () => ({
      style: {},
      dataset: {},
      classList: mkClassList(),
      children: [],
      setAttribute() {},
      getAttribute() { return null; },
      hasAttribute() { return false; },
      querySelectorAll() { return []; },
      querySelector() { return null; },
      appendChild() {},
      addEventListener() {},
      scrollTo() {},
    });
    const ctx = vm.createContext({
      location: { search: '', pathname: '/app', origin: 'https://tma.test' },
      document: {
        documentElement: { dataset: {}, classList: mkClassList(), getAttribute: () => null, setAttribute() {} },
        querySelectorAll: () => [],
        querySelector: () => null,
        getElementById: () => null,
        addEventListener: () => {},
        createElement: noopEl,
        body: noopEl(),
        head: noopEl(),
        readyState: 'loading',
      },
      navigator: { clipboard: { writeText: async () => {} } },
      localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
      URLSearchParams,
      Map,
      Set,
      WeakSet,
      Promise,
      fetch: async () => ({ ok: true, text: async () => '', json: async () => ({}) }),
      console: { log() {}, warn() {}, error() {}, debug() {} },
      setTimeout: () => 0,
      clearTimeout() {},
      setInterval: () => 0,
      clearInterval() {},
      Intl,
      Date,
      Math,
      JSON,
      Object,
      Array,
      Number,
      String,
      Boolean,
      RegExp,
      Error,
      Element: function () {},
      HTMLElement: function () {},
      CustomEvent: function () {},
      Chart: undefined,
      Telegram: undefined,
    });
    ctx.window = ctx;
    ctx.globalThis = ctx;
    ctx.self = ctx;
    return ctx;
  };

  const userScripts = [
    'bot/web/static/js/dist/user.bundle.min.js',
    'bot/web/static/js/dist/charts.min.js',
    'bot/web/static/js/dist/shop.min.js',
    'bot/web/static/js/dist/wallet.min.js',
    'bot/web/static/js/dist/wheel.min.js',
    'bot/web/static/js/dist/story.min.js',
    'bot/web/static/js/dist/speedtest.min.js',
    'bot/web/static/js/dist/reports_hub.min.js',
    'bot/web/static/js/dist/gift_invoice.min.js',
    'bot/web/static/js/dist/profile_modals.min.js',
  ];
  const userCtx = mkCtx();
  for (const rel of userScripts) {
    vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', rel), 'utf8'), userCtx, { filename: rel });
  }
  assert.strictEqual(typeof userCtx.window.renderReportsHubData, 'function');
  assert.strictEqual(typeof userCtx.window.renderUserLeaderboard, 'function');
  assert.strictEqual(typeof userCtx.window.renderUserAchievements, 'function');
  assert.strictEqual(typeof userCtx.window.openGiftModal, 'function');
  assert.strictEqual(typeof userCtx.window.openBirthdayModal, 'function');
  assert.strictEqual(typeof userCtx.window.openLoyaltyModal, 'function');

  const adminScripts = [
    'bot/web/static/js/dist/admin.bundle.min.js',
    'bot/web/static/js/dist/admin_charts.min.js',
    'bot/web/static/js/dist/admin_users.min.js',
    'bot/web/static/js/dist/admin_plans.min.js',
    'bot/web/static/js/dist/admin_nodes.min.js',
    'bot/web/static/js/dist/admin_panel.min.js',
    'bot/web/static/js/dist/admin_finance.min.js',
    'bot/web/static/js/dist/admin_settings.min.js',
  ];
  const adminCtx = mkCtx();
  for (const rel of adminScripts) {
    vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', rel), 'utf8'), adminCtx, { filename: rel });
  }
  assert.strictEqual(typeof adminCtx.window.adminActions, 'object');
});

test('ensureHtmlPartial data-partial-replace preserves visible state on loaded tab partials', async () => {
  const mkClassList = (initial = []) => {
    const s = new Set(initial);
    return {
      add: (...c) => c.forEach(x => s.add(x)),
      remove: (...c) => c.forEach(x => s.delete(x)),
      toggle: (x, force) => (force === undefined ? (s.has(x) ? (s.delete(x), false) : (s.add(x), true)) : (force ? (s.add(x), true) : (s.delete(x), false))),
      contains: x => s.has(x),
    };
  };
  let activeEl = {
    id: 'tab-reports',
    isConnected: true,
    style: {},
    classList: mkClassList([]), // Already visible because switchTab removed 'hidden'
    getAttribute: (k) => (k === 'data-partial-replace' ? '1' : null),
    replaceWith(frag) {
      activeEl = frag.firstElementChild;
    },
  };
  const firstElFromPartial = {
    id: 'tab-reports',
    isConnected: true,
    style: {},
    classList: mkClassList(['hidden']), // Partial template starts with class="... hidden"
    querySelectorAll: () => [],
  };
  global.fetch = async () => ({ ok: true, text: async () => '<div id="tab-reports" class="hidden">ok</div>' });
  global.window = {};
  global.document = {
    readyState: 'loading',
    documentElement: { dataset: {} },
    addEventListener: () => {},
    querySelector: () => null,
    getElementById: (id) => (id === 'tab-reports' ? activeEl : null),
    body: { dataset: { styleObsBound: '1' }, querySelectorAll: () => [] },
    createElement: () => ({
      content: { firstElementChild: firstElFromPartial, children: [firstElFromPartial] },
    }),
  };
  try {
    const utilsPath = require.resolve('../../bot/web/static/js/utils.js');
    delete require.cache[utilsPath];
    const { ensureHtmlPartial } = require(utilsPath);
    await ensureHtmlPartial('app', 'tab_reports', 'tab-reports');
    assert.strictEqual(activeEl.classList.contains('hidden'), false, 'loaded active tab must remain visible');

    // Verify lazy Gift & Reports end-to-end invocation against shared VM bundles
    const evMap = new Map();
    const byId = new Map();
    const noop = () => {};
    const makeDomNode = (id, initialCls = []) => {
      const cls = mkClassList(initialCls);
      const attrs = {};
      const node = {
        id,
        tagName: String(id || '').toLowerCase().includes('canvas') ? 'CANVAS' : 'DIV',
        getContext: () => ({}),
        isConnected: true,
        style: {},
        dataset: {},
        classList: cls,
        innerText: '',
        innerHTML: '',
        value: '',
        children: [],
        content: null,
        getAttribute: (k) => (k in attrs ? attrs[k] : (k === 'data-partial-replace' && id === 'tab-reports' ? '1' : null)),
        setAttribute: (k, v) => { attrs[k] = v; },
        removeAttribute: (k) => { delete attrs[k]; },
        hasAttribute: (k) => k in attrs,
        appendChild: noop,
        remove: noop,
        focus: noop,
        scrollTo: noop,
        addEventListener: (ev, fn) => evMap.set(`${id}:${ev}`, fn),
        querySelector: () => null,
        querySelectorAll: () => [],
        closest: () => null,
        replaceWith(frag) {
          const next = frag.firstElementChild;
          if (next) byId.set(id, next);
        },
      };
      return node;
    };
    ['tab-dashboard', 'tab-shop', 'tab-wallet', 'tab-profile'].forEach(t => byId.set(t, makeDomNode(t, t === 'tab-dashboard' ? [] : ['hidden'])));
    byId.set('tab-reports', makeDomNode('tab-reports', ['hidden']));
    byId.set('appModalsMount', makeDomNode('appModalsMount', []));
    const giftModalNode = makeDomNode('giftModal', ['hidden']);
    const giftTabNew = makeDomNode('giftTabBtn-new', []);
    const giftTabHistory = makeDomNode('giftTabBtn-history', []);
    const lbNotice = makeDomNode('userLbNoticeText', []);
    const achieveBday = makeDomNode('achieveBdayStatus', []);
    const repDailyUsed = makeDomNode('repDailyUsed', []);
    byId.set('giftModal', giftModalNode);
    byId.set('giftTabBtn-new', giftTabNew);
    byId.set('giftTabBtn-history', giftTabHistory);
    byId.set('userLbNoticeText', lbNotice);
    byId.set('achieveBdayStatus', achieveBday);
    byId.set('repDailyUsed', repDailyUsed);

    const scriptsLoaded = [];
    const fakeUserData = {
      user: { id: 1, wallet_balance: 50000, birth_date: '1375/01/01' },
      plans: [{ id: 10, name: 'VIP Plan', price: 100000, duration_days: 30, traffic_gb: 50 }],
      has_active_sub: true,
      active_sub: { traffic_total_gb: 50, traffic_used_gb: 12.5, traffic_remaining_gb: 37.5, days_left: 20, today_breakdown: [], week_breakdown: [] },
      achievements: { has_birthday_set: true, active_coupons_count: 0, wheel_streak: 2, spin_tickets: 1 },
      leaderboard: { weekly: { top_20: [], in_top_20: false, my_used_gb: 0 } },
    };
    const e2eCtx = vm.createContext({
      location: { origin: 'https://tma.test', href: 'https://tma.test/app', search: '', pathname: '/app' },
      addEventListener: noop,
      removeEventListener: noop,
      document: {
        readyState: 'loading',
        documentElement: { dataset: {}, classList: mkClassList(), getAttribute: () => null, setAttribute: noop },
        body: { dataset: { styleObsBound: '1' }, appendChild: (ch) => { if (ch && ch.id) byId.set(ch.id, ch); }, querySelectorAll: () => [] },
        head: {
          appendChild(el) {
            if (el && el.src) {
              const cleanSrc = el.src.split('?')[0].replace(/^\/static\/js\//, 'bot/web/static/js/');
              scriptsLoaded.push(cleanSrc);
              queueMicrotask(() => {
                const abs = path.resolve(__dirname, '../..', cleanSrc);
                if (fs.existsSync(abs)) {
                  vm.runInContext(fs.readFileSync(abs, 'utf8'), e2eCtx, { filename: cleanSrc });
                }
                if (typeof el.onload === 'function') el.onload();
              });
            }
          },
        },
        getElementById: (id) => {
          if (!byId.has(id)) byId.set(id, makeDomNode(id, []));
          return byId.get(id);
        },
        querySelector: (sel) => (sel && sel.includes('/static/js/') ? { getAttribute: () => '/static/js/dist/user.bundle.min.js?v=test1' } : null),
        querySelectorAll: (sel) => (sel === '.tab-pane' ? ['tab-dashboard', 'tab-reports', 'tab-shop', 'tab-wallet', 'tab-profile'].map(id => byId.get(id)) : []),
        createElement: (tag) => {
          const el = makeDomNode(`tpl_${tag}`, []);
          el.content = {
            firstElementChild: makeDomNode('tab-reports', ['hidden']),
            children: [],
          };
          return el;
        },
        addEventListener: noop,
      },
      navigator: { userAgent: 'Mozilla', clipboard: { writeText: async () => {} } },
      localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
      URLSearchParams,
      URL,
      Map,
      Set,
      WeakSet,
      Promise,
      fetch: async (url) => ({
        ok: true,
        status: 200,
        text: async () => (url.includes('tab_reports') ? '<div id="tab-reports" class="tab-pane hidden"></div>' : '<div id="giftModal" class="hidden"></div>'),
        json: async () => ({ ok: true, data: (url.includes('/api/user/me') || url.includes('/api/me')) ? fakeUserData : {} }),
      }),
      console: { log: noop, warn: noop, error: noop, debug: noop },
      setTimeout: () => 0,
      clearTimeout: noop,
      setInterval: () => 0,
      clearInterval: noop,
      Chart: function () { this.destroy = noop; this.update = noop; },
      MutationObserver: function () { this.observe = noop; },
      Intl, Date, Math, JSON, Object, Array, Number, String, Boolean, RegExp, Error,
      Element: function () {}, HTMLElement: function () {}, CustomEvent: function () {},
      Telegram: undefined,
    });
    e2eCtx.window = e2eCtx;
    e2eCtx.globalThis = e2eCtx;
    e2eCtx.self = e2eCtx;
    vm.runInContext(
      fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/dist/user.bundle.min.js'), 'utf8'),
      e2eCtx,
      { filename: 'bot/web/static/js/dist/user.bundle.min.js' }
    );
    e2eCtx.window.initApp();
    e2eCtx.window.lastUserData = fakeUserData;
    e2eCtx._dirtyTabs.reports = true;

    await e2eCtx.window.switchTab('tab-reports');
    assert(scriptsLoaded.includes('bot/web/static/js/dist/reports_hub.min.js'), 'reports_hub.min.js must lazy-load');
    assert(scriptsLoaded.includes('bot/web/static/js/dist/charts.min.js'), 'charts.min.js must lazy-load');
    assert.strictEqual(byId.get('tab-reports').classList.contains('hidden'), false, 'tab-reports must remain visible after partial replace');
    assert.strictEqual(repDailyUsed.innerText, '12.5 GB');
    assert(achieveBday.innerHTML.includes('cake.svg') && achieveBday.innerHTML.includes('ثبت شده'), 'achieveBday must render cake SVG and Saved status');
    assert(!lbNotice.innerHTML.includes('در حال بارگذاری'), 'leaderboard notice must update out of loading placeholder');
    assert.strictEqual(giftModalNode.classList.contains('hidden'), true);

    await e2eCtx.window._invokeDeclarativeAction(
      { getAttribute: (k) => (k === 'data-act' ? 'openGiftModal' : null) },
      'data-act',
      {}
    );
    assert(scriptsLoaded.includes('bot/web/static/js/dist/gift_invoice.min.js'), 'gift_invoice.min.js must lazy-load');
    assert.strictEqual(giftModalNode.classList.contains('hidden'), false, 'giftModal must open cleanly via declarative action');

    // Verify chevron-less accordion (badges card) & toast visibility classes
    const badgeBtn = e2eCtx.document.getElementById('toggleProfileBadgesBtn');
    const badgeBody = e2eCtx.document.getElementById('profileBadgesBody');
    badgeBody.classList.add('hidden');
    assert.strictEqual(badgeBody.classList.contains('hidden'), true);
    e2eCtx.setupAccordion('toggleProfileBadgesBtn', 'profileBadgesBody', null);
    const clickFn = evMap.get('toggleProfileBadgesBtn:click');
    assert.strictEqual(typeof clickFn, 'function');
    clickFn();
    assert.strictEqual(badgeBody.classList.contains('hidden'), false);
    assert.strictEqual(badgeBtn.classList !== undefined, true);
    clickFn();
    assert.strictEqual(badgeBody.classList.contains('hidden'), true);

    e2eCtx.showToast('Shop Tip', 'info', 2500);
    const toastNode = e2eCtx.document.getElementById('appToast');
    assert.strictEqual(toastNode.classList.contains('toast-visible'), true);
    e2eCtx.dismissToast();
    assert.strictEqual(toastNode.classList.contains('toast-visible'), false);
  } finally {
    delete global.fetch;
    delete global.window;
    delete global.document;
  }
});

test('admin.js hides tab-admin-nodes after partial replacement when switching to finance or settings', async () => {
  const mkClassList = (initial = []) => {
    const s = new Set(initial);
    return {
      add: (...c) => c.forEach(x => s.add(x)),
      remove: (...c) => c.forEach(x => s.delete(x)),
      toggle: (x, force) => (force === undefined ? (s.has(x) ? (s.delete(x), false) : (s.add(x), true)) : (force ? (s.add(x), true) : (s.delete(x), false))),
      contains: x => s.has(x),
    };
  };
  const noop = () => {};
  const byId = new Map();
  const makeNode = (id, initialCls = [], extraAttrs = {}) => {
    const listeners = {};
    const cls = mkClassList(initialCls);
    return {
      id,
      listeners,
      style: {},
      dataset: {},
      classList: cls,
      children: [],
      innerText: '',
      innerHTML: '',
      getAttribute: (k) => (k in extraAttrs ? extraAttrs[k] : (k === 'data-partial-replace' && id === 'tab-admin-nodes' ? '1' : null)),
      setAttribute: noop,
      hasAttribute: (k) => k in extraAttrs,
      addEventListener: (ev, fn) => { listeners[ev] = fn; },
      querySelector: () => null,
      querySelectorAll: () => [],
      appendChild: noop,
      scrollTo: noop,
      click() { return listeners.click?.(); },
      replaceWith(frag) {
        const next = frag.firstElementChild;
        if (next) byId.set(id, next);
      },
    };
  };
  ['tab-admin-overview', 'tab-admin-nodes', 'tab-admin-finance', 'tab-admin-settings'].forEach((id) => {
    byId.set(id, makeNode(id, id === 'tab-admin-overview' ? ['admin-tab-pane'] : ['admin-tab-pane', 'hidden']));
  });
  byId.set('adminModalsMount', makeNode('adminModalsMount'));
  const navNodes = makeNode('nav_nodes', ['admin-nav-btn'], { 'data-admin-tab': 'tab-admin-nodes' });
  const navFinance = makeNode('nav_fin', ['admin-nav-btn'], { 'data-admin-tab': 'tab-admin-finance' });
  const navSettings = makeNode('nav_set', ['admin-nav-btn'], { 'data-admin-tab': 'tab-admin-settings' });
  const navBtns = [navNodes, navFinance, navSettings];

  const ctx = vm.createContext({
    location: { origin: 'https://tma.test', href: 'https://tma.test/admin', search: '', pathname: '/admin' },
    document: {
      readyState: 'loading',
      documentElement: { dataset: {}, classList: mkClassList(), getAttribute: () => null, setAttribute: noop },
      body: { dataset: { styleObsBound: '1' }, appendChild: noop, querySelectorAll: () => [] },
      head: { appendChild: noop },
      getElementById: (id) => (byId.has(id) || byId.set(id, makeNode(id)), byId.get(id)),
      querySelector: () => null,
      querySelectorAll: (sel) => {
        if (sel === '.admin-nav-btn') return navBtns;
        if (sel === '.admin-tab-pane') {
          return ['tab-admin-overview', 'tab-admin-nodes', 'tab-admin-finance', 'tab-admin-settings'].map(id => byId.get(id));
        }
        return [];
      },
      createElement: () => ({
        content: {
          firstElementChild: makeNode('tab-admin-nodes', ['admin-tab-pane', 'hidden']),
          children: [],
        },
      }),
      addEventListener: noop,
    },
    navigator: { userAgent: 'Mozilla', clipboard: { writeText: async () => {} } },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    URLSearchParams, URL, Map, Set, WeakSet, Promise,
    fetch: async () => ({ ok: true, status: 200, text: async () => '<div id="tab-admin-nodes" class="admin-tab-pane hidden"></div>', json: async () => ({ ok: true, data: {} }) }),
    console: { log: noop, warn: noop, error: noop, debug: noop },
    setTimeout: () => 0, clearTimeout: noop, setInterval: () => 0, clearInterval: noop,
    MutationObserver: function () { this.observe = noop; },
    Intl, Date, Math, JSON, Object, Array, Number, String, Boolean, RegExp, Error,
    Element: function () {}, HTMLElement: function () {}, CustomEvent: function () {}, Telegram: undefined,
  });
  ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
  ctx.fetchAdminTopups = noop;
  ctx.fetchAdminSettings = noop;
  ctx.syncAdminOverview = noop;
  ctx.fetchAdminSslHealth = noop;
  ctx.fetchAdminSystemHealth = noop;
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/utils.js'), 'utf8'), ctx);
  ctx.ensureFeatureScript = async () => {};
  ctx.ensureModalReady = async () => true;
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/admin.js'), 'utf8'), ctx);

  await navNodes.click();
  const replacedNodesPane = byId.get('tab-admin-nodes');
  assert.strictEqual(replacedNodesPane.classList.contains('hidden'), false, 'tab-admin-nodes must be visible when active');

  await navFinance.click();
  assert.strictEqual(replacedNodesPane.classList.contains('hidden'), true, 'tab-admin-nodes must hide when switching to finance');
  assert.strictEqual(byId.get('tab-admin-finance').classList.contains('hidden'), false);

  await navSettings.click();
  assert.strictEqual(replacedNodesPane.classList.contains('hidden'), true, 'tab-admin-nodes must stay hidden when switching to settings');
  assert.strictEqual(byId.get('tab-admin-finance').classList.contains('hidden'), true);
  assert.strictEqual(byId.get('tab-admin-settings').classList.contains('hidden'), false);
});

test('wallet.js locks Card-to-Card when display currency != toman and binds topup presets/input per active tab currency', () => {
  const mkClassList = (init = []) => {
    const s = new Set(init);
    return {
      add: (...c) => c.forEach(x => s.add(x)),
      remove: (...c) => c.forEach(x => s.delete(x)),
      toggle: (x, force) => (force === undefined ? (s.has(x) ? (s.delete(x), false) : (s.add(x), true)) : (force ? (s.add(x), true) : (s.delete(x), false))),
      contains: x => s.has(x),
    };
  };
  const byId = new Map();
  const makeNode = (id, initCls = []) => ({
    id,
    value: '',
    innerText: '',
    innerHTML: '',
    textContent: '',
    placeholder: '',
    min: '',
    step: '',
    inputMode: '',
    disabled: false,
    dataset: {},
    style: {},
    classList: mkClassList(initCls),
    attributes: {},
    getAttribute(k) { return this.attributes[k] ?? null; },
    setAttribute(k, v) { this.attributes[k] = String(v); },
    appendChild() {},
    addEventListener() {},
    querySelector() { return null; },
  });
  const presetBtns = [100000, 200000].map((amt, idx) => {
    const btn = makeNode(`preset_${idx}`);
    btn.attributes['data-amt'] = String(amt);
    return btn;
  });
  const amtLblNode = makeNode('amtLblNode');
  const lsStore = new Map([['user_wallet_currency', 'ton'], ['user_wallet_currency_manual', '1']]);
  const noop = () => {};
  const ctx = vm.createContext({
    location: { origin: 'https://tma.test', href: 'https://tma.test/app', search: '', pathname: '/app' },
    localStorage: {
      getItem: (k) => (lsStore.has(k) ? lsStore.get(k) : null),
      setItem: (k, v) => lsStore.set(k, String(v)),
      removeItem: (k) => lsStore.delete(k),
    },
    storeSettings: {
      ton_rate_toman: 500000,
      trx_rate_toman: 20000,
      pol_rate_toman: 40000,
      topup_min_amount: 10000,
      topup_max_amount: 50000000,
    },
    document: {
      readyState: 'complete',
      documentElement: { dir: 'rtl', lang: 'fa', dataset: {}, classList: mkClassList(), getAttribute: () => 'fa', setAttribute: noop },
      body: makeNode('body'),
      head: makeNode('head'),
      getElementById: (id) => (byId.has(id) || byId.set(id, makeNode(id)), byId.get(id)),
      querySelector: (sel) => (sel.includes('topup_amt_label') ? amtLblNode : null),
      querySelectorAll: (sel) => (sel === '.topup-preset-btn' ? presetBtns : []),
      addEventListener: noop,
    },
    Intl, Math, Number, String, Boolean, Array, Object, Date, JSON, RegExp, Error,
    setTimeout: () => 0, clearTimeout: noop, setInterval: () => 0, clearInterval: noop,
    addEventListener: noop, removeEventListener: noop,
    console: { log: noop, warn: noop, error: noop, debug: noop },
  });
  ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
  ctx.syncAllCurrencyViews = () => ctx.syncTopupModalCurrencyUI?.();
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/utils.js'), 'utf8'), ctx);
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/wallet.js'), 'utf8'), ctx);

  // Even if display currency is TON, switching to TRX uses TRX units/presets
  ctx.currentTopupTab = 'trx';
  ctx.syncTopupModalCurrencyUI();
  assert.strictEqual(ctx.getActiveTopupTabCurrency(), 'trx');
  assert.ok(presetBtns[0].innerHTML.includes('TRX'), 'TRX tab preset should show TRX unit instead of global TON currency');
  const topupInp = byId.get('topupAmountInput');
  topupInp.value = '10';
  assert.strictEqual(ctx.convertDisplayNumberToToman(topupInp.value, { currency: ctx.getActiveTopupTabCurrency() }), 200000);

  // Switching to Card while display currency is TON must lock Card-to-Card & hide amount box
  ctx.switchTopupTab('card');
  assert.strictEqual(byId.get('topupCardCurrencyLockNotice').classList.contains('hidden'), false);
  assert.strictEqual(byId.get('topupCardDetailsBox').classList.contains('hidden'), true);
  assert.strictEqual(byId.get('topupAmountSection').classList.contains('hidden'), true);

  // Unlocking via switchTopupCardCurrencyToToman restores Toman currency & unlocks card view
  ctx.switchTopupCardCurrencyToToman();
  assert.strictEqual(lsStore.get('user_wallet_currency'), 'toman');
  assert.strictEqual(byId.get('topupCardCurrencyLockNotice').classList.contains('hidden'), true);
  assert.strictEqual(byId.get('topupCardDetailsBox').classList.contains('hidden'), false);
  assert.strictEqual(byId.get('topupAmountSection').classList.contains('hidden'), false);
});

test('resolveIranianBankFromCard identifies Iranian BINs across languages', () => {
  const blu = resolveIranianBankFromCard('6219-8619-1234-5678', 'fa');
  assert.strictEqual(blu.code, 'blubank');
  assert.strictEqual(blu.name, 'بلوبانک (سامان)');

  const samanEn = resolveIranianBankFromCard('6219 8600 0000 1111', 'en');
  assert.strictEqual(samanEn.code, 'saman');
  assert.strictEqual(samanEn.name, 'Saman Bank');

  const melli = resolveIranianBankFromCard('۶۰۳۷۹۹۱۲۳۴۵۶۷۸۹۰', 'fa');
  assert.strictEqual(melli.code, 'melli');
  assert.strictEqual(melli.badgeClass, 's-success-soft');

  assert.strictEqual(resolveIranianBankFromCard('1234', 'fa'), null);
  assert.strictEqual(resolveIranianBankFromCard('4111111111111111', 'en'), null);
});

test('formatDateToJalali & formatLocalizedDate convert ISO timestamps cleanly without raw ISO leakage', () => {
  const jObj = gregorianToJalali(2026, 12, 1);
  assert.deepStrictEqual(jObj, { jy: 1405, jm: 9, jd: 10 });

  const iso = '2026-12-01T04:04:34.273883+00:00';
  const jDate = formatDateToJalali(iso);
  assert.ok(/^1405\/09\/1[01]$/.test(jDate), `Expected Jalali date, got: ${jDate}`);

  const full = formatLocalizedDate(iso, { withTime: true });
  assert.ok(!full.includes('T') && !full.includes('+00:00'), `Raw ISO string leaked: ${full}`);
  assert.ok(/^1405\/09\/1[01] - \d{2}:\d{2}$/.test(full), `Unexpected timestamp format: ${full}`);
});

test('bootstrap.js defaults UI font to Dastkhat unless Vazirmatn is explicitly stored', () => {
  const bootstrapSrc = fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/bootstrap.js'), 'utf8');
  const runBootstrap = (storedFont = null) => {
    const cls = new Set(['font-dastkhat']);
    const attrs = { 'data-theme': 'dark', lang: 'fa' };
    const root = {
      lang: 'fa',
      dir: 'rtl',
      style: {},
      getAttribute: (k) => (Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null),
      setAttribute: (k, v) => { attrs[k] = String(v); },
      classList: {
        add: (...names) => names.forEach(n => cls.add(n)),
        remove: (...names) => names.forEach(n => cls.delete(n)),
        toggle: (n, force) => (force === undefined ? (cls.has(n) ? cls.delete(n) : cls.add(n)) : (force ? cls.add(n) : cls.delete(n))),
        contains: (n) => cls.has(n),
      },
    };
    const ctx = vm.createContext({
      document: { documentElement: root, addEventListener: () => {}, head: {} },
      localStorage: { getItem: (k) => (k === 'remna_user_font' ? storedFont : null) },
      navigator: { language: 'fa' },
      location: { search: '' },
      setTimeout: () => 0,
      clearTimeout: () => {},
      addEventListener: () => {},
      Telegram: {},
    });
    ctx.window = ctx;
    vm.runInContext(bootstrapSrc, ctx);
    return cls;
  };

  const defaultCls = runBootstrap(null);
  assert.ok(defaultCls.has('font-dastkhat') && !defaultCls.has('font-vazirmatn'));

  const vazirCls = runBootstrap('vazirmatn');
  assert.ok(vazirCls.has('font-vazirmatn') && !vazirCls.has('font-dastkhat'));
});

test('flashCopyIconFeedback preserves original SVG HTML across rapid clicks and timeout', async () => {
  const origSvg = '<img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" />';
  const mockBtn = { nodeType: 1, innerHTML: origSvg, dataset: {} };

  flashCopyIconFeedback(mockBtn, 25);
  assert.ok(mockBtn.innerHTML.includes('check.svg'), 'Should display green check SVG immediately');
  assert.ok(mockBtn.innerHTML.includes('text-emerald-500'), 'Should apply green feedback class');
  assert.strictEqual(mockBtn.dataset.origCopyHtml, origSvg);

  // Rapid second click while check is visible must keep original copy SVG, not save check SVG
  flashCopyIconFeedback(mockBtn, 25);
  assert.strictEqual(mockBtn.dataset.origCopyHtml, origSvg);

  await new Promise(resolve => setTimeout(resolve, 60));
  assert.strictEqual(mockBtn.innerHTML, origSvg, 'Should restore exact original SVG HTML instead of blanking icon');
});

test('wallet.js normalizes explorer URLs, validates TxHashes, updates precision preview, and resolves Telegram Money', () => {
  const mkClassList = (init = []) => {
    const s = new Set(init);
    return {
      add: (...c) => c.forEach(x => s.add(x)),
      remove: (...c) => c.forEach(x => s.delete(x)),
      toggle: (x, force) => (force === undefined ? (s.has(x) ? (s.delete(x), false) : (s.add(x), true)) : (force ? (s.add(x), true) : (s.delete(x), false))),
      contains: x => s.has(x),
    };
  };
  const byId = new Map();
  const makeNode = (id) => ({
    id,
    value: '',
    innerText: '',
    innerHTML: '',
    textContent: '',
    className: '',
    dataset: {},
    style: {},
    classList: mkClassList(),
    getAttribute() { return null; },
    setAttribute() {},
    addEventListener() {},
    querySelector() { return null; },
  });
  const noop = () => {};
  const ctx = vm.createContext({
    location: { origin: 'https://tma.test', href: 'https://tma.test/app', search: '', pathname: '/app' },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    storeSettings: {
      ton_rate_toman: 500000,
      trx_rate_toman: 20000,
      pol_rate_toman: 40000,
      stars_rate_toman: 2000,
      topup_min_amount: 50000,
      topup_max_amount: 10000000,
      card_auto_enabled: true,
    },
    document: {
      readyState: 'complete',
      documentElement: { dir: 'rtl', lang: 'fa', dataset: {}, classList: mkClassList(), getAttribute: () => 'fa', setAttribute: noop },
      body: makeNode('body'),
      head: makeNode('head'),
      getElementById: (id) => (byId.has(id) || byId.set(id, makeNode(id)), byId.get(id)),
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener: noop,
    },
    Intl, Math, Number, String, Boolean, Array, Object, Date, JSON, RegExp, Error,
    setTimeout: () => 0, clearTimeout: noop, setInterval: () => 0, clearInterval: noop,
    addEventListener: noop, removeEventListener: noop,
    console: { log: noop, warn: noop, error: noop, debug: noop },
  });
  ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/utils.js'), 'utf8'), ctx);
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/wallet.js'), 'utf8'), ctx);

  // 1. Explorer link extraction & wallet-address guard
  const sampleHex = 'a1'.repeat(32);
  const trxFromUrl = ctx.normalizeAndValidateCryptoTxHash(`https://tronscan.org/#/transaction/${sampleHex}`, 'TRX');
  assert.strictEqual(trxFromUrl.valid, true);
  assert.strictEqual(trxFromUrl.extracted, true);
  assert.strictEqual(trxFromUrl.txHash, sampleHex);

  const trxWalletAddr = ctx.normalizeAndValidateCryptoTxHash('T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb', 'TRX');
  assert.strictEqual(trxWalletAddr.valid, false);
  assert.ok(trxWalletAddr.reasonFa.includes('آدرس'));

  const polFromUrl = ctx.normalizeAndValidateCryptoTxHash(`https://polygonscan.com/tx/0x${sampleHex}`, 'POL');
  assert.strictEqual(polFromUrl.valid, true);
  assert.strictEqual(polFromUrl.txHash, `0x${sampleHex}`);

  const evmWalletAddr = ctx.normalizeAndValidateCryptoTxHash(`0x${'b2'.repeat(20)}`, 'POL');
  assert.strictEqual(evmWalletAddr.valid, false);
  assert.ok(evmWalletAddr.reasonFa.includes('آدرس کیف پول'));

  const solSig = '5xK8vN2pQ9rT4mY7zW3cB6jH1gF8dS2aE9uR4nM7pK5vL3qW8zX2cB6nM9pQ4rT7m';
  const solFromUrl = ctx.normalizeAndValidateCryptoTxHash(`https://solscan.io/tx/${solSig}`, 'SOL');
  assert.strictEqual(solFromUrl.valid, true);
  assert.strictEqual(solFromUrl.txHash, solSig);

  // 2. Live precision preview & inline validation hint
  ctx.currentTopupTab = 'crypto';
  ctx.updateTopupDisplays(10000);
  assert.strictEqual(byId.get('topupAmountErrorHint').classList.contains('hidden'), false);
  assert.ok(byId.get('topupPrecisionPreview').classList.contains('hidden') === false);
  assert.ok(byId.get('topupRatePreviewText').innerHTML.includes('<span dir="ltr" class="inline-block bidi-isolate num-bidi">1 TON = 500,000 <span dir="rtl">تومان</span></span>'));
  assert.strictEqual(byId.get('topupEstimatePreviewText').innerText, '≈ 0.0200 TON');

  ctx.updateTopupDisplays(500000);
  assert.strictEqual(byId.get('topupAmountErrorHint').classList.contains('hidden'), true);
  assert.strictEqual(byId.get('topupEstimatePreviewText').innerText, '≈ 1.0000 TON');

  // 3. Telegram Money wallet entry resolution prioritizes t.me/sendgrams + tonbridge.telegram.org
  const tgEntry = vm.runInContext(`_resolveTonConnectWalletEntry([], 'telegram')`, ctx);
  assert.strictEqual(tgEntry.appName, 'telegram');
  assert.strictEqual(tgEntry.universalLink, 'https://t.me/sendgrams');
  assert.strictEqual(tgEntry.bridgeUrl, 'https://tonbridge.telegram.org');
  assert.strictEqual(tgEntry.jsBridgeKey, 'telegram');
});

test('admin_settings.js fixes Audit Trail unwrap, renders Role & Flash Sale modals cleanly', async () => {
  const byId = new Map();
  const mkClassList = (init = []) => {
    const s = new Set(init);
    return {
      add: (...c) => c.forEach(x => s.add(x)),
      remove: (...c) => c.forEach(x => s.delete(x)),
      toggle: (c, f) => (typeof f === 'boolean' ? (f ? s.add(c) : s.delete(c)) : (s.has(c) ? s.delete(c) : s.add(c))),
      contains: c => s.has(c),
    };
  };
  const mkNode = (id, cls = ['hidden']) => ({
    id,
    value: '',
    innerHTML: '',
    textContent: '',
    innerText: '',
    dataset: {},
    style: {},
    disabled: false,
    classList: mkClassList(cls),
    className: cls.join(' '),
    setAttribute() {},
    getAttribute() { return null; },
    addEventListener() {},
    querySelectorAll: () => [],
  });
  const noop = () => {};
  const ctx = vm.createContext({
    location: { origin: 'https://tma.test', href: 'https://tma.test/admin', search: '', pathname: '/admin' },
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    MutationObserver: class { observe() {} disconnect() {} takeRecords() { return []; } },
    document: {
      readyState: 'complete',
      documentElement: { dir: 'rtl', lang: 'fa', dataset: {}, classList: mkClassList() },
      body: mkNode('body', []),
      getElementById: (id) => (byId.has(id) || byId.set(id, mkNode(id)), byId.get(id)),
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener: noop,
    },
    api: {
      async getAdminLogs() {
        return {
          ok: true,
          _status: 200,
          _httpOk: true,
          total: 1,
          limit: 25,
          offset: 0,
          actions: ['delete_user', 'topup_approve'],
          logs: [{
            id: 1,
            admin_id: 999001,
            target_user_id: 777001,
            action: 'delete_user',
            detail: 'حذف کامل کاربر 777001',
            created_at: '2026-12-04T05:00:00Z',
          }],
        };
      },
    },
    adminActions: {},
    showToast: noop,
    hapticFeedback: noop,
    ensureHtmlPartial: async () => {},
    formatNumber: n => String(n),
    escapeHtml,
    formatLocalizedDate,
    renderModalPickerRow: (o) => `<button data-arg="${escapeHtml(o?.data?.arg || '')}">${escapeHtml(o?.title || '')}</button>`,
    Intl, Math, Number, String, Boolean, Array, Object, Date, JSON, RegExp, Error,
    setTimeout: () => 0, clearTimeout: noop,
    console: { log: noop, warn: noop, error: noop, debug: noop },
  });
  ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/admin_settings.js'), 'utf8'), ctx);

  await ctx.adminActions.openAuditLogsModal();
  assert.strictEqual(byId.get('auditLogsTotalBadge').textContent, '1 رویداد ثبت‌شده');
  const auditHtml = byId.get('auditLogsListContainer').innerHTML;
  assert.ok(auditHtml.includes('حذف کامل کاربر'));
  assert.ok(!auditHtml.includes('خطا در دریافت لاگ‌ها'));
  // Date/time comes before action badge in RTL, and Admin: sits cleanly LTR on left
  assert.ok(auditHtml.indexOf('num-bidi') < auditHtml.indexOf('badge s-info-soft'));
  assert.ok(auditHtml.includes('dir="ltr">Admin:'));

  await ctx.adminActions.openAuditLogActionPicker();
  assert.ok(byId.get('auditLogActionPickerList').innerHTML.includes('delete_user'));
  ctx.adminActions.selectAuditLogActionFilter('delete_user');
  assert.strictEqual(byId.get('auditLogActionFilter').value, 'delete_user');

  await ctx.adminActions.openSubAdminRoleModal('finance');
  assert.strictEqual(byId.get('subAdminRoleModalTitle').textContent, 'نقش مدیر مالی');

  await ctx.adminActions.openFlashSaleExpiryModal();
  byId.get('flashSaleModalDateInp').value = '2026-12-30';
  byId.get('flashSaleModalTimeInp').value = '23:59';
  ctx.adminActions.stepFlashSaleField('day', 1);
  assert.strictEqual(byId.get('flashSaleModalDateInp').value, '2026-12-31');
  ctx.adminActions.setFlashSaleTimePreset('23:59');
  await ctx.adminActions.confirmFlashSaleExpiryModal();
  assert.strictEqual(byId.get('settingFlashSaleEndsAt').value, '2026-12-31T23:59:00+03:30');
});

test('Overview lazy subtabs and Plans category badges / Flash Sale banner work cleanly', async () => {
  const byId = new Map();
  const mkClassList = (init = []) => {
    const s = new Set(init);
    return {
      add: (...c) => c.forEach(x => s.add(x)),
      remove: (...c) => c.forEach(x => s.delete(x)),
      toggle: (c, f) => (typeof f === 'boolean' ? (f ? s.add(c) : s.delete(c)) : (s.has(c) ? s.delete(c) : s.add(c))),
      contains: c => s.has(c),
    };
  };
  const mkNode = (id, cls = []) => ({
    id,
    value: '',
    innerHTML: '',
    textContent: '',
    innerText: '',
    dataset: {},
    style: {},
    disabled: false,
    classList: mkClassList(cls),
    className: cls.join(' '),
    setAttribute() {},
    getAttribute() { return null; },
    addEventListener() {},
    querySelectorAll: () => [],
  });
  const noop = () => {};

  // 1. Test switchOverviewSubtab in admin_charts.js
  ['sales', 'users', 'traffic'].forEach(t => {
    byId.set(`overviewSubtabBtn_${t}`, mkNode(`overviewSubtabBtn_${t}`, t === 'sales' ? ['is-active'] : []));
    byId.set(`overviewSubtabContent_${t}`, mkNode(`overviewSubtabContent_${t}`, t === 'sales' ? [] : ['hidden']));
  });
  const chartCtx = vm.createContext({
    document: {
      documentElement: { classList: mkClassList(['dark']), dataset: {} },
      getElementById: (id) => (byId.has(id) || byId.set(id, mkNode(id)), byId.get(id)),
      querySelectorAll: () => [],
      addEventListener: noop,
    },
    localStorage: { getItem: () => 'dark', setItem: noop },
    requestAnimationFrame: (fn) => fn(),
    matchMedia: () => ({ matches: false }),
    formatNumber: n => String(n),
    api: {},
    adminActions: {},
    hapticFeedback: noop,
    Intl, Math, Number, String, Boolean, Array, Object, Date, JSON, RegExp, Error, Set,
    setTimeout: () => 0, clearTimeout: noop,
    console: { log: noop, warn: noop, error: noop, debug: noop },
  });
  chartCtx.window = chartCtx; chartCtx.globalThis = chartCtx; chartCtx.self = chartCtx;
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/admin_charts.js'), 'utf8'), chartCtx);

  await chartCtx.switchOverviewSubtab('traffic');
  assert.strictEqual(byId.get('overviewSubtabContent_sales').classList.contains('hidden'), true);
  assert.strictEqual(byId.get('overviewSubtabContent_traffic').classList.contains('hidden'), false);
  assert.strictEqual(byId.get('overviewSubtabBtn_traffic').classList.contains('is-active'), true);

  // 2. Test admin_plans.js planCountBadges, bulkBar & Flash Sale banner
  const plansById = new Map();
  const planCtx = vm.createContext({
    document: {
      documentElement: { classList: mkClassList(['dark']), dataset: {} },
      getElementById: (id) => (plansById.has(id) || plansById.set(id, mkNode(id, ['hidden'])), plansById.get(id)),
      querySelectorAll: () => [],
      addEventListener: noop,
    },
    api: {
      async getAdminRemnawaveSquads() { return { ok: true, squads: [] }; },
      async getAdminPlans() {
        return {
          ok: true,
          plans: [
            { id: 1, name: 'VIP 30G', price: 90000, duration_days: 30, traffic_gb: 30, is_active: true, badge: 'vip' },
            { id: 2, name: 'Eco 15G', price: 50000, duration_days: 30, traffic_gb: 15, is_active: false, badge: 'economic' },
            { id: 3, name: 'Topup 10G', price: 20000, duration_days: 0, traffic_gb: 10, is_active: true, badge: 'traffic' },
          ],
          flash_sale: { active: true, discount_percent: 30, title: 'تخفیف شبانه', min_gb: 15, ends_at: '2026-12-31T23:59:00+03:30' },
        };
      },
    },
    adminActions: {},
    uiIcon: (k) => `<i>${k}</i>`,
    fmtTraffic: (v) => `${v} GB`,
    formatNumber: n => String(n),
    formatDateToJalali,
    formatLocalizedDate,
    escapeHtml,
    renderFlagHtml: () => 'IR',
    hapticFeedback: noop,
    showToast: noop,
    Intl, Math, Number, String, Boolean, Array, Object, Date, JSON, RegExp, Error,
    setTimeout: () => 0, clearTimeout: noop,
    console: { log: noop, warn: noop, error: noop, debug: noop },
  });
  planCtx.window = planCtx; planCtx.globalThis = planCtx; planCtx.self = planCtx;
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/admin_plans.js'), 'utf8'), planCtx);

  await planCtx.adminActions.fetchAdminPlans();
  assert.strictEqual(plansById.get('planCountBadge_full').textContent, '(2)');
  assert.strictEqual(plansById.get('planCountBadge_traffic').textContent, '(1)');
  assert.strictEqual(plansById.get('adminPlansCategorySummary').textContent, '1 فعال • 1 غیرفعال');
  assert.strictEqual(plansById.get('adminPlansBulkBar').classList.contains('hidden'), false);
  assert.strictEqual(plansById.get('plansFlashSaleBanner').classList.contains('hidden'), false);
  assert.strictEqual(plansById.get('plansFlashSaleBadge').textContent, '30% تخفیف');
  assert.ok(plansById.get('plansFlashSaleMeta').innerHTML.includes('<span dir="ltr" class="inline-block bidi-isolate num-bidi">15 GB</span>'));
});

test('renderUserStatusBadge supports iconOnly mode and prioritizes DISABLED cleanly', () => {
  const mkClassList = (initial = []) => {
    const s = new Set(initial);
    return { add: (...xs) => xs.forEach(c => s.add(c)), remove: (...xs) => xs.forEach(c => s.delete(c)), contains: c => s.has(c) };
  };
  const noop = () => {};
  const badgeCtx = vm.createContext({
    addEventListener: noop,
    removeEventListener: noop,
    location: { origin: 'https://tma.test', href: 'https://tma.test', search: '' },
    navigator: { userAgent: 'Mozilla' },
    document: {
      readyState: 'complete',
      documentElement: { classList: mkClassList(['dark']), dataset: {}, getAttribute: () => null, setAttribute: noop },
      body: { dataset: { styleObsBound: '1' }, querySelectorAll: () => [] },
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener: noop,
    },
    localStorage: { getItem: () => 'fa', setItem: noop },
    Intl, Math, Number, String, Boolean, Array, Object, Date, JSON, RegExp, Error, Map, Set, WeakSet, Promise,
    setTimeout: () => 0, clearTimeout: noop,
    MutationObserver: function () { this.observe = noop; },
    console: { log: noop, warn: noop, error: noop, debug: noop },
  });
  badgeCtx.window = badgeCtx; badgeCtx.globalThis = badgeCtx; badgeCtx.self = badgeCtx;
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/utils.js'), 'utf8'), badgeCtx);
  const bActive = badgeCtx.renderUserStatusBadge({ panel_account: { exists: true, status: 'ACTIVE' } }, { iconOnly: true });
  const bDisabled = badgeCtx.renderUserStatusBadge({ is_disabled: true, panel_account: { exists: true, status: 'DISABLED', remaining_traffic_gb: 0, limit_traffic_gb: 10 } }, { iconOnly: true });
  assert.ok(bActive.includes('badge-success') && bActive.includes('badge-icon-only') && !bActive.includes('pause') && !bActive.includes('<span>'));
  assert.ok(bDisabled.includes('badge-warn') && bDisabled.includes('badge-icon-only') && bDisabled.includes('pause.svg') && !bDisabled.includes('<span>'));
});

test('mediaLightbox supports multi-image prev/next navigation and updates counter/bounds cleanly', () => {
  const mkClassList = (initial = []) => {
    const s = new Set(initial);
    return { add: (...xs) => xs.forEach(c => s.add(c)), remove: (...xs) => xs.forEach(c => s.delete(c)), toggle: (c, f) => (typeof f === 'boolean' ? (f ? s.add(c) : s.delete(c)) : (s.has(c) ? s.delete(c) : s.add(c))), contains: c => s.has(c) };
  };
  const mkEl = (id, cls = []) => ({
    id, src: '', textContent: '', disabled: false, dataset: {},
    classList: mkClassList(cls),
    addEventListener() {}, setAttribute() {}, getAttribute() { return null; }, querySelectorAll: () => [],
  });
  const byId = new Map([
    ['mediaLightboxModal', mkEl('mediaLightboxModal', ['hidden'])],
    ['mediaLightboxImg', mkEl('mediaLightboxImg')],
    ['mediaLightboxViewport', mkEl('mediaLightboxViewport')],
    ['mediaLightboxZoomLabel', mkEl('mediaLightboxZoomLabel')],
    ['mediaLightboxCaption', mkEl('mediaLightboxCaption', ['hidden'])],
    ['mediaLightboxNav', mkEl('mediaLightboxNav', ['hidden'])],
    ['mediaLightboxCounter', mkEl('mediaLightboxCounter')],
    ['mediaLightboxPrevBtn', mkEl('mediaLightboxPrevBtn')],
    ['mediaLightboxNextBtn', mkEl('mediaLightboxNextBtn')],
  ]);
  const appSrc = fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/app.js'), 'utf8');
  const start = appSrc.indexOf('let _mediaLightboxZoomLevel = 0;');
  const end = appSrc.indexOf('let _activeShowcaseCtx = null;');
  const slice = appSrc.slice(start, end);
  const noop = () => {};
  const ctx = vm.createContext({
    $: (id) => byId.get(id) || null,
    document: { addEventListener: noop },
    openModal: (id) => byId.get(id)?.classList.remove('hidden'),
    closeModal: (id) => byId.get(id)?.classList.add('hidden'),
    syncTelegramBackButton: noop,
    hapticFeedback: noop,
    _appIsEn: () => false,
    Number, String, Array, Math,
  });
  ctx.window = ctx;
  vm.runInContext(slice, ctx);

  ctx.openMediaLightbox([
    { url: '/img/1.webp', caption: 'Step 1' },
    { url: '/img/2.webp', caption: 'Step 2' },
    { url: '/img/3.webp', caption: 'Step 3' },
  ], 1);
  assert.strictEqual(byId.get('mediaLightboxNav').classList.contains('hidden'), false);
  assert.strictEqual(byId.get('mediaLightboxCounter').textContent, '2 / 3');
  assert.strictEqual(byId.get('mediaLightboxImg').src, '/img/2.webp');
  assert.strictEqual(byId.get('mediaLightboxPrevBtn').disabled, false);
  assert.strictEqual(byId.get('mediaLightboxNextBtn').disabled, false);

  ctx.stepMediaLightbox(1);
  assert.strictEqual(byId.get('mediaLightboxCounter').textContent, '3 / 3');
  assert.strictEqual(byId.get('mediaLightboxImg').src, '/img/3.webp');
  assert.strictEqual(byId.get('mediaLightboxNextBtn').disabled, true);

  ctx.stepMediaLightbox(-2);
  assert.strictEqual(byId.get('mediaLightboxCounter').textContent, '1 / 3');
  assert.strictEqual(byId.get('mediaLightboxPrevBtn').disabled, true);
});

test('renderAdminHourlyChart builds hourly bar chart with cluster country flags and tooltip', async () => {
  const vm = require('vm');
  const fs = require('fs');
  const path = require('path');
  const mkClassList = (init = []) => {
    const s = new Set(init);
    return { add: (...a) => a.forEach(x => s.add(x)), remove: (...a) => a.forEach(x => s.delete(x)), contains: x => s.has(x), toggle: (x, f) => (f === undefined ? !s.has(x) : f) ? (s.add(x), true) : (s.delete(x), false) };
  };
  const mkNode = (id, cls = []) => ({
    id, value: '', innerText: '', textContent: '', innerHTML: '', dataset: {}, style: {},
    classList: mkClassList(cls), className: cls.join(' '),
    getContext: () => ({}), setAttribute() {}, getAttribute() { return null; }, addEventListener() {}, querySelectorAll: () => [],
  });
  const byId = new Map();
  const noop = () => {};
  let createdCfg = null;
  function MockChart(_ctx, cfg) {
    createdCfg = cfg;
    this.data = cfg.data;
    this.options = cfg.options;
    this.update = noop;
    this.resize = noop;
  }
  MockChart.defaults = { font: {} };
  const flagPlugin = { id: 'barCountryFlags' };
  const ctx = vm.createContext({
    document: {
      documentElement: { classList: mkClassList(['dark']), dataset: {} },
      getElementById: (id) => (byId.has(id) || byId.set(id, mkNode(id)), byId.get(id)),
      querySelectorAll: () => [], addEventListener: noop,
    },
    localStorage: { getItem: () => 'dark', setItem: noop },
    requestAnimationFrame: fn => fn(),
    matchMedia: () => ({ matches: false }),
    Chart: MockChart,
    _barCountryFlagsPlugin: flagPlugin,
    formatNumber: n => String(n),
    fmtTraffic: v => `${v} GB`,
    getCountryInfo: cc => (cc === 'DE' ? { nameFa: 'آلمان' } : { nameFa: 'هلند' }),
    getFlagEmoji: cc => (cc === 'DE' ? '🇩🇪' : '🇳🇱'),
    api: {}, adminActions: {}, hapticFeedback: noop,
    Intl, Math, Number, String, Boolean, Array, Object, Date, JSON, RegExp, Error, Set,
    setTimeout: () => 0, clearTimeout: noop,
    console: { log: noop, warn: noop, error: noop, debug: noop },
  });
  ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/admin_charts.js'), 'utf8'), ctx);

  ctx.renderAdminHourlyChart({
    labels: ['00:00', '01:00'],
    data: [1.5, 0],
    yesterday_data: [0.5, 2.0],
    today_countries: ['DE', null],
    yesterday_countries: ['NL', 'DE'],
    current_hour: 1,
    peak_hour: '00:00',
    yesterday_peak_hour: '01:00',
  });
  assert.strictEqual(createdCfg.type, 'bar');
  assert.strictEqual(createdCfg.plugins.length, 1);
  assert.strictEqual(createdCfg.plugins[0].id, 'barCountryFlags');
  assert.strictEqual(JSON.stringify(createdCfg.options.plugins.barCountryFlags.countries), JSON.stringify(['DE', '']));
  const lblFn = createdCfg.options.plugins.tooltip.callbacks.label;
  const fakeChart = { options: createdCfg.options };
  assert.strictEqual(
    JSON.stringify(lblFn({ raw: 1.5, label: '00:00', dataIndex: 0, chart: fakeChart })),
    JSON.stringify(['ساعت 00:00: 1.5 GB', 'کشور غالب: 🇩🇪 آلمان'])
  );
  assert.strictEqual(lblFn({ raw: 0, label: '01:00', dataIndex: 1, chart: fakeChart }), 'ساعت 01:00: 0 GB');

  ctx.switchHourlyChartDay('yesterday');
  assert.strictEqual(JSON.stringify(createdCfg.options.plugins.barCountryFlags.countries), JSON.stringify(['NL', 'DE']));
  assert.strictEqual(
    JSON.stringify(lblFn({ raw: 2.0, label: '01:00', dataIndex: 1, chart: fakeChart })),
    JSON.stringify(['ساعت 01:00: 2 GB', 'کشور غالب: 🇩🇪 آلمان'])
  );
});

test('toLocalizedMonthName uses Gregorian English names in EN and wallet rate places Toman on right of =', async () => {
  const vm = require('vm');
  const fs = require('fs');
  const path = require('path');

  // 1. Check reports_hub.js month localization & Gregorian leaderboard calendar source
  const rSrc = fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/reports_hub.js'), 'utf8');
  const noop = () => {};
  let enMode = true;
  const rById = new Map();
  const mkRNode = (id) => ({
    id, innerText: '', textContent: '', innerHTML: '', disabled: false, style: {},
    classList: { add: noop, remove: noop, toggle: noop, contains: () => false },
    getContext: () => ({}),
  });
  const rCtx = vm.createContext({
    document: { getElementById: (id) => (rById.has(id) || rById.set(id, mkRNode(id)), rById.get(id)) },
    _appIsEn: () => enMode,
    _appTr: (fa, en) => (enMode ? en : fa),
    isTabVisible: () => true,
    uiIcon: () => '',
    escapeHtml: (s) => String(s),
    fmtTraffic: (v) => `${v} GB`,
    Intl, Math, Number, String, Boolean, Array, Object, Date, JSON, RegExp, Error, Set, Map,
    console: { log: noop, warn: noop, error: noop, debug: noop },
  });
  rCtx.window = rCtx; rCtx.globalThis = rCtx; rCtx.self = rCtx;
  const lbStart = rSrc.indexOf('let currentUserLbMonthIndex = 0;');
  const monthHelperStart = rSrc.indexOf('function _getUserLbCalendarSource()');
  const weekFnStart = rSrc.indexOf('function renderUserLeaderboard(');
  const monthSlice = rSrc.slice(monthHelperStart, rSrc.indexOf('let currentUserLbWeek ='));
  vm.runInContext(`let currentUserLbMonthIndex = 0; let cachedUserLeaderboardData = null;\n${monthSlice}`, rCtx);

  assert.strictEqual(rCtx.toLocalizedMonthName('آذر'), 'December');
  assert.strictEqual(rCtx.toLocalizedMonthName('Azar'), 'December');
  assert.strictEqual(rCtx.toLocalizedMonthName('آبان'), 'November');
  assert.strictEqual(rCtx.toLocalizedMonthName('December'), 'December');
  vm.runInContext(`cachedUserLeaderboardData = {
    available_months: ['آذر', 'آبان'],
    calendar_months: { آذر: {} },
    gregorian_available_months: ['December', 'November'],
    gregorian_months: { December: {}, November: {} },
  };`, rCtx);
  assert.strictEqual(JSON.stringify(rCtx._getUserLbCalendarSource().avail), JSON.stringify(['December', 'November']));
  enMode = false;
  assert.strictEqual(rCtx.toLocalizedMonthName('آذر'), 'آذر');
  assert.strictEqual(JSON.stringify(rCtx._getUserLbCalendarSource().avail), JSON.stringify(['آذر', 'آبان']));
  assert(lbStart === -1 || weekFnStart > monthHelperStart);

  // 2. Check wallet.js live rate format puts Toman on the right side of "=" across TON, TRX, POL
  const wSrc = fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/wallet.js'), 'utf8');
  const wRateEl = { innerHTML: '' };
  const wEstEl = { dir: '', innerText: '', classList: { toggle: noop } };
  const wClarEl = { innerText: '', classList: { toggle: noop } };
  const wBoxEl = { classList: { add: noop, remove: noop } };
  let activeTab = 'crypto';
  const wCtx = vm.createContext({
    document: {
      getElementById: (id) => ({
        topupPrecisionPreview: wBoxEl,
        topupRatePreviewText: wRateEl,
        topupPrecisionEstAmount: wEstEl,
        topupEstimatePreviewText: wEstEl,
        topupPrecisionClarifyText: wClarEl,
        topupSuffixClarifyText: wClarEl,
      })[id] || null,
    },
    storeSettings: { ton_rate_toman: 287299, trx_rate_toman: 18500, pol_rate_toman: 32400 },
    currentTopupTab: 'crypto',
    getActiveTopupTabCurrency: () => activeTab,
    _wIsEn: () => false,
    _wTr: (fa) => fa,
    escapeHtml: (s) => String(s),
    Intl, Math, Number, String, Boolean, Array, Object,
  });
  wCtx.window = wCtx;
  const chainsStart = wSrc.indexOf('const _TOPUP_PRECISION_CHAINS = {');
  const previewStart = wSrc.indexOf('function _updateTopupPrecisionPreview(amt) {');
  const previewEnd = wSrc.indexOf('}', wSrc.indexOf("box.classList.remove('hidden')", previewStart)) + 1;
  const wSlice = `${wSrc.slice(chainsStart, wSrc.indexOf('function _updateTopupAmountValidationHint'))}\n${wSrc.slice(previewStart, previewEnd)}`;
  vm.runInContext(wSlice, wCtx);

  for (const [tab, code, rateStr] of [['crypto', 'TON', '287,299'], ['trx', 'TRX', '18,500'], ['pol', 'POL', '32,400']]) {
    wCtx.currentTopupTab = tab;
    activeTab = tab;
    wCtx._updateTopupPrecisionPreview(500000);
    assert(
      wRateEl.innerHTML.includes(`<span dir="ltr" class="inline-block bidi-isolate num-bidi">1 ${code} = ${rateStr} <span dir="rtl">تومان</span></span>`),
      `Rate HTML mismatch for ${code}: ${wRateEl.innerHTML}`
    );
  }
});

test('initDesktopScrollEnhancers translates vertical wheel to horizontal scroll in RTL and LTR', () => {
  const listeners = {};
  let prevented = false;
  const hStrip = {
    nodeType: 1,
    scrollWidth: 500,
    clientWidth: 250,
    scrollHeight: 36,
    clientHeight: 36,
    _left: 0,
    get scrollLeft() { return this._left; },
    set scrollLeft(v) {
      this._left = Math.max(-250, Math.min(250, Number(v)));
    },
    classList: { contains: (c) => c === 'overflow-x-auto' },
    parentElement: null,
  };
  let dirVal = 'rtl';
  const ctx = vm.createContext({
    window: {
      __remnaDesktopScrollBound: false,
      getComputedStyle: () => ({ overflowX: 'auto', overflowY: 'visible', direction: dirVal }),
    },
    document: {
      documentElement: {},
      addEventListener: (ev, fn) => { listeners[ev] = fn; },
    },
    getComputedStyle: () => ({ overflowX: 'auto', overflowY: 'visible', direction: dirVal }),
    setTimeout,
  });
  const utilsSrc = fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/utils.js'), 'utf8');
  const start = utilsSrc.indexOf('function _findHorizontalScrollTarget(');
  const end = utilsSrc.indexOf('if (typeof window !== \'undefined\' && typeof document !== \'undefined\') {', start);
  vm.runInContext(utilsSrc.slice(start, end), ctx);
  ctx.initDesktopScrollEnhancers();
  assert(typeof listeners.wheel === 'function', 'wheel listener should be registered');

  // RTL: scrolling mouse wheel down moves scrollLeft toward negative end
  prevented = false;
  listeners.wheel({
    ctrlKey: false,
    deltaY: 60,
    deltaX: 0,
    deltaMode: 0,
    target: hStrip,
    preventDefault: () => { prevented = true; },
  });
  assert.strictEqual(hStrip.scrollLeft, -60);
  assert.strictEqual(prevented, true);

  // LTR: scrolling mouse wheel down moves scrollLeft toward positive end
  dirVal = 'ltr';
  hStrip._left = 0;
  prevented = false;
  listeners.wheel({
    ctrlKey: false,
    deltaY: 80,
    deltaX: 0,
    deltaMode: 0,
    target: hStrip,
    preventDefault: () => { prevented = true; },
  });
  assert.strictEqual(hStrip.scrollLeft, 80);
  assert.strictEqual(prevented, true);
});

test('animateCountUpOnce only animates once per signature and updates cleanly on value/locale change', () => {
  const el = {
    textContent: '',
    dataset: {},
  };
  animateCountUpOnce(el, 42, (n) => `${Math.round(n)} روز`, { duration: 0 });
  assert.strictEqual(el.textContent, '42 روز');
  assert.strictEqual(el.dataset.prevAnimVal, '42');
  assert.strictEqual(el.dataset.prevAnimKey, '42|42 روز');

  // Same signature skips redundant DOM write
  el.textContent = 'cached-keep';
  animateCountUpOnce(el, 42, (n) => `${Math.round(n)} روز`, { duration: 400 });
  assert.strictEqual(el.textContent, 'cached-keep');

  // Value change updates cleanly
  animateCountUpOnce(el, 39, (n) => `${Math.round(n)} روز`, { duration: 0 });
  assert.strictEqual(el.textContent, '39 روز');

  // Locale change updates immediately even at identical number
  animateCountUpOnce(el, 39, (n) => `${Math.round(n)} days`, { duration: 400 });
  assert.strictEqual(el.textContent, '39 days');
});

test('triggerMicroAnim toggles and cleans animation class on element', async () => {
  const classes = new Set();
  const el = {
    offsetWidth: 100,
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      contains: (c) => classes.has(c),
    },
  };
  triggerMicroAnim(el, 'value-pop', 25);
  assert.strictEqual(el.classList.contains('value-pop'), true);
  await new Promise((r) => setTimeout(r, 45));
  assert.strictEqual(el.classList.contains('value-pop'), false);
});

test('renderSkeletonCards outputs exact requested shimmer card count', () => {
  const html = renderSkeletonCards(3);
  const matches = html.match(/class="skeleton-card/g) || [];
  assert.strictEqual(matches.length, 3);
  assert(html.includes('skeleton-line'));
});

test('applyStaggerReveal sets progressive 25ms delays up to limit without touching overflow items', () => {
  const mkNode = () => {
    const classes = new Set();
    return {
      style: {},
      classList: {
        add: (c) => classes.add(c),
        contains: (c) => classes.has(c),
      },
    };
  };
  const nodes = [mkNode(), mkNode(), mkNode(), mkNode()];
  const container = { querySelectorAll: () => nodes };
  applyStaggerReveal(container, '.stagger-item', 3);
  assert.strictEqual(nodes[0].style.animationDelay, '0ms');
  assert.strictEqual(nodes[1].style.animationDelay, '25ms');
  assert.strictEqual(nodes[2].style.animationDelay, '50ms');
  assert.strictEqual(nodes[0].classList.contains('stagger-reveal'), true);
  assert.strictEqual(nodes[2].classList.contains('stagger-reveal'), true);
  assert.strictEqual(nodes[3].classList.contains('stagger-reveal'), false);
  assert.strictEqual(nodes[3].style.animationDelay, undefined);
});

test('visual tutorial rich step renderer parses fenced JSON, inline links, and structured code/link', () => {
  const appSrc = fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/app.js'), 'utf8');
  const start = appSrc.indexOf('function _buildTutorialCodeBlockHtml(');
  const end = appSrc.indexOf('function _renderVisualTutorialAccordionsHtml(', start);
  assert(start !== -1 && end !== -1, 'tutorial rich helpers should exist in app.js');
  const ctx = vm.createContext({
    escapeHtml,
    uiIcon: (n) => `<i class="${n}"></i>`,
    _appTr: (fa) => fa,
    window: { safeHttpUrl: (u) => (/^https?:\/\//i.test(String(u || '').trim()) ? String(u).trim() : '') },
  });
  vm.runInContext(appSrc.slice(start, end), ctx);
  const html = ctx._renderTutorialStepRichContent({
    desc: 'این لینک را باز کنید https://dns.quad9.net/dns-query\n```json\n{"mtu": 1400}\n```',
    code: '{"dns": "1.1.1.1"}',
    link: 'https://github.com/hiddify/hiddify-app',
    link_label: 'دانلود کلاینت',
  });
  assert(html.includes('btn-copy-tut-code'), 'should include code copy button');
  assert(html.includes(encodeURIComponent('{"mtu": 1400}')), 'should encode fenced json block');
  assert(html.includes(encodeURIComponent('{"dns": "1.1.1.1"}')), 'should encode structured code field');
  assert(html.includes('btn-open-tut-link') && html.includes('btn-copy-tut-link'), 'should include link open & copy buttons');
  assert(html.includes('https://dns.quad9.net/dns-query') && html.includes('دانلود کلاینت'), 'should render inline and structured links');
});

test('flashSaveFeedback & utils.js unified copy feedback trigger haptic and green check', async () => {
  assert.strictEqual(typeof flashSaveFeedback, 'function');
  const utilsSrc = fs.readFileSync(path.resolve(__dirname, '../../bot/web/static/js/utils.js'), 'utf8');
  assert(utilsSrc.includes('flashCopyIconFeedback(targetBtn, 1500)'), 'copyToClipboard should auto-flash check feedback');
  assert(utilsSrc.includes("triggerMicroAnim(targetBtn, 'copy-ripple', 480)"), 'copyToClipboard should auto-trigger ripple microanim');
  const mockBtn = { nodeType: 1, innerHTML: '<span>Save</span>', dataset: {} };
  flashSaveFeedback(mockBtn, 25);
  assert(mockBtn.innerHTML.includes('check.svg') && mockBtn.innerHTML.includes('text-emerald-500'));
  await new Promise(resolve => setTimeout(resolve, 50));
  assert.strictEqual(mockBtn.innerHTML, '<span>Save</span>');
});

test('chart bar, leaderboard top1 and self color setters execute at module scope and persist swatches', () => {
  const appSrc = fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/app.js'), 'utf8');
  const start = appSrc.indexOf('const _CHART_COLOR_GROUPS = [');
  const end = appSrc.indexOf('window.setUserIconPack = function(', start);
  assert(start !== -1 && end !== -1, 'chart color group helpers should be outside _syncUserAppearanceControls');
  assert(start < appSrc.indexOf('function _syncUserAppearanceControls('), '_CHART_COLOR_GROUPS must precede _syncUserAppearanceControls');
  const store = new Map();
  const makeSwatch = (group, key) => {
    const classes = new Set();
    const attrs = { 'data-color-group': group, 'data-color-key': key };
    return {
      getAttribute: (k) => attrs[k] ?? null,
      setAttribute: (k, v) => { attrs[k] = String(v); },
      classList: {
        toggle: (c, force) => (force ? classes.add(c) : classes.delete(c)),
        contains: (c) => classes.has(c),
      },
    };
  };
  const swatches = [
    makeSwatch('bar', 'ocean'), makeSwatch('bar', 'emerald'),
    makeSwatch('top1', 'amber'), makeSwatch('top1', 'rose'),
    makeSwatch('me', 'emerald'), makeSwatch('me', 'cyan'),
  ];
  const els = {
    userChartBarColorSubtext: { innerText: '' },
    userChartTop1ColorSubtext: { innerText: '' },
    userChartMeColorSubtext: { innerText: '' },
  };
  const noopCls = { toggle() {}, add() {}, remove() {} };
  const ctx = vm.createContext({
    localStorage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)) },
    $: (id) => els[id] || null,
    _appIsEn: () => false,
    _appTr: (fa) => fa,
    getUserFont: () => 'vazirmatn',
    isChartBarFlagsEnabled: () => true,
    _applySegmentedPillState: () => {},
    isTabVisible: () => false,
    _dirtyTabs: { reports: false },
    showToast: () => {},
    document: {
      documentElement: { classList: noopCls },
      querySelectorAll: (sel) => {
        const m = sel.match(/data-color-group="([^"]+)"/);
        return m ? swatches.filter((s) => s.getAttribute('data-color-group') === m[1]) : [];
      },
    },
    window: { hapticFeedback: () => {}, playSubtleSound: () => {} },
  });
  vm.runInContext(appSrc.slice(start, end), ctx);
  ctx.window.setUserChartBarColor('emerald');
  ctx.window.setUserChartTop1Color('rose');
  ctx.window.setUserChartMeColor('cyan');
  assert.strictEqual(store.get('remna_chart_bar_color'), 'emerald');
  assert.strictEqual(store.get('remna_chart_top1_color'), 'rose');
  assert.strictEqual(store.get('remna_chart_me_color'), 'cyan');
  assert(els.userChartBarColorSubtext.innerText.includes('سبز زمردی'));
  assert(els.userChartTop1ColorSubtext.innerText.includes('یاقوتی رز'));
  assert(els.userChartMeColorSubtext.innerText.includes('فیروزه‌ای'));
  assert.strictEqual(swatches[1].classList.contains('ring-2'), true);
  assert.strictEqual(swatches[3].classList.contains('ring-2'), true);
  assert.strictEqual(swatches[5].classList.contains('ring-2'), true);
});

test('icons.js defaults to telegram pack and resolves new semantic icons cleanly', () => {
  const iconsSrc = fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/icons.js'), 'utf8');
  const win = {};
  const ctx = vm.createContext({
    localStorage: { getItem: () => null },
    window: win,
  });
  vm.runInContext(iconsSrc, ctx);
  assert.strictEqual(win.getUserIconPack(), 'telegram');
  assert(win.resolveUiIconSrc('medal_gold').startsWith('/static/img/icons/telegram/medal-gold.svg'));
  assert(win.resolveUiIconSrc('close').includes('telegram/close.svg?v=tg5'));
  assert(win.resolveUiIconSrc('email').startsWith('/static/img/icons/telegram/email.svg'));
  assert(win.resolveUiIconSrc('tv').startsWith('/static/img/icons/telegram/tv.svg'));

  // Solid CTA button uses telegram/mono glyph while modal-close stays full squircle
  const ctaAttrs = { src: '/static/img/icons/zap.svg?v=fl2' };
  const closeAttrs = { src: '/static/img/icons/close.svg?v=fl2' };
  const ctaImg = {
    tagName: 'IMG',
    classList: { contains: () => false },
    getAttribute: (k) => ctaAttrs[k] ?? null,
    setAttribute: (k, v) => { ctaAttrs[k] = v; },
    closest: (sel) => sel.includes('.btn-primary'),
  };
  const closeImg = {
    tagName: 'IMG',
    classList: { contains: () => false },
    getAttribute: (k) => closeAttrs[k] ?? null,
    setAttribute: (k, v) => { closeAttrs[k] = v; },
    closest: (sel) => sel.includes('.modal-close-btn'),
  };
  win.applyIconPackToRoot({ querySelectorAll: () => [ctaImg, closeImg] });
  assert(ctaAttrs.src.includes('/icons/telegram/mono/zap.svg?v=tg5'));
  assert(closeAttrs.src.includes('/icons/telegram/close.svg?v=tg5'));
});

test('renderSmartRenewalAdvisor hides custom button when suggested GB is below custom_plan min_gb', () => {
  const engSrc = fs.readFileSync(path.resolve(__dirname, '../..', 'bot/web/static/js/engagement.js'), 'utf8');
  const box = { innerHTML: '', classList: { add() {}, remove() {} } };
  const ctx = vm.createContext({
    URLSearchParams,
    location: { search: '' },
    document: { getElementById: (id) => (id === 'smartRenewalAdvisorBox' ? box : null) },
    escapeHtml,
    uiIcon: (n) => `<i class="${n}"></i>`,
    getAppLanguage: () => 'fa',
    fmtTraffic: (v) => `${v} GB`,
    window: { addEventListener() {}, location: { search: '' } },
  });
  ctx.global = ctx;
  ctx.window = ctx;
  vm.runInContext(engSrc, ctx);
  ctx.renderEngagementFeatures({
    has_active_sub: true,
    custom_plan_settings: { enabled: true, squad_authorized: true, min_gb: 200, max_gb: 500, min_days: 15, max_days: 180 },
    active_sub: { burn_rate: { advisor: { title: 't', summary: 's', cta_label: 'go', recommended_gb: 80, recommended_days: 30, can_apply_custom: false } } },
    quests: { items: [] },
    active_giveaways: [],
  });
  assert(!box.innerHTML.includes('applySmartRenewalAdvisor'), 'should hide custom CTA when recommended_gb < min_gb');
  ctx.renderEngagementFeatures({
    has_active_sub: true,
    custom_plan_settings: { enabled: true, squad_authorized: true, min_gb: 200, max_gb: 500, min_days: 15, max_days: 180 },
    active_sub: { burn_rate: { advisor: { title: 't', summary: 's', cta_label: 'go', recommended_gb: 240, recommended_days: 30, can_apply_custom: true } } },
    quests: { items: [] },
    active_giveaways: [],
  });
  assert(box.innerHTML.includes('applySmartRenewalAdvisor'), 'should show custom CTA when recommended_gb >= min_gb');
});

test('personalization: gb_only unit format, haptic profiles, and formatDeviceKindLabel work cleanly', () => {
  const store = {};
  global.localStorage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
  };
  let calls = [];
  global.window = {
    isAppEn: () => false,
    Telegram: {
      WebApp: {
        HapticFeedback: {
          impactOccurred: (lvl) => calls.push(`impact:${lvl}`),
          selectionChanged: () => calls.push('selection'),
          notificationOccurred: (t) => calls.push(`notify:${t}`),
        },
      },
    },
  };
  try {
    // 1. unit_format = auto -> TB, gb_only -> stays GB
    assert.strictEqual(fmtTraffic(2048, { html: false }), '2 TB');
    store.user_unit_format = 'gb_only';
    assert.strictEqual(fmtTraffic(2048, { html: false }), '2048 GB');
    assert.strictEqual(fmtTraffic('1.5 TB', { html: false }), '1536 GB');

    // 2. haptic_profile filtering
    hapticFeedback('selection');
    hapticFeedback('success');
    assert.deepStrictEqual(calls, ['selection', 'notify:success']);

    calls = [];
    store.user_haptic_profile = 'important';
    hapticFeedback('selection');
    hapticFeedback('light');
    hapticFeedback('impact');
    assert.deepStrictEqual(calls, ['impact:medium']);

    calls = [];
    store.user_haptic_profile = 'off';
    hapticFeedback('success');
    assert.deepStrictEqual(calls, []);
  } finally {
    delete global.window;
    delete global.localStorage;
  }
});

test('iOS 26 Liquid Glass syncSlidingNavIndicator & chrome colors work across classic/glass and light/dark', () => {
  let surface = 'glass';
  const navClasses = new Set();
  const indClasses = new Set();
  const activeBtn = { getBoundingClientRect: () => ({ left: 112, width: 76 }) };
  const nav = {
    clientLeft: 1,
    classList: { add: (c) => navClasses.add(c) },
    querySelector: () => activeBtn,
    getBoundingClientRect: () => ({ left: 10, width: 380 }),
  };
  const ind = {
    style: {},
    dataset: {},
    offsetWidth: 76,
    classList: { add: (c) => indClasses.add(c), remove: (c) => indClasses.delete(c) },
  };
  const prevDoc = global.document;
  global.document = {
    documentElement: { getAttribute: (k) => (k === 'data-surface' ? surface : null) },
    getElementById: (id) => (id === 'navBottom' ? nav : id === 'bottomNavIndicator' ? ind : null),
  };
  try {
    // Glass mode: full-width sliding lens
    syncSlidingNavIndicator('navBottom', 'bottomNavIndicator');
    assert.strictEqual(ind.style.width, '76px');
    assert.strictEqual(ind.style.transform, 'translate3d(101px, 0, 0)');
    assert.ok(navClasses.has('has-sliding-indicator'));

    // Moving to another tab triggers morph animation class
    activeBtn.getBoundingClientRect = () => ({ left: 188, width: 76 });
    syncSlidingNavIndicator('navBottom', 'bottomNavIndicator');
    assert.strictEqual(ind.style.transform, 'translate3d(177px, 0, 0)');
    assert.ok(indClasses.has('is-morphing'));
    clearTimeout(ind._morphTimer);

    // Classic mode: resets inline width and centers 28px bar
    surface = '';
    syncSlidingNavIndicator('navBottom', 'bottomNavIndicator');
    assert.strictEqual(ind.style.width, '');
    assert.strictEqual(ind.style.transform, 'translate3d(201px, 0, 0)');

    // Glass Dark & Light chrome color sync
    surface = 'glass';
    const tgCalls = {};
    const mockTg = {
      setHeaderColor: (c) => { tgCalls.h = c; },
      setBackgroundColor: (c) => { tgCalls.b = c; },
      setBottomBarColor: (c) => { tgCalls.bot = c; },
    };
    syncTelegramChromeColors(false, mockTg);
    assert.strictEqual(tgCalls.h, '#050811');
    assert.strictEqual(tgCalls.b, '#060a14');
    syncTelegramChromeColors(true, mockTg);
    assert.strictEqual(tgCalls.h, '#cfdcf0');
    assert.strictEqual(tgCalls.b, '#cfdcf0');
  } finally {
    if (prevDoc === undefined) delete global.document;
    else global.document = prevDoc;
  }
});

test('registerEscapeHandler dispatches by descending priority and unregisters cleanly', () => {
  const calls = [];
  let stopped = false;
  const fakeEvent = { key: 'Escape', stopPropagation: () => { stopped = true; } };

  registerEscapeHandler('test_low', () => { calls.push('low'); return true; }, { priority: 10 });
  registerEscapeHandler('test_high_noop', () => { calls.push('high_noop'); return false; }, { priority: 100 });
  registerEscapeHandler('test_mid', () => { calls.push('mid'); return true; }, { priority: 50 });

  assert.strictEqual(_dispatchEscapeHandlers(fakeEvent), true);
  assert.deepStrictEqual(calls, ['high_noop', 'mid']);
  assert.strictEqual(stopped, true);

  // Overwriting by same id replaces handler idempotently
  calls.length = 0;
  stopped = false;
  registerEscapeHandler('test_mid', () => { calls.push('mid_v2'); return false; }, { priority: 50 });
  assert.strictEqual(_dispatchEscapeHandlers(fakeEvent), true);
  assert.deepStrictEqual(calls, ['high_noop', 'mid_v2', 'low']);

  // Non-function handler unregisters entry
  calls.length = 0;
  registerEscapeHandler('test_low', null);
  registerEscapeHandler('test_mid', null);
  registerEscapeHandler('test_high_noop', null);
  assert.strictEqual(_dispatchEscapeHandlers(fakeEvent), false);
  assert.deepStrictEqual(calls, []);
});

(async () => {
  for (const t of testsQueue) {
    try {
      await t.fn();
      passCount++;
      console.log(`  ✓ ${t.name}`);
    } catch (err) {
      console.error(`  ✗ ${t.name}:`, err.message);
      process.exit(1);
    }
  }
  console.log(`\nAll ${passCount} tests passed successfully!`);
})();
