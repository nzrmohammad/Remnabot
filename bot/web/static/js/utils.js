/**
 * RemnaStore Pro - Core DRY Utilities
 */

function _utilsIsEn() {
  return typeof window !== 'undefined' && (Boolean(window.isAppEn?.()) || window.getAppLanguage?.() === 'en');
}
function _utilsTr(fa, en) {
  if (typeof window !== 'undefined' && typeof window.trText === 'function') {
    return window.trText(fa, en);
  }
  return _utilsIsEn() ? en : fa;
}

// Robust HTML escaping to prevent XSS injection
function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}
if (typeof window !== 'undefined') {
  window.escapeHtml = escapeHtml;
}

// Toast notification utility with Clean Code auto-icon injection & DRY type handling
const _featureScriptPromises = new Map();
const _featureLoadHooks = new Map();
const _lazyStubFns = new WeakSet();

const _ACTION_LAZY_MODULES = {
  openLuckyWheel: 'wheel',
  closeWheelResultModal: 'wheel',
  openSpeedTestModal: 'speedtest',
  closeSpeedTestModal: 'speedtest',
  openSpeedResultsModal: 'speedtest',
  closeSpeedResultsModal: 'speedtest',
  startSpeedTest: 'speedtest',
  stopSpeedTest: 'speedtest',
  toggleSpeedTest: 'speedtest',
  _retestSpeed: 'speedtest',
  openPrivacyCheckModal: 'privacy_check',
  closePrivacyCheckModal: 'privacy_check',
  runPrivacyCheck: 'privacy_check',
  openStoryCard: 'story',
  switchShopCategory: 'shop',
  purchaseCustomPlan: 'shop',
  applyCustomPlanPreset: 'shop',
  applyCouponCodeDirectly: 'shop',
  openShopGuidanceModal: 'shop',
  openCheckoutConfirmModal: 'shop',
  openTopupModal: 'wallet',
  closeTopupModal: 'wallet',
  openWalletCurrencyModal: 'wallet',
  closeWalletCurrencyModal: 'wallet',
  selectWalletCurrency: 'wallet',
  cycleWalletCurrency: 'wallet',
  toggleWalletCardView: 'wallet',
  toggleSoundFx: 'wallet',
  setUserWalletCardColor: 'wallet',
  flipUserWalletCard: 'wallet',
  flipBluCard: 'wallet',
  copyUserCardId: 'wallet',
  createCardAutoInvoice: 'wallet',
  checkCardAutoStatus: 'wallet',
  cancelCardAutoInvoice: 'wallet',
  copyCardNumber: 'wallet',
  copyCardAutoAmount: 'wallet',
  toggleManualReceiptUpload: 'wallet',
  toggleTopupGatewayWarning: 'wallet',
  cancelCryptoInvoice: 'wallet',
  openCryptoInvoiceSupport: 'wallet',
  openGiftModal: 'gift_invoice',
  toggleWalletPayLinksExpand: 'wallet',
  closeGiftModal: 'gift_invoice',
  switchGiftModalTab: 'gift_invoice',
  openGiftServiceSelectModal: 'gift_invoice',
  closeGiftServiceSelectModal: 'gift_invoice',
  selectGiftService: 'gift_invoice',
  setGiftType: 'gift_invoice',
  setGiftDeliveryType: 'gift_invoice',
  setGiftBalancePreset: 'gift_invoice',
  updateGiftCostDisplay: 'gift_invoice',
  submitCreateGift: 'gift_invoice',
  copyGiftShareLink: 'gift_invoice',
  copyGiftCode: 'gift_invoice',
  submitClaimVoucher: 'gift_invoice',
  openInvoiceModal: 'gift_invoice',
  closeInvoiceModal: 'gift_invoice',
  downloadInvoiceShareCard: 'gift_invoice',
  downloadPurchaseSuccessCard: 'gift_invoice',
  sendCurrentInvoiceTelegram: 'gift_invoice',
  printCurrentInvoice: 'gift_invoice',
  updateMonthlyReportView: 'reports_hub',
  openMonthlyWrappedModal: 'reports_hub',
  shareMonthlyWrapped: 'reports_hub',
  copyMonthlyWrapped: 'reports_hub',
  switchUserLeaderboardPeriod: 'reports_hub',
  navigateUserLbMonth: 'reports_hub',
  switchUserLbWeek: 'reports_hub',
  switchUserPeakHoursMode: 'reports_hub',
  renderUserLeaderboard: 'reports_hub',
  copyActiveCoupon: 'reports_hub',
  openBirthdayModal: 'profile_modals',
  closeBirthdayModal: 'profile_modals',
  switchBdayPickerTab: 'profile_modals',
  selectBdayItem: 'profile_modals',
  saveBirthday: 'profile_modals',
  openAlertPickerModal: 'profile_modals',
  closeAlertThresholdModal: 'profile_modals',
  selectAlertSetting: 'profile_modals',
  openBirthdayCountdownModal: 'profile_modals',
  closeBirthdayCountdownModal: 'profile_modals',
  openMembershipModal: 'profile_modals',
  closeMembershipModal: 'profile_modals',
  openExpiryCountdownModal: 'profile_modals',
  closeExpiryCountdownModal: 'profile_modals',
  openLoyaltyModal: 'profile_modals',
  closeLoyaltyModal: 'profile_modals',
  openKillAllSessionsModal: 'profile_modals',
  closeKillAllSessionsModal: 'profile_modals',
  confirmKillAllSessions: 'profile_modals',
  openKillSingleDeviceModal: 'profile_modals',
  closeKillSingleDeviceModal: 'profile_modals',
  confirmKillSingleDevice: 'profile_modals',
  showProfileBadgeDetail: 'app_account_tools',
  switchServicesSubtab: 'admin_plans',
  switchFinanceSubtab: 'admin_finance',
};

const _ADMIN_ACTIONS_LAZY_MODULES = {
  applyLiveCryptoRates: 'admin_finance',
  applyWalletModification: 'admin_finance',
  closeCryptoRatesModal: 'admin_finance',
  openCryptoRatesModal: 'admin_finance',
  closeReceiptPhotoModal: 'admin_finance',
  closeWalletModal: 'admin_finance',
  openWalletModal: 'admin_finance',
  refreshLiveCryptoRates: 'admin_finance',
  handleTopup: 'admin_finance',
  applySpecificRate: 'admin_finance',
  openReceiptImageModal: 'admin_finance',
  showReceiptInfoModal: 'admin_finance',
  openUserChat: 'admin_finance',
  exportAccountingCsv: 'admin_finance',
  openCsvKindModal: 'admin_finance',
  closeCsvKindModal: 'admin_finance',
  selectCsvKind: 'admin_finance',
  openCsvDaysModal: 'admin_finance',
  closeCsvDaysModal: 'admin_finance',
  selectCsvDays: 'admin_finance',
  closeBatchVoucherModal: 'admin_plans',
  closeCouponModal: 'admin_plans',
  closeCouponUsagesModal: 'admin_plans',
  closeDeleteCouponModal: 'admin_plans',
  closeDeletePlanModal: 'admin_plans',
  closePlanBadgePickerModal: 'admin_plans',
  closePlanModal: 'admin_plans',
  closePlanSquadPickerModal: 'admin_plans',
  copyBatchCodes: 'admin_plans',
  executeDeleteCoupon: 'admin_plans',
  executeDeletePlan: 'admin_plans',
  filterPlans: 'admin_plans',
  generateBatchVouchers: 'admin_plans',
  openBatchVoucherModal: 'admin_plans',
  openCouponModal: 'admin_plans',
  openPlanBadgePickerModal: 'admin_plans',
  openPlanModal: 'admin_plans',
  openPlanSquadPickerModal: 'admin_plans',
  saveCoupon: 'admin_plans',
  savePlan: 'admin_plans',
  setPlanType: 'admin_plans',
  movePlan: 'admin_plans',
  duplicatePlan: 'admin_plans',
  togglePlan: 'admin_plans',
  selectPlanBadge: 'admin_plans',
  toggleCoupon: 'admin_plans',
  applyUserModification: 'admin_users',
  clearSelectedUsers: 'admin_users',
  closeBulkStatusPickerModal: 'admin_users',
  closeBulkUsersModal: 'admin_users',
  closeCreateUserModal: 'admin_users',
  closeDeleteUserModal: 'admin_users',
  closeHwidModal: 'admin_users',
  closeModifyModal: 'admin_users',
  closePlanPickerModal: 'admin_users',
  closeSquadPickerModal: 'admin_users',
  closeSubModal: 'admin_users',
  closeTrialModal: 'admin_users',
  closeUserProfileModal: 'admin_users',
  confirmDeleteSingleUser: 'admin_users',
  confirmRegenerateSub: 'admin_users',
  confirmResetTrial: 'admin_users',
  copySubLink: 'admin_users',
  killSessionsFromModal: 'admin_users',
  onBulkTargetChange: 'admin_users',
  onUsernameInput: 'admin_users',
  openBulkStatusPickerModal: 'admin_users',
  openBulkUsersModal: 'admin_users',
  openCreateUserModal: 'admin_users',
  openHwidModal: 'admin_users',
  openModifyUser: 'admin_users',
  openPlanPickerModal: 'admin_users',
  openSquadPickerModal: 'admin_users',
  openSubModal: 'admin_users',
  openTrialModal: 'admin_users',
  openUserProfileModal: 'admin_users',
  saveUserProfileEdit: 'admin_users',
  selectAllVisibleUsers: 'admin_users',
  selectBulkStatus: 'admin_users',
  selectCreateUserPlan: 'admin_users',
  setBulkActionType: 'admin_users',
  setModifyDays: 'admin_users',
  setModifyTraffic: 'admin_users',
  submitBulkUsersAction: 'admin_users',
  submitCreateUser: 'admin_users',
  switchDeviceModalTab: 'admin_users',
  toggleUserProfileEdit: 'admin_users',
  toggleUserSelect: 'admin_users',
  toggleUserSelectMode: 'admin_users',
  _openUserOrSelect: 'admin_users',
};

const _htmlPartialPromises = new Map();
const _loadedHtmlPartials = new Set();
const _partialLoadHooks = new Map();
const _modalPartialMap = new Map();
const _actionPartialMap = new Map();

function _getAssetVersionMeta() {
  if (typeof document === 'undefined') return { isDist: false, verSuffix: '' };
  const refScript = document.querySelector('script[src*="/static/js/"]');
  const refSrc = String(refScript?.getAttribute('src') || '');
  const refLink = !refSrc ? document.querySelector('link[href*="/static/"]') : null;
  const refHref = refSrc || String(refLink?.getAttribute('href') || '');
  const isDist = refSrc.includes('/static/js/dist/');
  const verMatch = refHref.match(/\?v=([a-zA-Z0-9_.-]+)/);
  return { isDist, verSuffix: verMatch ? `?v=${verMatch[1]}` : '' };
}

function registerFeatureOnLoad(featureName, fn) {
  if (featureName && typeof fn === 'function') {
    _featureLoadHooks.set(featureName, fn);
  }
}

function registerPartialOnLoad(partialKey, fn) {
  if (!partialKey || typeof fn !== 'function') return;
  const list = _partialLoadHooks.get(partialKey) || [];
  list.push(fn);
  _partialLoadHooks.set(partialKey, list);
  if (_loadedHtmlPartials.has(partialKey)) {
    try { fn(); } catch (e) { console.warn('[partial] Hook failed for', partialKey, e); }
  }
}

function registerModalPartials(scope, partialToModalsMap = {}, actionToPartialMap = null) {
  if (!scope) return;
  for (const [partialName, modalIds] of Object.entries(partialToModalsMap || {})) {
    for (const mId of (modalIds || [])) {
      if (mId) _modalPartialMap.set(mId, { scope, name: partialName });
    }
  }
  if (actionToPartialMap && typeof actionToPartialMap === 'object') {
    for (const [actName, partialName] of Object.entries(actionToPartialMap)) {
      if (actName && partialName) _actionPartialMap.set(actName, { scope, name: partialName });
    }
  }
}

function ensureHtmlPartial(scope, name, mountTargetId = null) {
  const cleanScope = scope === 'admin' ? 'admin' : (scope === 'app' ? 'app' : '');
  const cleanName = String(name || '').replace(/[^a-z0-9_]/g, '');
  if (!cleanScope || !cleanName || typeof document === 'undefined' || typeof fetch !== 'function') {
    return Promise.resolve();
  }
  const key = `${cleanScope}/${cleanName}`;
  if (_loadedHtmlPartials.has(key)) return Promise.resolve();
  if (_htmlPartialPromises.has(key)) return _htmlPartialPromises.get(key);

  const { verSuffix } = _getAssetVersionMeta();
  const url = `/partials/${cleanScope}/${cleanName}.html${verSuffix}`;
  const promise = fetch(url, { credentials: 'same-origin' })
    .then((resp) => {
      if (!resp.ok) throw new Error(`HTTP ${resp.status} loading partial ${key}`);
      return resp.text();
    })
    .then((html) => {
      const tpl = document.createElement('template');
      tpl.innerHTML = html;
      const mountEl = (mountTargetId ? document.getElementById(mountTargetId) : null)
        || document.getElementById(cleanScope === 'admin' ? 'adminModalsMount' : 'appModalsMount')
        || document.body;
      let styleTarget = mountEl;
      if (mountTargetId && mountEl && mountEl.getAttribute('data-partial-replace') === '1') {
        const wasHidden = mountEl.classList.contains('hidden');
        const firstEl = tpl.content.firstElementChild;
        if (firstEl) firstEl.classList.toggle('hidden', wasHidden);
        mountEl.replaceWith(tpl.content);
        styleTarget = firstEl || document.getElementById(mountTargetId) || document.body;
      } else {
        Array.from(tpl.content.children).forEach((child) => {
          if (child.id && document.getElementById(child.id)) child.remove();
        });
        mountEl.appendChild(tpl.content);
      }
      _loadedHtmlPartials.add(key);
      applyDataStyles(styleTarget);
      if (typeof window !== 'undefined' && typeof window.applyIconPackToRoot === 'function') {
        window.applyIconPackToRoot(styleTarget);
      }
      if (window.getAppLanguage?.() === 'en' && typeof window.applyAppLocale === 'function') {
        window.applyAppLocale('en');
      }
      const hooks = _partialLoadHooks.get(key) || [];
      for (const hookFn of hooks) {
        try { hookFn(); } catch (e) { console.warn('[partial] Hook failed for', key, e); }
      }
    })
    .catch((err) => {
      _htmlPartialPromises.delete(key);
      throw err;
    });

  _htmlPartialPromises.set(key, promise);
  return promise;
}

function ensureModalReady(modalId) {
  if (!modalId || typeof document === 'undefined') return Promise.resolve(false);
  if (document.getElementById(modalId)) return Promise.resolve(true);
  const spec = _modalPartialMap.get(modalId);
  if (!spec) return Promise.resolve(false);
  return ensureHtmlPartial(spec.scope, spec.name, spec.mountId || null).then(() => Boolean(document.getElementById(modalId)));
}

function bindLazyGlobal(featureName, fnName, onLoaded = null, partialSpec = null) {
  if (onLoaded) registerFeatureOnLoad(featureName, onLoaded);
  if (typeof window === 'undefined' || typeof window[fnName] === 'function') return;
  const stub = async function (...args) {
    const tasks = [ensureFeatureScript(featureName)];
    if (partialSpec && partialSpec.scope && partialSpec.name) {
      tasks.push(ensureHtmlPartial(partialSpec.scope, partialSpec.name, partialSpec.mountId || null));
    }
    await Promise.all(tasks);
    const realFn = window[fnName];
    if (typeof realFn === 'function' && realFn !== stub) {
      return realFn.apply(this, args);
    }
  };
  _lazyStubFns.add(stub);
  window[fnName] = stub;
}

function ensureFeatureScript(featureName) {
  const clean = String(featureName || '').replace(/[^a-zA-Z0-9_-]/g, '');
  if (!clean || typeof document === 'undefined') return Promise.resolve();
  if (_featureScriptPromises.has(clean)) return _featureScriptPromises.get(clean);

  const { isDist, verSuffix } = _getAssetVersionMeta();
  const srcUrl = isDist ? `/static/js/dist/${clean}.min.js${verSuffix}` : `/static/js/${clean}.js${verSuffix}`;

  const runHook = () => {
    const hook = _featureLoadHooks.get(clean);
    if (typeof hook === 'function') {
      try { hook(); } catch (e) { console.warn('[lazy] Hook failed for', clean, e); }
    }
  };

  let _res;
  let _rej;
  const promise = new Promise((resolve, reject) => {
    _res = resolve;
    _rej = reject;
  });
  _featureScriptPromises.set(clean, promise);

  const existing = document.querySelector(`script[src*="/${clean}."][src*=".js"]`);
  if (existing) {
    if (existing.dataset.loaded === '1') {
      runHook();
      _res();
    } else {
      existing.addEventListener('load', () => { existing.dataset.loaded = '1'; runHook(); _res(); }, { once: true });
      existing.addEventListener('error', (err) => { _featureScriptPromises.delete(clean); _rej(err); }, { once: true });
    }
    return promise;
  }
  const s = document.createElement('script');
  s.src = srcUrl;
  s.async = true;
  s.onload = () => { s.dataset.loaded = '1'; runHook(); _res(); };
  s.onerror = (err) => { _featureScriptPromises.delete(clean); _rej(err); };
  document.head.appendChild(s);
  return promise;
}
if (typeof window !== 'undefined') {
  window.ensureFeatureScript = ensureFeatureScript;
  window.registerFeatureOnLoad = registerFeatureOnLoad;
  window.bindLazyGlobal = bindLazyGlobal;
  window.ensureHtmlPartial = ensureHtmlPartial;
  window.ensureModalReady = ensureModalReady;
  window.registerModalPartials = registerModalPartials;
  window.registerPartialOnLoad = registerPartialOnLoad;
  window._LAZY_STUB_FNS = _lazyStubFns;
  window._ACTION_LAZY_MAP = _ACTION_LAZY_MODULES;
  window._ADMIN_ACTION_LAZY_MAP = _ADMIN_ACTIONS_LAZY_MODULES;
}

let _appToastTimer = null;
let _appToastRaf = null;
function _cancelToastSchedule() {
  if (_appToastTimer) {
    clearTimeout(_appToastTimer);
    _appToastTimer = null;
  }
  if (_appToastRaf && typeof cancelAnimationFrame === 'function') {
    cancelAnimationFrame(_appToastRaf);
    _appToastRaf = null;
  }
}

function showToast(msg, typeOrDuration = 3200, duration = 3200, options = null) {
  let toast = document.getElementById('appToast');
  const isNewToast = !toast;
  if (!toast) {
    toast = document.createElement('div');
    toast.id = 'appToast';
    toast.setAttribute('role', 'status');
    toast.setAttribute('aria-live', 'assertive');
    toast.dir = 'rtl';
    document.body.appendChild(toast);
  }
  const hasAction = Boolean(options && typeof options.onRetry === 'function');
  toast.className = `fixed top-6 left-1/2 z-[100] modal-card t-main px-4 sm:px-6 py-3 rounded-xl shadow-2xl text-xs sm:text-[13px] font-semibold text-center ${hasAction ? 'pointer-events-auto' : 'pointer-events-none'} w-full max-w-lg leading-relaxed flex items-center justify-center gap-2.5 border box-border`;
  _cancelToastSchedule();
  let delay = 3200;
  let type = null;
  if (typeof typeOrDuration === 'string') {
    type = typeOrDuration;
    if (typeof duration === 'number' && duration > 0) delay = duration;
  } else if (typeof typeOrDuration === 'number' && !isNaN(typeOrDuration) && typeOrDuration > 0) {
    delay = typeOrDuration;
  }

  let text = String(msg || '').trim();

  // Clean Code & DRY: Auto-detect toast type from leading emoji prefixes and strip them
  if (!type) {
    if (/^[✅✔🎉]/u.test(text)) {
      type = 'success';
      text = text.replace(/^[✅✔🎉]\s*/u, '');
    } else if (/^[❌✖🚫]/u.test(text)) {
      type = 'error';
      text = text.replace(/^[❌✖🚫]\s*/u, '');
    } else if (/^[⚠️⚡]/u.test(text)) {
      type = 'warning';
      text = text.replace(/^[⚠️⚡]\s*/u, '');
    } else if (/^[📋]/u.test(text)) {
      type = 'copy';
      text = text.replace(/^[📋]\s*/u, '');
    } else if (/^[🔄⏳]/u.test(text)) {
      type = 'sync';
      text = text.replace(/^[🔄⏳]\s*/u, '');
    } else if (/^[🔒🔐]/u.test(text)) {
      type = 'lock';
      text = text.replace(/^[🔒🔐]\s*/u, '');
    } else if (/^[📢🔔]/u.test(text)) {
      type = 'info';
      text = text.replace(/^[📢🔔]\s*/u, '');
    }
  }

  // Strip any orphan broken surrogates to prevent rendering missing glyph/tofu boxes
  text = text.replace(/[\uD800-\uDFFF]/g, '').trim();
  if (typeof window !== 'undefined' && typeof window.translateUiPhrase === 'function') {
    text = window.translateUiPhrase(text);
  }
  if (toast) {
    toast.dir = _utilsIsEn() ? 'ltr' : 'rtl';
  }

  const iconNameMap = {
    success: 'check',
    error: 'cross',
    warning: 'warning',
    copy: 'copy',
    sync: 'recycle',
    lock: 'lock_shield',
    info: 'bell',
  };

  const borderClassMap = {
    success: 'border-emerald-500/30',
    error: 'border-rose-500/30',
    warning: 'border-amber-500/30',
    copy: 'border-blue-500/30',
    sync: 'border-cyan-500/30',
    lock: 'border-purple-500/30',
    info: 'border-sky-500/30',
  };

  let iconHtml = '';
  if (type && iconNameMap[type] && typeof uiIcon === 'function') {
    iconHtml = uiIcon(iconNameMap[type], 'w-4 h-4 shrink-0 inline-block');
    const borderCls = borderClassMap[type];
    if (borderCls) {
      toast.classList.add(borderCls);
    }
  }

  const actionBtnHtml = hasAction
    ? `<button type="button" id="appToastActionBtn" class="shrink-0 px-2.5 py-1 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-500/40 t-accent font-bold text-[11px] transition active:scale-95 whitespace-nowrap">${escapeHtml(options.actionLabel || _utilsTr('تلاش مجدد', 'Retry'))}</button>`
    : '';
  toast.innerHTML = `${iconHtml}<span class="flex-1 text-center text-xs sm:text-[13px] leading-relaxed font-sans whitespace-pre-line">${escapeHtml(text)}</span>${actionBtnHtml}`;
  if (hasAction) {
    const actBtn = toast.querySelector ? toast.querySelector('#appToastActionBtn') : null;
    if (actBtn) {
      actBtn.addEventListener('click', () => {
        dismissToast();
        try { options.onRetry(); } catch (_) {}
      }, { once: true });
    }
  }
  if (isNewToast && toast.offsetHeight >= 0) {
    // Force layout flush so the initial translated frame paints before transitioning in
  }
  const reveal = () => {
    toast.classList.add('toast-visible');
    _appToastTimer = setTimeout(() => {
      toast.classList.remove('toast-visible');
      _appToastTimer = null;
    }, delay);
  };
  if (typeof requestAnimationFrame === 'function') {
    _appToastRaf = requestAnimationFrame(() => {
      _appToastRaf = requestAnimationFrame(() => {
        _appToastRaf = null;
        reveal();
      });
    });
  } else {
    reveal();
  }
}

function dismissToast() {
  const toast = document.getElementById('appToast');
  if (!toast) return;
  _cancelToastSchedule();
  toast.classList.remove('toast-visible');
}
if (typeof window !== 'undefined') {
  window.dismissToast = dismissToast;
}

// Centralized Single Source of Truth (SSOT) for User Subscription Status Badges
function renderUserStatusBadge(u, options = {}) {
  const iconOnly = Boolean(options && options.iconOnly);
  const outlineOnly = Boolean(options && options.outlineOnly);
  const OUTLINE_CLS = {
    'badge-success': 'border-emerald-500/45 text-emerald-500',
    'badge-warn': 'border-amber-500/45 text-amber-500',
    'badge-danger': 'border-rose-500/45 text-rose-500',
    'badge-info': 'border-sky-500/45 text-sky-500',
    'badge-neutral': 'border-card-border t-muted',
  };
  const mk = (cls, iconName, faText, enText, fallbackDot = false) => {
    const label = _utilsTr(faText, enText);
    const iconHtml = fallbackDot
      ? '<span class="w-2 h-2 rounded-full bg-slate-400 inline-block shrink-0"></span>'
      : uiIcon(iconName, 'w-3 h-3 shrink-0');
    if (iconOnly && outlineOnly) {
      const oCls = OUTLINE_CLS[cls] || OUTLINE_CLS['badge-neutral'];
      return `<span class="inline-flex items-center justify-center h-[22px] px-1 rounded-md border bg-transparent shrink-0 ${oCls}" title="${label}" aria-label="${label}">${iconHtml}</span>`;
    }
    if (iconOnly) {
      return `<span class="badge ${cls} badge-icon-only inline-flex items-center justify-center shrink-0" title="${label}" aria-label="${label}">${iconHtml}</span>`;
    }
    return `<span class="badge ${cls}">${iconHtml}<span>${label}</span></span>`;
  };
  if (!u) return mk('badge-neutral', '', 'بدون اکانت', 'No Account', true);
  const p = u.panel_account;
  const pStatus = (p && p.exists && p.status) ? String(p.status).toUpperCase() : '';
  const rawStatus = (pStatus || String(u.raw_status || '')).toUpperCase();
  const isDisabled = Boolean(u.is_disabled || rawStatus === 'DISABLED');
  const isLimited = u.is_limited || (p && p.exists && (pStatus === 'LIMITED' || (p.remaining_traffic_gb === 0 && p.limit_traffic_gb > 0)));
  const isExpired = u.is_expired || (p && p.exists && pStatus === 'EXPIRED');

  if (u.is_banned) return mk('badge-danger', 'ban', 'مسدود', 'Banned');
  if (isDisabled) return mk('badge-warn', 'pause', 'غیرفعال', 'Disabled');
  if (isLimited) return mk('badge-warn', 'warning', 'اتمام حجم', 'Data Exhausted');
  if (isExpired) return mk('badge-danger', 'cross', 'منقضی', 'Expired');
  if (rawStatus === 'ACTIVE') return mk('badge-success', 'check', 'فعال', 'Active');
  if (rawStatus) {
    if (iconOnly && outlineOnly) {
      const safeRaw = escapeHtml(rawStatus);
      return `<span class="inline-flex items-center justify-center p-1 rounded-md border bg-transparent shrink-0 border-sky-500/45 text-sky-500" title="${safeRaw}" aria-label="${safeRaw}">${uiIcon('profile', 'w-3 h-3 shrink-0')}</span>`;
    }
    if (iconOnly) {
      const safeRaw = escapeHtml(rawStatus);
      return `<span class="badge badge-info badge-icon-only inline-flex items-center justify-center shrink-0" title="${safeRaw}" aria-label="${safeRaw}">${uiIcon('profile', 'w-3 h-3 shrink-0')}</span>`;
    }
    return `<span class="badge badge-info"><span>${escapeHtml(rawStatus)}</span></span>`;
  }
  return mk('badge-neutral', '', 'بدون اکانت', 'No Account', true);
}
// Centralized Single Source of Truth (SSOT) for Node Online/Offline Status Badges
function renderNodeStatusBadge(isOnline) {
  return isOnline
    ? `<span class="relative flex items-center justify-center w-3 h-3" title="${_utilsTr('آنلاین', 'Online')}"><span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span><span class="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span></span>`
    : `<span class="badge badge-danger font-sans flex items-center gap-1 text-[11px]"><span class="w-1.5 h-1.5 rounded-full bg-rose-400"></span><span>${_utilsTr('آفلاین', 'Offline')}</span></span>`;
}
function isReducedMotionEnabled() {
  try {
    if (localStorage.getItem('user_reduce_motion') === '1') return true;
  } catch (_) {}
  if (typeof document !== 'undefined' && document.documentElement?.classList?.contains('reduce-motion')) return true;
  return Boolean(typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches);
}
if (typeof window !== 'undefined') {
  window.isReducedMotionEnabled = isReducedMotionEnabled;
  window.toggleReduceMotion = function (enabled, showToastMsg = true) {
    const on = Boolean(enabled);
    try {
      if (on) localStorage.setItem('user_reduce_motion', '1');
      else localStorage.removeItem('user_reduce_motion');
    } catch (_) {}
    if (typeof document !== 'undefined' && document.documentElement?.classList) {
      document.documentElement.classList.toggle('reduce-motion', on);
    }
    if (typeof window.initSeasonalSnowEffect === 'function') {
      window.initSeasonalSnowEffect();
    }
    if (showToastMsg && typeof showToast === 'function') {
      showToast(
        on
          ? _utilsTr('انیمیشن‌ها و افکت‌های جشن کاهش یافت.', 'Animations and celebration effects reduced.')
          : _utilsTr('انیمیشن‌ها و افکت‌های جشن فعال شد.', 'Animations and celebration effects enabled.'),
        'info'
      );
    }
    if (showToastMsg && typeof window.hapticFeedback === 'function') {
      window.hapticFeedback('selection');
    }
  };
  window.triggerCelebrationBurst = function (anchorEl = null, opts = null) {
    if (isReducedMotionEnabled()) return;
    if (!document.body?.appendChild) return;
    const layer = document.createElement('div');
    if (!layer?.appendChild) return;
    layer.className = 'confetti-burst-layer';
    const rect = anchorEl?.getBoundingClientRect ? anchorEl.getBoundingClientRect() : null;
    const cx = Number.isFinite(opts?.x) ? opts.x : (rect ? rect.left + rect.width / 2 : window.innerWidth / 2);
    const cy = Number.isFinite(opts?.y) ? opts.y : (rect ? rect.top + rect.height / 2 : window.innerHeight * 0.36);
    const colors = Array.isArray(opts?.colors) && opts.colors.length
      ? opts.colors
      : ['#38bdf8', '#34d399', '#fbbf24', '#f472b6', '#a78bfa'];
    for (let i = 0; i < 18; i++) {
      const dot = document.createElement('span');
      dot.className = 'confetti-dot';
      const angle = (Math.PI * 2 * i) / 18 + (Math.random() * 0.25 - 0.125);
      const dist = 56 + Math.random() * 76;
      if (typeof dot.style?.setProperty !== 'function') return;
      dot.style.left = `${Math.round(cx)}px`;
      dot.style.top = `${Math.round(cy)}px`;
      dot.style.backgroundColor = colors[i % colors.length];
      dot.style.setProperty('--tx', `${Math.round(Math.cos(angle) * dist)}px`);
      dot.style.setProperty('--ty', `${Math.round(Math.sin(angle) * dist - 22)}px`);
      dot.style.setProperty('--rot', `${Math.round((Math.random() - 0.5) * 480)}deg`);
      layer.appendChild(dot);
    }
    document.body.appendChild(layer);
    setTimeout(() => layer.remove(), 950);
  };
  window.renderUserStatusBadge = renderUserStatusBadge;
  window.renderNodeStatusBadge = renderNodeStatusBadge;
}

// Global Banner Notification Utility (for session expiry, timeouts, system notices)
function showBanner(msg, type = 'warning', options = {}) {
  const bannerId = options.id || 'appGlobalBanner';
  let banner = document.getElementById(bannerId);
  const container = document.getElementById('contentArea') || document.body;

  const bgBorderMap = {
    error: 's-danger-soft',
    warning: 's-warn-soft',
    info: 's-info-soft',
    success: 's-success-soft',
  };
  const iconMap = {
    error: uiIcon('ban', 'w-4 h-4'),
    warning: uiIcon('zap', 'w-4 h-4'),
    info: uiIcon('lightbulb', 'w-4 h-4'),
    success: uiIcon('shield', 'w-4 h-4'),
  };

  const styleClasses = bgBorderMap[type] || bgBorderMap.warning;
  const icon = options.icon || iconMap[type] || uiIcon('zap', 'w-4 h-4');

  if (!banner) {
    banner = document.createElement('div');
    banner.id = bannerId;
    if (container.firstChild) {
      container.insertBefore(banner, container.firstChild);
    } else {
      container.appendChild(banner);
    }
  }

  banner.className = `w-full rounded-xl p-3 border backdrop-blur-md shadow-lg transition-all duration-300 text-xs flex items-center justify-between gap-2.5 mb-3.5 ${styleClasses}`;

  let actionBtnHtml = '';
  if (options.actionText) {
    actionBtnHtml = `<button type="button" class="banner-action-btn btn-secondary flex-shrink-0 px-3 py-1.5 rounded-xl active:scale-95 font-bold text-[11px] transition cursor-pointer">${escapeHtml(options.actionText)}</button>`;
  }

  let closeBtnHtml = '';
  if (options.dismissible !== false && !options.actionText) {
    closeBtnHtml = `<button type="button" class="banner-close-btn flex-shrink-0 t-muted hover:t-main p-1 text-sm bg-transparent border-0 cursor-pointer" title="${_utilsTr('بستن', 'Close')}">✕</button>`;
  }

  banner.innerHTML = `
    <div class="flex items-center gap-2 min-w-0">
      <span class="text-base flex-shrink-0">${icon}</span>
      <span class="font-medium leading-relaxed break-words">${escapeHtml(msg)}</span>
    </div>
    <div class="flex items-center gap-1.5 flex-shrink-0">
      ${actionBtnHtml}
      ${closeBtnHtml}
    </div>
  `;

  if (options.actionText && typeof options.onAction === 'function') {
    const actBtn = banner.querySelector('.banner-action-btn');
    if (actBtn) {
      actBtn.onclick = (e) => {
        e.preventDefault();
        options.onAction();
      };
    }
  }

  const clsBtn = banner.querySelector('.banner-close-btn');
  if (clsBtn) {
    clsBtn.onclick = () => hideBanner(bannerId);
  }
}

function hideBanner(bannerId = 'appGlobalBanner') {
  const banner = document.getElementById(bannerId);
  if (banner) {
    banner.remove();
  }
}

if (typeof window !== 'undefined') {
  window.showToast = showToast;
  window.showBanner = showBanner;
  window.hideBanner = hideBanner;
}

// Centralized Web Audio API Sound Synthesizer (Zero-latency, 0 kB overhead, offline safe)
let _appAudioCtx = null;
function getAppAudioContext() {
  if (!_appAudioCtx && typeof window !== 'undefined') {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (AudioCtx) _appAudioCtx = new AudioCtx();
  }
  if (_appAudioCtx && _appAudioCtx.state === 'suspended') {
    _appAudioCtx.resume().catch(() => {});
  }
  return _appAudioCtx;
}

function playSubtleSound(type = 'click') {
  try {
    if (typeof localStorage !== 'undefined' && localStorage.getItem('user_sound_fx_disabled') === '1') {
      return;
    }
    const ctx = getAppAudioContext();
    if (!ctx) return;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);

    if (type === 'flip' || type === 'card_flip') {
      // Soft metallic double pulse for 3D card flip
      osc.type = 'sine';
      osc.frequency.setValueAtTime(320, now);
      osc.frequency.exponentialRampToValueAtTime(520, now + 0.07);
      osc.frequency.exponentialRampToValueAtTime(380, now + 0.14);
      gain.gain.setValueAtTime(0.045, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.16);
      osc.start(now);
      osc.stop(now + 0.16);
    } else if (type === 'color_switch' || type === 'selection') {
      // Crisp glass droplet chime for color/theme selection
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(680, now);
      osc.frequency.exponentialRampToValueAtTime(880, now + 0.05);
      gain.gain.setValueAtTime(0.035, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.06);
      osc.start(now);
      osc.stop(now + 0.06);
    } else if (type === 'success' || type === 'coin_success') {
      // Cheerful ascending bell chime for purchase or wallet top-up
      osc.type = 'sine';
      osc.frequency.setValueAtTime(587.33, now); // D5
      osc.frequency.setValueAtTime(880, now + 0.08); // A5
      osc.frequency.setValueAtTime(1174.66, now + 0.16); // D6
      gain.gain.setValueAtTime(0.06, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.35);
      osc.start(now);
      osc.stop(now + 0.35);
    } else if (type === 'tap' || type === 'light') {
      // Muted luxury micro-thump
      osc.type = 'sine';
      osc.frequency.setValueAtTime(160, now);
      gain.gain.setValueAtTime(0.03, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.04);
      osc.start(now);
      osc.stop(now + 0.04);
    } else if (type === 'copy') {
      // Crisp crystal micro-chirp for copying
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(840, now);
      osc.frequency.exponentialRampToValueAtTime(1260, now + 0.04);
      gain.gain.setValueAtTime(0.04, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.05);
      osc.start(now);
      osc.stop(now + 0.05);
    } else if (type === 'scratch') {
      // Subtle textured friction sound for scratching foil
      osc.type = 'sawtooth';
      osc.frequency.setValueAtTime(220 + Math.random() * 140, now);
      gain.gain.setValueAtTime(0.015, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.035);
      osc.start(now);
      osc.stop(now + 0.035);
    } else if (type === 'slash' || type === 'discount') {
      // Snappy swoosh sound for price discount slash
      osc.type = 'sine';
      osc.frequency.setValueAtTime(740, now);
      osc.frequency.exponentialRampToValueAtTime(320, now + 0.08);
      gain.gain.setValueAtTime(0.045, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.09);
      osc.start(now);
      osc.stop(now + 0.09);
    }
  } catch (e) {}
}

const _activeNumFrames = typeof WeakMap !== 'undefined' ? new WeakMap() : null;

// Silky Smooth Number Ticker (Odometer Ease-Out, frame-safe & reduced-motion aware)
function animateNumber(element, startVal, endVal, duration = 650, formatter = (n) => n.toLocaleString('en-US'), opts = {}) {
  if (!element) return;
  if (_activeNumFrames && _activeNumFrames.has(element)) {
    cancelAnimationFrame(_activeNumFrames.get(element));
    _activeNumFrames.delete(element);
  }
  const start = Number(String(startVal).replace(/[^0-9.-]/g, '')) || 0;
  const end = Number(String(endVal).replace(/[^0-9.-]/g, '')) || 0;
  const decimals = Number.isInteger(opts?.decimals) ? Math.max(0, opts.decimals) : 0;
  const reducedMotion = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
  if (reducedMotion || Number(duration) <= 0 || start === end || isNaN(start) || isNaN(end) || typeof requestAnimationFrame !== 'function') {
    element.textContent = formatter(end);
    return;
  }
  const startTime = typeof performance !== 'undefined' ? performance.now() : Date.now();
  function update(currentTime) {
    const elapsed = (currentTime || Date.now()) - startTime;
    const progress = Math.min(elapsed / Math.max(1, duration), 1);
    const easeProgress = 1 - Math.pow(1 - progress, 3);
    const rawCurrent = start + (end - start) * easeProgress;
    const current = decimals > 0 ? Number(rawCurrent.toFixed(decimals)) : Math.round(rawCurrent);
    element.textContent = formatter(current);
    if (progress < 1) {
      const rafId = requestAnimationFrame(update);
      if (_activeNumFrames) _activeNumFrames.set(element, rafId);
    } else {
      if (_activeNumFrames) _activeNumFrames.delete(element);
      element.textContent = formatter(end);
    }
  }
  const firstId = requestAnimationFrame(update);
  if (_activeNumFrames) _activeNumFrames.set(element, firstId);
}

function animateCountUpOnce(element, endVal, formatter, opts = {}) {
  if (!element) return;
  const target = Number(endVal);
  if (!Number.isFinite(target)) {
    element.textContent = formatter(endVal);
    return;
  }
  const key = String(opts?.key !== undefined ? opts.key : `${target}|${formatter(target)}`);
  if (element.dataset?.prevAnimKey === key) return;
  const prevNum = Number(element.dataset?.prevAnimVal);
  const startVal = Number.isFinite(prevNum) ? prevNum : 0;
  if (element.dataset) {
    element.dataset.prevAnimVal = String(target);
    element.dataset.prevAnimKey = key;
  }
  animateNumber(element, startVal, target, opts?.duration !== undefined ? opts.duration : 450, formatter, opts);
}

function triggerMicroAnim(element, className = 'value-pop', durationMs = 480) {
  if (!element || !element.classList) return;
  element.classList.remove(className);
  void element.offsetWidth;
  element.classList.add(className);
  setTimeout(() => element.classList?.remove(className), durationMs);
}

function renderSkeletonCards(count = 3) {
  const n = Math.max(1, Math.min(8, Number(count) || 3));
  let out = '';
  for (let i = 0; i < n; i++) {
    out += `<div class="skeleton-card space-y-2" aria-hidden="true">
      <div class="flex items-center justify-between gap-3">
        <div class="skeleton-line h-3 w-2/5"></div>
        <div class="skeleton-line h-3 w-1/4"></div>
      </div>
      <div class="skeleton-line h-2.5 w-3/4 opacity-80"></div>
    </div>`;
  }
  return out;
}

function applyStaggerReveal(container, selector = '.stagger-item', limit = 8) {
  if (!container || typeof container.querySelectorAll !== 'function') return;
  if (typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches) return;
  const items = container.querySelectorAll(selector);
  const maxItems = Math.min(items.length, Math.max(1, Number(limit) || 8));
  for (let i = 0; i < maxItems; i++) {
    const el = items[i];
    if (!el || !el.classList) continue;
    el.style.animationDelay = `${i * 25}ms`;
    el.classList.add('stagger-reveal');
  }
}

// Centralized Celebration Confetti Particles Engine
function launchCelebrationConfetti(targetContainer = null) {
  if (typeof document === 'undefined') return;
  const container = targetContainer || document.body;
  const canvas = document.createElement('canvas');
  canvas.className = 'absolute inset-0 pointer-events-none z-[120] w-full h-full';
  const prevPos = window.getComputedStyle(container).position;
  if (!prevPos || prevPos === 'static') {
    container.style.position = 'relative';
  }
  container.appendChild(canvas);
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  canvas.width = container.clientWidth || 360;
  canvas.height = container.clientHeight || 500;

  const colors = ['#f59e0b', '#06b6d4', '#10b981', '#ec4899', '#8b5cf6', '#3b82f6', '#fbbf24', '#f43f5e'];
  const particles = Array.from({ length: 55 }, () => ({
    x: canvas.width * (0.35 + Math.random() * 0.3),
    y: canvas.height * 0.35,
    vx: (Math.random() - 0.5) * 11,
    vy: (Math.random() - 0.75) * 12,
    size: Math.random() * 6 + 4,
    color: colors[Math.floor(Math.random() * colors.length)],
    alpha: 1,
    rot: Math.random() * 360,
    rotSpeed: (Math.random() - 0.5) * 12,
  }));

  let frame = 0;
  function step() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    particles.forEach(p => {
      p.x += p.vx;
      p.y += p.vy;
      p.vy += 0.28;
      p.alpha -= 0.014;
      p.rot += p.rotSpeed;
      if (p.alpha > 0) {
        ctx.save();
        ctx.globalAlpha = Math.max(0, p.alpha);
        ctx.fillStyle = p.color;
        ctx.translate(p.x, p.y);
        ctx.rotate((p.rot * Math.PI) / 180);
        ctx.fillRect(-p.size / 2, -p.size / 2, p.size, p.size * 1.35);
        ctx.restore();
      }
    });
    frame++;
    if (frame < 75) {
      requestAnimationFrame(step);
    } else {
      canvas.remove();
    }
  }
  requestAnimationFrame(step);
}

// Telegram Haptic Feedback (Single Source of Truth)
function getUserHapticProfile() {
  try {
    const raw = String(localStorage.getItem('user_haptic_profile') || '').trim().toLowerCase();
    if (raw === 'important' || raw === 'off') return raw;
  } catch (_) {}
  return 'all';
}

function hapticFeedback(type = 'success') {
  const profile = getUserHapticProfile();
  if (profile === 'off') return;
  if (profile === 'important' && (type === 'light' || type === 'selection')) return;
  const hf = typeof window !== 'undefined' ? window.Telegram?.WebApp?.HapticFeedback : null;
  if (!hf) return;
  try {
    if (type === 'impact') {
      hf.impactOccurred?.('medium');
    } else if (type === 'light') {
      hf.impactOccurred?.('light');
    } else if (type === 'selection') {
      hf.selectionChanged?.();
    } else {
      hf.notificationOccurred?.(type);
    }
  } catch (e) {}
}
if (typeof window !== 'undefined') {
  window.hapticFeedback = hapticFeedback;
  window.getUserHapticProfile = getUserHapticProfile;
}
const MAX_AVATAR_BLOB_CACHE = 50;
const MAX_QR_BLOB_CACHE = 30;
const _avatarBlobPromiseCache = new Map();

function _revokeIfUnusedBlobUrl(url) {
  if (!url || typeof url !== 'string' || !url.startsWith('blob:')) return;
  try {
    const stillUsed = Array.from(document.querySelectorAll('img')).some(img => img.src === url);
    if (!stillUsed) URL.revokeObjectURL(url);
  } catch (_) {}
}

function _evictOldestBlobCacheEntry(cacheMap, maxEntries) {
  while (cacheMap.size >= maxEntries) {
    const oldestKey = cacheMap.keys().next().value;
    const oldPromise = cacheMap.get(oldestKey);
    cacheMap.delete(oldestKey);
    if (oldPromise && typeof oldPromise.then === 'function') {
      oldPromise.then(_revokeIfUnusedBlobUrl).catch(() => {});
    }
  }
}

async function _resolveProxyAvatarBlobUrl(proxyUrl) {
  if (!proxyUrl || !window.api || typeof window.api.getBlob !== 'function') return '';
  if (_avatarBlobPromiseCache.has(proxyUrl)) {
    const existing = _avatarBlobPromiseCache.get(proxyUrl);
    _avatarBlobPromiseCache.delete(proxyUrl);
    _avatarBlobPromiseCache.set(proxyUrl, existing);
    return existing;
  }
  _evictOldestBlobCacheEntry(_avatarBlobPromiseCache, MAX_AVATAR_BLOB_CACHE);
  const promise = (async () => {
    try {
      const blob = await window.api.getBlob(proxyUrl);
      if (blob && blob.size > 0 && String(blob.type || '').startsWith('image/')) {
        return URL.createObjectURL(blob);
      }
    } catch (e) {
      // Fallback handled cleanly by caller
    }
    return '';
  })();
  _avatarBlobPromiseCache.set(proxyUrl, promise);
  const resolved = await promise;
  if (!resolved) {
    _avatarBlobPromiseCache.delete(proxyUrl);
  }
  return resolved;
}

function loadAvatarWithFallback(imgEl, initialEl, directPhoto, userId, explicitProxyUrl = '') {
  if (!imgEl) return;
  imgEl.referrerPolicy = 'no-referrer';
  const profParam = directPhoto ? `&url=${encodeURIComponent(directPhoto)}` : '';
  const proxyUrl = explicitProxyUrl
    || (userId ? `/api/user/avatar?user_id=${userId}${profParam}` : (directPhoto ? `/api/user/avatar?url=${encodeURIComponent(directPhoto)}` : ''));

  if (!proxyUrl && !directPhoto) {
    imgEl.classList.add('hidden');
    if (initialEl) initialEl.classList.remove('hidden');
    return;
  }

  const cacheKey = proxyUrl || directPhoto;
  if (imgEl.dataset.avatarSrc === cacheKey && !imgEl.classList.contains('hidden')) {
    return;
  }
  imgEl.dataset.avatarSrc = cacheKey;

  const showImg = () => {
    imgEl.classList.remove('hidden');
    if (initialEl) initialEl.classList.add('hidden');
  };
  const showInitial = () => {
    imgEl.classList.add('hidden');
    if (initialEl) initialEl.classList.remove('hidden');
  };

  imgEl.onload = showImg;
  imgEl.onerror = () => {
    if (directPhoto && imgEl.src !== directPhoto && !imgEl.dataset.directRetried) {
      imgEl.dataset.directRetried = '1';
      imgEl.src = directPhoto;
    } else {
      showInitial();
    }
  };

  if (proxyUrl && window.api && typeof window.api.getBlob === 'function') {
    _resolveProxyAvatarBlobUrl(proxyUrl).then((blobUrl) => {
      if (imgEl.dataset.avatarSrc !== cacheKey) return;
      if (blobUrl) {
        imgEl.src = blobUrl;
        if (imgEl.complete && imgEl.naturalWidth > 0) showImg();
      } else if (directPhoto) {
        imgEl.dataset.directRetried = '1';
        imgEl.src = directPhoto;
      } else {
        showInitial();
      }
    });
  } else if (directPhoto) {
    imgEl.src = directPhoto;
    if (imgEl.complete && imgEl.naturalWidth > 0) showImg();
  } else {
    showInitial();
  }
}

function hydrateAuthAvatars(rootEl) {
  if (!rootEl || typeof rootEl.querySelectorAll !== 'function') return;
  rootEl.querySelectorAll('img[data-auth-avatar]').forEach(img => {
    const url = img.getAttribute('data-auth-avatar');
    if (!url) return;
    const initialEl = img.nextElementSibling;
    loadAvatarWithFallback(img, initialEl, null, null, url);
  });
}

const _qrBlobPromiseCache = new Map();
function setAuthQrImage(imgEl, text) {
  if (!imgEl || !text) return;
  const qrUrl = `/api/user/qr?text=${encodeURIComponent(text)}`;
  if (imgEl.dataset.qrKey === qrUrl && imgEl.src) return;
  imgEl.dataset.qrKey = qrUrl;

  if (!window.api || typeof window.api.getBlob !== 'function') {
    imgEl.src = qrUrl;
    return;
  }

  let promise = _qrBlobPromiseCache.get(qrUrl);
  if (promise) {
    _qrBlobPromiseCache.delete(qrUrl);
    _qrBlobPromiseCache.set(qrUrl, promise);
  } else {
    _evictOldestBlobCacheEntry(_qrBlobPromiseCache, MAX_QR_BLOB_CACHE);
    promise = window.api.getBlob(qrUrl).then(blob => (blob && blob.size > 0 ? URL.createObjectURL(blob) : '')).catch(() => '');
    _qrBlobPromiseCache.set(qrUrl, promise);
  }
  promise.then(blobUrl => {
    if (imgEl.dataset.qrKey !== qrUrl) return;
    if (blobUrl) {
      imgEl.src = blobUrl;
    } else {
      _qrBlobPromiseCache.delete(qrUrl);
    }
  });
}

if (typeof window !== 'undefined') {
  window.hapticFeedback = hapticFeedback;
  window.playSubtleSound = playSubtleSound;
  window.animateNumber = animateNumber;
  window.animateCountUpOnce = animateCountUpOnce;
  window.triggerMicroAnim = triggerMicroAnim;
  window.renderSkeletonCards = renderSkeletonCards;
  window.launchCelebrationConfetti = launchCelebrationConfetti;
  window.initScratchCard = initScratchCard;
  window.loadAvatarWithFallback = loadAvatarWithFallback;
  window.hydrateAuthAvatars = hydrateAuthAvatars;
  window.setAuthQrImage = setAuthQrImage;
}

// Global delegated haptic feedback on switch toggles
if (typeof document !== 'undefined') {
  document.addEventListener('change', (e) => {
    if (e.target && e.target.classList && e.target.classList.contains('switch-checkbox')) {
      hapticFeedback('light');
    }
  });
}

// Robust clipboard copying
function fallbackCopy(text) {
  const el = document.createElement('textarea');
  el.value = text;
  el.setAttribute('readonly', '');
  el.style.position = 'fixed';
  el.style.left = '-9999px';
  document.body.appendChild(el);
  el.focus();
  el.select();
  let ok = false;
  try {
    ok = document.execCommand('copy');
  } catch (e) {}
  document.body.removeChild(el);
  return ok;
}

async function copyToClipboard(text, successToast = null, toastType = 'success', btnEl = null) {
  if (!text) return false;
  const activeBefore = typeof document !== 'undefined' ? document.activeElement : null;
  let copied = false;
  if (navigator.clipboard && navigator.clipboard.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      copied = true;
    } catch (e) {
      copied = fallbackCopy(text);
    }
  } else {
    copied = fallbackCopy(text);
  }

  if (copied) {
    hapticFeedback('success');
    if (typeof playSubtleSound === 'function') {
      playSubtleSound('copy');
    }
    try {
      const targetBtn = (btnEl && btnEl.nodeType === 1)
        ? btnEl
        : (activeBefore && activeBefore !== document.body && activeBefore.closest ? activeBefore.closest('button, [role="button"]') : null);
      if (targetBtn) {
        flashCopyIconFeedback(targetBtn, 1500);
        triggerMicroAnim(targetBtn, 'copy-ripple', 480);
      }
      const activeEl = document.activeElement;
      if (activeEl && activeEl !== document.body && !activeEl.classList.contains('copy-flash')) {
        activeEl.classList.add('copy-flash');
        setTimeout(() => activeEl.classList.remove('copy-flash'), 500);
      }
    } catch (_) {}
    if (successToast) {
      showToast(successToast, toastType);
    }
  } else {
    hapticFeedback('error');
    showToast(_utilsTr('خطا در کپی خودکار؛ لطفاً متن را دستی انتخاب و کپی فرمایید.', 'Auto-copy failed; please select and copy the text manually.'), 'error');
  }
  return copied;
}

/**
 * Briefly swap a copy/save button's icon to a green check SVG with micro-ripple feedback,
 * preserving text labels if the button has text alongside an icon.
 */
function flashCopyIconFeedback(btnEl, durationMs = 1500) {
  if (!btnEl || btnEl.nodeType !== 1) return;
  if (!btnEl.dataset.origCopyHtml) {
    btnEl.dataset.origCopyHtml = btnEl.innerHTML;
  }
  const prevTimer = Number(btnEl.dataset.copyTimerId || 0);
  if (prevTimer) clearTimeout(prevTimer);

  const checkBadge = `<span class="inline-flex items-center justify-center text-emerald-500">${uiIcon('check', 'w-3.5 h-3.5 shrink-0')}</span>`;
  const hasQuery = typeof btnEl.querySelector === 'function';
  const hasText = hasQuery && Boolean((btnEl.textContent || '').trim());
  const innerIcon = hasQuery ? btnEl.querySelector('img.ui-icon-img, svg') : null;

  if (hasText && innerIcon && innerIcon.outerHTML) {
    const tmp = document.createElement('div');
    tmp.innerHTML = btnEl.dataset.origCopyHtml;
    const targetIcon = tmp.querySelector('img.ui-icon-img, svg');
    if (targetIcon) {
      targetIcon.outerHTML = checkBadge;
      btnEl.innerHTML = tmp.innerHTML;
    } else {
      btnEl.innerHTML = checkBadge;
    }
  } else if (hasText) {
    btnEl.innerHTML = `${checkBadge} <span class="text-emerald-500">${btnEl.textContent.trim()}</span>`;
  } else {
    btnEl.innerHTML = checkBadge;
  }

  if (btnEl.classList && typeof btnEl.classList.add === 'function') {
    btnEl.classList.add('border-emerald-500/60');
  }

  const tid = setTimeout(() => {
    if (btnEl.dataset.origCopyHtml !== undefined) {
      btnEl.innerHTML = btnEl.dataset.origCopyHtml;
    }
    if (btnEl.classList && typeof btnEl.classList.remove === 'function') {
      btnEl.classList.remove('border-emerald-500/60');
    }
    delete btnEl.dataset.copyTimerId;
  }, durationMs);
  btnEl.dataset.copyTimerId = String(tid);
}

function flashSaveFeedback(btnEl, durationMs = 1400) {
  hapticFeedback('success');
  if (!btnEl || btnEl.nodeType !== 1) return;
  flashCopyIconFeedback(btnEl, durationMs);
  triggerMicroAnim(btnEl, 'copy-ripple', 480);
}

// Interactive Scratch-Off Foil Card Engine
function initScratchCard({ canvas, coverText = _utilsTr('✨ لمس و کشیدن انگشت ✨', '✨ Touch & Scratch Here ✨'), threshold = 0.40, onReveal }) {
  if (!canvas) return null;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return null;

  const w = canvas.width = canvas.offsetWidth || 260;
  const h = canvas.height = canvas.offsetHeight || 60;

  // Render metallic brushed silver foil
  const foilGrad = ctx.createLinearGradient(0, 0, w, h);
  foilGrad.addColorStop(0, '#94a3b8');
  foilGrad.addColorStop(0.25, '#e2e8f0');
  foilGrad.addColorStop(0.5, '#64748b');
  foilGrad.addColorStop(0.75, '#cbd5e1');
  foilGrad.addColorStop(1, '#94a3b8');
  ctx.fillStyle = foilGrad;
  ctx.fillRect(0, 0, w, h);

  // Brushed foil noise lines
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.16)';
  ctx.lineWidth = 1;
  for (let i = 0; i < w; i += 5) {
    ctx.beginPath();
    ctx.moveTo(i, 0);
    ctx.lineTo(i + 14, h);
    ctx.stroke();
  }

  // Cover label text
  ctx.fillStyle = '#0f172a';
  ctx.font = 'bold 11px Vazirmatn, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(coverText, w / 2, h / 2);

  let isDrawing = false;
  let revealed = false;

  const getPos = (e) => {
    const rect = canvas.getBoundingClientRect();
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    return {
      x: (clientX - rect.left) * (w / rect.width),
      y: (clientY - rect.top) * (h / rect.height)
    };
  };

  const scratch = (x, y) => {
    if (revealed) return;
    ctx.globalCompositeOperation = 'destination-out';
    ctx.beginPath();
    ctx.arc(x, y, 16, 0, Math.PI * 2);
    ctx.fill();

    if (typeof playSubtleSound === 'function') {
      playSubtleSound('scratch');
    }
    if (typeof hapticFeedback === 'function') {
      hapticFeedback('light');
    }
  };

  const checkThreshold = () => {
    if (revealed) return;
    try {
      const imgData = ctx.getImageData(0, 0, w, h);
      const data = imgData.data;
      let zeroAlpha = 0;
      for (let i = 3; i < data.length; i += 64) {
        if (data[i] === 0) zeroAlpha++;
      }
      const ratio = zeroAlpha / (data.length / 64);
      if (ratio >= threshold) {
        revealed = true;
        canvas.style.transition = 'opacity 0.35s ease-out';
        canvas.style.opacity = '0';
        setTimeout(() => {
          if (canvas.parentNode) canvas.style.display = 'none';
        }, 360);
        if (typeof playSubtleSound === 'function') playSubtleSound('success');
        if (typeof launchCelebrationConfetti === 'function') {
          launchCelebrationConfetti(canvas.parentElement || document.body);
        }
        if (typeof onReveal === 'function') onReveal();
      }
    } catch (_) {}
  };

  const startDraw = (e) => {
    isDrawing = true;
    const pos = getPos(e);
    scratch(pos.x, pos.y);
  };

  const moveDraw = (e) => {
    if (!isDrawing) return;
    if (e.cancelable) e.preventDefault();
    const pos = getPos(e);
    scratch(pos.x, pos.y);
  };

  const endDraw = () => {
    if (!isDrawing) return;
    isDrawing = false;
    checkThreshold();
  };

  canvas.addEventListener('mousedown', startDraw);
  canvas.addEventListener('mousemove', moveDraw);
  window.addEventListener('mouseup', endDraw);

  canvas.addEventListener('touchstart', startDraw, { passive: false });
  canvas.addEventListener('touchmove', moveDraw, { passive: false });
  window.addEventListener('touchend', endDraw);

  return {
    revealAll: () => {
      if (revealed) return;
      revealed = true;
      canvas.style.transition = 'opacity 0.3s ease-out';
      canvas.style.opacity = '0';
      setTimeout(() => {
        canvas.style.display = 'none';
      }, 310);
      if (typeof onReveal === 'function') onReveal();
    }
  };
}

// Format seconds into HH:MM:SS
function formatCountdown(sec) {
  if (sec <= 0) return '00:00:00';
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

// Ordered modal stack + focus trap / trigger restoration + background scroll lock
const _modalTriggerMap = typeof WeakMap !== 'undefined' ? new WeakMap() : null;

function _getModalStack() {
  if (typeof window === 'undefined') return [];
  if (!Array.isArray(window.__remnaModalStack)) window.__remnaModalStack = [];
  return window.__remnaModalStack;
}

function _isElementVisible(el) {
  if (!el || el.nodeType !== 1) return false;
  if (el.hasAttribute('disabled') || el.getAttribute('aria-hidden') === 'true') return false;
  if (el.closest('[hidden], .hidden')) return false;
  if (typeof window !== 'undefined' && typeof window.getComputedStyle === 'function') {
    const cs = window.getComputedStyle(el);
    if (cs && (cs.display === 'none' || cs.visibility === 'hidden')) return false;
  }
  return true;
}

function _getFocusableInModal(modal) {
  if (!modal || typeof modal.querySelectorAll !== 'function') return [];
  const candidates = modal.querySelectorAll(
    'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
  );
  return Array.from(candidates).filter(_isElementVisible);
}

function _recordModalTrigger(modal) {
  if (!_modalTriggerMap || !modal || typeof document === 'undefined') return;
  const active = document.activeElement;
  if (active && active !== document.body && active !== document.documentElement && !modal.contains(active)) {
    _modalTriggerMap.set(modal, active);
  }
}

function _focusModalEntry(modal) {
  if (!modal) return;
  if (!modal.hasAttribute('tabindex')) modal.setAttribute('tabindex', '-1');
  const schedule = typeof requestAnimationFrame === 'function'
    ? requestAnimationFrame
    : (fn) => setTimeout(fn, 0);
  schedule(() => {
    if (!modal || modal.classList.contains('hidden')) return;
    if (modal.contains(document.activeElement) && document.activeElement !== modal) return;
    const preferred = modal.querySelector(
      '[autofocus]:not([disabled]), input:not([type="hidden"]):not([disabled]), textarea:not([disabled]), select:not([disabled]), button:not(.modal-close-btn):not([disabled])'
    );
    const focusables = _getFocusableInModal(modal);
    const target = (preferred && _isElementVisible(preferred)) ? preferred : (focusables[0] || modal);
    try { target?.focus?.({ preventScroll: true }); } catch (e) {}
  });
}

function _restoreModalTrigger(modal) {
  const topOpen = getTopOpenModal();
  if (topOpen && topOpen !== modal) {
    _focusModalEntry(topOpen);
    return;
  }
  if (!_modalTriggerMap || !modal) return;
  const trigger = _modalTriggerMap.get(modal);
  _modalTriggerMap.delete(modal);
  if (trigger && trigger.isConnected && _isElementVisible(trigger)) {
    try { trigger.focus({ preventScroll: true }); } catch (e) {}
  }
}

function _syncModalOpenState(modal, isOpen) {
  if (!modal) return;
  const stack = _getModalStack();
  const id = modal.id;
  if (isOpen) {
    _recordModalTrigger(modal);
    if (!modal.getAttribute('role')) modal.setAttribute('role', 'dialog');
    if (!modal.getAttribute('aria-modal')) modal.setAttribute('aria-modal', 'true');
    if (id) {
      const idx = stack.indexOf(id);
      if (idx !== -1) stack.splice(idx, 1);
      stack.push(id);
    }
    document.body.classList.add('modal-open');
    _focusModalEntry(modal);
  } else {
    if (id) {
      const idx = stack.indexOf(id);
      if (idx !== -1) stack.splice(idx, 1);
    }
    const anyOpen = document.querySelector('[role="dialog"][aria-modal="true"]:not(.hidden), [id$="Modal"]:not(.hidden)');
    if (!anyOpen) {
      document.body.classList.remove('modal-open');
    }
    _restoreModalTrigger(modal);
  }
}

function getTopOpenModal(candidateIds = null) {
  const stack = _getModalStack();
  for (let i = stack.length - 1; i >= 0; i--) {
    const id = stack[i];
    if (candidateIds && !candidateIds.includes(id)) continue;
    const el = document.getElementById(id);
    if (el && !el.classList.contains('hidden')) return el;
  }
  if (Array.isArray(candidateIds)) {
    for (let i = candidateIds.length - 1; i >= 0; i--) {
      const el = document.getElementById(candidateIds[i]);
      if (el && !el.classList.contains('hidden')) return el;
    }
  }
  const open = Array.from(document.querySelectorAll('[role="dialog"][aria-modal="true"]:not(.hidden), [id$="Modal"]:not(.hidden)'));
  return open.length ? open[open.length - 1] : null;
}

function _applyOpenModalEl(el) {
  if (!el) return;
  const wasHidden = el.classList.contains('hidden');
  if (wasHidden) _recordModalTrigger(el);
  el.classList.remove('hidden');
  _syncModalOpenState(el, true);
}

function openModal(id) {
  const el = document.getElementById(id);
  if (el) {
    _applyOpenModalEl(el);
    return Promise.resolve();
  }
  return ensureModalReady(id).then(() => {
    _applyOpenModalEl(document.getElementById(id));
  });
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) {
    el.classList.add('hidden');
    _syncModalOpenState(el, false);
    return;
  }
  const stack = _getModalStack();
  const idx = stack.indexOf(id);
  if (idx !== -1) stack.splice(idx, 1);
}

function initModalAccessibility() {
  if (typeof document === 'undefined' || typeof MutationObserver === 'undefined') return;
  if (window.__remnaModalObserverBound || !document.body) return;
  window.__remnaModalObserverBound = true;
  const observer = new MutationObserver((mutations) => {
    for (const m of mutations) {
      const target = m.target;
      if (!target || target.nodeType !== 1) continue;
      if (!String(target.id || '').endsWith('Modal') && target.getAttribute('role') !== 'dialog') continue;
      const hadHidden = /\bhidden\b/.test(m.oldValue || '');
      const hasHidden = target.classList.contains('hidden');
      if (hadHidden && !hasHidden) {
        _syncModalOpenState(target, true);
      } else if (!hadHidden && hasHidden) {
        _syncModalOpenState(target, false);
      }
    }
  });
  const modalMounts = ['appModalsMount', 'adminModalsMount', 'adminModalsContainer']
    .map(id => (typeof document.getElementById === 'function' ? document.getElementById(id) : null))
    .filter(Boolean);
  if (modalMounts.length > 0) {
    modalMounts.forEach(mount => {
      observer.observe(mount, {
        attributes: true,
        attributeFilter: ['class'],
        attributeOldValue: true,
        subtree: true,
      });
    });
    observer.observe(document.body, {
      attributes: true,
      attributeFilter: ['class'],
      attributeOldValue: true,
      subtree: false,
    });
  } else {
    observer.observe(document.body, {
      attributes: true,
      attributeFilter: ['class'],
      attributeOldValue: true,
      subtree: true,
    });
  }
}

// SSOT Display Currency Helper (shared across Wallet, Shop, Loyalty, Commission & Gift views)
const _DISPLAY_CURRENCY_VALID = ['toman', 'ton', 'usdt', 'trx', 'pol', 'bnb', 'doge', 'sol', 'xrp', 'xlm', 'stars'];

function getDefaultDisplayCurrency() {
  return _utilsIsEn() ? 'ton' : 'toman';
}

function getEffectiveDisplayCurrency() {
  try {
    const isManual = localStorage.getItem('user_wallet_currency_manual') === '1';
    const stored = localStorage.getItem('user_wallet_currency');
    if (isManual && _DISPLAY_CURRENCY_VALID.includes(stored)) return stored;
    if (!isManual && _DISPLAY_CURRENCY_VALID.includes(stored) && stored !== 'toman' && stored !== 'ton') {
      return stored;
    }
  } catch (e) {}
  return getDefaultDisplayCurrency();
}

function getDisplayCurrencyMeta(currOverride = null) {
  const curr = _DISPLAY_CURRENCY_VALID.includes(currOverride)
    ? currOverride
    : getEffectiveDisplayCurrency();
  const s = (typeof window !== 'undefined' && window.storeSettings) ? window.storeSettings : {};
  const tomanLabel = _utilsTr('تومان', 'Toman');
  const map = {
    toman: { id: 'toman', rate: 1, unit: tomanLabel, shortUnit: tomanLabel, decimals: 0 },
    ton: { id: 'ton', rate: Number(s.ton_rate_toman) || 500000, unit: 'TON', shortUnit: 'TON', decimals: 3 },
    usdt: { id: 'usdt', rate: Number(s.usdt_rate_toman) || 75000, unit: 'USDT', shortUnit: 'USDT', decimals: 2 },
    trx: { id: 'trx', rate: Number(s.trx_rate_toman) || 12000, unit: 'TRX', shortUnit: 'TRX', decimals: 2 },
    pol: { id: 'pol', rate: Number(s.pol_rate_toman) || 35000, unit: 'POL', shortUnit: 'POL', decimals: 3 },
    bnb: { id: 'bnb', rate: Number(s.bnb_rate_toman) || 45000000, unit: 'BNB', shortUnit: 'BNB', decimals: 5 },
    doge: { id: 'doge', rate: Number(s.doge_rate_toman) || 25000, unit: 'DOGE', shortUnit: 'DOGE', decimals: 2 },
    sol: { id: 'sol', rate: Number(s.sol_rate_toman) || 14000000, unit: 'SOL', shortUnit: 'SOL', decimals: 5 },
    xrp: { id: 'xrp', rate: Number(s.xrp_rate_toman) || 180000, unit: 'XRP', shortUnit: 'XRP', decimals: 4 },
    xlm: { id: 'xlm', rate: Number(s.xlm_rate_toman) || 25000, unit: 'XLM', shortUnit: 'XLM', decimals: 4 },
    stars: { id: 'stars', rate: Number(s.stars_rate_toman) || 1650, unit: '⭐️', shortUnit: 'Stars ⭐️', decimals: 0 },
  };
  return map[curr] || map.toman;
}

function formatDisplayMoneyParts(tomanAmount, opts = {}) {
  const meta = getDisplayCurrencyMeta(opts.currency);
  const rawNum = Number(tomanAmount || 0);
  const absRaw = Math.abs(rawNum);
  const signPrefix = opts.sign || (rawNum < 0 ? '-' : '');
  let valueText = '0';

  if (!isFinite(absRaw) || absRaw === 0) {
    valueText = '0';
  } else if (meta.id === 'toman') {
    valueText = Math.round(absRaw).toLocaleString('en-US');
  } else if (meta.id === 'stars') {
    const rate = meta.rate > 0 ? meta.rate : 1650;
    const rawStars = opts.floorStars ? Math.floor(absRaw / rate) : Math.max(1, Math.round(absRaw / rate));
    valueText = rawStars.toLocaleString('en-US');
  } else {
    const rate = meta.rate > 0 ? meta.rate : 1;
    const converted = absRaw / rate;
    const dec = converted > 0 && converted < 0.01 ? Math.max(meta.decimals, 4) : meta.decimals;
    const fixedNum = Number(converted.toFixed(dec));
    valueText = fixedNum.toLocaleString('en-US', {
      minimumFractionDigits: 0,
      maximumFractionDigits: dec,
    });
  }

  const unit = opts.useShortUnit ? meta.shortUnit : meta.unit;
  return {
    currency: meta.id,
    valueText: `${signPrefix}${valueText}`,
    unit,
    shortUnit: meta.shortUnit,
    fullText: `${signPrefix}${valueText} ${unit}`,
  };
}

function formatDisplayMoney(tomanAmount, opts = {}) {
  return formatDisplayMoneyParts(tomanAmount, opts).fullText;
}

function convertTomanToDisplayNumber(tomanAmount, opts = {}) {
  const meta = getDisplayCurrencyMeta(opts.currency);
  const raw = Number(tomanAmount || 0);
  if (!isFinite(raw) || raw <= 0) return 0;
  if (meta.id === 'toman') return Math.round(raw);
  if (meta.id === 'stars') {
    const rate = meta.rate > 0 ? meta.rate : 1650;
    return opts.floorStars ? Math.floor(raw / rate) : Math.max(1, Math.round(raw / rate));
  }
  const rate = meta.rate > 0 ? meta.rate : 1;
  const converted = raw / rate;
  const dec = converted > 0 && converted < 0.01 ? Math.max(meta.decimals, 4) : meta.decimals;
  const factor = Math.pow(10, dec);
  return opts.roundUp
    ? Math.ceil((converted - 1e-12) * factor) / factor
    : Number(converted.toFixed(dec));
}

function convertDisplayNumberToToman(displayValue, opts = {}) {
  const meta = getDisplayCurrencyMeta(opts.currency);
  const val = Number(toEnglishDigits(String(displayValue ?? '')).replaceAll(',', '').trim());
  if (!isFinite(val) || val <= 0) return 0;
  if (meta.id === 'toman') return Math.round(val);
  const rate = meta.rate > 0 ? meta.rate : 1;
  return Math.round(val * rate);
}

function buildCurrencyInputConfig(baseTomanPresets = [], minToman = 0, opts = {}) {
  const meta = getDisplayCurrencyMeta(opts.currency);
  const isToman = meta.id === 'toman';
  const minDisp = convertTomanToDisplayNumber(minToman, { currency: meta.id, roundUp: true });
  const presets = (Array.isArray(baseTomanPresets) ? baseTomanPresets : []).map((tAmt) => {
    if (isToman) {
      const isEn = typeof isAppEn === 'function' ? isAppEn() : false;
      const label = tAmt >= 1000000
        ? (isEn ? `${Number((tAmt / 1000000).toFixed(2))}M` : `${Number((tAmt / 1000000).toFixed(2))} میلیون`)
        : (isEn ? `${Math.round(tAmt / 1000)}K` : `${Math.round(tAmt / 1000)} هزار`);
      return { toman: tAmt, value: tAmt, label };
    }
    const dispVal = convertTomanToDisplayNumber(tAmt, { currency: meta.id, roundUp: tAmt === minToman });
    const dispStr = dispVal.toLocaleString('en-US', {
      minimumFractionDigits: 0,
      maximumFractionDigits: Math.max(meta.decimals, 4),
    });
    return {
      toman: tAmt,
      value: dispVal,
      label: meta.id === 'stars' ? `${dispStr} ⭐️` : `${dispStr} ${meta.unit}`,
    };
  });
  return {
    currency: meta.id,
    meta,
    isToman,
    unit: meta.unit,
    minDisp,
    stepAttr: isToman ? String(opts.tomanStep || 5000) : (meta.id === 'stars' ? '1' : 'any'),
    presets,
  };
}

// DRY Accordion setup helper (supports dynamic RTL/LTR chevron direction)
const _ACCORDION_REGISTRY = [];

function _applyChevronDirectionState(body, chevron) {
  if (!body || !chevron) return;
  const isOpen = !body.classList.contains('hidden');
  const isSvgChevron = chevron.dataset?.chevronSvg === '1' || Boolean(chevron.querySelector?.('img, svg'));
  if (isSvgChevron) {
    chevron.style.transform = isOpen ? 'rotate(180deg)' : 'rotate(0deg)';
    return;
  }
  const isLtr = typeof document !== 'undefined' && document.documentElement?.dir === 'ltr';
  chevron.textContent = isLtr ? '▶' : '◀';
  chevron.style.transform = isOpen ? (isLtr ? 'rotate(90deg)' : 'rotate(-90deg)') : 'rotate(0deg)';
}

function syncAccordionChevrons() {
  for (const item of _ACCORDION_REGISTRY) {
    const body = document.getElementById(item.bodyId);
    const chevron = document.getElementById(item.chevronId);
    _applyChevronDirectionState(body, chevron);
  }
}

function setupAccordion(btnId, bodyId, chevronId = null) {
  const btn = document.getElementById(btnId);
  const body = document.getElementById(bodyId);
  const chevron = chevronId ? document.getElementById(chevronId) : null;
  if (btn && body) {
    if (chevron && !_ACCORDION_REGISTRY.some(x => x.btnId === btnId)) {
      _ACCORDION_REGISTRY.push({ btnId, bodyId, chevronId });
    }
    if (chevron) _applyChevronDirectionState(body, chevron);
    btn.setAttribute?.('aria-expanded', String(!body.classList.contains('hidden')));
    if (!btn.dataset.accordionBound) {
      btn.dataset.accordionBound = '1';
      btn.addEventListener('click', () => {
        body.classList.toggle('hidden');
        btn.setAttribute?.('aria-expanded', String(!body.classList.contains('hidden')));
        if (chevron) _applyChevronDirectionState(body, chevron);
      });
    }
  }
}

function formatDateToJalali(dateStr) {
  if (!dateStr) return '';
  try {
    const raw = String(dateStr).trim();
    let y;
    let m;
    let d;
    if (raw.includes('T') || raw.includes(' ')) {
      const dt = new Date(raw);
      if (!Number.isNaN(dt.getTime())) {
        y = dt.getFullYear();
        m = dt.getMonth() + 1;
        d = dt.getDate();
      }
    }
    if (!y) {
      const parts = raw.slice(0, 10).split('-').map(Number);
      if (parts.length === 3 && parts.every(n => Number.isFinite(n) && n > 0)) {
        [y, m, d] = parts;
      }
    }
    if (y && m && d) {
      const { jy, jm, jd } = gregorianToJalali(y, m, d);
      return `${jy}/${String(jm).padStart(2, '0')}/${String(jd).padStart(2, '0')}`;
    }
  } catch (e) {}
  return dateStr;
}

function formatLocalizedDate(dateInput, opts = {}) {
  if (!dateInput) return '';
  const { withTime = false } = opts;
  const raw = String(dateInput).trim();
  if (!raw) return '';
  if (_utilsIsEn()) {
    const d = new Date(dateInput);
    if (!Number.isNaN(d.getTime())) {
      const yyyy = d.getFullYear();
      const mm = String(d.getMonth() + 1).padStart(2, '0');
      const dd = String(d.getDate()).padStart(2, '0');
      if (withTime) {
        const hh = String(d.getHours()).padStart(2, '0');
        const mi = String(d.getMinutes()).padStart(2, '0');
        return `${yyyy}-${mm}-${dd} ${hh}:${mi}`;
      }
      return `${yyyy}-${mm}-${dd}`;
    }
    return /^\d{4}-\d{2}-\d{2}/.test(raw) ? raw.slice(0, 10) : raw;
  }
  const jalali = formatDateToJalali(raw);
  if (withTime && raw.includes('T')) {
    const d = new Date(raw);
    if (!Number.isNaN(d.getTime())) {
      const hh = String(d.getHours()).padStart(2, '0');
      const mi = String(d.getMinutes()).padStart(2, '0');
      return `${jalali} - ${hh}:${mi}`;
    }
  }
  return jalali;
}

// Convert Persian and Arabic digits and separators to standard English digits
function toEnglishDigits(str) {
  if (str === null || str === undefined) return '';
  const fa = ['۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹'];
  const ar = ['٠', '١', '٢', '٣', '٤', '٥', '٦', '٧', '٨', '٩'];
  let res = String(str);
  for (let i = 0; i < 10; i++) {
    res = res.replaceAll(fa[i], String(i)).replaceAll(ar[i], String(i));
  }
  // Normalize Persian decimal separator (٫) to dot and thousands separator (٬) to comma
  res = res.replaceAll('٫', '.').replaceAll('٬', ',');
  return res;
}

// Convert digits to Persian digits
function toPersianDigits(str) {
  if (str === null || str === undefined) return '';
  const fa = ['۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹'];
  const s = toEnglishDigits(str);
  let res = '';
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (ch >= '0' && ch <= '9') {
      res += fa[ch.charCodeAt(0) - 48];
    } else {
      res += ch;
    }
  }
  return res;
}

function formatPrice(amt) {
  if (amt == null || isNaN(amt)) return '0';
  return Number(amt).toLocaleString('en-US');
}

function formatNumber(num) {
  if (num === null || num === undefined || isNaN(Number(num))) return '0';
  const n = Number(num);
  const rounded = Number.isInteger(n) ? n.toString() : (Math.round(n * 100) / 100).toString();
  const [intPart, decPart] = rounded.split('.');
  const formattedInt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return decPart !== undefined ? `${formattedInt}.${decPart}` : formattedInt;
}

const UI_ICON_FILES = {
  dashboard: 'dashboard',
  reports: 'reports',
  shop: 'shop',
  wallet: 'wallet',
  profile: 'profile',
  users: 'users',
  plans: 'package',
  nodes: 'nodes',
  finance: 'finance',
  settings: 'settings',
  chat: 'chat',
  sync: 'sync',
  sun: 'sun',
  moon: 'moon',
  award: 'trophy',
  medal_gold: 'medal-gold',
  medal_silver: 'medal-silver',
  medal_bronze: 'medal-bronze',
  crown: 'crown',
  diamond: 'diamond',
  star: 'star',
  flame: 'flame',
  rocket: 'rocket',
  zap: 'zap',
  clock: 'clock',
  coins: 'coins',
  shield: 'shield',
  lock_shield: 'lock-shield',
  gamepad: 'gamepad',
  play: 'play',
  route: 'nodes',
  layers: 'layers',
  package: 'package',
  sparkles: 'star',
  ticket: 'ticket',
  gift: 'gift',
  wheel: 'wheel',
  phone: 'phone',
  globe: 'globe',
  edit: 'edit',
  copy: 'copy',
  pause: 'pause',
  github: 'github',
  play_btn: 'play-btn',
  trash: 'trash',
  trophy: 'trophy',
  credit_card: 'credit-card',
  image: 'photo',
  inbox: 'inbox',
  ban: 'ban',
  recycle: 'recycle',
  cart: 'shop',
  database: 'database',
  lightning: 'zap',
  calendar: 'calendar',
  check: 'check',
  warning: 'warning',
  alert: 'warning',
  info: 'lightbulb',
  lightbulb: 'lightbulb',
  plus: 'plus',
  receipt: 'receipt',
  link: 'link',
  support: 'support',
  faq: 'faq',
  tutorial: 'tutorial',
  cross: 'close',
  cake: 'cake',
  birthday: 'cake',
  key: 'key',
  bell: 'bell',
  desktop: 'desktop',
  antenna: 'signal',
  signal: 'signal',
  sunrise: 'sunrise',
  sunset: 'sunset',
  wifi: 'wifi',
  search: 'search',
  pie_chart: 'pie-chart',
  cloud: 'cloud',
  cpu: 'cpu',
  email: 'email',
  gauge: 'gauge',
  power: 'power',
  send: 'send',
  trend: 'trend',
  tv: 'tv',
  verified: 'verified',
};

function uiIcon(name, className = 'w-4 h-4') {
  const file = UI_ICON_FILES[name] || name || 'star';
  const src = (typeof window !== 'undefined' && typeof window.resolveUiIconSrc === 'function')
    ? window.resolveUiIconSrc(file, 'fl2')
    : `/static/img/icons/${file}.svg?v=fl2`;
  return `<img src="${src}" class="ui-icon ui-icon-img shrink-0 ${className}" alt="" aria-hidden="true" loading="eager" />`;
}

const EMOJI_TO_UI_ICON = {
  // Medals kept as native vibrant emojis per user preference
  '💎': 'diamond',
  '👑': 'crown',
  '🏆': 'trophy',
  '🎖️': 'award',
  '🎖': 'award',
  '⭐': 'star',
  '⭐️': 'star',
  '🌟': 'star',
  '✨': 'star',
  '🎉': 'gift',
  '🔥': 'flame',
  '📅': 'calendar',
  '🗓': 'calendar',
  '🗓️': 'calendar',
  '📆': 'calendar',
  '🌙': 'moon',
  '☀️': 'sun',
  '☀': 'sun',
  '🌅': 'sunrise',
  '🌆': 'sunset',
  '🎫': 'ticket',
  '🎟️': 'ticket',
  '🎟': 'ticket',
  '⚙️': 'settings',
  '⚙': 'settings',
  '🛡️': 'shield',
  '🛡': 'shield',
  '🔐': 'lock_shield',
  '🔒': 'lock_shield',
  '🚫': 'ban',
  '⛔️': 'ban',
  '⛔': 'ban',
  '🎧': 'support',
  '🎂': 'cake',
  '💳': 'credit_card',
  '💰': 'wallet',
  '🪙': 'coins',
  '🧾': 'receipt',
  '📊': 'pie_chart',
  '📈': 'trend',
  '📜': 'reports',
  '📧': 'email',
  '✉️': 'email',
  '✉': 'email',
  '📩': 'email',
  '☁️': 'cloud',
  '☁': 'cloud',
  '🔌': 'power',
  '🏎️': 'gauge',
  '✈️': 'send',
  '🛫': 'send',
  '💠': 'diamond',
  '🪪': 'verified',
  '📺': 'tv',
  '⚡': 'zap',
  '⚡️': 'zap',
  '⏳': 'clock',
  '🕒': 'clock',
  '⏱': 'clock',
  '⏱️': 'clock',
  '⏰': 'clock',
  '📦': 'package',
  '🎁': 'gift',
  '🎡': 'wheel',
  '👥': 'users',
  '👤': 'profile',
  '📱': 'phone',
  '📞': 'phone',
  '💬': 'chat',
  '📨': 'chat',
  '🌐': 'globe',
  '🌍': 'globe',
  '🚀': 'rocket',
  '🔍': 'search',
  '🔎': 'search',
  '💡': 'lightbulb',
  'ℹ️': 'lightbulb',
  'ℹ': 'lightbulb',
  '🔔': 'bell',
  '🔄': 'sync',
  '📋': 'copy',
  '🔗': 'link',
  '🔑': 'key',
  '📡': 'antenna',
  '📶': 'signal',
  '〰️': 'signal',
  '🖥': 'desktop',
  '🖥️': 'desktop',
  '💻': 'desktop',
  '📺': 'tv',
  '🎮': 'gamepad',
  '🧹': 'trash',
  '🗑️': 'trash',
  '🗑': 'trash',
  '✏️': 'edit',
  '✏': 'edit',
  '➕': 'plus',
  '✅': 'check',
  '✓': 'check',
  '⚠️': 'warning',
  '⚠': 'warning',
  '❌': 'cross',
  '✕': 'cross',
  '🛒': 'cart',
  '🏷': 'ticket',
  '🏷️': 'ticket',
  '🎨': 'sun',
  '🎲': 'wheel',
  '🥇': 'medal-gold',
  '🥈': 'medal-silver',
  '🥉': 'medal-bronze',
  '👑': 'crown',
  '💎': 'diamond',
  '💸': 'finance',
  '🧧': 'gift',
  '🎯': 'trophy',
  '♾️': 'sync',
  '♾': 'sync',
  '🤝': 'users',
  '👁️': 'search',
  '👁': 'search',
  '🟢': 'check',
  '🔴': 'cross',
  '🟡': 'warning',
  '🏢': 'shop',
  '🚗': 'route',
  '🐦': 'globe',
  '💧': 'diamond',
  '🐕': 'coins',
};

function uiEmojiIcon(emojiOrKey, className = 'w-4 h-4') {
  const raw = String(emojiOrKey || '').trim();
  const key = EMOJI_TO_UI_ICON[raw] || (UI_ICON_FILES[raw] ? raw : null);
  if (key) return uiIcon(key, className);
  const flagCc = getCountryCodeFromEmoji(raw);
  if (flagCc) return renderFlagHtml(flagCc, 'w-5 h-3.5 inline-block rounded-[3px] shadow-xs object-cover align-middle shrink-0');
  return `<span aria-hidden="true">${escapeHtml(raw)}</span>`;
}

function getFlagEmoji(code) {
  if (!code || code.length !== 2) return '🌐';
  const c = code.toUpperCase();
  const offset = 127397;
  return String.fromCodePoint(c.charCodeAt(0) + offset, c.charCodeAt(1) + offset);
}

function getCountryCodeFromEmoji(emoji) {
  if (!emoji || typeof emoji !== 'string') return '';
  const chars = [...emoji.trim()];
  if (chars.length === 2) {
    const c1 = chars[0].codePointAt(0) - 127397;
    const c2 = chars[1].codePointAt(0) - 127397;
    if (c1 >= 65 && c1 <= 90 && c2 >= 65 && c2 <= 90) {
      return String.fromCharCode(c1, c2).toUpperCase();
    }
  }
  return '';
}

function renderFlagHtml(countryCodeOrEmoji, className = 'w-4 h-3 inline-block rounded-xs shadow-xs object-cover align-middle') {
  if (!countryCodeOrEmoji) return '<span class="inline-block">🌐</span>';
  const str = String(countryCodeOrEmoji).trim();
  if (str === '🌐' || str === '🖥️') return `<span class="inline-block">${str}</span>`;
  let cc = '';
  if (str.length === 2 && /^[a-zA-Z]{2}$/.test(str)) {
    cc = str.toUpperCase();
  } else {
    cc = getCountryCodeFromEmoji(str);
  }
  if (cc && cc.length === 2) {
    const code = cc.toLowerCase();
    const fallback = getFlagEmoji(cc);
    return `<img src="/static/img/flags/${code}.svg" class="${className}" alt="${cc}" title="${cc}" data-img-fallback="text" data-fallback-text="${escapeHtml(fallback)}" loading="lazy" />`;
  }
  return `<span class="inline-block">${escapeHtml(str)}</span>`;
}


function formatSpeed(bytesPerSec) {
  const bytes = Number(bytesPerSec || 0);
  if (!bytes || bytes <= 0) return '0 B/s';
  const units = ['B/s', 'KB/s', 'MB/s', 'GB/s'];
  let i = 0;
  let val = bytes;
  while (val >= 1024 && i < units.length - 1) {
    val /= 1024;
    i++;
  }
  return `${val.toFixed(val >= 10 ? 1 : 2)} ${units[i]}`;
}

function formatChatTimestamp(m) {
  if (!m) return '';
  if (m.timestamp) {
    const tsMs = m.timestamp > 1e11 ? m.timestamp : m.timestamp * 1000;
    const d = new Date(tsMs);
    if (!isNaN(d.getTime())) {
      return d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    }
  }
  if (m.created_at) {
    if (typeof m.created_at === 'string' && m.created_at.includes('T')) {
      const d = new Date(m.created_at);
      if (!isNaN(d.getTime())) {
        return d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
      }
    }
    return m.created_at;
  }
  return '';
}

function dismissSplash() {
  const splash = document.getElementById('splashScreen');
  const splashBar = document.getElementById('splashBar');
  if (!splash || splash.classList.contains('hidden')) return;

  if (splashBar) splashBar.style.width = '100%';
  splash.style.opacity = '0';
  splash.style.pointerEvents = 'none';
  setTimeout(() => {
    splash.classList.add('hidden');
  }, 220);
}

function clearSkeletonValues(scope) {
  const root = typeof scope === 'string'
    ? document.querySelector(scope)
    : (scope && scope.querySelectorAll ? scope : document);
  if (!root) return;
  root.querySelectorAll('.skeleton-val').forEach((el) => {
    el.classList.remove('skeleton-val');
  });
}


function _replaceFlagEmojisHtml(escapedText) {
  return String(escapedText).replace(/[\u{1F1E6}-\u{1F1FF}]{2}/gu, (m) => (
    renderFlagHtml(m, 'w-4 h-3 inline-block rounded-[2px] shadow-xs object-cover align-middle')
  ));
}

// Plan Title Formatter (places icon on the visual left of the plan name)
function formatPlanTitle(name, options = {}) {
  if (!name) return options.plainText ? _utilsTr('💎 پلن', '💎 Plan') : '';
  const emojiRegex = /(?:[\u{1F1E6}-\u{1F1FF}]{2}|[\p{Extended_Pictographic}\u{1F300}-\u{1F9FF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}])/gu;
  const str = String(name).trim();
  const emojis = str.match(emojiRegex);
  const cleanText = str.replace(emojiRegex, '').trim();
  let emojiStr = (emojis && emojis.length > 0) ? emojis.join('') : (options.defaultIcon || '');

  if (!emojiStr) {
    const lowerName = str.toLowerCase();
    if (lowerName.includes('طلایی') || lowerName.includes('gold')) emojiStr = '🥇';
    else if (lowerName.includes('نقره') || lowerName.includes('silver')) emojiStr = '🥈';
    else if (lowerName.includes('برنز') || lowerName.includes('bronze')) emojiStr = '🥉';
    else if (lowerName.includes('الماس') || lowerName.includes('diamond')) emojiStr = '💎';
    else if (lowerName.includes('ویژه') || lowerName.includes('vip')) emojiStr = '👑';
  }

  // Universal Rule: In HTML UI, icons default to the visual left of the plan name across the entire app
  const isIconLeft = (options.iconPosition === 'left' || options.iconLeft) ? true : (options.iconPosition === 'right' ? false : !options.plainText);

  if (options.plainText) {
    const icon = emojiStr || '💎';
    const textOut = options.raw ? cleanText : escapeHtml(cleanText);
    if (isIconLeft) {
      return textOut ? `${textOut} ${icon}` : icon;
    }
    return textOut ? `${icon} ${textOut}` : icon;
  }

  const emojiHtml = emojiStr ? _replaceFlagEmojisHtml(escapeHtml(emojiStr)) : '';
  const cleanTextHtml = _replaceFlagEmojisHtml(escapeHtml(cleanText));

  if (!emojiHtml) {
    return `<bdi dir="ltr" class="inline-block font-bold select-all">${_replaceFlagEmojisHtml(escapeHtml(name))}</bdi>`;
  }
  if (!cleanText) {
    return `<span class="inline-flex items-center justify-center text-base">${emojiHtml}</span>`;
  }
  if (isIconLeft) {
    return `<span class="inline-flex items-center gap-1.5" dir="ltr"><span class="shrink-0 inline-flex items-center text-base">${emojiHtml}</span><bdi dir="ltr" class="font-bold select-all">${cleanTextHtml}</bdi></span>`;
  }
  return `<span class="inline-flex items-center gap-1.5" dir="ltr"><bdi dir="ltr" class="font-bold select-all">${cleanTextHtml}</bdi><span class="shrink-0 inline-flex items-center text-base">${emojiHtml}</span></span>`;
}

function buildRefLink(botUsername, userId) {
  const uid = userId != null ? String(userId).trim() : '';
  const cleanUser = botUsername ? String(botUsername).replace(/^@/, '').trim() : '';
  return cleanUser ? `https://t.me/${cleanUser}?start=ref_${uid}` : `https://t.me/?start=ref_${uid}`;
}

function bindModal(modalId, closeBtnId) {
  const modalEl = typeof modalId === 'string' ? document.getElementById(modalId) : modalId;
  const closeBtnEl = typeof closeBtnId === 'string' ? document.getElementById(closeBtnId) : closeBtnId;
  if (!modalEl) return { open: () => {}, close: () => {} };

  const onKeyDown = (e) => {
    if (e.key === 'Escape' || e.key === 'Esc') {
      close();
    }
  };

  const open = () => {
    modalEl.classList.remove('hidden');
    document.addEventListener('keydown', onKeyDown);
    const focusable = modalEl.querySelector('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
    if (focusable) {
      setTimeout(() => focusable.focus(), 50);
    }
  };

  const close = () => {
    modalEl.classList.add('hidden');
    document.removeEventListener('keydown', onKeyDown);
  };

  if (closeBtnEl) closeBtnEl.addEventListener('click', close);
  modalEl.addEventListener('click', (e) => {
    if (e.target === modalEl) close();
  });
  return { open, close };
}

/**
 * Single Source of Truth (SSOT) Traffic Parser & Formatter with BiDi Isolation.
 */
function isGbOnlyUnitMode() {
  try {
    return typeof localStorage !== 'undefined' && localStorage.getItem('user_unit_format') === 'gb_only';
  } catch (_) {
    return false;
  }
}

function fmtTrafficValue(val, isBytes = false) {
  if (val === null || val === undefined || val === '' || typeof val === 'object' || typeof val === 'symbol' || typeof val === 'function') return null;
  const gbOnly = isGbOnlyUnitMode();
  let num = 0;
  let unit = 'GB';

  if (typeof val === 'string') {
    // Strip BiDi isolation/control marks server formatters may embed (LRI/PDI/LRM/RLM etc.)
    const trimmed = val.trim().replace(/[\u200E\u200F\u202A-\u202E\u2066-\u2069]/g, '');
    if (trimmed.startsWith('--') || trimmed === '—' || trimmed === '-') return null;
    const match = trimmed.match(/^([\d.,]+)\s*([A-Za-z]+)?$/);
    if (match) {
      num = parseFloat(match[1].replace(/,/g, '')) || 0;
      unit = (match[2] || 'GB').toUpperCase();
      if (gbOnly && unit === 'TB') {
        num = num * 1024;
        unit = 'GB';
      }
    } else {
      num = parseFloat(trimmed.replace(/,/g, '')) || 0;
    }
  } else {
    num = Number(val);
    if (isNaN(num)) return null;

    if (isBytes) {
      const TB_BYTES = 1099511627776; // 1024^4
      const GB_BYTES = 1073741824;    // 1024^3
      const MB_BYTES = 1048576;       // 1024^2

      if (!gbOnly && num >= TB_BYTES) {
        num = num / TB_BYTES;
        unit = 'TB';
      } else if (num >= GB_BYTES || (gbOnly && num >= 104857600)) {
        num = num / GB_BYTES;
        unit = 'GB';
      } else if (num >= MB_BYTES || num > 0) {
        num = num / MB_BYTES;
        unit = 'MB';
      } else {
        num = 0;
        unit = 'GB';
      }
    } else {
      // Value in Gigabytes
      if (!gbOnly && num >= 1024) {
        num = num / 1024;
        unit = 'TB';
      } else if (!gbOnly && num > 0 && num < 0.1) {
        num = num * 1024;
        unit = 'MB';
      } else {
        unit = 'GB';
      }
    }
  }
  return { num, unit };
}

function fmtTraffic(val, options = {}) {
  const {
    isBytes = false,
    persianDigits = false,
    persianUnit = false,
    html = true,
    placeholder = '-- GB',
    precision = 2
  } = options;

  const parsed = fmtTrafficValue(val, isBytes);
  if (!parsed) {
    return html ? `<span class="num-bidi">${escapeHtml(placeholder)}</span>` : placeholder;
  }

  let numStr = parsed.num.toFixed(precision);
  if (numStr.includes('.')) {
    numStr = numStr.replace(/\.?0+$/, '');
  }

  let displayUnit = parsed.unit;
  if (persianUnit && !_utilsIsEn()) {
    if (displayUnit === 'TB') displayUnit = 'ترابایت';
    else if (displayUnit === 'GB') displayUnit = 'گیگابایت';
    else if (displayUnit === 'MB') displayUnit = 'مگابایت';
    else if (displayUnit === 'KB') displayUnit = 'کیلوبایت';
  }

  const finalDigits = numStr;
  const formatted = `${finalDigits} ${displayUnit}`;
  if (html) {
    return `<span class="num-bidi">${escapeHtml(formatted)}</span>`;
  }
  if (options.isolate) {
    return `\u2066${formatted}\u2069`;
  }
  return formatted;
}

function getDonutPalette(isLight = false) {
  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    try {
      const s = getComputedStyle(document.documentElement);
      const vars = [1, 2, 3, 4, 5, 6].map(i => s.getPropertyValue(`--chart-${i}`)?.trim());
      if (vars.every(Boolean)) return vars;
    } catch (e) {}
  }
  return isLight
    ? ['#0284c7', '#7c3aed', '#be123c', '#b45309', '#047857', '#4338ca']
    : ['#38bdf8', '#a78bfa', '#fb7185', '#fbbf24', '#34d399', '#818cf8'];
}

function getChartThemeTokens(isLight = false) {
  const defaultTooltip = {
    bg: isLight ? '#ffffff' : '#111a2e',
    title: isLight ? '#0f172a' : '#e2e8f0',
    body: isLight ? '#0369a1' : '#38bdf8',
    border: isLight ? '#cbd5e1' : '#334155',
  };

  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    try {
      const s = getComputedStyle(document.documentElement);
      const getVar = name => s.getPropertyValue(name)?.trim() || '';
      const success = getVar('--c-success');
      const accent = getVar('--c-accent');
      const warn = getVar('--c-warn');
      const textMain = getVar('--text-main');
      const textMuted = getVar('--text-muted');
      const chartGrid = getVar('--chart-grid');
      const chartTick = getVar('--chart-tick');
      const frameBg = getVar('--frame-bg');
      const tooltip = {
        bg: getVar('--chart-tooltip-bg') || defaultTooltip.bg,
        title: getVar('--chart-tooltip-text') || textMain || defaultTooltip.title,
        body: accent || defaultTooltip.body,
        border: getVar('--chart-tooltip-border') || defaultTooltip.border,
      };
      if (success && accent && warn) {
        return {
          success,
          accent,
          warn,
          grid: chartGrid || (isLight ? 'rgba(148, 163, 184, 0.28)' : 'rgba(148, 163, 184, 0.14)'),
          tick: chartTick || textMuted || (isLight ? '#475569' : '#94a3b8'),
          legend: textMain || (isLight ? '#0f172a' : '#e2e8f0'),
          pointBorder: isLight ? '#ffffff' : (frameBg || '#111a2e'),
          tooltip,
          tooltipBg: tooltip.bg,
          tooltipTitle: tooltip.title,
          tooltipBody: tooltip.body,
          tooltipBorder: tooltip.border,
        };
      }
    } catch (e) {}
  }
  const tooltip = defaultTooltip;
  const tooltipBg = tooltip.bg;
  const tooltipTitle = tooltip.title;
  const tooltipBody = tooltip.body;
  const tooltipBorder = tooltip.border;
  return isLight
    ? {
        success: '#047857',
        accent: '#0369a1',
        warn: '#b45309',
        grid: 'rgba(148, 163, 184, 0.28)',
        tick: '#475569',
        legend: '#0f172a',
        pointBorder: '#ffffff',
        tooltip,
        tooltipBg,
        tooltipTitle,
        tooltipBody,
        tooltipBorder,
      }
    : {
        success: '#34d399',
        accent: '#38bdf8',
        warn: '#fbbf24',
        grid: 'rgba(148, 163, 184, 0.14)',
        tick: '#94a3b8',
        legend: '#e2e8f0',
        pointBorder: '#111a2e',
        tooltip,
        tooltipBg,
        tooltipTitle,
        tooltipBody,
        tooltipBorder,
      };
}

function fmtMoney(amount, currency) {
  const unit = currency !== undefined
    ? currency
    : (_utilsIsEn() ? 'Toman' : 'تومان');
  if (amount == null || isNaN(amount)) return `0 ${unit}`;
  return `${formatPrice(amount)} ${unit}`;
}

function fmtCompact(val) {
  const num = typeof val === 'number' ? val : parseFloat(val) || 0;
  if (num >= 1000000) return `${(num / 1000000).toFixed(1)}M`;
  if (num >= 1000) return `${(num / 1000).toFixed(0)}K`;
  return String(num);
}

function formatDeviceDate(isoStr) {
  if (!isoStr) return '';
  try {
    const dateObj = new Date(isoStr);
    if (!isNaN(dateObj.getTime())) {
      const loc = _utilsIsEn() ? 'en-US' : 'fa-IR';
      const dateStr = dateObj.toLocaleDateString(loc);
      const timeStr = dateObj.toLocaleTimeString(loc, { hour: '2-digit', minute: '2-digit', hour12: false });
      return `${toEnglishDigits(timeStr)} - ${toEnglishDigits(dateStr)}`;
    }
  } catch (e) {}
  return String(isoStr);
}

function parseDeviceMeta(d = {}) {
  const rawPlatform = String(d.platform || d.os || '')
    .replace(/\b(windows\s+1[01])\s+10\.0(?:\.\d+)*\b/gi, '$1')
    .trim();
  let rawOsVer = String(d.osVersion || d.platformVersion || '').trim();
  const ua = String(d.userAgent || d.user_agent || '').trim();

  if (rawPlatform && rawOsVer) {
    const pLow = rawPlatform.toLowerCase();
    const hasVerInPlatform = /\d/.test(rawPlatform);
    const majorVer = rawOsVer.split('.')[0];
    const majorAlreadyInPlatform = Boolean(
      majorVer && new RegExp(`(?:^|\\D)${majorVer.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:$|\\D)`).test(rawPlatform)
    );
    if (hasVerInPlatform && ((pLow.includes('windows') && /^10(?:\.0+)?(?:\.\d+)?$/i.test(rawOsVer)) || majorAlreadyInPlatform)) {
      rawOsVer = '';
    } else if (pLow.includes('windows') && /^10\.0(?:\.0+)?$/i.test(rawOsVer)) {
      rawOsVer = '10';
    }
  }

  let resolvedOs = [rawPlatform, rawOsVer].filter(Boolean).join(' ').trim();
  if (!resolvedOs && ua) {
    const uaLow = ua.toLowerCase();
    if (uaLow.includes('android')) resolvedOs = 'Android';
    else if (uaLow.includes('iphone') || uaLow.includes('ipad') || uaLow.includes('ios')) resolvedOs = 'iOS';
    else if (uaLow.includes('windows')) resolvedOs = 'Windows';
    else if (uaLow.includes('mac os') || uaLow.includes('macos') || uaLow.includes('darwin')) resolvedOs = 'macOS';
    else if (uaLow.includes('linux')) resolvedOs = 'Linux';
  }

  const pCheck = (rawPlatform || resolvedOs || ua).toLowerCase();
  let icon = '📱';
  let osIconName = 'phone';
  if (pCheck.includes('android')) {
    icon = '🤖';
    osIconName = 'android';
  } else if (pCheck.includes('ios') || pCheck.includes('iphone') || pCheck.includes('ipad')) {
    icon = '🍏';
    osIconName = 'ios';
  } else if (pCheck.includes('mac') || pCheck.includes('darwin') || pCheck.includes('apple')) {
    icon = '🍏';
    osIconName = 'macos';
  } else if (pCheck.includes('windows')) {
    icon = '💻';
    osIconName = 'windows';
  } else if (pCheck.includes('linux')) {
    icon = '🐧';
    osIconName = 'linux';
  }

  const model = d.deviceModel || d.model || d.brand || rawPlatform || _utilsTr('دستگاه متصل', 'Connected Device');
  const ip = d.requestIp || d.ip || d.lastIp || d.clientIp || '—';
  const hwid = d.hwid || d.id || '';

  let cleanUa = ua;
  if (ua) {
    const clients = [
      'v2rayNG', 'PattNG', 'PattN', 'Zedsecure', 'ZedSecure', 'Happ', 'Hiddify', 'Streisand',
      'V2Box', 'Incy', 'NekoBox', 'ClashMeta', 'Clash', 'Sing-box', 'sing-box',
      'Shadowrocket', 'Quantumult', 'Surge', 'Loon', 'Foxray', 'Karing', 'Wings',
      'WireGuard', 'Outline'
    ];
    let matched = false;
    for (const c of clients) {
      const regex = new RegExp(`(${c})[/\\s]?([0-9]+(?:\\.[0-9]+)*)?`, 'i');
      const m = ua.match(regex);
      if (m) {
        cleanUa = m[2] ? `${m[1]} ${m[2]}` : m[1];
        matched = true;
        break;
      }
    }
    if (!matched) {
      cleanUa = ua.replace(/\s*\([^)]*\)/g, '').trim().split(/[\s;]/)[0] || ua;
      cleanUa = cleanUa.replace('/', ' ').trim();
    }
  }

  const addedRaw = d.createdAt || d.created_at || d.addedAt;
  const updatedRaw = d.updatedAt || d.updated_at || d.lastSeen || d.lastActivity;
  return {
    icon,
    osIconName,
    model,
    ip,
    hwid,
    ua,
    cleanUa,
    resolvedOs,
    addedDate: formatDeviceDate(addedRaw),
    updatedDate: formatDeviceDate(updatedRaw),
  };
}

if (typeof window !== 'undefined') {
  window.uiIcon = uiIcon;
  window.uiEmojiIcon = uiEmojiIcon;
  window.renderFlagHtml = renderFlagHtml;
  window.getCountryCodeFromEmoji = getCountryCodeFromEmoji;
  window.toEnglishDigits = toEnglishDigits;
  window.toPersianDigits = toPersianDigits;
  window.formatPrice = formatPrice;
  window.formatNumber = formatNumber;
  window.getFlagEmoji = getFlagEmoji;
  window.formatSpeed = formatSpeed;
  window.formatChatTimestamp = formatChatTimestamp;
  window.dismissSplash = dismissSplash;
  window.clearSkeletonValues = clearSkeletonValues;
  window.formatDateToJalali = formatDateToJalali;
  window.formatLocalizedDate = formatLocalizedDate;
  window.formatPlanTitle = formatPlanTitle;
  window.buildRefLink = buildRefLink;
  window.bindModal = bindModal;
  window.fmtTrafficValue = fmtTrafficValue;
  window.fmtTraffic = fmtTraffic;
  window.fmtMoney = fmtMoney;
  window.fmtCompact = fmtCompact;
  window.formatDeviceDate = formatDeviceDate;
  window.parseDeviceMeta = parseDeviceMeta;
  window.getDonutPalette = getDonutPalette;
  window.getChartThemeTokens = getChartThemeTokens;
}

// Centralized priority registry for Escape-key dismissal handlers (SSOT)
const _escapeHandlers = new Map();
function registerEscapeHandler(id, handler, { priority = 0 } = {}) {
  const key = String(id || '').trim();
  if (!key) return;
  if (typeof handler !== 'function') {
    _escapeHandlers.delete(key);
    return;
  }
  _escapeHandlers.set(key, { handler, priority: Number(priority) || 0 });
}
function _dispatchEscapeHandlers(e) {
  const entries = Array.from(_escapeHandlers.values()).sort((a, b) => b.priority - a.priority);
  for (const entry of entries) {
    if (entry.handler(e) === true) {
      e?.stopPropagation?.();
      return true;
    }
  }
  return false;
}
if (typeof window !== 'undefined') {
  window.registerEscapeHandler = registerEscapeHandler;
}

// Global keyboard accessibility: Tab focus trap in open modal, Enter/Space on [role="button"], Escape to close top dialog
if (typeof window !== 'undefined' && typeof document !== 'undefined' && !window.__remnaA11yBound) {
  window.__remnaA11yBound = true;
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Tab') {
      const topModal = getTopOpenModal();
      if (!topModal) return;
      const focusables = _getFocusableInModal(topModal);
      if (!focusables.length) {
        e.preventDefault();
        try { topModal.focus({ preventScroll: true }); } catch (_) {}
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const active = document.activeElement;
      if (!topModal.contains(active)) {
        e.preventDefault();
        try { (e.shiftKey ? last : first).focus({ preventScroll: true }); } catch (_) {}
        return;
      }
      if (e.shiftKey && (active === first || active === topModal)) {
        e.preventDefault();
        try { last.focus({ preventScroll: true }); } catch (_) {}
      } else if (!e.shiftKey && active === last) {
        e.preventDefault();
        try { first.focus({ preventScroll: true }); } catch (_) {}
      }
      return;
    }

    if (e.key === 'Escape') {
      if (_dispatchEscapeHandlers(e)) return;
      const openModals = Array.from(document.querySelectorAll('[role="dialog"][aria-modal="true"]:not(.hidden)'));
      const topModal = getTopOpenModal() || openModals[openModals.length - 1];
      if (!topModal) return;
      if (topModal.id === 'confirmActionModal') {
        const cancelConfirm = document.getElementById('confirmModalCancelBtn');
        if (cancelConfirm && typeof cancelConfirm.click === 'function') {
          cancelConfirm.click();
          return;
        }
      }
      if (topModal.id === 'revokeModal') {
        const cancelRevoke = document.getElementById('cancelRevokeBtn');
        if (cancelRevoke && typeof cancelRevoke.click === 'function') {
          cancelRevoke.click();
          return;
        }
      }
      const closeBtn = topModal.querySelector('.modal-close-btn');
      if (closeBtn && typeof closeBtn.click === 'function') {
        closeBtn.click();
      } else if (topModal.id) {
        closeModal(topModal.id);
      } else {
        topModal.click();
      }
      return;
    }

    if (e.key === 'Enter' || e.key === ' ') {
      const target = e.target;
      if (!target || typeof target.closest !== 'function') return;
      const tag = target.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || tag === 'BUTTON' || tag === 'A') return;
      if (target.closest('[data-keydown]')) return;
      const roleBtn = target.closest('[role="button"][tabindex="0"]');
      if (roleBtn) {
        e.preventDefault();
        roleBtn.click();
      }
    }
  });
}

// Telegram Mini App chrome & validated themeParams synchronization (SSOT)
function _validHexColor(val) {
  return typeof val === 'string' && /^#[0-9a-f]{6}$/i.test(val.trim()) ? val.trim() : '';
}

function syncTelegramChromeColors(isLight, tgInstance = null) {
  const webApp = tgInstance || (typeof window !== 'undefined' ? window.Telegram?.WebApp : null);
  if (!webApp) return;
  const hColor = isLight ? '#f1f5f9' : '#111a2e';
  const bColor = isLight ? '#f1f5f9' : '#0c1220';
  const isGlass = typeof document !== 'undefined' && document.documentElement?.getAttribute('data-surface') === 'glass';
  const targetH = isGlass ? (isLight ? '#cfdcf0' : '#050811') : hColor;
  const targetB = isGlass ? (isLight ? '#cfdcf0' : '#060a14') : bColor;
  try { webApp.setHeaderColor?.(targetH); } catch (e) {}
  try { webApp.setBackgroundColor?.(targetB); } catch (e) {}
  try { webApp.setBottomBarColor?.(targetH); } catch (e) {}
}

function syncTelegramThemeParams(tgInstance = null) {
  if (typeof document === 'undefined') return;
  const webApp = tgInstance || (typeof window !== 'undefined' ? window.Telegram?.WebApp : null);
  const rootStyle = document.documentElement.style;
  if (!webApp) return;
  const tp = webApp.themeParams || {};
  const accent = _validHexColor(tp.accent_text_color || tp.link_color);
  const btnColor = _validHexColor(tp.button_color);
  const btnText = _validHexColor(tp.button_text_color);
  const secBg = _validHexColor(tp.secondary_bg_color);
  if (accent) rootStyle.setProperty('--tg-accent-color', accent);
  if (btnColor) rootStyle.setProperty('--tg-button-color', btnColor);
  if (btnText) rootStyle.setProperty('--tg-button-text-color', btnText);
  if (secBg) rootStyle.setProperty('--tg-secondary-bg-color', secBg);
  const stableH = Number(webApp.viewportStableHeight || 0);
  if (stableH > 0) {
    rootStyle.setProperty('--tg-viewport-stable-height', `${Math.round(stableH)}px`);
  }
}

function initViewportKeyboardAdapter() {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  if (window.__remnaViewportVkbBound) return;
  window.__remnaViewportVkbBound = true;

  const updateVkbOffset = () => {
    const vv = window.visualViewport;
    let vkb = 0;
    if (vv && window.innerHeight > 0) {
      const diff = Math.round(window.innerHeight - (vv.height + (vv.offsetTop || 0)));
      if (diff >= 80) vkb = diff;
    }
    document.documentElement.style.setProperty('--vkb-offset', `${vkb}px`);
    document.documentElement.classList.toggle('vkb-open', vkb > 0);
  };

  if (window.visualViewport) {
    window.visualViewport.addEventListener('resize', updateVkbOffset, { passive: true });
    window.visualViewport.addEventListener('scroll', updateVkbOffset, { passive: true });
  }
  window.addEventListener('resize', updateVkbOffset, { passive: true });

  document.addEventListener('focusin', (e) => {
    const target = e.target;
    if (!target || typeof target.closest !== 'function') return;
    const tag = target.tagName;
    if (tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT') return;
    if (target.type === 'checkbox' || target.type === 'radio' || target.type === 'hidden') return;
    if (!target.closest('#contentArea, #adminContentArea, .modal-card')) return;
    setTimeout(() => {
      updateVkbOffset();
      try { target.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } catch (_) {}
    }, 180);
  });
}

function nativeConfirm(message) {
  const text = String(message || '');
  const webApp = typeof window !== 'undefined' ? window.Telegram?.WebApp : null;
  const canTgConfirm = Boolean(
    webApp && typeof webApp.showConfirm === 'function' &&
    (typeof webApp.isVersionAtLeast !== 'function' || webApp.isVersionAtLeast('6.2'))
  );
  if (canTgConfirm) {
    return new Promise((resolve) => {
      try {
        webApp.showConfirm(text, (ok) => resolve(Boolean(ok)));
      } catch (_) {
        resolve(typeof window.confirm === 'function' ? window.confirm(text) : false);
      }
    });
  }
  return Promise.resolve(typeof window !== 'undefined' && typeof window.confirm === 'function' ? window.confirm(text) : false);
}

function _findHorizontalScrollTarget(startEl) {
  if (typeof window === 'undefined' || typeof getComputedStyle !== 'function') return null;
  let el = startEl && startEl.nodeType === 1 ? startEl : startEl?.parentElement;
  while (el && el !== document.documentElement && el !== document.body) {
    if (el.classList?.contains('media-lightbox-viewport')) return null;
    const style = getComputedStyle(el);
    const ox = style?.overflowX || '';
    const isScrollableX = ox === 'auto' || ox === 'scroll' || el.classList?.contains('overflow-x-auto');
    if (isScrollableX && (el.scrollWidth - el.clientWidth) > 1) {
      const hasVerticalOverflow = (el.scrollHeight - el.clientHeight) > 2 && (style.overflowY === 'auto' || style.overflowY === 'scroll');
      if (!hasVerticalOverflow) return el;
    }
    el = el.parentElement;
  }
  return null;
}

function initDesktopScrollEnhancers() {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  if (window.__remnaDesktopScrollBound || !document.documentElement) return;
  window.__remnaDesktopScrollBound = true;

  document.addEventListener('wheel', (e) => {
    if (!e || e.ctrlKey || !e.deltaY) return;
    if (Math.abs(e.deltaY) <= Math.abs(e.deltaX || 0)) return;
    const hEl = _findHorizontalScrollTarget(e.target);
    if (!hEl) return;
    const stepPx = e.deltaMode === 1 ? e.deltaY * 32 : e.deltaY;
    const isRtl = typeof getComputedStyle === 'function' && getComputedStyle(hEl).direction === 'rtl';
    const prev = hEl.scrollLeft;
    hEl.scrollLeft = prev + (isRtl ? -stepPx : stepPx);
    if (hEl.scrollLeft !== prev && typeof e.preventDefault === 'function') {
      e.preventDefault();
    }
  }, { passive: false });

  let dragState = null;
  let suppressNextClick = false;

  document.addEventListener('pointerdown', (e) => {
    if (!e || e.pointerType !== 'mouse' || e.button !== 0) return;
    if (e.target?.closest?.('input, textarea, select, option')) return;
    const hEl = _findHorizontalScrollTarget(e.target);
    if (!hEl) return;
    dragState = {
      el: hEl,
      startX: e.clientX,
      startScrollLeft: hEl.scrollLeft,
      moved: false,
    };
  });

  document.addEventListener('pointermove', (e) => {
    if (!dragState) return;
    const dx = e.clientX - dragState.startX;
    if (!dragState.moved && Math.abs(dx) < 5) return;
    dragState.moved = true;
    dragState.el.scrollLeft = dragState.startScrollLeft - dx;
  });

  const endDrag = () => {
    if (!dragState) return;
    if (dragState.moved) {
      suppressNextClick = true;
      setTimeout(() => { suppressNextClick = false; }, 0);
    }
    dragState = null;
  };
  document.addEventListener('pointerup', endDrag);
  document.addEventListener('pointercancel', endDrag);

  document.addEventListener('click', (e) => {
    if (!suppressNextClick) return;
    suppressNextClick = false;
    if (typeof e.preventDefault === 'function') e.preventDefault();
    if (typeof e.stopPropagation === 'function') e.stopPropagation();
  }, true);
}

function initModalSwipeToDismiss() {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  if (window.__remnaModalSwipeBound) return;
  window.__remnaModalSwipeBound = true;

  let swipe = null;

  document.addEventListener('touchstart', (e) => {
    if (window.innerWidth > 640 || !e.touches || e.touches.length !== 1) return;
    const card = e.target?.closest?.('.modal-card');
    if (!card) return;
    const backdrop = card.closest('.modal-backdrop');
    if (!backdrop || backdrop.classList.contains('hidden')) return;
    if (e.target.closest('button, a, input, select, textarea, [data-act]')) return;
    const touch = e.touches[0];
    const rect = card.getBoundingClientRect();
    if (touch.clientY - rect.top > 84) return;
    const scrollArea = e.target.closest('.overflow-y-auto') || card.querySelector('.overflow-y-auto');
    if (scrollArea && scrollArea.scrollTop > 4) return;
    if (backdrop.scrollTop > 4) return;

    swipe = {
      card,
      backdrop,
      startY: touch.clientY,
      startX: touch.clientX,
      dy: 0,
      active: false,
    };
  }, { passive: true });

  document.addEventListener('touchmove', (e) => {
    if (!swipe || !e.touches || e.touches.length !== 1) return;
    const touch = e.touches[0];
    const dy = touch.clientY - swipe.startY;
    const dx = Math.abs(touch.clientX - swipe.startX);
    if (!swipe.active) {
      if (dx > 18 && dx > dy) { swipe = null; return; }
      if (dy < 10) return;
      swipe.active = true;
      swipe.card.style.transition = 'none';
    }
    if (dy > 0) {
      swipe.dy = dy;
      const damp = Math.min(220, dy * 0.85);
      swipe.card.style.transform = `translateY(${damp}px)`;
      swipe.card.style.opacity = String(Math.max(0.55, 1 - damp / 360));
    }
  }, { passive: true });

  const finishSwipe = () => {
    if (!swipe) return;
    const { card, backdrop, dy, active } = swipe;
    swipe = null;
    if (!active) return;
    card.style.transition = 'transform 180ms cubic-bezier(0.22, 1, 0.36, 1), opacity 180ms ease';
    if (dy > 85) {
      card.style.transform = 'translateY(64px)';
      card.style.opacity = '0';
      setTimeout(() => {
        card.style.transition = '';
        card.style.transform = '';
        card.style.opacity = '';
        const closeBtn = card.querySelector('.modal-close-btn, [id^="close"][id$="Btn"]');
        if (closeBtn) {
          closeBtn.click();
        } else if (backdrop.id) {
          closeModal(backdrop.id);
        } else {
          backdrop.classList.add('hidden');
        }
        window.Telegram?.WebApp?.HapticFeedback?.impactOccurred?.('light');
      }, 150);
    } else {
      card.style.transform = '';
      card.style.opacity = '';
      setTimeout(() => { card.style.transition = ''; }, 190);
    }
  };
  document.addEventListener('touchend', finishSwipe, { passive: true });
  document.addEventListener('touchcancel', finishSwipe, { passive: true });
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  const _bootA11yAndViewport = () => {
    initModalAccessibility();
    initViewportKeyboardAdapter();
    initDesktopScrollEnhancers();
    initModalSwipeToDismiss();
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', _bootA11yAndViewport, { once: true });
  } else {
    _bootA11yAndViewport();
  }
}

function updateTopPadding(topBarId) {
  const topBar = typeof topBarId === 'string' ? document.getElementById(topBarId) : topBarId;
  if (!topBar) return;
  const tg = window.Telegram?.WebApp;
  let padTop = 18;
  if (tg) {
    const safeTop = tg.contentSafeAreaInset?.top || tg.safeAreaInset?.top || 0;
    if (safeTop > 0) {
      padTop = safeTop + 8;
      document.documentElement.style.setProperty('--tg-content-safe-area-inset-top', safeTop + 'px');
      document.documentElement.style.setProperty('--tg-safe-area-inset-top', safeTop + 'px');
    }
  }
  topBar.style.paddingTop = padTop + 'px';
  const headerH = topBar.offsetHeight || (padTop + 44);
  document.documentElement?.style?.setProperty?.('--glass-header-clearance', (headerH + 4) + 'px');
}

function syncSlidingNavIndicator(navOrId, indOrId, activeSelector = '.nav-btn.is-active, .nav-btn[aria-selected="true"]') {
  const nav = typeof navOrId === 'string' ? document.getElementById(navOrId) : navOrId;
  const ind = typeof indOrId === 'string' ? document.getElementById(indOrId) : indOrId;
  if (!nav || !ind) return;
  const activeBtn = nav.querySelector(activeSelector);
  if (!activeBtn) {
    ind.style.opacity = '0';
    return;
  }
  const navRect = nav.getBoundingClientRect();
  const btnRect = activeBtn.getBoundingClientRect();
  if (!navRect.width || !btnRect.width) return;
  nav.classList.add('has-sliding-indicator');
  const isGlass = document.documentElement?.getAttribute('data-surface') === 'glass';
  const borderLeft = nav.clientLeft || 0;
  const scrollLeft = nav.scrollLeft || 0;
  const x = isGlass
    ? Math.round(btnRect.left - navRect.left - borderLeft + scrollLeft)
    : Math.round(btnRect.left - navRect.left - borderLeft + scrollLeft + (btnRect.width - 28) / 2);
  const prevX = ind.dataset.lastIndX;
  ind.style.width = isGlass ? `${Math.round(btnRect.width)}px` : '';
  ind.style.opacity = '1';
  ind.style.transform = `translate3d(${x}px, 0, 0)`;
  if (isGlass && prevX !== undefined && prevX !== String(x)) {
    ind.classList.remove('is-morphing');
    void ind.offsetWidth;
    ind.classList.add('is-morphing');
    clearTimeout(ind._morphTimer);
    ind._morphTimer = setTimeout(() => ind.classList.remove('is-morphing'), 360);
  }
  ind.dataset.lastIndX = String(x);
}
function delegateClick(containerOrId, selector, handler) {
  const container = typeof containerOrId === 'string' ? document.getElementById(containerOrId) : containerOrId;
  if (!container || typeof handler !== 'function') return;
  if (!container.__remnaDelegatedSelectors) container.__remnaDelegatedSelectors = new Map();
  container.__remnaDelegatedSelectors.set(selector, handler);
  if (!container.__remnaDelegatedBound) {
    container.__remnaDelegatedBound = true;
    container.addEventListener('click', (e) => {
      for (const [sel, fn] of container.__remnaDelegatedSelectors.entries()) {
        const hit = e.target?.closest?.(sel);
        if (hit && container.contains(hit)) {
          fn(hit, e);
          return;
        }
      }
    });
  }
}

function renderModalPickerRow({
  data = null,
  title,
  sub = '',
  selected = false,
  isEnglish = true,
  rowDir = 'ltr',
  subDir = 'ltr',
  extraRowCls = '',
}) {
  const baseCls = selected
    ? 'w-full p-2.5 rounded-xl border border-cyan-500/40 bg-cyan-500/10 flex items-center justify-between gap-2 transition'
    : 'w-full p-2.5 rounded-xl border border-card-border card-inset hover:border-cyan-500/30 flex items-center justify-between gap-2 transition';
  const dirAttr = rowDir ? ` dir="${escapeHtml(rowDir)}"` : '';
  const alignCls = isEnglish ? 'text-left font-en' : 'text-right font-sans';
  const txtDir = isEnglish ? 'ltr' : 'rtl';
  let dataAttrs = '';
  if (data && typeof data === 'object') {
    dataAttrs = Object.entries(data)
      .map(([k, v]) => ` data-${k.replace(/[A-Z]/g, m => '-' + m.toLowerCase())}="${escapeHtml(v ?? '')}"`)
      .join('');
  }
  return `
    <button type="button"${dirAttr}${dataAttrs} class="${baseCls} ${extraRowCls}">
      <div class="min-w-0 flex-1 ${alignCls}" dir="${txtDir}">
        <span class="font-bold t-main block truncate">${escapeHtml(title)}</span>
        ${sub ? `<span class="text-[10px] t-muted block truncate" dir="${escapeHtml(subDir)}">${escapeHtml(sub)}</span>` : ''}
      </div>
      <span class="w-5 h-5 rounded-full flex items-center justify-center shrink-0 ${selected ? 'bg-cyan-500 text-white' : 'border border-card-border'}">
        ${selected ? '<svg class="w-3 h-3 text-white" fill="none" stroke="currentColor" stroke-width="3" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>' : ''}
      </span>
    </button>
  `;
}

function safeHttpUrl(rawUrl) {
  const s = String(rawUrl || '').trim();
  if (!/^https?:\/\//i.test(s)) return '';
  return s;
}

function openExternalUrl(rawUrl) {
  const s = String(rawUrl || '').trim();
  if (!s) return null;
  const lower = s.toLowerCase();
  if (!(lower.startsWith('https://') || lower.startsWith('http://') || lower.startsWith('tg://') || lower.startsWith('ton://') || lower.startsWith('/'))) {
    return null;
  }
  return window.open(s, '_blank', 'noopener,noreferrer');
}

function renderCurrencyIcon(curr = 'USD') {
  const code = String(curr || 'USD').toUpperCase();
  if (code === 'EUR') {
    return `<svg class="w-3.5 h-3.5 shrink-0 inline-block" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-label="${_utilsTr('یورو', 'EUR')}"><path stroke-linecap="round" stroke-linejoin="round" d="M14.121 15.536c-1.171 1.952-3.07 1.952-4.242 0-1.172-1.953-1.172-5.119 0-7.072 1.171-1.952 3.07-1.952 4.242 0M8 10.5h4m-4 3h4m9-1.5a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>`;
  }
  if (code === 'TOMAN' || code === 'IRT') {
    return `<span class="text-[9.5px] font-bold">${_utilsTr('تومان', 'Toman')}</span>`;
  }
  return `<svg class="w-3.5 h-3.5 shrink-0 inline-block" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-label="${_utilsTr('دلار', 'USD')}"><path stroke-linecap="round" stroke-linejoin="round" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>`;
}

const COUNTRY_CATALOG = [
  { code: 'DE', nameFa: 'آلمان', nameEn: 'Germany' },
  { code: 'NL', nameFa: 'هلند', nameEn: 'Netherlands' },
  { code: 'FI', nameFa: 'فنلاند', nameEn: 'Finland' },
  { code: 'FR', nameFa: 'فرانسه', nameEn: 'France' },
  { code: 'GB', nameFa: 'انگلیس', nameEn: 'United Kingdom' },
  { code: 'US', nameFa: 'آمریکا', nameEn: 'United States' },
  { code: 'TR', nameFa: 'ترکیه', nameEn: 'Turkey' },
  { code: 'AE', nameFa: 'امارات', nameEn: 'UAE' },
  { code: 'SE', nameFa: 'سوئد', nameEn: 'Sweden' },
  { code: 'CH', nameFa: 'سوئیس', nameEn: 'Switzerland' },
  { code: 'AT', nameFa: 'اتریش', nameEn: 'Austria' },
  { code: 'PL', nameFa: 'لهستان', nameEn: 'Poland' },
  { code: 'RO', nameFa: 'رومانی', nameEn: 'Romania' },
  { code: 'RU', nameFa: 'روسیه', nameEn: 'Russia' },
  { code: 'UA', nameFa: 'اوکراین', nameEn: 'Ukraine' },
  { code: 'AZ', nameFa: 'آذربایجان', nameEn: 'Azerbaijan' },
  { code: 'CA', nameFa: 'کانادا', nameEn: 'Canada' },
  { code: 'IT', nameFa: 'ایتالیا', nameEn: 'Italy' },
  { code: 'ES', nameFa: 'اسپانیا', nameEn: 'Spain' },
  { code: 'JP', nameFa: 'ژاپن', nameEn: 'Japan' },
  { code: 'SG', nameFa: 'سنگاپور', nameEn: 'Singapore' },
  { code: 'IR', nameFa: 'ایران', nameEn: 'Iran' },
  { code: 'HK', nameFa: 'هنگ‌کنگ', nameEn: 'Hong Kong' },
  { code: 'LU', nameFa: 'لوکزامبورگ', nameEn: 'Luxembourg' },
  { code: 'NO', nameFa: 'نروژ', nameEn: 'Norway' },
  { code: 'DK', nameFa: 'دانمارک', nameEn: 'Denmark' },
  { code: 'BE', nameFa: 'بلژیک', nameEn: 'Belgium' },
  { code: 'BG', nameFa: 'بلغارستان', nameEn: 'Bulgaria' },
  { code: 'CZ', nameFa: 'جمهوری چک', nameEn: 'Czechia' },
  { code: 'LV', nameFa: 'لتونی', nameEn: 'Latvia' },
  { code: 'MD', nameFa: 'مولداوی', nameEn: 'Moldova' },
  { code: 'KR', nameFa: 'کره جنوبی', nameEn: 'South Korea' },
  { code: 'IN', nameFa: 'هند', nameEn: 'India' },
  { code: 'BR', nameFa: 'برزیل', nameEn: 'Brazil' },
];

function getCountryInfo(code) {
  const cc = String(code || '').trim().toUpperCase();
  if (!cc || cc === 'XX') return null;
  const hit = COUNTRY_CATALOG.find(c => c.code === cc);
  return hit || { code: cc, nameFa: cc, nameEn: cc };
}

// Apply dynamic width/gradient data attributes via CSSOM without inline style attributes (strict CSP)
const _SAFE_CSS_COLOR_RE = /^(?:#[0-9a-fA-F]{3,8}|rgba?\([0-9.,\s]+\))$/;
function applyDataStyles(root = typeof document !== 'undefined' ? document : null) {
  if (!root || typeof root.querySelectorAll !== 'function') return;
  const applyOne = (el) => {
    const w = el.getAttribute?.('data-style-w');
    if (w !== null) {
      const pct = Math.max(0, Math.min(100, Number(w) || 0));
      el.style.width = `${pct}%`;
    }
    const grad = el.getAttribute?.('data-style-grad');
    if (grad) {
      const [c1 = '', c2 = ''] = grad.split('|');
      if (_SAFE_CSS_COLOR_RE.test(c1.trim()) && _SAFE_CSS_COLOR_RE.test(c2.trim())) {
        el.style.background = `linear-gradient(135deg, ${c1.trim()}, ${c2.trim()})`;
      }
    }
  };
  if (root.nodeType === 1) applyOne(root);
  root.querySelectorAll('[data-style-w], [data-style-grad]').forEach(applyOne);
}
if (typeof window !== 'undefined') {
  window.applyDataStyles = applyDataStyles;
  if (typeof document !== 'undefined' && typeof MutationObserver !== 'undefined') {
    const _installStyleObserver = () => {
      applyDataStyles(document);
      if (!document.body || document.body.dataset?.styleObsBound) return;
      document.body.dataset.styleObsBound = '1';
      const obs = new MutationObserver((mutations) => {
        for (const m of mutations) {
          for (const node of m.addedNodes) {
            if (node.nodeType === 1) applyDataStyles(node);
          }
        }
      });
      obs.observe(document.body, { childList: true, subtree: true });
    };
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', _installStyleObserver, { once: true });
    } else {
      _installStyleObserver();
    }
  }
}

// CSP-safe declarative event & fallback dispatcher (replaces all inline on* handlers)
const _SAFE_ACT_RE = /^(?:(?:adminActions|panelCtrl)\.)?[a-zA-Z_][a-zA-Z0-9_]*$/;
const _BLOCKED_WIN_ACTS = new Set([
  'eval', 'Function', 'constructor', 'fetch', 'open', 'close', 'alert', 'confirm',
  'prompt', 'setTimeout', 'setInterval', 'XMLHttpRequest', 'WebSocket', 'Worker',
  'importScripts', 'postMessage', 'print', 'stop', 'focus', 'blur',
]);

const _BUILTIN_UI_ACTIONS = {
  _setInputValue(id, val) {
    const inp = document.getElementById(String(id || ''));
    if (inp) inp.value = String(val ?? '');
  },
  _showPicker(el) {
    if (el && typeof el.showPicker === 'function') {
      try { el.showPicker(); } catch (e) {}
    }
  },
  _toggleClosestHidden(el, containerSel, targetSel) {
    const t = el?.closest?.(String(containerSel || ''))?.querySelector?.(String(targetSel || ''));
    if (t) t.classList.toggle('hidden');
  },
  _syncClosestVerBadge(el) {
    const b = el?.closest?.('.admin-app-card')?.querySelector?.('.admin-app-card-ver-badge');
    if (b) b.textContent = String(el.value || '').trim() || '—';
  },
  _closeExpiryAndShop() {
    if (typeof window.closeExpiryCountdownModal === 'function') window.closeExpiryCountdownModal();
    if (typeof window.switchTab === 'function') window.switchTab('tab-shop');
  },
  _retestSpeed() {
    if (typeof window.closeSpeedResultsModal === 'function') window.closeSpeedResultsModal();
    if (typeof window.toggleSpeedTest === 'function') window.toggleSpeedTest();
  },
  async _openWalletCurrencyOrCycle() {
    if (typeof window.openWalletCurrencyModal !== 'function' && typeof ensureFeatureScript === 'function') {
      await ensureFeatureScript('wallet');
    }
    if (typeof window.openWalletCurrencyModal === 'function') {
      return window.openWalletCurrencyModal();
    } else if (typeof window.cycleWalletCurrency === 'function') {
      return window.cycleWalletCurrency();
    }
  },
  _openUserOrSelect(tgId) {
    if (window.adminUserSelectMode) {
      window.adminActions?.toggleUserSelect?.(String(tgId));
    } else {
      window.adminActions?.openUserProfileModal?.(Number(tgId));
    }
  },
};

function _resolveActionModule(actName, el) {
  const explicit = el?.getAttribute?.('data-mod');
  if (explicit) return explicit;
  if (actName.startsWith('panelCtrl.')) return 'admin_panel';
  if (actName.startsWith('adminActions.')) {
    return window._ADMIN_ACTION_LAZY_MAP?.[actName.slice('adminActions.'.length)] || '';
  }
  return window._ACTION_LAZY_MAP?.[actName] || '';
}

function _lookupActionTarget(actName) {
  if (!actName || typeof window === 'undefined') return null;
  if (Object.prototype.hasOwnProperty.call(_BUILTIN_UI_ACTIONS, actName)) {
    return { ctx: _BUILTIN_UI_ACTIONS, fn: _BUILTIN_UI_ACTIONS[actName] };
  }
  if (!_SAFE_ACT_RE.test(actName)) return null;
  if (actName.startsWith('adminActions.')) {
    const fnName = actName.slice('adminActions.'.length);
    const fn = window.adminActions?.[fnName];
    return typeof fn === 'function' ? { ctx: window.adminActions, fn } : null;
  }
  if (actName.startsWith('panelCtrl.')) {
    const fnName = actName.slice('panelCtrl.'.length);
    const fn = window.panelCtrl?.[fnName];
    return typeof fn === 'function' ? { ctx: window.panelCtrl, fn } : null;
  }
  if (_BLOCKED_WIN_ACTS.has(actName)) return null;
  const fn = window[actName];
  return typeof fn === 'function' ? { ctx: window, fn } : null;
}

function _extractActionArgs(el, ev) {
  const subst = (v) => {
    if (v === '$this') return el;
    if (v === '$event') return ev;
    if (v === '$value') return el?.value;
    if (v === '$checked') return Boolean(el?.checked);
    if (typeof v === 'string' && v.startsWith('$el:')) {
      return document.getElementById(v.slice(4));
    }
    if (typeof v === 'string' && v.startsWith('$text:')) {
      return document.getElementById(v.slice(6))?.innerText || '';
    }
    return v;
  };
  const rawArgs = el.getAttribute('data-args');
  if (rawArgs !== null) {
    try {
      const parsed = JSON.parse(rawArgs);
      if (Array.isArray(parsed)) return parsed.map(subst);
    } catch (e) {}
    return [];
  }
  const singleArg = el.getAttribute('data-arg');
  if (singleArg !== null) return [subst(singleArg)];
  return [];
}

async function _invokeDeclarativeAction(el, attrName, ev) {
  const actName = el?.getAttribute?.(attrName);
  if (!actName) return;
  let target = _lookupActionTarget(actName);
  const lazyMod = _resolveActionModule(actName, el);
  let partialSpec = _actionPartialMap.get(actName) || null;
  if (!partialSpec && actName === 'openModal') {
    const argId = el.getAttribute('data-arg');
    if (argId) partialSpec = _modalPartialMap.get(argId) || null;
  }
  const waiters = [];
  if ((!target || window._LAZY_STUB_FNS?.has?.(target.fn)) && lazyMod && typeof ensureFeatureScript === 'function') {
    waiters.push(ensureFeatureScript(lazyMod));
  }
  if (partialSpec && !_loadedHtmlPartials.has(`${partialSpec.scope}/${partialSpec.name}`)) {
    waiters.push(ensureHtmlPartial(partialSpec.scope, partialSpec.name, partialSpec.mountId || null));
  }
  if (waiters.length) {
    try {
      await Promise.all(waiters);
      target = _lookupActionTarget(actName);
    } catch (err) {
      console.warn('[ui-actions] Failed loading lazy module/partial:', lazyMod, partialSpec, err);
    }
  }
  if (!target) return;
  const args = _extractActionArgs(el, ev);
  return target.fn.apply(target.ctx, args);
}

function _handleImgFallback(img) {
  if (!img || img.tagName !== 'IMG') return;
  const mode = img.getAttribute('data-img-fallback');
  if (!mode) return;
  if (mode === 'src') {
    const fallbackSrc = img.getAttribute('data-fallback-src');
    if (fallbackSrc && !img.dataset.triedFallback) {
      img.dataset.triedFallback = '1';
      img.src = fallbackSrc;
      return;
    }
    img.style.display = 'none';
    const nextMode = img.getAttribute('data-fallback-next');
    if (nextMode && img.nextElementSibling) {
      img.nextElementSibling.classList.remove('hidden');
      img.nextElementSibling.style.display = nextMode;
    }
  } else if (mode === 'hide') {
    img.style.display = 'none';
  } else if (mode === 'next') {
    img.classList.add('hidden');
    if (img.nextElementSibling) img.nextElementSibling.classList.remove('hidden');
  } else if (mode === 'text') {
    const span = document.createElement('span');
    span.textContent = img.getAttribute('data-fallback-text') || '🌐';
    img.replaceWith(span);
  }
}

function initDeclarativeActions() {
  if (typeof document === 'undefined' || document.documentElement.dataset.uiActionsBound) return;
  document.documentElement.dataset.uiActionsBound = '1';

  document.addEventListener('click', (e) => {
    const stopEl = e.target?.closest?.('[data-stop="1"]');
    if (stopEl) e.stopPropagation();
    const el = e.target?.closest?.('[data-act]');
    if (!el) return;
    if (stopEl && stopEl !== el && el.contains(stopEl)) return;
    if (el.getAttribute('data-self-only') === '1' && e.target !== el) return;
    if (el.getAttribute('data-prevent') === '1') e.preventDefault();
    _invokeDeclarativeAction(el, 'data-act', e);
  });

  document.addEventListener('change', (e) => {
    const el = e.target?.closest?.('[data-change]');
    if (!el) return;
    _invokeDeclarativeAction(el, 'data-change', e);
  });

  document.addEventListener('input', (e) => {
    const el = e.target?.closest?.('[data-input]');
    if (!el) return;
    _invokeDeclarativeAction(el, 'data-input', e);
  });

  document.addEventListener('submit', (e) => {
    const form = e.target?.closest?.('[data-submit]');
    if (!form) return;
    e.preventDefault();
    _invokeDeclarativeAction(form, 'data-submit', e);
  });

  document.addEventListener('keydown', (e) => {
    const el = e.target?.closest?.('[data-keydown]');
    if (!el) return;
    const keys = el.getAttribute('data-keys') || 'enter-space';
    const match = keys === 'enter'
      ? e.key === 'Enter'
      : (e.key === 'Enter' || e.key === ' ');
    if (!match) return;
    e.preventDefault();
    _invokeDeclarativeAction(el, 'data-keydown', e);
  });

  // Capture-phase listener because resource error events do not bubble
  document.addEventListener('error', (e) => {
    if (e.target && e.target.tagName === 'IMG') {
      _handleImgFallback(e.target);
    }
  }, true);
}

if (typeof window !== 'undefined') {
  window.initDeclarativeActions = initDeclarativeActions;
  if (typeof document !== 'undefined') initDeclarativeActions();
}

function renderFinancialDiagnosticsHtml(diag, { compact = false } = {}) {
  if (!diag || typeof diag !== 'object') return '';
  const funnel = diag.funnel || {};
  const overall = funnel.overall || {};
  const cardAuto = funnel.card_auto || {};
  const crypto = funnel.crypto || {};
  const preflight = diag.preflight || {};
  const checks = Array.isArray(preflight.checks) ? preflight.checks : [];

  const funnelHtml = `
    <div class="grid grid-cols-3 gap-1.5 text-[11px]">
      <div class="card-inset p-2 rounded-xl text-center space-y-0.5">
        <span class="t-muted text-[10px] block">نرخ تبدیل کل</span>
        <b class="t-accent font-sans font-black num-bidi text-xs block" dir="ltr">${Number(overall.conversion_rate || 0)}%</b>
        <span class="t-subtle text-[9.5px] font-sans num-bidi" dir="ltr">${Number(overall.paid || 0)}/${Number(overall.total || 0)}</span>
      </div>
      <div class="card-inset p-2 rounded-xl text-center space-y-0.5">
        <span class="t-muted text-[10px] block">کارت خودکار</span>
        <b class="t-success font-sans font-bold num-bidi text-xs block" dir="ltr">${Number(cardAuto.conversion_rate || 0)}%</b>
        <span class="t-subtle text-[9.5px] font-sans num-bidi" dir="ltr">${Number(cardAuto.paid || 0)}✓ · ${Number(cardAuto.expired || 0)}⌛</span>
      </div>
      <div class="card-inset p-2 rounded-xl text-center space-y-0.5">
        <span class="t-muted text-[10px] block">رمزارزها</span>
        <b class="t-info font-sans font-bold num-bidi text-xs block" dir="ltr">${Number(crypto.conversion_rate || 0)}%</b>
        <span class="t-subtle text-[9.5px] font-sans num-bidi" dir="ltr">${Number(crypto.paid || 0)}✓ · ${Number(crypto.expired || 0)}⌛</span>
      </div>
    </div>
  `;

  const visibleChecks = compact ? checks.filter(c => !c.ok) : checks;
  const checksHtml = visibleChecks.length > 0
    ? `<div class="space-y-1 pt-1">
        ${visibleChecks.map(c => {
          const badgeCls = c.ok
            ? 's-success-soft border'
            : (c.severity === 'error' ? 's-danger-soft border' : 's-warn-soft border');
          const iconChar = c.ok ? '✅' : (c.severity === 'error' ? '⛔' : '⚠️');
          return `
            <div class="px-2.5 py-1.5 rounded-xl flex items-center justify-between gap-2 text-[10.5px] ${badgeCls}">
              <span class="font-bold flex items-center gap-1.5 shrink-0">${iconChar} ${escapeHtml(c.label)}</span>
              <span class="truncate text-left opacity-90">${escapeHtml(c.detail)}</span>
            </div>
          `;
        }).join('')}
      </div>`
    : '';

  if (compact && Number(overall.total || 0) === 0 && !checksHtml) return '';
  return `<div class="space-y-2">${funnelHtml}${checksHtml}</div>`;
}

const IRAN_SHETAB_BINS = {
  '603799': { code: 'melli', name_fa: 'بانک ملی ایران', name_en: 'Bank Melli Iran', badgeClass: 's-success-soft' },
  '589210': { code: 'sepah', name_fa: 'بانک سپه', name_en: 'Bank Sepah', badgeClass: 's-warn-soft' },
  '627648': { code: 'edbi', name_fa: 'بانک توسعه صادرات', name_en: 'EDBI Bank', badgeClass: 's-info-soft' },
  '627961': { code: 'bim', name_fa: 'بانک صنعت و معدن', name_en: 'BIM Bank', badgeClass: 's-purple-soft' },
  '603770': { code: 'keshavarzi', name_fa: 'بانک کشاورزی', name_en: 'Bank Keshavarzi', badgeClass: 's-success-soft' },
  '639217': { code: 'keshavarzi', name_fa: 'بانک کشاورزی', name_en: 'Bank Keshavarzi', badgeClass: 's-success-soft' },
  '628023': { code: 'maskan', name_fa: 'بانک مسکن', name_en: 'Bank Maskan', badgeClass: 's-warn-soft' },
  '627760': { code: 'postbank', name_fa: 'پست بانک ایران', name_en: 'Post Bank', badgeClass: 's-success-soft' },
  '502908': { code: 'ttbank', name_fa: 'بانک توسعه تعاون', name_en: 'TT Bank', badgeClass: 's-info-soft' },
  '627412': { code: 'enbank', name_fa: 'بانک اقتصاد نوین', name_en: 'EN Bank', badgeClass: 's-purple-soft' },
  '622106': { code: 'parsian', name_fa: 'بانک پارسیان', name_en: 'Parsian Bank', badgeClass: 's-danger-soft' },
  '639194': { code: 'parsian', name_fa: 'بانک پارسیان', name_en: 'Parsian Bank', badgeClass: 's-danger-soft' },
  '627884': { code: 'parsian', name_fa: 'بانک پارسیان', name_en: 'Parsian Bank', badgeClass: 's-danger-soft' },
  '502229': { code: 'pasargad', name_fa: 'بانک پاسارگاد', name_en: 'Pasargad Bank', badgeClass: 's-warn-soft' },
  '639347': { code: 'pasargad', name_fa: 'بانک پاسارگاد', name_en: 'Pasargad Bank', badgeClass: 's-warn-soft' },
  '627488': { code: 'karafarin', name_fa: 'بانک کارآفرین', name_en: 'Karafarin Bank', badgeClass: 's-accent-soft' },
  '502910': { code: 'karafarin', name_fa: 'بانک کارآفرین', name_en: 'Karafarin Bank', badgeClass: 's-accent-soft' },
  '621986': { code: 'saman', name_fa: 'بانک سامان', name_en: 'Saman Bank', badgeClass: 's-info-soft' },
  '62198619': { code: 'blubank', name_fa: 'بلوبانک (سامان)', name_en: 'BluBank (Saman)', badgeClass: 's-info-soft' },
  '62198610': { code: 'blubank', name_fa: 'بلوبانک (سامان)', name_en: 'BluBank (Saman)', badgeClass: 's-info-soft' },
  '610433': { code: 'mellat', name_fa: 'بانک ملت', name_en: 'Bank Mellat', badgeClass: 's-danger-soft' },
  '991975': { code: 'mellat', name_fa: 'بانک ملت', name_en: 'Bank Mellat', badgeClass: 's-danger-soft' },
  '639346': { code: 'sina', name_fa: 'بانک سینا', name_en: 'Sina Bank', badgeClass: 's-info-soft' },
  '639607': { code: 'sarmayeh', name_fa: 'بانک سرمایه', name_en: 'Sarmayeh Bank', badgeClass: 's-info-soft' },
  '636214': { code: 'ayandeh', name_fa: 'بانک آینده', name_en: 'Ayandeh Bank', badgeClass: 's-purple-soft' },
  '502806': { code: 'shahr', name_fa: 'بانک شهر', name_en: 'Shahr Bank', badgeClass: 's-danger-soft' },
  '504706': { code: 'shahr', name_fa: 'بانک شهر', name_en: 'Shahr Bank', badgeClass: 's-danger-soft' },
  '502938': { code: 'dey', name_fa: 'بانک دی', name_en: 'Day Bank', badgeClass: 's-info-soft' },
  '603769': { code: 'saderat', name_fa: 'بانک صادرات ایران', name_en: 'Bank Saderat', badgeClass: 's-info-soft' },
  '585983': { code: 'tejarat', name_fa: 'بانک تجارت', name_en: 'Bank Tejarat', badgeClass: 's-info-soft' },
  '5859831': { code: 'wepod', name_fa: 'ویپاد دیجیتال', name_en: 'Wepod Digital', badgeClass: 's-accent-soft' },
  '627353': { code: 'tejarat', name_fa: 'بانک تجارت', name_en: 'Bank Tejarat', badgeClass: 's-info-soft' },
  '589463': { code: 'refah', name_fa: 'بانک رفاه کارگران', name_en: 'Refah Bank', badgeClass: 's-info-soft' },
  '627381': { code: 'ansar', name_fa: 'بانک سپه (انصار)', name_en: 'Bank Sepah (Ansar)', badgeClass: 's-warn-soft' },
  '639370': { code: 'mehr', name_fa: 'بانک مهر ایران', name_en: 'Mehr Iran Bank', badgeClass: 's-success-soft' },
  '606373': { code: 'mehr', name_fa: 'بانک مهر ایران', name_en: 'Mehr Iran Bank', badgeClass: 's-success-soft' },
  '636949': { code: 'hekmat', name_fa: 'بانک سپه (حکمت)', name_en: 'Bank Sepah (Hekmat)', badgeClass: 's-info-soft' },
  '505785': { code: 'iranzamin', name_fa: 'بانک ایران‌زمین', name_en: 'Iran Zamin Bank', badgeClass: 's-purple-soft' },
  '505416': { code: 'gardeshgari', name_fa: 'بانک گردشگری', name_en: 'Tourism Bank', badgeClass: 's-danger-soft' },
  '504172': { code: 'resalat', name_fa: 'بانک رسالت', name_en: 'Resalat Bank', badgeClass: 's-accent-soft' },
  '505801': { code: 'kosar', name_fa: 'بانک سپه (کوثر)', name_en: 'Bank Sepah (Kosar)', badgeClass: 's-warn-soft' },
  '606256': { code: 'melal', name_fa: 'موسسه اعتباری ملل', name_en: 'Melal Credit', badgeClass: 's-success-soft' },
  '628157': { code: 'noor', name_fa: 'موسسه اعتباری نور', name_en: 'Noor Credit', badgeClass: 's-accent-soft' },
  '507677': { code: 'noor', name_fa: 'موسسه اعتباری نور', name_en: 'Noor Credit', badgeClass: 's-accent-soft' },
  '636795': { code: 'markazi', name_fa: 'بانک مرکزی', name_en: 'Central Bank', badgeClass: 's-neutral-soft' },
  '585947': { code: 'khavarmianeh', name_fa: 'بانک خاورمیانه', name_en: 'Middle East Bank', badgeClass: 's-neutral-soft' },
};

function resolveIranianBankFromCard(cardNumber, lang = 'fa') {
  const digits = toEnglishDigits(String(cardNumber || '')).replace(/\D/g, '');
  if (digits.length < 6) return null;
  const match = IRAN_SHETAB_BINS[digits.slice(0, 8)] || IRAN_SHETAB_BINS[digits.slice(0, 7)] || IRAN_SHETAB_BINS[digits.slice(0, 6)];
  if (!match) return null;
  const isEn = String(lang || 'fa').toLowerCase().startsWith('en');
  return {
    bin: digits.slice(0, 6),
    code: match.code,
    name: isEn ? match.name_en : match.name_fa,
    name_fa: match.name_fa,
    name_en: match.name_en,
    badgeClass: match.badgeClass,
  };
}

const GREGORIAN_MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
const GREGORIAN_MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function jalaliToGregorian(jy, jm, jd) {
  const y = parseInt(jy, 10) + 1595;
  const m = parseInt(jm, 10);
  const d = parseInt(jd, 10);
  let days = -355668 + (365 * y) + (Math.floor(y / 33) * 8) + Math.floor(((y % 33) + 3) / 4)
    + d + (m < 7 ? (m - 1) * 31 : ((m - 7) * 30) + 186);
  let gy = 400 * Math.floor(days / 146097);
  days %= 146097;
  if (days > 36524) {
    days -= 1;
    gy += 100 * Math.floor(days / 36524);
    days %= 36524;
    if (days >= 365) days += 1;
  }
  gy += 4 * Math.floor(days / 1461);
  days %= 1461;
  if (days > 365) {
    gy += Math.floor((days - 1) / 365);
    days = (days - 1) % 365;
  }
  let gd = days + 1;
  const isLeap = (gy % 4 === 0 && gy % 100 !== 0) || (gy % 400 === 0);
  const salA = [0, 31, isLeap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  let gm = 0;
  while (gm < 13 && gd > salA[gm]) {
    gd -= salA[gm];
    gm += 1;
  }
  return { gy, gm, gd };
}

function gregorianToJalali(gy, gm, gd) {
  const y = parseInt(gy, 10);
  const m = parseInt(gm, 10);
  const d = parseInt(gd, 10);
  const gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
  const gy2 = m > 2 ? y + 1 : y;
  let days = 355666 + (365 * y) + Math.floor((gy2 + 3) / 4) - Math.floor((gy2 + 99) / 100)
    + Math.floor((gy2 + 399) / 400) + d + gdm[m - 1];
  let jy = -1595 + (33 * Math.floor(days / 12053));
  days %= 12053;
  jy += 4 * Math.floor(days / 1461);
  days %= 1461;
  if (days > 365) {
    jy += Math.floor((days - 1) / 365);
    days = (days - 1) % 365;
  }
  const jm = days < 186 ? 1 + Math.floor(days / 31) : 7 + Math.floor((days - 186) / 30);
  const jd = days < 186 ? 1 + (days % 31) : 1 + ((days - 186) % 30);
  return { jy, jm, jd };
}

function getGregorianMonthDays(gy, gm) {
  const y = parseInt(gy, 10);
  const m = parseInt(gm, 10);
  if (m === 2) return ((y % 4 === 0 && y % 100 !== 0) || (y % 400 === 0)) ? 29 : 28;
  return [4, 6, 9, 11].includes(m) ? 30 : 31;
}

const _WESTERN_ZODIAC_CUTOFFS = [
  [19, 10], [18, 11], [20, 12], [19, 1], [20, 2], [20, 3],
  [22, 4], [22, 5], [22, 6], [22, 7], [21, 8], [21, 9],
];

function getWesternZodiacFromGregorian(gm, gd) {
  const mIdx = Math.max(1, Math.min(12, parseInt(gm, 10) || 1)) - 1;
  const [cutoff, earlySign] = _WESTERN_ZODIAC_CUTOFFS[mIdx];
  return (parseInt(gd, 10) || 1) <= cutoff ? earlySign : ((earlySign % 12) + 1);
}

function formatBirthDateForDisplay(birthDateStr, isEn = _utilsIsEn()) {
  const clean = toEnglishDigits(String(birthDateStr || '').trim()).replace(/-/g, '/');
  if (!clean) return '';
  if (!isEn) return clean;
  const parts = clean.split('/').map(Number);
  if (parts.length !== 3 || parts.some(n => !Number.isFinite(n) || n <= 0)) return clean;
  const [jy, jm, jd] = parts;
  if (jy >= 1700) {
    const mon = GREGORIAN_MONTHS_SHORT[Math.max(0, Math.min(11, jm - 1))];
    return `${mon} ${jd}, ${jy}`;
  }
  const { gy, gm, gd } = jalaliToGregorian(jy, jm, jd);
  const mon = GREGORIAN_MONTHS_SHORT[Math.max(0, Math.min(11, gm - 1))];
  return `${mon} ${gd}, ${gy}`;
}

if (typeof window !== 'undefined') {
  window.GREGORIAN_MONTHS = GREGORIAN_MONTHS;
  window.GREGORIAN_MONTHS_SHORT = GREGORIAN_MONTHS_SHORT;
  window.jalaliToGregorian = jalaliToGregorian;
  window.gregorianToJalali = gregorianToJalali;
  window.getGregorianMonthDays = getGregorianMonthDays;
  window.getWesternZodiacFromGregorian = getWesternZodiacFromGregorian;
  window.formatBirthDateForDisplay = formatBirthDateForDisplay;
  window.renderFinancialDiagnosticsHtml = renderFinancialDiagnosticsHtml;
  window.COUNTRY_CATALOG = COUNTRY_CATALOG;
  window.getCountryInfo = getCountryInfo;
  window.updateTopPadding = updateTopPadding;
  window.syncSlidingNavIndicator = syncSlidingNavIndicator;
  window.getTopOpenModal = getTopOpenModal;
  window.openModal = openModal;
  window.closeModal = closeModal;
  window.initModalAccessibility = initModalAccessibility;
  window.syncTelegramChromeColors = syncTelegramChromeColors;
  window.syncTelegramThemeParams = syncTelegramThemeParams;
  window.initViewportKeyboardAdapter = initViewportKeyboardAdapter;
  window.initDesktopScrollEnhancers = initDesktopScrollEnhancers;
  window.initModalSwipeToDismiss = initModalSwipeToDismiss;
  window.applyStaggerReveal = applyStaggerReveal;
  window.nativeConfirm = nativeConfirm;
  window.delegateClick = delegateClick;
  window.renderModalPickerRow = renderModalPickerRow;
  window.safeHttpUrl = safeHttpUrl;
  window.openExternalUrl = openExternalUrl;
  window.renderCurrencyIcon = renderCurrencyIcon;
  window.getDefaultDisplayCurrency = getDefaultDisplayCurrency;
  window.getEffectiveDisplayCurrency = getEffectiveDisplayCurrency;
  window.getDisplayCurrencyMeta = getDisplayCurrencyMeta;
  window.resolveIranianBankFromCard = resolveIranianBankFromCard;
  window.formatDisplayMoneyParts = formatDisplayMoneyParts;
  window.formatDisplayMoney = formatDisplayMoney;
  window.convertTomanToDisplayNumber = convertTomanToDisplayNumber;
  window.convertDisplayNumberToToman = convertDisplayNumberToToman;
  window.buildCurrencyInputConfig = buildCurrencyInputConfig;
  window.syncAccordionChevrons = syncAccordionChevrons;
  window.flashCopyIconFeedback = flashCopyIconFeedback;
  window.flashSaveFeedback = flashSaveFeedback;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    COUNTRY_CATALOG,
    getCountryInfo,
    updateTopPadding,
    syncSlidingNavIndicator,
    renderModalPickerRow,
    safeHttpUrl,
    renderCurrencyIcon,
    getDefaultDisplayCurrency,
    getEffectiveDisplayCurrency,
    getDisplayCurrencyMeta,
    formatDisplayMoneyParts,
    formatDisplayMoney,
    convertTomanToDisplayNumber,
    convertDisplayNumberToToman,
    buildCurrencyInputConfig,
    syncAccordionChevrons,
    setupAccordion,
    uiIcon,
    renderFlagHtml,
    getCountryCodeFromEmoji,
    escapeHtml,
    registerEscapeHandler,
    _dispatchEscapeHandlers,
    toEnglishDigits,
    toPersianDigits,
    formatPrice,
    formatNumber,
    getFlagEmoji,
    formatSpeed,
    formatChatTimestamp,
    formatDateToJalali,
    formatLocalizedDate,
    formatPlanTitle,
    fmtTrafficValue,
    fmtTraffic,
    fmtMoney,
    fmtCompact,
    formatDeviceDate,
    parseDeviceMeta,
    hapticFeedback,
    getUserHapticProfile,
    getDonutPalette,
    getChartThemeTokens,
    syncTelegramThemeParams,
    syncTelegramChromeColors,
    nativeConfirm,
    applyDataStyles,
    animateNumber,
    animateCountUpOnce,
    triggerMicroAnim,
    renderSkeletonCards,
    applyStaggerReveal,
    initDeclarativeActions,
    _invokeDeclarativeAction,
    _lookupActionTarget,
    ensureHtmlPartial,
    ensureModalReady,
    registerModalPartials,
    registerPartialOnLoad,
    renderFinancialDiagnosticsHtml,
    initDesktopScrollEnhancers,
    initModalSwipeToDismiss,
    resolveIranianBankFromCard,
    flashCopyIconFeedback,
    flashSaveFeedback,
    GREGORIAN_MONTHS,
    GREGORIAN_MONTHS_SHORT,
    jalaliToGregorian,
    gregorianToJalali,
    getGregorianMonthDays,
    getWesternZodiacFromGregorian,
    formatBirthDateForDisplay,
  };
}

// Auto-seasonal lightweight winter/Yalda snow effect (Dec 19 – Jan 10, zero bloat)
const _SEASONAL_SNOW_KEY = 'remna_seasonal_snow';
const _SEASONAL_SNOW_INTENSITY_KEY = 'remna_seasonal_snow_intensity';
const _SEASONAL_SNOW_CAPS_KEY = 'remna_seasonal_snow_caps';
let _snowCleanupFn = null;

const _SNOW_PRESETS = {
  light: { mob: 20, desk: 30, rMin: 1.2, rSpan: 1.9, vyMin: 0.35, vySpan: 0.65, vxDrift: 0, sway: 0.18, alphaMin: 0.28, alphaSpan: 0.42 },
  medium: { mob: 40, desk: 60, rMin: 1.4, rSpan: 2.2, vyMin: 0.6, vySpan: 0.85, vxDrift: 0.22, sway: 0.28, alphaMin: 0.34, alphaSpan: 0.46 },
  heavy: { mob: 72, desk: 105, rMin: 1.6, rSpan: 2.7, vyMin: 0.95, vySpan: 1.25, vxDrift: 0.65, sway: 0.45, alphaMin: 0.4, alphaSpan: 0.5 },
};

function isSeasonalSnowDate(dateObj = new Date()) {
  const m = dateObj.getMonth() + 1; // 1..12
  const d = dateObj.getDate();      // 1..31
  // Dec 19..31 (Yalda / Winter Solstice / Christmas / New Year) or Jan 1..10
  return (m === 12 && d >= 19) || (m === 1 && d <= 10);
}

function getSeasonalSnowMode() {
  try {
    const raw = String(localStorage.getItem(_SEASONAL_SNOW_KEY) || 'auto').toLowerCase();
    return (raw === 'on' || raw === 'off' || raw === 'auto') ? raw : 'auto';
  } catch (_) {
    return 'auto';
  }
}

function getSeasonalSnowIntensity() {
  try {
    const raw = String(localStorage.getItem(_SEASONAL_SNOW_INTENSITY_KEY) || 'light').toLowerCase();
    return _SNOW_PRESETS[raw] ? raw : 'light';
  } catch (_) {
    return 'light';
  }
}

function getSeasonalSnowCapsEnabled() {
  try {
    return localStorage.getItem(_SEASONAL_SNOW_CAPS_KEY) !== '0';
  } catch (_) {
    return true;
  }
}

function _syncSnowPillGroup(prefix, activeVal, values) {
  values.forEach((v) => {
    const btn = document.getElementById(`${prefix}-${v}`);
    if (!btn) return;
    const isAct = v === activeVal;
    btn.classList.toggle('tab-pill-active', isAct);
    btn.classList.toggle('font-bold', isAct);
    btn.classList.toggle('font-medium', !isAct);
    btn.classList.toggle('t-muted', !isAct);
  });
}

function syncSeasonalSnowSettingsUI() {
  if (typeof document === 'undefined' || typeof document.getElementById !== 'function') return;
  _syncSnowPillGroup('snowModeBtn', getSeasonalSnowMode(), ['auto', 'on', 'off']);
  _syncSnowPillGroup('snowIntensityBtn', getSeasonalSnowIntensity(), ['light', 'medium', 'heavy']);
  _syncSnowPillGroup('snowCapsBtn', getSeasonalSnowCapsEnabled() ? 'on' : 'off', ['on', 'off']);
}

function initSeasonalSnowEffect() {
  if (
    typeof window === 'undefined'
    || typeof document === 'undefined'
    || typeof document.createElement !== 'function'
    || !document.body
    || typeof window.requestAnimationFrame !== 'function'
  ) return;

  if (_snowCleanupFn) {
    _snowCleanupFn();
    _snowCleanupFn = null;
  }

  const root = document.documentElement;
  const mode = getSeasonalSnowMode();
  const intensity = getSeasonalSnowIntensity();
  const capsOn = getSeasonalSnowCapsEnabled();
  const prefersReduced = isReducedMotionEnabled();
  const shouldRun = !prefersReduced && (mode === 'on' || (mode === 'auto' && isSeasonalSnowDate()));

  if (root && root.classList) {
    root.classList.toggle('seasonal-snow-active', shouldRun);
    root.classList.toggle('seasonal-snow-caps', shouldRun && capsOn);
    if (root.dataset) root.dataset.snowIntensity = intensity;
  }
  syncSeasonalSnowSettingsUI();
  if (!shouldRun) return;

  const preset = _SNOW_PRESETS[intensity] || _SNOW_PRESETS.light;
  const canvas = document.createElement('canvas');
  canvas.id = 'seasonalSnowCanvas';
  canvas.className = 'seasonal-snow-canvas';
  canvas.setAttribute('aria-hidden', 'true');
  const ctx = canvas.getContext && canvas.getContext('2d');
  if (!ctx) return;

  document.body.appendChild(canvas);

  let width = 0;
  let height = 0;
  let dpr = 1;
  const resize = () => {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth || 360;
    height = window.innerHeight || 640;
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  resize();

  const count = width < 640 ? preset.mob : preset.desk;
  const flakes = Array.from({ length: count }, () => ({
    x: Math.random() * width,
    y: Math.random() * height,
    r: preset.rMin + Math.random() * preset.rSpan,
    vy: preset.vyMin + Math.random() * preset.vySpan,
    vx: preset.vxDrift + (Math.random() - 0.5) * 0.35,
    phase: Math.random() * Math.PI * 2,
    alpha: preset.alphaMin + Math.random() * preset.alphaSpan,
  }));

  let rafId = 0;
  let active = true;

  const tick = (ts) => {
    if (!active || document.hidden) {
      rafId = 0;
      return;
    }
    const isLight = root.classList.contains('theme-light');
    ctx.clearRect(0, 0, width, height);
    for (let i = 0; i < flakes.length; i++) {
      const f = flakes[i];
      f.y += f.vy;
      f.x += f.vx + Math.sin(ts * 0.0007 + f.phase) * preset.sway;
      if (f.y > height + 8) {
        f.y = -8;
        f.x = Math.random() * width;
      }
      if (f.x < -10) f.x = width + 10;
      else if (f.x > width + 10) f.x = -10;
      ctx.beginPath();
      ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
      ctx.fillStyle = isLight
        ? `rgba(56, 189, 248, ${(f.alpha * 0.65).toFixed(2)})`
        : `rgba(255, 255, 255, ${f.alpha.toFixed(2)})`;
      ctx.fill();
    }
    rafId = window.requestAnimationFrame(tick);
  };

  const onVisChange = () => {
    if (document.hidden) {
      if (rafId) { window.cancelAnimationFrame(rafId); rafId = 0; }
    } else if (active && !rafId) {
      rafId = window.requestAnimationFrame(tick);
    }
  };

  window.addEventListener('resize', resize, { passive: true });
  document.addEventListener('visibilitychange', onVisChange);
  rafId = window.requestAnimationFrame(tick);

  _snowCleanupFn = () => {
    active = false;
    if (rafId) window.cancelAnimationFrame(rafId);
    window.removeEventListener('resize', resize);
    document.removeEventListener('visibilitychange', onVisChange);
    canvas.remove();
  };
}

function setSeasonalSnowMode(mode) {
  const clean = (mode === 'on' || mode === 'off') ? mode : 'auto';
  try { localStorage.setItem(_SEASONAL_SNOW_KEY, clean); } catch (_) {}
  initSeasonalSnowEffect();
  if (typeof window.hapticFeedback === 'function') window.hapticFeedback('selection');
  return clean;
}

function setSeasonalSnowIntensity(level) {
  const clean = _SNOW_PRESETS[level] ? level : 'light';
  try { localStorage.setItem(_SEASONAL_SNOW_INTENSITY_KEY, clean); } catch (_) {}
  initSeasonalSnowEffect();
  if (typeof window.hapticFeedback === 'function') window.hapticFeedback('selection');
  return clean;
}

function setSeasonalSnowCaps(val) {
  const enabled = (val === true || val === 'on' || val === '1');
  try { localStorage.setItem(_SEASONAL_SNOW_CAPS_KEY, enabled ? '1' : '0'); } catch (_) {}
  initSeasonalSnowEffect();
  if (typeof window.hapticFeedback === 'function') window.hapticFeedback('selection');
  return enabled;
}

function maybeTriggerSeasonalCelebration(userObj = null) {
  if (typeof window === 'undefined' || typeof document === 'undefined') return null;
  if (isReducedMotionEnabled()) return null;
  if (typeof window.triggerCelebrationBurst !== 'function') return null;
  const now = new Date();
  const gm = now.getMonth() + 1;
  const gd = now.getDate();
  const gy = now.getFullYear();
  let eventKey = null;
  let colors = null;
  let msgFa = '';
  let msgEn = '';

  // 1. Gregorian New Year (Jan 1–2)
  if (gm === 1 && gd <= 2) {
    eventKey = `newyear_${gy}_${gm}_${gd}`;
    colors = ['#fbbf24', '#38bdf8', '#f8fafc', '#f472b6'];
    msgFa = `سال نو میلادی ${gy} مبارک`;
    msgEn = `Happy New Year ${gy}`;
  } else if (typeof gregorianToJalali === 'function') {
    // 2. Jalali Nowruz (1–3 Farvardin)
    const [jy, jm, jd] = gregorianToJalali(gy, gm, gd);
    if (jm === 1 && jd <= 3) {
      eventKey = `nowruz_${jy}_${jm}_${jd}`;
      colors = ['#34d399', '#fbbf24', '#f472b6', '#f8fafc'];
      msgFa = `نوروز ${jy} مبارک`;
      msgEn = `Happy Nowruz ${jy}`;
    }
  }

  // 3. User Birthday check (when profile data is hydrated)
  if (!eventKey && userObj && typeof userObj === 'object') {
    const rawBirth = String(userObj.birth_date || '').trim();
    const bm = rawBirth.match(/(\d{4})[-/](\d{1,2})[-/](\d{1,2})/);
    if (bm) {
      const bMonth = Number(bm[2]);
      const bDay = Number(bm[3]);
      const isGregorianBirth = Number(bm[1]) >= 1900;
      let isBirthdayToday = false;
      if (isGregorianBirth) {
        isBirthdayToday = (gm === bMonth && gd === bDay);
      } else if (typeof gregorianToJalali === 'function') {
        const [, jm, jd] = gregorianToJalali(gy, gm, gd);
        isBirthdayToday = (jm === bMonth && jd === bDay);
      }
      if (isBirthdayToday) {
        eventKey = `birthday_${gy}_${gm}_${gd}`;
        colors = ['#f472b6', '#fbbf24', '#a78bfa', '#38bdf8'];
        msgFa = 'تولدتان مبارک';
        msgEn = 'Happy Birthday';
      }
    }
  }

  if (!eventKey) return null;
  const storageKey = `remna_celebration_${eventKey}`;
  try {
    if (localStorage.getItem(storageKey) === '1') return null;
    localStorage.setItem(storageKey, '1');
  } catch (_) {}

  const w = window.innerWidth || 390;
  const h = window.innerHeight || 780;
  const bursts = [
    { delay: 120, x: Math.round(w * 0.24), y: Math.round(h * 0.28) },
    { delay: 500, x: Math.round(w * 0.76), y: Math.round(h * 0.26) },
    { delay: 900, x: Math.round(w * 0.50), y: Math.round(h * 0.22) },
  ];
  bursts.forEach(({ delay, x, y }) => {
    setTimeout(() => window.triggerCelebrationBurst(null, { x, y, colors }), delay);
  });
  if (typeof window.showToast === 'function' && (msgFa || msgEn)) {
    setTimeout(() => window.showToast(_utilsTr(msgFa, msgEn), 'success', 3800), 180);
  }
  return eventKey;
}

if (typeof window !== 'undefined') {
  window.isSeasonalSnowDate = isSeasonalSnowDate;
  window.getSeasonalSnowMode = getSeasonalSnowMode;
  window.getSeasonalSnowIntensity = getSeasonalSnowIntensity;
  window.getSeasonalSnowCapsEnabled = getSeasonalSnowCapsEnabled;
  window.syncSeasonalSnowSettingsUI = syncSeasonalSnowSettingsUI;
  window.setSeasonalSnowMode = setSeasonalSnowMode;
  window.setSeasonalSnowIntensity = setSeasonalSnowIntensity;
  window.setSeasonalSnowCaps = setSeasonalSnowCaps;
  window.initSeasonalSnowEffect = initSeasonalSnowEffect;
  window.maybeTriggerSeasonalCelebration = maybeTriggerSeasonalCelebration;
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
      initSeasonalSnowEffect();
      maybeTriggerSeasonalCelebration(window.lastUserData?.user || null);
    }, { once: true });
  } else {
    initSeasonalSnowEffect();
    maybeTriggerSeasonalCelebration(window.lastUserData?.user || null);
  }
}


