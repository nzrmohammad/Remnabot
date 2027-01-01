/**
 * RemnaStore Pro - Wallet & Topup Logic
 */

function formatCardNumberDisplay(num) {
  if (!num) return '---- ---- ---- ----';
  const clean = String(num).replace(/\D/g, '');
  if (!clean || clean.length < 4) return String(num);
  return clean.replace(/(\d{4})(?=\d)/g, '$1 ');
}

function renderBluCardNumber(el, num) {
  if (!el) return;
  const clean = String(num || '').replace(/\D/g, '');
  const isGraphic = el.id === 'graphicCardNumberDisplay' || Boolean(el.closest && el.closest('.blu-card-perspective-box'));
  if (clean.length === 16) {
    if (isGraphic) {
      el.innerHTML = `<span class="tracking-wide font-black text-white">${clean.slice(0, 4)}</span>&nbsp;<span class="tracking-wide font-black text-white">${clean.slice(4, 8)}</span>&nbsp;<span class="tracking-wide font-black text-white">${clean.slice(8, 12)}</span>&nbsp;<span class="tracking-wide font-black text-white">${clean.slice(12, 16)}</span>`;
    } else {
      el.innerHTML = `<span class="tracking-wide font-black">${clean.slice(0, 4)}</span>&nbsp;<span class="tracking-wide font-black">${clean.slice(4, 8)}</span>&nbsp;<span class="tracking-wide font-black">${clean.slice(8, 12)}</span>&nbsp;<span class="tracking-wide font-black">${clean.slice(12, 16)}</span>`;
    }
  } else {
    el.innerText = formatCardNumberDisplay(num);
  }
}

window.flipBluCard = function(el) {
  if (!el) return;
  const flipper = el.classList.contains('blu-card-flipper') ? el : (el.querySelector('.blu-card-flipper') || el);
  flipper.classList.toggle('is-flipped');
  if (window.hapticFeedback) window.hapticFeedback('impact');
};

function generateUserCardVerticalCode(tgId) {
  const seed = String(tgId || '987654321');
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789';
  let hash = 0;
  for (let i = 0; i < seed.length; i++) {
    hash = (hash * 31 + seed.charCodeAt(i)) & 0xffffffff;
  }
  const parts = [];
  for (let block = 0; block < 12; block++) {
    let part = '';
    for (let c = 0; c < 4; c++) {
      hash = (hash * 1664525 + 1013904223) & 0xffffffff;
      part += alphabet[Math.abs(hash) % alphabet.length];
    }
    parts.push(part);
  }
  return parts.join(' ');
}

window.flipUserWalletCard = function(el) {
  if (!el) return;
  const flipper = el.classList.contains('user-wallet-card-flipper')
    ? el
    : (el.querySelector('.user-wallet-card-flipper') || el);
  flipper.style.transform = '';
  flipper.classList.toggle('is-flipped');
  if (window.hapticFeedback) window.hapticFeedback('impact');
  if (typeof window.playSubtleSound === 'function') window.playSubtleSound('flip');
};

function _wIsEn() {
  return typeof window !== 'undefined' && (Boolean(window.isAppEn?.()) || window.getAppLanguage?.() === 'en');
}
function _wTr(fa, en) {
  return (typeof window !== 'undefined' && typeof window.trText === 'function')
    ? window.trText(fa, en)
    : (_wIsEn() ? en : fa);
}

const _VALID_WALLET_CURRENCIES = ['toman', 'ton', 'usdt', 'trx', 'pol', 'bnb', 'doge', 'sol', 'xrp', 'xlm', 'stars'];

const WALLET_CURRENCY_OPTIONS = [
  { id: 'toman', name: 'تومان (IRT)', nameEn: 'Toman (IRT)', desc: 'واحد پایه پولی ایران (پیش‌فرض سامانه ⭐)', descEn: 'Iranian Toman currency', icon: '/static/img/icons/coins.svg?v=fl2' },
  { id: 'ton', name: 'تون (TON)', nameEn: 'Toncoin (TON)', desc: 'شبکه بلاکچین تلگرام The Open Network', descEn: 'Telegram The Open Network blockchain (Default ⭐)', icon: '/static/img/icons/ton.svg?v=fl2' },
  { id: 'usdt', name: 'تتر (USDT)', nameEn: 'Tether (USDT)', desc: 'استیبل‌کوین دلاری تتر معادل دلار آمریکا', descEn: 'USD-pegged Tether stablecoin equivalent', icon: '/static/img/icons/credit-card.svg?v=fl2' },
  { id: 'trx', name: 'ترون (TRX)', nameEn: 'TRON (TRX)', desc: 'ارز دیجیتال شبکه پرسرعت TRON', descEn: 'Fast & low-fee TRON network token', icon: '/static/img/icons/tron.svg?v=fl2' },
  { id: 'pol', name: 'پالیگان (POL / MATIC)', nameEn: 'Polygon (POL / MATIC)', desc: 'ارز دیجیتال اکوسیستم و شبکه Polygon', descEn: 'Polygon network ecosystem token', icon: '/static/img/icons/polygon.svg?v=fl2' },
  { id: 'bnb', name: 'بایننس کوین (BNB)', nameEn: 'BNB (BSC BEP-20)', desc: 'ارز بومی شبکه بایننس اسمارت چین (BSC)', descEn: 'Native BNB Smart Chain token', icon: '/static/img/icons/bnb.svg?v=fl2' },
  { id: 'doge', name: 'دوج‌کوین (DOGE)', nameEn: 'Dogecoin (DOGE)', desc: 'رمزارز شبکه اصلی دوج‌کوین', descEn: 'Dogecoin mainnet cryptocurrency', icon: '/static/img/icons/doge.svg?v=fl2' },
  { id: 'sol', name: 'سولانا (SOL)', nameEn: 'Solana (SOL)', desc: 'رمزارز فوق‌پرسرعت شبکه سولانا', descEn: 'High-speed Solana mainnet token', icon: '/static/img/icons/sol.svg?v=fl2' },
  { id: 'xrp', name: 'ریپل (XRP)', nameEn: 'Ripple (XRP)', desc: 'رمزارز سریع شبکه ریپل (XRP Ledger)', descEn: 'Ultra-fast XRP Ledger native currency', icon: '/static/img/icons/xrp.svg?v=fl2' },
  { id: 'xlm', name: 'استلار (XLM)', nameEn: 'Stellar (XLM)', desc: 'رمزارز کم‌کارمزد شبکه استلار (Lumens)', descEn: 'Fast & low-fee Stellar Lumens currency', icon: '/static/img/icons/xlm.svg?v=fl2' },
  { id: 'stars', name: 'ستاره تلگرام (Stars ⭐️)', nameEn: 'Telegram Stars ⭐️', desc: 'اعتبار رسمی ستاره‌های درون‌برنامه‌ای تلگرام', descEn: 'Official Telegram in-app Stars balance', icon: '/static/img/icons/star.svg?v=fl2' },
];

const _EXTRA_CHAIN_CONFIGS = {
  BNB: {
    code: 'BNB',
    slug: 'bnb',
    tab: 'bnb',
    viewId: 'topupBnbView',
    tabBtnId: 'topupMethodBnbBtn',
    emoji: '🟡',
    icon: '/static/img/icons/bnb.svg?v=fl2',
    nameFa: 'بایننس کوین (BNB)',
    nameEn: 'BNB (BSC)',
    introFa: 'پرداخت مستقیم بایننس کوین (BNB) روی شبکه بایننس اسمارت چین (BEP-20)',
    introEn: 'Direct BNB transfer on BNB Smart Chain (BEP-20)',
    amountField: 'amount_bnb',
    rateField: 'bnb_rate_toman',
    enabledField: 'bnb_enabled',
    decimals: 5,
    borderCls: 'border-amber-500/40',
    accentTextCls: 'text-amber-500 dark:text-amber-300',
    addrTextCls: 'text-amber-700 dark:text-amber-300',
    guideBorderCls: 'border-amber-500/20',
    markerCls: 'marker:text-amber-400',
    directPayType: 'metamask_bsc',
    directBtnFa: 'پرداخت مستقیم با متامسک (BSC)',
    directBtnEn: 'Pay Directly with MetaMask (BSC)',
    hashLabelFa: 'شناسه تراکنش یا هش (TxHash):',
    hashLabelEn: 'Transaction Hash (TxHash):',
    hashPlaceholderFa: 'هش تراکنش (0x) پس از انتقال',
    hashPlaceholderEn: 'Paste TxHash (0x...) after transfer',
    createApi: (amt) => window.api.createBnbInvoice(amt),
    verifyApi: (id, tx) => window.api.verifyBnbInvoice(id, tx),
    guidesFa: [
      '<b>شبکه مجاز (BSC BEP-20):</b> انتقال باید منحصراً روی شبکه <b>BNB Smart Chain (شناسه زنجیره 56)</b> انجام شود. ارسال روی شبکه Beacon (BEP-2) یا اتریوم باعث عدم شناسایی می‌شود!',
      '<b>مبلغ دقیق:</b> لطفاً رقم نمایش داده‌شده با 5 رقم اعشار را دقیقاً انتقال دهید.',
      '<b>روش پرداخت:</b> می‌توانید با کلیک روی دکمه متامسک پرداخت را انجام دهید یا هش (TxHash) را در کادر بالا وارد نمایید.',
    ],
    guidesEn: [
      '<b>Supported Network:</b> Transfer strictly via <b>BNB Smart Chain (BSC BEP-20 / Chain ID 56)</b>.',
      '<b>Exact Amount:</b> Send the exact 5-decimal BNB amount displayed above.',
      '<b>Verification:</b> Pay directly with MetaMask or paste your 0x TxHash above.',
    ],
  },
  DOGE: {
    code: 'DOGE',
    slug: 'doge',
    tab: 'doge',
    viewId: 'topupDogeView',
    tabBtnId: 'topupMethodDogeBtn',
    emoji: '🐕',
    icon: '/static/img/icons/doge.svg?v=fl2',
    nameFa: 'دوج‌کوین (DOGE)',
    nameEn: 'Dogecoin (DOGE)',
    introFa: 'پرداخت مستقیم دوج‌کوین (DOGE) روی شبکه اصلی Dogecoin با تایید آن‌چین',
    introEn: 'Direct Dogecoin (DOGE) payment on Dogecoin Mainnet',
    amountField: 'amount_doge',
    rateField: 'doge_rate_toman',
    enabledField: 'doge_enabled',
    decimals: 4,
    borderCls: 'border-yellow-500/40',
    accentTextCls: 'text-yellow-600 dark:text-yellow-300',
    addrTextCls: 'text-yellow-700 dark:text-yellow-300',
    guideBorderCls: 'border-yellow-500/20',
    markerCls: 'marker:text-yellow-400',
    directPayType: 'none',
    hashLabelFa: 'شناسه تراکنش (TxID):',
    hashLabelEn: 'Transaction ID (TxID):',
    hashPlaceholderFa: 'کد یا شناسه تراکنش (TxID) پس از واریز',
    hashPlaceholderEn: 'Paste Dogecoin TxID after transfer',
    createApi: (amt) => window.api.createDogeInvoice(amt),
    verifyApi: (id, tx) => window.api.verifyDogeInvoice(id, tx),
    guidesFa: [
      '<b>شبکه مجاز (Dogecoin Mainnet):</b> انتقال باید فقط روی شبکه اصلی <b>Dogecoin</b> انجام شود (نه نسخه BEP-20 یا ERC-20).',
      '<b>مبلغ دقیق:</b> لطفاً دقیقاً رقم اعشاری فاکتور را (بدون کسر کارمزد صرافی از مبلغ) واریز نمایید.',
      '<b>تایید شبکه:</b> پس از دریافت اولین تاییدیه بلاکچین (~1 دقیقه)، دکمه بررسی وضعیت اعتبار شما را شارژ می‌کند.',
    ],
    guidesEn: [
      '<b>Supported Network:</b> Send native <b>DOGE on Dogecoin Mainnet</b> only (not BEP-20/ERC-20).',
      '<b>Exact Amount:</b> Transfer the exact decimal amount shown (excluding withdrawal fee).',
      '<b>Confirmation:</b> Tap Check Status once confirmed on chain (~1 min).',
    ],
  },
  SOL: {
    code: 'SOL',
    slug: 'sol',
    tab: 'sol',
    viewId: 'topupSolView',
    tabBtnId: 'topupMethodSolBtn',
    emoji: '🟣',
    icon: '/static/img/icons/sol.svg?v=fl2',
    nameFa: 'سولانا (SOL)',
    nameEn: 'Solana (SOL)',
    introFa: 'پرداخت فوق‌سریع سولانا (SOL) روی شبکه Solana با پشتیبانی از Phantom و Solflare',
    introEn: 'Fast native SOL payment on Solana Mainnet',
    amountField: 'amount_sol',
    rateField: 'sol_rate_toman',
    enabledField: 'sol_enabled',
    decimals: 5,
    borderCls: 'border-teal-500/40',
    accentTextCls: 'text-teal-500 dark:text-teal-300',
    addrTextCls: 'text-teal-700 dark:text-teal-300',
    guideBorderCls: 'border-teal-500/20',
    markerCls: 'marker:text-teal-400',
    directPayType: 'solana_pay',
    directBtnFa: 'پرداخت مستقیم با ولت سولانا (Phantom / Solflare)',
    directBtnEn: 'Pay via Solana Wallet (Solana Pay)',
    hashLabelFa: 'امضا یا شناسه تراکنش (Signature):',
    hashLabelEn: 'Transaction Signature:',
    hashPlaceholderFa: 'کد Signature تراکنش پس از واریز',
    hashPlaceholderEn: 'Paste Solana transaction signature',
    createApi: (amt) => window.api.createSolInvoice(amt),
    verifyApi: (id, tx) => window.api.verifySolInvoice(id, tx),
    guidesFa: [
      '<b>شبکه مجاز (Solana):</b> فقط ارز بومی <b>SOL</b> را روی شبکه اصلی <b>Solana</b> انتقال دهید.',
      '<b>مبلغ دقیق:</b> لطفاً رقم دقیق 5 رقم اعشار نمایش‌داده‌شده را ارسال کنید.',
      '<b>تایید آنی:</b> پس از ارسال از Phantom / TrustWallet / صرافی، کد Signature تراکنش را اینجا وارد کرده و بررسی وضعیت را بزنید.',
    ],
    guidesEn: [
      '<b>Supported Network:</b> Native <b>SOL on Solana Mainnet</b> only.',
      '<b>Exact Amount:</b> Send the exact 5-decimal SOL amount shown above.',
      '<b>Instant Verification:</b> Paste the Solana transaction Signature and tap Check Status.',
    ],
  },
  XRP: {
    code: 'XRP',
    slug: 'xrp',
    tab: 'xrp',
    viewId: 'topupXrpView',
    tabBtnId: 'topupMethodXrpBtn',
    emoji: '💧',
    icon: '/static/img/icons/xrp.svg?v=fl2',
    nameFa: 'ریپل (XRP)',
    nameEn: 'Ripple (XRP)',
    introFa: 'پرداخت آنی ریپل (XRP) روی شبکه اصلی XRP Ledger با تایید 3 ثانیه‌ای',
    introEn: 'Instant XRP payment on XRP Ledger Mainnet',
    amountField: 'amount_xrp',
    rateField: 'xrp_rate_toman',
    enabledField: 'xrp_enabled',
    decimals: 4,
    borderCls: 'border-sky-500/40',
    accentTextCls: 'text-sky-500 dark:text-sky-300',
    addrTextCls: 'text-sky-700 dark:text-sky-300',
    guideBorderCls: 'border-sky-500/20',
    markerCls: 'marker:text-sky-400',
    directPayType: 'none',
    hashLabelFa: 'شناسه تراکنش (TxID / Hash):',
    hashLabelEn: 'Transaction Hash (TxID):',
    hashPlaceholderFa: 'کد هش تراکنش 64 رقمی ریپل پس از واریز',
    hashPlaceholderEn: 'Paste 64-char XRPL TxHash after transfer',
    createApi: (amt) => window.api.createXrpInvoice(amt),
    verifyApi: (id, tx) => window.api.verifyXrpInvoice(id, tx),
    guidesFa: [
      '<b>شبکه مجاز (XRP Ledger):</b> فقط ارز بومی <b>XRP</b> را روی شبکه اصلی <b>Ripple (XRPL)</b> ارسال کنید (نه BEP-20/ERC-20).',
      '<b>تگ مقصد (Destination Tag):</b> نیازی به وارد کردن Tag نیست و می‌توانید آن را خالی بگذارید؛ سیستم مبلغ را از روی 4 رقم اعشار تشخیص می‌دهد.',
      '<b>مبلغ دقیق:</b> رقم 4 رقم اعشار نمایش‌داده‌شده را دقیقاً (بدون کسر کارمزد از مبلغ) واریز و سپس TxID را ثبت کنید.',
    ],
    guidesEn: [
      '<b>Supported Network:</b> Native <b>XRP on XRP Ledger (XRPL)</b> only (not BEP-20/ERC-20).',
      '<b>Destination Tag:</b> No Tag is required — leave it blank; your invoice matches by its unique 4-decimal XRP amount.',
      '<b>Exact Amount:</b> Send the exact 4-decimal XRP amount shown above, then paste TxID.',
    ],
  },
  XLM: {
    code: 'XLM',
    slug: 'xlm',
    tab: 'xlm',
    viewId: 'topupXlmView',
    tabBtnId: 'topupMethodXlmBtn',
    emoji: '🚀',
    icon: '/static/img/icons/xlm.svg?v=fl2',
    nameFa: 'استلار (XLM)',
    nameEn: 'Stellar (XLM)',
    introFa: 'پرداخت سریع و فوق‌کم‌کارمزد استلار (XLM) روی شبکه Stellar Lumens',
    introEn: 'Fast & low-fee XLM payment on Stellar Mainnet',
    amountField: 'amount_xlm',
    rateField: 'xlm_rate_toman',
    enabledField: 'xlm_enabled',
    decimals: 4,
    borderCls: 'border-indigo-500/40',
    accentTextCls: 'text-indigo-500 dark:text-indigo-300',
    addrTextCls: 'text-indigo-700 dark:text-indigo-300',
    guideBorderCls: 'border-indigo-500/20',
    markerCls: 'marker:text-indigo-400',
    directPayType: 'none',
    hashLabelFa: 'شناسه تراکنش (TxHash):',
    hashLabelEn: 'Transaction Hash (TxHash):',
    hashPlaceholderFa: 'کد هش تراکنش 64 رقمی استلار پس از انتقال',
    hashPlaceholderEn: 'Paste 64-char Stellar TxHash after transfer',
    createApi: (amt) => window.api.createXlmInvoice(amt),
    verifyApi: (id, tx) => window.api.verifyXlmInvoice(id, tx),
    guidesFa: [
      '<b>شبکه مجاز (Stellar Network):</b> فقط ارز بومی <b>XLM</b> را روی شبکه اصلی <b>Stellar</b> انتقال دهید.',
      '<b>ممو (Memo):</b> نیازی به Memo نیست و می‌توانید خالی بگذارید؛ فاکتور شما به‌صورت خودکار از روی 4 رقم اعشار مبلغ شناسایی می‌شود.',
      '<b>مبلغ دقیق:</b> لطفاً رقم 4 رقم اعشار فاکتور را دقیقاً ارسال کرده و کد هش را در کادر بالا بررسی نمایید.',
    ],
    guidesEn: [
      '<b>Supported Network:</b> Native <b>XLM on Stellar Mainnet</b> only.',
      '<b>Memo:</b> No Memo is required — leave it blank; matching is done via exact 4-decimal XLM amount.',
      '<b>Exact Amount:</b> Transfer the exact 4-decimal XLM amount shown above, then paste TxHash.',
    ],
  },
};

const _extraChainState = {
  BNB: { invoice: null, interval: null },
  DOGE: { invoice: null, interval: null },
  SOL: { invoice: null, interval: null },
  XRP: { invoice: null, interval: null },
  XLM: { invoice: null, interval: null },
};

window.getDefaultWalletCurrency = function() {
  if (typeof window.getDefaultDisplayCurrency === 'function') {
    return window.getDefaultDisplayCurrency();
  }
  return _wIsEn() ? 'ton' : 'toman';
};

window.getEffectiveWalletCurrency = function() {
  if (typeof window.getEffectiveDisplayCurrency === 'function') {
    return window.getEffectiveDisplayCurrency();
  }
  const isManual = localStorage.getItem('user_wallet_currency_manual') === '1';
  const stored = localStorage.getItem('user_wallet_currency');
  if (isManual && _VALID_WALLET_CURRENCIES.includes(stored)) return stored;
  if (!isManual && _VALID_WALLET_CURRENCIES.includes(stored) && stored !== 'toman' && stored !== 'ton') return stored;
  return window.getDefaultWalletCurrency();
};

window.openWalletCurrencyModal = async function() {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'wallet_modals');
  }
  const modal = document.getElementById('walletCurrencyModal');
  const listEl = document.getElementById('walletCurrencyOptionsList');
  if (!modal || !listEl) return;

  const currentVal = window.getEffectiveWalletCurrency();
  const isEn = _wIsEn();

  listEl.innerHTML = WALLET_CURRENCY_OPTIONS.map(opt => {
    const isAct = opt.id === currentVal;
    const oName = isEn ? opt.nameEn : opt.name;
    const oDesc = isEn ? opt.descEn : opt.desc;
    return `
      <div data-act="selectWalletCurrency" data-arg="${escapeHtml(opt.id)}" class="alert-picker-option cursor-pointer p-2.5 rounded-xl border transition flex items-center justify-between ${isAct ? 'active-alert-opt s-accent-soft' : 'card-inset t-main hover:border-slate-500'}">
        <div class="flex items-center gap-2.5">
          <div class="w-8 h-8 rounded-xl ${isAct ? 'bg-cyan-500/20 border-cyan-500/30' : 'bg-slate-500/10 border-card-border'} border flex items-center justify-center shrink-0">
            <img src="${opt.icon}" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" />
          </div>
          <div>
            <b class="text-xs block ${isAct ? 't-accent' : 't-main'}">${oName}</b>
            <span class="text-[11px] t-muted block mt-0.5">${oDesc}</span>
          </div>
        </div>
        <div class="w-6 h-6 rounded-full flex items-center justify-center border transition-all ${isAct ? 'bg-cyan-500 border-cyan-500 text-white shadow-xs' : 'border-card-border bg-slate-500/5'}">
          ${isAct ? '<svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" stroke-width="3" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>' : ''}
        </div>
      </div>
    `;
  }).join('');

  if (typeof openModal === 'function') openModal('walletCurrencyModal');
  if (window.hapticFeedback) window.hapticFeedback('selection');
};

window.closeWalletCurrencyModal = function() {
  if (typeof closeModal === 'function') closeModal('walletCurrencyModal');
};

window.selectWalletCurrency = function(curr) {
  localStorage.setItem('user_wallet_currency_manual', '1');
  window.setWalletCurrency(curr);
  window.closeWalletCurrencyModal();
  if (window.hapticFeedback) window.hapticFeedback('success');
  if (typeof window.playSubtleSound === 'function') window.playSubtleSound('color_switch');
};

window.cycleWalletCurrency = function() {
  const cur = window.getEffectiveWalletCurrency();
  const nextIdx = (_VALID_WALLET_CURRENCIES.indexOf(cur) + 1) % _VALID_WALLET_CURRENCIES.length;
  localStorage.setItem('user_wallet_currency_manual', '1');
  window.setWalletCurrency(_VALID_WALLET_CURRENCIES[nextIdx]);
};

window.syncWalletCurrencySelectorUi = function() {
  const rawCurr = window.getEffectiveWalletCurrency();
  const target = _VALID_WALLET_CURRENCIES.includes(rawCurr) ? rawCurr : window.getDefaultWalletCurrency();

  const inputEl = document.getElementById('userCurrencyInput');
  const dispEl = document.getElementById('userCurrencyDisplay');
  const subEl = document.getElementById('userCurrencySubtext');
  const matched = WALLET_CURRENCY_OPTIONS.find(o => o.id === target);

  if (inputEl) inputEl.value = target;
  const matchedName = matched ? (_wIsEn() ? matched.nameEn : matched.name) : '';
  if (dispEl && matched) dispEl.innerText = matchedName.split('—')[0].split('(')[0].trim();
  if (subEl && matched) subEl.innerText = _wIsEn() ? `Primary currency: ${matchedName}` : `واحد اصلی: ${matchedName}`;
  return target;
};

window.setWalletCurrency = function(curr, opts = {}) {
  const target = _VALID_WALLET_CURRENCIES.includes(curr) ? curr : window.getDefaultWalletCurrency();
  localStorage.setItem('user_wallet_currency', target);
  if (opts.manual === false) {
    localStorage.removeItem('user_wallet_currency_manual');
  }

  window.syncWalletCurrencySelectorUi();
  window.renderUserWalletCard();
  if (typeof window.syncAllCurrencyViews === 'function') {
    window.syncAllCurrencyViews();
  }
};

window.toggleWalletCardView = function(isGraphic, showToastMsg = true) {
  const graphicBox = document.getElementById('userWalletGraphicBox');
  const classicBox = document.getElementById('userWalletClassicBox');
  const toggleEl = document.getElementById('settingToggleWalletCardView');

  const enable = Boolean(isGraphic);
  localStorage.setItem('user_wallet_card_view', enable ? 'graphic' : 'classic');

  if (toggleEl && toggleEl.checked !== enable) {
    toggleEl.checked = enable;
  }

  if (graphicBox && classicBox) {
    if (enable) {
      graphicBox.classList.remove('hidden');
      classicBox.classList.add('hidden');
    } else {
      graphicBox.classList.add('hidden');
      classicBox.classList.remove('hidden');
    }
  }

  if (showToastMsg && typeof showToast === 'function') {
    showToast(
      enable
        ? _wTr('✨ حالت نمایش کارت گرافیکی فعال شد.', '✨ Graphic wallet card enabled.')
        : _wTr('📋 حالت نمایش کادر ساده فعال شد.', '📋 Simple wallet card view enabled.'),
      'info'
    );
  }
  if (showToastMsg && window.hapticFeedback) {
    window.hapticFeedback('selection');
  }
  if (showToastMsg) {
    window.reportPersonalizationQuestAction?.();
  }
};

window.toggleSoundFx = function(enabled) {
  if (enabled) {
    localStorage.removeItem('user_sound_fx_disabled');
    if (typeof window.playSubtleSound === 'function') window.playSubtleSound('selection');
    if (typeof showToast === 'function') showToast(_wTr('🔊 افکت‌های صوتی لمسی فعال شد.', '🔊 Touch sound effects enabled.'), 'info');
  } else {
    localStorage.setItem('user_sound_fx_disabled', '1');
    if (typeof showToast === 'function') showToast(_wTr('🔇 افکت‌های صوتی لمسی غیرفعال شد.', '🔇 Touch sound effects disabled.'), 'info');
  }
  if (window.hapticFeedback) {
    window.hapticFeedback('selection');
  }
};

const USER_WALLET_PALETTES = {
  blue: {
    id: 'blue',
    name: 'آبی رویال',
    nameEn: 'Royal Blue',
    front: 'radial-gradient(circle at 45% 40%, #1e88e5 0%, #1565c0 45%, #0d47a1 80%, #0a256e 100%)',
    back: 'radial-gradient(circle at 50% 50%, #1565c0 0%, #0d47a1 50%, #081d52 100%)',
    accent: '#bfdbfe',
    shadow: '0 20px 42px -10px rgba(13, 71, 161, 0.52)'
  },
  black: {
    id: 'black',
    name: 'مشکی کربن',
    nameEn: 'Carbon Black',
    front: 'radial-gradient(circle at 45% 40%, #3f3f46 0%, #27272a 45%, #18181b 80%, #09090b 100%)',
    back: 'radial-gradient(circle at 50% 50%, #27272a 0%, #18181b 50%, #09090b 100%)',
    accent: '#cbd5e1',
    shadow: '0 20px 42px -10px rgba(24, 24, 27, 0.65)'
  },
  green: {
    id: 'green',
    name: 'سبز یشمی',
    nameEn: 'Emerald Green',
    front: 'radial-gradient(circle at 45% 40%, #00897b 0%, #00695c 45%, #004d40 80%, #00251a 100%)',
    back: 'radial-gradient(circle at 50% 50%, #00695c 0%, #004d40 50%, #00251a 100%)',
    accent: '#a7f3d0',
    shadow: '0 20px 42px -10px rgba(0, 77, 64, 0.55)'
  },
  red: {
    id: 'red',
    name: 'قرمز یاقوتی',
    nameEn: 'Ruby Red',
    front: 'radial-gradient(circle at 45% 40%, #e53935 0%, #c62828 45%, #b71c1c 80%, #5f0909 100%)',
    back: 'radial-gradient(circle at 50% 50%, #c62828 0%, #b71c1c 50%, #5f0909 100%)',
    accent: '#fecaca',
    shadow: '0 20px 42px -10px rgba(183, 28, 28, 0.55)'
  },
  purple: {
    id: 'purple',
    name: 'بنفش نئونی',
    nameEn: 'Neon Purple',
    front: 'radial-gradient(circle at 45% 40%, #8e24aa 0%, #6a1b9a 45%, #4a148c 80%, #26054f 100%)',
    back: 'radial-gradient(circle at 50% 50%, #6a1b9a 0%, #4a148c 50%, #26054f 100%)',
    accent: '#e9d5ff',
    shadow: '0 20px 42px -10px rgba(74, 20, 140, 0.55)'
  },
  yellow: {
    id: 'yellow',
    name: 'طلایی متالیک',
    nameEn: 'Metallic Gold',
    front: 'radial-gradient(circle at 45% 40%, #fb8c00 0%, #e65100 45%, #bf360c 80%, #5d1700 100%)',
    back: 'radial-gradient(circle at 50% 50%, #e65100 0%, #bf360c 50%, #5d1700 100%)',
    accent: '#fed7aa',
    shadow: '0 20px 42px -10px rgba(191, 54, 12, 0.55)'
  }
};

const LOYALTY_WALLET_SKINS = {
  silver: {
    id: 'silver',
    name: 'نقره‌ای',
    nameEn: 'Silver',
    iconName: 'medal-silver',
    front: 'radial-gradient(circle at 45% 40%, #94a3b8 0%, #64748b 45%, #334155 82%, #0f172a 100%)',
    back: 'radial-gradient(circle at 50% 50%, #64748b 0%, #334155 55%, #0f172a 100%)',
    shadow: '0 20px 42px -10px rgba(100, 116, 139, 0.55)'
  },
  gold: {
    id: 'gold',
    name: 'طلایی',
    nameEn: 'Gold',
    iconName: 'medal-gold',
    front: 'radial-gradient(circle at 45% 40%, #f59e0b 0%, #d97706 45%, #92400e 82%, #451a03 100%)',
    back: 'radial-gradient(circle at 50% 50%, #d97706 0%, #92400e 55%, #451a03 100%)',
    shadow: '0 20px 42px -10px rgba(217, 119, 6, 0.58)'
  },
  platinum: {
    id: 'platinum',
    name: 'پلاتین',
    nameEn: 'Platinum',
    iconName: 'diamond',
    front: 'radial-gradient(circle at 45% 40%, #38bdf8 0%, #0284c7 45%, #0c4a6e 82%, #082f49 100%)',
    back: 'radial-gradient(circle at 50% 50%, #0284c7 0%, #0c4a6e 55%, #082f49 100%)',
    shadow: '0 20px 42px -10px rgba(2, 132, 199, 0.55)'
  },
  ruby: {
    id: 'ruby',
    name: 'یاقوت',
    nameEn: 'Ruby',
    iconName: 'star',
    front: 'radial-gradient(circle at 45% 40%, #f43f5e 0%, #be123c 45%, #881337 82%, #4c0519 100%)',
    back: 'radial-gradient(circle at 50% 50%, #be123c 0%, #881337 55%, #4c0519 100%)',
    shadow: '0 20px 42px -10px rgba(190, 18, 60, 0.55)'
  },
  emerald: {
    id: 'emerald',
    name: 'زمرد',
    nameEn: 'Emerald',
    iconName: 'diamond',
    front: 'radial-gradient(circle at 45% 40%, #10b981 0%, #047857 45%, #064e3b 82%, #022c22 100%)',
    back: 'radial-gradient(circle at 50% 50%, #047857 0%, #064e3b 55%, #022c22 100%)',
    shadow: '0 20px 42px -10px rgba(4, 120, 87, 0.55)'
  },
  diamond: {
    id: 'diamond',
    name: 'الماس',
    nameEn: 'Diamond VIP',
    iconName: 'crown',
    front: 'radial-gradient(circle at 30% 25%, #a855f7 0%, #4f46e5 42%, #0f172a 85%, #020617 100%)',
    back: 'radial-gradient(circle at 50% 50%, #4f46e5 0%, #1e1b4b 55%, #020617 100%)',
    shadow: '0 20px 44px -10px rgba(99, 102, 241, 0.62)'
  }
};

function _resolveAutoWalletSkin() {
  const loyalty = window.lastUserData?.loyalty;
  if (!loyalty || loyalty.enabled === false) return null;
  const tid = String(loyalty.id || loyalty.tier_id || '').toLowerCase();
  return LOYALTY_WALLET_SKINS[tid] || null;
}

window.setUserWalletCardColor = function(colorKey) {
  const isAuto = colorKey === 'auto';
  const pal = isAuto ? null : (USER_WALLET_PALETTES[colorKey] || USER_WALLET_PALETTES.blue);
  const saveKey = isAuto ? 'auto' : pal.id;
  localStorage.setItem('user_wallet_card_color', saveKey);
  window.applyUserWalletCardColor(saveKey);
  if (typeof showToast === 'function') {
    const msg = isAuto
      ? _wTr('🎨 رنگ کارت به حالت خودکار (سطح وفاداری) تنظیم شد.', '🎨 Wallet card theme set to Auto (Loyalty Tier).')
      : _wTr(`🎨 رنگ کارت به ${pal.name} تغییر یافت.`, `🎨 Wallet card theme changed to ${pal.nameEn}.`);
    showToast(msg, 'info');
  }
  if (window.hapticFeedback) {
    window.hapticFeedback('selection');
  }
  if (typeof window.playSubtleSound === 'function') {
    window.playSubtleSound('color_switch');
  }
  window.reportPersonalizationQuestAction?.();
};

window.applyUserWalletCardColor = function(colorKey) {
  const stored = colorKey || localStorage.getItem('user_wallet_card_color') || 'auto';
  const isAuto = stored === 'auto' || !USER_WALLET_PALETTES[stored];
  const tierSkin = isAuto ? _resolveAutoWalletSkin() : null;
  const pal = tierSkin || (isAuto ? USER_WALLET_PALETTES.blue : USER_WALLET_PALETTES[stored]);
  const activeSwatch = isAuto ? 'auto' : pal.id;

  const front = document.querySelector('.user-wallet-card-front');
  const back = document.querySelector('.user-wallet-card-back');
  if (front) {
    front.style.background = pal.front;
    front.style.boxShadow = `${pal.shadow}, inset 0 1px 1px rgba(255, 255, 255, 0.35)`;
  }
  if (back) {
    back.style.background = pal.back;
    back.style.boxShadow = `${pal.shadow}, inset 0 1px 1px rgba(255, 255, 255, 0.35)`;
  }
  const subEl = document.getElementById('userWalletColorSubtext');
  if (subEl) {
    const pName = _wIsEn() ? pal.nameEn : pal.name;
    subEl.innerText = isAuto
      ? (_wIsEn() ? `Auto (${pName})` : `خودکار (${pal.name})`)
      : pName;
  }
  document.querySelectorAll('.wallet-card-color-swatch').forEach(btn => {
    const isAct = btn.getAttribute('data-color') === activeSwatch;
    btn.classList.toggle('ring-2', isAct);
    btn.classList.toggle('ring-offset-2', isAct);
    btn.classList.toggle('ring-cyan-500', isAct);
  });
};

window.renderUserWalletCard = function(userData) {
  const user = userData || window.lastUserData?.user;
  const rawBal = Number(user?.wallet_balance || 0);

  const moneyUnit = _wTr('تومان', 'Toman');

  const currentCurrency = window.getEffectiveWalletCurrency();
  const fmtParts = typeof window.formatDisplayMoneyParts === 'function'
    ? window.formatDisplayMoneyParts(rawBal, { currency: currentCurrency, floorStars: true, useShortUnit: false })
    : { currency: 'toman', valueText: rawBal.toLocaleString('en-US'), unit: moneyUnit, shortUnit: moneyUnit, fullText: `${rawBal.toLocaleString('en-US')} ${moneyUnit}` };

  // Sync legacy hidden element
  const walletTabBal = document.getElementById('walletTabBalance');
  if (walletTabBal) {
    walletTabBal.innerText = fmtParts.fullText;
  }

  const balEl = document.getElementById('userWalletCardBalance');
  const classicBal = document.getElementById('classicWalletBalance');
  const classicCurrDisp = document.getElementById('classicWalletCurrencyDisplay');

  const formattedBalStr = fmtParts.fullText;
  const currencyShortName = fmtParts.shortUnit;

  const prevVal = Number(balEl?.dataset?.prevRawBal || 0);
  if (balEl) balEl.dataset.prevRawBal = String(rawBal);
  if (prevVal !== rawBal && typeof window.animateNumber === 'function' && currentCurrency === 'toman') {
    window.animateNumber(balEl, prevVal, rawBal, 700, (n) => `${n.toLocaleString('en-US')} ${moneyUnit}`);
    if (classicBal) window.animateNumber(classicBal, prevVal, rawBal, 700, (n) => `${n.toLocaleString('en-US')} ${moneyUnit}`);
  } else {
    if (balEl) balEl.innerText = formattedBalStr;
    if (classicBal) classicBal.innerText = formattedBalStr;
  }
  if (classicCurrDisp) classicCurrDisp.innerText = currencyShortName;

  const tomanEquivStr = currentCurrency !== 'toman'
    ? `≈ ${Math.round(rawBal).toLocaleString('en-US')} ${moneyUnit}`
    : '';
  ['userWalletCardTomanEquiv', 'classicWalletTomanEquiv'].forEach(elId => {
    const eqEl = document.getElementById(elId);
    if (!eqEl) return;
    if (tomanEquivStr) {
      eqEl.innerText = tomanEquivStr;
      eqEl.classList.remove('hidden');
    } else {
      eqEl.innerText = '';
      eqEl.classList.add('hidden');
    }
  });

  const cardNameEl = document.getElementById('userWalletCardName');
  const cardNumEl = document.getElementById('userWalletCardNumber');
  const tgUser = window.Telegram?.WebApp?.initDataUnsafe?.user;
  const tgId = String(user?.telegram_id || tgUser?.id || user?.id || '').trim();
  window.lastUserTgId = tgId;

  const customCardName = String(user?.card_invoice_name || window.lastUserData?.settings?.card_invoice_name || '').trim();
  const rawName = (
    customCardName
    || (user?.first_name ? `${user.first_name} ${user.last_name || ''}` : (tgUser?.first_name ? `${tgUser.first_name} ${tgUser.last_name || ''}` : (user?.username || 'REMNA VIP')))
  ).trim().toUpperCase();

  if (cardNameEl) {
    cardNameEl.innerText = rawName || 'REMNA VIP';
  }
  if (cardNumEl) {
    cardNumEl.innerText = tgId || '------';
  }
  window.syncWalletHappyHourBanners?.();

  window.copyUserCardId = function() {
    if (!tgId) {
      if (typeof showToast === 'function') showToast(_wTr('شناسه تلگرام یافت نشد.', 'Telegram ID not found.'));
      return;
    }
    if (typeof copyToClipboard === 'function') {
      copyToClipboard(tgId, _wTr(`📋 شناسه تلگرام جهت دریافت هدیه کپی شد:\n${tgId}`, `📋 Telegram ID copied for receiving gifts:\n${tgId}`));
    }
  };

  window.applyUserWalletCardColor();
  setupUserWalletCardTiltGlare();
};

function setupUserWalletCardTiltGlare() {
  const container = document.querySelector('.user-wallet-card-container');
  if (!container || container.dataset.tiltInit === '1') return;
  container.dataset.tiltInit = '1';

  const sheen = container.querySelector('.user-wallet-card-sheen');
  container.addEventListener('mousemove', (e) => {
    const rect = container.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const centerX = rect.width / 2;
    const centerY = rect.height / 2;
    const tiltX = ((y - centerY) / centerY) * -10;
    const tiltY = ((x - centerX) / centerX) * 12;
    const flipper = container.querySelector('.user-wallet-card-flipper');
    if (flipper && !flipper.classList.contains('is-flipped')) {
      flipper.style.transform = `rotateY(${tiltY}deg) rotateX(${tiltX}deg)`;
    }
    if (sheen) {
      sheen.style.setProperty('--sheen-x', `${Math.round((x / rect.width) * 100)}%`);
      sheen.style.setProperty('--sheen-y', `${Math.round((y / rect.height) * 100)}%`);
    }
  });

  container.addEventListener('mouseleave', () => {
    const flipper = container.querySelector('.user-wallet-card-flipper');
    if (flipper && !flipper.classList.contains('is-flipped')) {
      flipper.style.transform = '';
    }
  });

  if (typeof window !== 'undefined' && window.DeviceOrientationEvent) {
    window.addEventListener('deviceorientation', (e) => {
      const gamma = e.gamma;
      const beta = e.beta;
      if (gamma === null || beta === null) return;
      const flipper = container.querySelector('.user-wallet-card-flipper');
      if (flipper && !flipper.classList.contains('is-flipped')) {
        const tiltY = Math.max(-12, Math.min(12, gamma * 0.35));
        const tiltX = Math.max(-10, Math.min(10, (beta - 45) * 0.3));
        flipper.style.transform = `rotateY(${tiltY}deg) rotateX(${tiltX}deg)`;
      }
      if (sheen) {
        const pctX = Math.max(10, Math.min(90, 50 + gamma));
        const pctY = Math.max(10, Math.min(90, 50 + (beta - 45)));
        sheen.style.setProperty('--sheen-x', `${Math.round(pctX)}%`);
        sheen.style.setProperty('--sheen-y', `${Math.round(pctY)}%`);
      }
    }, { passive: true });
  }
}

const BLUBANK_PALETTES = {
  red: {
    grad: 'linear-gradient(135deg, #991b1b 0%, #b91c1c 50%, #dc2626 100%)',
    text: '#ffffff',
    accent: '#fecaca',
  },
  blue: {
    grad: 'linear-gradient(135deg, #0d47a1 0%, #1976d2 50%, #0288d1 100%)',
    text: '#ffffff',
    accent: '#bfdbfe',
  },
  green: {
    grad: 'linear-gradient(135deg, #004d40 0%, #00796b 50%, #00bfa5 100%)',
    text: '#ffffff',
    accent: '#a7f3d0',
  },
  rose: {
    grad: 'linear-gradient(135deg, #880e4f 0%, #c2185b 50%, #e91e63 100%)',
    text: '#ffffff',
    accent: '#fbcfe8',
  },
  magenta: {
    grad: 'linear-gradient(135deg, #831843 0%, #be185d 45%, #db2777 80%, #9d174d 100%)',
    text: '#ffffff',
    accent: '#fbcfe8',
  },
  yellow: {
    grad: 'linear-gradient(135deg, #e65100 0%, #f57f17 50%, #fbc02d 100%)',
    text: '#ffffff',
    accent: '#fef08a',
  },
  black: {
    grad: 'linear-gradient(135deg, #18181b 0%, #27272a 50%, #09090b 100%)',
    text: '#ffffff',
    accent: '#cbd5e1',
  },
  purple: {
    grad: 'linear-gradient(135deg, #4a148c 0%, #7b1fa2 50%, #ab47bc 100%)',
    text: '#ffffff',
    accent: '#e9d5ff',
  },
};

function applyBluBankCardTheme(color, bankTmpl) {
  const selectedKey = String(color || 'rose').toLowerCase();
  const palette = BLUBANK_PALETTES[selectedKey] || BLUBANK_PALETTES.rose;
  const grad = palette.grad;

  document.querySelectorAll('.blu-card-face').forEach(face => {
    face.style.background = grad;
    face.style.color = palette.text;
  });

  const isMinimal = String(bankTmpl || '').toLowerCase() === 'minimal';

  const isGraphic = !['none', 'classic'].includes(String(bankTmpl || '').toLowerCase());
  const manualGraphicBox = document.getElementById('manualCardGraphicBox');
  if (manualGraphicBox) {
    manualGraphicBox.classList.toggle('hidden', !isGraphic);
  }

  document.querySelectorAll('#graphicBankTitle, .graphicBankTitle').forEach(titleEl => {
    titleEl.innerText = isMinimal ? '' : 'SamanBank';
    titleEl.style.display = isMinimal ? 'none' : '';
    titleEl.style.color = palette.text;
  });

  document.querySelectorAll('#graphicBankIcon, .graphicBankIcon').forEach(iconEl => {
    iconEl.style.display = isMinimal ? 'none' : '';
    iconEl.style.color = palette.text;
    iconEl.style.borderColor = palette.accent;
  });

  document.querySelectorAll('#graphicCardHolderDisplay, .graphicCardHolderDisplay').forEach(holderEl => {
    holderEl.style.color = palette.text;
  });

  document.querySelectorAll('#graphicCardNumberDisplay, .graphicCardNumberDisplay').forEach(numberEl => {
    numberEl.style.color = palette.text;
    numberEl.querySelectorAll('span').forEach(s => { s.style.color = palette.text; });
  });

  document.querySelectorAll('#graphicCardBackText, .graphicCardBackText').forEach(backTextEl => {
    backTextEl.innerText = isMinimal ? '' : 'Blu, But Lovely';
    backTextEl.style.display = isMinimal ? 'none' : '';
    backTextEl.style.color = palette.text;
  });
}

let currentTopupInvoice = null;
let allWalletTransactions = [];
let currentWalletPage = 1;
function getTxPerPage() {
  return Number(window.storeSettings?.history_page_size) || 15;
}

function getTxPurchaseInfo(tx) {
  const isEn = _wIsEn();
  if (!tx) return { typeRowText: _wTr('خرید بسته', 'Plan Purchase'), planHtml: '' };
  const rawPlan = (tx.service_name || tx.title?.replace(/^خرید\s+/, '') || '').trim();
  const isCustom = Boolean(tx.is_custom || tx.badge === 'custom' || rawPlan.includes('دلخواه') || tx.title?.includes('دلخواه'));

  let typeRowText = _wTr('خرید بسته', 'Plan Purchase');
  let planHtml = '';

  if (isCustom) {
    typeRowText = _wTr('خرید بسته دلخواه', 'Custom Plan Purchase');
    const traf = Number(tx.traffic_gb || 0);
    const days = Number(tx.duration_days || 0);
    const trafStr = traf > 0 ? (typeof fmtTraffic === 'function' ? fmtTraffic(traf, { html: false }) : (isEn ? `${traf} GiB` : `${traf} گیگابایت`)) : '';
    const daysTxt = isEn ? `${days} days` : `${days} روز`;
    const specsStr = (traf > 0 && days > 0) ? `${trafStr} - ${daysTxt}` : (traf > 0 ? trafStr : (days > 0 ? daysTxt : _wTr('بسته اختصاصی', 'Custom Package')));
    planHtml = `<bdi class="font-bold select-all font-sans">${escapeHtml(specsStr)}</bdi>`;
  } else {
    const traf = Number(tx.traffic_gb || 0);
    const days = Number(tx.duration_days || 0);
    if (traf > 0 && days > 0) {
      typeRowText = _wTr('خرید بسته کامل', 'Full Plan Purchase');
    } else if (traf > 0 && days === 0) {
      typeRowText = _wTr('خرید بسته حجم', 'Data Add-on Purchase');
    } else if (traf === 0 && days > 0) {
      typeRowText = _wTr('خرید بسته زمان', 'Time Extension Purchase');
    } else {
      if (rawPlan.includes('حجم')) typeRowText = _wTr('خرید بسته حجم', 'Data Add-on Purchase');
      else if (rawPlan.includes('زمان') || rawPlan.includes('روز')) typeRowText = _wTr('خرید بسته زمان', 'Time Extension Purchase');
      else typeRowText = _wTr('خرید بسته کامل', 'Full Plan Purchase');
    }

    const emojiRegex = /[\p{Extended_Pictographic}\u{1F300}-\u{1F9FF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}]/gu;
    const emojis = rawPlan.match(emojiRegex);
    let cleanOnly = rawPlan.replace(emojiRegex, '').trim();

    // Strip duplicate 'بسته' prefix since row 1 already shows 'خرید بسته ...'
    cleanOnly = cleanOnly.replace(/^بسته\s+/, '').trim();
    if (!cleanOnly || cleanOnly === 'بسته') {
      cleanOnly = _wTr('سرویس اشتراکی', 'VPN Plan');
    } else if (cleanOnly.includes('دلخواه') && isEn) {
      cleanOnly = 'Custom Plan';
    }

    let emojiStr = (emojis && emojis.length > 0) ? emojis.join('') : '';
    if (!emojiStr) {
      const lowerName = cleanOnly.toLowerCase();
      if (lowerName.includes('طلایی') || lowerName.includes('gold')) emojiStr = 'medal-gold';
      else if (lowerName.includes('نقره') || lowerName.includes('silver')) emojiStr = 'medal-silver';
      else if (lowerName.includes('برنز') || lowerName.includes('bronze')) emojiStr = 'medal-bronze';
      else if (lowerName.includes('الماس') || lowerName.includes('diamond')) emojiStr = 'diamond';
      else if (lowerName.includes('ویژه') || lowerName.includes('vip')) emojiStr = 'crown';
      else if (lowerName.includes('گیم') || lowerName.includes('game')) emojiStr = 'gamepad';
      else if (lowerName.includes('خانواده') || lowerName.includes('family')) emojiStr = 'users';
      else if (traf > 0 && days === 0) emojiStr = 'zap';
      else if (traf === 0 && days > 0) emojiStr = 'clock';
      else emojiStr = 'package';
    }

    const iconHtml = `<span class="shrink-0 inline-flex items-center justify-center">${typeof uiEmojiIcon === 'function' ? uiEmojiIcon(emojiStr || '📦', 'w-4 h-4') : (emojiStr || '📦')}</span>`;
    planHtml = isEn
      ? `<span class="inline-flex items-center gap-1.5">${iconHtml}<bdi class="font-bold select-all">${escapeHtml(cleanOnly)}</bdi></span>`
      : `<span class="inline-flex items-center gap-1.5"><bdi class="font-bold select-all">${escapeHtml(cleanOnly)}</bdi>${iconHtml}</span>`;
  }

  return { typeRowText, planHtml };
}

function formatTxPlan(tx) {
  return getTxPurchaseInfo(tx).planHtml;
}

function formatTxTitle(tx) {
  if (!tx) return _wTr('تراکنش', 'Transaction');
  if (tx.type === 'order' || (tx.title && tx.title.startsWith('خرید '))) {
    const { typeRowText } = getTxPurchaseInfo(tx);
    return typeRowText;
  }
  return escapeHtml(tx.title || _wTr('تراکنش', 'Transaction'));
}

let currentWalletTxFilter = 'all';
let currentWalletTxSearch = '';

function _matchesWalletTxFilter(tx, filterKey, searchQuery) {
  if (!tx || typeof tx !== 'object') return false;
  const f = filterKey || 'all';
  const tp = String(tx.type || '').toLowerCase();
  if (f === 'topup') {
    if (!['topup', 'card_auto', 'crypto', 'admin_adjust'].includes(tp)) return false;
  } else if (f === 'order') {
    if (tp !== 'order') return false;
  } else if (f === 'transfer') {
    if (!['p2p_transfer', 'red_packet_send', 'red_packet_claim'].includes(tp)) return false;
  }

  const q = String(searchQuery || '').trim().toLowerCase();
  if (!q) return true;
  const haystack = [
    tx.title,
    tx.service_name,
    tx.method_label,
    tx.currency,
    tx.status,
    tx.date_jalali,
    tx.date_formatted,
    tx.amount != null ? String(tx.amount) : '',
    tx.id != null ? String(tx.id) : '',
  ].filter(Boolean).join(' ').toLowerCase();
  return haystack.includes(q);
}

window.setWalletTxFilter = function (filterKey) {
  currentWalletTxFilter = filterKey || 'all';
  currentWalletPage = 1;
  document.querySelectorAll('.wallet-tx-filter-btn').forEach((btn) => {
    const active = btn.getAttribute('data-tx-filter') === currentWalletTxFilter;
    btn.className = active
      ? 'wallet-tx-filter-btn py-1.5 px-1 rounded-lg font-bold tab-pill-active transition whitespace-nowrap'
      : 'wallet-tx-filter-btn py-1.5 px-1 rounded-lg font-medium t-muted hover:t-main transition whitespace-nowrap';
  });
  window.hapticFeedback?.('selection');
  renderWalletTransactions();
};

function renderWalletTransactions(transactions) {
  const txContainer = document.getElementById('walletTransactionsList');
  if (!txContainer) return;

  const searchInp = document.getElementById('walletTxSearchInput');
  if (searchInp && !searchInp.dataset.boundFilter) {
    searchInp.dataset.boundFilter = '1';
    searchInp.addEventListener('input', () => {
      currentWalletTxSearch = searchInp.value || '';
      currentWalletPage = 1;
      renderWalletTransactions();
    });
  }

  if (transactions !== undefined && transactions !== null) {
    allWalletTransactions = transactions;
    currentWalletPage = 1;
  }

  const rawList = allWalletTransactions || [];
  const txList = rawList.filter((tx) => _matchesWalletTxFilter(tx, currentWalletTxFilter, currentWalletTxSearch));
  const countBadge = document.getElementById('walletTxFilterCount');
  if (countBadge && rawList.length > 0) {
    countBadge.innerText = _wIsEn()
      ? `${txList.length} items`
      : `${txList.length} مورد`;
  }
  txContainer.removeAttribute?.('aria-busy');
  if (txList.length === 0) {
    const isFiltered = currentWalletTxFilter !== 'all' || Boolean(String(currentWalletTxSearch || '').trim());
    txContainer.innerHTML = `
      <div class="empty-state">
        <img src="/static/img/icons/receipt.svg?v=fl2" class="empty-state-icon ui-icon-img" width="40" height="40" alt="" />
        <span class="empty-state-title">${isFiltered ? _wTr('موردی با این فیلتر پیدا نشد', 'No matching transactions') : _wTr('تاریخچه تراکنش‌ها خالی است', 'No transactions yet')}</span>
        <span class="empty-state-desc">${isFiltered ? _wTr('فیلتر یا عبارت جستجو را تغییر دهید.', 'Try changing the filter or search query.') : _wTr('هنوز تراکنش یا سفارشی برای این حساب ثبت نشده است.', 'No payments or orders have been recorded for this account yet.')}</span>
      </div>
    `;
    const oldPag = document.getElementById('walletTxPagination');
    if (oldPag) oldPag.classList.add('hidden');
    return;
  }

  const pageSize = getTxPerPage();
  const totalPages = Math.ceil(txList.length / pageSize);
  if (currentWalletPage > totalPages) currentWalletPage = totalPages;
  if (currentWalletPage < 1) currentWalletPage = 1;

  const startIdx = (currentWalletPage - 1) * pageSize;
  const pageItems = txList.slice(startIdx, startIdx + pageSize);
  const isEnLang = _wIsEn();

  txContainer.innerHTML = pageItems.map(tx => {
    const statusColor = (tx.status_color === 'amber' || tx.status_color === 'yellow')
      ? 't-warn'
      : ((tx.status_color === 'rose' || tx.status_color === 'red')
        ? 't-danger'
        : (tx.status_color === 'purple'
          ? 'text-purple-400'
          : (tx.status_color === 'slate' ? 't-muted' : 't-success')));
    const txDotCls = (tx.status_color === 'amber' || tx.status_color === 'yellow')
      ? 'bg-amber-400'
      : ((tx.status_color === 'rose' || tx.status_color === 'red')
        ? 'bg-rose-500'
        : (tx.status_color === 'purple'
          ? 'bg-purple-400'
          : (tx.status_color === 'slate' ? 'bg-slate-400' : 'bg-emerald-500')));

    const isOrder = tx.type === 'order' && tx.id;
    const isPurchase = tx.type === 'order' || (tx.title && tx.title.startsWith('خرید '));

    let titleBlock = '';
    if (isPurchase) {
      const { typeRowText, planHtml } = getTxPurchaseInfo(tx);
      titleBlock = `
        <span class="text-[11px] t-muted font-medium block leading-tight">${typeRowText}</span>
        <div class="font-bold t-main text-xs sm:text-sm leading-snug break-words">${planHtml}</div>
      `;
    } else {
      const rawTitle = (typeof window.translateUiPhrase === 'function' && isEnLang)
        ? window.translateUiPhrase(tx.title || 'تراکنش')
        : (tx.title || _wTr('تراکنش', 'Transaction'));
      titleBlock = `<div class="font-bold t-main text-xs sm:text-sm leading-snug break-words">${escapeHtml(rawTitle)}</div>`;
    }

    const invoiceBtn = isOrder ? `
      <button type="button" data-stop="1" data-act="openInvoiceModal" data-args="${escapeHtml(JSON.stringify([tx.id, tx.type || 'order']))}" class="text-[10px] text-cyan-600 dark:text-cyan-400 hover:underline inline-flex items-center gap-1 font-bold" title="${_wTr('مشاهده و دانلود فاکتور رسمی', 'View and download official invoice')}">
        ${typeof uiIcon === 'function' ? uiIcon('receipt', 'w-3.5 h-3.5 shrink-0') : '🧾'} <span>${_wTr('فاکتور', 'Invoice')}</span>
      </button>
    ` : '';

    const txIcon = ({ topup: '💳', card_auto: '💳', crypto: '💎', admin_adjust: '⚡️', p2p_transfer: '💸', red_packet_send: '🧧', red_packet_claim: '🎁' })[tx.type] || '🛒';
    const txIconHtml = typeof uiEmojiIcon === 'function' ? uiEmojiIcon(txIcon, 'w-5 h-5') : txIcon;
    const txMoneyDisp = typeof window.formatDisplayMoneyParts === 'function'
      ? window.formatDisplayMoneyParts(tx.amount != null ? tx.amount : 0, { sign: tx.is_positive ? '+' : '-' })
      : {
          valueText: `${tx.is_positive ? '+' : '-'}${Number(tx.amount != null ? tx.amount : 0).toLocaleString('en-US')}`,
          unit: isEnLang ? 'Toman' : 'تومان',
        };
    const txUnitLabel = txMoneyDisp.unit;
    const txDateDisplay = toEnglishDigits(isEnLang ? (tx.date_formatted || tx.date_jalali || '') : (tx.date_jalali || ''));
    const rawStatus = tx.status || 'موفق';
    const displayStatus = (isEnLang && typeof window.translateUiPhrase === 'function')
      ? window.translateUiPhrase(rawStatus)
      : rawStatus;
    return `
    <div class="tx-row-item card-inset rounded-xl p-4 sm:p-4.5 flex items-center justify-between text-xs sm:text-[13px] gap-3 min-h-[72px] ${isOrder ? 'cursor-pointer hover:border-cyan-500/40 transition active:scale-[0.99]' : ''}" ${isOrder ? `data-act="openInvoiceModal" data-args="${escapeHtml(JSON.stringify([tx.id, tx.type || 'order']))}"` : ''}>
      <div class="flex items-center gap-2.5 min-w-0 flex-1">
        <span class="relative w-8 h-8 rounded-xl card-inset border border-card-border inline-flex items-center justify-center shrink-0">
          ${txIconHtml}
          <span class="w-2 h-2 rounded-full ${txDotCls} ring-2 ring-[var(--card-inner-bg)] absolute -top-0.5 -right-0.5" aria-hidden="true"></span>
        </span>
        <div class="min-w-0 flex-1 space-y-1">
          ${titleBlock}
          <span class="text-[10px] t-muted font-sans num-bidi block" dir="ltr">${escapeHtml(txDateDisplay)}</span>
        </div>
      </div>
      <div class="${isEnLang ? 'text-right' : 'text-left'} shrink-0 space-y-0.5">
        <div class="inline-flex items-center gap-1 font-bold ${tx.is_positive ? 't-success' : 't-main'}" dir="${isEnLang ? 'ltr' : 'rtl'}">
          <span class="font-sans num-bidi text-xs sm:text-sm" dir="ltr">${txMoneyDisp.valueText}</span>
          <span class="font-sans text-[10px] t-muted font-normal">${txUnitLabel}</span>
        </div>
        <div class="flex items-center justify-end gap-1.5">
          <span class="text-[10px] ${statusColor} font-sans block">
            ${escapeHtml(displayStatus)}
          </span>
          ${invoiceBtn}
        </div>
      </div>
    </div>
  `;
  }).join('');
  window.applyStaggerReveal?.(txContainer, '.tx-row-item', 8);

  // Pagination Controls
  let pagEl = document.getElementById('walletTxPagination');
  if (!pagEl) {
    pagEl = document.createElement('div');
    pagEl.id = 'walletTxPagination';
    pagEl.className = 'flex items-center justify-between pt-2 border-t border-[var(--card-border)] text-xs';
    txContainer.parentNode.appendChild(pagEl);
  }

  if (totalPages <= 1) {
    pagEl.classList.add('hidden');
  } else {
    pagEl.classList.remove('hidden');
    pagEl.innerHTML = `
      <button type="button" id="walletPrevPageBtn" class="p-1.5 rounded-lg border border-[var(--card-border)] bg-transparent t-muted hover:t-main transition active:scale-95 flex items-center justify-center ${currentWalletPage === 1 ? 'opacity-30 cursor-not-allowed pointer-events-none' : ''}" title="${_wTr('صفحه قبل', 'Previous Page')}">
        <svg class="w-4 h-4 ${isEnLang ? 'rotate-180' : ''}" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/></svg>
      </button>
      <span class="text-[11px] text-slate-400 font-sans num-bidi">
        ${isEnLang ? `Page <b class="t-main">${currentWalletPage}</b> of <b class="t-main">${totalPages}</b>` : `صفحه <b class="t-main">${currentWalletPage}</b> از <b class="t-main">${totalPages}</b>`}
      </span>
      <button type="button" id="walletNextPageBtn" class="p-1.5 rounded-lg border border-[var(--card-border)] bg-transparent t-muted hover:t-main transition active:scale-95 flex items-center justify-center ${currentWalletPage === totalPages ? 'opacity-30 cursor-not-allowed pointer-events-none' : ''}" title="${_wTr('صفحه بعد', 'Next Page')}">
        <svg class="w-4 h-4 ${isEnLang ? 'rotate-180' : ''}" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"/></svg>
      </button>
    `;

    pagEl.querySelector('#walletNextPageBtn')?.addEventListener('click', () => {
      if (currentWalletPage < totalPages) {
        currentWalletPage++;
        renderWalletTransactions();
      }
    });

    pagEl.querySelector('#walletPrevPageBtn')?.addEventListener('click', () => {
      if (currentWalletPage > 1) {
        currentWalletPage--;
        renderWalletTransactions();
      }
    });
  }
}

function getTopupLimits() {
  const minAmt = Number(window.storeSettings?.topup_min_amount || window.storeSettings?.min_amount || 10000);
  const maxAmt = Number(window.storeSettings?.topup_max_amount || window.storeSettings?.max_amount || 50000000);
  return { minAmt, maxAmt };
}
window.getTopupLimits = getTopupLimits;

const _TOPUP_TAB_TO_CURRENCY = {
  card: 'toman',
  crypto: 'ton',
  trx: 'trx',
  pol: 'pol',
  bnb: 'bnb',
  doge: 'doge',
  sol: 'sol',
  xrp: 'xrp',
  xlm: 'xlm',
  stars: 'stars',
};

function getActiveTopupTabCurrency() {
  const tab = window.currentTopupTab || 'card';
  return _TOPUP_TAB_TO_CURRENCY[tab] || 'toman';
}
window.getActiveTopupTabCurrency = getActiveTopupTabCurrency;

function isCardCurrencyLocked() {
  const curr = typeof window.getEffectiveWalletCurrency === 'function'
    ? window.getEffectiveWalletCurrency()
    : 'toman';
  return curr !== 'toman';
}

function _syncCardCurrencyLock() {
  const activeCardPending = typeof activeCardAutoUuid !== 'undefined' && Boolean(activeCardAutoUuid);
  const locked = isCardCurrencyLocked() && !activeCardPending;
  const lockNotice = document.getElementById('topupCardCurrencyLockNotice');
  const cardPhoneWarning = document.getElementById('cardPhoneVerificationWarning');
  const cardDetailsBox = document.getElementById('topupCardDetailsBox');
  const cardBtn = document.getElementById('topupMethodCardBtn');

  if (lockNotice) lockNotice.classList.toggle('hidden', !locked);
  if (cardBtn) cardBtn.classList.toggle('opacity-60', locked);

  if (locked) {
    cardPhoneWarning?.classList.add('hidden');
    cardDetailsBox?.classList.add('hidden');
  } else {
    if (cardPhoneWarning) cardPhoneWarning.classList.toggle('hidden', !_cardTopupGuardState.phoneLocked);
    if (cardDetailsBox) cardDetailsBox.classList.toggle('hidden', Boolean(_cardTopupGuardState.phoneLocked));
  }
  return locked;
}

window.switchTopupCardCurrencyToToman = function() {
  localStorage.setItem('user_wallet_currency_manual', '1');
  if (typeof window.setWalletCurrency === 'function') {
    window.setWalletCurrency('toman');
  }
  _syncCardCurrencyLock();
  updateTopupMutexUI();
  window.syncTopupModalCurrencyUI();
  if (window.hapticFeedback) window.hapticFeedback('success');
  if (typeof window.showToast === 'function') {
    window.showToast(
      _wTr('✅ واحد پول به تومان تغییر یافت و درگاه کارت‌به‌کارت فعال شد.', '✅ Currency set to Toman; Card-to-Card unlocked.'),
      'success'
    );
  }
};

function getTopupAmountToman() {
  const inputEl = document.getElementById('topupAmountInput');
  if (!inputEl || !inputEl.value) return 0;
  const tabCurr = getActiveTopupTabCurrency();
  return typeof window.convertDisplayNumberToToman === 'function'
    ? window.convertDisplayNumberToToman(inputEl.value, { currency: tabCurr })
    : (parseInt(inputEl.value || '0', 10) || 0);
}

window.syncTopupModalCurrencyUI = function() {
  const { minAmt } = getTopupLimits();
  const tabCurr = getActiveTopupTabCurrency();
  const cfg = typeof window.buildCurrencyInputConfig === 'function'
    ? window.buildCurrencyInputConfig([100000, 200000, 500000, 1000000], minAmt, { currency: tabCurr, tomanStep: 10000 })
    : { currency: 'toman', isToman: true, unit: _wTr('تومان', 'Toman'), minDisp: minAmt, stepAttr: '10000', presets: [] };
  const amtLbl = document.querySelector('#topupAmountSection [data-i18n="topup_amt_label"]');
  if (amtLbl) {
    amtLbl.innerText = _wTr(`مبلغ شارژ مورد نظر (${cfg.unit}):`, `Top-Up Amount (${cfg.unit}):`);
  }
  const inputEl = document.getElementById('topupAmountInput');
  if (inputEl) {
    const prevCurr = inputEl.dataset.curCurrency;
    if (prevCurr && prevCurr !== cfg.currency && inputEl.value && typeof window.convertDisplayNumberToToman === 'function') {
      const prevToman = window.convertDisplayNumberToToman(inputEl.value, { currency: prevCurr });
      if (prevToman > 0) {
        const nextVal = window.convertTomanToDisplayNumber(prevToman, { currency: cfg.currency });
        inputEl.value = nextVal > 0 ? String(nextVal) : '';
      }
    }
    inputEl.dataset.curCurrency = cfg.currency;
    inputEl.min = String(cfg.minDisp);
    inputEl.step = cfg.stepAttr;
    inputEl.inputMode = (cfg.isToman || cfg.currency === 'stars') ? 'numeric' : 'decimal';
    inputEl.placeholder = cfg.isToman
      ? _wTr('مبلغ دلخواه را وارد کنید (تومان)', 'Enter custom amount (Toman)')
      : _wTr(`مبلغ دلخواه را به ${cfg.unit} وارد کنید`, `Enter custom amount (${cfg.unit})`);
  }
  document.querySelectorAll('.topup-preset-btn').forEach((btn) => {
    const tomanVal = parseInt(btn.getAttribute('data-amt') || '0', 10);
    if (!tomanVal) return;
    if (cfg.isToman) {
      btn.innerHTML = `<span class="font-sans">${tomanVal.toLocaleString('en-US')}</span> <span class="t-muted">${cfg.unit}</span>`;
    } else if (typeof window.formatDisplayMoneyParts === 'function') {
      const parts = window.formatDisplayMoneyParts(tomanVal, { currency: cfg.currency });
      btn.innerHTML = `<span class="font-sans">${parts.valueText}</span> <span class="t-muted">${parts.unit}</span>`;
    }
  });
  _syncCardCurrencyLock();
  syncManualReceiptVisibility();
  updateTopupDisplays(getTopupAmountToman());
};

function validateTopupAmount(amt) {
  const { minAmt, maxAmt } = getTopupLimits();
  const tabCurr = getActiveTopupTabCurrency();
  const minDispStr = typeof window.formatDisplayMoney === 'function'
    ? window.formatDisplayMoney(minAmt, { currency: tabCurr })
    : `${minAmt.toLocaleString('en-US')} ${_wTr('تومان', 'Toman')}`;
  const maxDispStr = typeof window.formatDisplayMoney === 'function'
    ? window.formatDisplayMoney(maxAmt, { currency: tabCurr })
    : `${maxAmt.toLocaleString('en-US')} ${_wTr('تومان', 'Toman')}`;
  if (!amt || isNaN(amt) || amt <= 0) {
    if (window.showToast) {
      window.showToast(_wTr('لطفاً ابتدا مبلغ شارژ مورد نظر خود را وارد یا انتخاب نمایید.', 'Please enter or select a top-up amount first.'), 'warning');
    }
    return false;
  }
  if (amt < minAmt) {
    if (window.showToast) {
      window.showToast(
        _wIsEn() ? `Minimum top-up amount is ${minDispStr}.` : `حداقل مبلغ شارژ ${minDispStr} است.`,
        'warning'
      );
    }
    return false;
  }
  if (maxAmt > 0 && amt > maxAmt) {
    if (window.showToast) {
      window.showToast(
        _wIsEn() ? `Maximum top-up amount is ${maxDispStr}.` : `حداکثر مبلغ شارژ ${maxDispStr} است.`,
        'warning'
      );
    }
    return false;
  }
  return true;
}
window.validateTopupAmount = validateTopupAmount;

function updateTopupDisplays(amt) {
  const tabCurr = getActiveTopupTabCurrency();
  const equivEl = document.getElementById('topupAmountEquivHint');
  if (equivEl) {
    if (tabCurr !== 'toman' && amt > 0) {
      const roundedToman = Math.round(amt).toLocaleString('en-US');
      equivEl.innerHTML = _wTr(
        `معادل تقریبی شارژ کیف پول: <b class="t-main font-sans num-bidi" dir="ltr">${roundedToman}</b> تومان`,
        `Estimated wallet credit: <b class="t-main font-sans num-bidi" dir="ltr">${roundedToman}</b> Toman`
      );
      equivEl.classList.remove('hidden');
    } else {
      equivEl.textContent = '';
      equivEl.classList.add('hidden');
    }
  }
  const cardUnit = _wTr('تومان', 'IRT');
  const cardAmountDisplay = document.getElementById('topupCardAmountDisplay');
  if (cardAmountDisplay) {
    const formattedAmt = Number(amt || 0).toLocaleString('en-US');
    cardAmountDisplay.innerHTML = `<span class="font-sans font-bold">${formattedAmt}</span> <span class="text-xs font-medium">${cardUnit}</span>`;
  }
  if (window.storeSettings?.ton_rate_toman && window.storeSettings.ton_rate_toman > 0 && !currentTopupInvoice) {
    const tonAmt = ((amt || 0) / window.storeSettings.ton_rate_toman).toFixed(4);
    const cryptoTonEl = document.getElementById('cryptoAmountTon');
    if (cryptoTonEl) cryptoTonEl.innerText = `${tonAmt} TON`;
  }
  if (window.storeSettings?.trx_rate_toman && window.storeSettings.trx_rate_toman > 0) {
    const trxAmt = ((amt || 0) / window.storeSettings.trx_rate_toman).toFixed(2);
    const trxDisplay = document.getElementById('trxAmountDisplay');
    if (trxDisplay) trxDisplay.innerText = `${trxAmt} TRX`;
  }
  if (window.storeSettings?.pol_rate_toman && window.storeSettings.pol_rate_toman > 0) {
    const polAmt = ((amt || 0) / window.storeSettings.pol_rate_toman).toFixed(4);
    const polDisplay = document.getElementById('polAmountDisplay');
    if (polDisplay) polDisplay.innerText = `${polAmt} POL`;
  }
  Object.values(_EXTRA_CHAIN_CONFIGS).forEach((cfg) => {
    const rate = Number(window.storeSettings?.[cfg.rateField] || 0);
    if (rate > 0 && !_extraChainState[cfg.code]?.invoice) {
      const dispEl = document.getElementById(`${cfg.slug}AmountDisplay`);
      if (dispEl) dispEl.innerText = `${((amt || 0) / rate).toFixed(cfg.decimals)} ${cfg.code}`;
    }
  });
  const starsRate = Number(window.storeSettings?.stars_rate_toman || 0);
  const starsReqEl = document.getElementById('starsRequiredCount');
  const starsRateEl = document.getElementById('starsRateDisplay');
  if (starsRate > 0) {
    const starsCount = amt > 0 ? Math.max(1, Math.ceil(amt / starsRate)) : 0;
    if (starsReqEl) starsReqEl.innerText = `${starsCount} ⭐️`;
    if (starsRateEl) {
      const rateParts = typeof window.formatDisplayMoneyParts === 'function'
        ? window.formatDisplayMoneyParts(starsRate)
        : { valueText: starsRate.toLocaleString('en-US'), unit: _wTr('تومان', 'Toman') };
      starsRateEl.innerHTML = `<span class="font-sans font-bold" dir="ltr">${rateParts.valueText}</span> <span>${rateParts.unit}</span>`;
    }
  } else {
    if (starsReqEl) starsReqEl.innerText = '--';
    if (starsRateEl) starsRateEl.innerText = _wTr('تنظیم‌نشده', 'Not set');
  }
  if (typeof window.updateCardTopupSubmitState === 'function') {
    window.updateCardTopupSubmitState();
  }
  _updateTopupAmountValidationHint(amt);
  _updateTopupPrecisionPreview(amt);
}

const _TOPUP_PRECISION_CHAINS = {
  crypto: { code: 'TON', rateField: 'ton_rate_toman', decimals: 4, memoBased: true },
  trx: { code: 'TRX', rateField: 'trx_rate_toman', decimals: 2, uniqueSuffix: true },
  pol: { code: 'POL', rateField: 'pol_rate_toman', decimals: 4, uniqueSuffix: true },
  bnb: { code: 'BNB', rateField: 'bnb_rate_toman', decimals: 5, uniqueSuffix: true },
  doge: { code: 'DOGE', rateField: 'doge_rate_toman', decimals: 4, uniqueSuffix: true },
  sol: { code: 'SOL', rateField: 'sol_rate_toman', decimals: 5, uniqueSuffix: true },
  xrp: { code: 'XRP', rateField: 'xrp_rate_toman', decimals: 4, uniqueSuffix: true },
  xlm: { code: 'XLM', rateField: 'xlm_rate_toman', decimals: 4, uniqueSuffix: true },
};

function _updateTopupAmountValidationHint(amt) {
  const errBox = document.getElementById('topupAmountErrorHint');
  const errTxt = document.getElementById('topupAmountErrorText');
  const fixBtn = document.getElementById('topupAmountQuickFixBtn');
  if (!errBox || !errTxt) return;

  const { minAmt, maxAmt } = getTopupLimits();
  const tabCurr = getActiveTopupTabCurrency();
  const fmtAmt = (val) => (typeof window.formatDisplayMoney === 'function'
    ? window.formatDisplayMoney(val, { currency: tabCurr })
    : `${Number(val).toLocaleString('en-US')} ${_wTr('تومان', 'Toman')}`);

  let msg = '';
  let fixTarget = null;
  let fixLabel = '';
  if (amt > 0 && amt < minAmt) {
    msg = _wIsEn() ? `Minimum top-up is ${fmtAmt(minAmt)}.` : `حداقل مبلغ شارژ ${fmtAmt(minAmt)} است.`;
    fixTarget = minAmt;
    fixLabel = _wTr('تنظیم حداقل', 'Set Min');
  } else if (maxAmt > 0 && amt > maxAmt) {
    msg = _wIsEn() ? `Maximum top-up is ${fmtAmt(maxAmt)}.` : `حداکثر مبلغ شارژ ${fmtAmt(maxAmt)} است.`;
    fixTarget = maxAmt;
    fixLabel = _wTr('تنظیم حداکثر', 'Set Max');
  }

  if (!msg) {
    errBox.classList.add('hidden');
    return;
  }
  errTxt.innerText = msg;
  if (fixBtn && fixTarget !== null) {
    fixBtn.innerText = fixLabel;
    fixBtn.classList.remove('hidden');
    fixBtn.onclick = () => _applyTomanToTopupInput(fixTarget);
  }
  errBox.classList.remove('hidden');
}

function _applyTomanToTopupInput(tomanVal) {
  const inputEl = document.getElementById('topupAmountInput');
  if (!inputEl) return;
  const tabCurr = getActiveTopupTabCurrency();
  const nextVal = typeof window.convertTomanToDisplayNumber === 'function'
    ? window.convertTomanToDisplayNumber(tomanVal, { currency: tabCurr, roundUp: true })
    : Math.round(tomanVal);
  inputEl.dataset.curCurrency = tabCurr;
  inputEl.value = String(nextVal);
  updateTopupDisplays(getTopupAmountToman());
}

function _updateTopupPrecisionPreview(amt) {
  const box = document.getElementById('topupPrecisionPreview');
  const rateEl = document.getElementById('topupRatePreviewText');
  const estEl = document.getElementById('topupEstimatePreviewText');
  const clarifyEl = document.getElementById('topupSuffixClarifyText');
  if (!box || !rateEl || !estEl || !clarifyEl) return;

  const activeInv = typeof getActiveInvoiceType === 'function' ? getActiveInvoiceType() : null;
  if (activeInv) {
    box.classList.add('hidden');
    return;
  }

  const tab = window.currentTopupTab || 'card';
  const s = window.storeSettings || {};
  let rateHtml = '';
  let estText = '';
  let clarifyText = '';

  if (tab === 'card') {
    const isAuto = Boolean(s.card_auto_enabled);
    rateHtml = escapeHtml(isAuto
      ? _wTr('کارت‌به‌کارت آنی • تایید زیر 10 ثانیه', 'Auto Card • Instant Credit (<10s)')
      : _wTr('کارت‌به‌کارت دستی • بررسی توسط ادمین', 'Manual Card • Admin Review'));
    estText = amt > 0
      ? _wTr(`مبلغ پایه: ${Math.round(amt).toLocaleString('en-US')} تومان`, `Base: ${Math.round(amt).toLocaleString('en-US')} IRT`)
      : '';
    if (isAuto) {
      clarifyText = _wTr(
        'برای تطبیق خودکار پیامک بانک، یک رقم جزئی یکتا به مبلغ پایه اضافه می‌شود و دقیقاً همان مبلغ رزرو به کیف‌پولتان اضافه می‌گردد.',
        'A small unique Toman suffix is added to auto-match your bank transfer SMS and credit the exact reserved amount.'
      );
    }
  } else if (tab === 'stars') {
    const starsRate = Number(s.stars_rate_toman || 0);
    if (starsRate > 0) {
      const starsCnt = amt > 0 ? Math.max(1, Math.ceil(amt / starsRate)) : 0;
      rateHtml = escapeHtml(_wTr(
        `نرخ هر استار: ${Math.round(starsRate).toLocaleString('en-US')} تومان`,
        `1 Star = ${Math.round(starsRate).toLocaleString('en-US')} IRT`
      ));
      estText = starsCnt > 0 ? `${starsCnt} ⭐` : '';
    } else {
      rateHtml = escapeHtml(_wTr('نرخ استارز هنوز تنظیم نشده است', 'Stars rate not configured yet'));
      estText = '';
    }
  } else if (_TOPUP_PRECISION_CHAINS[tab]) {
    const meta = _TOPUP_PRECISION_CHAINS[tab];
    const rate = Number(s[meta.rateField] || 0);
    if (rate > 0) {
      const rateFmt = escapeHtml(Math.round(rate).toLocaleString('en-US'));
      const codeEsc = escapeHtml(meta.code);
      rateHtml = _wIsEn()
        ? `Live Rate: <span dir="ltr" class="inline-block bidi-isolate num-bidi">1 ${codeEsc} = ${rateFmt} IRT</span>`
        : `نرخ لحظه‌ای: <span dir="ltr" class="inline-block bidi-isolate num-bidi">1 ${codeEsc} = ${rateFmt} <span dir="rtl">تومان</span></span>`;
      if (amt > 0) {
        const estCoin = (amt / rate).toFixed(meta.decimals);
        estText = `≈ ${estCoin} ${meta.code}`;
      }
    } else {
      rateHtml = escapeHtml(_wTr(`شبکه ${meta.code}`, `${meta.code} Network`));
    }
    clarifyText = meta.memoBased
      ? _wTr(
          'در فاکتور TON یک کد کامنت (Memo) اختصاصی صادر می‌شود تا واریزی بلافاصله به حساب شما ثبت گردد.',
          'Your TON invoice includes a unique Memo/Comment for automatic matching.'
        )
      : _wTr(
          'در فاکتور نهایی رقم جزئی اعشار یکتا برای تشخیص خودکار تراکنش بدون تداخل اعمال می‌شود.',
          'Final invoice uses a unique fractional precision suffix so deposits match automatically.'
        );
  }

  if (!rateHtml && !estText) {
    box.classList.add('hidden');
    return;
  }
  rateEl.innerHTML = rateHtml;
  estEl.dir = tab === 'card' ? (_wIsEn() ? 'ltr' : 'rtl') : 'ltr';
  estEl.innerText = estText;
  estEl.classList.toggle('hidden', !estText);
  clarifyEl.innerText = clarifyText;
  clarifyEl.classList.toggle('hidden', !clarifyText);
  box.classList.remove('hidden');
}

function _syncTopupShortageBanner() {
  const banner = document.getElementById('topupShortageContextBanner');
  if (!banner) return;
  const saved = window._pendingShortageCheckoutPlan;
  const isFresh = Boolean(saved && saved.plan && (Date.now() - (saved.savedAt || 0)) < 30 * 60 * 1000 && Number(saved.shortageAmount) > 0);
  if (!isFresh) {
    banner.hidden = true;
    banner.classList.add('hidden');
    return;
  }
  const titleEl = document.getElementById('topupShortagePlanTitle');
  const descEl = document.getElementById('topupShortagePlanDesc');
  const applyBtn = document.getElementById('applyTopupShortageBtn');
  if (titleEl) {
    titleEl.innerText = _wTr(
      `شارژ جهت تکمیل خرید: ${saved.planTitle || ''}`,
      `Top up for plan: ${saved.planTitle || ''}`
    );
  }
  if (descEl) {
    const shortStr = `${Math.round(saved.shortageAmount).toLocaleString('en-US')} ${_wTr('تومان', 'Toman')}`;
    descEl.innerText = _wTr(
      `کمبود: ${shortStr} — پس از تایید، پیش‌فاکتور خرید خودکار باز می‌شود.`,
      `Shortage: ${shortStr} — checkout reopens automatically once credited.`
    );
  }
  if (applyBtn) {
    applyBtn.onclick = () => {
      _applyTomanToTopupInput(saved.shortageAmount);
      if (typeof hapticFeedback === 'function') hapticFeedback('selection');
    };
  }
  banner.hidden = false;
  banner.classList.remove('hidden');
}

async function _handleTopupPaymentConfirmed() {
  if (typeof syncUserDataWithApi === 'function') {
    try { await syncUserDataWithApi(window.currentAccountId, { refresh: true }); } catch (_) {}
  }
  const saved = window._pendingShortageCheckoutPlan;
  if (!saved || !saved.plan || (Date.now() - (saved.savedAt || 0)) >= 30 * 60 * 1000) return;
  const newBalance = Number(window.lastUserData?.user?.wallet_balance || 0);
  const planPrice = Number(saved.plan.price || 0);
  if (newBalance >= planPrice && typeof window.openCheckoutConfirmModal === 'function') {
    window._pendingShortageCheckoutPlan = null;
    _syncTopupShortageBanner();
    showToast(_wTr('✅ موجودی تامین شد! در حال بازگشت به پیش‌فاکتور خرید...', '✅ Balance ready! Reopening plan checkout...'), 'success', 3200);
    setTimeout(() => window.openCheckoutConfirmModal(saved.plan), 350);
  }
}

function _normalizeAndValidateTxHash(rawInput, currency) {
  const raw = String(rawInput || '').trim();
  const code = String(currency || '').trim().toUpperCase();
  if (!raw) {
    return { valid: false, txHash: '', extracted: false, reasonFa: '', reasonEn: '' };
  }
  let candidate = raw;
  let extracted = false;

  // Auto-extract transaction hash/signature from pasted explorer URLs
  if (/^https?:\/\//i.test(raw) || raw.includes('/tx/') || raw.includes('/transaction/')) {
    const hex64Match = raw.match(/(0x[a-fA-F0-9]{64}|[a-fA-F0-9]{64})(?:[/?#]|$)/i);
    if (hex64Match) {
      candidate = hex64Match[1];
      extracted = true;
    } else if (code === 'SOL') {
      const solMatch = raw.match(/\/tx\/([1-9A-HJ-NP-Za-km-z]{64,96})(?:[/?#]|$)/);
      if (solMatch) {
        candidate = solMatch[1];
        extracted = true;
      }
    }
  }

  candidate = candidate.replace(/\s+/g, '');

  if (code === 'POL' || code === 'BNB') {
    if (/^[a-fA-F0-9]{64}$/.test(candidate)) {
      candidate = `0x${candidate}`;
    }
    if (/^0x[a-fA-F0-9]{40}$/.test(candidate)) {
      return {
        valid: false,
        txHash: candidate,
        extracted,
        reasonFa: 'این آدرس کیف پول (42 کاراکتری) است؛ لطفاً هش تراکنش (0x و 64 کاراکتر) را وارد کنید.',
        reasonEn: 'This looks like a wallet address (42 chars), not a 66-char 0x transaction hash.',
      };
    }
    if (!/^0x[a-fA-F0-9]{64}$/.test(candidate)) {
      return {
        valid: false,
        txHash: candidate,
        extracted,
        reasonFa: 'فرمت هش نامعتبر است (باید با 0x شروع شده و 66 کاراکتر هگز باشد).',
        reasonEn: 'Invalid TxHash format (expected 0x followed by 64 hex characters).',
      };
    }
    return { valid: true, txHash: candidate, extracted, reasonFa: '', reasonEn: '' };
  }

  if (code === 'TRX') {
    if (/^T[1-9A-HJ-NP-Za-km-z]{33}$/.test(candidate)) {
      return {
        valid: false,
        txHash: candidate,
        extracted,
        reasonFa: 'این آدرس کیف پول ترون است؛ لطفاً شناسه تراکنش 64 کاراکتری (TxID) را وارد کنید.',
        reasonEn: 'This is a TRON wallet address, not a 64-char TxID.',
      };
    }
    const cleanTrx = candidate.replace(/^0x/i, '');
    if (/^[a-fA-F0-9]{64}$/.test(cleanTrx)) {
      return { valid: true, txHash: cleanTrx, extracted: extracted || cleanTrx !== raw, reasonFa: '', reasonEn: '' };
    }
    return {
      valid: false,
      txHash: candidate,
      extracted,
      reasonFa: 'شناسه تراکنش ترون باید 64 کاراکتر هگز (یا لینک مستقیم Tronscan) باشد.',
      reasonEn: 'TRON TxID must be a 64-char hex string (or Tronscan URL).',
    };
  }

  if (code === 'SOL') {
    if (!/^[1-9A-HJ-NP-Za-km-z]{64,96}$/.test(candidate)) {
      return {
        valid: false,
        txHash: candidate,
        extracted,
        reasonFa: 'فرمت Signature سولانا معتبر نیست (یا آدرس ولت وارد شده است).',
        reasonEn: 'Invalid Solana transaction Signature format.',
      };
    }
    return { valid: true, txHash: candidate, extracted, reasonFa: '', reasonEn: '' };
  }

  if (code === 'DOGE' || code === 'XRP' || code === 'XLM') {
    const cleanHex = candidate.replace(/^0x/i, '');
    if (!/^[a-fA-F0-9]{64}$/.test(cleanHex)) {
      return {
        valid: false,
        txHash: candidate,
        extracted,
        reasonFa: `شناسه تراکنش ${code} باید 64 کاراکتر هگز (یا لینک اکسپلورر) باشد.`,
        reasonEn: `${code} TxID must be a 64-char hex string (or explorer link).`,
      };
    }
    return { valid: true, txHash: cleanHex, extracted: extracted || cleanHex !== raw, reasonFa: '', reasonEn: '' };
  }

  return { valid: candidate.length >= 16, txHash: candidate, extracted, reasonFa: 'شناسه تراکنش کوتاه یا نامعتبر است.', reasonEn: 'Invalid transaction ID.' };
}
window.normalizeAndValidateCryptoTxHash = _normalizeAndValidateTxHash;

function _bindTxHashSmartInput(inputEl, hintEl, currency) {
  if (!inputEl || inputEl.dataset.smartTxBound === '1') return;
  inputEl.dataset.smartTxBound = '1';
  const evaluate = () => {
    const val = inputEl.value.trim();
    if (!val) {
      if (hintEl) hintEl.classList.add('hidden');
      return;
    }
    const res = _normalizeAndValidateTxHash(val, currency);
    if (res.extracted && res.txHash && res.txHash !== val) {
      inputEl.value = res.txHash;
    }
    if (!hintEl) return;
    if (res.valid) {
      if (res.extracted) {
        hintEl.innerText = _wTr('✓ هش تراکنش به‌صورت خودکار از لینک استخراج شد.', '✓ TxHash extracted from explorer link.');
        hintEl.className = 'text-[10.5px] mt-1 leading-snug t-success font-medium';
        hintEl.classList.remove('hidden');
      } else {
        hintEl.classList.add('hidden');
      }
    } else {
      hintEl.innerText = _wTr(res.reasonFa, res.reasonEn);
      hintEl.className = 'text-[10.5px] mt-1 leading-snug t-danger font-medium';
      hintEl.classList.remove('hidden');
    }
  };
  inputEl.addEventListener('input', evaluate);
  inputEl.addEventListener('blur', evaluate);
}

async function _runChainTxVerifyFlow({
  code,
  slug,
  btnEl,
  invoiceId,
  needInvoiceFa,
  needInvoiceEn,
  needTxFa,
  needTxEn,
  verifyOkFa,
  verifyOkEn,
  verifyErrFa,
  verifyErrEn,
  verifyApi,
  requireExplicitPaid = false,
  onPaidClear,
}) {
  if (!invoiceId) {
    showToast(_wTr(needInvoiceFa, needInvoiceEn));
    return;
  }
  const txInputEl = document.getElementById(`${slug}TxIdInput`);
  const rawTxId = txInputEl?.value?.trim();
  if (!rawTxId) {
    showToast(_wTr(needTxFa, needTxEn));
    return;
  }
  const txCheck = _normalizeAndValidateTxHash(rawTxId, code);
  if (!txCheck.valid) {
    const hintEl = document.getElementById(`${slug}TxIdValidationHint`);
    if (hintEl) {
      hintEl.innerText = _wTr(txCheck.reasonFa, txCheck.reasonEn);
      hintEl.className = 'text-[10.5px] mt-1 leading-snug t-danger font-medium';
      hintEl.classList.remove('hidden');
    }
    showToast(`⚠️ ${_wTr(txCheck.reasonFa, txCheck.reasonEn)}`, 'warning');
    return;
  }
  if (txInputEl && txCheck.txHash !== rawTxId) txInputEl.value = txCheck.txHash;
  const txId = txCheck.txHash;

  if (!btnEl) return;
  btnEl.disabled = true;
  btnEl.innerHTML = `<svg class="w-4 h-4 shrink-0 animate-spin" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg><span>${_wTr('در حال بررسی...', 'Checking...')}</span>`;
  try {
    const res = await verifyApi(invoiceId, txId);
    const isPaid = Boolean(res?.ok && (requireExplicitPaid ? res.paid : res.paid !== false));
    if (isPaid) {
      _saveLastTopupMethod(code);
      showToast(_wTr(verifyOkFa, verifyOkEn));
      if (typeof onPaidClear === 'function') onPaidClear();
      closeModal('topupModal');
      hapticFeedback('success');
      await _handleTopupPaymentConfirmed();
    } else {
      showToast(`❌ ${res?.message || _wTr(verifyErrFa, verifyErrEn)}`);
    }
  } catch (e) {
    showToast(
      _wTr('❌ اینترنت ناپایدار است؛ بررسی تراکنش انجام نشد.', '❌ Unstable connection; transaction verification failed.'),
      'error',
      6000,
      { actionLabel: _wTr('تلاش مجدد', 'Retry'), onRetry: () => btnEl?.click() }
    );
  } finally {
    btnEl.disabled = false;
    btnEl.innerHTML = `<svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg><span>${_wTr('بررسی وضعیت', 'Check Status')}</span>`;
  }
}

const _cardTopupGuardState = {
  phoneLocked: false,
  manualBlockUntilMs: 0,
  selectedImageBase64: null,
  selectedImageHash: null,
  selectedFileKey: null,
  selectedTextHash: null,
  knownDuplicateHashes: new Set(),
  recentPaidAutoAmounts: new Set(),
  serverRejectedKey: null,
  serverRejectedMsg: '',
};

const MANUAL_CARD_LOCK_HOURS = 1;
const MANUAL_CARD_LOCK_SECONDS = MANUAL_CARD_LOCK_HOURS * 3600;
let _manualCardLockTimerInterval = null;

function formatLockCountdownHHMMSS(totalSeconds) {
  const sec = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function _setManualSectionExpanded(expanded) {
  const manualSection = document.getElementById('manualCardTopupSection');
  const chevron = document.getElementById('manualReceiptToggleChevron');
  if (manualSection) manualSection.classList.toggle('hidden', !expanded);
  if (chevron) chevron.style.transform = expanded ? 'rotate(180deg)' : 'rotate(0deg)';
}

function syncManualReceiptVisibility(opts = {}) {
  const toggleWrap = document.getElementById('manualReceiptToggleWrapper');
  const lockBanner = document.getElementById('manualReceiptLockBanner');
  const toggleLabel = document.getElementById('manualToggleBtnText');
  const manualAllowed = window.storeSettings?.card_manual_receipt_enabled !== false;
  const autoEnabled = Boolean(window.storeSettings?.card_auto_enabled);
  const isLocked = _cardTopupGuardState.manualBlockUntilMs > Date.now();

  if (toggleLabel) {
    toggleLabel.innerText = autoEnabled
      ? _wTr('ارسال دستی تصویر فیش واریزی (اختیاری)', 'Manual Receipt Upload (Optional)')
      : _wTr('پرداخت کارت‌به‌کارت دستی (مشاهده کارت و ارسال فیش)', 'Manual Card Transfer (View Card & Upload Receipt)');
  }

  if (!manualAllowed) {
    toggleWrap?.classList.add('hidden');
    lockBanner?.classList.add('hidden');
    _setManualSectionExpanded(false);
    return;
  }

  if (isLocked) {
    toggleWrap?.classList.add('hidden');
    lockBanner?.classList.remove('hidden');
    _setManualSectionExpanded(false);
    return;
  }

  lockBanner?.classList.add('hidden');
  toggleWrap?.classList.remove('hidden');
  if (opts.collapse) {
    _setManualSectionExpanded(false);
  }
}

function applyManualCardLockState(blockedUntilIso, remainingSeconds = 0) {
  let targetMs = 0;
  if (blockedUntilIso) {
    const parsed = Date.parse(blockedUntilIso);
    if (!Number.isNaN(parsed)) targetMs = parsed;
  }
  if (!targetMs && Number(remainingSeconds) > 0) {
    targetMs = Date.now() + Number(remainingSeconds) * 1000;
  }

  if (_manualCardLockTimerInterval) {
    clearInterval(_manualCardLockTimerInterval);
    _manualCardLockTimerInterval = null;
  }

  const countdownEl = document.getElementById('manualReceiptLockCountdown');

  const now = Date.now();
  if (targetMs > now) {
    _cardTopupGuardState.manualBlockUntilMs = targetMs;
    if (window.storeSettings) {
      window.storeSettings.manual_card_blocked = true;
      window.storeSettings.manual_card_blocked_until = new Date(targetMs).toISOString();
    }
    syncManualReceiptVisibility();

    const updateTimer = () => {
      const remSecs = Math.max(0, Math.ceil((_cardTopupGuardState.manualBlockUntilMs - Date.now()) / 1000));
      if (countdownEl) countdownEl.innerText = formatLockCountdownHHMMSS(remSecs);
      if (remSecs <= 0) {
        applyManualCardLockState(null, 0);
      }
    };
    updateTimer();
    _manualCardLockTimerInterval = setInterval(updateTimer, 1000);
  } else {
    _cardTopupGuardState.manualBlockUntilMs = 0;
    if (window.storeSettings) {
      window.storeSettings.manual_card_blocked = false;
      window.storeSettings.manual_card_blocked_until = null;
      window.storeSettings.manual_card_block_remaining_seconds = 0;
    }
    if (countdownEl) countdownEl.innerText = formatLockCountdownHHMMSS(MANUAL_CARD_LOCK_SECONDS);
    syncManualReceiptVisibility();
  }

  if (typeof window.updateCardTopupSubmitState === 'function') {
    window.updateCardTopupSubmitState();
  }
}

async function _computeSha256Hex(bytes) {
  try {
    if (window.crypto?.subtle && bytes) {
      const digest = await window.crypto.subtle.digest('SHA-256', bytes);
      return Array.from(new Uint8Array(digest)).map(b => b.toString(16).padStart(2, '0')).join('');
    }
  } catch (e) {}
  return '';
}

async function computeReceiptImageFingerprint(dataUrl) {
  if (!dataUrl || typeof dataUrl !== 'string') return '';
  const b64 = dataUrl.includes('base64,') ? dataUrl.split('base64,')[1] : dataUrl;
  if (!b64 || b64.length < 32) return '';
  try {
    const raw = atob(b64);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
    const hex = await _computeSha256Hex(bytes);
    if (hex) return `img:${hex.slice(0, 48)}`;
  } catch (e) {}
  return `img_raw:${b64.length}:${b64.slice(0, 32)}`;
}

async function computeReceiptTextFingerprint(rawText) {
  const normalized = String(rawText || '').trim().replace(/\s+/g, ' ');
  if (!normalized) return '';
  try {
    if (typeof TextEncoder !== 'undefined') {
      const bytes = new TextEncoder().encode(normalized);
      const hex = await _computeSha256Hex(bytes);
      if (hex) return `text:${hex.slice(0, 48)}`;
    }
  } catch (e) {}
  return `text_raw:${normalized}`;
}

window.updateCardTopupSubmitState = function () {
  const submitCardBtn = document.getElementById('submitCardTopupBtn');
  const warningEl = document.getElementById('cardReceiptWarningBanner');
  if (!submitCardBtn) return;

  const setDisabled = (disabled, warnMsg = '') => {
    submitCardBtn.disabled = Boolean(disabled);
    submitCardBtn.classList.toggle('opacity-40', Boolean(disabled));
    submitCardBtn.classList.toggle('cursor-not-allowed', Boolean(disabled));
    if (warningEl) {
      if (warnMsg) {
        warningEl.textContent = warnMsg;
        warningEl.classList.remove('hidden');
      } else {
        warningEl.textContent = '';
        warningEl.classList.add('hidden');
      }
    }
  };

  if (_cardTopupGuardState.phoneLocked) {
    submitCardBtn.innerText = _wTr('🔒 نیاز به تأیید شماره تماس', '🔒 Phone Verification Required');
    setDisabled(true, '');
    return;
  }

  if (_cardTopupGuardState.manualBlockUntilMs > Date.now()) {
    submitCardBtn.innerText = _wTr(`🔒 ارسال دستی تا ${MANUAL_CARD_LOCK_HOURS} ساعت مسدود است`, `🔒 Manual receipts locked for ${MANUAL_CARD_LOCK_HOURS}h`);
    setDisabled(true, _wTr(
      `🔒 به دلیل وجود فاکتور کارت‌به‌کارت خودکار، تا ${MANUAL_CARD_LOCK_HOURS} ساعت امکان ثبت دستی فیش وجود ندارد.`,
      `🔒 Due to an auto card-to-card invoice, manual receipt uploads are locked for ${MANUAL_CARD_LOCK_HOURS} hours.`
    ));
    return;
  }

  submitCardBtn.innerText = _wTr('📤 ثبت و ارسال رسید پرداخت', '📤 Submit Payment Receipt');

  const amt = getTopupAmountToman();
  const minAmt = window.storeSettings?.topup_min_amount || 10000;
  const maxAmt = window.storeSettings?.topup_max_amount || 50000000;

  if (amt > 0 && _cardTopupGuardState.recentPaidAutoAmounts.has(amt)) {
    setDisabled(true, _wTr('⚠️ این مبلغ پیش‌تر به‌صورت خودکار تأیید و شارژ شده است؛ نیازی به ارسال فیش نیست.', '⚠️ This amount was already credited automatically; no receipt upload needed.'));
    return;
  }

  const dupImg = (
    (_cardTopupGuardState.selectedImageHash && _cardTopupGuardState.knownDuplicateHashes.has(_cardTopupGuardState.selectedImageHash))
    || (_cardTopupGuardState.selectedFileKey && _cardTopupGuardState.knownDuplicateHashes.has(_cardTopupGuardState.selectedFileKey))
  );
  if (dupImg) {
    setDisabled(true, _wTr('⚠️ این تصویر فیش قبلاً ثبت شده و تکراری است؛ لطفاً تصویر فیش جدید بارگذاری کنید.', '⚠️ This receipt image was already submitted; please upload a new receipt.'));
    return;
  }

  if (_cardTopupGuardState.selectedTextHash && _cardTopupGuardState.knownDuplicateHashes.has(_cardTopupGuardState.selectedTextHash)) {
    setDisabled(true, _wTr('⚠️ این کد پیگیری قبلاً ثبت شده و تکراری است؛ لطفاً کد جدید یا متن متفاوتی وارد کنید.', '⚠️ This reference code was already submitted; please enter a new one.'));
    return;
  }

  const currentKey = `${amt}|${_cardTopupGuardState.selectedImageHash || ''}|${_cardTopupGuardState.selectedTextHash || ''}`;
  if (_cardTopupGuardState.serverRejectedKey && _cardTopupGuardState.serverRejectedKey === currentKey) {
    setDisabled(true, _cardTopupGuardState.serverRejectedMsg || _wTr('⚠️ این درخواست قبلاً ثبت شده است.', '⚠️ This request has already been submitted.'));
    return;
  }

  const hasValidAmount = amt >= minAmt && amt <= maxAmt;
  const hasImage = Boolean(_cardTopupGuardState.selectedImageBase64);
  setDisabled(!(hasImage && hasValidAmount), '');
};

async function loadTopupInfo(options = {}) {
  try {
    const res = await window.api.getTopupInfo(options);
    if (res.ok) {
      window.storeSettings = res;
      if (Array.isArray(res.recent_paid_auto_amounts)) {
        _cardTopupGuardState.recentPaidAutoAmounts = new Set(res.recent_paid_auto_amounts.map(Number));
      }
      if (Array.isArray(res.recent_receipt_hashes)) {
        _cardTopupGuardState.knownDuplicateHashes = new Set(res.recent_receipt_hashes.filter(Boolean));
      }
      const isGraphic = res.card_graphical_view_enabled !== false;
      const graphicBox = document.getElementById('cardAutoGraphicBox');
      if (graphicBox) graphicBox.classList.toggle('hidden', !isGraphic);
      document.querySelectorAll('.card-graphic-box').forEach(el => el.classList.toggle('hidden', !isGraphic));
      document.querySelectorAll('.card-classic-box').forEach(el => el.classList.toggle('hidden', isGraphic));

      const cardNumEl = document.getElementById('topupCardNumber');
      const cardHolderEl = document.getElementById('topupCardHolder');
      const manualClassicNum = document.getElementById('manualClassicNumber');
      const manualClassicHolder = document.getElementById('manualClassicHolder');
      const graphicNum = document.getElementById('graphicCardNumberDisplay');
      const graphicHolder = document.getElementById('graphicCardHolderDisplay');
      const rawNum = res.card_number || '----';
      const rawHolder = res.card_holder || _wTr('مدیریت سرور', 'Store Admin');

      if (cardNumEl) renderBluCardNumber(cardNumEl, rawNum);
      if (cardHolderEl) cardHolderEl.innerText = rawHolder;
      if (graphicNum) renderBluCardNumber(graphicNum, rawNum);
      if (graphicHolder) graphicHolder.innerText = rawHolder;
      const manualGraphicNum = document.getElementById('manualGraphicCardNumberDisplay');
      const manualGraphicHolder = document.getElementById('manualGraphicCardHolderDisplay');
      if (manualGraphicNum) renderBluCardNumber(manualGraphicNum, rawNum);
      if (manualGraphicHolder) manualGraphicHolder.innerText = rawHolder;
      if (manualClassicNum) manualClassicNum.innerText = formatCardNumberDisplay(rawNum);
      if (manualClassicHolder) manualClassicHolder.innerText = rawHolder;
      applyBluBankCardTheme(res.card_blubank_color || 'rose', res.card_template || 'blubank');
      const bankMeta = res.card_bank_info || window.resolveIranianBankFromCard?.(rawNum, _wIsEn() ? 'en' : 'fa');
      const bankLabel = bankMeta ? `🏦 ${_wIsEn() ? (bankMeta.name_en || bankMeta.name) : (bankMeta.name_fa || bankMeta.name)}` : '';
      ['cardAutoBankBadge', 'cardManualBankBadge'].forEach(bid => {
        const bEl = document.getElementById(bid);
        if (!bEl) return;
        if (bankLabel) {
          bEl.textContent = bankLabel;
          bEl.className = `badge ${bankMeta.badgeClass || 's-info-soft'} text-[10px] font-bold`;
          bEl.classList.remove('hidden');
        } else {
          bEl.classList.add('hidden');
        }
      });
      if (window.renderUserWalletCard) window.renderUserWalletCard();

      const hasCard = res.card_enabled === true;
      const hasStars = res.stars_enabled === true;
      const hasCrypto = res.crypto_enabled === true;
      const hasTrx = res.trx_enabled === true;
      const hasPol = res.pol_enabled === true;
      const hasBnb = res.bnb_enabled === true;
      const hasDoge = res.doge_enabled === true;
      const hasSol = res.sol_enabled === true;
      const hasXrp = res.xrp_enabled === true;
      const hasXlm = res.xlm_enabled === true;
      const anyMethodEnabled = hasCard || hasStars || hasCrypto || hasTrx || hasPol || hasBnb || hasDoge || hasSol || hasXrp || hasXlm;

      const tabsContainer = document.getElementById('topupMethodTabs');
      const amountSection = document.getElementById('topupAmountSection');
      const disabledState = document.getElementById('topupAllDisabledState');
      const viewCard = document.getElementById('topupCardView');
      const viewStars = document.getElementById('topupStarsView');
      const viewCrypto = document.getElementById('topupCryptoView');
      const viewTrx = document.getElementById('topupTrxView');
      const viewPol = document.getElementById('topupPolView');
      const viewBnb = document.getElementById('topupBnbView');
      const viewDoge = document.getElementById('topupDogeView');
      const viewSol = document.getElementById('topupSolView');
      const viewXrp = document.getElementById('topupXrpView');
      const viewXlm = document.getElementById('topupXlmView');

      if (!anyMethodEnabled) {
        tabsContainer?.classList.add('hidden');
        amountSection?.classList.add('hidden');
        document.getElementById('topupGatewayCheckWarning')?.classList.add('hidden');
        [viewCard, viewStars, viewCrypto, viewTrx, viewPol, viewBnb, viewDoge, viewSol, viewXrp, viewXlm].forEach(v => v?.classList.add('hidden'));
        disabledState?.classList.remove('hidden');
      } else {
        disabledState?.classList.add('hidden');
        document.getElementById('topupGatewayCheckWarning')?.classList.toggle('hidden', Boolean(getActiveInvoiceType()));
        tabsContainer?.classList.remove('hidden');
        amountSection?.classList.remove('hidden');

        document.getElementById('topupMethodCardBtn')?.classList.toggle('hidden', !hasCard);
        document.getElementById('topupMethodCryptoBtn')?.classList.toggle('hidden', !hasCrypto);
        document.getElementById('topupMethodTrxBtn')?.classList.toggle('hidden', !hasTrx);
        document.getElementById('topupMethodPolBtn')?.classList.toggle('hidden', !hasPol);
        document.getElementById('topupMethodBnbBtn')?.classList.toggle('hidden', !hasBnb);
        document.getElementById('topupMethodDogeBtn')?.classList.toggle('hidden', !hasDoge);
        document.getElementById('topupMethodSolBtn')?.classList.toggle('hidden', !hasSol);
        document.getElementById('topupMethodXrpBtn')?.classList.toggle('hidden', !hasXrp);
        document.getElementById('topupMethodXlmBtn')?.classList.toggle('hidden', !hasXlm);
        document.getElementById('topupMethodStarsBtn')?.classList.toggle('hidden', !hasStars);

        const activeMethod = window.currentTopupTab || 'card';
        const methodEnabledMap = {
          card: hasCard,
          crypto: hasCrypto,
          trx: hasTrx,
          pol: hasPol,
          bnb: hasBnb,
          doge: hasDoge,
          sol: hasSol,
          xrp: hasXrp,
          xlm: hasXlm,
          stars: hasStars,
        };
        if (!methodEnabledMap[activeMethod]) {
          const fallback = ['card', 'crypto', 'trx', 'pol', 'bnb', 'doge', 'sol', 'xrp', 'xlm', 'stars'].find(k => methodEnabledMap[k]);
          if (fallback) switchTopupTab(fallback);
        }
      }

      const cardPhoneWarning = document.getElementById('cardPhoneVerificationWarning');
      const cardDetailsBox = document.getElementById('topupCardDetailsBox');
      const cardUploadBtn = document.getElementById('uploadCardReceiptImageBtn');
      if (res.card_require_phone_verification && !res.is_phone_verified) {
        _cardTopupGuardState.phoneLocked = true;
        if (cardUploadBtn) {
          cardUploadBtn.disabled = true;
          cardUploadBtn.classList.add('opacity-40', 'cursor-not-allowed');
        }
      } else {
        _cardTopupGuardState.phoneLocked = false;
        if (cardUploadBtn) {
          cardUploadBtn.disabled = false;
          cardUploadBtn.classList.remove('opacity-40', 'cursor-not-allowed');
        }
      }
      _syncCardCurrencyLock();
      window.updateCardTopupSubmitState();

      const cardAutoContainer = document.getElementById('cardAutoTopupContainer');
      if (res.card_auto_enabled) {
        if (cardAutoContainer) cardAutoContainer.classList.remove('hidden');
        checkActiveCardAutoInvoice();
      } else {
        if (cardAutoContainer) cardAutoContainer.classList.add('hidden');
      }
      applyManualCardLockState(
        res.manual_card_blocked ? res.manual_card_blocked_until : null,
        res.manual_card_block_remaining_seconds || 0
      );
      syncManualReceiptVisibility();
      syncActiveInvoicesWithServer();
      window.syncTopupModalCurrencyUI();
    }
  } catch (err) {}
}

let cryptoCountdownTimerInterval = null;

function getActiveInvoiceType() {
  if (activeCardAutoUuid) return 'CARD';
  if (currentTopupInvoice && currentTopupInvoice.id) return 'TON';
  if (_standardChainState.TRX.invoice?.id) return 'TRX';
  if (_standardChainState.POL.invoice?.id) return 'POL';
  for (const code of Object.keys(_EXTRA_CHAIN_CONFIGS)) {
    if (_extraChainState[code]?.invoice?.id) return code;
  }
  return null;
}

function updateTopupMutexUI() {
  const activeType = getActiveInvoiceType();
  const amountSection = document.getElementById('topupAmountSection');
  const tabs = [
    { el: document.getElementById('topupMethodCardBtn'), type: 'CARD' },
    { el: document.getElementById('topupMethodCryptoBtn'), type: 'TON' },
    { el: document.getElementById('topupMethodTrxBtn'), type: 'TRX' },
    { el: document.getElementById('topupMethodPolBtn'), type: 'POL' },
    { el: document.getElementById('topupMethodBnbBtn'), type: 'BNB' },
    { el: document.getElementById('topupMethodDogeBtn'), type: 'DOGE' },
    { el: document.getElementById('topupMethodSolBtn'), type: 'SOL' },
    { el: document.getElementById('topupMethodXrpBtn'), type: 'XRP' },
    { el: document.getElementById('topupMethodXlmBtn'), type: 'XLM' },
    { el: document.getElementById('topupMethodStarsBtn'), type: null },
  ];

  const cardCurrencyLocked = _syncCardCurrencyLock();
  const hideAmountForCardLock = (window.currentTopupTab || 'card') === 'card' && cardCurrencyLocked;
  const anyMethodContainerHidden = document.getElementById('topupMethodTabs')?.classList.contains('hidden');

  const gwWarnEl = document.getElementById('topupGatewayCheckWarning');
  if (gwWarnEl) {
    gwWarnEl.classList.toggle('hidden', Boolean(activeType || anyMethodContainerHidden));
  }

  if (activeType || hideAmountForCardLock || anyMethodContainerHidden) {
    if (amountSection) amountSection.classList.add('hidden');
  } else {
    if (amountSection) amountSection.classList.remove('hidden');
  }
  if (activeType) {
    tabs.forEach(({ el, type }) => {
      if (!el) return;
      if (type === activeType) el.classList.remove('opacity-40');
      else el.classList.add('opacity-40');
    });
  } else {
    tabs.forEach(({ el }) => {
      if (el) el.classList.remove('opacity-40');
    });
  }
  _updateTopupPrecisionPreview(getTopupAmountToman());
  _syncCryptoPollBar();
}

function switchTopupTab(tab) {
  const activeType = getActiveInvoiceType();
  if (activeType) {
    const requiredTabMap = {
      CARD: 'card',
      TRX: 'trx',
      POL: 'pol',
      BNB: 'bnb',
      DOGE: 'doge',
      SOL: 'sol',
      XRP: 'xrp',
      XLM: 'xlm',
      TON: 'crypto',
    };
    const requiredTab = requiredTabMap[activeType] || 'crypto';
    if (tab !== requiredTab) {
      if (window.showToast) {
        const typeLabelMap = {
          CARD: _wTr('کارت‌به‌کارت', 'Card-to-Card'),
          TRX: _wTr('ترون (TRX)', 'TRON (TRX)'),
          POL: _wTr('پلیگان (POL)', 'Polygon (POL)'),
          BNB: _wTr('بایننس کوین (BNB)', 'BNB (BSC)'),
          DOGE: _wTr('دوج‌کوین (DOGE)', 'Dogecoin (DOGE)'),
          SOL: _wTr('سولانا (SOL)', 'Solana (SOL)'),
          XRP: _wTr('ریپل (XRP)', 'Ripple (XRP)'),
          XLM: _wTr('استلار (XLM)', 'Stellar (XLM)'),
          TON: _wTr('تون (TON)', 'TON'),
        };
        const typeName = typeLabelMap[activeType] || activeType;
        window.showToast(
          _wTr(`شما یک فاکتور فعال در جریان (${typeName}) دارید. لطفاً ابتدا آن را پرداخت یا لغو نمایید.`, `You have an active pending invoice (${typeName}). Please pay or cancel it first.`),
          'warning'
        );
      }
      return;
    }
  }
  window.currentTopupTab = tab;
  const tabMap = {
    card: { btn: document.getElementById('topupMethodCardBtn'), view: document.getElementById('topupCardView') },
    stars: { btn: document.getElementById('topupMethodStarsBtn'), view: document.getElementById('topupStarsView') },
    crypto: { btn: document.getElementById('topupMethodCryptoBtn'), view: document.getElementById('topupCryptoView') },
    trx: { btn: document.getElementById('topupMethodTrxBtn'), view: document.getElementById('topupTrxView') },
    pol: { btn: document.getElementById('topupMethodPolBtn'), view: document.getElementById('topupPolView') },
    bnb: { btn: document.getElementById('topupMethodBnbBtn'), view: document.getElementById('topupBnbView') },
    doge: { btn: document.getElementById('topupMethodDogeBtn'), view: document.getElementById('topupDogeView') },
    sol: { btn: document.getElementById('topupMethodSolBtn'), view: document.getElementById('topupSolView') },
    xrp: { btn: document.getElementById('topupMethodXrpBtn'), view: document.getElementById('topupXrpView') },
    xlm: { btn: document.getElementById('topupMethodXlmBtn'), view: document.getElementById('topupXlmView') },
  };

  Object.values(tabMap).forEach(({ btn, view }) => {
    if (btn) {
      btn.classList.remove('tab-pill-active', 'font-bold');
      btn.classList.add('t-muted', 'font-medium');
    }
    if (view) view.classList.add('hidden');
  });

  const target = tabMap[tab];
  if (target) {
    target.btn?.classList.add('tab-pill-active', 'font-bold');
    target.btn?.classList.remove('t-muted', 'font-medium');
    target.view?.classList.remove('hidden');
  }
  window.syncTopupModalCurrencyUI();
  updateTopupMutexUI();
}

function switchToCryptoTab() { switchTopupTab('crypto'); }
function switchToCardTab() { switchTopupTab('card'); }

let cardAutoTimerInterval = null;
let cardAutoPollingInterval = null;
let activeCardAutoUuid = null;

async function checkActiveCardAutoInvoice() {
  try {
    const res = await window.api.getCardAutoStatus();
    if (res && res.ok) {
      if (res.manual_card_blocked) {
        applyManualCardLockState(res.manual_card_blocked_until, res.manual_card_block_remaining_seconds || 0);
      } else if (typeof res.manual_card_blocked === 'boolean') {
        applyManualCardLockState(null, 0);
      }
      if (res.status === 'pending' && res.invoice_uuid) {
        renderCardAutoInvoice(res);
      }
    }
  } catch (e) {}
}

function renderCardAutoInvoice(inv) {
  activeCardAutoUuid = inv.invoice_uuid;
  const initialBox = document.getElementById('cardAutoInitialBox');
  const detailsBox = document.getElementById('cardAutoInvoiceDetails');
  if (initialBox) initialBox.classList.add('hidden');
  if (detailsBox) detailsBox.classList.remove('hidden');

  const isGraphic = (inv.card_graphical_view_enabled ?? window.storeSettings?.card_graphical_view_enabled) !== false;
  const graphicBox = document.getElementById('cardAutoGraphicBox');
  if (graphicBox) graphicBox.classList.toggle('hidden', !isGraphic);
  document.querySelectorAll('.card-graphic-box').forEach(el => el.classList.toggle('hidden', !isGraphic));
  document.querySelectorAll('.card-classic-box').forEach(el => el.classList.toggle('hidden', isGraphic));

  const exactTomanEl = document.getElementById('cardAutoExactToman');
  const exactRialEl = document.getElementById('cardAutoExactRial');
  const cardNumEl = document.getElementById('cardAutoCardNumber');
  const cardHolderEl = document.getElementById('cardAutoCardHolder');
  const autoClassicNum = document.getElementById('cardAutoClassicNumber');
  const autoClassicHolder = document.getElementById('cardAutoClassicHolder');
  const graphicNum = document.getElementById('graphicCardNumberDisplay');
  const graphicHolder = document.getElementById('graphicCardHolderDisplay');
  const numToDisplay = inv.card_number || window.storeSettings?.card_number || '----';
  const holderToDisplay = inv.card_holder || window.storeSettings?.card_holder || _wTr('مدیریت سرور', 'Store Admin');

  if (exactTomanEl) {
    const tomanVal = Number(inv.exact_amount || 0).toLocaleString('en-US');
    exactTomanEl.innerHTML = `<span class="font-sans font-bold">${tomanVal}</span> <span class="text-xs font-medium">${_wTr('تومان', 'Toman')}</span>`;
  }
  if (exactRialEl) {
    const rialVal = Number(inv.exact_rial || (inv.exact_amount * 10) || 0).toLocaleString('en-US');
    exactRialEl.innerHTML = `<span class="font-sans font-bold">${rialVal}</span> <span class="text-xs font-medium">${_wTr('ریال', 'Rial')}</span>`;
  }
  if (cardNumEl) renderBluCardNumber(cardNumEl, numToDisplay);
  if (cardHolderEl) cardHolderEl.innerText = holderToDisplay;
  if (graphicNum) renderBluCardNumber(graphicNum, numToDisplay);
  if (graphicHolder) graphicHolder.innerText = holderToDisplay;
  if (autoClassicNum) autoClassicNum.innerText = formatCardNumberDisplay(numToDisplay);
  if (autoClassicHolder) autoClassicHolder.innerText = holderToDisplay;
  applyBluBankCardTheme(inv.card_blubank_color || window.storeSettings?.card_blubank_color || 'rose', inv.card_template || window.storeSettings?.card_template || 'blubank');

  startCardAutoCountdownTimer(inv.remaining_seconds || 3600);
  startCardAutoPolling(inv.invoice_uuid);
  updatePendingCardUI(inv, inv.remaining_seconds || 3600, 'CARD');
  const lockUntil = inv.manual_card_blocked_until || window.storeSettings?.manual_card_blocked_until || new Date(Date.now() + MANUAL_CARD_LOCK_SECONDS * 1000).toISOString();
  applyManualCardLockState(lockUntil, inv.manual_card_block_remaining_seconds || MANUAL_CARD_LOCK_SECONDS);
  updateTopupMutexUI();
}

function startCardAutoCountdownTimer(seconds) {
  if (cardAutoTimerInterval) {
    clearInterval(cardAutoTimerInterval);
    cardAutoTimerInterval = null;
  }
  let remaining = seconds || 3600;
  const timerEl = document.getElementById('cardAutoCountdownTimer');

  const updateDisplay = () => {
    if (remaining <= 0) {
      clearInterval(cardAutoTimerInterval);
      cardAutoTimerInterval = null;
      if (timerEl) timerEl.innerText = _wTr('00:00 (منقضی شد)', '00:00 (Expired)');
      if (window.activePendingInvoiceType === 'CARD') {
        const pendingTimer = document.getElementById('activeCryptoPendingTimer');
        if (pendingTimer) pendingTimer.innerText = _wTr('00:00 (منقضی شد)', '00:00 (Expired)');
        updatePendingCardUI(null);
      }
      stopCardAutoPolling();
      return;
    }
    const mins = Math.floor(remaining / 60);
    const secs = remaining % 60;
    const timeStr = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    if (timerEl) {
      timerEl.innerText = timeStr;
    }
    if (window.activePendingInvoiceType === 'CARD') {
      const pendingTimer = document.getElementById('activeCryptoPendingTimer');
      if (pendingTimer) pendingTimer.innerText = timeStr;
    }
    remaining--;
  };
  updateDisplay();
  cardAutoTimerInterval = setInterval(updateDisplay, 1000);
}

function startCardAutoPolling(uuid) {
  stopCardAutoPolling();
  cardAutoPollingInterval = setInterval(async () => {
    try {
      const res = await window.api.getCardAutoStatus(uuid);
      if (res && res.ok) {
        if (res.status === 'paid') {
          stopCardAutoPolling();
          if (cardAutoTimerInterval) {
            clearInterval(cardAutoTimerInterval);
            cardAutoTimerInterval = null;
          }
          if (window.showToast) {
            window.showToast(_wTr('✅ پرداخت شما با موفقیت تأیید شد و کیف پول شارژ گردید!', '✅ Payment confirmed and wallet topped up!'), 'success');
          }
          window.hapticFeedback?.('success');
          resetCardAutoUI();
          applyManualCardLockState(res.manual_card_blocked ? res.manual_card_blocked_until : null, res.manual_card_block_remaining_seconds || 0);
          if (typeof closeModal === 'function') closeModal('topupModal');
          _saveLastTopupMethod('card');
          await _handleTopupPaymentConfirmed();
        } else if (res.status === 'expired' || res.status === 'cancelled') {
          stopCardAutoPolling();
          resetCardAutoUI();
          applyManualCardLockState(res.manual_card_blocked ? res.manual_card_blocked_until : null, res.manual_card_block_remaining_seconds || 0);
        }
      }
    } catch (e) {}
  }, 4000);
}

function stopCardAutoPolling() {
  if (cardAutoPollingInterval) {
    clearInterval(cardAutoPollingInterval);
    cardAutoPollingInterval = null;
  }
}

function resetCardAutoUI() {
  activeCardAutoUuid = null;
  const initialBox = document.getElementById('cardAutoInitialBox');
  const detailsBox = document.getElementById('cardAutoInvoiceDetails');
  if (initialBox) initialBox.classList.remove('hidden');
  if (detailsBox) detailsBox.classList.add('hidden');
  if (window.activePendingInvoiceType === 'CARD') {
    updatePendingCardUI(null);
  }
  updateTopupMutexUI();
}

window.createCardAutoInvoice = async function () {
  if (isCardCurrencyLocked()) {
    _syncCardCurrencyLock();
    if (window.showToast) {
      window.showToast(_wTr('درگاه کارت‌به‌کارت فقط با واحد تومان فعال است.', 'Card-to-Card is only active in Toman currency.'), 'warning');
    }
    return;
  }
  const amount = getTopupAmountToman();
  if (!validateTopupAmount(amount)) return;
  const btn = document.getElementById('createCardAutoInvoiceBtn');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="inline-block animate-spin mr-1">⌛</span> ${_wTr('در حال ایجاد فاکتور...', 'Creating invoice...')}`;
  }
  try {
    const res = await window.api.createCardAutoInvoice(amount);
    if (res && res.ok) {
      if (window.storeSettings) {
        window.storeSettings.manual_card_blocked = true;
        window.storeSettings.manual_card_blocked_until = res.manual_card_blocked_until || new Date(Date.now() + MANUAL_CARD_LOCK_SECONDS * 1000).toISOString();
        window.storeSettings.manual_card_block_remaining_seconds = res.manual_card_block_remaining_seconds || MANUAL_CARD_LOCK_SECONDS;
      }
      renderCardAutoInvoice(res);
      if (window.showToast) window.showToast(_wTr('فاکتور پرداخت هوشمند با موفقیت ایجاد شد.', 'Smart payment invoice created successfully.'), 'success');
    } else {
      if (window.showToast) window.showToast(res?.message || _wTr('خطا در ایجاد فاکتور', 'Error creating invoice'), 'error');
    }
  } catch (err) {
    if (window.showToast) window.showToast(_wTr('خطا در برقراری ارتباط با سرور', 'Server connection error'), 'error');
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block icon-white" width="16" height="16" alt="" /> <span class="text-white">${_wTr('ایجاد فاکتور پرداخت آنی کارت‌به‌کارت', 'Create Instant Card Payment Invoice')}</span>`;
    }
  }
};

window.checkCardAutoStatus = async function (isManual = false) {
  if (!activeCardAutoUuid) return;
  const chkBtn = document.getElementById('checkCardAutoStatus');
  if (isManual && chkBtn) {
    chkBtn.disabled = true;
    chkBtn.innerHTML = `<svg class="w-4 h-4 shrink-0 animate-spin" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg><span>${_wTr('در حال بررسی...', 'Checking...')}</span>`;
  }
  try {
    const res = await window.api.getCardAutoStatus(activeCardAutoUuid);
    if (res && res.ok) {
      if (res.status === 'paid') {
        stopCardAutoPolling();
        if (window.showToast) window.showToast(_wTr('✅ پرداخت تایید شد و حساب شما شارژ گردید!', '✅ Payment confirmed and account topped up!'), 'success');
        resetCardAutoUI();
        applyManualCardLockState(res.manual_card_blocked ? res.manual_card_blocked_until : null, res.manual_card_block_remaining_seconds || 0);
        if (typeof syncUserDataWithApi === 'function') syncUserDataWithApi(window.currentAccountId);
        if (typeof closeModal === 'function') closeModal('topupModal');
      } else if (res.status === 'expired') {
        if (window.showToast) window.showToast(_wTr('مهلت پرداخت این فاکتور به پایان رسیده است.', 'This invoice payment window has expired.'), 'warning');
        resetCardAutoUI();
        applyManualCardLockState(res.manual_card_blocked ? res.manual_card_blocked_until : null, res.manual_card_block_remaining_seconds || 0);
      } else if (isManual) {
        if (window.showToast) window.showToast(_wTr('هنوز پیامی مبنی بر واریز دریافت نشده است؛ لطفاً پس از واریز صبور باشید.', 'No bank deposit notification received yet; please wait shortly after paying.'), 'info');
      }
    }
  } catch (e) {} finally {
    if (isManual && chkBtn) {
      chkBtn.disabled = false;
      chkBtn.innerHTML = `<svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg><span>${_wTr('بررسی وضعیت', 'Check Status')}</span>`;
    }
  }
};

window.cancelCardAutoInvoice = async function () {
  if (!activeCardAutoUuid) {
    resetCardAutoUI();
    applyManualCardLockState(null, 0);
    return;
  }
  try {
    const cancelRes = await window.api.cancelCardAutoInvoice(activeCardAutoUuid);
    if (cancelRes && cancelRes.ok === false) {
      if (window.showToast) window.showToast(cancelRes.message || _wTr('امکان لغو این فاکتور وجود ندارد.', 'Cannot cancel this invoice.'), 'warning');
      await loadTopupInfo();
      return;
    }
    stopCardAutoPolling();
    if (cardAutoTimerInterval) {
      clearInterval(cardAutoTimerInterval);
      cardAutoTimerInterval = null;
    }
    resetCardAutoUI();
    applyManualCardLockState(
      cancelRes?.manual_card_blocked ? cancelRes.manual_card_blocked_until : null,
      cancelRes?.manual_card_block_remaining_seconds || 0
    );
    await loadTopupInfo();
    if (window.showToast) window.showToast(_wTr('فاکتور پرداخت لغو گردید.', 'Payment invoice cancelled.'), 'info');
  } catch (e) {}
};

window.copyCardNumber = function (btnEl) {
  const el = document.getElementById('cardAutoCardNumber') || document.getElementById('topupCardNumber');
  const card = el?.innerText?.trim();
  if (card && !card.includes('----') && !card.includes('ثبت نشده')) {
    const cleanDigits = card.replace(/[^\d]/g, '');
    const targetBtn = btnEl || document.getElementById('copyCardAutoBtn') || document.getElementById('copyTopupCardBtn');
    const copyFn = typeof copyToClipboard === 'function' ? copyToClipboard : window.copyToClipboard;
    if (copyFn) copyFn(cleanDigits || card, _wTr('📋 شماره کارت در کلیپ‌بورد کپی شد.', '📋 Card number copied.'), 'success', targetBtn);
  } else {
    if (typeof showToast === 'function') showToast(_wTr('⚠️ شماره کارتی برای کپی کردن یافت نشد.', '⚠️ No card number found to copy.'));
  }
};

window.copyCardAutoAmount = function (type) {
  const el = type === 'rial' ? document.getElementById('cardAutoExactRial') : document.getElementById('cardAutoExactToman');
  const text = el?.innerText?.trim() || '';
  const digits = text.replace(/[^\d]/g, '');
  if (digits) {
    const unitLabel = type === 'rial' ? _wTr('ریال', 'Rial') : _wTr('تومان', 'Toman');
    copyToClipboard(digits, _wTr(`📋 مبلغ (${unitLabel}) در کلیپ‌بورد کپی شد.`, `📋 Amount (${unitLabel}) copied.`));
  }
};

window.toggleManualReceiptUpload = function () {
  const section = document.getElementById('manualCardTopupSection');
  if (window.storeSettings?.card_manual_receipt_enabled === false) {
    _setManualSectionExpanded(false);
    if (window.showToast) {
      window.showToast(
        _wTr('❌ ارسال دستی تصویر فیش واریزی در حال حاضر غیرفعال است.', '❌ Manual receipt upload is currently disabled.'),
        'warning'
      );
    }
    return;
  }
  if (_cardTopupGuardState.manualBlockUntilMs > Date.now()) {
    _setManualSectionExpanded(false);
    if (window.showToast) {
      const rem = formatLockCountdownHHMMSS(Math.ceil((_cardTopupGuardState.manualBlockUntilMs - Date.now()) / 1000));
      window.showToast(
        _wTr(
          `🔒 تا ${MANUAL_CARD_LOCK_HOURS} ساعت پس از ایجاد یا استفاده از فاکتور کارت‌به‌کارت خودکار (${rem})، امکان ارسال دستی فیش وجود ندارد.`,
          `🔒 Manual receipt uploads are locked for ${MANUAL_CARD_LOCK_HOURS}h after an auto card invoice (${rem}).`
        ),
        'warning'
      );
    }
    return;
  }
  if (section) {
    const willExpand = section.classList.contains('hidden');
    _setManualSectionExpanded(willExpand);
    if (typeof window.updateCardTopupSubmitState === 'function') {
      window.updateCardTopupSubmitState();
    }
  }
};

window.activePendingInvoiceType = null;

function updatePendingCardUI(invoice, remainingSec, type = 'TON') {
  const card = document.getElementById('activeCryptoPendingCard');
  if (!card) return;
  if (!invoice) {
    window.activePendingInvoiceType = null;
    card.classList.add('hidden');
    return;
  }
  window.activePendingInvoiceType = type;
  card.classList.remove('hidden');

  const titleEl = document.getElementById('activePendingCardTitle');
  if (titleEl) {
    const titleMap = {
      TRX: _wTr('فاکتور ترون (TRX) در جریان', 'Active TRON (TRX) Invoice'),
      POL: _wTr('فاکتور پلیگان (POL) در جریان', 'Active Polygon (POL) Invoice'),
      BNB: _wTr('فاکتور بایننس کوین (BNB) در جریان', 'Active BNB (BSC) Invoice'),
      DOGE: _wTr('فاکتور دوج‌کوین (DOGE) در جریان', 'Active Dogecoin (DOGE) Invoice'),
      SOL: _wTr('فاکتور سولانا (SOL) در جریان', 'Active Solana (SOL) Invoice'),
      CARD: _wTr('فاکتور کارت‌به‌کارت در جریان', 'Active Card Payment Invoice'),
    };
    titleEl.innerText = titleMap[type] || _wTr('فاکتور تون (TON) در جریان', 'Active TON Invoice');
  }

  const amtEl = document.getElementById('activeCryptoPendingAmount');
  if (amtEl) {
    if (type === 'TRX') {
      amtEl.innerHTML = `<span class="num-bidi" dir="ltr">${escapeHtml(String(invoice.amount_trx || invoice.amount_ton || ''))} TRX</span>`;
    } else if (type === 'POL') {
      amtEl.innerHTML = `<span class="num-bidi" dir="ltr">${escapeHtml(String(invoice.amount_pol || invoice.amount_ton || ''))} POL</span>`;
    } else if (_EXTRA_CHAIN_CONFIGS[type]) {
      const cfg = _EXTRA_CHAIN_CONFIGS[type];
      const dispAmt = invoice[cfg.amountField] || invoice.amount_ton || '';
      amtEl.innerHTML = `<span class="num-bidi" dir="ltr">${escapeHtml(String(dispAmt))} ${cfg.code}</span>`;
    } else if (type === 'CARD') {
      const rial = invoice.exact_rial || (Number(invoice.exact_amount || 0) * 10);
      amtEl.innerHTML = `<span class="num-bidi" dir="ltr">${Number(rial).toLocaleString('en-US')}</span> ${escapeHtml(_wTr('ریال', 'Rial'))}`;
    } else {
      amtEl.innerHTML = `<span class="num-bidi" dir="ltr">${escapeHtml(String(invoice.amount_ton || ''))} TON</span>`;
    }
  }

  const timerEl = document.getElementById('activeCryptoPendingTimer');
  if (timerEl && remainingSec !== undefined) {
    const mins = Math.max(0, Math.floor(remainingSec / 60));
    const secs = Math.max(0, remainingSec % 60);
    timerEl.innerText = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }
}

function getActiveCryptoStorageKey() {
  const tgId = window.lastUserData?.user?.telegram_id || window.Telegram?.WebApp?.initDataUnsafe?.user?.id || 'default';
  return `remna_active_crypto_invoice_${tgId}`;
}

function startCryptoCountdownTimer(seconds = 3600) {
  if (cryptoCountdownTimerInterval) {
    clearInterval(cryptoCountdownTimerInterval);
    cryptoCountdownTimerInterval = null;
  }
  let targetEnd = Date.now() + (seconds * 1000);
  try {
    const raw = localStorage.getItem(getActiveCryptoStorageKey()) || localStorage.getItem('remna_active_crypto_invoice');
    if (raw) {
      const data = JSON.parse(raw);
      if (data && data.expires_at) targetEnd = data.expires_at;
    }
  } catch (e) {}

  const timerEl = document.getElementById('cryptoCountdownTimer');
  if (timerEl) {
    timerEl.classList.remove('t-danger', 'text-rose-400', 'bg-rose-500/10', 'border-rose-500/20', 'bg-amber-500/10', 'border-amber-500/20');
    timerEl.classList.add('t-warn');
  }

  const updateDisplay = () => {
    const now = Date.now();
    const remaining = Math.max(0, Math.floor((targetEnd - now) / 1000));
    const timer = document.getElementById('cryptoCountdownTimer');
    const pendingTimer = document.getElementById('activeCryptoPendingTimer');

    if (remaining <= 0) {
      if (timer) {
        timer.innerText = _wTr('00:00 (منقضی شد)', '00:00 (Expired)');
        timer.classList.remove('t-warn', 'text-amber-400', 'bg-amber-500/10', 'border-amber-500/20');
        timer.classList.add('t-danger');
      }
      if (pendingTimer && window.activePendingInvoiceType === 'TON') {
        pendingTimer.innerText = _wTr('00:00 (منقضی شد)', '00:00 (Expired)');
      }
      if (cryptoCountdownTimerInterval) {
        clearInterval(cryptoCountdownTimerInterval);
        cryptoCountdownTimerInterval = null;
      }
      try {
        localStorage.removeItem(getActiveCryptoStorageKey());
        try { localStorage.removeItem('remna_active_crypto_invoice'); } catch (e) {}
      } catch (e) {}
      if (window.activePendingInvoiceType === 'TON') {
        updatePendingCardUI(null);
      }
      return;
    }
    const mins = Math.floor(remaining / 60);
    const secs = remaining % 60;
    const timeStr = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    if (timer) timer.innerText = timeStr;
    if (pendingTimer && window.activePendingInvoiceType === 'TON') pendingTimer.innerText = timeStr;
    _syncCryptoPollBar(remaining);
  };

  updateDisplay();
  cryptoCountdownTimerInterval = setInterval(updateDisplay, 1000);
}

function stopCryptoCountdownTimer() {
  if (cryptoCountdownTimerInterval) {
    clearInterval(cryptoCountdownTimerInterval);
    cryptoCountdownTimerInterval = null;
  }
}

function saveActiveCryptoInvoice(inv, durationSec = 3600) {
  try {
    const expiresAt = Date.now() + (durationSec * 1000);
    localStorage.setItem(getActiveCryptoStorageKey(), JSON.stringify({
      invoice: inv,
      expires_at: expiresAt
    }));
  } catch (e) {}
}

function clearActiveCryptoInvoice() {
  _cancelPendingTonConnectFlow();
  _renderChainQrPreview('ton', '');
  try {
    localStorage.removeItem(getActiveCryptoStorageKey());
    try { localStorage.removeItem('remna_active_crypto_invoice'); } catch (e) {}
  } catch (e) {}
  currentTopupInvoice = null;
  stopCryptoCountdownTimer();
  _syncCryptoPollBar(null);

  const detailsEl = document.getElementById('cryptoInvoiceDetails');
  const initialEl = document.getElementById('cryptoInvoiceInitial');
  if (detailsEl) detailsEl.classList.add('hidden');
  if (initialEl) initialEl.classList.remove('hidden');

  if (window.activePendingInvoiceType === 'TON') {
    updatePendingCardUI(null);
  }

  const genBtn = document.getElementById('generateTonInvoiceBtn');
  if (genBtn) {
    genBtn.disabled = false;
    genBtn.innerText = _wTr('💎 ایجاد فاکتور پرداخت TON', '💎 Create TON Payment Invoice');
  }
  _resetTonConnectPayBtn();

  const timerEl = document.getElementById('cryptoCountdownTimer');
  if (timerEl) {
    timerEl.innerText = '60:00';
    timerEl.classList.remove('t-danger', 'text-rose-400', 'bg-rose-500/10', 'border-rose-500/20', 'bg-amber-500/10', 'border-amber-500/20');
    timerEl.classList.add('t-warn');
  }

  const amtEl = document.getElementById('cryptoAmountTon');
  if (amtEl) amtEl.innerText = '-- TON';
  const addrEl = document.getElementById('cryptoPayAddress');
  if (addrEl) addrEl.innerText = '--';
  const commEl = document.getElementById('cryptoComment');
  if (commEl) commEl.innerText = '--';
  updateTopupMutexUI();
}

window.cancelCryptoInvoice = async function() {
  if (currentTopupInvoice?.id && window.api?.cancelCryptoInvoice) {
    try { await window.api.cancelCryptoInvoice(currentTopupInvoice.id); } catch (e) {}
  }
  clearActiveCryptoInvoice();
  updateTopupMutexUI();
  showToast(_wTr('✅ فاکتور لغو شد. می‌توانید فاکتور جدید صادر فرمایید.', '✅ Invoice cancelled. You can create a new one.'));
};


let _cryptoAutoPollInterval = null;
let _cryptoLastPollAt = 0;

const _LAST_TOPUP_METHOD_KEY = 'remna_last_topup_method';
function _saveLastTopupMethod(methodKey) {
  const valid = ['card', 'crypto', 'stars', 'trx', 'pol', 'bnb', 'doge', 'sol', 'xrp', 'xlm'];
  const clean = String(methodKey || '').trim().toLowerCase();
  const mapped = clean === 'ton' ? 'crypto' : clean;
  if (!valid.includes(mapped)) return;
  try { localStorage.setItem(_LAST_TOPUP_METHOD_KEY, mapped); } catch (_) {}
}
function _getLastTopupMethod() {
  try { return String(localStorage.getItem(_LAST_TOPUP_METHOD_KEY) || '').trim().toLowerCase(); } catch (_) { return ''; }
}
window.openCryptoInvoiceSupport = function() {
  const inv = currentTopupInvoice
    || _standardChainState?.TRX?.invoice
    || _standardChainState?.POL?.invoice
    || _extraChainState?.BNB?.invoice
    || _extraChainState?.DOGE?.invoice
    || _extraChainState?.SOL?.invoice
    || _extraChainState?.XRP?.invoice
    || _extraChainState?.XLM?.invoice;
  const invType = typeof getActiveInvoiceType === 'function' ? (getActiveInvoiceType() || 'CRYPTO') : 'CRYPTO';
  if (inv && typeof copyToClipboard === 'function') {
    const summary = `#${inv.id || ''} | ${invType} | ${inv.amount_ton || inv.amount_trx || inv.amount_pol || ''} | memo:${inv.comment || '-'}`;
    copyToClipboard(summary, _wTr('📋 مشخصات این فاکتور کپی شد؛ لطفاً در پیام پشتیبانی ارسال کنید.', '📋 Invoice details copied; paste them in support chat.'));
  }
  if (typeof closeModal === 'function') closeModal('topupModal');
  if (typeof window.openSupportModal === 'function') {
    window.openSupportModal();
  }
};

function _syncCryptoPollBar(remainingSec = undefined) {
  const bar = document.getElementById('cryptoAutoPollBar');
  if (!bar) return;
  const activeType = typeof getActiveInvoiceType === 'function' ? getActiveInvoiceType() : null;
  const isCrypto = Boolean(activeType && activeType !== 'CARD');
  bar.classList.toggle('hidden', !isCrypto);
  if (!isCrypto) return;

  const timeEl = document.getElementById('cryptoAutoPollTime');
  if (timeEl) {
    if (!_cryptoLastPollAt) {
      timeEl.innerText = _wTr('فعال', 'Active');
    } else {
      const ago = Math.max(0, Math.floor((Date.now() - _cryptoLastPollAt) / 1000));
      timeEl.innerText = ago <= 3
        ? _wTr('هم‌اکنون', 'Just now')
        : _wTr(`${ago} ثانیه پیش`, `${ago}s ago`);
    }
  }
  if (remainingSec !== undefined) {
    const lowEl = document.getElementById('cryptoLowTimeBanner');
    if (lowEl) {
      lowEl.classList.toggle('hidden', !(remainingSec !== null && remainingSec > 0 && remainingSec <= 300));
    }
    const supportRow = document.getElementById('cryptoDelayedSupportRow');
    if (supportRow) {
      const elapsedSec = remainingSec !== null ? Math.max(0, 3600 - Number(remainingSec)) : 0;
      supportRow.classList.toggle('hidden', elapsedSec < 120);
    }
  }
}

function _stopCryptoModalAutoSync() {
  if (_cryptoAutoPollInterval) {
    clearInterval(_cryptoAutoPollInterval);
    _cryptoAutoPollInterval = null;
  }
  _syncCryptoPollBar(null);
}

function _startCryptoModalAutoSync() {
  _stopCryptoModalAutoSync();
  const activeType = typeof getActiveInvoiceType === 'function' ? getActiveInvoiceType() : null;
  if (!activeType || activeType === 'CARD') return;
  if (!_cryptoLastPollAt) _cryptoLastPollAt = Date.now();
  _syncCryptoPollBar();
  _cryptoAutoPollInterval = setInterval(() => {
    const modal = document.getElementById('topupModal');
    const curType = typeof getActiveInvoiceType === 'function' ? getActiveInvoiceType() : null;
    if (!modal || modal.classList.contains('hidden') || !curType || curType === 'CARD') {
      _stopCryptoModalAutoSync();
      return;
    }
    syncActiveInvoicesWithServer();
  }, 20000);
}

async function syncActiveInvoicesWithServer() {
  try {
    if (!window.api || !window.api.getActiveCryptoInvoice) return;
    const prevType = window.activePendingInvoiceType;
    const res = await window.api.getActiveCryptoInvoice();
    _cryptoLastPollAt = Date.now();
    _syncCryptoPollBar();
    if (res && res.ok && res.has_active && res.invoice) {
      const inv = res.invoice;
      const currency = inv.currency || 'TON';
      const remSec = inv.remaining_seconds || 3600;
      if (currency !== 'TON') clearActiveCryptoInvoice();
      if (currency !== 'TRX') clearActiveTrxInvoice();
      if (currency !== 'POL') clearActivePolInvoice();
      Object.keys(_EXTRA_CHAIN_CONFIGS).forEach((c) => {
        if (currency !== c) clearActiveExtraChainInvoice(c);
      });
      if (currency === 'TRX') {
        saveActiveTrxInvoice(inv, remSec);
        restoreActiveTrxInvoice();
      } else if (currency === 'POL') {
        saveActivePolInvoice(inv, remSec);
        restoreActivePolInvoice();
      } else if (_EXTRA_CHAIN_CONFIGS[currency]) {
        saveActiveExtraChainInvoice(currency, inv, remSec);
        restoreActiveExtraChainInvoice(currency);
      } else {
        saveActiveCryptoInvoice(inv, remSec);
        restoreActiveCryptoInvoice();
      }
      _syncCryptoPollBar(remSec);
      _startCryptoModalAutoSync();
    } else if (res && res.ok && !res.has_active) {
      const pType = prevType || window.activePendingInvoiceType;
      const hadPending = Boolean(pType && pType !== 'CARD');
      if (pType === 'TON') clearActiveCryptoInvoice();
      else if (pType === 'TRX') clearActiveTrxInvoice();
      else if (pType === 'POL') clearActivePolInvoice();
      else if (_EXTRA_CHAIN_CONFIGS[pType]) clearActiveExtraChainInvoice(pType);
      _stopCryptoModalAutoSync();

      if (hadPending && res.last_closed_status === 'paid') {
        _saveLastTopupMethod(res.last_closed_currency || pType);
        document.getElementById('cryptoStep3')?.classList.remove('t-muted');
        document.getElementById('cryptoStep3')?.classList.add('t-success');
        showToast(_wTr('🎉 واریز شما به‌صورت خودکار تأیید شد و کیف پول شارژ گردید!', '🎉 Deposit automatically confirmed and wallet credited!'), 'success', 4500);
        const modal = document.getElementById('topupModal');
        if (modal && !modal.classList.contains('hidden')) closeModal('topupModal');
        await _handleTopupPaymentConfirmed();
      } else if (hadPending && res.last_closed_status === 'expired') {
        showToast(_wTr('⏰ مهلت فاکتور به پایان رسید و واریزی تأیید نشد. اگر ارسال کرده‌اید TxID را بررسی یا به پشتیبانی پیام دهید.', '⏰ Invoice expired unconfirmed. If you already sent funds, verify your TxID or contact support.'), 'warning', 5500);
      }
    }
  } catch (e) {}
}

function restoreActiveCryptoInvoice() {
  try {
    const raw = localStorage.getItem(getActiveCryptoStorageKey()) || localStorage.getItem('remna_active_crypto_invoice');
    if (!raw) {
      if (window.activePendingInvoiceType === 'TON') updatePendingCardUI(null);
      return false;
    }
    const data = JSON.parse(raw);
    const now = Date.now();
    const remainingSec = Math.floor((data.expires_at - now) / 1000);
    if (remainingSec <= 0 || !data.invoice) {
      clearActiveCryptoInvoice();
      return false;
    }
    currentTopupInvoice = data.invoice;
    _resetTonConnectPayBtn();
    document.getElementById('cryptoInvoiceInitial')?.classList.add('hidden');
    document.getElementById('cryptoInvoiceDetails')?.classList.remove('hidden');
    const amtEl = document.getElementById('cryptoAmountTon');
    if (amtEl) amtEl.innerText = `${data.invoice.amount_ton} TON`;
    const addrEl = document.getElementById('cryptoPayAddress');
    if (addrEl) addrEl.innerText = data.invoice.pay_address;
    const commEl = document.getElementById('cryptoComment');
    if (commEl) commEl.innerText = data.invoice.comment;
    _renderChainQrPreview('ton', data.invoice.deep_link || data.invoice.universal_link || data.invoice.pay_address);
    const targetLink = data.invoice.universal_link || data.invoice.deep_link || '#';
    const tonBtn = document.getElementById('cryptoTonkeeperLink');
    if (tonBtn) tonBtn.href = targetLink;
    startCryptoCountdownTimer(remainingSec);
    updatePendingCardUI(data.invoice, remainingSec, 'TON');
    updateTopupMutexUI();
    return true;
  } catch (e) {
    return false;
  }
}

const _STANDARD_CHAIN_GATEWAYS = {
  TRX: {
    code: 'TRX',
    slug: 'trx',
    amountField: 'amount_trx',
    emoji: '🔴',
    nameFa: 'ترون',
    nameEn: 'TRON',
    createLabelFa: 'ایجاد فاکتور ترون (TRX)',
    createLabelEn: 'Create TRON Invoice (TRX)',
    creatingFa: 'در حال ایجاد فاکتور ترون...',
    creatingEn: 'Creating TRON invoice...',
    copyAddrFa: '📋 آدرس ولت ترون کپی شد.',
    copyAddrEn: '📋 TRON wallet address copied.',
    cancelledFa: 'فاکتور ترون لغو شد.',
    cancelledEn: 'TRON invoice cancelled.',
    needInvoiceFa: '⚠️ ابتدا فاکتور ترون را ایجاد فرمایید.',
    needInvoiceEn: '⚠️ Please create a TRON invoice first.',
    needTxFa: '⚠️ لطفاً شناسه تراکنش (TxID) را وارد فرمایید.',
    needTxEn: '⚠️ Please enter the Transaction ID (TxID).',
    verifyOkFa: '🎉 واریز TRX در شبکه تأیید شد و کیف پول شارژ گردید!',
    verifyOkEn: '🎉 TRX deposit verified and wallet credited!',
    verifyErrFa: 'تراکنش در شبکه ترون تأیید نشد',
    verifyErrEn: 'Transaction not confirmed on TRON network',
    generateBtnId: 'generateTrxInvoiceBtn',
    copyAddrBtnId: 'copyTrxAddressBtn',
    copyAmtBtnId: 'copyTrxAmountBtn',
    cancelBtnId: 'cancelTrxInvoiceBtn',
    submitBtnId: 'submitTrxTxIdBtn',
    createApi: (amt) => window.api.createTrxInvoice(amt),
    verifyApi: (id, tx) => window.api.verifyTrxInvoice(id, tx),
    onInvoiceApplied: (inv) => updateTronLinkButton(inv),
  },
  POL: {
    code: 'POL',
    slug: 'pol',
    amountField: 'amount_pol',
    emoji: '🟣',
    nameFa: 'پلیگان',
    nameEn: 'Polygon',
    createLabelFa: 'ایجاد فاکتور پلیگان (POL)',
    createLabelEn: 'Create Polygon Invoice (POL)',
    creatingFa: 'در حال ایجاد فاکتور پلیگان...',
    creatingEn: 'Creating Polygon invoice...',
    copyAddrFa: '📋 آدرس ولت پلیگان کپی شد.',
    copyAddrEn: '📋 Polygon wallet address copied.',
    cancelledFa: 'فاکتور پلیگان لغو شد.',
    cancelledEn: 'Polygon invoice cancelled.',
    needInvoiceFa: '⚠️ ابتدا فاکتور پلیگان را ایجاد فرمایید.',
    needInvoiceEn: '⚠️ Please create a Polygon invoice first.',
    needTxFa: '⚠️ لطفاً هش تراکنش (TxHash) را وارد فرمایید.',
    needTxEn: '⚠️ Please enter the transaction hash (TxHash).',
    verifyOkFa: '🎉 واریز POL در شبکه پلیگان تأیید شد و کیف پول شارژ گردید!',
    verifyOkEn: '🎉 POL deposit verified and wallet credited!',
    verifyErrFa: 'تراکنش در شبکه پلیگان تأیید نشد',
    verifyErrEn: 'Transaction not confirmed on Polygon',
    generateBtnId: 'generatePolInvoiceBtn',
    copyAddrBtnId: 'copyPolAddressBtn',
    copyAmtBtnId: 'copyPolAmountBtn',
    cancelBtnId: 'cancelPolInvoiceBtn',
    submitBtnId: 'submitPolTxIdBtn',
    createApi: (amt) => window.api.createPolInvoice(amt),
    verifyApi: (id, tx) => window.api.verifyPolInvoice(id, tx),
  },
};
const _standardChainState = {
  TRX: { invoice: null, interval: null },
  POL: { invoice: null, interval: null },
};

function _openWalletUniversalUrl(url) {
  if (!url) return;
  const strUrl = String(url);
  if (strUrl.startsWith('https://t.me/') && window.Telegram?.WebApp?.openTelegramLink) {
    try {
      window.Telegram.WebApp.openTelegramLink(strUrl);
      return;
    } catch (_) {}
  }
  if (window.Telegram?.WebApp?.openLink) {
    try {
      window.Telegram.WebApp.openLink(strUrl);
      return;
    } catch (_) {}
  }
  window.openExternalUrl ? window.openExternalUrl(strUrl) : window.open(strUrl, '_blank', 'noopener,noreferrer');
}

function updateTronLinkButton(inv) {
  const btn = document.getElementById('openTronLinkBtn');
  if (!btn || !inv || !inv.pay_address || !inv.amount_trx) return;
  const trxAmount = Number(inv.amount_trx);
  const redirectUrl = `${window.location.origin}/api/user/topup/trx/redirect?address=${encodeURIComponent(inv.pay_address)}&amount=${trxAmount}`;

  btn.href = redirectUrl;
  btn.onclick = async (e) => {
    e.preventDefault();
    if (typeof copyToClipboard === 'function') {
      copyToClipboard(inv.pay_address, _wTr(`📋 آدرس ترون کپی شد (${trxAmount} TRX)`, `📋 TRON address copied (${trxAmount} TRX)`));
    }

    // Desktop Chrome Extension / TronLink DApp browser direct signing when not inside Telegram Mini App
    if (!window.Telegram?.WebApp?.initData && window.tronWeb?.ready && window.tronWeb?.trx?.sendTransaction) {
      try {
        const sunAmount = Math.round(trxAmount * 1_000_000);
        const broadcast = await window.tronWeb.trx.sendTransaction(inv.pay_address, sunAmount);
        const txHash = broadcast?.txid || broadcast?.transaction?.txID;
        if (txHash) {
          const input = document.getElementById('trxTxIdInput');
          if (input) input.value = txHash;
          showToast(_wTr('✅ تراکنش ترون ثبت شد! در حال بررسی خودکار...', '✅ TRON transaction sent! Verifying...'));
          setTimeout(() => document.getElementById('submitTrxTxIdBtn')?.click(), 1200);
          return;
        }
      } catch (tronErr) {
        console.warn('TronWeb direct tx skipped:', tronErr);
      }
    }

    _openWalletUniversalUrl(redirectUrl);
  };
}

let _tonConnectSdkPromise = null;
let _tonConnectorInstance = null;
let _tonConnectFlowId = 0;
let _tonConnectAbortFn = null;
let _tonConnectLastUrl = '';
let _selectedTonConnectWallet = (() => {
  try {
    const v = localStorage.getItem('remna_tc_wallet_target');
    return ['telegram', 'telegram-wallet'].includes(v) ? v : 'telegram';
  } catch (_) {
    return 'telegram';
  }
})();

const _TC_CHIP_ACTIVE = 'tc-wallet-chip py-1.5 px-2 rounded-lg font-bold bg-sky-600 text-white border border-sky-500 transition active:scale-95 truncate';
const _TC_CHIP_INACTIVE = 'tc-wallet-chip py-1.5 px-2 rounded-lg font-medium card-inset t-muted hover:t-main border border-card-border transition active:scale-95 truncate';

const _TONCONNECT_DIAG_TONES = {
  info: {
    boxCls: 'card-inset rounded-xl p-2.5 border border-sky-500/35 bg-sky-500/10 text-[11px] space-y-2 text-start',
    titleCls: 'block text-sky-600 dark:text-sky-300 font-bold',
    iconSrc: '/static/img/icons/lightbulb.svg?v=fl2',
  },
  warning: {
    boxCls: 'card-inset rounded-xl p-2.5 border border-amber-500/35 bg-amber-500/10 text-[11px] space-y-2 text-start',
    titleCls: 'block t-warn font-bold',
    iconSrc: '/static/img/icons/warning.svg?v=fl2',
  },
  error: {
    boxCls: 'card-inset rounded-xl p-2.5 border border-rose-500/35 bg-rose-500/10 text-[11px] space-y-2 text-start',
    titleCls: 'block t-danger font-bold',
    iconSrc: '/static/img/icons/warning.svg?v=fl2',
  },
};

const _TONCONNECT_FALLBACK_WALLETS = {
  telegram: {
    appName: 'telegram',
    name: 'Telegram (Money)',
    universalLink: 'https://t.me/sendgrams',
    deepLink: 'tg://sendgrams',
    bridgeUrl: 'https://tonbridge.telegram.org',
    jsBridgeKey: 'telegram',
  },
  'telegram-wallet': {
    appName: 'telegram-wallet',
    name: 'Walt (@walt)',
    universalLink: 'https://t.me/walt?attach=wallet',
    deepLink: '',
    bridgeUrl: 'https://walletbot.me/tonconnect-bridge/bridge',
    jsBridgeKey: '',
  },
  tonkeeper: {
    appName: 'tonkeeper',
    name: 'Tonkeeper',
    universalLink: 'https://app.tonkeeper.com/ton-connect',
    deepLink: 'tonkeeper-tc://',
    bridgeUrl: 'https://bridge.tonapi.io/bridge',
    jsBridgeKey: 'tonkeeper',
  },
};

function _syncTonConnectTargetChips() {
  document.querySelectorAll('#tonConnectWalletTargetGroup .tc-wallet-chip').forEach((chip) => {
    const val = chip.getAttribute('data-tc-wallet');
    chip.className = val === _selectedTonConnectWallet ? _TC_CHIP_ACTIVE : _TC_CHIP_INACTIVE;
  });
}

function _setTonConnectWalletTarget(target) {
  const safeTarget = ['telegram', 'telegram-wallet'].includes(target) ? target : 'telegram';
  _selectedTonConnectWallet = safeTarget;
  try { localStorage.setItem('remna_tc_wallet_target', safeTarget); } catch (_) {}
  _syncTonConnectTargetChips();
}

function _setTonConnectDiag(title = '', message = '', detail = '', opts = {}) {
  const box = document.getElementById('tonConnectDiagBox');
  if (!box) return;
  if (!title && !message) {
    _tonConnectLastUrl = '';
    box.classList.add('hidden');
    document.getElementById('tonConnectLiveLinkRow')?.classList.add('hidden');
    return;
  }
  if (detail) {
    console.warn('[TonConnect]', title, detail);
  }
  const tone = _TONCONNECT_DIAG_TONES[opts?.tone || 'error'] || _TONCONNECT_DIAG_TONES.error;
  box.className = tone.boxCls;
  const iconEl = document.getElementById('tonConnectDiagIcon');
  if (iconEl) iconEl.src = tone.iconSrc;
  const tEl = document.getElementById('tonConnectDiagTitle');
  const mEl = document.getElementById('tonConnectDiagMsg');
  const dEl = document.getElementById('tonConnectDiagDetail');
  if (tEl) {
    tEl.className = tone.titleCls;
    tEl.innerText = title;
  }
  if (mEl) mEl.innerText = message;
  if (dEl) {
    dEl.innerText = '';
    dEl.classList.add('hidden');
  }
  const liveRow = document.getElementById('tonConnectLiveLinkRow');
  const directBtn = document.getElementById('tonConnectDirectOpenBtn');
  if (opts?.connectUrl) {
    _tonConnectLastUrl = opts.connectUrl;
  }
  if (liveRow) {
    const hasUrl = Boolean(_tonConnectLastUrl);
    liveRow.classList.toggle('hidden', !hasUrl);
    if (hasUrl && directBtn) {
      directBtn.href = _tonConnectLastUrl;
    }
  }
  box.classList.remove('hidden');
}

function _resetTonConnectPayBtn(btnEl = null) {
  const btn = btnEl || document.getElementById('tonConnectPayBtn');
  if (!btn) return;
  btn.disabled = false;
  btn.innerHTML = `<img src="/static/img/icons/ton.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" /><span data-i18n="ton_pay_tg_btn">${escapeHtml(_wTr('پرداخت مستقیم با ولت تلگرام', 'Pay with Telegram Wallet'))}</span>`;
}

function _cancelPendingTonConnectFlow() {
  _tonConnectFlowId += 1;
  if (typeof _tonConnectAbortFn === 'function') {
    const abortFn = _tonConnectAbortFn;
    _tonConnectAbortFn = null;
    try { abortFn(); } catch (_) {}
  }
  _setTonConnectDiag();
  _resetTonConnectPayBtn();
}

function _resolveWalletAssetVer() {
  const refScript = document.querySelector('script[src*="/static/js/"][src*="?v="]');
  const match = refScript ? String(refScript.getAttribute('src') || '').match(/\?v=([a-zA-Z0-9_.-]+)/) : null;
  return match ? `?v=${match[1]}` : '';
}

function ensureTonConnectSdk() {
  if (window.TonConnectSDK?.TonConnect) {
    return Promise.resolve(window.TonConnectSDK);
  }
  if (!_tonConnectSdkPromise) {
    _tonConnectSdkPromise = new Promise((resolve, reject) => {
      const existing = document.querySelector('script[src*="tonconnect-sdk.min.js"]');
      if (existing) {
        if (window.TonConnectSDK?.TonConnect) return resolve(window.TonConnectSDK);
        existing.addEventListener('load', () => resolve(window.TonConnectSDK));
        existing.addEventListener('error', () => { _tonConnectSdkPromise = null; reject(new Error('SDK script failed to load')); });
        return;
      }
      const script = document.createElement('script');
      script.src = `/static/js/vendor/tonconnect-sdk.min.js${_resolveWalletAssetVer()}`;
      script.async = true;
      script.onload = () => (window.TonConnectSDK?.TonConnect ? resolve(window.TonConnectSDK) : reject(new Error('TonConnectSDK missing after script load')));
      script.onerror = () => { _tonConnectSdkPromise = null; reject(new Error('Failed to load tonconnect-sdk.min.js')); };
      document.head.appendChild(script);
    });
  }
  return _tonConnectSdkPromise;
}

async function _verifyTonConnectManifest() {
  const manifestUrl = `${window.location.origin}/tonconnect-manifest.json`;
  const resp = await fetch(manifestUrl, { cache: 'no-store' });
  if (!resp.ok) {
    throw new Error(`Manifest HTTP ${resp.status} (${manifestUrl})`);
  }
  const data = await resp.json();
  if (!data?.url || !data?.name) {
    throw new Error('Manifest JSON missing required url/name fields');
  }
  return manifestUrl;
}

async function _getTonConnector() {
  const sdk = await ensureTonConnectSdk();
  const manifestUrl = await _verifyTonConnectManifest();
  if (!_tonConnectorInstance) {
    _tonConnectorInstance = new sdk.TonConnect({
      manifestUrl,
      walletsListSource: `${window.location.origin}/api/user/topup/ton/wallets`,
    });
    await _tonConnectorInstance.restoreConnection().catch(() => {});
  }
  return { sdk, connector: _tonConnectorInstance };
}

function _resolveTonConnectWalletEntry(wallets, targetAppName) {
  const fb = _TONCONNECT_FALLBACK_WALLETS[targetAppName] || _TONCONNECT_FALLBACK_WALLETS.telegram;
  const list = Array.isArray(wallets) ? wallets : [];
  const found = list.find((w) => w.appName === targetAppName)
    || (targetAppName === 'telegram' ? list.find((w) => String(w.universalLink || '').includes('sendgrams')) : null)
    || (targetAppName === 'telegram-wallet' ? list.find((w) => String(w.universalLink || '').includes('t.me/walt')) : null);
  return {
    ...fb,
    ...(found || {}),
    bridgeUrl: found?.bridgeUrl || fb.bridgeUrl,
    universalLink: found?.universalLink || fb.universalLink,
    deepLink: found?.deepLink || fb.deepLink,
    jsBridgeKey: found?.jsBridgeKey || fb.jsBridgeKey,
  };
}

async function _connectTelegramWallet(connector, flowId, targetAppName = _selectedTonConnectWallet) {
  await connector.restoreConnection().catch(() => {});
  if (flowId !== _tonConnectFlowId) {
    throw new Error('TonConnect flow superseded');
  }
  if (connector.connected && connector.wallet) {
    const appName = String(connector.wallet?.device?.appName || '').toLowerCase();
    const matchesTarget = (targetAppName === 'telegram' && (appName === 'telegram' || appName === 'sendgrams'))
      || (targetAppName === 'telegram-wallet' && (appName === 'telegram-wallet' || appName.includes('walt')))
      || (targetAppName === 'tonkeeper' && appName.includes('tonkeeper'));
    if (matchesTarget) {
      return connector.wallet;
    }
    await connector.disconnect().catch(() => {});
  }

  let walletLookupErr = '';
  let wallets = [];
  try {
    wallets = await connector.getWallets();
  } catch (err) {
    walletLookupErr = String(err?.message || err || '');
  }
  const tgWallet = _resolveTonConnectWalletEntry(wallets, targetAppName);
  const isInjectedBridge = Boolean(
    tgWallet.jsBridgeKey && (
      tgWallet.injected
      || tgWallet.embedded
      || (window[tgWallet.jsBridgeKey] && window[tgWallet.jsBridgeKey].tonconnect)
    )
  );

  const walletInfo = await new Promise((resolve, reject) => {
    let unsub = null;
    const cleanup = () => {
      clearTimeout(timer);
      if (_tonConnectAbortFn === abortHandler) _tonConnectAbortFn = null;
      try { if (unsub) unsub(); } catch (_) {}
    };
    const abortHandler = () => {
      cleanup();
      reject(new Error('TonConnect flow cancelled'));
    };
    const timer = setTimeout(() => {
      cleanup();
      reject(new Error(
        `TonConnect handshake timeout (45s) [${tgWallet.appName}] via bridge ${tgWallet.bridgeUrl || tgWallet.jsBridgeKey || 'default'}${walletLookupErr ? ` | walletsList: ${walletLookupErr}` : ''}`
      ));
    }, 45000);
    _tonConnectAbortFn = abortHandler;

    unsub = connector.onStatusChange((connectedWallet) => {
      if (connectedWallet) {
        cleanup();
        resolve(connectedWallet);
      }
    }, (err) => {
      cleanup();
      reject(err || new Error('TonConnect connection rejected'));
    });

    if (isInjectedBridge) {
      _setTonConnectDiag(
        _wTr(`اتصال مستقیم به ${tgWallet.name}`, `Connecting ${tgWallet.name}`),
        _wTr('در حال درخواست تایید اتصال از طریق پل داخلی کیف پول...', 'Requesting approval via injected wallet JS bridge...'),
        `[js_bridge] key=${tgWallet.jsBridgeKey}`,
        { tone: 'info' }
      );
      connector.connect({ jsBridgeKey: tgWallet.jsBridgeKey });
    } else {
      const connectUrl = connector.connect({
        universalLink: tgWallet.universalLink,
        bridgeUrl: tgWallet.bridgeUrl,
      });
      _setTonConnectDiag(
        _wTr(`در انتظار تایید در ${tgWallet.name}`, `Waiting for ${tgWallet.name} approval`),
        _wTr(
          'درخواست اتصال ارسال شد. اگر پنجره کیف پول خودکار باز نشد روی دکمه «باز کردن مستقیم ولت» کلیک کنید یا لینک را کپی نمایید.',
          'Connection request generated. Tap "Open Wallet Direct" below if your wallet did not pop up automatically.'
        ),
        `[bridge] ${tgWallet.bridgeUrl}`,
        { tone: 'info', connectUrl }
      );
      _openWalletUniversalUrl(connectUrl);
    }
  });

  return walletInfo;
}

function _openTonDeepLinkFallback(inv) {
  if (!inv?.pay_address) return;
  const serverNano = Number(inv.nanotons);
  const amountNano = Number.isFinite(serverNano) && serverNano > 0
    ? Math.round(serverNano)
    : Math.round((Number(inv.amount_ton) || 0) * 1e9);
  const text = encodeURIComponent(inv.comment || '');
  _openWalletUniversalUrl(`ton://transfer/${inv.pay_address}?amount=${amountNano}&text=${text}`);
}

function _pollTonPaymentAfterSubmit(invoiceId, attempt = 0) {
  if (attempt >= 6 || !currentTopupInvoice || currentTopupInvoice.id !== invoiceId) return;
  setTimeout(async () => {
    if (!currentTopupInvoice || currentTopupInvoice.id !== invoiceId) return;
    try {
      const res = await window.api.checkCryptoInvoice(invoiceId);
      if (res?.ok && res.paid) {
        showToast(_wTr('🎉 پرداخت تایید شد و کیف پول شارژ گردید!', '🎉 Payment confirmed and wallet credited!'));
        clearActiveCryptoInvoice();
        closeModal('topupModal');
        await _handleTopupPaymentConfirmed();
        return;
      }
    } catch (_) {}
    _pollTonPaymentAfterSubmit(invoiceId, attempt + 1);
  }, 3500);
}

async function payTonWithTonConnect(btn) {
  const inv = currentTopupInvoice;
  if (!inv?.pay_address) {
    showToast(_wTr('⚠️ ابتدا فاکتور پرداخت TON را ایجاد فرمایید.', '⚠️ Please create a TON invoice first.'));
    return;
  }
  const serverNano = Number(inv.nanotons);
  const amountNano = Number.isFinite(serverNano) && serverNano > 0
    ? Math.round(serverNano)
    : Math.round((Number(inv.amount_ton) || 0) * 1e9);
  if (!Number.isFinite(amountNano) || amountNano <= 0) {
    _setTonConnectDiag(
      _wTr('مقدار نامعتبر فاکتور TON', 'Invalid TON invoice amount'),
      _wTr('مقدار قابل پرداخت این فاکتور معتبر نیست.', 'This invoice amount is invalid for TON Connect.'),
      `amount_ton=${inv.amount_ton}`
    );
    showToast(_wTr('❌ مقدار TON فاکتور نامعتبر است.', '❌ Invalid TON invoice amount.'), 'error');
    return;
  }

  _cancelPendingTonConnectFlow();
  const flowId = _tonConnectFlowId;
  const targetApp = _selectedTonConnectWallet || 'telegram';
  let stage = 'sdk_init';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<svg class="w-4 h-4 shrink-0 animate-spin" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg><span>${_wTr('در حال آماده‌سازی ولت...', 'Preparing wallet...')}</span>`;
  }
  _setTonConnectDiag(
    _wTr('در حال آماده‌سازی اتصال به کیف پول...', 'Connecting to Wallet...'),
    _wTr('درخواست پرداخت ایمن در حال ایجاد است؛ چند لحظه صبر کنید...', 'Preparing secure wallet connection, please wait...'),
    `stage=init target=${targetApp}`,
    { tone: 'info' }
  );

  try {
    stage = 'manifest_and_sdk';
    const { connector } = await _getTonConnector();
    if (flowId !== _tonConnectFlowId || currentTopupInvoice?.id !== inv.id) return;

    stage = 'bridge_handshake';
    const walletInfo = await _connectTelegramWallet(connector, flowId, targetApp);
    if (flowId !== _tonConnectFlowId || currentTopupInvoice?.id !== inv.id) return;

    if (btn) {
      btn.innerHTML = `<svg class="w-4 h-4 shrink-0 animate-spin" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg><span>${_wTr('تایید تراکنش در کیف پول...', 'Confirm transaction in wallet...')}</span>`;
    }
    _setTonConnectDiag(
      _wTr('تایید پرداخت در کیف پول', 'Confirm Payment in Wallet'),
      _wTr('کیف پول متصل شد؛ لطفاً انتقال را در پنجره بازشده تایید فرمایید.', 'Wallet connected! Please confirm the transfer inside your wallet app.'),
      `connected=${walletInfo?.device?.appName || targetApp}`,
      { tone: 'info' }
    );

    stage = 'send_transaction';
    const msg = {
      address: inv.pay_address,
      amount: String(amountNano),
      ...(inv.comment_boc ? { payload: inv.comment_boc } : {}),
    };
    let settled = false;
    const txPromise = connector.sendTransaction({
      validUntil: Math.floor(Date.now() / 1000) + 600,
      messages: [msg],
    });

    const walletUniversal = walletInfo?.universalLink || connector.wallet?.universalLink;
    if (walletUniversal && !walletInfo?.embedded && !walletInfo?.injected) {
      setTimeout(() => {
        if (!settled && flowId === _tonConnectFlowId) _openWalletUniversalUrl(walletUniversal);
      }, 250);
    }

    let txResult;
    try {
      txResult = await txPromise;
    } finally {
      settled = true;
    }
    if (flowId !== _tonConnectFlowId || currentTopupInvoice?.id !== inv.id) return;

    stage = 'submit_boc';
    if (txResult?.boc && window.api?.submitTonConnectInvoice) {
      showToast(_wTr('⏳ تراکنش امضا شد! در حال بررسی و ثبت آنی در شبکه تون...', '⏳ Transaction signed! Verifying on TON network...'));
      const subRes = await window.api.submitTonConnectInvoice(inv.id, txResult.boc);
      if (subRes?.ok && subRes.paid) {
        showToast(_wTr('🎉 پرداخت با موفقیت تایید شد و کیف پول شارژ گردید!', '🎉 Payment confirmed via Wallet!'));
        clearActiveCryptoInvoice();
        closeModal('topupModal');
        await _handleTopupPaymentConfirmed();
      } else {
        showToast(subRes?.message || _wTr('تراکنش ثبت شد و تا لحظاتی دیگر تأیید می‌شود.', 'Transaction submitted, confirming shortly.'));
        _pollTonPaymentAfterSubmit(inv.id);
      }
      return;
    }
    throw new Error('Missing signed BOC from TonConnect');
  } catch (err) {
    if (flowId !== _tonConnectFlowId || currentTopupInvoice?.id !== inv.id) return;
    const errMsg = String(err?.message || err || 'Unknown TonConnect error');
    const isCancelledByUser = Boolean(
      (window.TonConnectSDK?.UserRejectsError && err instanceof window.TonConnectSDK.UserRejectsError)
      || /reject|declin|user cancelled/i.test(errMsg)
    );
    if (isCancelledByUser) {
      _setTonConnectDiag(
        _wTr('تراکنش لغو شد', 'Transaction Cancelled'),
        _wTr('درخواست پرداخت در کیف پول توسط شما لغو یا رد شد.', 'The transaction prompt was declined inside your wallet.'),
        `[${stage}] ${errMsg}`,
        { tone: 'warning' }
      );
      showToast(_wTr('❌ تراکنش در کیف پول لغو شد.', '❌ Wallet transaction cancelled.'), 'warning');
      return;
    }
    if (/flow cancelled|superseded/i.test(errMsg)) return;

    if (_tonConnectorInstance?.connected) {
      _tonConnectorInstance.disconnect().catch(() => {});
    }
    const isTimeout = /timeout/i.test(errMsg);
    const isHttpOrigin = window.location.protocol !== 'https:' && !['localhost', '127.0.0.1'].includes(window.location.hostname);
    let hintFa = 'اتصال خودکار به کیف پول برقرار نشد. نکته مهم: کیف پول داخلی تلگرام (Walt) به‌دلیل محدودیت‌ها و تحریم‌ها ممکن است برای کاربران داخل ایران پاسخ ندهد؛ پیشنهاد می‌کنیم از «Tonkeeper» پایین صفحه یا انتقال دستی با آدرس و Memo استفاده کنید.';
    let hintEn = 'Could not connect to Wallet automatically. Note: Telegram Wallet (@walt) may be unavailable in restricted regions; use Tonkeeper below or direct Memo transfer.';
    if (isHttpOrigin) {
      hintFa = 'اتصال مستقیم کیف پول تنها روی دامنه دارای HTTPS معتبر فعال است. از پرداخت با Tonkeeper یا انتقال مستقیم استفاده کنید.';
      hintEn = 'Origin is not HTTPS; Telegram Wallet requires a valid public HTTPS domain. Use Tonkeeper or direct transfer.';
    } else if (stage === 'manifest_and_sdk') {
      hintFa = 'بارگذاری سرویس اتصال کیف پول ناموفق بود. اتصال اینترنت یا فیلترشکن خود را بررسی کرده و دوباره تلاش کنید.';
      hintEn = 'Could not load wallet connection service. Please check your connection and try again.';
    } else if (isTimeout) {
      hintFa = 'پاسخی از کیف پول دریافت نشد. توجه داشته باشید کیف پول Walt تلگرام به دلیل تحریم ممکن است برای کاربران ایران کار نکند؛ از دکمه «Tonkeeper» یا «لینک مستقیم (ton://)» استفاده کنید.';
      hintEn = 'Wallet did not respond in time. Note that Telegram Wallet (@walt) may be restricted for Iran IP/accounts; please try Tonkeeper or ton:// transfer.';
    }
    console.error(`[TonConnect:${stage}]`, err);
    _setTonConnectDiag(
      _wTr('اتصال خودکار به کیف پول برقرار نشد', 'Wallet Connection Failed'),
      _wTr(hintFa, hintEn),
      `[${stage}] ${errMsg} | target=${targetApp} | origin=${window.location.origin}`,
      { tone: 'error', connectUrl: _tonConnectLastUrl }
    );
    showToast(_wTr('⚠️ اتصال خودکار کیف پول برقرار نشد؛ از Tonkeeper یا انتقال مستقیم استفاده کنید.', '⚠️ Wallet auto-connect failed; try Tonkeeper or direct transfer.'), 'error', 5000);
  } finally {
    if (flowId === _tonConnectFlowId) {
      _resetTonConnectPayBtn(btn);
    }
  }
}

function _getStandardChainStorageKey(code) {
  const tgId = window.lastUserData?.user?.telegram_id || window.Telegram?.WebApp?.initDataUnsafe?.user?.id || 'default';
  return `remna_active_${String(code || '').toLowerCase()}_invoice_${tgId}`;
}

function _stopStandardChainTimer(code) {
  const st = _standardChainState[code];
  if (st?.interval) {
    clearInterval(st.interval);
    st.interval = null;
  }
}

function _startStandardChainTimer(code, seconds = 3600) {
  const cfg = _STANDARD_CHAIN_GATEWAYS[code];
  const st = _standardChainState[code];
  if (!cfg || !st) return;
  _stopStandardChainTimer(code);
  let targetEnd = Date.now() + (seconds * 1000);
  try {
    const raw = localStorage.getItem(_getStandardChainStorageKey(code));
    if (raw) {
      const data = JSON.parse(raw);
      if (data && data.expires_at) targetEnd = data.expires_at;
    }
  } catch (e) {}

  const updateDisplay = () => {
    const remaining = Math.max(0, Math.floor((targetEnd - Date.now()) / 1000));
    const timer = document.getElementById(`${cfg.slug}CountdownTimer`);
    const pendingTimer = document.getElementById('activeCryptoPendingTimer');
    if (remaining <= 0) {
      const expText = _wTr('00:00 (منقضی شد)', '00:00 (Expired)');
      if (timer) timer.innerText = expText;
      if (pendingTimer && window.activePendingInvoiceType === cfg.code) pendingTimer.innerText = expText;
      _stopStandardChainTimer(code);
      return;
    }
    const mins = Math.floor(remaining / 60);
    const secs = remaining % 60;
    const timeStr = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    if (timer) timer.innerText = timeStr;
    if (pendingTimer && window.activePendingInvoiceType === cfg.code) pendingTimer.innerText = timeStr;
    _syncCryptoPollBar(remaining);
  };
  updateDisplay();
  st.interval = setInterval(updateDisplay, 1000);
}

function _saveStandardChainInvoice(code, inv, durationSec = 3600) {
  try {
    localStorage.setItem(_getStandardChainStorageKey(code), JSON.stringify({
      invoice: inv,
      expires_at: Date.now() + (durationSec * 1000),
    }));
  } catch (e) {}
}

function _clearStandardChainInvoice(code) {
  const cfg = _STANDARD_CHAIN_GATEWAYS[code];
  const st = _standardChainState[code];
  if (!cfg || !st) return;
  try { localStorage.removeItem(_getStandardChainStorageKey(code)); } catch (e) {}
  _stopStandardChainTimer(code);
  st.invoice = null;
  _renderChainQrPreview(cfg.slug, '');
  document.getElementById(`${cfg.slug}InvoiceDetails`)?.classList.add('hidden');
  document.getElementById(`${cfg.slug}InvoiceInitial`)?.classList.remove('hidden');
  const input = document.getElementById(`${cfg.slug}TxIdInput`);
  if (input) input.value = '';
  document.getElementById(`${cfg.slug}TxIdValidationHint`)?.classList.add('hidden');
  if (window.activePendingInvoiceType === cfg.code) {
    updatePendingCardUI(null);
  }
  _syncCryptoPollBar(null);
  updateTopupMutexUI();
}

function _applyStandardChainInvoiceToUi(cfg, inv, remainingSec) {
  document.getElementById(`${cfg.slug}InvoiceInitial`)?.classList.add('hidden');
  document.getElementById(`${cfg.slug}InvoiceDetails`)?.classList.remove('hidden');
  const amtEl = document.getElementById(`${cfg.slug}AmountDisplay`);
  if (amtEl) amtEl.innerText = `${inv[cfg.amountField]} ${cfg.code}`;
  const addrEl = document.getElementById(`${cfg.slug}PayAddress`);
  if (addrEl) addrEl.innerText = inv.pay_address;
  _renderChainQrPreview(cfg.slug, inv.pay_address);
  if (typeof cfg.onInvoiceApplied === 'function') cfg.onInvoiceApplied(inv);
  _startStandardChainTimer(cfg.code, remainingSec);
  updatePendingCardUI(inv, remainingSec, cfg.code);
  updateTopupMutexUI();
}

function _restoreStandardChainInvoice(code) {
  const cfg = _STANDARD_CHAIN_GATEWAYS[code];
  const st = _standardChainState[code];
  if (!cfg || !st) return false;
  try {
    const raw = localStorage.getItem(_getStandardChainStorageKey(code));
    if (!raw) {
      if (window.activePendingInvoiceType === cfg.code) updatePendingCardUI(null);
      return false;
    }
    const data = JSON.parse(raw);
    const remainingSec = Math.floor((data.expires_at - Date.now()) / 1000);
    if (remainingSec <= 0 || !data.invoice) {
      _clearStandardChainInvoice(code);
      return false;
    }
    st.invoice = data.invoice;
    _applyStandardChainInvoiceToUi(cfg, data.invoice, remainingSec);
    return true;
  } catch (e) {
    return false;
  }
}

function saveActiveTrxInvoice(inv, sec = 3600) { _saveStandardChainInvoice('TRX', inv, sec); }
function clearActiveTrxInvoice() { _clearStandardChainInvoice('TRX'); }
function restoreActiveTrxInvoice() { return _restoreStandardChainInvoice('TRX'); }
function saveActivePolInvoice(inv, sec = 3600) { _saveStandardChainInvoice('POL', inv, sec); }
function clearActivePolInvoice() { _clearStandardChainInvoice('POL'); }
function restoreActivePolInvoice() { return _restoreStandardChainInvoice('POL'); }

function _getExtraChainStorageKey(code) {
  const tgId = window.lastUserData?.user?.telegram_id || window.Telegram?.WebApp?.initDataUnsafe?.user?.id || 'default';
  return `remna_active_${String(code || '').toLowerCase()}_invoice_${tgId}`;
}

function _stopExtraChainTimer(code) {
  const st = _extraChainState[code];
  if (st?.interval) {
    clearInterval(st.interval);
    st.interval = null;
  }
}

function _startExtraChainCountdown(code, seconds = 3600) {
  const cfg = _EXTRA_CHAIN_CONFIGS[code];
  const st = _extraChainState[code];
  if (!cfg || !st) return;
  _stopExtraChainTimer(code);
  let targetEnd = Date.now() + (seconds * 1000);
  try {
    const raw = localStorage.getItem(_getExtraChainStorageKey(code));
    if (raw) {
      const data = JSON.parse(raw);
      if (data && data.expires_at) targetEnd = data.expires_at;
    }
  } catch (e) {}

  const updateDisplay = () => {
    const remaining = Math.max(0, Math.floor((targetEnd - Date.now()) / 1000));
    const timer = document.getElementById(`${cfg.slug}CountdownTimer`);
    const pendingTimer = document.getElementById('activeCryptoPendingTimer');
    if (remaining <= 0) {
      const expText = _wTr('00:00 (منقضی شد)', '00:00 (Expired)');
      if (timer) timer.innerText = expText;
      if (pendingTimer && window.activePendingInvoiceType === cfg.code) pendingTimer.innerText = expText;
      _stopExtraChainTimer(code);
      return;
    }
    const mins = Math.floor(remaining / 60);
    const secs = remaining % 60;
    const timeStr = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    if (timer) timer.innerText = timeStr;
    if (pendingTimer && window.activePendingInvoiceType === cfg.code) pendingTimer.innerText = timeStr;
    _syncCryptoPollBar(remaining);
  };
  updateDisplay();
  st.interval = setInterval(updateDisplay, 1000);
}

function saveActiveExtraChainInvoice(code, inv, durationSec = 3600) {
  try {
    localStorage.setItem(_getExtraChainStorageKey(code), JSON.stringify({
      invoice: inv,
      expires_at: Date.now() + (durationSec * 1000),
    }));
  } catch (e) {}
}

function clearActiveExtraChainInvoice(code) {
  const cfg = _EXTRA_CHAIN_CONFIGS[code];
  const st = _extraChainState[code];
  if (!cfg || !st) return;
  try { localStorage.removeItem(_getExtraChainStorageKey(code)); } catch (e) {}
  _stopExtraChainTimer(code);
  st.invoice = null;
  _renderChainQrPreview(cfg.slug, '');
  document.getElementById(`${cfg.slug}InvoiceDetails`)?.classList.add('hidden');
  document.getElementById(`${cfg.slug}InvoiceInitial`)?.classList.remove('hidden');
  const inp = document.getElementById(`${cfg.slug}TxIdInput`);
  if (inp) inp.value = '';
  if (window.activePendingInvoiceType === cfg.code) updatePendingCardUI(null);
  updateTopupMutexUI();
}

function _setQrToggleExpanded(slug, expanded) {
  const btn = document.querySelector(`[data-qr-toggle="${slug}"]`);
  if (!btn) return;
  btn.setAttribute('aria-expanded', expanded ? 'true' : 'false');
  btn.classList.toggle('border-sky-500/60', Boolean(expanded));
}

function toggleChainQrPreview(slug) {
  if (!slug) return;
  const wrap = document.getElementById(`${slug}QrWrap`);
  const img = document.getElementById(`${slug}QrImg`);
  if (!wrap || !img || img.dataset.qrReady !== '1') return;
  const isOpening = wrap.classList.contains('hidden');
  wrap.classList.toggle('hidden', !isOpening);
  _setQrToggleExpanded(slug, isOpening);
  if (typeof hapticFeedback === 'function') hapticFeedback('selection');
}

function _renderChainQrPreview(slug, address) {
  const wrap = document.getElementById(`${slug}QrWrap`);
  const img = document.getElementById(`${slug}QrImg`);
  const cleanAddr = String(address || '').trim();
  if (wrap) wrap.classList.add('hidden');
  _setQrToggleExpanded(slug, false);
  if (!wrap || !img || !cleanAddr || cleanAddr === '--') {
    if (img) {
      delete img.dataset.qrReady;
      img.removeAttribute('src');
    }
    return;
  }
  img.dataset.qrReady = '1';
  if (typeof window.setAuthQrImage === 'function') {
    window.setAuthQrImage(img, cleanAddr);
  } else {
    img.src = `/api/user/qr?text=${encodeURIComponent(cleanAddr)}`;
  }
}

function _applyExtraChainInvoiceToUi(cfg, inv, remainingSec) {
  _ensureExtraChainViewsRendered();
  document.getElementById(`${cfg.slug}InvoiceInitial`)?.classList.add('hidden');
  document.getElementById(`${cfg.slug}InvoiceDetails`)?.classList.remove('hidden');
  const amtEl = document.getElementById(`${cfg.slug}AmountDisplay`);
  if (amtEl) amtEl.innerText = `${inv[cfg.amountField] || inv.amount_ton || ''} ${cfg.code}`;
  const addrEl = document.getElementById(`${cfg.slug}PayAddress`);
  if (addrEl) addrEl.innerText = inv.pay_address || '--';
  _renderChainQrPreview(cfg.slug, inv.pay_address);
  _startExtraChainCountdown(cfg.code, remainingSec);
  updatePendingCardUI(inv, remainingSec, cfg.code);
  updateTopupMutexUI();
}

function restoreActiveExtraChainInvoice(code) {
  const cfg = _EXTRA_CHAIN_CONFIGS[code];
  const st = _extraChainState[code];
  if (!cfg || !st) return false;
  try {
    const raw = localStorage.getItem(_getExtraChainStorageKey(code));
    if (!raw) {
      if (window.activePendingInvoiceType === cfg.code) updatePendingCardUI(null);
      return false;
    }
    const data = JSON.parse(raw);
    const remainingSec = Math.floor((data.expires_at - Date.now()) / 1000);
    if (remainingSec <= 0 || !data.invoice) {
      clearActiveExtraChainInvoice(code);
      return false;
    }
    st.invoice = data.invoice;
    _applyExtraChainInvoiceToUi(cfg, data.invoice, remainingSec);
    return true;
  } catch (e) {
    return false;
  }
}

function _renderExtraChainShell(cfg) {
  const container = document.getElementById(cfg.viewId);
  if (!container || container.dataset.rendered === '1') return;
  container.dataset.rendered = '1';
  const s = cfg.slug;
  const guides = (_wIsEn() ? cfg.guidesEn : cfg.guidesFa)
    .map(item => `<li>${item}</li>`)
    .join('');

  let directPayHtml = '';
  if (cfg.directPayType === 'metamask_bsc') {
    directPayHtml = `
      <button id="openBscMetaMaskBtn" type="button" class="btn btn-metamask w-full px-3 py-2.5 min-h-[40px] rounded-xl transition active:scale-[0.98] flex items-center justify-center gap-2 text-xs font-bold text-center leading-snug">
        <img src="${cfg.icon}" class="ui-icon-img w-4 h-4 shrink-0 inline-block" width="16" height="16" alt="" />
        <span>${escapeHtml(_wTr(cfg.directBtnFa, cfg.directBtnEn))}</span>
      </button>`;
  } else if (cfg.directPayType === 'solana_pay') {
    directPayHtml = `
      <button id="openSolanaPayBtn" type="button" class="btn btn-solana w-full px-3 py-2.5 min-h-[40px] rounded-xl transition active:scale-[0.98] flex items-center justify-center gap-2 text-xs font-bold text-center leading-snug">
        <img src="${cfg.icon}" class="ui-icon-img w-4 h-4 shrink-0 inline-block" width="16" height="16" alt="" />
        <span>${escapeHtml(_wTr(cfg.directBtnFa, cfg.directBtnEn))}</span>
      </button>`;
  }

  container.innerHTML = `
    <div id="${s}InvoiceInitial" class="text-center py-2 space-y-2">
      <p class="text-[11px] t-muted">${escapeHtml(_wTr(cfg.introFa, cfg.introEn))}</p>
      <button id="generate${cfg.code}InvoiceBtn" type="button" class="w-full bg-sky-600 hover:bg-sky-500 text-white font-bold py-2.5 rounded-xl transition shadow active:scale-[0.98] flex items-center justify-center gap-1.5">
        <img src="${cfg.icon}" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" />
        <span>${escapeHtml(_wTr(`ایجاد فاکتور ${cfg.nameFa}`, `Create ${cfg.nameEn} Invoice`))}</span>
      </button>
    </div>

    <div id="${s}InvoiceDetails" class="space-y-2.5 hidden">
      <div class="card-inset rounded-xl p-3 border ${cfg.borderCls} space-y-2">
        <div class="flex justify-between items-center text-[11px] pb-1.5 border-b border-card-border">
          <span class="t-muted">${escapeHtml(_wTr('مهلت واریز و ثبت:', 'Payment Deadline:'))}</span>
          <span id="${s}CountdownTimer" class="font-sans num-bidi font-bold ${cfg.accentTextCls} text-xs" dir="ltr">60:00</span>
        </div>
        <div class="flex justify-between items-center text-[11px] pb-1.5 border-b border-card-border">
          <span class="t-muted">${escapeHtml(_wTr('مقدار قابل واریز:', 'Exact Amount Due:'))}</span>
          <div class="flex items-center gap-1 ltr:flex-row-reverse">
            <button id="copy${cfg.code}AmountBtn" type="button" class="min-w-[32px] min-h-[32px] inline-flex items-center justify-center p-1 rounded-lg bg-transparent border-0 shadow-none ${cfg.accentTextCls} transition active:scale-95" title="${escapeHtml(_wTr('کپی مقدار', 'Copy Amount'))}">
              <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
            </button>
            <b id="${s}AmountDisplay" class="${cfg.accentTextCls} font-sans num-bidi font-bold" dir="ltr">-- ${cfg.code}</b>
          </div>
        </div>
        <div class="space-y-1">
          <div class="flex justify-between items-center text-[11px]">
            <span class="t-muted">${escapeHtml(_wTr(`آدرس کیف پول ${cfg.nameFa}:`, `${cfg.nameEn} Destination Address:`))}</span>
            <button type="button" id="toggle${cfg.code}QrBtn" data-qr-toggle="${s}" aria-expanded="false" aria-controls="${s}QrWrap" class="w-7 h-7 rounded-lg card-inset border border-card-border hover:border-cyan-500/50 inline-flex items-center justify-center transition active:scale-95 shrink-0" title="${escapeHtml(_wTr('نمایش کیوآرکد', 'Show QR Code'))}" aria-label="${escapeHtml(_wTr(`نمایش کیوآرکد ${cfg.code}`, `Show ${cfg.code} QR Code`))}">
              <img src="/static/img/icons/qr.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
            </button>
          </div>
          <button id="copy${cfg.code}AddressBtn" type="button" class="w-full text-left card-inset p-2.5 rounded-xl font-sans text-[11px] break-all select-all transition ${cfg.addrTextCls} font-bold flex items-center justify-between gap-2 cursor-pointer active:scale-[0.99] min-w-0" dir="ltr">
            <span id="${s}PayAddress" class="break-all leading-relaxed flex-1 min-w-0 font-bold ${cfg.addrTextCls}">--</span>
            <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 ${cfg.accentTextCls}" width="14" height="14" alt="" />
          </button>
          <div id="${s}QrWrap" class="hidden flex flex-col items-center gap-1 pt-2 pb-1">
            <img id="${s}QrImg" class="w-32 h-32 rounded-xl bg-white p-1.5 border border-card-border shadow-sm" alt="${cfg.code} QR" width="128" height="128" />
          </div>
        </div>
        <div class="space-y-1 pt-1.5 border-t border-card-border">
          <label class="text-[11px] t-muted font-bold block">${escapeHtml(_wTr(cfg.hashLabelFa, cfg.hashLabelEn))}</label>
          <input type="text" id="${s}TxIdInput" placeholder="${escapeHtml(_wTr(cfg.hashPlaceholderFa, cfg.hashPlaceholderEn))}" class="input-base w-full p-2 rounded-xl font-sans num-bidi text-xs outline-none" />
          <p id="${s}TxIdValidationHint" class="hidden text-[10.5px] mt-1 leading-snug"></p>
        </div>
        <div class="card-inset rounded-xl p-2.5 space-y-1.5 border ${cfg.guideBorderCls} text-[11px] leading-relaxed text-justify">
          <div class="flex items-center gap-1.5 font-bold ${cfg.accentTextCls}">
            <img src="/static/img/icons/lightbulb.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block" width="16" height="16" alt="" />
            <span>${escapeHtml(_wTr(`راهنمای واریز امن ${cfg.nameFa}:`, `${cfg.nameEn} Deposit Guide:`))}</span>
          </div>
          <ul class="space-y-2 t-muted ps-5 list-disc ${cfg.markerCls} text-start leading-relaxed">${guides}</ul>
        </div>
      </div>

      <div class="space-y-2 pt-1">
        ${directPayHtml}
        <div class="grid grid-cols-2 gap-2">
          <button id="submit${cfg.code}TxIdBtn" type="button" class="btn btn-primary py-2.5 px-3 rounded-xl font-bold flex items-center justify-center gap-1.5 text-xs active:scale-95 transition shadow-sm">
            <svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg>
            <span>${escapeHtml(_wTr('بررسی وضعیت', 'Check Status'))}</span>
          </button>
          <button id="cancel${cfg.code}InvoiceBtn" type="button" class="w-full bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/40 text-rose-600 dark:text-rose-400 font-bold py-2.5 px-3 rounded-xl text-xs flex items-center justify-center gap-1.5 active:scale-95 transition shadow-xs">
            <svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/></svg>
            <span>${escapeHtml(_wTr('انصراف', 'Cancel'))}</span>
          </button>
        </div>
      </div>
    </div>`;

  _bindExtraChainHandlers(cfg);
}

function _ensureExtraChainViewsRendered() {
  Object.values(_EXTRA_CHAIN_CONFIGS).forEach(_renderExtraChainShell);
}

async function _payWithEvmMetaMask({ chainIdHex, chainIdDec, chainName, currencySymbol, rpcUrl, explorerUrl, invoice, amountField, inputEl, submitBtnEl }) {
  if (!invoice || !invoice.pay_address) {
    showToast(_wTr(`⚠️ ابتدا فاکتور ${currencySymbol} را ایجاد فرمایید.`, `⚠️ Please create a ${currencySymbol} invoice first.`));
    return;
  }
  const toAddress = invoice.pay_address;
  const rawWei = String(invoice.wei || '0').trim();
  const safeWeiDec = /^\d+$/.test(rawWei) ? rawWei : '0';
  let weiHex = '0x0';
  try { weiHex = '0x' + BigInt(safeWeiDec).toString(16); } catch (_) { weiHex = '0x0'; }

  const dispAmt = invoice[amountField] || invoice.amount_ton || '';
  if (typeof copyToClipboard === 'function') {
    copyToClipboard(toAddress, _wTr(`📋 آدرس ولت کپی شد (${dispAmt} ${currencySymbol})`, `📋 Wallet address copied (${dispAmt} ${currencySymbol})`));
  }

  if (window.ethereum) {
    try {
      try {
        await window.ethereum.request({ method: 'wallet_switchEthereumChain', params: [{ chainId: chainIdHex }] });
      } catch (switchError) {
        if (switchError.code === 4902) {
          await window.ethereum.request({
            method: 'wallet_addEthereumChain',
            params: [{
              chainId: chainIdHex,
              chainName,
              nativeCurrency: { name: currencySymbol, symbol: currencySymbol, decimals: 18 },
              rpcUrls: [rpcUrl],
              blockExplorerUrls: [explorerUrl],
            }],
          });
        }
      }
      const accounts = await window.ethereum.request({ method: 'eth_requestAccounts' });
      if (accounts && accounts.length > 0) {
        const txHash = await window.ethereum.request({
          method: 'eth_sendTransaction',
          params: [{ from: accounts[0], to: toAddress, value: weiHex, chainId: chainIdHex }],
        });
        if (txHash) {
          if (inputEl) inputEl.value = txHash;
          showToast(_wTr('✅ تراکنش در متامسک ثبت شد! در حال تأیید خودکار...', '✅ Transaction submitted in MetaMask! Verifying...'));
          setTimeout(() => submitBtnEl?.click(), 1200);
          return;
        }
      }
    } catch (ethErr) {
      if (ethErr.code === 4001) {
        showToast(_wTr('تراکنش در متامسک لغو شد.', 'MetaMask transaction cancelled.'));
        return;
      }
    }
  }
  const deepLink = Number(chainIdDec) === 137
    ? `https://metamask.app.link/send/${toAddress}@137?value=${encodeURIComponent(safeWeiDec)}`
    : `https://metamask.app.link/send/${toAddress}@${chainIdDec}?value=${encodeURIComponent(safeWeiDec)}`;
  _openWalletUniversalUrl(deepLink);
}

function _bindExtraChainHandlers(cfg) {
  const s = cfg.slug;
  const st = _extraChainState[cfg.code];

  document.getElementById(`generate${cfg.code}InvoiceBtn`)?.addEventListener('click', async () => {
    const amt = getTopupAmountToman();
    if (!validateTopupAmount(amt)) return;
    const btn = document.getElementById(`generate${cfg.code}InvoiceBtn`);
    btn.disabled = true;
    btn.innerText = _wTr(`در حال ایجاد فاکتور ${cfg.nameFa}...`, `Creating ${cfg.nameEn} invoice...`);
    try {
      const res = await cfg.createApi(amt);
      if (res.ok && res.invoice) {
        st.invoice = res.invoice;
        const sec = res.invoice.remaining_seconds || (res.invoice.expires_minutes ? res.invoice.expires_minutes * 60 : 3600);
        saveActiveExtraChainInvoice(cfg.code, res.invoice, sec);
        _applyExtraChainInvoiceToUi(cfg, res.invoice, sec);
      } else {
        showToast(`❌ ${res.message || _wTr('خطا در ایجاد فاکتور', 'Error creating invoice')}`);
      }
    } catch (e) {
      showToast(_wTr('❌ خطا در برقراری ارتباط با سرور.', '❌ Server connection error.'));
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<img src="${cfg.icon}" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" /><span>${escapeHtml(_wTr(`ایجاد فاکتور ${cfg.nameFa}`, `Create ${cfg.nameEn} Invoice`))}</span>`;
    }
  });

  const handleCopyAddr = () => {
    const addr = document.getElementById(`${s}PayAddress`)?.innerText?.trim();
    if (addr && addr !== '--') {
      copyToClipboard(addr, _wTr(`📋 آدرس ولت ${cfg.nameFa} کپی شد.`, `📋 ${cfg.code} wallet address copied.`));
      hapticFeedback('success');
    }
  };
  document.getElementById(`copy${cfg.code}AddressBtn`)?.addEventListener('click', handleCopyAddr);
  document.getElementById(`${s}PayAddress`)?.addEventListener('click', handleCopyAddr);

  document.getElementById(`copy${cfg.code}AmountBtn`)?.addEventListener('click', () => {
    const amt = st.invoice?.[cfg.amountField] || st.invoice?.amount_ton;
    if (amt) {
      copyToClipboard(String(amt), _wTr(`📋 مقدار ${cfg.code} کپی شد.`, `📋 ${cfg.code} amount copied.`));
      hapticFeedback('success');
    }
  });

  document.getElementById(`cancel${cfg.code}InvoiceBtn`)?.addEventListener('click', async () => {
    if (st.invoice?.id && window.api?.cancelCryptoInvoice) {
      try { await window.api.cancelCryptoInvoice(st.invoice.id); } catch (e) {}
    }
    clearActiveExtraChainInvoice(cfg.code);
    updateTopupMutexUI();
    showToast(_wTr(`فاکتور ${cfg.nameFa} لغو شد.`, `${cfg.code} invoice cancelled.`));
  });

  _bindTxHashSmartInput(document.getElementById(`${s}TxIdInput`), document.getElementById(`${s}TxIdValidationHint`), cfg.code);

  document.getElementById(`submit${cfg.code}TxIdBtn`)?.addEventListener('click', () => {
    _runChainTxVerifyFlow({
      code: cfg.code,
      slug: s,
      btnEl: document.getElementById(`submit${cfg.code}TxIdBtn`),
      invoiceId: st.invoice?.id,
      needInvoiceFa: `⚠️ ابتدا فاکتور ${cfg.nameFa} را ایجاد فرمایید.`,
      needInvoiceEn: `⚠️ Please create a ${cfg.code} invoice first.`,
      needTxFa: '⚠️ لطفاً شناسه/هش تراکنش را وارد فرمایید.',
      needTxEn: '⚠️ Please enter the transaction hash/signature.',
      verifyOkFa: `🎉 واریز ${cfg.code} تأیید شد و کیف پول شارژ گردید!`,
      verifyOkEn: `🎉 ${cfg.code} deposit verified and wallet credited!`,
      verifyErrFa: `تراکنش در شبکه ${cfg.nameEn} تأیید نشد`,
      verifyErrEn: `Transaction not confirmed on ${cfg.nameEn}`,
      verifyApi: cfg.verifyApi,
      requireExplicitPaid: true,
      onPaidClear: () => clearActiveExtraChainInvoice(cfg.code),
    });
  });

  if (cfg.code === 'BNB') {
    document.getElementById('openBscMetaMaskBtn')?.addEventListener('click', () => {
      _payWithEvmMetaMask({
        chainIdHex: '0x38',
        chainIdDec: 56,
        chainName: 'BNB Smart Chain Mainnet',
        currencySymbol: 'BNB',
        rpcUrl: 'https://bsc-dataseed.binance.org/',
        explorerUrl: 'https://bscscan.com/',
        invoice: _extraChainState.BNB.invoice,
        amountField: 'amount_bnb',
        inputEl: document.getElementById('bnbTxIdInput'),
        submitBtnEl: document.getElementById('submitBNBTxIdBtn'),
      });
    });
  }

  if (cfg.code === 'SOL') {
    document.getElementById('openSolanaPayBtn')?.addEventListener('click', () => {
      const inv = _extraChainState.SOL.invoice;
      if (!inv?.pay_address) return;
      const uri = inv.deep_link || `solana:${inv.pay_address}?amount=${inv.amount_sol || inv.amount_ton || ''}`;
      _openWalletUniversalUrl(uri);
    });
  }
}

async function openTopupModal(defaultAmt, forceCrypto = false) {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'wallet_modals');
  }
  const { minAmt } = getTopupLimits();
  const amt = defaultAmt ? Math.max(Number(defaultAmt), minAmt) : null;
  const inputEl = document.getElementById('topupAmountInput');
  if (inputEl) {
    inputEl.dataset.curCurrency = 'toman';
    inputEl.value = amt !== null ? String(Math.round(amt)) : '';
  }

  // Initialize selected tab for new modal session
  window.currentTopupTab = forceCrypto ? 'crypto' : null;

  const applyMethodTabs = (s, isInitial = false) => {
    try {
      if (!s) return;
      const hasActiveCrypto = restoreActiveCryptoInvoice();
      const hasActiveTrx = restoreActiveTrxInvoice();
      const hasActivePol = restoreActivePolInvoice();
      const hasActiveBnb = restoreActiveExtraChainInvoice('BNB');
      const hasActiveDoge = restoreActiveExtraChainInvoice('DOGE');
      const hasActiveSol = restoreActiveExtraChainInvoice('SOL');
      const hasActiveXrp = restoreActiveExtraChainInvoice('XRP');
      const hasActiveXlm = restoreActiveExtraChainInvoice('XLM');
      const activeType = getActiveInvoiceType();
      const anyEnabled = s.card_enabled !== false || s.stars_enabled !== false || s.crypto_enabled !== false || s.trx_enabled !== false || s.pol_enabled !== false || s.bnb_enabled === true || s.doge_enabled === true || s.sol_enabled === true || s.xrp_enabled === true || s.xlm_enabled === true;
      if (!anyEnabled) {
        document.getElementById('topupMethodTabs')?.classList.add('hidden');
        document.getElementById('topupAmountSection')?.classList.add('hidden');
        document.getElementById('topupGatewayCheckWarning')?.classList.add('hidden');
        ['topupCardView', 'topupStarsView', 'topupCryptoView', 'topupTrxView', 'topupPolView', 'topupBnbView', 'topupDogeView', 'topupSolView', 'topupXrpView', 'topupXlmView']
          .forEach(id => document.getElementById(id)?.classList.add('hidden'));
        document.getElementById('topupAllDisabledState')?.classList.remove('hidden');
      } else {
        document.getElementById('topupGatewayCheckWarning')?.classList.toggle('hidden', Boolean(activeType));
        if (activeType === 'CARD') {
          switchToCardTab();
        } else if (activeType === 'TON') {
          switchToCryptoTab();
        } else if (activeType === 'TRX') {
          switchTopupTab('trx');
        } else if (activeType === 'POL') {
          switchTopupTab('pol');
        } else if (activeType === 'BNB') {
          switchTopupTab('bnb');
        } else if (activeType === 'DOGE') {
          switchTopupTab('doge');
        } else if (activeType === 'SOL') {
          switchTopupTab('sol');
        } else if (activeType === 'XRP') {
          switchTopupTab('xrp');
        } else if (activeType === 'XLM') {
          switchTopupTab('xlm');
        } else if ((hasActiveCrypto || forceCrypto) && s.crypto_enabled !== false) {
          switchToCryptoTab();
        } else if (hasActiveTrx && s.trx_enabled !== false) {
          switchTopupTab('trx');
        } else if (hasActivePol && s.pol_enabled !== false) {
          switchTopupTab('pol');
        } else if (hasActiveBnb && s.bnb_enabled === true) {
          switchTopupTab('bnb');
        } else if (hasActiveDoge && s.doge_enabled === true) {
          switchTopupTab('doge');
        } else if (hasActiveSol && s.sol_enabled === true) {
          switchTopupTab('sol');
        } else if (hasActiveXrp && s.xrp_enabled === true) {
          switchTopupTab('xrp');
        } else if (hasActiveXlm && s.xlm_enabled === true) {
          switchTopupTab('xlm');
        } else if (!isInitial && window.currentTopupTab) {
          if (window.currentTopupTab === 'stars' && s.stars_enabled !== false) {
            switchTopupTab('stars');
          } else if (window.currentTopupTab === 'crypto' && s.crypto_enabled !== false) {
            switchToCryptoTab();
          } else if (window.currentTopupTab === 'trx' && s.trx_enabled !== false) {
            switchTopupTab('trx');
          } else if (window.currentTopupTab === 'pol' && s.pol_enabled !== false) {
            switchTopupTab('pol');
          } else if (window.currentTopupTab === 'bnb' && s.bnb_enabled === true) {
            switchTopupTab('bnb');
          } else if (window.currentTopupTab === 'doge' && s.doge_enabled === true) {
            switchTopupTab('doge');
          } else if (window.currentTopupTab === 'sol' && s.sol_enabled === true) {
            switchTopupTab('sol');
          } else if (window.currentTopupTab === 'xrp' && s.xrp_enabled === true) {
            switchTopupTab('xrp');
          } else if (window.currentTopupTab === 'xlm' && s.xlm_enabled === true) {
            switchTopupTab('xlm');
          } else if (window.currentTopupTab === 'card' && s.card_enabled !== false) {
            switchToCardTab();
          } else {
            if (s.card_enabled !== false && !isCardCurrencyLocked()) switchToCardTab();
            else if (s.crypto_enabled !== false) switchToCryptoTab();
            else if (s.trx_enabled !== false) switchTopupTab('trx');
            else if (s.pol_enabled !== false) switchTopupTab('pol');
            else if (s.bnb_enabled === true) switchTopupTab('bnb');
            else if (s.doge_enabled === true) switchTopupTab('doge');
            else if (s.sol_enabled === true) switchTopupTab('sol');
            else if (s.xrp_enabled === true) switchTopupTab('xrp');
            else if (s.xlm_enabled === true) switchTopupTab('xlm');
            else if (s.stars_enabled !== false) switchTopupTab('stars');
            else if (s.card_enabled !== false) switchToCardTab();
          }
        } else {
          const effCurr = typeof window.getEffectiveWalletCurrency === 'function' ? window.getEffectiveWalletCurrency() : 'toman';
          const currTabCandidate = effCurr === 'ton' ? 'crypto' : effCurr;
          const lastSavedMethod = _getLastTopupMethod();
          const isCandidateEnabled = (tab) => (
            (tab === 'card' && s.card_enabled !== false && !isCardCurrencyLocked()) ||
            (tab === 'crypto' && s.crypto_enabled !== false) ||
            (tab === 'trx' && s.trx_enabled !== false) ||
            (tab === 'pol' && s.pol_enabled !== false) ||
            (tab === 'bnb' && s.bnb_enabled === true) ||
            (tab === 'doge' && s.doge_enabled === true) ||
            (tab === 'sol' && s.sol_enabled === true) ||
            (tab === 'xrp' && s.xrp_enabled === true) ||
            (tab === 'xlm' && s.xlm_enabled === true) ||
            (tab === 'stars' && s.stars_enabled !== false)
          );
          if (effCurr !== 'toman' && isCandidateEnabled(currTabCandidate)) {
            switchTopupTab(currTabCandidate);
          } else if (lastSavedMethod && isCandidateEnabled(lastSavedMethod)) {
            switchTopupTab(lastSavedMethod);
          } else if (s.card_enabled !== false && !isCardCurrencyLocked()) {
            switchToCardTab();
          } else if (s.crypto_enabled !== false) {
            switchToCryptoTab();
          } else if (s.trx_enabled !== false) {
            switchTopupTab('trx');
          } else if (s.pol_enabled !== false) {
            switchTopupTab('pol');
          } else if (s.bnb_enabled === true) {
            switchTopupTab('bnb');
          } else if (s.doge_enabled === true) {
            switchTopupTab('doge');
          } else if (s.sol_enabled === true) {
            switchTopupTab('sol');
          } else if (s.xrp_enabled === true) {
            switchTopupTab('xrp');
          } else if (s.xlm_enabled === true) {
            switchTopupTab('xlm');
          } else if (s.stars_enabled !== false) {
            switchTopupTab('stars');
          } else if (s.card_enabled !== false) {
            switchToCardTab();
          }
        }
      }
      window.syncTopupModalCurrencyUI();
      updateTopupMutexUI();
      if (s) {
        applyManualCardLockState(
          s.manual_card_blocked ? s.manual_card_blocked_until : null,
          s.manual_card_block_remaining_seconds || 0
        );
      }
    } catch (err) {
      console.warn('Error applying topup method tabs:', err);
    }
  };

  // Apply cached storeSettings immediately if available
  _ensureExtraChainViewsRendered();
  _syncTonConnectTargetChips();
  _syncTopupShortageBanner();
  window.syncWalletHappyHourBanners?.();
  try {
    applyMethodTabs(window.storeSettings, true);
  } catch (e) {}

  // Open modal immediately with 0ms delay
  openModal('topupModal');
  _startCryptoModalAutoSync();

  // Load/refresh settings in background (SWR pattern)
  try {
    await loadTopupInfo({ refresh: true });
    applyMethodTabs(window.storeSettings, false);
    _syncTopupShortageBanner();
  } catch (e) {}
}

function bindWalletTabListeners() {
  // Initialize wallet card graphic/classic view state from localStorage
  const isGraphic = localStorage.getItem('user_wallet_card_view') !== 'classic';
  if (window.toggleWalletCardView) {
    window.toggleWalletCardView(isGraphic, false);
  }

  const soundToggle = document.getElementById('settingToggleSoundFx');
  if (soundToggle) {
    soundToggle.checked = localStorage.getItem('user_sound_fx_disabled') !== '1';
  }

  const activeCryptoBtn = document.getElementById('openActiveCryptoBtn');
  if (activeCryptoBtn && !activeCryptoBtn.dataset.walletBound) {
    activeCryptoBtn.dataset.walletBound = '1';
    activeCryptoBtn.addEventListener('click', async () => {
      const pType = window.activePendingInvoiceType;
      if (pType === 'TRX') {
        await openTopupModal(50000);
        switchTopupTab('trx');
      } else if (pType === 'POL') {
        await openTopupModal(50000);
        switchTopupTab('pol');
      } else if (_EXTRA_CHAIN_CONFIGS[pType]) {
        await openTopupModal(50000);
        switchTopupTab(_EXTRA_CHAIN_CONFIGS[pType].tab);
      } else if (pType === 'CARD') {
        await openTopupModal(50000);
        switchTopupTab('card');
      } else {
        await openTopupModal(50000, true);
      }
    });
  }

  const redeemBtn = document.getElementById('redeemVoucherBtn');
  const voucherInput = document.getElementById('voucherCodeInput');
  if (redeemBtn && voucherInput && !redeemBtn.dataset.walletBound) {
    redeemBtn.dataset.walletBound = '1';
    redeemBtn.addEventListener('click', async () => {
      const code = voucherInput.value.trim();
      if (!code) {
        showToast(_wTr('لطفاً کد شارژ را وارد نمایید.', 'Please enter a voucher code.'), 'warning');
        return;
      }
      redeemBtn.disabled = true;
      redeemBtn.innerHTML = `<span>${_wTr('در حال بررسی...', 'Checking...')}</span>`;
      try {
        const res = await window.api.redeemVoucher(code);
        if (res.ok) {
          showToast(res.message || _wTr('کیف پول با موفقیت شارژ گردید!', 'Wallet credited successfully!'), 'success');
          voucherInput.value = '';
          const haptic = window.api?.haptic || window.hapticFeedback;
          if (haptic) haptic('success');
          if (typeof syncUserDataWithApi === 'function') syncUserDataWithApi(window.currentAccountId);
        } else {
          showToast(res.message || _wTr('کد شارژ نامعتبر است.', 'Invalid voucher code.'), 'error');
        }
      } catch (err) {
        showToast(_wTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'), 'error');
      } finally {
        redeemBtn.disabled = false;
        redeemBtn.innerHTML = `<span class="inline-flex items-center gap-1"><img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" /><span>${_wTr('اعمال', 'Apply')}</span></span>`;
      }
    });
  }

  restoreActiveCryptoInvoice();
  restoreActiveTrxInvoice();
  restoreActivePolInvoice();
  Object.keys(_EXTRA_CHAIN_CONFIGS).forEach(restoreActiveExtraChainInvoice);
}
window.bindWalletTabListeners = bindWalletTabListeners;

function setupWalletListeners() {
  bindWalletTabListeners();
  // Pre-fetch topup settings in background for instant modal responsiveness
  loadTopupInfo().catch(() => {});

  setupWalletTopupModalListeners();
  if (typeof window.registerPartialOnLoad === 'function') {
    window.registerPartialOnLoad('app/wallet_modals', setupWalletTopupModalListeners);
    window.registerPartialOnLoad('app/tab_wallet', bindWalletTabListeners);
  }
}

function setupWalletTopupModalListeners() {
  const modalEl = document.getElementById('topupModal');
  if (!modalEl || modalEl.dataset.topupModalBound === '1') return;
  modalEl.dataset.topupModalBound = '1';
  modalEl.addEventListener('click', (evt) => {
    if (evt.target === modalEl) {
      _cancelPendingTonConnectFlow();
      _stopCryptoModalAutoSync();
      return;
    }
    const qrBtn = evt.target?.closest?.('[data-qr-toggle]');
    if (qrBtn) {
      evt.preventDefault();
      toggleChainQrPreview(qrBtn.getAttribute('data-qr-toggle'));
      return;
    }
    const tcChip = evt.target?.closest?.('[data-tc-wallet]');
    if (tcChip) {
      evt.preventDefault();
      _setTonConnectWalletTarget(tcChip.getAttribute('data-tc-wallet'));
      if (typeof hapticFeedback === 'function') hapticFeedback('selection');
    }
  });
  _ensureExtraChainViewsRendered();
  _syncTonConnectTargetChips();

  const topupAmountInput = document.getElementById('topupAmountInput');
  topupAmountInput?.addEventListener('input', () => {
    updateTopupDisplays(getTopupAmountToman());
  });

  document.querySelectorAll('.topup-preset-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const tomanAmt = parseInt(btn.getAttribute('data-amt') || '50000', 10);
      const tabCurr = getActiveTopupTabCurrency();
      const dispAmt = typeof window.convertTomanToDisplayNumber === 'function'
        ? window.convertTomanToDisplayNumber(tomanAmt, { currency: tabCurr, roundUp: true })
        : tomanAmt;
      if (topupAmountInput) {
        topupAmountInput.dataset.curCurrency = tabCurr;
        topupAmountInput.value = dispAmt;
      }
      updateTopupDisplays(getTopupAmountToman());
    });
  });

  const methodCardBtn = document.getElementById('topupMethodCardBtn');
  const methodStarsBtn = document.getElementById('topupMethodStarsBtn');
  const methodCryptoBtn = document.getElementById('topupMethodCryptoBtn');
  const methodTrxBtn = document.getElementById('topupMethodTrxBtn');

  methodCardBtn?.addEventListener('click', () => {
    switchTopupTab('card');
  });

  methodStarsBtn?.addEventListener('click', () => {
    switchTopupTab('stars');
  });

  methodCryptoBtn?.addEventListener('click', () => {
    switchTopupTab('crypto');
    restoreActiveCryptoInvoice();
  });

  methodTrxBtn?.addEventListener('click', () => {
    switchTopupTab('trx');
    restoreActiveTrxInvoice();
  });

  const methodPolBtn = document.getElementById('topupMethodPolBtn');
  methodPolBtn?.addEventListener('click', () => {
    switchTopupTab('pol');
    restoreActivePolInvoice();
  });

  Object.values(_EXTRA_CHAIN_CONFIGS).forEach((cfg) => {
    document.getElementById(cfg.tabBtnId)?.addEventListener('click', () => {
      _ensureExtraChainViewsRendered();
      switchTopupTab(cfg.tab);
      restoreActiveExtraChainInvoice(cfg.code);
    });
  });

  document.getElementById('closeTopupModalBtn')?.addEventListener('click', () => {
    _cancelPendingTonConnectFlow();
    _stopCryptoModalAutoSync();
    closeModal('topupModal');
  });

  const handleCopyCard = () => {
    const cardEl = document.getElementById('topupCardNumber');
    const card = cardEl?.innerText?.trim();
    if (card && !card.includes('----') && !card.includes('ثبت نشده') && !card.includes('Not set')) {
      const cleanDigits = card.replace(/[^\d]/g, '');
      copyToClipboard(cleanDigits || card, _wTr('📋 شماره کارت در کلیپ‌بورد کپی شد.', '📋 Card number copied to clipboard.'));
      hapticFeedback('success');
      window.flashCopyIconFeedback?.(document.getElementById('copyTopupCardBtn'), 1500);
    } else {
      showToast(_wTr('⚠️ شماره کارتی برای کپی کردن یافت نشد.', '⚠️ No card number found to copy.'));
    }
  };

  document.getElementById('copyTopupCardBtn')?.addEventListener('click', handleCopyCard);
  document.getElementById('topupCardNumber')?.addEventListener('click', handleCopyCard);

  const handleCopyCardAmount = () => {
    const amtEl = document.getElementById('topupCardAmountDisplay');
    const amtText = amtEl?.innerText?.trim();
    if (amtText && !amtText.includes('--')) {
      const cleanDigits = amtText.replace(/[^\d]/g, '');
      copyToClipboard(cleanDigits || amtText, _wTr('📋 مبلغ در کلیپ‌بورد کپی شد.', '📋 Amount copied to clipboard.'));
      hapticFeedback('success');
      window.flashCopyIconFeedback?.(document.getElementById('copyTopupCardAmountBtn'), 1500);
    }
  };

  document.getElementById('copyTopupCardAmountBtn')?.addEventListener('click', handleCopyCardAmount);
  document.getElementById('topupCardAmountDisplay')?.addEventListener('click', handleCopyCardAmount);

  window.updateCardTopupSubmitState();
  const imageInput = document.getElementById('topupCardImageInput');
  const uploadImgBtn = document.getElementById('uploadCardReceiptImageBtn');
  const previewContainer = document.getElementById('receiptImagePreviewContainer');
  const previewImg = document.getElementById('receiptImagePreview');
  const previewName = document.getElementById('receiptImageName');
  const removeImgBtn = document.getElementById('removeReceiptImageBtn');

  uploadImgBtn?.addEventListener('click', () => {
    imageInput?.click();
  });

  function compressReceiptImage(file, maxDimension = 1400, quality = 0.85) {
    return new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = (evt) => {
        const rawData = evt.target.result;
        const img = new Image();
        img.onload = () => {
          let { width, height } = img;
          if (width > maxDimension || height > maxDimension) {
            if (width > height) {
              height = Math.round((height * maxDimension) / width);
              width = maxDimension;
            } else {
              width = Math.round((width * maxDimension) / height);
              height = maxDimension;
            }
          }
          const canvas = document.createElement('canvas');
          canvas.width = width;
          canvas.height = height;
          const ctx = canvas.getContext('2d');
          if (!ctx || !width || !height) {
            resolve(rawData);
            return;
          }
          ctx.drawImage(img, 0, 0, width, height);
          const compressed = canvas.toDataURL('image/jpeg', quality);
          resolve(compressed && compressed.length > 100 ? compressed : rawData);
        };
        img.onerror = () => resolve(rawData);
        img.src = rawData;
      };
      reader.onerror = () => resolve(null);
      reader.readAsDataURL(file);
    });
  }

  const receiptTextInput = document.getElementById('topupCardReceiptInput');
  receiptTextInput?.addEventListener('input', async (e) => {
    _cardTopupGuardState.selectedTextHash = await computeReceiptTextFingerprint(e.target.value);
    window.updateCardTopupSubmitState();
  });

  const resetSelectedReceiptImage = () => {
    _cardTopupGuardState.selectedImageBase64 = null;
    _cardTopupGuardState.selectedImageHash = null;
    _cardTopupGuardState.selectedFileKey = null;
    if (imageInput) imageInput.value = '';
    previewContainer?.classList.add('hidden');
    uploadImgBtn?.classList.remove('hidden');
    window.updateCardTopupSubmitState();
  };

  imageInput?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      showToast(_wTr('⚠️ حداکثر حجم مجاز تصویر 10 مگابایت است.', '⚠️ Maximum allowed image size is 10 MB.'));
      return;
    }
    const compressedBase64 = await compressReceiptImage(file);
    if (!compressedBase64) {
      showToast(_wTr('⚠️ خطا در پردازش تصویر فیش.', '⚠️ Failed to process the receipt image.'));
      return;
    }
    _cardTopupGuardState.selectedImageBase64 = compressedBase64;
    _cardTopupGuardState.selectedFileKey = `file:${file.name}:${file.size}:${file.lastModified}`;
    _cardTopupGuardState.selectedImageHash = await computeReceiptImageFingerprint(compressedBase64);
    if (previewImg) previewImg.src = _cardTopupGuardState.selectedImageBase64;
    if (previewName) previewName.innerText = file.name || _wTr('تصویر رسید انتخاب شد', 'Receipt image selected');
    previewContainer?.classList.remove('hidden');
    uploadImgBtn?.classList.add('hidden');
    window.updateCardTopupSubmitState();
  });

  removeImgBtn?.addEventListener('click', resetSelectedReceiptImage);

  document.getElementById('submitCardTopupBtn')?.addEventListener('click', async () => {
    if (isCardCurrencyLocked()) {
      _syncCardCurrencyLock();
      showToast(_wTr('درگاه کارت‌به‌کارت فقط با واحد تومان فعال است.', 'Card-to-Card is only active in Toman currency.'), 'warning');
      return;
    }
    const amt = getTopupAmountToman();
    const receipt = document.getElementById('topupCardReceiptInput')?.value?.trim();
    if (!validateTopupAmount(amt)) return;
    if (!_cardTopupGuardState.selectedImageBase64) {
      showToast(_wTr('⚠️ لطفاً تصویر فیش واریزی را بارگذاری فرمایید.', '⚠️ Please upload the payment receipt image.'));
      window.updateCardTopupSubmitState();
      return;
    }

    const submitBtn = document.getElementById('submitCardTopupBtn');
    const submittedImgHash = _cardTopupGuardState.selectedImageHash;
    const submittedFileKey = _cardTopupGuardState.selectedFileKey;
    const submittedTextHash = await computeReceiptTextFingerprint(receipt || '');
    _cardTopupGuardState.selectedTextHash = submittedTextHash;

    submitBtn.disabled = true;
    submitBtn.classList.add('opacity-40', 'cursor-not-allowed');
    submitBtn.innerText = _wTr('در حال ثبت...', 'Submitting...');
    try {
      const res = await window.api.submitCardTopup(
        amt,
        receipt || '',
        _cardTopupGuardState.selectedImageBase64,
      );
      if (res.ok) {
        if (submittedImgHash) _cardTopupGuardState.knownDuplicateHashes.add(submittedImgHash);
        if (submittedFileKey) _cardTopupGuardState.knownDuplicateHashes.add(submittedFileKey);
        if (submittedTextHash) _cardTopupGuardState.knownDuplicateHashes.add(submittedTextHash);
        _cardTopupGuardState.serverRejectedKey = null;
        _cardTopupGuardState.serverRejectedMsg = '';
        if (receiptTextInput) {
          receiptTextInput.value = '';
          _cardTopupGuardState.selectedTextHash = null;
        }
        showToast(_wTr('✅ رسید با موفقیت ثبت شد و پس از بررسی ادمین حساب شارژ می‌گردد.', '✅ Receipt submitted and will be credited after admin review.'));
        resetSelectedReceiptImage();
        closeModal('topupModal');
        if (typeof window.markAwaitingTopupSync === 'function') window.markAwaitingTopupSync();
        if (typeof syncUserDataWithApi === 'function') syncUserDataWithApi(window.currentAccountId, { refresh: true });
      } else {
        const msg = String(res.message || _wTr('خطا در ثبت رسید', 'Failed to submit receipt'));
        if (res.error === 'duplicate_receipt' || (msg.includes('تکراری') && !msg.includes('خودکار')) || msg.includes('قبلاً ثبت')) {
          if (msg.includes('پیگیری')) {
            if (submittedTextHash) _cardTopupGuardState.knownDuplicateHashes.add(submittedTextHash);
          } else {
            if (submittedImgHash) _cardTopupGuardState.knownDuplicateHashes.add(submittedImgHash);
            if (submittedFileKey) _cardTopupGuardState.knownDuplicateHashes.add(submittedFileKey);
          }
        } else if (msg.includes('خودکار')) {
          _cardTopupGuardState.recentPaidAutoAmounts.add(amt);
        } else {
          _cardTopupGuardState.serverRejectedKey = `${amt}|${submittedImgHash || ''}|${submittedTextHash || ''}`;
          _cardTopupGuardState.serverRejectedMsg = `⚠️ ${msg}`;
        }
        showToast(`❌ ${msg}`);
      }
    } catch (e) {
      showToast(_wTr('❌ خطا در ارسال درخواست.', '❌ Request failed.'));
    } finally {
      window.updateCardTopupSubmitState();
    }
  });

  document.getElementById('submitStarsTopupBtn')?.addEventListener('click', async () => {
    const amt = getTopupAmountToman();
    if (!validateTopupAmount(amt)) return;
    const btn = document.getElementById('submitStarsTopupBtn');
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = `<span class="inline-flex items-center gap-1.5">${uiIcon('recycle', 'w-3.5 h-3.5 inline-block shrink-0 animate-spin')}<span>${_wTr('در حال ایجاد فاکتور استارز...', 'Creating Stars invoice...')}</span></span>`;
    }
    try {
      const res = await window.api.createStarsInvoice(amt);
      if (res && res.ok && res.invoice_link) {
        if (window.Telegram?.WebApp?.openInvoice) {
          window.Telegram.WebApp.openInvoice(res.invoice_link, async (status) => {
            if (status === 'paid') {
              _saveLastTopupMethod('stars');
              showToast(_wTr('🎉 پرداخت استارز با موفقیت تایید شد و کیف پول شارژ گردید!', '🎉 Stars payment confirmed and wallet credited!'));
              closeModal('topupModal');
              window.beginPendingTopupPoll?.(60000);
              await _handleTopupPaymentConfirmed();
              setTimeout(() => {
                if (typeof syncUserDataWithApi === 'function') syncUserDataWithApi(window.currentAccountId, { refresh: true });
              }, 1500);
            } else if (status === 'cancelled') {
              showToast(_wTr('پرداخت استارز لغو شد.', 'Stars payment cancelled.'));
            } else if (status === 'failed') {
              showToast(_wTr('❌ پرداخت استارز انجام نشد.', '❌ Stars payment failed.'));
            }
          });
        } else {
          window.openExternalUrl ? window.openExternalUrl(res.invoice_link) : window.open(res.invoice_link, '_blank', 'noopener,noreferrer');
        }
      } else {
        showToast(`❌ ${res?.error || res?.message || _wTr('خطا در ایجاد فاکتور استارز', 'Error creating Stars invoice')}`);
      }
    } catch (e) {
      showToast(
        _wTr('❌ اینترنت ناپایدار است؛ فاکتور استارز ساخته نشد.', '❌ Unstable connection; could not create Stars invoice.'),
        'error',
        6000,
        { actionLabel: _wTr('تلاش مجدد', 'Retry'), onRetry: () => document.getElementById('submitStarsTopupBtn')?.click() }
      );
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = `<span>⭐</span> ${_wTr('پرداخت با استارز تلگرام', 'Pay with Telegram Stars')}`;
      }
    }
  });

  document.getElementById('generateTonInvoiceBtn')?.addEventListener('click', async () => {
    const amt = getTopupAmountToman();
    if (!validateTopupAmount(amt)) return;
    const genBtn = document.getElementById('generateTonInvoiceBtn');
    genBtn.disabled = true;
    genBtn.innerText = _wTr('ایجاد فاکتور...', 'Creating invoice...');
    try {
      const res = await window.api.createCryptoInvoice(amt);
      if (res.ok && res.invoice) {
        _cancelPendingTonConnectFlow();
        currentTopupInvoice = res.invoice;
        const durationSec = res.invoice.remaining_seconds || (res.invoice.expires_minutes ? res.invoice.expires_minutes * 60 : 3600);
        saveActiveCryptoInvoice(res.invoice, durationSec);
        document.getElementById('cryptoInvoiceInitial')?.classList.add('hidden');
        document.getElementById('cryptoInvoiceDetails')?.classList.remove('hidden');
        document.getElementById('cryptoAmountTon').innerText = `${res.invoice.amount_ton} TON`;
        document.getElementById('cryptoPayAddress').innerText = res.invoice.pay_address;
        document.getElementById('cryptoComment').innerText = res.invoice.comment;
        _renderChainQrPreview('ton', res.invoice.deep_link || res.invoice.universal_link || res.invoice.pay_address);
        const targetLink = res.invoice.universal_link || res.invoice.deep_link || '#';
        const tonBtn = document.getElementById('cryptoTonkeeperLink');
        if (tonBtn) tonBtn.href = targetLink;
        startCryptoCountdownTimer(durationSec);
        updateTopupMutexUI();
        _startCryptoModalAutoSync();
      } else {
        showToast(`❌ ${res.message || _wTr('خطا در ایجاد فاکتور کریپتو', 'Error creating TON invoice')}`);
      }
    } catch (e) {
      showToast(
        _wTr('❌ اینترنت ناپایدار است؛ فاکتور TON ساخته نشد.', '❌ Unstable connection; could not create TON invoice.'),
        'error',
        6000,
        { actionLabel: _wTr('تلاش مجدد', 'Retry'), onRetry: () => document.getElementById('generateTonInvoiceBtn')?.click() }
      );
    } finally {
      genBtn.disabled = false;
      genBtn.innerText = _wTr('💎 ایجاد فاکتور پرداخت TON', '💎 Create TON Payment Invoice');
    }
  });

  document.getElementById('cryptoTonkeeperLink')?.addEventListener('click', (e) => {
    e.preventDefault();
    const targetLink = currentTopupInvoice?.universal_link || currentTopupInvoice?.deep_link;
    _openWalletUniversalUrl(targetLink);
  });

  document.getElementById('copyTonAmountBtn')?.addEventListener('click', () => {
    if (currentTopupInvoice?.amount_ton) {
      copyToClipboard(String(currentTopupInvoice.amount_ton), _wTr('📋 مقدار TON کپی شد.', '📋 TON amount copied.'));
    }
  });

  document.getElementById('copyTonAddressBtn')?.addEventListener('click', () => {
    if (currentTopupInvoice?.pay_address) {
      copyToClipboard(currentTopupInvoice.pay_address, _wTr('📋 آدرس ولت TON کپی شد.', '📋 TON wallet address copied.'));
    }
  });

  document.getElementById('copyTonCommentBtn')?.addEventListener('click', () => {
    if (currentTopupInvoice?.comment) {
      copyToClipboard(currentTopupInvoice.comment, _wTr('📋 کامنت (Memo) کپی شد.', '📋 Comment (Memo) copied.'));
    }
  });

  document.getElementById('cryptoCancelInvoiceBtn')?.addEventListener('click', async () => {
    const invId = currentTopupInvoice?.id;
    if (invId && window.api?.cancelCryptoInvoice) {
      try {
        await window.api.cancelCryptoInvoice(invId);
      } catch (err) {
        console.warn('cancelCryptoInvoice error:', err);
      }
    }
    clearActiveCryptoInvoice();
    showToast(_wTr('فاکتور قبلی لغو شد. می‌توانید فاکتور جدید صادر فرمایید.', 'Previous invoice cancelled. You can create a new one.'));
  });

  document.getElementById('cryptoCheckStatusBtn')?.addEventListener('click', async () => {
    if (!currentTopupInvoice?.id) return;
    const chkBtn = document.getElementById('cryptoCheckStatusBtn');
    chkBtn.disabled = true;
    chkBtn.innerHTML = `<svg class="w-4 h-4 shrink-0 animate-spin" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg><span>${_wTr('در حال بررسی...', 'Checking...')}</span>`;
    try {
      const res = await window.api.checkCryptoInvoice(currentTopupInvoice.id);
      if (res.ok && res.paid) {
        _saveLastTopupMethod('crypto');
        showToast(_wTr('🎉 پرداخت تایید شد و کیف پول شارژ گردید!', '🎉 Payment confirmed and wallet credited!'));
        clearActiveCryptoInvoice();
        closeModal('topupModal');
        await _handleTopupPaymentConfirmed();
      } else {
        showToast(res.message || _wTr('تراکنش هنوز تایید نشده است.', 'Transaction not confirmed yet.'));
      }
    } catch (e) {
      showToast(
        _wTr('❌ اینترنت ناپایدار است؛ استعلام انجام نشد.', '❌ Unstable connection; status check failed.'),
        'error',
        6000,
        { actionLabel: _wTr('تلاش مجدد', 'Retry'), onRetry: () => document.getElementById('cryptoCheckStatusBtn')?.click() }
      );
    } finally {
      chkBtn.disabled = false;
      chkBtn.innerHTML = `<svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg><span data-i18n="check_status_btn">${escapeHtml(_wTr('بررسی وضعیت', 'Check Status'))}</span>`;
    }
  });

  document.getElementById('tonConnectPayBtn')?.addEventListener('click', () => {
    payTonWithTonConnect(document.getElementById('tonConnectPayBtn'));
  });
  document.getElementById('tonConnectRetryBtn')?.addEventListener('click', () => {
    payTonWithTonConnect(document.getElementById('tonConnectPayBtn'));
  });
  document.getElementById('tonConnectDeepLinkFallbackBtn')?.addEventListener('click', () => {
    if (currentTopupInvoice) _openTonDeepLinkFallback(currentTopupInvoice);
  });
  document.getElementById('tonConnectDirectOpenBtn')?.addEventListener('click', (e) => {
    if (!_tonConnectLastUrl) return;
    e.preventDefault();
    _openWalletUniversalUrl(_tonConnectLastUrl);
  });
  document.getElementById('tonConnectCopyUrlBtn')?.addEventListener('click', () => {
    if (!_tonConnectLastUrl) return;
    const copyBtn = document.getElementById('tonConnectCopyUrlBtn');
    if (typeof copyToClipboard === 'function') {
      copyToClipboard(_tonConnectLastUrl, _wTr('📋 لینک اتصال TonConnect کپی شد.', '📋 TonConnect link copied.'));
    }
    if (copyBtn && typeof window.flashCopyIconFeedback === 'function') {
      window.flashCopyIconFeedback(copyBtn);
    }
  });

  Object.values(_STANDARD_CHAIN_GATEWAYS).forEach((cfg) => {
    const st = _standardChainState[cfg.code];
    _bindTxHashSmartInput(
      document.getElementById(`${cfg.slug}TxIdInput`),
      document.getElementById(`${cfg.slug}TxIdValidationHint`),
      cfg.code
    );
    document.getElementById(cfg.generateBtnId)?.addEventListener('click', async () => {
      const amt = getTopupAmountToman();
      if (!validateTopupAmount(amt)) return;
      const btn = document.getElementById(cfg.generateBtnId);
      btn.disabled = true;
      btn.innerText = _wTr(cfg.creatingFa, cfg.creatingEn);
      try {
        const res = await cfg.createApi(amt);
        if (res.ok && res.invoice) {
          st.invoice = res.invoice;
          const durSec = res.invoice.remaining_seconds || (res.invoice.expires_minutes ? res.invoice.expires_minutes * 60 : 3600);
          _saveStandardChainInvoice(cfg.code, res.invoice, durSec);
          _applyStandardChainInvoiceToUi(cfg, res.invoice, durSec);
          _startCryptoModalAutoSync();
        } else {
          showToast(`❌ ${res.message || _wTr('خطا در ایجاد فاکتور', 'Error creating invoice')}`);
        }
      } catch (e) {
        showToast(_wTr('❌ خطا در برقراری ارتباط با سرور.', '❌ Server connection error.'));
      } finally {
        btn.disabled = false;
        btn.innerHTML = `<span>${cfg.emoji}</span> ${_wTr(cfg.createLabelFa, cfg.createLabelEn)}`;
      }
    });

    const handleCopyAddr = () => {
      const addr = document.getElementById(`${cfg.slug}PayAddress`)?.innerText?.trim();
      if (addr && addr !== '--') {
        copyToClipboard(addr, _wTr(cfg.copyAddrFa, cfg.copyAddrEn));
        hapticFeedback('success');
      }
    };
    document.getElementById(cfg.copyAddrBtnId)?.addEventListener('click', handleCopyAddr);
    document.getElementById(`${cfg.slug}PayAddress`)?.addEventListener('click', handleCopyAddr);

    document.getElementById(cfg.copyAmtBtnId)?.addEventListener('click', () => {
      const amt = st.invoice?.[cfg.amountField];
      if (amt) {
        copyToClipboard(String(amt), _wTr(`📋 مقدار ${cfg.code} کپی شد.`, `📋 ${cfg.code} amount copied.`));
        hapticFeedback('success');
      }
    });

    document.getElementById(cfg.cancelBtnId)?.addEventListener('click', async () => {
      if (st.invoice?.id && window.api?.cancelCryptoInvoice) {
        try { await window.api.cancelCryptoInvoice(st.invoice.id); } catch (e) {}
      }
      _clearStandardChainInvoice(cfg.code);
      updateTopupMutexUI();
      showToast(_wTr(cfg.cancelledFa, cfg.cancelledEn));
    });

    document.getElementById(cfg.submitBtnId)?.addEventListener('click', () => {
      _runChainTxVerifyFlow({
        code: cfg.code,
        slug: cfg.slug,
        btnEl: document.getElementById(cfg.submitBtnId),
        invoiceId: st.invoice?.id,
        needInvoiceFa: cfg.needInvoiceFa,
        needInvoiceEn: cfg.needInvoiceEn,
        needTxFa: cfg.needTxFa,
        needTxEn: cfg.needTxEn,
        verifyOkFa: cfg.verifyOkFa,
        verifyOkEn: cfg.verifyOkEn,
        verifyErrFa: cfg.verifyErrFa,
        verifyErrEn: cfg.verifyErrEn,
        verifyApi: cfg.verifyApi,
        requireExplicitPaid: false,
        onPaidClear: () => _clearStandardChainInvoice(cfg.code),
      });
    });
  });

  document.getElementById('openMetaMaskBtn')?.addEventListener('click', () => {
    _payWithEvmMetaMask({
      chainIdHex: '0x89',
      chainIdDec: 137,
      chainName: 'Polygon Mainnet',
      currencySymbol: 'POL',
      rpcUrl: 'https://polygon-rpc.com/',
      explorerUrl: 'https://polygonscan.com/',
      invoice: _standardChainState.POL.invoice,
      amountField: 'amount_pol',
      inputEl: document.getElementById('polTxIdInput'),
      submitBtnEl: document.getElementById('submitPolTxIdBtn'),
    });
  });

  restoreActiveCryptoInvoice();
  restoreActiveTrxInvoice();
  restoreActivePolInvoice();
  Object.keys(_EXTRA_CHAIN_CONFIGS).forEach(restoreActiveExtraChainInvoice);
  if (window.storeSettings) {
    loadTopupInfo({ refresh: false }).catch(() => {});
  }
  loadWalletPayLinks(false).catch(() => {});
}

let _cachedWalletPayLinks = [];
let _walletPayLinksInFlight = null;

function _formatPayLinkRemain(expiresAt) {
  if (!expiresAt) return '';
  const ms = Date.parse(expiresAt) - Date.now();
  if (Number.isNaN(ms) || ms <= 0) return _wTr('منقضی', 'Expired');
  const mins = Math.ceil(ms / 60000);
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return _wIsEn()
    ? `${h}h ${m}m left`
    : `${h} ساعت و ${m} دقیقه`;
}

let _walletPayLinksExpanded = false;

function toggleWalletPayLinksExpand() {
  _walletPayLinksExpanded = !_walletPayLinksExpanded;
  renderWalletPayLinks();
}
window.toggleWalletPayLinksExpand = toggleWalletPayLinksExpand;

function renderWalletPayLinks(links = _cachedWalletPayLinks) {
  const card = document.getElementById('walletPayLinksCard');
  const listEl = document.getElementById('walletPayLinksList');
  if (!card || !listEl) return;
  const rows = Array.isArray(links) ? links : [];
  if (rows.length === 0) {
    card.classList.add('hidden');
    listEl.innerHTML = '';
    return;
  }
  card.classList.remove('hidden');
  const PAY_LINKS_COLLAPSE_LIMIT = 4;
  const activeCount = rows.filter(r => {
    const s = String(r?.status || '').toLowerCase();
    return s === 'pending' || s === 'processing';
  }).length;
  const initialCount = Math.max(PAY_LINKS_COLLAPSE_LIMIT, activeCount);
  const hasOverflow = rows.length > initialCount;
  const visibleRows = (!hasOverflow || _walletPayLinksExpanded) ? rows : rows.slice(0, initialCount);

  const cardsHtml = visibleRows.map((link) => {
    const st = String(link.status || 'pending').toLowerCase();
    const badgeMap = {
      pending: { cls: 'badge-warn', txt: _wTr('در انتظار پرداخت', 'Pending') },
      processing: { cls: 'badge-info', txt: _wTr('در حال پردازش', 'Processing') },
      paid: { cls: 'badge-success', txt: _wTr('پرداخت‌شده', 'Paid') },
      expired: { cls: 'badge-neutral', txt: _wTr('منقضی‌شده', 'Expired') },
      cancelled: { cls: 'badge-danger', txt: _wTr('لغوشده', 'Cancelled') },
    };
    const b = badgeMap[st] || { cls: 'badge-neutral', txt: escapeHtml(st) };
    const isPending = st === 'pending';
    const dispMoney = typeof window.formatDisplayMoneyParts === 'function'
      ? window.formatDisplayMoneyParts(link.amount || 0)
      : { valueText: Number(link.amount || 0).toLocaleString('en-US'), unit: _wTr('تومان', 'Toman') };
    const isEnLink = _wIsEn();
    const planHtml = typeof window.formatPlanTitle === 'function'
      ? window.formatPlanTitle(link.service_name || '', { iconPosition: 'left' })
      : escapeHtml(link.service_name || '--');
    const remainTxt = isPending ? _formatPayLinkRemain(link.expires_at) : '';
    let subMeta = '';
    if (isPending) {
      subMeta = `${_wTr('مهلت:', 'Expires:')} ${remainTxt}`;
    } else if (st === 'paid') {
      const pName = String(link.payer_name || '').trim();
      const pUname = String(link.payer_username || '').trim().replace(/^@+/, '');
      const payerDisp = pName && pUname && pName !== `@${pUname}`
        ? `${pName} (@${pUname})`
        : (pName || (pUname ? `@${pUname}` : (link.payer_telegram_id ? `#${link.payer_telegram_id}` : '')));
      const parts = [];
      if (payerDisp) parts.push(`${_wTr('پرداخت‌کننده:', 'Paid by:')} ${payerDisp}`);
      if (link.order_id) parts.push(`${_wTr('سفارش:', 'Order:')} #${link.order_id}`);
      subMeta = parts.join(' · ');
    }

    const dotClsMap = {
      pending: 'bg-amber-400 animate-pulse',
      processing: 'bg-sky-400 animate-pulse',
      paid: 'bg-emerald-500',
      expired: 'bg-slate-400',
      cancelled: 'bg-rose-500',
    };
    const dotCls = dotClsMap[st] || 'bg-slate-400';

    const badgeEl = `<span class="badge ${b.cls} text-[10px] shrink-0 inline-flex items-center gap-1"><span class="w-1.5 h-1.5 rounded-full ${dotCls} shrink-0" aria-hidden="true"></span><span>${escapeHtml(b.txt)}</span></span>`;
    const amountEl = `<span class="inline-flex items-center gap-1 text-[11px] font-sans shrink-0" dir="${isEnLink ? 'ltr' : 'rtl'}"><span dir="ltr" class="num-bidi font-bold t-main">${escapeHtml(dispMoney.valueText)}</span><span class="t-muted text-[10px]">${escapeHtml(dispMoney.unit)}</span></span>`;
    const planEl = `<b class="t-main font-bold text-xs inline-flex items-center ${isEnLink ? 'justify-start' : 'justify-end'} gap-1 min-w-0 truncate">${planHtml}</b>`;

    return `
      <div class="card-inset rounded-xl p-2.5 border border-card-border space-y-1.5 text-xs">
        <div class="flex items-center justify-between gap-2">
          ${isEnLink ? `${planEl}${amountEl}${badgeEl}` : `${badgeEl}${amountEl}${planEl}`}
        </div>
        ${subMeta ? `<div class="text-[10.5px] t-muted leading-relaxed">${escapeHtml(subMeta)}</div>` : ''}
        ${isPending ? `
          <div class="flex items-center justify-start gap-1.5 pt-1">
            ${link.share_url ? `
              <button type="button" data-act="copyWalletPayLink" data-arg="${escapeHtml(link.code)}" class="btn btn-secondary px-2.5 py-1 rounded-lg text-[10.5px] font-bold inline-flex items-center gap-1">
                <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3 h-3 shrink-0" width="12" height="12" alt="" />
                <span>${_wTr('کپی لینک', 'Copy')}</span>
              </button>
              <button type="button" data-act="shareWalletPayLink" data-arg="${escapeHtml(link.code)}" class="btn btn-primary px-2.5 py-1 rounded-lg text-[10.5px] font-bold inline-flex items-center gap-1">
                <img src="/static/img/icons/share.svg?v=fl2" class="ui-icon-img w-3 h-3 shrink-0" width="12" height="12" alt="" />
                <span>${_wTr('ارسال', 'Share')}</span>
              </button>
            ` : ''}
            <button type="button" data-act="cancelWalletPayLink" data-arg="${escapeHtml(link.code)}" class="btn btn-secondary t-danger px-2.5 py-1 rounded-lg text-[10.5px] font-bold">
              ${_wTr('لغو', 'Cancel')}
            </button>
          </div>
        ` : ''}
      </div>
    `;
  }).join('');
  const toggleBtnHtml = hasOverflow ? `
    <button type="button" data-act="toggleWalletPayLinksExpand" class="btn btn-secondary w-full py-2 rounded-xl text-[11px] font-bold flex items-center justify-center gap-1.5">
      <span>${_walletPayLinksExpanded ? _wTr('نمایش کمتر', 'Show Less') : _wTr(`مشاهده همه (${rows.length})`, `Show All (${rows.length})`)}</span>
    </button>
  ` : '';
  listEl.innerHTML = cardsHtml + toggleBtnHtml;
}

async function loadWalletPayLinks(force = false) {
  if (!window.api?.getPayLinks) return;
  if (_walletPayLinksInFlight && !force) return _walletPayLinksInFlight;
  const run = (async () => {
    try {
      const res = await window.api.getPayLinks();
      if (res?.ok && Array.isArray(res.links)) {
        _cachedWalletPayLinks = res.links;
        renderWalletPayLinks(_cachedWalletPayLinks);
      }
    } catch (_) {}
    finally {
      _walletPayLinksInFlight = null;
    }
  })();
  _walletPayLinksInFlight = run;
  return run;
}

window.loadWalletPayLinks = loadWalletPayLinks;
window.renderWalletPayLinks = renderWalletPayLinks;

window.copyWalletPayLink = function (code) {
  const link = _cachedWalletPayLinks.find((l) => String(l.code) === String(code));
  if (!link?.share_url) return;
  window.copyToClipboard?.(link.share_url, _wTr('✅ لینک پرداخت کپی شد.', '✅ Payment link copied.'));
};

window.shareWalletPayLink = function (code) {
  const link = _cachedWalletPayLinks.find((l) => String(l.code) === String(code));
  if (!link?.share_url) return;
  const planName = typeof window.formatPlanTitle === 'function'
    ? window.formatPlanTitle(link.service_name || '', { plainText: true, raw: true })
    : String(link.service_name || '');
  const txt = _wTr(
    `لطفاً این سرویس (${planName}) به مبلغ ${Number(link.amount || 0).toLocaleString('en-US')} تومان را برایم پرداخت کن:`,
    `Please pay for my plan (${planName}) - ${Number(link.amount || 0).toLocaleString('en-US')} Toman:`
  );
  const tgShare = `https://t.me/share/url?url=${encodeURIComponent(link.share_url)}&text=${encodeURIComponent(txt)}`;
  if (window.Telegram?.WebApp?.openTelegramLink) {
    try { window.Telegram.WebApp.openTelegramLink(tgShare); }
    catch (_) { window.open(tgShare, '_blank', 'noopener,noreferrer'); }
  } else {
    window.open(tgShare, '_blank', 'noopener,noreferrer');
  }
};

window.cancelWalletPayLink = async function (code) {
  if (!code || !window.api?.cancelPayLink) return;
  try {
    const res = await window.api.cancelPayLink(code);
    if (res?.ok) {
      window.hapticFeedback?.('success');
      showToast(res.message || _wTr('لینک پرداخت لغو شد.', 'Payment link cancelled.'), 'success');
      await loadWalletPayLinks(true);
    } else {
      showToast(res?.message || _wTr('خطا در لغو لینک.', 'Could not cancel link.'), 'warning');
    }
  } catch (_) {
    showToast(_wTr('خطا در ارتباط با سرور.', 'Server error.'), 'error');
  }
};

window.renderWalletTransactions = renderWalletTransactions;
window.openTopupModal = openTopupModal;
window.closeTopupModal = function () {
  if (typeof closeModal === 'function') closeModal('topupModal');
};
window.unlockTopupPhoneVerificationUI = function () {
  _cardTopupGuardState.phoneLocked = false;
  if (window.storeSettings && typeof window.storeSettings === 'object') {
    window.storeSettings.is_phone_verified = true;
  }
  const cardPhoneWarning = document.getElementById('cardPhoneVerificationWarning');
  const cardDetailsBox = document.getElementById('topupCardDetailsBox');
  const cardUploadBtn = document.getElementById('uploadCardReceiptImageBtn');
  if (cardPhoneWarning) cardPhoneWarning.classList.add('hidden');
  if (cardDetailsBox) cardDetailsBox.classList.remove('hidden');
  if (cardUploadBtn) {
    cardUploadBtn.disabled = false;
    cardUploadBtn.classList.remove('opacity-40', 'cursor-not-allowed');
  }
  if (typeof window.updateCardTopupSubmitState === 'function') {
    window.updateCardTopupSubmitState();
  }
};
window.refreshTopupModalState = async function (options = { refresh: true }) {
  await loadTopupInfo(options);
  if (window.storeSettings?.card_auto_enabled && typeof checkActiveCardAutoInvoice === 'function') {
    await checkActiveCardAutoInvoice();
  }
  if (typeof window.updateCardTopupSubmitState === 'function') {
    window.updateCardTopupSubmitState();
  }
};
let _happyHourTimerHandle = null;
function _formatHhTimer(sec) {
  const s = Math.max(0, Math.floor(Number(sec || 0)));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

window.syncWalletHappyHourBanners = function () {
  const wb = window.lastUserData?.wallet_bonus;
  const targets = [
    ['walletHappyHourBanner', 'walletHappyHourTitle', 'walletHappyHourDesc', 'walletHappyHourTimer'],
    ['topupHappyHourBanner', 'topupHappyHourTitle', 'topupHappyHourDesc', 'topupHappyHourTimer'],
  ];
  const active = Boolean(wb && wb.active && Number(wb.percent || 0) > 0);
  if (!active) {
    targets.forEach(([bId]) => {
      const b = document.getElementById(bId);
      if (b) { b.classList.add('hidden'); b.hidden = true; }
    });
    if (_happyHourTimerHandle) { clearInterval(_happyHourTimerHandle); _happyHourTimerHandle = null; }
    return;
  }

  const pct = Number(wb.percent || 0);
  const minAmt = Number(wb.min_amount || 0);
  const minTxt = minAmt > 0
    ? _wTr(`برای شارژهای بالای ${minAmt.toLocaleString('en-US')} تومان`, `for top-ups of ${minAmt.toLocaleString('en-US')}+ Toman`)
    : _wTr('برای همه شارژهای کیف پول', 'on all wallet top-ups');
  const pctHtml = `<span dir="ltr" class="inline-block font-sans">+${pct}%</span>`;
  const titleTxt = _wTr(`ساعت طلایی: ${pctHtml} هدیه شارژ!`, `Happy Hour: ${pctHtml} Bonus!`);

  const updateTick = () => {
    const endsMs = wb.ends_at ? Date.parse(wb.ends_at) : 0;
    const remSec = endsMs > 0 ? Math.max(0, Math.floor((endsMs - Date.now()) / 1000)) : Number(wb.seconds_left || 0);
    if (endsMs > 0 && remSec <= 0) {
      targets.forEach(([bId]) => {
        const b = document.getElementById(bId);
        if (b) { b.classList.add('hidden'); b.hidden = true; }
      });
      if (_happyHourTimerHandle) { clearInterval(_happyHourTimerHandle); _happyHourTimerHandle = null; }
      return;
    }
    const timerTxt = (endsMs > 0 || Number(wb.seconds_left || 0) > 0) ? _formatHhTimer(remSec) : 'LIVE';
    targets.forEach(([, , , tId]) => {
      const t = document.getElementById(tId);
      if (t) t.innerText = timerTxt;
    });
  };

  targets.forEach(([bId, tiId, dId]) => {
    const b = document.getElementById(bId);
    const ti = document.getElementById(tiId);
    const d = document.getElementById(dId);
    if (!b) return;
    if (ti) ti.innerHTML = titleTxt;
    if (d) d.innerText = minTxt;
    b.hidden = false;
    b.classList.remove('hidden');
  });
  updateTick();
  if (_happyHourTimerHandle) clearInterval(_happyHourTimerHandle);
  if (wb.ends_at) {
    _happyHourTimerHandle = setInterval(updateTick, 1000);
  }
};

window.toggleTopupGatewayWarning = function () {
  const detailsEl = document.getElementById('topupGatewayWarnDetails');
  const btn = document.getElementById('topupGatewayWarnToggleBtn');
  const labelEl = document.getElementById('topupGatewayWarnToggleText');
  if (!detailsEl) return;
  const willOpen = detailsEl.classList.contains('hidden');
  detailsEl.classList.toggle('hidden', !willOpen);
  if (btn) btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
  if (labelEl) {
    labelEl.textContent = willOpen
      ? _wTr('بستن ▴', 'Hide ▴')
      : _wTr('جزئیات ▾', 'Details ▾');
  }
  window.hapticFeedback?.('light');
};

window.setupWalletListeners = setupWalletListeners;
