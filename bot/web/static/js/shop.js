/**
 * RemnaStore Pro - Shop Plans & Checkout Logic
 * Native TMA checkout modal without browser confirm alerts.
 */

window.activeCoupon = null;
let currentPendingPlan = null;

function _shopIsEn() {
  return typeof window !== 'undefined' && (Boolean(window.isAppEn?.()) || window.getAppLanguage?.() === 'en');
}
function _shopTr(fa, en) {
  return (typeof window !== 'undefined' && typeof window.trText === 'function')
    ? window.trText(fa, en)
    : (_shopIsEn() ? en : fa);
}

function setupCouponInput() {
  const applyCouponBtn = document.getElementById('applyCouponBtn');
  const couponInput = document.getElementById('couponInput');
  if (!applyCouponBtn || !couponInput) return;

  const resetCouponState = (showFeedback = true) => {
    window.activeCoupon = null;
    couponInput.value = '';
    couponInput.disabled = false;
    applyCouponBtn.disabled = false;
    applyCouponBtn.innerHTML = `<span class="inline-flex items-center gap-1">${_shopIcon('zap', 'w-3.5 h-3.5 shrink-0 inline-block brightness-0 invert')}<span>${_shopTr('اعمال', 'Apply')}</span></span>`;
    applyCouponBtn.className = 'btn btn-primary text-xs font-semibold px-4 py-2 rounded-lg shadow shrink-0';
    if (showFeedback) {
      showToast(_shopTr('ℹ️ کد تخفیف حذف گردید.', 'ℹ️ Coupon removed.'));
      hapticFeedback('selection');
    }
    if (window.lastUserData) {
      renderShopPlans(window.lastUserData);
      renderWonCoupons(window.lastUserData);
    }
  };

  applyCouponBtn.addEventListener('click', async () => {
    // If coupon is already applied, button acts as remove
    if (window.activeCoupon) {
      resetCouponState(true);
      return;
    }

    const code = couponInput.value.trim().toUpperCase();
    if (!code) {
      showToast(_shopTr('⚠️ لطفاً کد تخفیف را وارد فرمایید.', '⚠️ Please enter a promo code.'));
      return;
    }
    applyCouponBtn.disabled = true;
    applyCouponBtn.innerText = _shopTr('بررسی...', 'Checking...');

    try {
      const res = await window.api.validateCoupon(code);
      if (res.ok && res.data) {
        window.activeCoupon = res.data;
        let discMsg = '';
        if (res.data.discount_percent > 0) discMsg = `${toEnglishDigits(res.data.discount_percent)}%`;
        else if (res.data.discount_amount > 0) discMsg = fmtMoney(res.data.discount_amount);
        showToast(_shopTr(`🎉 کد تخفیف اعمال شد!\n(${discMsg} تخفیف)`, `🎉 Promo code applied!\n(${discMsg} OFF)`));
        hapticFeedback('success');
        if (typeof window.playSubtleSound === 'function') {
          window.playSubtleSound('slash');
        }
        applyCouponBtn.innerHTML = `<span class="inline-flex items-center gap-1">${_shopIcon('close', 'w-3.5 h-3.5 shrink-0 inline-block brightness-0 invert')}<span>${_shopTr('حذف', 'Remove')}</span></span>`;
        applyCouponBtn.className = 'bg-rose-600 hover:bg-rose-500 text-white h-10 py-0 text-xs font-semibold px-4 rounded-lg transition active:scale-95 shadow shrink-0 inline-flex items-center justify-center';
        couponInput.disabled = true;
        if (window.lastUserData) {
          renderShopPlans(window.lastUserData);
          renderWonCoupons(window.lastUserData);
        }
      } else {
        window.activeCoupon = null;
        showToast(`❌ ${res.message || _shopTr('کد تخفیف نامعتبر است.', 'Invalid promo code.')}`);
        hapticFeedback('error');
        applyCouponBtn.innerHTML = `<span class="inline-flex items-center gap-1">${_shopIcon('zap', 'w-3.5 h-3.5 shrink-0 inline-block brightness-0 invert')}<span>${_shopTr('اعمال', 'Apply')}</span></span>`;
        applyCouponBtn.className = 'btn btn-primary h-10 py-0 text-xs font-semibold px-4 rounded-lg shadow shrink-0 inline-flex items-center justify-center';
        couponInput.disabled = false;
        if (window.lastUserData) renderShopPlans(window.lastUserData);
      }
    } catch (err) {
      showToast(_shopTr('❌ خطا در بررسی کد تخفیف.', '❌ Error validating promo code.'));
      applyCouponBtn.innerHTML = `<span class="inline-flex items-center gap-1">${_shopIcon('zap', 'w-3.5 h-3.5 shrink-0 inline-block brightness-0 invert')}<span>${_shopTr('اعمال', 'Apply')}</span></span>`;
      applyCouponBtn.className = 'btn btn-primary text-xs font-semibold px-4 py-2 rounded-lg shadow shrink-0';
      couponInput.disabled = false;
    } finally {
      applyCouponBtn.disabled = false;
    }
  });

  window.applyCouponCodeDirectly = (code) => {
    if (window.activeCoupon) resetCouponState(false);
    couponInput.value = code;
    applyCouponBtn.click();
  };
}

function renderWonCoupons(data) {
  const container = document.getElementById('userCouponsContainer');
  const list = document.getElementById('userCouponsList');
  if (!container || !list) return;

  const now = Date.now();
  const isValidCoupon = (c) => {
    if (!c || !c.code) return false;
    if (c.is_expired) return false;
    if (!c.expires_at) return false;
    const exp = new Date(c.expires_at).getTime();
    if (isNaN(exp) || exp <= now) return false;
    return true;
  };

  let coupons = (data?.won_coupons || []).filter(isValidCoupon);
  const currentUserId = window.Telegram?.WebApp?.initDataUnsafe?.user?.id || window.lastUserData?.user?.id;
  const storageKey = currentUserId ? `user_won_coupons_${currentUserId}` : null;

  // Purge legacy unscoped storage key to prevent cross-user leakage on shared devices
  try {
    if (localStorage.getItem('user_won_coupons')) {
      localStorage.removeItem('user_won_coupons');
    }
  } catch(e) {}

  if (coupons.length === 0 && storageKey) {
    try {
      const local = JSON.parse(localStorage.getItem(storageKey) || '[]');
      if (Array.isArray(local)) {
        const validLocal = local.filter(isValidCoupon);
        localStorage.setItem(storageKey, JSON.stringify(validLocal));
        coupons = validLocal;
      }
    } catch(e) {}
  }

  if (!coupons || coupons.length === 0) {
    container.classList.add('hidden');
    list.innerHTML = '';
    return;
  }

  container.classList.remove('hidden');

  const activeCode = (window.activeCoupon?.code || '').toUpperCase();
  const isEn = _shopIsEn();
  list.innerHTML = coupons.map(c => {
    const isApplied = Boolean(activeCode && c.code && activeCode === String(c.code).toUpperCase());
    const btnInner = isApplied
      ? `<span class="inline-flex items-center gap-1" dir="${isEn ? 'ltr' : 'rtl'}"><img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" /><span>${_shopTr('فعال شد', 'Applied')}</span></span>`
      : `<span class="inline-flex items-center gap-1" dir="${isEn ? 'ltr' : 'rtl'}"><img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" /><span>${_shopTr('استفاده', 'Apply')}</span></span>`;
    const btnClass = isApplied
      ? 'won-coupon-apply-btn bg-emerald-600 text-white font-semibold px-3 py-1.5 rounded-lg text-xs transition active:scale-95 shrink-0 shadow-sm'
      : 'won-coupon-apply-btn btn btn-primary text-xs font-semibold px-3 py-1.5 rounded-lg shadow shrink-0';
    return `
      <div class="won-coupon-card flex-1 min-w-[140px] flex items-center justify-between gap-2 p-2.5 rounded-xl card-inset border border-slate-200 dark:border-slate-800 transition shadow-none" dir="ltr">
        <div class="text-left">
          <div class="flex items-center gap-1.5">
            ${_shopIcon('ticket', 'w-3.5 h-3.5 shrink-0 text-amber-500')}
            <span class="font-bold font-sans tracking-wider t-main text-xs select-all">${escapeHtml(c.code)}</span>
          </div>
          <span class="text-[11px] t-success font-sans block mt-0.5">${_shopTr('تخفیف', 'Discount')} <span class="font-sans font-bold inline-block">${toEnglishDigits(c.discount_percent || 10)}%</span></span>
        </div>
        <button type="button" class="${btnClass}" data-code="${escapeHtml(c.code)}">
          ${btnInner}
        </button>
      </div>
    `;
  }).join('');

  list.querySelectorAll('.won-coupon-apply-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const code = btn.getAttribute('data-code');
      if (code && typeof window.applyCouponCodeDirectly === 'function') {
        window.applyCouponCodeDirectly(code);
      }
    });
  });
}
// Note: formatPlanTitle is centralized in utils.js (SSOT)

let currentShopCategory = 'full';
let currentShopFullTypeFilter = 'all';
let cachedPlansData = null;

function _getFullPlanTier(p) {
  const badgeKey = String(p?.badge || '').toLowerCase().trim();
  const planText = `${p?.name || ''} ${p?.description || ''}`.toLowerCase();
  if (badgeKey === 'iran' || (!badgeKey && planText.includes('سرور ایران'))) return 'iran';
  if (badgeKey === 'tunnel' || (!badgeKey && (planText.includes('تانل') || planText.includes('tunnel')))) return 'tunnel';
  return 'normal';
}

function setShopFullTypeFilter(filterKey) {
  const valid = new Set(['all', 'normal', 'tunnel', 'iran']);
  currentShopFullTypeFilter = valid.has(filterKey) ? filterKey : 'all';
  if (cachedPlansData) {
    renderFilteredShopPlans();
  }
  if (typeof hapticFeedback === 'function') hapticFeedback('selection');
}
window.setShopFullTypeFilter = setShopFullTypeFilter;

function _renderShopFullSubFilterBar(fullPlans) {
  const barEl = document.getElementById('shopFullSubFilterBar');
  if (!barEl) return;
  if (currentShopCategory !== 'full' || !Array.isArray(fullPlans) || fullPlans.length === 0) {
    barEl.classList.add('hidden');
    barEl.innerHTML = '';
    return;
  }

  const counts = { all: fullPlans.length, normal: 0, tunnel: 0, iran: 0 };
  fullPlans.forEach((p) => { counts[_getFullPlanTier(p)] += 1; });

  const irFlag = typeof renderFlagHtml === 'function'
    ? renderFlagHtml('IR', 'w-3.5 h-2.5 inline-block rounded-[2px] object-cover shrink-0')
    : '';
  const chips = [
    { key: 'all', label: _shopTr('همه', 'All'), iconHtml: _shopIcon('layers', 'w-3 h-3 shrink-0'), count: counts.all },
    { key: 'normal', label: _shopTr('عادی', 'Standard'), iconHtml: _shopIcon('globe', 'w-3 h-3 shrink-0'), count: counts.normal },
    { key: 'tunnel', label: _shopTr('تانل', 'Tunnel'), iconHtml: _shopIcon('route', 'w-3 h-3 shrink-0'), count: counts.tunnel },
    { key: 'iran', label: _shopTr('ایران', 'Iran'), iconHtml: irFlag, count: counts.iran },
  ];

  barEl.innerHTML = chips.map((ch) => {
    const active = currentShopFullTypeFilter === ch.key;
    return `
      <button type="button" data-act="setShopFullTypeFilter" data-arg="${ch.key}" aria-pressed="${active ? 'true' : 'false'}" class="preset-chip ${active ? 'is-active' : ''} inline-flex items-center gap-1 whitespace-nowrap shrink-0">
        ${ch.iconHtml}
        <span>${escapeHtml(ch.label)}</span>
        <span class="font-sans text-[10px] opacity-80" dir="ltr">(${ch.count})</span>
      </button>
    `;
  }).join('');
  barEl.classList.remove('hidden');
}

function switchShopCategory(cat, shouldRender = true) {
  if (cat) {
    if (shouldRender) window._shopCategoryManuallyChanged = true;
    currentShopCategory = cat;
  }
  const baseClass = 'flex-1 basis-0 min-w-0 py-1.5 px-1 sm:px-2 rounded-lg transition flex flex-col sm:flex-row items-center justify-center gap-0.5 sm:gap-1 whitespace-nowrap text-[10px] sm:text-xs';
  const activeClass = `${baseClass} font-bold tab-pill-active`;
  const inactiveClass = `${baseClass} font-medium t-muted hover:t-main`;
  ['full', 'traffic', 'time', 'custom'].forEach(c => {
    const btn = document.getElementById(`shopCategoryBtn-${c}`);
    if (btn) {
      btn.className = (c === currentShopCategory) ? activeClass : inactiveClass;
    }
  });

  const noticeEl = document.getElementById('shopSmartNotice');
  if (noticeEl) {
    if (currentShopCategory !== 'full') {
      noticeEl.classList.add('hidden');
    } else if (noticeEl.dataset.shouldShow === 'true') {
      noticeEl.classList.remove('hidden');
    }
  }

  // Tunnel Stability Banner permanently hidden per UX simplification
  const tunnelBanner = document.getElementById('shopTunnelStabilityBanner');
  if (tunnelBanner) {
    tunnelBanner.classList.add('hidden');
  }

  const customContainer = document.getElementById('customPlanBuilderContainer');
  const shopContainer = document.getElementById('shopPlansContainer');
  const fullFilterBar = document.getElementById('shopFullSubFilterBar');
  const couponSection = document.getElementById('shopCouponSection');

  if (currentShopCategory === 'custom') {
    if (customContainer) customContainer.classList.remove('hidden');
    if (shopContainer) shopContainer.classList.add('hidden');
    if (fullFilterBar) fullFilterBar.classList.add('hidden');
    if (couponSection) couponSection.classList.add('hidden');
    const customSettings = cachedPlansData?.custom_plan_settings || window.storeSettings?.custom_plan_settings || {};
    const disabledNotice = document.getElementById('customPlanDisabledNotice');
    const unauthorizedNotice = document.getElementById('customPlanUnauthorizedNotice');
    const builderContent = document.getElementById('customPlanBuilderContent');
    if (customSettings.enabled === false) {
      if (disabledNotice) { disabledNotice.hidden = false; disabledNotice.classList.remove('hidden'); }
      if (unauthorizedNotice) { unauthorizedNotice.hidden = true; unauthorizedNotice.classList.add('hidden'); }
      if (builderContent) builderContent.classList.add('hidden');
    } else if (customSettings.squad_authorized === false) {
      if (disabledNotice) { disabledNotice.hidden = true; disabledNotice.classList.add('hidden'); }
      if (unauthorizedNotice) { unauthorizedNotice.hidden = false; unauthorizedNotice.classList.remove('hidden'); }
      if (builderContent) builderContent.classList.add('hidden');
    } else {
      if (disabledNotice) { disabledNotice.hidden = true; disabledNotice.classList.add('hidden'); }
      if (unauthorizedNotice) { unauthorizedNotice.hidden = true; unauthorizedNotice.classList.add('hidden'); }
      if (builderContent) builderContent.classList.remove('hidden');
      initCustomPlanBuilder();
    }
    return;
  } else {
    if (customContainer) customContainer.classList.add('hidden');
    if (shopContainer) shopContainer.classList.remove('hidden');
  }

  if (shouldRender && cachedPlansData) {
    renderFilteredShopPlans();
  }
}
window.switchShopCategory = switchShopCategory;

let _customPlanBuilderInitialized = false;
let _calcDebounce = null;

function initCustomPlanBuilder() {
  const gbSlider = document.getElementById('customPlanGbSlider');
  const daysSlider = document.getElementById('customPlanDaysSlider');
  const hwidSlider = document.getElementById('customPlanHwidSlider');
  if (!gbSlider || !daysSlider) return;

  const sliderDir = _shopIsEn() ? 'ltr' : 'rtl';
  gbSlider.dir = sliderDir;
  daysSlider.dir = sliderDir;
  if (hwidSlider) hwidSlider.dir = sliderDir;

  const settings = cachedPlansData?.custom_plan_settings || window.storeSettings?.custom_plan_settings || {};
  if (settings.min_gb) {
    gbSlider.min = settings.min_gb;
  }
  if (settings.max_gb) {
    gbSlider.max = settings.max_gb;
  }
  if (settings.min_days) {
    daysSlider.min = settings.min_days;
  }
  if (settings.max_days) {
    daysSlider.max = settings.max_days;
  }

  if (!_customPlanBuilderInitialized) {
    _customPlanBuilderInitialized = true;
    ['input', 'change'].forEach(evt => {
      gbSlider.addEventListener(evt, () => updateCustomPlanCalculation());
      daysSlider.addEventListener(evt, () => updateCustomPlanCalculation());
      if (hwidSlider) hwidSlider.addEventListener(evt, () => updateCustomPlanCalculation());
    });
  }

  updateCustomPlanCalculation();
}

function _syncRangeProgress(slider) {
  if (!slider) return;
  const min = Number(slider.min || 0);
  const max = Number(slider.max || 100);
  const val = Number(slider.value || min);
  const pct = max > min ? Math.max(0, Math.min(100, ((val - min) / (max - min)) * 100)) : 0;
  slider.style.setProperty('--range-pct', `${pct.toFixed(2)}%`);
}

function _syncCustomPlanPresets(gb, days, hwid) {
  const sliderMap = {
    gb: { slider: document.getElementById('customPlanGbSlider'), val: gb },
    days: { slider: document.getElementById('customPlanDaysSlider'), val: days },
    hwid: { slider: document.getElementById('customPlanHwidSlider'), val: hwid },
  };
  document.querySelectorAll('.custom-plan-preset[data-preset-kind][data-preset-val]').forEach((btn) => {
    const kind = btn.getAttribute('data-preset-kind');
    const pVal = Number(btn.getAttribute('data-preset-val'));
    const entry = sliderMap[kind];
    if (!entry || !entry.slider) return;
    const min = Number(entry.slider.min || 0);
    const max = Number(entry.slider.max || 999999);
    const outOfRange = pVal < min || pVal > max;
    btn.classList.toggle('hidden', outOfRange);
    btn.classList.toggle('is-active', !outOfRange && entry.val === pVal);
    btn.setAttribute('aria-pressed', !outOfRange && entry.val === pVal ? 'true' : 'false');
  });

  document.querySelectorAll('.custom-plan-bundle-preset[data-bundle-preset]').forEach((btn) => {
    const parts = String(btn.getAttribute('data-bundle-preset') || '').split('-').map(Number);
    const [bGb, bDays, bHwid] = parts;
    const gbOk = sliderMap.gb.slider ? (bGb >= Number(sliderMap.gb.slider.min || 0) && bGb <= Number(sliderMap.gb.slider.max || 999999)) : true;
    const daysOk = sliderMap.days.slider ? (bDays >= Number(sliderMap.days.slider.min || 0) && bDays <= Number(sliderMap.days.slider.max || 999999)) : true;
    const hwidOk = sliderMap.hwid.slider ? (bHwid >= Number(sliderMap.hwid.slider.min || 1) && bHwid <= Number(sliderMap.hwid.slider.max || 99)) : true;
    const outOfRange = !(gbOk && daysOk && hwidOk);
    const isAct = !outOfRange && gb === bGb && days === bDays && hwid === bHwid;
    btn.classList.toggle('hidden', outOfRange);
    btn.classList.toggle('is-active', isAct);
    btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
  });
}

function applyCustomPlanPreset(kind, val) {
  const idMap = {
    gb: 'customPlanGbSlider',
    days: 'customPlanDaysSlider',
    hwid: 'customPlanHwidSlider',
  };
  const slider = document.getElementById(idMap[kind]);
  if (!slider) return;
  const min = Number(slider.min || 0);
  const max = Number(slider.max || 999999);
  const clamped = Math.max(min, Math.min(max, Number(val || min)));
  slider.value = String(clamped);
  window.hapticFeedback?.('selection');
  updateCustomPlanCalculation();
}
window.applyCustomPlanPreset = applyCustomPlanPreset;

function applyCustomPlanBundlePreset(gbVal, daysVal, hwidVal) {
  const clamp = (slider, v) => {
    if (!slider) return;
    const min = Number(slider.min || 0);
    const max = Number(slider.max || 999999);
    slider.value = String(Math.max(min, Math.min(max, Number(v || min))));
  };
  clamp(document.getElementById('customPlanGbSlider'), gbVal);
  clamp(document.getElementById('customPlanDaysSlider'), daysVal);
  clamp(document.getElementById('customPlanHwidSlider'), hwidVal);
  window.hapticFeedback?.('selection');
  updateCustomPlanCalculation();
}
window.applyCustomPlanBundlePreset = applyCustomPlanBundlePreset;

function _shopMoneyParts(tomanAmount, sign = '') {
  if (typeof window.formatDisplayMoneyParts === 'function') {
    return window.formatDisplayMoneyParts(tomanAmount, { sign });
  }
  const fallbackUnit = _shopTr('تومان', 'Toman');
  const valStr = `${sign}${Number(tomanAmount || 0).toLocaleString('en-US')}`;
  return { valueText: valStr, unit: fallbackUnit, fullText: `${valStr} ${fallbackUnit}` };
}

function _shopIcon(name, cls = 'w-3.5 h-3.5 shrink-0') {
  return typeof uiIcon === 'function' ? uiIcon(name, cls) : '';
}

function _shopMoneyInlineHtml(tomanAmount, sign = '', valueClass = 'font-sans font-bold num-bidi') {
  const disp = _shopMoneyParts(tomanAmount, sign);
  const isEn = _shopIsEn();
  return `<span class="inline-flex items-center gap-1" dir="${isEn ? 'ltr' : 'rtl'}"><span dir="ltr" class="${valueClass}">${escapeHtml(disp.valueText)}</span><span>${escapeHtml(disp.unit)}</span></span>`;
}

function _renderConfirmPurchaseBtnHtml(label) {
  return `<span class="inline-flex items-center justify-center gap-1.5">${_shopIcon('check', 'w-4 h-4 shrink-0')}<span>${escapeHtml(label)}</span></span>`;
}

const SHOP_GUIDANCE_TONES = {
  amber: {
    cardBorder: 'border-amber-500/45',
    heroBox: 'w-9 h-9 rounded-xl bg-amber-500/15 border border-amber-500/35 text-amber-500 dark:text-amber-300 flex items-center justify-center shrink-0 shadow-xs',
    badge: 'px-2 py-0.5 rounded-full text-[10.5px] font-bold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/35 inline-flex items-center gap-1 w-fit leading-none',
    btn: 'w-full btn font-bold py-2.5 rounded-xl transition shadow active:scale-[0.98] flex items-center justify-center gap-1.5 bg-gradient-to-l from-amber-500 to-orange-500 hover:from-amber-400 hover:to-orange-400 text-slate-950',
  },
  sky: {
    cardBorder: 'border-sky-500/45',
    heroBox: 'w-9 h-9 rounded-xl bg-sky-500/15 border border-sky-500/35 text-sky-500 dark:text-sky-300 flex items-center justify-center shrink-0 shadow-xs',
    badge: 'px-2 py-0.5 rounded-full text-[10.5px] font-bold bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/35 inline-flex items-center gap-1 w-fit leading-none',
    btn: 'w-full btn font-bold py-2.5 rounded-xl transition shadow active:scale-[0.98] flex items-center justify-center gap-1.5 bg-gradient-to-l from-sky-600 to-blue-600 hover:from-sky-500 hover:to-blue-500 text-white',
  },
  emerald: {
    cardBorder: 'border-emerald-500/45',
    heroBox: 'w-9 h-9 rounded-xl bg-emerald-500/15 border border-emerald-500/35 text-emerald-500 dark:text-emerald-300 flex items-center justify-center shrink-0 shadow-xs',
    badge: 'px-2 py-0.5 rounded-full text-[10.5px] font-bold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/35 inline-flex items-center gap-1 w-fit leading-none',
    btn: 'w-full btn font-bold py-2.5 rounded-xl transition shadow active:scale-[0.98] flex items-center justify-center gap-1.5 bg-gradient-to-l from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white',
  },
  rose: {
    cardBorder: 'border-rose-500/45',
    heroBox: 'w-9 h-9 rounded-xl bg-rose-500/15 border border-rose-500/35 text-rose-500 dark:text-rose-300 flex items-center justify-center shrink-0 shadow-xs',
    badge: 'px-2 py-0.5 rounded-full text-[10.5px] font-bold bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/35 inline-flex items-center gap-1 w-fit leading-none',
    btn: 'w-full btn btn-primary text-white font-bold py-2.5 rounded-xl transition shadow active:scale-[0.98] flex items-center justify-center gap-1.5',
  },
  cyan: {
    cardBorder: 'border-cyan-500/40',
    heroBox: 'w-9 h-9 rounded-xl bg-cyan-500/15 border border-cyan-500/35 text-cyan-500 dark:text-cyan-300 flex items-center justify-center shrink-0 shadow-xs',
    badge: 'px-2 py-0.5 rounded-full text-[10.5px] font-bold bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/35 inline-flex items-center gap-1 w-fit leading-none',
    btn: 'w-full btn btn-primary text-white font-bold py-2.5 rounded-xl transition shadow active:scale-[0.98] flex items-center justify-center gap-1.5',
  },
};

const GUIDANCE_ITEM_ICON_TONES = {
  amber: 'w-6 h-6 rounded-lg bg-amber-500/15 border border-amber-500/30 text-amber-500 dark:text-amber-300 flex items-center justify-center shrink-0',
  sky: 'w-6 h-6 rounded-lg bg-sky-500/15 border border-sky-500/30 text-sky-500 dark:text-sky-300 flex items-center justify-center shrink-0',
  emerald: 'w-6 h-6 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-500 dark:text-emerald-300 flex items-center justify-center shrink-0',
  cyan: 'w-6 h-6 rounded-lg bg-cyan-500/15 border border-cyan-500/30 text-cyan-500 dark:text-cyan-300 flex items-center justify-center shrink-0',
  rose: 'w-6 h-6 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-500 dark:text-rose-300 flex items-center justify-center shrink-0',
};

function _buildGuidanceCardContent({ leadHtml = '', leadIcon = '', leadTone = 'cyan', items = [], noteHtml = '' }) {
  const rowsHtml = items.map(item => `
    <div class="card-inset px-2.5 py-2 rounded-xl border border-card-border flex items-start gap-2.5">
      <div class="${GUIDANCE_ITEM_ICON_TONES[item.tone] || GUIDANCE_ITEM_ICON_TONES.cyan}">
        ${_shopIcon(item.icon || 'lightbulb', 'w-3.5 h-3.5 shrink-0')}
      </div>
      <div class="flex-1 min-w-0 text-[11.5px] leading-relaxed t-main text-start">${item.textHtml}</div>
    </div>
  `).join('');

  const leadBlock = leadHtml
    ? (leadIcon
      ? `<div class="card-inset p-3 rounded-xl border border-card-border flex items-start gap-2.5">
          <div class="${GUIDANCE_ITEM_ICON_TONES[leadTone] || GUIDANCE_ITEM_ICON_TONES.cyan}">
            ${_shopIcon(leadIcon, 'w-3.5 h-3.5 shrink-0')}
          </div>
          <div class="flex-1 min-w-0 text-[11.5px] leading-relaxed t-main text-start">${leadHtml}</div>
        </div>`
      : `<div class="card-inset p-3 rounded-xl border border-card-border text-[11.5px] leading-relaxed t-main text-justify">${leadHtml}</div>`)
    : '';

  return `
    <div class="space-y-2.5">
      ${leadBlock}
      ${rowsHtml ? `<div class="space-y-1.5">${rowsHtml}</div>` : ''}
      ${noteHtml ? `<div class="card-inset px-2.5 py-2 rounded-xl border border-card-border flex items-start gap-2 text-[11px] t-muted leading-relaxed">${_shopIcon('lightbulb', 'w-3.5 h-3.5 shrink-0 mt-0.5 text-cyan-500')}<span class="flex-1 text-start">${noteHtml}</span></div>` : ''}
    </div>
  `;
}

async function updateCustomPlanCalculation() {
  const gbSlider = document.getElementById('customPlanGbSlider');
  const daysSlider = document.getElementById('customPlanDaysSlider');
  const hwidSlider = document.getElementById('customPlanHwidSlider');
  if (!gbSlider || !daysSlider) return;

  const gb = Number(gbSlider.value || 30);
  const days = Number(daysSlider.value || 30);
  const hwid = Number(hwidSlider?.value || 2);

  _syncRangeProgress(gbSlider);
  _syncRangeProgress(daysSlider);
  _syncRangeProgress(hwidSlider);
  _syncCustomPlanPresets(gb, days, hwid);

  const valGbEl = document.getElementById('customPlanGbVal');
  const valDaysEl = document.getElementById('customPlanDaysVal');
  const valHwidEl = document.getElementById('customPlanHwidVal');
  if (valGbEl) valGbEl.innerText = gb;
  if (valDaysEl) valDaysEl.innerText = days;
  if (valHwidEl) valHwidEl.innerText = hwid;

  // Instantaneous 60fps client-side calculation
  const settings = cachedPlansData?.custom_plan_settings || window.storeSettings?.custom_plan_settings || {};
  const pricePerGb = Number(settings.price_per_gb || 0);
  const pricePerDay = Number(settings.price_per_day || 0);
  const baseFixed = Number(settings.base_price || 0);
  const isConfigured = Boolean(pricePerGb > 0 || pricePerDay > 0 || baseFixed > 0);
  const loyalty = cachedPlansData?.loyalty || window.lastUserData?.loyalty || {};
  const loyaltyPct = Number(loyalty.discount_percent || 0);
  const flashSale = cachedPlansData?.flash_sale || window.lastUserData?.flash_sale;
  const flashMinGb = Number(flashSale?.min_gb || 0);
  const flashPct = (flashSale?.active && gb >= flashMinGb) ? Number(flashSale.discount_percent || 0) : 0;

  const baseEl = document.getElementById('customPlanBasePriceDisplay');
  const discRow = document.getElementById('customPlanDiscountRow');
  const discEl = document.getElementById('customPlanDiscountDisplay');
  const finalEl = document.getElementById('customPlanFinalPrice');
  const pill = document.getElementById('customPlanLoyaltyDiscountPill');
  const pctEl = document.getElementById('customPlanLoyaltyPct');
  const submitBtn = document.getElementById('submitCustomPlanBtn');

  const perGbHintEl = document.getElementById('customPlanPerGbHint');
  const nextTierHintEl = document.getElementById('customPlanNextTierHint');

  function _resolveVolumeTierInfo(targetGb, cfg) {
    let rawTiers = null;
    try {
      if (cfg?.volume_tiers_json) rawTiers = JSON.parse(cfg.volume_tiers_json);
      else if (Array.isArray(cfg?.volume_tiers)) rawTiers = cfg.volume_tiers;
    } catch (_) {}
    const tiers = (Array.isArray(rawTiers) && rawTiers.length > 0)
      ? rawTiers.map(t => ({
          minGb: Number(t.min_gb || 0),
          maxGb: Number(t.max_gb || 999999),
          pct: Math.max(0, Math.min(100, Number(t.discount_percent || 0))),
        })).sort((a, b) => a.minGb - b.minGb)
      : [
          { minGb: 51, maxGb: 100, pct: 10 },
          { minGb: 101, maxGb: 200, pct: 20 },
          { minGb: 201, maxGb: 999999, pct: 30 },
        ];
    let curPct = 0;
    let upcoming = null;
    for (const t of tiers) {
      if (targetGb >= t.minGb && targetGb <= t.maxGb) curPct = t.pct;
      if (!upcoming && t.minGb > targetGb && t.pct > curPct) upcoming = t;
    }
    return {
      volPct: curPct,
      nextTierMinGb: upcoming ? upcoming.minGb : 0,
      nextTierPct: upcoming ? upcoming.pct : 0,
    };
  }

  if (isConfigured) {
    const { volPct, nextTierMinGb, nextTierPct } = _resolveVolumeTierInfo(gb, settings);

    const extraDevicePercent = Math.max(0, Number(settings.extra_device_percent ?? 15) || 0);
    const extraUserPct = Math.max(0, hwid - 1) * extraDevicePercent;
    const rawTraffic = gb * pricePerGb;
    const rawSubtotal = rawTraffic + (days * pricePerDay) + baseFixed;
    const discountedTraffic = Math.floor(rawTraffic * (100 - volPct) / 100);
    const discountedSubtotal = discountedTraffic + (days * pricePerDay) + baseFixed;
    const localVolDiscAmt = Math.max(0, rawTraffic - discountedTraffic);
    const localHwidCost = Math.floor(discountedSubtotal * extraUserPct / 100);
    const localBase = discountedSubtotal + localHwidCost;
    const loyaltyAmt = Math.floor((localBase * loyaltyPct) / 100);
    const afterLoy = Math.max(0, localBase - loyaltyAmt);
    const flashAmt = flashPct > 0 ? Math.floor((afterLoy * flashPct) / 100) : 0;
    const localDisc = Math.min(localBase, loyaltyAmt + flashAmt);
    const localFinal = Math.max(0, localBase - localDisc);

    const baseDisp = _shopMoneyParts(rawSubtotal);
    const moneyUnit = baseDisp.unit;
    if (baseEl) baseEl.innerHTML = `<span dir="ltr" class="font-sans num-bidi">${baseDisp.valueText}</span> ${moneyUnit}`;

    const hwidRow = document.getElementById('customPlanHwidCostRow');
    const hwidCostDisplay = document.getElementById('customPlanHwidCostDisplay');
    const hwidCountDisplay = document.getElementById('customPlanHwidCountDisplay');
    if (hwid > 1 && localHwidCost > 0) {
      if (hwidRow) hwidRow.classList.remove('hidden');
      if (hwidCountDisplay) hwidCountDisplay.innerText = hwid;
      const hwidDisp = _shopMoneyParts(localHwidCost, '+');
      if (hwidCostDisplay) hwidCostDisplay.innerHTML = `<span dir="ltr" class="font-sans num-bidi">${hwidDisp.valueText}</span> ${hwidDisp.unit}`;
    } else {
      if (hwidRow) hwidRow.classList.add('hidden');
    }

    const volRow = document.getElementById('customPlanVolumeDiscountRow');
    const volEl = document.getElementById('customPlanVolumeDiscountDisplay');
    const volTierPct = document.getElementById('customPlanVolumeTierPct');
    const volBadge = document.getElementById('customPlanVolumeBadge');
    const volPctVal = document.getElementById('customPlanVolumePct');

    if (volPct > 0) {
      if (volRow) volRow.classList.remove('hidden');
      if (volTierPct) volTierPct.innerText = volPct;
      const volDisp = _shopMoneyParts(localVolDiscAmt, '-');
      if (volEl) volEl.innerHTML = `<span dir="ltr" class="font-sans num-bidi">${volDisp.valueText}</span> ${volDisp.unit}`;
      if (volBadge) volBadge.classList.remove('hidden');
      if (volPctVal) volPctVal.innerText = volPct;
    } else {
      if (volRow) volRow.classList.add('hidden');
      if (volBadge) volBadge.classList.add('hidden');
    }

    if (localDisc > 0) {
      if (discRow) discRow.classList.remove('hidden');
      const discPctEl = document.getElementById('customPlanDiscountPct');
      if (discPctEl) discPctEl.innerText = loyaltyPct;
      if (discPctEl && flashPct > 0) {
        discPctEl.innerText = loyaltyPct > 0 ? `${loyaltyPct}+${flashPct}` : flashPct;
      }
      const discDisp = _shopMoneyParts(localDisc, '-');
      if (discEl) discEl.innerHTML = `<span dir="ltr" class="font-sans num-bidi">${discDisp.valueText}</span> ${discDisp.unit}`;
    } else {
      if (discRow) discRow.classList.add('hidden');
    }
    const finalDisp = _shopMoneyParts(localFinal);
    if (finalEl) {
      finalEl.innerText = finalDisp.valueText;
      finalEl.dataset.tomanPrice = String(Math.round(localFinal));
    }
    const finalUnitEl = document.getElementById('customPlanFinalUnit');
    if (finalUnitEl) finalUnitEl.innerText = finalDisp.unit;
    if (loyaltyPct > 0) {
      if (pill) pill.classList.remove('hidden');
      if (pctEl) pctEl.innerText = loyaltyPct;
    } else {
      if (pill) pill.classList.add('hidden');
    }
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.classList.remove('opacity-50', 'cursor-not-allowed');
      submitBtn.innerText = _shopIsEn()
        ? `Buy Custom Plan (${finalDisp.fullText})`
        : `خرید بسته دلخواه (${finalDisp.fullText})`;
    }
    if (perGbHintEl) {
      const perGbVal = Math.round(localFinal / Math.max(1, gb));
      const perGbDisp = _shopMoneyParts(perGbVal);
      perGbHintEl.innerHTML = _shopIsEn()
        ? `<span>Effective cost per GB:</span><span class="font-sans font-bold t-main num-bidi" dir="ltr">${perGbDisp.fullText} / GB</span>`
        : `<span>قیمت تمام‌شده هر گیگ:</span><span class="font-sans font-bold t-main"><bdi dir="ltr" class="num-bidi">${perGbDisp.valueText}</bdi> ${perGbDisp.unit}</span>`;
      perGbHintEl.classList.remove('hidden');
    }
    if (nextTierHintEl) {
      if (nextTierMinGb > gb && nextTierPct > volPct) {
        const needGb = nextTierMinGb - gb;
        const needTraffic = typeof fmtTraffic === 'function' ? fmtTraffic(needGb, { html: false }) : `${toEnglishDigits(needGb)}`;
        const lightIc = _shopIcon('lightbulb', 'w-3.5 h-3.5 shrink-0 inline-block align-middle');
        nextTierHintEl.innerHTML = _shopIsEn()
          ? `${lightIc} Add <b class="num-bidi font-sans" dir="ltr">${escapeHtml(needTraffic)}</b> more to unlock <b class="num-bidi font-sans" dir="ltr">${toEnglishDigits(nextTierPct)}%</b> volume discount!`
          : `${lightIc} با افزودن <b class="num-bidi font-sans" dir="ltr">${toEnglishDigits(needGb)}</b> گیگ دیگر، شامل پله <b class="num-bidi font-sans" dir="ltr">${toEnglishDigits(nextTierPct)}%</b> تخفیف حجمی می‌شوید!`;
        nextTierHintEl.classList.remove('hidden');
      } else {
        nextTierHintEl.classList.add('hidden');
      }
    }
  } else {
    if (perGbHintEl) perGbHintEl.classList.add('hidden');
    if (nextTierHintEl) nextTierHintEl.classList.add('hidden');
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.classList.add('opacity-50', 'cursor-not-allowed');
      submitBtn.innerText = _shopTr('تعرفه بسته دلخواه هنوز تعریف نشده است', 'Custom plan pricing is not configured yet');
    }
  }

  // Debounced server confirmation
  if (_calcDebounce) clearTimeout(_calcDebounce);
  _calcDebounce = setTimeout(async () => {
    try {
      const res = await window.api.calculateCustomPlan(gb, days, hwid);
      if (res && res.ok && res.data) {
        const d = res.data;
        const srvRawBase = Number(d.base_subtotal != null ? (d.base_subtotal + (d.volume_discount_amount || 0)) : (d.raw_base_price || d.base_price));
        const srvBaseDisp = _shopMoneyParts(srvRawBase);
        if (baseEl) baseEl.innerHTML = `<span dir="ltr" class="font-sans num-bidi">${srvBaseDisp.valueText}</span> ${srvBaseDisp.unit}`;

        const hwidRow = document.getElementById('customPlanHwidCostRow');
        const hwidCostDisplay = document.getElementById('customPlanHwidCostDisplay');
        const hwidCountDisplay = document.getElementById('customPlanHwidCountDisplay');
        const hwidCost = Number(d.hwid_cost || 0);
        if (d.hwid_limit > 1 && hwidCost > 0) {
          if (hwidRow) hwidRow.classList.remove('hidden');
          if (hwidCountDisplay) hwidCountDisplay.innerText = d.hwid_limit;
          const srvHwidDisp = _shopMoneyParts(hwidCost, '+');
          if (hwidCostDisplay) hwidCostDisplay.innerHTML = `<span dir="ltr" class="font-sans num-bidi">${srvHwidDisp.valueText}</span> ${srvHwidDisp.unit}`;
        } else {
          if (hwidRow) hwidRow.classList.add('hidden');
        }

        const volRow = document.getElementById('customPlanVolumeDiscountRow');
        const volEl = document.getElementById('customPlanVolumeDiscountDisplay');
        const volTierPct = document.getElementById('customPlanVolumeTierPct');
        const volBadge = document.getElementById('customPlanVolumeBadge');
        const volPctVal = document.getElementById('customPlanVolumePct');

        if (d.volume_discount_percent > 0) {
          if (volRow) volRow.classList.remove('hidden');
          if (volTierPct) volTierPct.innerText = d.volume_discount_percent;
          const srvVolDisp = _shopMoneyParts(d.volume_discount_amount, '-');
          if (volEl) volEl.innerHTML = `<span dir="ltr" class="font-sans num-bidi">${srvVolDisp.valueText}</span> ${srvVolDisp.unit}`;
          if (volBadge) volBadge.classList.remove('hidden');
          if (volPctVal) volPctVal.innerText = d.volume_discount_percent;
        } else {
          if (volRow) volRow.classList.add('hidden');
          if (volBadge) volBadge.classList.add('hidden');
        }

        if (d.loyalty_discount_amount > 0) {
          if (discRow) discRow.classList.remove('hidden');
          const srvDiscDisp = _shopMoneyParts(d.loyalty_discount_amount, '-');
          if (discEl) discEl.innerHTML = `<span dir="ltr" class="font-sans num-bidi">${srvDiscDisp.valueText}</span> ${srvDiscDisp.unit} <span dir="ltr" class="font-sans font-bold num-bidi">(${d.loyalty_discount_percent}%)</span>`;
        } else {
          if (discRow) discRow.classList.add('hidden');
        }
        const srvFinalDisp = _shopMoneyParts(d.final_price);
        if (finalEl) {
          finalEl.innerText = srvFinalDisp.valueText;
          finalEl.dataset.tomanPrice = String(Math.round(Number(d.final_price || 0)));
        }
        const finalUnitEl = document.getElementById('customPlanFinalUnit');
        if (finalUnitEl) finalUnitEl.innerText = srvFinalDisp.unit;
        if (d.loyalty_discount_percent > 0) {
          if (pill) pill.classList.remove('hidden');
          if (pctEl) pctEl.innerText = d.loyalty_discount_percent;
        } else {
          if (pill) pill.classList.add('hidden');
        }

        const isPricingValid = Boolean(d.is_configured !== false && d.final_price > 0);
        if (submitBtn) {
          submitBtn.disabled = !isPricingValid;
          submitBtn.classList.toggle('opacity-50', !isPricingValid);
          submitBtn.classList.toggle('cursor-not-allowed', !isPricingValid);
          if (!isPricingValid) {
            submitBtn.innerText = _shopTr('تعرفه بسته دلخواه هنوز تعریف نشده است', 'Custom plan pricing is not configured yet');
          } else {
            submitBtn.innerText = _shopIsEn()
              ? `Buy Custom Plan (${srvFinalDisp.fullText})`
              : `خرید بسته دلخواه (${srvFinalDisp.fullText})`;
          }
        }
      }
    } catch (e) {
      console.warn('Error calculating custom plan:', e);
    }
  }, 120);
}
window.updateCustomPlanCalculation = updateCustomPlanCalculation;

function purchaseCustomPlan() {
  const gb = Number(document.getElementById('customPlanGbSlider')?.value || 30);
  const days = Number(document.getElementById('customPlanDaysSlider')?.value || 30);
  const hwid = Number(document.getElementById('customPlanHwidSlider')?.value || 2);
  const finalPriceEl = document.getElementById('customPlanFinalPrice');
  const datasetPrice = Number(finalPriceEl?.dataset?.tomanPrice || 0);
  const finalPriceText = finalPriceEl ? finalPriceEl.innerText.replace(/[^0-9]/g, '') : '';
  const finalPrice = datasetPrice > 0 ? datasetPrice : (Number(finalPriceText) || 0);

  const customPlanObj = {
    id: 'custom',
    isCustom: true,
    name: _shopTr('بسته دلخواه', 'Custom Plan'),
    price: finalPrice,
    traffic: gb,
    days: days,
    hwid_limit: hwid,
    badge: 'custom',
    gb: gb,
  };

  openCheckoutConfirmModal(customPlanObj);
}
window.purchaseCustomPlan = purchaseCustomPlan;

function renderShopPlans(data) {
  cachedPlansData = data;
  renderWonCoupons(data);
  const shopBalAmt = document.getElementById('shopWalletBalanceAmount');
  const shopBalUnit = document.getElementById('shopWalletBalanceUnit');
  if (shopBalAmt && data?.user?.wallet_balance !== undefined) {
    const balDisp = typeof window.formatDisplayMoneyParts === 'function'
      ? window.formatDisplayMoneyParts(data.user.wallet_balance || 0, { floorStars: true })
      : _shopMoneyParts(data.user.wallet_balance || 0);
    shopBalAmt.innerText = balDisp.valueText;
    if (shopBalUnit) shopBalUnit.innerText = balDisp.unit;
  }

  const customSettings = data?.custom_plan_settings || window.storeSettings?.custom_plan_settings;
  const customBtn = document.getElementById('shopCategoryBtn-custom');
  if (customBtn) {
    customBtn.classList.remove('hidden');
  }

  // Smart User Routing & Recommendation Banner
  const sub = window.lastUserData?.active_subscription;
  const hasActiveSub = Boolean(window.lastUserData?.has_active_sub && sub && (sub.status === 'ACTIVE' || !sub.status));
  const daysLeft = Number(sub?.days_left ?? 0);
  const pctRemaining = Number(sub?.percent_remaining ?? 100);

  const noticeEl = document.getElementById('shopSmartNotice');
  if (noticeEl) {
    if (!hasActiveSub) {
      noticeEl.innerHTML = '';
      noticeEl.dataset.shouldShow = 'false';
      noticeEl.classList.add('hidden');
      if (!window._shopCategoryManuallyChanged) currentShopCategory = 'full';
    } else if (daysLeft > 3 && pctRemaining <= 25) {
      noticeEl.className = 'p-2.5 rounded-xl text-[11px] leading-relaxed mb-1 transition flex items-center gap-2 s-accent-soft border';
      const smartZap = _shopIcon('zap', 'w-4 h-4 shrink-0 text-amber-500');
      noticeEl.innerHTML = _shopIsEn()
        ? `${smartZap}<span>You still have <b>${daysLeft} days</b> left on your plan; buying a <b>Data Add-on</b> preserves your remaining days.</span>`
        : `${smartZap}<span>شما هنوز <b>${daysLeft} روز</b> اشتراک فعال دارید؛ خرید <b>بسته افزایش حجم</b> مانع از سوختن روزهای باقیمانده شما می‌شود.</span>`;
      noticeEl.dataset.shouldShow = 'true';
      if (currentShopCategory === 'traffic') noticeEl.classList.remove('hidden');
      else noticeEl.classList.add('hidden');
      if (!window._shopCategoryManuallyChanged) currentShopCategory = 'traffic';
    } else if (daysLeft <= 3) {
      noticeEl.className = 'p-2.5 rounded-xl text-[11px] leading-relaxed mb-1 transition flex items-center gap-2 s-warn-soft border';
      noticeEl.innerHTML = _shopIsEn()
        ? `<span>${uiIcon('clock', 'w-4 h-4 shrink-0 text-amber-500 inline-block align-middle')}</span><span>Only <b>${daysLeft} days</b> remain on your subscription; we recommend <b>buying or renewing a Full Plan</b> to stay connected.</span>`
        : `<span>${uiIcon('clock', 'w-4 h-4 shrink-0 text-amber-500 inline-block align-middle')}</span><span>تنها <b>${daysLeft} روز</b> از اشتراک شما باقیمانده است؛ جهت جلوگیری از قطعی، <b>خرید یا تمدید دوره کامل</b> پیشنهاد می‌شود.</span>`;
      noticeEl.dataset.shouldShow = 'true';
      if (currentShopCategory === 'full') noticeEl.classList.remove('hidden');
      else noticeEl.classList.add('hidden');
      if (!window._shopCategoryManuallyChanged) currentShopCategory = 'full';
    } else {
      noticeEl.dataset.shouldShow = 'false';
      noticeEl.classList.add('hidden');
    }
  }

  let _flashSaleTimer = null;
  function renderFlashSaleBanner(flashSale) {
    const banner = document.getElementById('shopFlashSaleBanner');
    if (_flashSaleTimer) {
      clearInterval(_flashSaleTimer);
      _flashSaleTimer = null;
    }
    if (!banner) return;
    if (!flashSale || !flashSale.active || !flashSale.discount_percent) {
      banner.classList.add('hidden');
      banner.innerHTML = '';
      return;
    }
    const pct = toEnglishDigits(flashSale.discount_percent);
    const title = escapeHtml(flashSale.title || _shopTr('فروش شگفت‌انگیز محدود', 'Limited Flash Sale'));
    const minGb = Number(flashSale.min_gb || 0);
    const minTrafficText = minGb > 0 ? escapeHtml(fmtTraffic(minGb, { html: false })) : '';
    const minNoteHtml = minGb > 0
      ? (_shopIsEn()
          ? ` (<span dir="ltr" class="inline-block bidi-isolate num-bidi">${minTrafficText}</span>+ plans)`
          : ` (بسته‌های <span dir="ltr" class="inline-block bidi-isolate num-bidi">+${minTrafficText}</span>)`)
      : '';
    const endsMs = flashSale.ends_at ? Date.parse(flashSale.ends_at) : null;
    const endDateLabel = (flashSale.ends_at && endsMs && !Number.isNaN(endsMs))
      ? (typeof window.formatLocalizedDate === 'function'
          ? window.formatLocalizedDate(flashSale.ends_at, { withTime: true })
          : String(flashSale.ends_at).slice(0, 16).replace('T', ' '))
      : '';
    const fmtLeft = () => {
      if (!endsMs || Number.isNaN(endsMs)) return '';
      const sec = Math.max(0, Math.floor((endsMs - Date.now()) / 1000));
      if (sec <= 0) {
        banner.classList.add('hidden');
        if (_flashSaleTimer) {
          clearInterval(_flashSaleTimer);
          _flashSaleTimer = null;
        }
        return '00:00:00';
      }
      const h = String(Math.floor(sec / 3600)).padStart(2, '0');
      const m = String(Math.floor((sec % 3600) / 60)).padStart(2, '0');
      const s = String(sec % 60).padStart(2, '0');
      return `${h}:${m}:${s}`;
    };
    const timerTxt = fmtLeft();
    banner.innerHTML = `
      <div class="min-w-0 space-y-0.5">
        <div class="text-xs font-extrabold t-main flex items-center gap-1.5">
          ${_shopIcon('zap', 'w-4 h-4 shrink-0 text-amber-500')}
          <span class="truncate">${title}</span>
          <span class="badge s-danger-soft text-[10px] font-sans num-bidi" dir="ltr">-${pct}%</span>
        </div>
        <div class="text-[10.5px] t-muted">${_shopTr('تخفیف خودکار روی قیمت بسته‌ها اعمال شد', 'Extra discount applied automatically')}${minNoteHtml}</div>
        ${endDateLabel ? `<div class="text-[10px] t-warn font-medium">${_shopTr('پایان فروش:', 'Ends:')} <span dir="ltr" class="inline-block bidi-isolate num-bidi">${escapeHtml(endDateLabel)}</span></div>` : ''}
      </div>
      ${timerTxt ? `<span id="shopFlashCountdownClock" dir="ltr" class="font-sans num-bidi text-xs font-black px-2.5 py-1 rounded-xl bg-amber-500/20 border border-amber-500/40 t-warn shrink-0">${timerTxt}</span>` : ''}
    `;
    banner.classList.remove('hidden');
    if (endsMs && !Number.isNaN(endsMs)) {
      _flashSaleTimer = setInterval(() => {
        const clk = document.getElementById('shopFlashCountdownClock');
        if (!clk) return;
        clk.textContent = fmtLeft();
      }, 1000);
    }
  }
  renderFlashSaleBanner(data?.flash_sale || window.lastUserData?.flash_sale);

  switchShopCategory(currentShopCategory, false);
  renderFilteredShopPlans();
}

function _computePlanEffectivePrice(p) {
  const basePrice = Number(p?.price || 0);
  let discountVal = 0;
  if (window.activeCoupon) {
    if (window.activeCoupon.discount_percent > 0) {
      discountVal = Math.round(basePrice * window.activeCoupon.discount_percent / 100);
    } else if (window.activeCoupon.discount_amount > 0) {
      discountVal = Number(window.activeCoupon.discount_amount || 0);
    }
  }
  return { discountVal, finalPrice: Math.max(0, basePrice - discountVal) };
}

function renderFilteredShopPlans() {
  const shopContainer = document.getElementById('shopPlansContainer');
  const couponSection = document.getElementById('shopCouponSection');
  const allPlans = cachedPlansData?.plans || [];
  if (!shopContainer) return;

  if (allPlans.length === 0) {
    shopContainer.innerHTML = `
      <div class="empty-state">
        <img src="/static/img/icons/package.svg?v=fl2" class="empty-state-icon ui-icon-img" width="40" height="40" alt="" />
        <span class="empty-state-title">${_shopTr('در حال حاضر بسته‌ای برای خرید موجود نیست', 'No plans are currently available')}</span>
        <span class="empty-state-desc">${_shopTr('لطفاً بعداً مراجعه فرمایید یا با پشتیبانی در ارتباط باشید.', 'Please check back later or contact support.')}</span>
      </div>
    `;
    if (couponSection) couponSection.classList.add('hidden');
    return;
  }

  if (couponSection) couponSection.classList.remove('hidden');

  const categoryPlans = allPlans.filter(p => {
    const b = (p.badge || '').toLowerCase();
    const isTraffic = (b === 'traffic' || (Number(p.duration_days) === 0 && Number(p.traffic_gb) > 0)) && b !== 'time';
    const isTime = !isTraffic && (b === 'time' || (Number(p.traffic_gb) === 0 && Number(p.duration_days) > 0 && b !== 'traffic'));
    if (currentShopCategory === 'traffic') return isTraffic;
    if (currentShopCategory === 'time') return isTime;
    return !isTraffic && !isTime; // 'full'
  });

  if (currentShopCategory === 'full') {
    _renderShopFullSubFilterBar(categoryPlans);
  } else {
    _renderShopFullSubFilterBar([]);
  }

  const plans = (currentShopCategory === 'full' && currentShopFullTypeFilter !== 'all')
    ? categoryPlans.filter(p => _getFullPlanTier(p) === currentShopFullTypeFilter)
    : categoryPlans;

  if (plans.length === 0) {
    const isSubFiltered = currentShopCategory === 'full' && currentShopFullTypeFilter !== 'all' && categoryPlans.length > 0;
    const catLabels = _shopIsEn()
      ? { traffic: 'Data Add-on', time: 'Time Extension', full: 'Full Plans' }
      : { traffic: 'افزایش حجم', time: 'افزایش زمان', full: 'سرویس‌های کامل' };
    const curLabel = catLabels[currentShopCategory] || _shopTr('این دسته‌بندی', 'this category');
    shopContainer.innerHTML = `
      <div class="empty-state">
        <img src="/static/img/icons/search.svg?v=fl2" class="empty-state-icon ui-icon-img" width="40" height="40" alt="" />
        <span class="empty-state-title">${isSubFiltered
          ? _shopTr('بسته‌ای با این فیلتر یافت نشد', 'No matching plans for this filter')
          : (_shopIsEn() ? `No plans found in "${escapeHtml(curLabel)}"` : `بسته‌ای در بخش «${escapeHtml(curLabel)}» یافت نشد`)}</span>
        <span class="empty-state-desc">${_shopTr('می‌توانید سایر بسته‌های فعال را مشاهده فرمایید.', 'You can browse other available plans.')}</span>
        ${isSubFiltered
          ? `<button type="button" data-act="setShopFullTypeFilter" data-arg="all" class="btn btn-primary text-xs py-2 px-4 rounded-xl mt-2">${_shopTr('نمایش همه بسته‌ها', 'Show All Plans')}</button>`
          : `<button type="button" data-act="switchShopCategory" data-arg="full" class="btn btn-primary text-xs py-2 px-4 rounded-xl mt-2">${_shopTr('مشاهده سرویس‌های کامل', 'View Full Plans')}</button>`}
      </div>
    `;
    return;
  }

  const isEn = _shopIsEn();
  const moneyUnit = _shopTr('تومان', 'Toman');

  // Real usage-based single best-fit plan recommendation (no invented numbers)
  const actSub = window.lastUserData?.active_subscription;
  let estMonthlyGb = 0;
  if (actSub) {
    const usedGb = Number(actSub.traffic_used_gb ?? actSub.used_gb ?? 0);
    const todayGb = Number(actSub.today_used_gb ?? 0);
    const yestGb = Number(actSub.yesterday_used_gb ?? 0);
    const limDays = Number(actSub.duration_days ?? 0);
    const leftDays = Number(actSub.days_left ?? 0);
    const elapsedDays = (limDays > 0 && leftDays >= 0 && limDays > leftDays) ? Math.max(1, limDays - leftDays) : 0;
    let dailyGb = 0;
    if (elapsedDays >= 3 && usedGb > 0.5) dailyGb = usedGb / elapsedDays;
    else if (yestGb > 0.2) dailyGb = yestGb;
    else if (todayGb > 0.2) dailyGb = todayGb;
    if (dailyGb >= 0.2) estMonthlyGb = Math.round(dailyGb * 30);
  }
  let recommendedPlanId = null;
  if (currentShopCategory === 'full' && estMonthlyGb >= 5) {
    const candidates = plans.filter(x => Number(x.traffic_gb) > 0 && Number(x.duration_days) >= 25);
    if (candidates.length > 0) {
      const covering = candidates.filter(x => Number(x.traffic_gb) >= estMonthlyGb);
      const pool = covering.length > 0 ? covering : candidates;
      pool.sort((a, b) => Math.abs(Number(a.traffic_gb) - estMonthlyGb) - Math.abs(Number(b.traffic_gb) - estMonthlyGb));
      recommendedPlanId = pool[0]?.id ?? null;
    }
  }

  shopContainer.innerHTML = plans.map(p => {
    const planText = `${p.name || ''} ${p.description || ''}`.toLowerCase();
    const planBadgeKey = (p.badge || '').toLowerCase().trim();
    const isTimeOnly = (Number(p.traffic_gb) === 0 && Number(p.duration_days) > 0) || (planBadgeKey === 'time' && Number(p.traffic_gb) === 0);
    const isExtraTraffic = ((Number(p.duration_days) === 0 && Number(p.traffic_gb) > 0) || planBadgeKey === 'traffic') && !isTimeOnly;

    let planBadge = '';
    let badgeBorderClass = 'border-card-border';
    let btnClass = 'btn-plan-default';

    const badgeIcon = (name) => (typeof uiIcon === 'function' ? uiIcon(name, 'w-3.5 h-3.5') : '');
    const iranFlagBadge = typeof renderFlagHtml === 'function'
      ? renderFlagHtml('IR', 'w-3.5 h-2.5 inline-block rounded-[2px] object-cover shrink-0')
      : '🇮🇷';

    if (isExtraTraffic) {
      planBadge = `<div class="shop-plan-badge badge-traffic absolute top-0 left-0 bg-gradient-to-r from-cyan-600 to-blue-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl shadow-sm flex items-center gap-1">${badgeIcon('zap')}<span>${_shopTr('بسته افزایش حجم', 'Extra Data')}</span></div>`;
      badgeBorderClass = 'border-card-border shadow-sm';
      btnClass = 'btn-plan-traffic';
    } else if (isTimeOnly) {
      planBadge = `<div class="shop-plan-badge badge-traffic absolute top-0 left-0 bg-gradient-to-r from-cyan-600 to-blue-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl shadow-sm flex items-center gap-1">${badgeIcon('clock')}<span>${_shopTr('بسته افزایش زمان', 'Extra Time')}</span></div>`;
      badgeBorderClass = 'border-card-border shadow-sm';
      btnClass = 'btn-plan-traffic';
    } else if (planBadgeKey === 'vip' || (!planBadgeKey && (planText.includes('پیشنهاد ویژه') || planText.includes('vip')))) {
      planBadge = `<div class="shop-plan-badge badge-vip absolute top-0 left-0 bg-gradient-to-r from-rose-500 via-pink-500 to-purple-500 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl border-b border-r border-rose-300/60 shadow-sm flex items-center gap-1">${badgeIcon('crown')}<span>${_shopTr('پیشنهاد ویژه', 'Special Offer')}</span></div>`;
      badgeBorderClass = 'border-rose-500/45 shadow-md shop-plan-card-vip';
      btnClass = 'btn-plan-vip';
    } else if (planBadgeKey === 'bestseller' || planBadgeKey.includes('پرفروش') || (!planBadgeKey && (planText.includes('پرفروش') || planText.includes('bestseller')))) {
      planBadge = `<div class="shop-plan-badge badge-bestseller absolute top-0 left-0 bg-gradient-to-r from-amber-500 via-orange-500 to-amber-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl border-b border-r border-amber-300/60 shadow-sm flex items-center gap-1">${badgeIcon('flame')}<span>${_shopTr('پرفروش‌ترین', 'Bestseller')}</span></div>`;
      badgeBorderClass = 'border-amber-500/50 shadow-md shop-plan-card-bestseller';
      btnClass = 'btn-plan-bestseller';
    } else if (planBadgeKey === 'popular' || (!planBadgeKey && (planText.includes('محبوب') || planText.includes('popular')))) {
      planBadge = `<div class="shop-plan-badge badge-popular absolute top-0 left-0 bg-gradient-to-r from-purple-600 via-indigo-600 to-blue-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl border-b border-r border-indigo-400/35 shadow-sm flex items-center gap-1">${badgeIcon('star')}<span>${_shopTr('محبوب‌ترین', 'Popular')}</span></div>`;
      badgeBorderClass = 'border-card-border shadow-sm';
      btnClass = 'btn-plan-popular';
    } else if (planBadgeKey === 'economic' || (!planBadgeKey && (planText.includes('اقتصادی') || planText.includes('economic') || planText.includes('به‌صرفه') || planText.includes('بصرفه') || planText.includes('ارزان')))) {
      planBadge = `<div class="shop-plan-badge badge-economic absolute top-0 left-0 bg-gradient-to-r from-emerald-600 to-teal-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl border-b border-r border-emerald-400/35 shadow-sm flex items-center gap-1">${badgeIcon('coins')}<span>${_shopTr('اقتصادی‌ترین', 'Best Value')}</span></div>`;
      badgeBorderClass = 'border-card-border shadow-sm';
      btnClass = 'btn-plan-economic';
    } else if (planBadgeKey === 'tunnel' || (!planBadgeKey && (planText.includes('تانل') || planText.includes('tunnel')))) {
      planBadge = `<div class="shop-plan-badge badge-tunnel absolute top-0 left-0 bg-gradient-to-r from-emerald-600 via-teal-600 to-cyan-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl shadow-md flex items-center gap-1">${badgeIcon('route')}<span>${_shopTr('تانل اختصاصی', 'Dedicated Tunnel')}</span></div>`;
      badgeBorderClass = 'border-teal-400/80 shadow-lg shadow-cyan-500/20 shop-plan-card-tunnel';
      btnClass = 'btn-plan-tunnel';
    } else if (planBadgeKey === 'gaming' || (!planBadgeKey && (planText.includes('گیم') || planText.includes('gaming')))) {
      planBadge = `<div class="shop-plan-badge badge-gaming absolute top-0 left-0 bg-gradient-to-r from-indigo-600 via-purple-600 to-pink-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl border-b border-r border-indigo-400/40 shadow-sm flex items-center gap-1">${badgeIcon('gamepad')}<span>${_shopTr('ویژه گیمینگ', 'Gaming')}</span></div>`;
      badgeBorderClass = 'border-card-border shadow-sm';
      btnClass = 'btn-plan-gaming';
    } else if (planBadgeKey === 'antifilter' || (!planBadgeKey && (planText.includes('ضد فیلتر') || planText.includes('ضدفیلتر')))) {
      planBadge = `<div class="shop-plan-badge badge-antifilter absolute top-0 left-0 bg-gradient-to-r from-teal-600 to-emerald-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl border-b border-r border-teal-400/40 shadow-sm flex items-center gap-1">${badgeIcon('shield')}<span>${_shopTr('ضد فیلتر', 'Anti-Filter')}</span></div>`;
      badgeBorderClass = 'border-card-border shadow-sm';
      btnClass = 'btn-plan-default';
    } else if (planBadgeKey === 'speed' || (!planBadgeKey && (planText.includes('فوق سریع') || planText.includes('گیگابیت')))) {
      planBadge = `<div class="shop-plan-badge badge-speed absolute top-0 left-0 bg-gradient-to-r from-amber-500 via-yellow-500 to-orange-500 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl border-b border-r border-amber-300/45 shadow-sm flex items-center gap-1">${badgeIcon('zap')}<span>${_shopTr('فوق سریع', 'High Speed')}</span></div>`;
      badgeBorderClass = 'border-card-border shadow-sm';
      btnClass = 'btn-plan-default';
    } else if (planBadgeKey === 'stream' || (!planBadgeKey && (planText.includes('استریم') || planText.includes('یوتیوب')))) {
      planBadge = `<div class="shop-plan-badge badge-stream absolute top-0 left-0 bg-gradient-to-r from-red-600 to-rose-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl border-b border-r border-red-400/40 shadow-sm flex items-center gap-1">${badgeIcon('play')}<span>${_shopTr('ویژه استریم', 'Streaming')}</span></div>`;
      badgeBorderClass = 'border-card-border shadow-sm';
      btnClass = 'btn-plan-default';
    } else if (planBadgeKey === 'family' || (!planBadgeKey && (planText.includes('خانوادگی') || planText.includes('چند کاربر')))) {
      planBadge = `<div class="shop-plan-badge badge-family absolute top-0 left-0 bg-gradient-to-r from-sky-600 to-blue-600 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl border-b border-r border-sky-400/40 shadow-sm flex items-center gap-1">${badgeIcon('users')}<span>${_shopTr('چند کاربره', 'Family')}</span></div>`;
      badgeBorderClass = 'border-card-border shadow-sm';
      btnClass = 'btn-plan-family';
    } else if (planBadgeKey === 'iran' || (!planBadgeKey && planText.includes('سرور ایران'))) {
      planBadge = `<div class="shop-plan-badge badge-iran absolute top-0 left-0 text-white text-[11px] font-semibold px-3 py-0.5 rounded-br-xl flex items-center gap-1">${iranFlagBadge}<span>${_shopTr('سرور ایران', 'Iran Server')}</span></div>`;
      badgeBorderClass = 'border-emerald-500/45 shadow-sm';
      btnClass = 'btn-plan-iran';
    }

    const hasLoyaltyDiscount = Boolean(p.loyalty_discount_percent && p.loyalty_discount_percent > 0 && p.original_price && p.original_price > p.price);
    const hasFlashDiscount = Boolean(p.flash_discount_percent && p.flash_discount_percent > 0 && p.original_price && p.original_price > p.price);
    const originalPriceToDisplay = (hasLoyaltyDiscount || hasFlashDiscount) ? p.original_price : p.price;

    const { discountVal, finalPrice } = _computePlanEffectivePrice(p);
    const hasAnyDiscount = hasLoyaltyDiscount || hasFlashDiscount || (discountVal > 0);
    const finalDisp = _shopMoneyParts(finalPrice);
    const origDisp = _shopMoneyParts(originalPriceToDisplay || 0);
    const formattedFinal = finalDisp.valueText;
    const formattedOriginal = origDisp.valueText;
    const planMoneyUnit = finalDisp.unit;
    const devLimitText = (p.hwid_limit && p.hwid_limit > 0)
      ? _shopTr(`${p.hwid_limit} کاربر`, `${p.hwid_limit} user${Number(p.hwid_limit) === 1 ? '' : 's'}`)
      : _shopTr('کاربر نامحدود', 'Unlimited users');

    const calIcon = _shopIcon('calendar', 'w-3.5 h-3.5 shrink-0');
    const durationText = isExtraTraffic
      ? `<span class="flex items-center gap-1">${calIcon}<b class="text-emerald-700 dark:text-emerald-400 font-bold">${_shopTr('بدون تغییر زمان انقضا', 'Keep current expiry')}</b></span>`
      : (isTimeOnly
          ? `<span class="flex items-center gap-1">${calIcon}<b class="t-accent font-bold">${_shopTr(`${p.duration_days} روز اضافه`, `+${p.duration_days} days`)}</b></span>`
          : (Number(p.duration_days) > 0
              ? `<span class="flex items-center gap-1">${calIcon}<b class="t-main">${_shopTr(`${p.duration_days} روز`, `${p.duration_days} days`)}</b></span>`
              : `<span class="flex items-center gap-1">${calIcon}<b class="t-main">${_shopTr('نامحدود روز', 'Unlimited')}</b></span>`));
    const trafficText = isTimeOnly
      ? `<span class="t-accent font-bold">${_shopTr('بدون تغییر حجم', 'No data change')}</span>`
      : (Number(p.traffic_gb) > 0 ? fmtTraffic(p.traffic_gb, { html: false }) : _shopTr('نامحدود', 'Unlimited'));

    let buttonLabel = _shopTr('خرید / تمدید آنی', 'Buy / Renew Now');
    if (isExtraTraffic) buttonLabel = _shopTr('خرید بسته ترافیک', 'Buy Data Add-on');
    else if (isTimeOnly) buttonLabel = _shopTr('تمدید مدت زمان', 'Extend Duration');

    const isTunnel = planBadgeKey === 'tunnel' || (!planBadgeKey && (planText.includes('تانل') || planText.includes('tunnel')));
    const defaultDesc = isExtraTraffic
      ? _shopTr('افزایش حجم بدون تغییر در تاریخ انقضای سرویس فعلی', 'Adds data without altering your current expiry date')
      : (isTimeOnly
          ? _shopTr('افزایش مدت زمان اعتبار بدون تغییر در میزان ترافیک', 'Extends validity duration without changing your data quota')
          : (isTunnel
              ? _shopTr('سرعت پایدار روی سرورها + تانل اختصاصی', 'Stable high-speed servers + Dedicated Tunnel')
              : _shopTr('سرعت پایدار روی سرورها', 'Reliable high-speed servers')));
    const rawDesc = p.description || defaultDesc;
    const safeDesc = escapeHtml(rawDesc)
      .replace(/تانل\s+اختصاصی/g, 'تانل&nbsp;اختصاصی')
      .replace(/\+\s*تانل/g, '+&nbsp;تانل');

    const cleanFlags = (p.flags && Array.isArray(p.flags)) ? p.flags.filter(f => f && (p.flags.length === 1 || f !== '🌐')) : [];
    const clusterFlags = (cachedPlansData?.cluster_flags || window.lastUserData?.cluster_flags || []).filter(f => f && f !== '🌐');
    const isExplicitIranPlan = planBadgeKey === 'iran' || (!planBadgeKey && planText.includes('سرور ایران'));
    const activeFlags = cleanFlags.length > 0
      ? cleanFlags
      : (p.squad_uuid
          ? (isExplicitIranPlan ? ['🇮🇷'] : [])
          : clusterFlags);
    const flagsList = activeFlags.length > 0
      ? activeFlags.map(f => (typeof renderFlagHtml === 'function' ? renderFlagHtml(f, 'w-4 h-3 inline-block rounded-xs shadow-xs object-cover align-middle') : `<span class="text-xs inline-block" title="${f}">${f}</span>`)).join(' ')
      : `<span class="inline-flex items-center justify-center t-accent" title="${_shopTr('سرور اختصاصی', 'Dedicated Server')}">${_shopIcon('globe', 'w-3.5 h-3.5 shrink-0')}</span>`;

    const userLoyalty = cachedPlansData?.loyalty || window.lastUserData?.loyalty;
    const userTierIcon = userLoyalty?.icon || '🥈';
    const loyaltyPctEnglish = toEnglishDigits(p.loyalty_discount_percent || userLoyalty?.discount_percent || 0);

    let tagThemeClass = 'badge-info';
    if (isExtraTraffic || isTimeOnly) {
      tagThemeClass = 'badge-accent';
    } else if (planBadgeKey === 'vip' || (!planBadgeKey && (planText.includes('پیشنهاد ویژه') || planText.includes('vip')))) {
      tagThemeClass = 'badge-danger';
    } else if (planBadgeKey === 'bestseller' || (!planBadgeKey && (planText.includes('پرفروش') || planText.includes('bestseller')))) {
      tagThemeClass = 'badge-warn';
    } else if (planBadgeKey === 'popular' || (!planBadgeKey && (planText.includes('محبوب') || planText.includes('popular')))) {
      tagThemeClass = 'badge-purple';
    } else if (planBadgeKey === 'economic' || (!planBadgeKey && (planText.includes('اقتصادی') || planText.includes('economic') || planText.includes('به‌صرفه') || planText.includes('بصرفه') || planText.includes('ارزان')))) {
      tagThemeClass = 'badge-success';
    } else if (planBadgeKey === 'tunnel' || (!planBadgeKey && (planText.includes('تانل') || planText.includes('tunnel')))) {
      tagThemeClass = 'badge-accent';
    } else if (planBadgeKey === 'gaming') {
      tagThemeClass = 'badge-purple';
    } else if (planBadgeKey === 'antifilter') {
      tagThemeClass = 'badge-success';
    } else if (planBadgeKey === 'speed') {
      tagThemeClass = 'badge-warn';
    } else if (planBadgeKey === 'stream') {
      tagThemeClass = 'badge-danger';
    } else if (planBadgeKey === 'family') {
      tagThemeClass = 'badge-info';
    } else if (planBadgeKey === 'iran' || (!planBadgeKey && planText.includes('سرور ایران'))) {
      tagThemeClass = 'badge-success';
    }

    const hasMaxLimit = Number(p.max_purchases) > 0;
    const maxCap = hasMaxLimit ? Number(p.max_purchases) : 0;
    const remCap = hasMaxLimit
      ? Math.max(0, Number(p.remaining_purchases ?? (maxCap - Number(p.purchases_count || 0))))
      : 0;
    const capPct = hasMaxLimit ? Math.max(6, Math.min(100, Math.round((remCap / maxCap) * 100))) : 0;
    const capToneCls = remCap <= 2
      ? 's-danger-soft border border-rose-500/35 text-rose-600 dark:text-rose-300'
      : 's-warn-soft border border-amber-500/35 text-amber-700 dark:text-amber-300';
    const capBarCls = remCap <= 2 ? 'bg-rose-500' : 'bg-amber-500';
    const limitedStockBlock = hasMaxLimit ? `
      <div class="rounded-xl px-2.5 py-1.5 my-2 ${capToneCls} space-y-1">
        <div class="flex items-center justify-between text-[10.5px] font-bold">
          <span class="flex items-center gap-1">${badgeIcon('flame')}<span>${_shopTr('ظرفیت محدود فروش', 'Limited Stock')}</span></span>
          <span class="font-sans num-bidi" dir="ltr">${isEn ? `${toEnglishDigits(remCap)} / ${toEnglishDigits(maxCap)} left` : `${toEnglishDigits(remCap)} / ${toEnglishDigits(maxCap)} باقی‌مانده`}</span>
        </div>
        <div class="w-full h-1 rounded-full bg-slate-500/20 overflow-hidden">
          <div class="h-full rounded-full ${capBarCls} transition-all duration-300" data-style-w="${capPct}"></div>
        </div>
      </div>
    ` : '';

    const hasDiscountBadges = Boolean(discountVal > 0 || hasLoyaltyDiscount || hasFlashDiscount);
    const flashPctEnglish = toEnglishDigits(p.flash_discount_percent || 0);
    const buttonPriceText = hasAnyDiscount ? ` (${formattedFinal} ${planMoneyUnit})` : '';
    const priceRowHtml = `
            <div class="flex items-baseline justify-start gap-1.5 flex-wrap font-sans" dir="${isEn ? 'ltr' : 'rtl'}">
              ${hasAnyDiscount ? `
                <span class="price-slash-strike t-main text-base font-black leading-tight num-bidi" dir="ltr">${formattedOriginal}</span>
                <span class="text-[11px] t-muted font-sans leading-none">${origDisp.unit}</span>
              ` : `
                <span class="text-base font-black t-main leading-tight num-bidi" dir="ltr">${formattedOriginal}</span>
                <span class="text-[11px] t-muted font-sans leading-none">${planMoneyUnit}</span>
              `}
            </div>`;
    const discountToggleBtnHtml = (hasAnyDiscount && hasDiscountBadges) ? `
                  <button type="button" class="plan-discount-toggle-btn inline-flex items-center justify-center text-xs transition active:scale-90 cursor-pointer p-0.5 shrink-0 bg-transparent border-0" title="${_shopTr('مشاهده جزئیات تخفیف', 'View discount breakdown')}" data-act="_toggleClosestHidden" data-args='["$this", ".shop-plan-card", ".plan-discounts-box"]'>
                    ${_shopIcon('ticket', 'w-3.5 h-3.5 shrink-0 text-amber-500')}
                  </button>` : '';
    const descRowHtml = `
        <div class="flex items-center justify-start gap-1.5 mt-2" dir="${isEn ? 'ltr' : 'rtl'}">
          <p class="shop-plan-desc min-w-0 text-[10.5px] leading-snug t-muted ${isEn ? 'text-left' : 'text-right'} line-clamp-2 tracking-tight">${safeDesc}</p>${discountToggleBtnHtml}
        </div>`;
    const cardHeaderHtml = isEn ? `
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0 flex-1 text-left ${planBadge ? 'mt-4' : ''}">
            <h4 class="font-bold text-xs sm:text-sm t-main truncate text-left">${formatPlanTitle(p.name)}</h4>
          </div>
          <div class="flex flex-col items-end shrink-0 text-right">
            ${priceRowHtml}
          </div>
        </div>
        ${descRowHtml}` : `
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0 flex-1 text-right">
            ${priceRowHtml}
            ${descRowHtml}
          </div>
          <div class="flex flex-col items-start min-w-0 shrink-0 max-w-[46%] ${planBadge ? 'mt-4' : ''}" dir="ltr">
            <h4 class="font-bold text-xs sm:text-sm t-main truncate text-left">${formatPlanTitle(p.name)}</h4>
          </div>
        </div>`;
    const tunnelBannerHtml = isTunnel ? `
      <div class="shop-tunnel-pill rounded-xl px-2.5 py-1.5 mt-2 flex items-center justify-between gap-2 text-[10.5px] font-bold relative overflow-hidden">
        <span class="flex items-center gap-1.5 min-w-0">
          ${_shopIcon('route', 'w-3.5 h-3.5 shrink-0 shop-tunnel-icon-pulse')}
          <span class="truncate">${_shopTr('تانل اختصاصی - پایدار روی همه اینترنت‌ها', 'Dedicated Tunnel - Stable on all ISPs')}</span>
        </span>
        <span class="text-[9.5px] opacity-90 shrink-0">${_shopTr('همراه و ثابت', 'All ISPs')}</span>
      </div>
    ` : '';
    const estMonthlyLabel = fmtTraffic(estMonthlyGb, { html: false });
    const smartReasonHtml = (recommendedPlanId !== null && p.id === recommendedPlanId && estMonthlyGb >= 5) ? `
      <div class="rounded-xl px-2.5 py-1.5 mt-2 s-accent-soft border text-[10.5px] font-medium flex items-center gap-1.5 leading-snug">
        ${_shopIcon('zap', 'w-3.5 h-3.5 shrink-0')}
        <span>${_shopTr(
          `بر اساس مصرف اخیر شما (حدود ${estMonthlyLabel} در ماه)، این بسته مناسب‌تر است.`,
          `Based on your recent usage (~${estMonthlyLabel}/mo), this plan fits best.`
        )}</span>
      </div>
    ` : '';
    const isGamingPlan = planBadgeKey === 'gaming' || (!planBadgeKey && (planText.includes('گیم') || planText.includes('gaming')));
    const promoDnsCfg = isGamingPlan && typeof window.getPromoDnsConfig === 'function' ? window.getPromoDnsConfig() : null;
    const gamingDnsHintHtml = promoDnsCfg ? `
      <button type="button" data-act="openPromoDnsBot" class="w-full rounded-xl px-2.5 py-1.5 mb-2.5 card-inset border border-indigo-500/30 hover:border-indigo-500/55 text-[10.5px] t-muted hover:t-main flex items-center justify-between gap-2 transition active:scale-[0.99] text-start">
        <span class="flex items-center gap-1.5 min-w-0 truncate">${_shopIcon('gamepad', 'w-3.5 h-3.5 shrink-0')}<span class="truncate">${_shopTr('برای کاهش پینگ کنسول و پی‌سی: DNS گیمینگ اختصاصی', 'Lower ping on console & PC: Dedicated Gaming DNS')}</span></span>
        <span class="t-accent font-bold shrink-0">${_shopTr('مشاهده', 'Open')}</span>
      </button>
    ` : '';
    return `
      <div class="shop-plan-card card p-3.5 border ${badgeBorderClass} relative overflow-hidden group">
        ${planBadge}
        ${cardHeaderHtml}
        ${tunnelBannerHtml}
        ${smartReasonHtml}
        ${limitedStockBlock}
        ${hasDiscountBadges ? `
          <div class="plan-discounts-box hidden flex items-center justify-start gap-1.5 flex-wrap my-2.5 -ml-2" dir="ltr">
            ${hasLoyaltyDiscount ? `<span class="badge ${tagThemeClass} text-[11px] font-sans num-bidi" title="${_shopTr('تخفیف وفاداری', 'Loyalty Discount')}">${typeof uiEmojiIcon === 'function' ? uiEmojiIcon(userTierIcon, 'w-3.5 h-3.5 shrink-0') : `<span>${userTierIcon}</span>`}<span>Loyalty (-${loyaltyPctEnglish}%)</span></span>` : ''}
            ${hasFlashDiscount ? `<span class="badge s-danger-soft text-[11px] font-sans num-bidi" title="${_shopTr('فروش ویژه', 'Flash Sale')}">${_shopIcon('zap', 'w-3 h-3 shrink-0')}<span>Flash (-${flashPctEnglish}%)</span></span>` : ''}
            ${discountVal > 0 ? `<span class="badge ${tagThemeClass} text-[11px] font-sans num-bidi">${_shopIcon('ticket', 'w-3 h-3 shrink-0')}<span>${window.activeCoupon?.code ? escapeHtml(window.activeCoupon.code) : _shopTr('کوپن', 'Coupon')} (-${toEnglishDigits(window.activeCoupon?.discount_percent || 0)}%)</span></span>` : ''}
          </div>
        ` : ''}
        <div class="shop-plan-specs flex items-center justify-between my-3 text-[11px] px-2.5 py-2 whitespace-nowrap overflow-hidden">
          <span class="flex items-center gap-1">${_shopIcon('reports', 'w-3.5 h-3.5 shrink-0')}<b dir="ltr" class="font-sans t-main num-bidi">${trafficText}</b></span>
          <span class="w-px h-3 bg-slate-300/30 dark:bg-slate-700/40"></span>
          ${durationText}
          <span class="w-px h-3 bg-slate-300/30 dark:bg-slate-700/40"></span>
          <span class="flex items-center gap-1">${_shopIcon('phone', 'w-3.5 h-3.5 shrink-0')}<b class="t-main">${devLimitText}</b></span>
        </div>
        ${gamingDnsHintHtml}
        <div class="flex items-center justify-between mb-3 px-1 text-[11px] t-muted">
          <span class="flex items-center gap-1">
            ${_shopIcon('globe', 'w-3.5 h-3.5 shrink-0')}
            <span>${_shopTr('کشورها:', 'Countries:')}</span>
          </span>
          <span class="inline-flex items-center gap-1 text-xs tracking-wider" dir="ltr">${flagsList}</span>
        </div>
        <button class="buy-plan-btn w-full ${btnClass} text-xs py-2.5 rounded-xl transition shadow active:scale-[0.98] inline-flex items-center justify-center gap-1.5" data-id="${p.id}" data-price="${finalPrice}" data-name="${escapeHtml(p.name)}" data-traffic="${p.traffic_gb}" data-days="${p.duration_days}" data-badge="${escapeHtml(p.badge || '')}" data-squad="${escapeHtml(p.squad_uuid || '')}" data-strategy="${escapeHtml(p.traffic_strategy || 'NO_RESET')}" data-flags="${escapeHtml(JSON.stringify(activeFlags))}">
          ${_shopIcon('cart', 'w-3.5 h-3.5 shrink-0')}
          <span>${buttonLabel}${buttonPriceText}</span>
        </button>
      </div>
    `;
  }).join('');

  window.applyStaggerReveal?.(shopContainer, '.shop-plan-card', 8);
  setupBuyButtons();
}

async function openCheckoutConfirmModal(plan) {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'commerce_modals');
  }
  currentPendingPlan = plan;
  const userBalance = window.lastUserData?.user?.wallet_balance || 0;
  const planPrice = plan.price;
  const isShortage = userBalance < planPrice;
  const shortageAmount = planPrice - userBalance;

  const modal = document.getElementById('checkoutConfirmModal');
  if (!modal) return;

  const nameEl = document.getElementById('checkoutPlanName');
  const trafEl = document.getElementById('checkoutPlanTraffic');
  const daysEl = document.getElementById('checkoutPlanDays');
  const priceEl = document.getElementById('checkoutPlanPrice');
  const balEl = document.getElementById('checkoutWalletBalance');
  const remRow = document.getElementById('checkoutRemainRow');
  const remBalEl = document.getElementById('checkoutRemainingBalance');
  const shortageBox = document.getElementById('checkoutShortageBox');
  const shortageAmtEl = document.getElementById('checkoutShortageAmount');
  const topupBtn = document.getElementById('checkoutTopupBtn');
  const confirmBtn = document.getElementById('confirmPurchaseBtn');

  const isExtraTraffic = (Number(plan.days) === 0 && Number(plan.traffic) > 0) || (plan.badge || '').toLowerCase() === 'traffic';
  const isTimeOnly = (Number(plan.traffic) === 0 && Number(plan.days) > 0) || (plan.badge || '').toLowerCase() === 'time';

  const moneyUnit = _shopTr('تومان', 'Toman');
  const isEn = _shopIsEn();

  if (nameEl) nameEl.innerHTML = formatPlanTitle(plan.name, { iconPosition: 'left' });

  const typeBadgeEl = document.getElementById('checkoutPlanTypeBadge');
  if (typeBadgeEl) {
    const bLow = String(plan.badge || '').toLowerCase().trim();
    const nLow = String(plan.name || '').toLowerCase();
    if (bLow === 'tunnel' || (!bLow && (nLow.includes('تانل') || nLow.includes('tunnel')))) {
      typeBadgeEl.className = 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-cyan-500/15 text-cyan-600 dark:text-cyan-300 border border-cyan-500/35';
      typeBadgeEl.innerText = _shopTr('تانل اختصاصی', 'Dedicated Tunnel');
    } else if (bLow === 'iran' || (!bLow && (nLow.includes('ایران') || nLow.includes('iran')))) {
      typeBadgeEl.className = 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border border-emerald-500/35';
      typeBadgeEl.innerText = _shopTr('سرور ایران', 'Iran Server');
    } else if (bLow === 'vip') {
      typeBadgeEl.className = 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-500/15 text-rose-600 dark:text-rose-300 border border-rose-500/35';
      typeBadgeEl.innerText = _shopTr('پیشنهاد ویژه', 'Special Offer');
    } else {
      typeBadgeEl.className = 'hidden';
      typeBadgeEl.innerText = '';
    }
  }

  const flagsRow = document.getElementById('checkoutPlanFlagsRow');
  const flagsEl = document.getElementById('checkoutPlanFlags');
  if (flagsRow && flagsEl) {
    const rawFlags = Array.isArray(plan.flags) && plan.flags.length
      ? plan.flags
      : ((window.lastUserData?.cluster_flags || []).filter(f => f && f !== '🌐'));
    const validFlags = rawFlags.filter(f => f && (rawFlags.length === 1 || f !== '🌐'));
    if (validFlags.length > 0 && !isExtraTraffic && !isTimeOnly && !plan.isCustom) {
      flagsEl.innerHTML = validFlags.map(f => (
        typeof renderFlagHtml === 'function'
          ? renderFlagHtml(f, 'w-4 h-3 inline-block rounded-[2px] shadow-xs object-cover align-middle')
          : `<span>${escapeHtml(f)}</span>`
      )).join(' ');
      flagsRow.classList.remove('hidden');
    } else {
      flagsRow.classList.add('hidden');
      flagsEl.innerHTML = '';
    }
  }
  if (trafEl) {
    if (isTimeOnly) {
      trafEl.innerText = _shopTr('بدون تغییر حجم فعلی', 'Keep current data');
    } else {
      trafEl.innerText = fmtTraffic(plan.traffic, { html: false });
    }
  }
  if (daysEl) {
    if (isExtraTraffic) {
      const activeSub = window.lastUserData?.active_sub || window.lastUserData?.active_subscription;
      const daysLeft = Number(activeSub?.days_left ?? 0);
      if (daysLeft > 0) {
        daysEl.innerText = isEn ? `Synced with current plan (${daysLeft}d left)` : `هم‌گام با سرویس فعلی (${daysLeft} روز مانده)`;
      } else {
        daysEl.innerText = _shopTr('بدون تغییر زمان انقضا', 'Keep current expiry');
      }
    } else if (isTimeOnly) {
      daysEl.innerText = isEn ? `+${plan.days} extra days` : `${plan.days} روز اضافه به سرویس`;
    } else if (Number(plan.days) > 0) {
      daysEl.innerText = isEn ? `${plan.days} days` : `${plan.days} روز`;
    } else {
      daysEl.innerText = _shopTr('نامحدود روز', 'Unlimited days');
    }
  }
  if (priceEl) {
    if (plan.originalPrice && plan.originalPrice > planPrice) {
      const origDisp = _shopMoneyParts(plan.originalPrice);
      priceEl.innerHTML = `<span class="inline-flex items-center gap-1.5" dir="${_shopIsEn() ? 'ltr' : 'rtl'}"><span class="price-slash-strike text-slate-400 dark:text-slate-500 font-sans text-xs num-bidi" dir="ltr">${origDisp.valueText}</span><span class="text-emerald-400 font-extrabold price-discount-glow inline-flex items-center">${_shopMoneyInlineHtml(planPrice, '', 'font-sans font-extrabold num-bidi')}</span></span>`;
    } else {
      priceEl.innerHTML = _shopMoneyInlineHtml(planPrice);
    }
  }
  if (balEl) balEl.innerHTML = _shopMoneyInlineHtml(userBalance);

  const hwidEl = document.getElementById('checkoutPlanHwid');
  const hwidRow = document.getElementById('checkoutPlanHwidRow');
  if (hwidEl && hwidRow) {
    if (plan.hwid_limit || plan.isCustom) {
      hwidRow.classList.remove('hidden');
      const hVal = plan.hwid_limit || 2;
      hwidEl.innerHTML = isEn
        ? `<span dir="ltr" class="num-bidi">${hVal}</span> user${Number(hVal) === 1 ? '' : 's'}`
        : `<span dir="ltr" class="num-bidi">${hVal}</span> کاربر`;
    } else {
      hwidRow.classList.add('hidden');
    }
  }

  const switchBox = document.getElementById('checkoutSwitchWarningBox');
  const activeSub = window.lastUserData?.active_sub || window.lastUserData?.active_subscription;
  const activeSquad = (activeSub?.squad_uuid || '').trim().toLowerCase();
  const planSquadNorm = (plan.squad_uuid || '').trim().toLowerCase();
  const isSwitch = Boolean(
    activeSub &&
    !isExtraTraffic &&
    !isTimeOnly &&
    planSquadNorm &&
    (!activeSquad || planSquadNorm !== activeSquad)
  );

  const createNewWrap = document.getElementById('checkoutCreateNewWrap');
  const createNewCheck = document.getElementById('checkoutCreateNewCheck');
  const customUsernameWrap = document.getElementById('checkoutCustomUsernameWrap');
  const customUsernameInput = document.getElementById('checkoutCustomUsernameInput');
  const customUsernameRandomBtn = document.getElementById('checkoutCustomUsernameRandomBtn');
  const hasAccounts = Array.isArray(window.lastUserData?.accounts) && window.lastUserData.accounts.length >= 1;
  const allowCreateNew = Boolean(!isExtraTraffic && !isTimeOnly && hasAccounts);
  const updateCustomUsernameVisibility = (wantsNew) => {
    const shouldShow = Boolean(!isExtraTraffic && !isTimeOnly && (!hasAccounts || wantsNew));
    if (customUsernameWrap) customUsernameWrap.classList.toggle('hidden', !shouldShow);
  };
  if (customUsernameInput) customUsernameInput.value = '';
  if (customUsernameRandomBtn && customUsernameInput) {
    customUsernameRandomBtn.onclick = () => {
      const rnd = Math.random().toString(36).replace(/[^a-z0-9]/g, '').slice(0, 4)
        || String(Math.floor(1000 + Math.random() * 9000));
      const tgU = String(window.lastUserData?.user?.username || '').replace(/[^a-zA-Z0-9_]/g, '').slice(0, 12);
      const base = tgU.length >= 3 ? tgU : 'vpn';
      customUsernameInput.value = `${base}_${rnd}`.slice(0, 32);
      if (typeof hapticFeedback === 'function') hapticFeedback('selection');
      customUsernameInput.focus();
    };
  }
  const _updateCheckoutImpactPreview = (wantsNew) => {
    const impactBox = document.getElementById('checkoutImpactBox');
    const impactTitle = document.getElementById('checkoutImpactTitle');
    const impactRows = document.getElementById('checkoutImpactRows');
    if (!impactBox || !impactTitle || !impactRows) return;

    if (!activeSub || wantsNew) {
      impactBox.className = 'rounded-xl p-2.5 border s-accent-soft text-[11px] space-y-1 leading-snug';
      impactTitle.innerText = wantsNew
        ? _shopTr('نتیجه خرید اشتراک جدید:', 'What happens on purchase:')
        : _shopTr('وضعیت اکانت جدید:', 'New subscription summary:');
      impactRows.innerHTML = wantsNew
        ? `<div>${_shopTr('یک اکانت کاملاً مستقل ساخته می‌شود و حجم یا روزهای اشتراک فعلی شما دست‌نخورده باقی می‌ماند.', 'A separate account is created; your current subscription remains untouched.')}</div>`
        : `<div>${_shopTr('اشتراک شما بلافاصله پس از تأیید پرداخت فعال می‌شود.', 'Your subscription activates immediately after payment.')}</div>`;
      return;
    }

    const oldRemGb = Math.max(0, Number(activeSub.traffic_remaining_gb ?? (Number(activeSub.traffic_limit_gb || 0) - Number(activeSub.traffic_used_gb || 0))));
    const oldDays = Math.max(0, Number(activeSub.days_left ?? 0));
    const addGb = Math.max(0, Number(plan.traffic || 0));
    const addDays = Math.max(0, Number(plan.days || 0));
    const strategy = String(plan.traffic_strategy || 'NO_RESET').toUpperCase();
    const isUnlimitedOld = Number(activeSub.traffic_limit_gb || 0) <= 0;
    const oldTrafficStr = isUnlimitedOld ? _shopTr('نامحدود', 'Unlimited') : fmtTraffic(oldRemGb, { html: false });
    const newTrafficStackedStr = isUnlimitedOld ? _shopTr('نامحدود', 'Unlimited') : fmtTraffic(oldRemGb + addGb, { html: false });
    const addTrafficStr = addGb > 0 ? fmtTraffic(addGb, { html: false }) : _shopTr('نامحدود', 'Unlimited');

    if (isExtraTraffic) {
      impactBox.className = 'rounded-xl p-2.5 border s-success-soft text-[11px] space-y-1.5 leading-snug';
      impactTitle.innerText = _shopTr('هیچ‌چیز نمی‌سوزد — افزایش حجم روی اکانت فعلی', 'Nothing lost — Data stacks on your active plan');
      impactRows.innerHTML = `
        <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('حجم باقی‌مانده:', 'Remaining data:')}</span><b dir="ltr" class="font-sans num-bidi">${escapeHtml(oldTrafficStr)} → ${escapeHtml(newTrafficStackedStr)}</b></div>
        <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('زمان انقضا:', 'Expiry date:')}</span><b>${_shopTr(`بدون تغییر (${oldDays} روز)`, `Unchanged (${oldDays}d)`)}</b></div>`;
      return;
    }

    if (isTimeOnly) {
      impactBox.className = 'rounded-xl p-2.5 border s-success-soft text-[11px] space-y-1.5 leading-snug';
      impactTitle.innerText = _shopTr('هیچ‌چیز نمی‌سوزد — افزایش زمان روی اکانت فعلی', 'Nothing lost — Days stack on your active plan');
      impactRows.innerHTML = `
        <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('مدت اعتبار:', 'Remaining days:')}</span><b dir="ltr" class="font-sans num-bidi">${oldDays}d → ${oldDays + addDays}d</b></div>
        <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('حجم باقی‌مانده:', 'Remaining data:')}</span><b dir="ltr" class="font-sans num-bidi">${escapeHtml(oldTrafficStr)} (${_shopTr('ثابت', 'kept')})</b></div>`;
      return;
    }

    if (isSwitch) {
      impactBox.className = 'rounded-xl p-2.5 border s-warn-soft text-[11px] space-y-1.5 leading-snug';
      impactTitle.innerText = _shopTr('شروع دوره جدید روی سرور انتخاب‌شده', 'Fresh start on the new server');
      impactRows.innerHTML = `
        <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('حجم جدید:', 'New quota:')}</span><b dir="ltr" class="font-sans num-bidi">${escapeHtml(addTrafficStr)}</b></div>
        <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('اعتبار جدید:', 'New duration:')}</span><b dir="ltr" class="font-sans num-bidi">${addDays > 0 ? `${addDays}d` : _shopTr('نامحدود', 'Unlimited')}</b></div>`;
      return;
    }

    if (strategy === 'NO_RESET' && oldDays > 0) {
      impactBox.className = 'rounded-xl p-2.5 border s-success-soft text-[11px] space-y-1.5 leading-snug';
      impactTitle.innerText = _shopTr('هیچ‌چیز نمی‌سوزد — باقی‌مانده با بسته جدید جمع می‌شود', 'Nothing lost — Remaining balance stacks');
      impactRows.innerHTML = `
        <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('حجم باقی‌مانده:', 'Remaining data:')}</span><b dir="ltr" class="font-sans num-bidi">${escapeHtml(oldTrafficStr)} → ${escapeHtml(newTrafficStackedStr)}</b></div>
        <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('مدت اعتبار:', 'Remaining days:')}</span><b dir="ltr" class="font-sans num-bidi">${oldDays}d → ${oldDays + addDays}d</b></div>`;
      return;
    }

    impactBox.className = 'rounded-xl p-2.5 border s-warn-soft text-[11px] space-y-1.5 leading-snug';
    impactTitle.innerText = _shopTr('شروع دوره جدید از امروز', 'Starts fresh from today');
    impactRows.innerHTML = `
      <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('حجم دوره جدید:', 'New quota:')}</span><b dir="ltr" class="font-sans num-bidi">${escapeHtml(addTrafficStr)}</b></div>
      <div class="flex justify-between gap-2"><span class="t-muted">${_shopTr('اعتبار دوره جدید:', 'New duration:')}</span><b dir="ltr" class="font-sans num-bidi">${addDays > 0 ? `${addDays}d` : _shopTr('نامحدود', 'Unlimited')}</b></div>`;
  };
  _updateCheckoutImpactPreview(false);

  if (createNewCheck) {
    createNewCheck.checked = false;
    createNewCheck.onchange = () => {
      const wantsNew = Boolean(createNewCheck.checked && allowCreateNew);
      if (switchBox) switchBox.classList.toggle('hidden', wantsNew || !isSwitch);
      updateCustomUsernameVisibility(wantsNew);
      _updateCheckoutImpactPreview(wantsNew);
      if (confirmBtn) {
        confirmBtn.classList.toggle('hidden', isShortage);
        if (!isShortage) {
          confirmBtn.innerHTML = _renderConfirmPurchaseBtnHtml(
            wantsNew
              ? _shopTr('تایید و خرید اشتراک جدید', 'Confirm & Create Subscription')
              : (isSwitch ? _shopTr('تایید و ارتقای سرور', 'Confirm & Switch Server') : _shopTr('تایید و خرید آنی', 'Confirm & Purchase Now'))
          );
        }
      }
    };
  }
  if (createNewWrap) createNewWrap.classList.toggle('hidden', !allowCreateNew);
  updateCustomUsernameVisibility(false);

  if (switchBox) {
    if (isSwitch) {
      switchBox.classList.remove('hidden');
    } else {
      switchBox.classList.add('hidden');
    }
  }

  if (isShortage) {
    if (remRow) remRow.classList.add('hidden');
    if (shortageBox) shortageBox.classList.remove('hidden');
    if (shortageAmtEl) shortageAmtEl.innerHTML = _shopMoneyInlineHtml(shortageAmount);
    if (topupBtn) {
      topupBtn.classList.remove('hidden');
      topupBtn.onclick = () => {
        window._pendingShortageCheckoutPlan = {
          plan: { ...plan },
          planTitle: formatPlanTitle(plan.name || '', { plainText: true, iconPosition: 'left' }),
          shortageAmount,
          savedAt: Date.now(),
        };
        closeModal('checkoutConfirmModal');
        if (typeof openTopupModal === 'function') openTopupModal(shortageAmount);
      };
    }
    if (confirmBtn) confirmBtn.classList.add('hidden');
  } else {
    window._pendingShortageCheckoutPlan = null;
    if (shortageBox) shortageBox.classList.add('hidden');
    if (topupBtn) topupBtn.classList.add('hidden');
    if (remRow) remRow.classList.remove('hidden');
    if (remBalEl) remBalEl.innerHTML = _shopMoneyInlineHtml(Math.max(0, userBalance - planPrice));
    if (confirmBtn) {
      confirmBtn.classList.remove('hidden');
      confirmBtn.disabled = false;
      confirmBtn.innerHTML = _renderConfirmPurchaseBtnHtml(
        isSwitch
          ? _shopTr('تایید و ارتقای سرور', 'Confirm & Switch Server')
          : _shopTr('تایید و خرید آنی', 'Confirm & Purchase Now')
      );
      confirmBtn.onclick = executePurchase;
    }
  }

  const sharePayBtn = document.getElementById('checkoutSharePayLinkBtn');
  const sharePayResult = document.getElementById('checkoutSharePayLinkResult');
  const sharePayInput = document.getElementById('checkoutSharePayLinkInput');
  const copyPayBtn = document.getElementById('checkoutCopyPayLinkBtn');
  const tgPayBtn = document.getElementById('checkoutTgForwardPayLinkBtn');
  const actionsRow = document.getElementById('checkoutActionsRow');
  if (sharePayResult) sharePayResult.classList.add('hidden');
  if (sharePayBtn) {
    const canShareLink = Boolean(!plan.isCustom && Number(plan.id || 0) > 0);
    sharePayBtn.classList.toggle('hidden', !canShareLink);
    if (actionsRow) {
      actionsRow.classList.toggle('grid-cols-2', canShareLink);
      actionsRow.classList.toggle('grid-cols-1', !canShareLink);
    }
    sharePayBtn.disabled = false;
    sharePayBtn.onclick = async () => {
      if (!canShareLink || !window.api?.createPayLink) return;
      const createNew = Boolean(createNewCheck?.checked && createNewWrap && !createNewWrap.classList.contains('hidden'));
      const isUserVis = Boolean(customUsernameWrap && !customUsernameWrap.classList.contains('hidden'));
      const customU = isUserVis ? (customUsernameInput?.value || '').trim() : '';
      const targetId = createNew ? null : (window.currentAccountId || window.lastUserData?.active_sub?.id || null);
      const targetUname = createNew ? null : (window.lastUserData?.active_sub?.username || null);
      sharePayBtn.disabled = true;
      try {
        const res = await window.api.createPayLink({
          service_id: plan.id,
          target_account_id: targetId,
          target_username: targetUname,
          custom_username: customU || null,
        });
        const linkObj = res?.data?.link || res?.link;
        if (linkObj && !linkObj.share_url && linkObj.code) {
          const cleanBot = String(window.lastUserData?.bot_username || '').replace(/^@/, '').trim();
          if (cleanBot) linkObj.share_url = `https://t.me/${cleanBot}?start=pay_${linkObj.code}`;
        }
        const resolvedUrl = linkObj?.share_url || (linkObj?.code ? `pay_${linkObj.code}` : '');
        if (res?.ok && linkObj && resolvedUrl) {
          if (sharePayInput) sharePayInput.value = resolvedUrl;
          if (sharePayResult) sharePayResult.classList.remove('hidden');
          if (copyPayBtn) {
            copyPayBtn.onclick = () => {
              window.copyToClipboard?.(resolvedUrl, _shopTr('✅ لینک پرداخت کپی شد.', '✅ Payment link copied.'), 'success', copyPayBtn);
            };
          }
          if (tgPayBtn) {
            tgPayBtn.classList.toggle('hidden', !linkObj.share_url);
            tgPayBtn.onclick = () => {
              if (!linkObj.share_url) return;
              const rawPlanName = String(linkObj.service_name || plan.name || '').trim();
              const isEn = typeof window.getAppLanguage === 'function' ? window.getAppLanguage() === 'en' : false;
              const formattedPlanName = typeof formatPlanTitle === 'function'
                ? formatPlanTitle(rawPlanName, { plainText: true, raw: true, iconPosition: isEn ? 'right' : 'left' })
                : rawPlanName;
              const txt = _shopTr(
                `لطفاً این سرویس (${formattedPlanName}) به مبلغ ${Number(linkObj.amount || 0).toLocaleString('en-US')} تومان را برایم پرداخت کن:`,
                `Please pay for my plan (${formattedPlanName}) - ${Number(linkObj.amount || 0).toLocaleString('en-US')} Toman:`
              );
              const tgShare = `https://t.me/share/url?url=${encodeURIComponent(linkObj.share_url)}&text=${encodeURIComponent(txt)}`;
              if (window.Telegram?.WebApp?.openTelegramLink) {
                try { window.Telegram.WebApp.openTelegramLink(tgShare); }
                catch (_) { window.open(tgShare, '_blank', 'noopener,noreferrer'); }
              } else {
                window.open(tgShare, '_blank', 'noopener,noreferrer');
              }
            };
          }
          window.loadWalletPayLinks?.(true);
          showToast(_shopTr('✅ لینک پرداخت اشتراکی ساخته شد.', '✅ Shared payment link created.'), 'success');
          if (typeof hapticFeedback === 'function') hapticFeedback('success');
        } else {
          showToast(res?.message || res?.error || res?.data?.message || _shopTr('خطا در ساخت لینک پرداخت', 'Could not create payment link.'), 'warning');
        }
      } catch (_) {
        showToast(_shopTr('خطا در ارتباط با سرور.', 'Server error.'), 'error');
      } finally {
        sharePayBtn.disabled = false;
      }
    };
  }

  openModal('checkoutConfirmModal');
}

async function openShopPlanCheckoutById(serviceId, options = {}) {
  const targetId = options?.targetAccountId ?? window.currentAccountId;
  if (targetId) window.currentAccountId = targetId;
  const allPlans = (cachedPlansData?.plans?.length ? cachedPlansData.plans : window.lastUserData?.plans) || [];
  const p = allPlans.find((item) => String(item.id) === String(serviceId));
  if (!p) return false;
  const { finalPrice } = _computePlanEffectivePrice(p);
  await openCheckoutConfirmModal({
    id: String(p.id),
    price: finalPrice,
    name: p.name,
    traffic: Number(p.traffic_gb || 0),
    days: Number(p.duration_days || 0),
    badge: String(p.badge || '').toLowerCase().trim(),
    squad_uuid: String(p.squad_uuid || '').trim(),
  });
  return true;
}
window.openShopPlanCheckoutById = openShopPlanCheckoutById;
window.openCheckoutConfirmModal = openCheckoutConfirmModal;

async function openShopGuidanceModal({ title, badgeText, badgeClass, heroIcon = null, tone = 'cyan', message, actionText, onAction, secondaryText = _shopTr('انصراف', 'Cancel'), onSecondary = null, allowHtml = false }) {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'commerce_modals');
  }
  const modal = document.getElementById('shopGuidanceModal');
  if (!modal) return;

  const cardEl = document.getElementById('shopGuidanceCard');
  const heroEl = document.getElementById('shopGuidanceHeroIcon');
  const tEl = document.getElementById('shopGuidanceTitle');
  const txtEl = document.getElementById('shopGuidanceText');
  const actBtn = document.getElementById('shopGuidanceActionBtn');
  const secBtn = document.getElementById('shopGuidanceSecondaryBtn');
  const toneCfg = SHOP_GUIDANCE_TONES[tone] || SHOP_GUIDANCE_TONES.cyan;

  const renderLabelWithIcon = (text, fallbackIcon) => {
    if (!text) return '';
    const emojiRegex = /(?:[\u{1F1E6}-\u{1F1FF}]{2}|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\u2600-\u27BF]|\p{Extended_Pictographic}|\p{Emoji_Presentation}|\uFE0F)/gu;
    const match = text.match(emojiRegex);
    let icon = match ? match[0] : fallbackIcon;
    let clean = text.replace(emojiRegex, '').replace(/^[\s\uFE0F]+|[\s\uFE0F]+$/g, '').trim();
    if (icon && typeof uiEmojiIcon === 'function') {
      return `<span class="inline-flex items-center gap-1.5">${uiEmojiIcon(icon, 'w-4 h-4 shrink-0')}<span>${escapeHtml(clean)}</span></span>`;
    }
    return escapeHtml(clean || text);
  };

  if (cardEl) {
    cardEl.className = `modal-card border ${toneCfg.cardBorder} rounded-xl p-4 sm:p-5 w-full space-y-3.5 shadow-2xl relative max-w-[390px] my-auto text-xs text-start`;
  }
  if (tEl) tEl.innerText = title || _shopTr('راهنمای انتخاب بسته', 'Plan Guide');

  const emojiRegex = /(?:[\u{1F1E6}-\u{1F1FF}]{2}|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\u2600-\u27BF]|\p{Extended_Pictographic}|\p{Emoji_Presentation}|\uFE0F)/gu;
  const rawBadge = badgeText || _shopTr('پیشنهاد هوشمند', 'Smart Tip');
  const badgeMatch = rawBadge.match(emojiRegex);
  const resolvedBadgeIcon = badgeMatch
    ? badgeMatch[0]
    : ((rawBadge.includes('تغییر') || rawBadge.toLowerCase().includes('switch')) ? 'warning' : (heroIcon || 'zap'));

  if (heroEl) {
    const resolvedHero = heroIcon || resolvedBadgeIcon || 'zap';
    heroEl.className = toneCfg.heroBox;
    heroEl.innerHTML = typeof uiEmojiIcon === 'function'
      ? uiEmojiIcon(resolvedHero, 'w-5 h-5 shrink-0')
      : _shopIcon('zap', 'w-5 h-5 shrink-0');
  }
  if (txtEl) {
    if (allowHtml) txtEl.innerHTML = message || '';
    else txtEl.textContent = String(message || '');
  }

  if (actBtn) {
    actBtn.className = toneCfg.btn;
    actBtn.innerHTML = renderLabelWithIcon(actionText || _shopTr('تایید و ادامه', 'Continue'), 'check');
    actBtn.onclick = () => {
      const modal = document.getElementById('shopGuidanceModal');
      const card = modal?.querySelector('.modal-card');
      if (card) {
        card.style.transition = 'opacity 140ms cubic-bezier(0.4, 0, 0.2, 1), transform 140ms cubic-bezier(0.4, 0, 0.2, 1)';
        card.style.opacity = '0';
        card.style.transform = 'scale(0.96)';
        setTimeout(() => {
          closeModal('shopGuidanceModal');
          card.style.opacity = '';
          card.style.transform = '';
          card.style.transition = '';
          if (typeof onAction === 'function') onAction();
        }, 130);
      } else {
        closeModal('shopGuidanceModal');
        if (typeof onAction === 'function') onAction();
      }
    };
  }

  if (secBtn) {
    const isCancelBtn = secondaryText === 'انصراف' || secondaryText === 'Cancel';
    secBtn.innerHTML = renderLabelWithIcon(secondaryText, isCancelBtn ? 'cross' : null);
    secBtn.onclick = () => {
      closeModal('shopGuidanceModal');
      if (typeof onSecondary === 'function') onSecondary();
    };
  }

  openModal('shopGuidanceModal');
}
window.openShopGuidanceModal = openShopGuidanceModal;

let _purchaseInFlight = false;

async function executePurchase() {
  if (!currentPendingPlan || _purchaseInFlight) return;
  _purchaseInFlight = true;
  const { id: planId, price: planPrice, name: planName, isCustom, gb, days } = currentPendingPlan;
  const confirmBtn = document.getElementById('confirmPurchaseBtn');
  const origConfirmHtml = confirmBtn?.innerHTML || _renderConfirmPurchaseBtnHtml(_shopTr('تایید و خرید آنی', 'Confirm & Purchase Now'));

  const createNewWrap = document.getElementById('checkoutCreateNewWrap');
  const createNewCheck = document.getElementById('checkoutCreateNewCheck');
  const createNew = Boolean(
    createNewCheck?.checked && createNewWrap && !createNewWrap.classList.contains('hidden')
  );
  const customUsernameWrap = document.getElementById('checkoutCustomUsernameWrap');
  const customUsernameInput = document.getElementById('checkoutCustomUsernameInput');
  const isUsernameVisible = Boolean(customUsernameWrap && !customUsernameWrap.classList.contains('hidden'));
  const customUsername = isUsernameVisible ? (customUsernameInput?.value || '').trim() : '';
  if (isUsernameVisible && customUsername && !/^[a-zA-Z0-9_]{3,32}$/.test(customUsername)) {
    _purchaseInFlight = false;
    showToast(_shopTr('⚠️ نام کاربری باید بین 3 تا 32 کاراکتر (فقط حروف انگلیسی، اعداد و _) باشد.', '⚠️ Username must be 3-32 characters (letters, numbers, and _ only).'));
    hapticFeedback('error');
    customUsernameInput?.focus();
    return;
  }

  if (confirmBtn) {
    confirmBtn.disabled = true;
    confirmBtn.innerText = _shopTr('در حال ثبت خرید...', 'Processing purchase...');
  }

  const targetAccountId = createNew ? null : (window.currentAccountId || null);

  try {
    let res;
    if (isCustom) {
      res = await window.api.purchaseCustomPlan(
        gb,
        days,
        targetAccountId,
        currentPendingPlan.hwid_limit || 2,
        createNew,
        customUsername || null,
        currentPendingPlan.squad_uuid || null
      );
    } else {
      res = await window.api.purchase(
        planId,
        window.activeCoupon?.code || null,
        targetAccountId,
        createNew,
        customUsername || null
      );
    }

    if (res && res.ok) {
      closeModal('checkoutConfirmModal');
      showPurchaseModal(res, planName, planPrice);
      hapticFeedback('success');
      if (typeof syncUserDataWithApi === 'function') {
        syncUserDataWithApi(window.currentAccountId);
      }
    } else if (res?.is_timeout || res?.status === 408 || res?._status === 408) {
      closeModal('checkoutConfirmModal');
      showToast(_shopTr(
        '⏳ پاسخ سرور طول کشید؛ در حال بررسی نهایی وضعیت سفارش...',
        '⏳ Server response took longer than usual; checking order status...'
      ), 'sync', 4500);
      if (typeof syncUserDataWithApi === 'function') {
        syncUserDataWithApi(window.currentAccountId, { refresh: true });
      }
    } else {
      const errMsg = res?.data?.message || res?.message || _shopTr('خطا در ثبت خرید', 'Purchase failed');
      const errCode = res?.data?.error || res?.error;
      if (errCode === 'conflict' || res?.status === 409 || res?._status === 409) {
        showToast(`⏳ ${errMsg}`, 'sync');
      } else {
        showToast(`❌ ${errMsg}`, 'error');
      }
      hapticFeedback('error');
      if (errCode === 'username_invalid' || errCode === 'username_taken') {
        customUsernameInput?.focus();
      } else if (errCode === 'insufficient_balance') {
        closeModal('checkoutConfirmModal');
        const shortage = planPrice - (window.lastUserData?.user?.wallet_balance || 0);
        setTimeout(() => {
          if (typeof window.openTopupModal === 'function') window.openTopupModal(shortage > 0 ? shortage : null);
        }, 300);
      } else if (errCode === 'needs_account') {
        closeModal('checkoutConfirmModal');
        const switchBtn = document.getElementById('switchAccountBtn');
        if (switchBtn) {
          setTimeout(() => switchBtn.click(), 500);
        }
      }
    }
  } catch (err) {
    showToast(
      _shopTr('❌ اینترنت ناپایدار است؛ ثبت خرید انجام نشد.', '❌ Unstable connection; purchase could not complete.'),
      'error',
      6500,
      { actionLabel: _shopTr('تلاش مجدد', 'Retry'), onRetry: executePurchase }
    );
  } finally {
    _purchaseInFlight = false;
    if (confirmBtn) {
      confirmBtn.disabled = false;
      confirmBtn.innerHTML = origConfirmHtml;
    }
  }
}

function setupBuyButtons() {
  document.querySelectorAll('.buy-plan-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const planId = btn.getAttribute('data-id');
      const planPrice = parseInt(btn.getAttribute('data-price') || '0', 10);
      const planName = btn.getAttribute('data-name');
      const planTraffic = parseInt(btn.getAttribute('data-traffic') || '0', 10);
      const planDays = parseInt(btn.getAttribute('data-days') || '0', 10);
      const planBadge = (btn.getAttribute('data-badge') || '').toLowerCase().trim();
      const planSquad = (btn.getAttribute('data-squad') || '').trim();
      const planStrategy = (btn.getAttribute('data-strategy') || 'NO_RESET').trim().toUpperCase();
      let planFlags = [];
      try {
        const parsedFlags = JSON.parse(btn.getAttribute('data-flags') || '[]');
        if (Array.isArray(parsedFlags)) planFlags = parsedFlags;
      } catch (_) {}

      const planObj = {
        id: planId,
        price: planPrice,
        name: planName,
        traffic: planTraffic,
        days: planDays,
        badge: planBadge,
        squad_uuid: planSquad,
        traffic_strategy: planStrategy,
        flags: planFlags,
      };

      const cachedService = (window.lastUserData?.services || []).find(s => String(s.id) === String(planId));
      if (cachedService && cachedService.squad_uuid && !planObj.squad_uuid) {
        planObj.squad_uuid = cachedService.squad_uuid;
      }
      if (cachedService && Array.isArray(cachedService.flags) && cachedService.flags.length && !planObj.flags.length) {
        planObj.flags = cachedService.flags;
      }

      const isExtraTraffic = (planDays === 0 && planTraffic > 0) || planBadge === 'traffic';
      const isTimeOnly = (planTraffic === 0 && planDays > 0) || planBadge === 'time';
      const isFullPlan = !isExtraTraffic && !isTimeOnly;

      const sub = window.lastUserData?.active_sub || window.lastUserData?.active_subscription;
      const hasActiveSub = Boolean(window.lastUserData?.has_active_sub && sub && (sub.status === 'ACTIVE' || !sub.status));
      const daysLeft = Number(sub?.days_left ?? 0);
      const pctRemaining = Number(sub?.percent_remaining ?? 100);
      const safeDaysLeft = Math.max(0, daysLeft || 0);
      const safePctRemaining = Math.max(0, Math.min(100, Math.round(pctRemaining || 0)));

      // Rule 1: User has NO active subscription, but tries to buy traffic addon or time extension
      if (!hasActiveSub && (isExtraTraffic || isTimeOnly)) {
        openShopGuidanceModal({
          tone: 'rose',
          heroIcon: 'warning',
          title: _shopTr('اشتراک فعالی یافت نشد', 'No Active Subscription'),
          badgeText: _shopTr('نیازمند سرویس فعال', 'Active Plan Required'),
          message: _buildGuidanceCardContent({
            leadHtml: _shopTr(
              'بسته‌های افزایش حجم و افزایش زمان صرفاً به اشتراک‌های فعال اضافه می‌شوند. لطفاً ابتدا از تب «سرویس‌های کامل» یک اشتراک تهیه کنید.',
              'Data add-ons and time extensions only apply to active subscriptions. Please purchase a Full Plan first.'
            ),
            items: [{
              icon: 'shop',
              tone: 'rose',
              textHtml: _shopTr(
                'پس از فعال‌سازی اولین اشتراک، بسته‌های افزایشی بدون محدودیت برای شما در دسترس خواهند بود.',
                'Once you have an active subscription, add-ons can be applied anytime.'
              ),
            }],
          }),
          actionText: _shopTr('مشاهده سرویس‌های کامل', 'View Full Plans'),
          onAction: () => switchShopCategory('full'),
          allowHtml: true,
        });
        return;
      }

      const activeSquad = String(sub?.squad_uuid || '').trim().toLowerCase();
      const planSquadNorm = String(planObj.squad_uuid || '').trim().toLowerCase();
      const isServerSwitch = Boolean(
        hasActiveSub &&
        isFullPlan &&
        planSquadNorm &&
        (!activeSquad || planSquadNorm !== activeSquad)
      );
      const planNameLow = String(planObj.name || '').toLowerCase();
      const isIranServerPlan = planBadge === 'iran' || planNameLow.includes('ایران') || planNameLow.includes('iran');
      const isNonTunnelPlan = isFullPlan && _getFullPlanTier({
        ...planObj,
        description: cachedService?.description || planObj.description || '',
      }) === 'normal';
      const nonTunnelWarningItems = isNonTunnelPlan ? [{
        icon: 'warning',
        tone: 'amber',
        textHtml: _shopTr(
          'این بسته <b>بدون تانل اختصاصی</b> است؛ در صورت مشکل یا اختلال در اینترنت ممکن است کندی یا قطعی را احساس کنید.',
          'This plan has <b>no dedicated tunnel</b>; during internet disruptions you may experience slowdowns or disconnects.'
        ),
      }] : [];
      const safePlanTitle = formatPlanTitle(planObj.name, { iconPosition: 'left' });

      const openCheckoutOrIran = () => {
        if (isIranServerPlan) {
          openShopGuidanceModal({
            tone: 'emerald',
            heroIcon: 'globe',
            title: _shopTr('راهنمای سرویس سرور ایران', 'Iran Server Service Guide'),
            badgeText: _shopTr('🌍 ویژه هم‌وطنان خارج از کشور', '🌍 For Users Outside Iran'),
            message: _buildGuidanceCardContent({
              leadHtml: `
                <div class="flex items-center justify-between gap-2 mb-1.5">
                  <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border border-emerald-500/30 shrink-0">${_shopTr('IP ثابت ایران', 'Iran Static IP')}</span>
                  <span class="font-extrabold t-main truncate">${safePlanTitle}</span>
                </div>
                <p class="t-muted">${_shopTr('این سرویس دارای آی‌پی اختصاصی ایران است و ویژه دسترسی به سامانه‌های داخلی از خارج کشور طراحی شده است.', 'This service provides a dedicated Iranian IP built for accessing domestic Iranian services from abroad.')}</p>
              `,
              items: [
                {
                  icon: 'globe',
                  tone: 'emerald',
                  textHtml: _shopTr(
                    '<b>مناسب برای:</b> هم‌وطنان خارج از کشور جهت ورود بدون اختلال به بانک‌ها، درگاه‌ها و سایت‌های داخلی ایران.',
                    '<b>Designed for:</b> Users living outside Iran who need reliable access to Iranian banks, portals, and local platforms.'
                  ),
                },
                {
                  icon: 'warning',
                  tone: 'amber',
                  textHtml: _shopTr(
                    '<b>کاربران داخل ایران:</b> این بسته برای عبور از فیلترینگ مناسب نیست؛ برای استفاده در داخل ایران از سرورهای عادی یا تانل انتخاب کنید.',
                    '<b>Inside Iran Warning:</b> This plan is not intended for bypassing local restrictions; pick Global or Tunnel plans instead.'
                  ),
                },
              ],
            }),
            actionText: _shopTr('خارج از ایران هستم، ادامه', 'Outside Iran, Continue'),
            onAction: () => openCheckoutConfirmModal(planObj),
            secondaryText: _shopTr('انتخاب سرویس دیگر', 'Choose Another Plan'),
            onSecondary: () => switchShopCategory('full'),
            allowHtml: true,
          });
          return;
        }
        openCheckoutConfirmModal(planObj);
      };

      const proceedPurchaseFlow = () => {
        const isEn = _shopIsEn();

        // Restored Guidance 1: Important Server Category Switch Warning
        if (isServerSwitch) {
          openShopGuidanceModal({
            tone: 'amber',
            heroIcon: 'warning',
            title: _shopTr('هشدار مهم تغییر دسته سرور', 'Important Server Category Switch'),
            badgeText: _shopTr('⚠️ تغییر دسته سرور', '⚠️ Server Category Switch'),
            message: _buildGuidanceCardContent({
              leadHtml: `
                <div class="flex items-center justify-between gap-2 mb-1.5">
                  <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-600 dark:text-amber-300 border border-amber-500/30 shrink-0">${_shopTr('تغییر سرور', 'Cluster Switch')}</span>
                  <span class="font-extrabold t-main truncate">${safePlanTitle}</span>
                </div>
                <p class="t-muted">${_shopTr('بسته انتخابی روی دسته سروری متفاوت از اشتراک فعلی شما قرار دارد. پیش از تایید، نکات زیر را بررسی کنید:', 'The selected plan belongs to a different server category than your active subscription:')}</p>
              `,
              items: [
                {
                  icon: 'layers',
                  tone: 'amber',
                  textHtml: _shopTr(
                    'در صورت ارتقا روی اشتراک فعلی، <b>حجم و روزهای باقیمانده</b> بسته قبلی با بسته جدید جایگزین می‌شوند.',
                    'When updating your current account, <b>remaining data and days</b> are replaced by the new plan.'
                  ),
                },
                {
                  icon: 'link',
                  tone: 'emerald',
                  textHtml: _shopTr(
                    '<b>لینک اشتراک شما ثابت می‌ماند</b> و تمام تنظیمات متصل‌شده بدون تغییر ادامه می‌یابند.',
                    'Your <b>subscription link stays identical</b> — no need to re-import into your VPN apps.'
                  ),
                },
                {
                  icon: 'lightbulb',
                  tone: 'cyan',
                  textHtml: _shopTr(
                    'برای حفظ هم‌زمان اشتراک قبلی، در مرحله بعد گزینه <b>«خرید به عنوان اشتراک جدید»</b> را فعال کنید.',
                    'To keep both plans active separately, enable <b>“Create as New Subscription”</b> on the next step.'
                  ),
                },
                ...nonTunnelWarningItems,
              ],
            }),
            actionText: _shopTr('متوجه شدم، ادامه خرید', 'I Understand, Continue'),
            onAction: () => openCheckoutOrIran(),
            secondaryText: _shopTr('انصراف', 'Cancel'),
            allowHtml: true,
          });
          return;
        }

        // Rule 2: User has active subscription with plenty of days (> 3 days) and <= 25% traffic left
        if (hasActiveSub && daysLeft > 3 && isFullPlan && pctRemaining <= 25) {
          openShopGuidanceModal({
            tone: 'cyan',
            heroIcon: 'zap',
            title: _shopTr('پیشنهاد هوشمند خرید حجم', 'Smart Data Add-on Tip'),
            badgeText: _shopTr('⚡ صرفه‌جویی در هزینه', '⚡ Save Money'),
            message: _buildGuidanceCardContent({
              leadIcon: 'lightbulb',
              leadTone: 'amber',
              leadHtml: isEn
                ? `You still have <b class="t-accent">${safeDaysLeft} days</b> (${safePctRemaining}% data) left on your current plan! Buying a <b>Data Add-on</b> saves money and keeps your remaining validity days.`
                : `شما هنوز <b class="t-accent">${safeDaysLeft} روز</b> اعتبار (${safePctRemaining}٪ حجم باقیمانده) دارید! با خرید «بسته افزایش حجم»، هزینه کمتری می‌پردازید و روزهای باقیمانده شما حفظ می‌شوند.`,
              items: [{
                icon: 'zap',
                tone: 'cyan',
                textHtml: _shopTr(
                  'بسته‌های افزایش حجم مستقیماً به سقف ترافیک اشتراک فعلی اضافه شده و تاریخ انقضا را تغییر نمی‌دهند.',
                  'Data add-ons are added right onto your current quota without resetting expiry.'
                ),
              }],
            }),
            actionText: _shopTr('⚡ رفتن به بسته‌های افزایش حجم', '⚡ Go to Data Add-ons'),
            onAction: () => switchShopCategory('traffic'),
            secondaryText: _shopTr('ادامه خرید همین بسته', 'Continue with Full Plan'),
            onSecondary: () => openCheckoutOrIran(),
            allowHtml: true,
          });
          return;
        }

        // Restored Guidance 2: Active Service Notice on same server category
        if (hasActiveSub && isFullPlan) {
          openShopGuidanceModal({
            tone: 'sky',
            heroIcon: 'shield',
            title: _shopTr('شما یک اشتراک فعال دارید', 'You Have an Active Subscription'),
            badgeText: _shopTr('سرویس فعال دارید', 'Active Service'),
            message: _buildGuidanceCardContent({
              leadHtml: `
                <div class="flex items-center justify-between gap-2 mb-1.5">
                  <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-sky-500/15 text-sky-600 dark:text-sky-300 border border-sky-500/30 font-sans num-bidi shrink-0" dir="ltr">${safeDaysLeft}d · ${safePctRemaining}%</span>
                  <span class="font-extrabold t-main truncate">${safePlanTitle}</span>
                </div>
                <p class="t-muted">${_shopTr('هم‌اکنون یک سرویس فعال روی حساب شما روشن است. پیش از ثبت نهایی می‌توانید روش اعمال بسته را انتخاب کنید:', 'You currently have an active service. Review your purchase options below before confirming:')}</p>
              `,
              items: [
                {
                  icon: 'layers',
                  tone: 'sky',
                  textHtml: _shopTr(
                    'در پیش‌فاکتور بعدی می‌توانید همین سرویس را <b>تمدید / جایگزین</b> کنید یا با زدن تیک <b>«خرید اشتراک جدید»</b> یک اکانت جدا بسازید.',
                    'Next step lets you either <b>renew/replace</b> this plan or enable <b>“Create New Subscription”</b> for a separate account.'
                  ),
                },
                {
                  icon: 'zap',
                  tone: 'emerald',
                  textHtml: _shopTr(
                    'اگر فقط حجم یا زمان بیشتری می‌خواهید، بسته‌های افزایشی باقیمانده فعلی شما را نمی‌سوزانند.',
                    'Need only extra traffic or days? Add-ons preserve your remaining balance cleanly.'
                  ),
                },
                ...nonTunnelWarningItems,
              ],
            }),
            actionText: _shopTr('ادامه و ورود به پیش‌فاکتور', 'Proceed to Checkout'),
            onAction: () => openCheckoutOrIran(),
            secondaryText: _shopTr('مشاهده بسته‌های افزایش حجم', 'Browse Data Add-ons'),
            onSecondary: () => switchShopCategory('traffic'),
            allowHtml: true,
          });
          return;
        }

        // Rule 3: User has active subscription with low time (<= 3 days), but they clicked on a Traffic Addon
        if (hasActiveSub && daysLeft <= 3 && isExtraTraffic) {
          openShopGuidanceModal({
            tone: 'amber',
            heroIcon: 'clock',
            title: _shopTr('هشدار پایان اعتبار زمانی', 'Low Remaining Validity'),
            badgeText: _shopTr('تمدید سرویس کامل', 'Renew Full Plan'),
            message: _buildGuidanceCardContent({
              leadIcon: 'clock',
              leadTone: 'amber',
              leadHtml: isEn
                ? `Only <b class="t-warn">${safeDaysLeft} days</b> remain on your subscription! A Data Add-on does not extend expiry time, and unused data expires when time runs out.`
                : `تنها <b class="t-warn">${safeDaysLeft} روز</b> از اعتبار زمانی اشتراک شما باقی مانده است! بسته افزایش حجم زمان را تمدید نمی‌کند و با اتمام زمان، حجم باقیمانده منقضی می‌شود.`,
              items: [{
                icon: 'calendar',
                tone: 'amber',
                textHtml: _shopTr(
                  'پیشنهاد می‌کنیم برای دریافت هم‌زمان حجم و زمان تازه، از بخش «سرویس‌های کامل» تمدید کنید.',
                  'We recommend renewing via a Full Plan so both your validity days and data quota refresh.'
                ),
              }],
            }),
            actionText: _shopTr('تمدید دوره کامل', 'Renew Full Plan'),
            onAction: () => switchShopCategory('full'),
            secondaryText: _shopTr('ادامه خرید بسته حجم', 'Continue Data Add-on'),
            onSecondary: () => openCheckoutConfirmModal(planObj),
            allowHtml: true,
          });
          return;
        }

        // Default: check Iran notice or proceed to checkout
        openCheckoutOrIran();
      };

      proceedPurchaseFlow();
    });
  });
}

async function showPurchaseModal(res, fallbackPlanName, fallbackPlanPrice) {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'commerce_modals');
  }
  window.lastPurchaseOrderId = res?.order_id || null;
  const isEn = _shopIsEn();
  const moneyUnit = _shopTr('تومان', 'Toman');
  const pModal = document.getElementById('purchaseSuccessModal');
  if (!pModal) {
    showToast(_shopTr('🎉 خرید شما با موفقیت انجام شد!', '🎉 Your purchase succeeded!'));
    return;
  }

  const sNameEl = document.getElementById('psvcName');
  const sIconEl = document.getElementById('psvcIcon');
  const sTrafEl = document.getElementById('psvcTraffic');
  const sDaysEl = document.getElementById('psvcDays');
  const sUserEl = document.getElementById('psvcUser');
  const sPriceEl = document.getElementById('psvcPrice');
  const sBalEl = document.getElementById('psvcNewBalance');
  const sSubEl = document.getElementById('psvcSubDisplay');

  let rawName = (res.service_name || fallbackPlanName || '').trim();
  if (rawName.includes('بسته دلخواه')) {
    rawName = _shopTr('بسته دلخواه', 'Custom Plan');
  }
  const emojiMatch = rawName.match(/^(?:[\u{1F1E6}-\u{1F1FF}]{2}|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\u2600-\u27BF]|\p{Emoji_Presentation}|\p{Extended_Pictographic})/u);
  if (emojiMatch) {
    const emoji = emojiMatch[0];
    const cleanName = rawName.replace(emoji, '').trim();
    if (sNameEl) sNameEl.innerText = cleanName;
    if (sIconEl) sIconEl.innerHTML = typeof uiEmojiIcon === 'function' ? uiEmojiIcon(emoji, 'w-7 h-7') : emoji;
  } else {
    if (sNameEl) sNameEl.innerText = rawName;
    const isResExtraTraffic = (Number(res.duration_days) === 0 && Number(res.traffic_gb) > 0);
    const isResExtraTime = (Number(res.traffic_gb) === 0 && Number(res.duration_days) > 0);
    let fallbackIcon = 'package';
    if (isResExtraTraffic || rawName.includes('حجم')) fallbackIcon = 'zap';
    else if (isResExtraTime || rawName.includes('زمان') || rawName.includes('روز')) fallbackIcon = 'clock';
    if (sIconEl) sIconEl.innerHTML = typeof uiIcon === 'function' ? uiIcon(fallbackIcon, 'w-7 h-7') : '📦';
  }

  const isResExtraTraffic = (Number(res.duration_days) === 0 && Number(res.traffic_gb) > 0);
  const isResExtraTime = (Number(res.traffic_gb) === 0 && Number(res.duration_days) > 0);

  if (sTrafEl) {
    if (isResExtraTime) {
      sTrafEl.innerText = _shopTr('بدون تغییر حجم فعلی', 'Keep current data');
    } else {
      sTrafEl.innerText = fmtTraffic(res.traffic_gb, { html: false });
    }
  }

  if (sDaysEl) {
    if (isResExtraTraffic) {
      sDaysEl.innerText = _shopTr('هم‌گام با انقضای فعلی', 'Synced with current expiry');
    } else if (Number(res.duration_days) > 0) {
      sDaysEl.innerText = isEn ? `${res.duration_days} days` : `${res.duration_days} روز`;
    } else {
      sDaysEl.innerText = _shopTr('نامحدود روز', 'Unlimited days');
    }
  }
  if (sUserEl) sUserEl.innerText = res.panel_username || (window.lastUserData?.active_sub?.username || _shopTr('کاربر', 'User'));
  if (sPriceEl) sPriceEl.innerText = _shopMoneyParts(res.effective_price ?? fallbackPlanPrice).fullText;
  if (sBalEl) sBalEl.innerText = _shopMoneyParts(res.new_balance || 0).fullText;

  const subUrl = res.subscription_url || window.lastUserData?.active_sub?.subscription_url || '';
  if (sSubEl) sSubEl.innerText = subUrl || _shopTr('لینک اشتراک در داشبورد ثبت گردید.', 'Subscription link is available in Dashboard.');

  const squadNoticeBox = document.getElementById('psvcSquadNoticeBox');
  if (squadNoticeBox) {
    if (res.squad_changed) {
      squadNoticeBox.classList.remove('hidden');
    } else {
      squadNoticeBox.classList.add('hidden');
    }
  }

  const copyBtn = document.getElementById('psvcCopyBtn');
  if (copyBtn) {
    copyBtn.onclick = () => {
      if (subUrl) copyToClipboard(subUrl, _shopTr('📋 لینک اشتراک در کلیپ‌بورد کپی شد.', '📋 Subscription link copied.'));
    };
  }

  const openBtn = document.getElementById('psvcOpenBtn');
  if (openBtn) {
    openBtn.onclick = () => {
      if (subUrl) {
        if (window.Telegram?.WebApp?.openLink) {
          try { window.Telegram.WebApp.openLink(subUrl); } catch(e) { window.openExternalUrl ? window.openExternalUrl(subUrl) : window.open(subUrl, '_blank', 'noopener,noreferrer'); }
        } else {
          window.openExternalUrl ? window.openExternalUrl(subUrl) : window.open(subUrl, '_blank', 'noopener,noreferrer');
        }
      }
    };
  }

  const handleClose = () => {
    closeModal('purchaseSuccessModal');
    window.activeCoupon = null;
    const cInput = document.getElementById('couponInput');
    if (cInput) cInput.value = '';
    const cBtn = document.getElementById('applyCouponBtn');
    if (cBtn) {
      cBtn.disabled = false;
      cBtn.innerHTML = `<span class="inline-flex items-center gap-1">${_shopIcon('zap', 'w-3.5 h-3.5 shrink-0 inline-block brightness-0 invert')}<span>${_shopTr('اعمال', 'Apply')}</span></span>`;
      cBtn.className = 'btn btn-primary text-xs font-semibold px-4 py-2 rounded-lg shadow shrink-0';
    }
    if (window.lastUserData) renderShopPlans(window.lastUserData);
    if (typeof syncUserDataWithApi === 'function') syncUserDataWithApi(window.currentAccountId);
    const dashNav = document.querySelector('.nav-btn[data-tab="tab-dashboard"]');
    dashNav?.click();
  };

  const closeSuccessBtn = document.getElementById('psvcCloseBtn');
  if (closeSuccessBtn) closeSuccessBtn.onclick = handleClose;
  const psvcTopCloseBtn = document.getElementById('psvcTopCloseBtn');
  if (psvcTopCloseBtn) psvcTopCloseBtn.onclick = handleClose;

  const invoiceBtn = document.getElementById('psvcInvoiceBtn');
  if (invoiceBtn) {
    invoiceBtn.onclick = () => {
      const orderId = res.order_id || (window.lastUserData?.transactions?.[0]?.id);
      if (orderId && window.openInvoiceModal) {
        window.openInvoiceModal(orderId, 'order');
      } else {
        showToast(_shopTr('فاکتور این سفارش در بخش کیف پول ثبت گردید.', 'Invoice saved in your Wallet history.'));
      }
    };
  }

  openModal('purchaseSuccessModal');
  if (pModal && typeof window.launchCelebrationConfetti === 'function') {
    window.launchCelebrationConfetti(pModal);
  }
  if (typeof window.playSubtleSound === 'function') {
    window.playSubtleSound('success');
  }
}

let _lastShopToastTime = 0;
function showShopGuidanceToast() {
  const now = Date.now();
  if (now - _lastShopToastTime < 3500) return;
  _lastShopToastTime = now;
  if (typeof showToast === 'function') {
    showToast(
      _shopTr(
        '💡 جهت شروع، یکی از سرویس‌های کامل را انتخاب فرمایید.\n(در صورت کندی اینترنت، بسته‌های تانل اختصاصی پیشنهاد می‌شود)',
        '💡 Start by choosing one of our Full Plans.\n(If your network is slow, try our Dedicated Tunnel plans.)'
      ),
      'info',
      4500
    );
  }
}
window.showShopGuidanceToast = showShopGuidanceToast;

window.goToWalletPayLinks = async function () {
  closeModal('checkoutConfirmModal');
  if (typeof window.switchTab === 'function') {
    await window.switchTab('tab-wallet');
  }
  await window.loadWalletPayLinks?.(true);
  setTimeout(() => {
    document.getElementById('walletPayLinksCard')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, 120);
};

window.renderShopPlans = renderShopPlans;
window.setupCouponInput = setupCouponInput;
window.openCheckoutConfirmModal = openCheckoutConfirmModal;
