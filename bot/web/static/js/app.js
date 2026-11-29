/**
 * RemnaStore Pro - Main Application Controller
 */

window.lastUserData = null;
window.currentAccountId = null;
window.storeSettings = null;

const _domCache = new Map();
const $ = id => {
  let elem = _domCache.get(id);
  if (!elem || !elem.isConnected) {
    elem = document.getElementById(id);
    if (elem) _domCache.set(id, elem);
  }
  return elem;
};
// toPersianDigits is provided globally by utils.js

// 1. Splash Screen Logic (zero artificial delay when cache/API is ready)
function dismissSplash() {
  const splashScreen = $('splashScreen');
  const splashBar = $('splashBar');
  if (!splashScreen || splashScreen.classList.contains('hidden')) return;
  if (splashBar) splashBar.style.width = '100%';
  splashScreen.style.opacity = '0';
  splashScreen.style.pointerEvents = 'none';
  setTimeout(() => splashScreen.classList.add('hidden'), 220);
}

function runSplash() {
  const splashScreen = $('splashScreen');
  const splashBar = $('splashBar');
  if (!splashScreen || !splashBar) return;

  splashScreen.classList.remove('hidden');
  splashScreen.style.opacity = '1';
  splashScreen.style.pointerEvents = 'auto';
  splashBar.style.width = '0%';
  setTimeout(() => { splashBar.style.width = '100%'; }, 25);
  setTimeout(dismissSplash, 260);
}

$('reloadBtn')?.addEventListener('click', runSplash);

// Accordion Toggle for Settings Boxes
function toggleSettingsBox(targetId) {
  if (!targetId) return;
  const targetBody = $(targetId);
  if (!targetBody) return;
  const isHidden = targetBody.classList.contains('hidden');
  const box = targetBody.closest('.settings-box');
  const chevron = box ? box.querySelector('.settings-box-chevron') : null;
  if (isHidden) {
    targetBody.classList.remove('hidden');
    chevron?.classList.add('rotate-180');
  } else {
    targetBody.classList.add('hidden');
    chevron?.classList.remove('rotate-180');
  }
  if (typeof hapticFeedback === 'function') hapticFeedback('selection');
}
window.toggleSettingsBox = toggleSettingsBox;

function _appIsEn() {
  return typeof window !== 'undefined' && (Boolean(window.isAppEn?.()) || window.getAppLanguage?.() === 'en');
}
function _appTr(fa, en) {
  return (typeof window !== 'undefined' && typeof window.trText === 'function')
    ? window.trText(fa, en)
    : (_appIsEn() ? en : fa);
}

let currentMonthlyIndex = 0;

function updateMonthlyReportView(index) {
  if (typeof index === 'number') currentMonthlyIndex = index;
  const sub = window.lastUserData?.active_sub || window.currentSub;
  if (!sub) return;
  const isEn = _appIsEn();

  const history = (Array.isArray(sub.monthly_history) && sub.monthly_history.length > 0)
    ? sub.monthly_history
    : [{
        month_name: sub.current_month_name || _appTr('ماه جاری', 'Current Month'),
        full_name: sub.current_month_name || _appTr('ماه جاری', 'Current Month'),
        total_used_gb: sub.month_used_gb ?? '0.00',
        month_weeks_totals_gb: sub.month_weeks_totals_gb || [0, 0, 0, 0],
        nodes_breakdown: sub.week_breakdown || sub.today_breakdown || [],
      }];

  if (currentMonthlyIndex < 0) currentMonthlyIndex = 0;
  if (currentMonthlyIndex >= history.length) currentMonthlyIndex = history.length - 1;

  const mData = history[currentMonthlyIndex];

  const mNameRaw = mData.month_name || '';
  const mNameLoc = toLocalizedMonthName(mNameRaw);
  const mFullLoc = toLocalizedMonthName(mData.full_name || mNameRaw || '');

  const repMonthlyTitle = $('repMonthlyTitle');
  if (repMonthlyTitle) {
    const iconHtml = typeof uiIcon === 'function' ? uiIcon('reports', 'w-4 h-4') : '';
    const mName = escapeHtml(mNameLoc);
    repMonthlyTitle.innerHTML = isEn
      ? `${iconHtml}<span>Monthly Report — ${mName}</span>`
      : `${iconHtml}<span>گزارش جامع ماه ${mName}</span>`;
  }

  const repMonthlyCurrentLabel = $('repMonthlyCurrentLabel');
  if (repMonthlyCurrentLabel) repMonthlyCurrentLabel.innerText = mFullLoc || mNameLoc || _appTr('ماه جاری', 'Current Month');

  const repMonthlyPeriodBadge = $('repMonthlyPeriodBadge');
  if (repMonthlyPeriodBadge) {
    repMonthlyPeriodBadge.innerText = (currentMonthlyIndex === 0)
      ? _appTr('ماه جاری', 'Current Month')
      : _appTr('آرشیو گذشته', 'Archive');
  }

  const repMonthlyTotal = $('repMonthlyTotal');
  if (repMonthlyTotal) repMonthlyTotal.innerHTML = fmtTraffic(mData.total_used_gb ?? '0.00', { html: true });

  const monthlyCanvas = $('repMonthlyChartCanvas');
  const monthlyEmpty = $('repMonthlyEmptyState');
  if (monthlyCanvas && monthlyEmpty) {
    monthlyCanvas.classList.remove('hidden');
    monthlyEmpty.classList.add('hidden');
  }

  if (typeof renderBarChart === 'function') {
    try {
      renderBarChart(
        'repMonthlyChartCanvas',
        mData.month_weeks_totals_gb || [0, 0, 0, 0],
        isEn ? ['Week 1', 'Week 2', 'Week 3', 'Week 4'] : ['هفته 1', 'هفته 2', 'هفته 3', 'هفته 4'],
        true
      );
    } catch (e) {
      console.warn('Could not render monthly chart:', e);
    }
  }

  if (typeof renderNodeBreakdown === 'function') {
    renderNodeBreakdown(
      'repMonthlyNodesContainer',
      mData.nodes_breakdown || [],
      isEn
        ? `No traffic recorded for ${mNameLoc || 'this month'}.`
        : `مصرفی در ماه ${mNameLoc || ''} ثبت نشده است.`
    );
  }

  const prevBtn = $('repMonthPrevBtn');
  const nextBtn = $('repMonthNextBtn');
  const prevLabel = $('repMonthPrevLabel');
  const nextLabel = $('repMonthNextLabel');

  const hasPrev = currentMonthlyIndex < history.length - 1;
  const hasNext = currentMonthlyIndex > 0;

  if (prevBtn) {
    prevBtn.disabled = !hasPrev;
    prevBtn.classList.toggle('opacity-40', !hasPrev);
    prevBtn.classList.toggle('cursor-not-allowed', !hasPrev);
  }
  if (prevLabel) {
    const prevName = toLocalizedMonthName(history[currentMonthlyIndex + 1]?.month_name || '');
    prevLabel.innerText = hasPrev ? (prevName || _appTr('ماه قبل', 'Prev Month')) : _appTr('ماه قبل', 'Prev Month');
  }

  if (nextBtn) {
    nextBtn.disabled = !hasNext;
    nextBtn.classList.toggle('opacity-40', !hasNext);
    nextBtn.classList.toggle('cursor-not-allowed', !hasNext);
  }
  if (nextLabel) {
    const nextName = toLocalizedMonthName(history[currentMonthlyIndex - 1]?.month_name || '');
    nextLabel.innerText = hasNext ? (nextName || _appTr('ماه بعد', 'Next Month')) : _appTr('ماه بعد', 'Next Month');
  }
}
window.updateMonthlyReportView = updateMonthlyReportView;

// 2. Tab Navigation (5 Tabs)
const _dirtyTabs = { reports: false, shop: false, wallet: false };

function isTabVisible(tabId) {
  const el = $(tabId);
  return Boolean(el && !el.classList.contains('hidden'));
}

function updateDashboardWheelBadge(canSpin, nextSeconds, tickets, hasActiveSub) {
  const badge = document.getElementById('luckyWheelBadge');
  if (!badge) return;
  badge.classList.remove('hidden');
  if (hasActiveSub === false) {
    badge.className = 'w-2 h-2 rounded-full bg-slate-400/40 inline-flex items-center justify-center';
    badge.innerHTML = '';
    return;
  }
  const rem = typeof nextSeconds === 'number' ? nextSeconds : 0;
  if (tickets > 0 && rem > 0) {
    badge.className = 'text-[10px] font-sans font-bold px-1.5 py-0.5 rounded-lg border border-cyan-500/30 bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 leading-tight whitespace-nowrap inline-flex items-center justify-center';
    badge.innerText = _appTr(`${tickets} تیکت`, `${tickets} tickets`);
  } else if (rem > 0) {
    badge.className = 'text-[10px] font-sans font-bold px-1.5 py-0.5 rounded-lg border border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400 leading-tight whitespace-nowrap inline-flex items-center justify-center';
    badge.innerText = typeof formatCountdown === 'function' ? formatCountdown(rem) : `${Math.ceil(rem / 60)}m`;
  } else {
    badge.className = 'w-2.5 h-2.5 rounded-full bg-emerald-500 relative inline-flex items-center justify-center';
    badge.innerHTML = '<span class="absolute inset-0 rounded-full bg-emerald-400 animate-ping opacity-75"></span>';
  }
}
window.updateDashboardWheelBadge = updateDashboardWheelBadge;

function _initShopModuleOnce() {
  if (!window._shopModuleInitialized) {
    window._shopModuleInitialized = true;
    if (typeof window.setupCouponInput === 'function') window.setupCouponInput();
  }
}

function _syncShopTabIfDirty(force = false) {
  if (!force && !_dirtyTabs.shop) return;
  const d = window.lastUserData;
  if (!d) return;
  if (typeof window.renderShopPlans === 'function') {
    _dirtyTabs.shop = false;
    window.renderShopPlans(d);
  }
  if (typeof window.updateCustomPlanCalculation === 'function') {
    window.updateCustomPlanCalculation();
  }
}

function _syncWalletTabIfDirty(force = false) {
  if (!force && !_dirtyTabs.wallet) return;
  const d = window.lastUserData;
  if (!d || typeof window.renderWalletTransactions !== 'function') return;
  _dirtyTabs.wallet = false;
  window.renderWalletTransactions(d.transactions || []);
}

async function _syncReportsTabIfDirty(force = false) {
  if (typeof window.ensureFeatureScript === 'function') {
    await window.ensureFeatureScript('charts');
  }
  const d = window.lastUserData;
  if (!d) return;
  if (force || _dirtyTabs.reports) {
    _dirtyTabs.reports = false;
    if (typeof window.renderReportsHubData === 'function') {
      window.renderReportsHubData(d);
    }
    if (typeof window.renderUserLeaderboard === 'function') {
      window.renderUserLeaderboard(d.leaderboard, window.currentUserLbPeriod || 'weekly');
    }
    renderReportsCharts(d.active_sub);
  }
}

function renderReportsCharts(sub) {
  if (!isTabVisible('tab-reports')) {
    _dirtyTabs.reports = true;
    return;
  }
  const currentSub = sub || window.lastUserData?.active_sub;
  const hasActiveSub = Boolean(window.lastUserData?.has_active_sub && currentSub);
  if (!hasActiveSub) {
    if (typeof resetActiveSubAnalytics === 'function') {
      resetActiveSubAnalytics();
    }
    return;
  }
  const dailyCanvas = $('repDailyChartCanvas');
  const dailyEmpty = $('repDailyEmptyState');
  if (dailyCanvas) dailyCanvas.classList.remove('hidden');
  if (dailyEmpty) dailyEmpty.classList.add('hidden');

  const nightlyCanvas = $('repNightlyChartCanvas');
  const nightlyEmpty = $('repNightlyEmptyState');
  if (nightlyCanvas) nightlyCanvas.classList.remove('hidden');
  if (nightlyEmpty) nightlyEmpty.classList.add('hidden');

  const weeklyCanvas = $('repWeeklyChartCanvas');
  const weeklyEmpty = $('repWeeklyEmptyState');
  if (weeklyCanvas) weeklyCanvas.classList.remove('hidden');
  if (weeklyEmpty) weeklyEmpty.classList.add('hidden');

  const monthlyCanvas = $('repMonthlyChartCanvas');
  const monthlyEmpty = $('repMonthlyEmptyState');
  if (monthlyCanvas) monthlyCanvas.classList.remove('hidden');
  if (monthlyEmpty) monthlyEmpty.classList.add('hidden');

  const hourlyData = currentSub.hourly_usage?.data || Array(12).fill(0);
  const hourlyLabels = currentSub.hourly_usage?.labels || [
    '00-02','02-04','04-06','06-08','08-10','10-12',
    '12-14','14-16','16-18','18-20','20-22','22-24'
  ];

  const yHourlyData = currentSub.yesterday_hourly_usage?.data || Array(12).fill(0);
  const yHourlyLabels = currentSub.yesterday_hourly_usage?.labels || hourlyLabels;
  const hasYTraffic = Boolean(
    (currentSub.yesterday_used_gb && Number(currentSub.yesterday_used_gb) > 0) ||
    yHourlyData.some(v => Number(v) > 0)
  );

  if (nightlyCanvas) nightlyCanvas.classList.toggle('hidden', !hasYTraffic);
  if (nightlyEmpty) nightlyEmpty.classList.toggle('hidden', hasYTraffic);

  if (typeof renderBarChart === 'function') {
    const isEn = _appIsEn();
    renderBarChart('repDailyChartCanvas', hourlyData, hourlyLabels, false);
    if (hasYTraffic) {
      renderBarChart('repNightlyChartCanvas', yHourlyData, yHourlyLabels, false);
    }
    renderBarChart(
      'repWeeklyChartCanvas',
      currentSub.week_daily_totals_gb || [0, 0, 0, 0, 0, 0, 0],
      currentSub.week_day_labels || (isEn ? ['Sat', 'Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri'] : ['ش', 'ی', 'د', 'س', 'چ', 'پ', 'ج']),
      false
    );
  }
  if (typeof updateMonthlyReportView === 'function') {
    updateMonthlyReportView(currentMonthlyIndex);
  } else if (typeof renderBarChart === 'function') {
    renderBarChart(
      'repMonthlyChartCanvas',
      currentSub.month_weeks_totals_gb || [0, 0, 0, 0],
      _appIsEn() ? ['Week 1', 'Week 2', 'Week 3', 'Week 4'] : ['هفته 1', 'هفته 2', 'هفته 3', 'هفته 4'],
      true
    );
  }
  if (typeof renderActiveSubAnalytics === 'function') {
    renderActiveSubAnalytics(currentSub);
  }
}
window.renderReportsCharts = renderReportsCharts;

async function switchTab(targetId) {
  if (!targetId || window.isSystemBlocked) return;
  const navButtons = document.querySelectorAll('.nav-btn');
  const tabPanes = document.querySelectorAll('.tab-pane');

  tabPanes.forEach(pane => {
    if (pane.id === targetId) {
      pane.classList.remove('hidden');
    } else {
      pane.classList.add('hidden');
    }
  });

  if (targetId === 'tab-shop') {
    if (typeof window.showShopGuidanceToast === 'function') {
      window.showShopGuidanceToast();
    }
  } else {
    if (typeof window.dismissToast === 'function') {
      window.dismissToast();
    }
  }

  navButtons.forEach(b => {
    const isTarget = b.getAttribute('data-tab') === targetId;
    b.classList.toggle('is-active', isTarget);
    b.setAttribute('aria-selected', isTarget ? 'true' : 'false');
  });
  if (typeof syncTelegramBackButton === 'function') {
    syncTelegramBackButton();
  }
  document.getElementById('contentArea')?.scrollTo({ top: 0, behavior: 'instant' });

  if (targetId === 'tab-shop') {
    if (typeof window.ensureFeatureScript === 'function') {
      await window.ensureFeatureScript('shop');
    }
    _initShopModuleOnce();
    _syncShopTabIfDirty();
    if (typeof window.showShopGuidanceToast === 'function') {
      window.showShopGuidanceToast();
    }
  } else if (targetId === 'tab-reports') {
    setTimeout(() => { _syncReportsTabIfDirty(); }, 40);
  } else if (targetId === 'tab-wallet') {
    _syncWalletTabIfDirty();
  }
}
window.switchTab = switchTab;

function setupTabNavigation() {
  const navButtons = document.querySelectorAll('.nav-btn');
  navButtons.forEach(btn => {
    btn.onclick = () => {
      if (window.isSystemBlocked) return;
      const targetId = btn.getAttribute('data-tab');
      if (targetId) switchTab(targetId);
    };
  });
}
window.setupTabNavigation = setupTabNavigation;

// 3. Sub-tabs in Reports Hub
function setupReportsSubtabs() {
  const repSubDaily = $('repSubDaily');
  const repSubNightly = $('repSubNightly');
  const repSubWeekly = $('repSubWeekly');
  const repSubMonthly = $('repSubMonthly');
  const repSubAnalytics = $('repSubAnalytics');
  const viewRepDaily = $('viewRepDaily');
  const viewRepNightly = $('viewRepNightly');
  const viewRepWeekly = $('viewRepWeekly');
  const viewRepMonthly = $('viewRepMonthly');
  const viewRepAnalytics = $('viewRepAnalytics');

  function setRepSub(activeBtn, activeView) {
    const baseCls = 'flex-1 min-w-0 py-1.5 px-1 rounded-xl transition text-center flex flex-col sm:flex-row items-center justify-center gap-0.5 sm:gap-1 whitespace-nowrap text-[10px] sm:text-xs';
    [repSubDaily, repSubNightly, repSubWeekly, repSubMonthly, repSubAnalytics].forEach(b => {
      if (b) b.className = `${baseCls} font-medium t-muted hover:t-main`;
    });
    if (activeBtn) activeBtn.className = `${baseCls} font-bold bg-blue-600 text-white shadow-sm`;

    [viewRepDaily, viewRepNightly, viewRepWeekly, viewRepMonthly, viewRepAnalytics].forEach(v => v?.classList.add('hidden'));
    activeView?.classList.remove('hidden');

    if (activeView === viewRepWeekly || activeView === viewRepMonthly || activeView === viewRepAnalytics) {
      setTimeout(() => renderReportsCharts(), 60);
    }
  }

  repSubDaily?.addEventListener('click', () => setRepSub(repSubDaily, viewRepDaily));
  repSubNightly?.addEventListener('click', () => setRepSub(repSubNightly, viewRepNightly));
  repSubWeekly?.addEventListener('click', () => setRepSub(repSubWeekly, viewRepWeekly));
  repSubMonthly?.addEventListener('click', () => {
    setRepSub(repSubMonthly, viewRepMonthly);
    if (typeof updateMonthlyReportView === 'function') {
      updateMonthlyReportView(currentMonthlyIndex);
    }
  });
  repSubAnalytics?.addEventListener('click', () => {
    setRepSub(repSubAnalytics, viewRepAnalytics);
    if (typeof window.celebrateReadyQuestsIfAny === 'function') {
      window.celebrateReadyQuestsIfAny();
    }
  });

  $('repMonthPrevBtn')?.addEventListener('click', () => {
    if (typeof updateMonthlyReportView === 'function') {
      updateMonthlyReportView(currentMonthlyIndex + 1);
    }
    if (typeof hapticFeedback === 'function') hapticFeedback('selection');
  });
  $('repMonthNextBtn')?.addEventListener('click', () => {
    if (typeof updateMonthlyReportView === 'function') {
      updateMonthlyReportView(currentMonthlyIndex - 1);
    }
    if (typeof hapticFeedback === 'function') hapticFeedback('selection');
  });
}

const _isUnsetSubPlaceholder = (v) => !v || v.includes('در حال') || v.includes('یافت نشد') || v.includes('Loading') || v.includes('No active');

// 4. Copy Subscription Button & Box
function setupSubscriptionActions() {
  const copySubBtn = $('copySubBtn');

  copySubBtn?.addEventListener('click', async () => {
    const urlToCopy = window.lastUserData?.active_sub?.subscription_url || $('subInput')?.value || $('subDisplayBox')?.innerText?.trim();
    if (_isUnsetSubPlaceholder(urlToCopy)) {
      showToast(_appTr('⚠️ لینک اشتراکی برای کپی یافت نشد.', '⚠️ No subscription link found to copy.'));
      return;
    }
    const ok = await copyToClipboard(urlToCopy, _appTr('📋 لینک اشتراک با موفقیت در کلیپ‌بورد کپی شد.', '📋 Subscription link copied to clipboard.'));
    if (ok) {
      hapticFeedback('success');
      copySubBtn.classList.add('t-success', 'border-emerald-500');
      copySubBtn.classList.remove('t-muted');
      setTimeout(() => {
        copySubBtn.classList.remove('t-success', 'border-emerald-500');
        copySubBtn.classList.add('t-muted');
      }, 1800);
    }
  });

  $('subBoxWrapper')?.addEventListener('click', () => {
    const url = ($('subInput')?.value || '').trim();
    if (url && !_isUnsetSubPlaceholder(url)) {
      copyToClipboard(url, _appTr('📋 لینک اشتراک با موفقیت در کلیپ‌بورد کپی شد.', '📋 Subscription link copied to clipboard.'));
      hapticFeedback('success');
    }
  });

  $('noSubGoToShopBtn')?.addEventListener('click', () => {
    const shopNav = document.querySelector('.nav-btn[data-tab="tab-shop"]');
    if (shopNav) {
      shopNav.click();
    } else if (typeof switchTab === 'function') {
      switchTab('tab-shop');
    }
    hapticFeedback('impact');
  });
}

// 5. Toggle QR Code (Dedicated Modern Modal)
function setupQrToggle() {
  const qrToggleBtn = $('qrToggleBtn');
  const closeQrModalBtn = $('closeQrModalBtn');
  const copySubFromQrModalBtn = $('copySubFromQrModalBtn');
  const qrModal = $('qrModal');

  qrToggleBtn?.addEventListener('click', () => {
    window.currentModalQrUri = null;
    openModal('qrModal');
    syncTelegramBackButton();
  });

  closeQrModalBtn?.addEventListener('click', () => {
    window.currentModalQrUri = null;
    closeModal('qrModal');
    syncTelegramBackButton();
  });

  copySubFromQrModalBtn?.addEventListener('click', () => {
    const url = (window.currentModalQrUri || $('subInput')?.value || '').trim();
    if (url && !_isUnsetSubPlaceholder(url)) {
      copyToClipboard(url, _appTr('📋 لینک اشتراک با موفقیت در کلیپ‌بورد کپی شد.', '📋 Subscription link copied to clipboard.'));
    }
  });

  qrModal?.addEventListener('click', (e) => {
    if (e.target === qrModal) {
      window.currentModalQrUri = null;
      closeModal('qrModal');
      syncTelegramBackButton();
    }
  });
}

// 5.1 Subscription Configs Modal
function setupConfigsModal() {
  const openConfigsModalBtn = $('openConfigsModalBtn');
  const closeConfigsModalBtn = $('closeConfigsModalBtn');
  const configsModal = $('configsModal');
  const configsModalList = $('configsModalList');
  const configsModalCount = $('configsModalCount');
  const copyAllConfigsBtn = $('copyAllConfigsBtn');

  let currentConfigsList = [];

  const renderConfigsCards = (configs) => {
    currentConfigsList = configs;
    const isEn = _appIsEn();
    if (configsModalCount) {
      configsModalCount.innerText = isEn ? `${currentConfigsList.length} configs` : `${currentConfigsList.length} کانفیگ`;
    }

    configsModalList.innerHTML = currentConfigsList.map(c => {
      const safeName = escapeHtml(c.name || _appTr('کانفیگ سرور', 'Server Config'));
      const protoBadge = escapeHtml((c.protocol || 'vpn').toUpperCase());
      const flag = c.flag || '🌐';

      return `
        <div class="config-row-item card-inset p-2.5 rounded-2xl flex items-center justify-between gap-2.5 transition hover:border-slate-500 border border-card-border">
          <div class="flex items-center gap-1.5 shrink-0">
            <button type="button" class="copy-single-cfg-btn w-8 h-8 rounded-xl card-inset border border-card-border flex items-center justify-center transition active:scale-90 hover:border-cyan-500/40 t-muted hover:t-accent" data-uri="${encodeURIComponent(c.uri)}" title="${_appTr('کپی کانفیگ', 'Copy config')}">
              <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="${_appTr('کپی', 'Copy')}" />
            </button>
            <button type="button" class="qr-single-cfg-btn w-8 h-8 rounded-xl card-inset border border-card-border flex items-center justify-center transition active:scale-90 hover:border-cyan-500/40 t-muted hover:t-accent" data-uri="${encodeURIComponent(c.uri)}" data-name="${encodeURIComponent(c.name)}" title="${_appTr('نمایش کیوآرکد', 'Show QR Code')}">
              <img src="/static/img/icons/qr.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="QR" />
            </button>
          </div>
          <div class="flex items-center gap-2 overflow-hidden flex-1 min-w-0" dir="ltr">
            <span class="w-7 h-7 rounded-xl bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center shrink-0">
              <img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" width="14" height="14" alt="" />
            </span>
            <div class="min-w-0 flex-1 text-left">
              <span class="text-xs font-bold t-main truncate block config-name-label" title="${safeName}">${safeName}</span>
              <span class="text-[10px] t-muted font-sans font-semibold">${protoBadge}</span>
            </div>
          </div>
        </div>
      `;
    }).join('');

    // Wire single copy buttons
    configsModalList.querySelectorAll('.copy-single-cfg-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const uri = decodeURIComponent(btn.getAttribute('data-uri') || '');
        if (uri) {
          copyToClipboard(uri, _appTr('کانفیگ اختصاصی با موفقیت در کلیپ‌بورد کپی شد.', 'Config copied to clipboard.'));
          hapticFeedback('success');
          btn.innerHTML = `<img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="${_appTr('کپی شد', 'Copied')}" />`;
          setTimeout(() => {
            btn.innerHTML = `<img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="${_appTr('کپی', 'Copy')}" />`;
          }, 1800);
        }
      });
    });

    // Wire single QR buttons
    configsModalList.querySelectorAll('.qr-single-cfg-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const uri = decodeURIComponent(btn.getAttribute('data-uri') || '');
        if (uri) {
          window.currentModalQrUri = uri;
          const modalQrImg = $('modalQrImage');
          if (modalQrImg) {
            if (typeof window.setAuthQrImage === 'function') {
              window.setAuthQrImage(modalQrImg, uri);
            } else {
              modalQrImg.src = `/api/user/qr?text=${encodeURIComponent(uri)}`;
            }
          }
          openModal('qrModal');
          syncTelegramBackButton();
        }
      });
    });
  };

  const loadAndRenderConfigs = async () => {
    if (!configsModalList) return;
    if (!window.lastUserData?.active_sub) {
      configsModalList.innerHTML = `
        <div class="text-center py-6 text-slate-400 text-xs space-y-2">
          <img src="/static/img/icons/phone.svg?v=fl2" class="ui-icon-img w-8 h-8 mx-auto" width="32" height="32" alt="" />
          <div class="leading-relaxed">${_appTr('اشتراک فعالی برای نمایش کانفیگ‌ها وجود ندارد.', 'No active subscription to show configs.')}</div>
        </div>
      `;
      if (configsModalCount) configsModalCount.innerText = _appTr('0 کانفیگ', '0 configs');
      return;
    }
    configsModalList.innerHTML = `
      <div class="text-center py-6 text-slate-400 text-xs space-y-2">
        <img src="/static/img/icons/sync.svg?v=fl2" class="ui-icon-img w-8 h-8 mx-auto animate-spin" width="32" height="32" alt="" />
        <div>${_appTr('در حال دریافت کانفیگ‌ها از پنل...', 'Fetching configs from panel...')}</div>
      </div>
    `;

    try {
      const targetAccId = window.currentAccountId || window.lastUserData?.active_sub?.account_id || window.lastUserData?.active_sub?.id;
      const res = await window.api.getSubscriptionConfigs(targetAccId);
      const resData = res?.data || res;
      let configs = resData?.configs || res?.configs || [];

      if (configs && configs.length > 0) {
        renderConfigsCards(configs);
      } else {
        currentConfigsList = [];
        if (configsModalCount) configsModalCount.innerText = _appTr('0 کانفیگ', '0 configs');
        const msg = resData?.message || res?.message || resData?.error || res?.error || _appTr('کانفیگی در پنل رمنانو یافت نشد.', 'No configs found in panel.');
        configsModalList.innerHTML = `
          <div class="text-center py-6 t-muted text-xs space-y-2">
            <img src="/static/img/icons/warning.svg?v=fl2" class="ui-icon-img w-8 h-8 mx-auto" width="32" height="32" alt="" />
            <div class="leading-relaxed font-medium">${escapeHtml(msg)}</div>
            <div class="pt-2 flex items-center justify-center gap-2">
              <button type="button" id="retryConfigsBtn" class="px-3 py-1.5 rounded-xl s-accent-soft border text-[11px] font-bold transition active:scale-95 inline-flex items-center gap-1.5">
                <img src="/static/img/icons/sync.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" width="14" height="14" alt="" />
                <span>${_appTr('تلاش مجدد', 'Retry')}</span>
              </button>
            </div>
          </div>
        `;
        $('retryConfigsBtn')?.addEventListener('click', loadAndRenderConfigs);
      }
    } catch (e) {
      configsModalList.innerHTML = `
        <div class="text-center py-6 t-danger text-xs space-y-2">
          <img src="/static/img/icons/cross.svg?v=fl2" class="ui-icon-img w-8 h-8 mx-auto" width="32" height="32" alt="" />
          <div class="leading-relaxed">${_appTr('خطا در دریافت کانفیگ‌ها:', 'Error loading configs:')} ${escapeHtml(e?.message || _appTr('ارتباط با سرور برقرار نشد', 'Could not reach server'))}</div>
          <div class="pt-2 flex items-center justify-center gap-2">
            <button type="button" id="retryConfigsBtnErr" class="px-3 py-1.5 rounded-xl s-accent-soft border text-[11px] font-bold transition active:scale-95 inline-flex items-center gap-1.5">
              <img src="/static/img/icons/sync.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" width="14" height="14" alt="" />
              <span>${_appTr('تلاش مجدد', 'Retry')}</span>
            </button>
          </div>
        </div>
      `;
      $('retryConfigsBtnErr')?.addEventListener('click', loadAndRenderConfigs);
    }
  };

  openConfigsModalBtn?.addEventListener('click', () => {
    openModal('configsModal');
    syncTelegramBackButton();
    loadAndRenderConfigs();
  });

  closeConfigsModalBtn?.addEventListener('click', () => {
    closeModal('configsModal');
    syncTelegramBackButton();
  });

  configsModal?.addEventListener('click', (e) => {
    if (e.target === configsModal) {
      closeModal('configsModal');
      syncTelegramBackButton();
    }
  });

  copyAllConfigsBtn?.addEventListener('click', () => {
    if (!currentConfigsList || currentConfigsList.length === 0) {
      showToast(_appTr('⚠️ کانفیگی برای کپی یافت نشد.', '⚠️ No configs available to copy.'));
      return;
    }
    const allUris = currentConfigsList.map(c => c.uri).filter(Boolean).join('\n');
    if (allUris) {
      copyToClipboard(
        allUris,
        _appTr(
          `📋 مجموع ${currentConfigsList.length} کانفیگ با موفقیت در کلیپ‌بورد کپی شد.`,
          `📋 All ${currentConfigsList.length} configs copied to clipboard.`
        )
      );
      hapticFeedback('success');
    }
  });
}

// 6. Revoke Modal & Kill All Logic
function setupRevokeAndKill() {
  const openRevokeModalBtn = $('openRevokeModalBtn');
  const revokeSubBtnTop = $('revokeSubBtnTop');
  const cancelRevokeBtn = $('cancelRevokeBtn');
  const confirmRevokeBtn = $('confirmRevokeBtn');
  const subInput = $('subInput');

  function prepareAndOpenRevokeModal() {
    const targetEl = $('revokeTargetAccountName');
    const curAcc = window.currentAccountId;
    const accounts = window.lastUserData?.accounts || [];
    let accObj = accounts.find(a => String(a.id) === String(curAcc) || String(a.uuid) === String(curAcc));
    if (!accObj && accounts.length > 0) accObj = accounts[0];
    if (targetEl) {
      if (accObj) {
        if (_appIsEn()) {
          targetEl.innerText = `Target Account: ${accObj.username || accObj.id}`;
        } else {
          targetEl.innerText = `اکانت هدف: ${accObj.username || accObj.id}`;
        }
        targetEl.classList.remove('hidden');
      } else {
        targetEl.classList.add('hidden');
      }
    }
    openModal('revokeModal');
  }

  openRevokeModalBtn?.addEventListener('click', prepareAndOpenRevokeModal);
  revokeSubBtnTop?.addEventListener('click', prepareAndOpenRevokeModal);
  cancelRevokeBtn?.addEventListener('click', () => closeModal('revokeModal'));

  confirmRevokeBtn?.addEventListener('click', async () => {
    confirmRevokeBtn.disabled = true;
    confirmRevokeBtn.innerText = _appTr('در حال صدور لینک جدید...', 'Issuing new link...');
    try {
      const res = await window.api.revokeSub(window.currentAccountId);
      if (res.ok && res.subscription_url) {
        if (subInput) subInput.value = res.subscription_url;
        closeModal('revokeModal');
        showToast(_appTr('🎉 لینک اشتراک قبلی ابطال و لینک جدید با موفقیت صادر شد.', '🎉 Previous link revoked and a new link has been issued.'));
        syncUserDataWithApi();
      } else {
        showToast(res.error || _appTr('خطا در تغییر لینک اشتراک.', 'Error changing subscription link.'), 'error');
      }
    } catch (err) {
      showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'), 'error');
    } finally {
      confirmRevokeBtn.disabled = false;
      confirmRevokeBtn.innerText = _appTr('✅ بله، لینک جدید صادر کن', '✅ Yes, Issue New Link');
      closeModal('revokeModal');
    }
  });

  $('killAllBtn')?.addEventListener('click', () => {
    openKillAllSessionsModal();
  });
}

// 7. 1-Click Client Importers & Tutorial Guide System
const getSubUrl = () => {
  const url = (window.lastUserData?.active_sub?.subscription_url || $('subInput')?.value || '').trim();
  if (_isUnsetSubPlaceholder(url)) {
    showToast(_appTr('⚠️ اشتراک فعالی برای اتصال یافت نشد.', '⚠️ No active subscription found to connect.'));
    return null;
  }
  return url;
};

const copyAndLaunch = (makeUri, appName) => {
  const url = getSubUrl();
  if (!url) return;

  copyToClipboard(url);

  const targetUri = makeUri(url);
  const redirectUrl = `${window.location.origin}/open-client?scheme=${encodeURIComponent(targetUri)}&name=${encodeURIComponent(appName)}&url=${encodeURIComponent(url)}`;

  try {
    if (window.Telegram?.WebApp?.openLink) {
      window.Telegram.WebApp.openLink(redirectUrl);
    } else {
      window.location.href = targetUri;
    }
  } catch (e) {
    console.debug('Deep link trigger fallback', e);
    try {
      window.openExternalUrl ? window.openExternalUrl(redirectUrl) : window.open(redirectUrl, '_blank', 'noopener,noreferrer');
    } catch (e2) {}
  }

  showToast(_appTr(`🚀 در حال انتقال به ${appName} (لینک در کلیپ‌بورد کپی شد)`, `🚀 Opening ${appName} (subscription link copied)`));
};

function setupClientImporters() {
  $('appImportIncy')?.addEventListener('click', () => {
    copyAndLaunch(u => `incy://import/${u}`, 'Incy');
  });
  $('appImportHapp')?.addEventListener('click', () => {
    copyAndLaunch(u => `happ://add/${u}`, 'Happ');
  });
  $('appImportV2ray')?.addEventListener('click', () => {
    copyAndLaunch(u => `v2rayng://install-sub?url=${encodeURIComponent(u)}`, 'v2rayNG');
  });
  $('appImportHiddify')?.addEventListener('click', () => {
    copyAndLaunch(u => `hiddify://install-sub?url=${encodeURIComponent(u)}`, 'Hiddify');
  });
  $('appImportStreisand')?.addEventListener('click', () => {
    copyAndLaunch(u => `streisand://import/${u}`, 'Streisand');
  });
  $('appImportV2box')?.addEventListener('click', () => {
    copyAndLaunch(u => `v2box://install-sub?url=${encodeURIComponent(u)}&name=${encodeURIComponent(window.lastUserData?.bot_username || 'Subscription')}`, 'V2Box');
  });
}

// 7.1 Client Apps Structure & Tutorial Guide
const CLIENT_APPS_DATA = {
  ios: [
    {
      id: 'shadowrocket',
      name: 'Shadowrocket',
      version: '2.2.62',
      desc: 'محبوب‌ترین و حرفه‌ای‌ترین کلاینت iOS با اتصال آسان و پایداری بالا',
      icon: '🚀',
      badges: ['📺 Apple TV'],
      scheme: (url) => {
        try {
          return `sub://${btoa(unescape(encodeURIComponent(url)))}`;
        } catch(e) {
          return `shadowrocket://add/${encodeURIComponent(url)}`;
        }
      }
    },
    {
      id: 'streisand',
      name: 'Streisand',
      version: '1.9.2',
      desc: 'سریع‌ترین کلاینت iOS با قابلیت اتصال آسان و پشتیبانی کامل',
      icon: '🛡️',
      scheme: (url) => `streisand://import/${encodeURIComponent(url)}`
    },
    {
      id: 'v2box',
      name: 'V2Box',
      version: '2.4.1',
      desc: 'کلاینت باسابقه و پایدار اپ استور با قابلیت تست پینگ خودکار',
      icon: '📦',
      scheme: (url) => `v2box://install-sub?url=${encodeURIComponent(url)}&name=${encodeURIComponent(window.lastUserData?.bot_username || 'Subscription')}`
    },
    {
      id: 'incy',
      name: 'Incy',
      version: '1.0.8',
      desc: 'ظاهر زیبا و کاربری فوق‌العاده راحت با اتصال فوری یک‌کلیکه',
      icon: '⚡',
      badges: ['📺 Apple TV'],
      scheme: (url) => `incy://import/${url}`
    },
    {
      id: 'happ',
      name: 'Happ',
      version: '3.1.2',
      desc: 'پشتیبانی از پروتکل‌های نوین با سرعت و پایداری فوق‌العاده',
      icon: '🚀',
      badges: ['📺 Apple TV'],
      scheme: (url) => `happ://add/${url}`
    },
    {
      id: 'onexray',
      name: 'OneXray',
      version: '1.4.2',
      desc: 'کلاینت پیشرفته هسته Xray در اپل استور با سرعت و پایداری بالا',
      icon: '⚡',
      scheme: (url) => `onexray://install-sub?url=${encodeURIComponent(url)}`
    },
    {
      id: 'hiddify',
      name: 'Hiddify',
      version: '2.5.7',
      desc: 'کلاینت هوشمند چندپروتکله بر پایه هسته قدرتمند sing-box',
      icon: '🚀',
      badges: ['📺 Apple TV'],
      scheme: (url) => `hiddify://install-sub?url=${encodeURIComponent(url)}`
    },
    {
      id: 'karing',
      name: 'Karing',
      version: '1.2.26',
      desc: 'کلاینت قدرتمند و سبک بر پایه هسته sing-box با پشتیبانی کامل از قوانین مسیریابی',
      icon: '🚗',
      badges: ['📺 Apple TV'],
      scheme: (url) => `karing://install-config?url=${encodeURIComponent(url)}`
    },
    {
      id: 'v2raytun',
      name: 'v2RayTun',
      version: '2.4.0',
      desc: 'کلاینت سریع و پایدار iOS مبتنی بر هسته Xray با اتصال یک‌کلیکه',
      icon: '🛡️',
      scheme: (url) => `v2raytun://import/${url}`
    }
  ],
  android: [
    {
      id: 'v2rayng',
      name: 'v2rayNG',
      version: '1.9.15',
      desc: 'استانداردترین و سازگارترین نرم‌افزار برای تمامی گوشی‌های اندروید',
      icon: '🤖',
      scheme: (url) => `v2rayng://install-sub?url=${encodeURIComponent(url)}`
    },
    {
      id: 'pattng',
      name: 'PattNG',
      version: '2.3.15',
      desc: 'نسخه بهینه‌شده اندروید مبتنی بر v2rayNG با امکانات پیشرفته ضد محدودیت و فرگمنت',
      icon: '⚡️',
      scheme: (url) => `v2rayng://install-sub?url=${encodeURIComponent(url)}`
    },
    {
      id: 'happ',
      name: 'Happ',
      version: '3.1.2',
      desc: 'کلاینت جدید و بسیار قدرتمند با طراحی مدرن و سرعت بالا',
      icon: '🚀',
      badges: ['📺 Android TV'],
      scheme: (url) => `happ://add/${url}`
    },
    {
      id: 'hiddify',
      name: 'Hiddify',
      version: '2.5.7',
      desc: 'اتصال هوشمند به کم‌پینگ‌ترین سرور و تفکیک خودکار ترافیک',
      icon: '✨',
      badges: ['📺 Android TV'],
      scheme: (url) => `hiddify://install-sub?url=${encodeURIComponent(url)}`
    },
    {
      id: 'karing',
      name: 'Karing',
      version: '1.2.26',
      desc: 'اپلیکیشن چندپروتکله مبتنی بر sing-box با رابط کاربری ساده و اتصال خودکار',
      icon: '🚗',
      badges: ['📺 Android TV'],
      scheme: (url) => `karing://install-config?url=${encodeURIComponent(url)}`
    },
    {
      id: 'zedsecure',
      name: 'Zedsecure',
      version: '3.1.8',
      desc: 'کلاینت چندموتوره اندروید با پشتیبانی همزمان از Xray، sing-box و تانل‌های امن',
      icon: '🛡️',
      scheme: null
    },
    {
      id: 'incy',
      name: 'Incy',
      version: '1.0.8',
      desc: 'محیط خلوت و مینیمال با اتصال یک‌کلیکه و مصرف کم باتری',
      icon: '⚡',
      badges: ['📺 Android TV'],
      scheme: (url) => `incy://import/${url}`
    },
    {
      id: 'v2raytun',
      name: 'v2RayTun',
      version: '2.4.0',
      desc: 'کلاینت پرسرعت اندروید مبتنی بر هسته Xray با پشتیبانی کامل از پروتکل‌های نوین',
      icon: '🛡️',
      scheme: (url) => `v2raytun://import/${url}`
    },
    {
      id: 'blackwall',
      name: 'Blackwall',
      version: '0.2.5',
      desc: 'کلاینت فوق سبک و بومی Zig با مسیریابی مجزای اپلیکیشن‌ها و عدم نشت IP',
      icon: '🛡️',
      scheme: null
    },
    {
      id: 'flclash',
      name: 'FlClash',
      version: '0.8.72',
      desc: 'کلاینت مدرن اندروید بر پایه کلش متا (Mihomo) و فلاتر با طراحی چشم‌نواز',
      icon: '⚡',
      scheme: (url) => `clash://install-config?url=${encodeURIComponent(url)}&name=${encodeURIComponent(window.lastUserData?.bot_username || 'Subscription')}`
    }
  ],
  windows: [
    {
      id: 'v2rayn',
      name: 'v2rayN',
      version: '7.1.4',
      desc: 'قدرتمندترین کلاینت ویندوز با پشتیبانی کامل از انواع پروتکل‌ها',
      icon: '🪟',
      scheme: null
    },
    {
      id: 'pattn',
      name: 'PattN',
      version: '7.25.6',
      desc: 'نسخه دسکتاپ بهینه‌شده بر پایه Xray و sing-box ویژه عبور از محدودیت‌های شبکه',
      icon: '⚡️',
      scheme: null
    },
    {
      id: 'hiddify',
      name: 'Hiddify',
      version: '2.5.7',
      desc: 'نرم‌افزار مدرن ویندوز با قابلیت فعال‌سازی سرویس TUN و تست پینگ',
      icon: '✨',
      scheme: (url) => `hiddify://install-sub?url=${encodeURIComponent(url)}`
    },
    {
      id: 'happ',
      name: 'Happ',
      version: '3.1.2',
      desc: 'نسخه ویندوز اپلیکیشن Happ با محیط سبک، مدرن و سرعت بالا',
      icon: '🚀',
      scheme: (url) => `happ://add/${url}`
    },
    {
      id: 'karing',
      name: 'Karing',
      version: '1.2.26',
      desc: 'کلاینت ویندوز بر پایه sing-box با پشتیبانی مستقیم از لینک اشتراک و قوانین مسیریابی',
      icon: '🚗',
      scheme: (url) => `karing://install-config?url=${encodeURIComponent(url)}`
    },
    {
      id: 'zedsecure',
      name: 'Zedsecure',
      version: '3.1.8',
      desc: 'کلاینت چندموتوره ویندوز با پشتیبانی از Xray، sing-box و پروتکل‌های متعدد',
      icon: '🛡️',
      scheme: null
    },
    {
      id: 'incy',
      name: 'Incy',
      version: '1.0.8',
      desc: 'کلاینت سبک برای اتصال فوری و بدون دردسر در کامپیوتر و لپ‌تاپ',
      icon: '⚡',
      scheme: null
    },
    {
      id: 'v2raytun',
      name: 'v2RayTun',
      version: '2.4.0',
      desc: 'نسخه دسکتاپ ویندوز کلاینت v2RayTun با اتصال سریع و پایدار',
      icon: '🛡️',
      scheme: (url) => `v2raytun://import/${url}`
    },
    {
      id: 'blackwall',
      name: 'Blackwall',
      version: '0.2.5',
      desc: 'کلاینت سبک دسکتاپ ویندوز با تفکیک ترافیک اپ‌ها و اتصال مستقیم پرسرعت',
      icon: '🛡️',
      scheme: null
    },
    {
      id: 'byp',
      name: 'Byp',
      version: '1.1.0',
      desc: 'کلاینت سبک ویندوز با تفکیک ترافیک پردازه‌ها (Split Tunneling) و پینگ عالی برای بازی‌ها',
      icon: '⚡',
      scheme: null
    },
    {
      id: 'flclash',
      name: 'FlClash',
      version: '0.8.72',
      desc: 'کلاینت چندسکویی فوق‌العاده مدرن و زیبا بر پایه کلش متا (Mihomo) و فلاتر',
      icon: '⚡',
      scheme: (url) => `clash://install-config?url=${encodeURIComponent(url)}&name=${encodeURIComponent(window.lastUserData?.bot_username || 'Subscription')}`
    }
  ],
  macos: [
    {
      id: 'hiddify',
      name: 'Hiddify',
      version: '2.5.7',
      desc: 'نسخه مک کلاینت Hiddify با پشتیبانی از پردازنده‌های Apple Silicon و اینتل',
      icon: '✨',
      scheme: (url) => `hiddify://install-sub?url=${encodeURIComponent(url)}`
    },
    {
      id: 'karing',
      name: 'Karing',
      version: '1.2.26',
      desc: 'نسخه مک کلاینت Karing بر پایه sing-box با اتصال سریع و قوانین هوشمند',
      icon: '🚗',
      scheme: (url) => `karing://install-config?url=${encodeURIComponent(url)}`
    },
    {
      id: 'pattn',
      name: 'PattN',
      version: '7.25.6',
      desc: 'نسخه macOS کلاینت PattN با پشتیبانی کامل از Xray و sing-box',
      icon: '⚡️',
      scheme: null
    },
    {
      id: 'zedsecure',
      name: 'Zedsecure',
      version: '3.1.8',
      desc: 'نسخه macOS کلاینت چندموتوره Zedsecure با مسیریابی خودکار سریع‌ترین سرور',
      icon: '🛡️',
      scheme: null
    },
    {
      id: 'happ',
      name: 'Happ',
      version: '3.1.2',
      desc: 'کلاینت پرسرعت و سبک ویژه macOS با رابط مینیمال و اتصال فوری',
      icon: '🚀',
      scheme: (url) => `happ://add/${url}`
    },
    {
      id: 'incy',
      name: 'Incy',
      version: '1.0.8',
      desc: 'نرم‌افزار زیبا و ساده سازگار با تمامی نسخه‌های مک',
      icon: '⚡',
      scheme: (url) => `incy://import/${url}`
    },
    {
      id: 'v2box',
      name: 'V2Box',
      version: '2.4.1',
      desc: 'نسخه مک اپلیکیشن باسابقه V2Box در اپ‌استور با تست پینگ',
      icon: '📦',
      scheme: (url) => `v2box://install-sub?url=${encodeURIComponent(url)}&name=${encodeURIComponent(window.lastUserData?.bot_username || 'Subscription')}`
    },
    {
      id: 'v2raytun',
      name: 'v2RayTun',
      version: '2.4.0',
      desc: 'نسخه macOS کلاینت v2RayTun مبتنی بر Xray برای اپل سیلیکون و اینتل',
      icon: '🛡️',
      scheme: (url) => `v2raytun://import/${url}`
    },
    {
      id: 'blackwall',
      name: 'Blackwall',
      version: '0.2.5',
      desc: 'کلاینت بومی macOS ویژه اپل سیلیکون بر پایه Zig با سرعت فوق‌العاده',
      icon: '🛡️',
      scheme: null
    },
    {
      id: 'flclash',
      name: 'FlClash',
      version: '0.8.72',
      desc: 'نسخه مک کلاینت مدرن FlClash برای پردازنده‌های Apple Silicon و اینتل',
      icon: '⚡',
      scheme: (url) => `clash://install-config?url=${encodeURIComponent(url)}&name=${encodeURIComponent(window.lastUserData?.bot_username || 'Subscription')}`
    }
  ],
  linux: [
    {
      id: 'hiddify',
      name: 'Hiddify',
      version: '2.5.7',
      desc: 'کلاینت مدرن لینوکس در قالب بسته‌های AppImage و deb با هسته پیشرفته',
      icon: '✨',
      scheme: (url) => `hiddify://install-sub?url=${encodeURIComponent(url)}`
    },
    {
      id: 'karing',
      name: 'Karing',
      version: '1.2.26',
      desc: 'نسخه لینوکس کلاینت Karing در قالب deb و rpm بر پایه هسته sing-box',
      icon: '🚗',
      scheme: (url) => `karing://install-config?url=${encodeURIComponent(url)}`
    },
    {
      id: 'pattn',
      name: 'PattN',
      version: '7.25.6',
      desc: 'کلاینت گرافیکی لینوکس برای مدیریت اشتراک‌ها با هسته‌های Xray و sing-box',
      icon: '⚡️',
      scheme: null
    },
    {
      id: 'zedsecure',
      name: 'Zedsecure',
      version: '3.1.8',
      desc: 'کلاینت چندموتوره لینوکس با پشتیبانی از انواع پروتکل‌ها و هسته‌های تونل',
      icon: '🛡️',
      scheme: null
    },
    {
      id: 'nekoray',
      name: 'NekoRay',
      version: '4.0.1',
      desc: 'کلاینت محبوب و قدرتمند لینوکس با پشتیبانی کامل از sing-box و Xray',
      icon: '🐱',
      scheme: null
    },
    {
      id: 'v2raya',
      name: 'v2rayA',
      version: '2.2.5',
      desc: 'کلاینت تحت وب با سرویس سیستمی و هدایت شفاف ترافیک در لینوکس',
      icon: '🐧',
      scheme: null
    },
    {
      id: 'incy',
      name: 'Incy',
      version: '1.0.8',
      desc: 'کلاینت سبک و مدرن برای توزیع‌های مختلف لینوکس',
      icon: '⚡',
      scheme: (url) => `incy://import/${url}`
    },
    {
      id: 'blackwall',
      name: 'Blackwall',
      version: '0.2.5',
      desc: 'کلاینت بومی لینوکس نوشته‌شده با زبان Zig بدون نیاز به وابستگی‌های سنگین',
      icon: '🛡️',
      scheme: null
    },
    {
      id: 'flclash',
      name: 'FlClash',
      version: '0.8.72',
      desc: 'کلاینت چندسکویی FlClash در قالب بسته‌های AppImage و deb برای انواع توزیع‌های لینوکس',
      icon: '⚡',
      scheme: (url) => `clash://install-config?url=${encodeURIComponent(url)}&name=${encodeURIComponent(window.lastUserData?.bot_username || 'Subscription')}`
    }
  ],
  tv: [
    {
      id: 'karing',
      name: 'Karing',
      version: '1.2.26',
      desc: 'پشتیبانی کامل از tvOS و Android TV با اتصال سریع و پایدار',
      icon: '🚗',
      scheme: (url) => `karing://install-config?url=${encodeURIComponent(url)}`,
      badges: ['📺 Apple TV', '📺 Android TV']
    },
    {
      id: 'hiddify',
      name: 'Hiddify',
      version: '2.5.7',
      desc: 'دارای رابط کاربری اختصاصی تلویزیون (Leanback UI) و سازگار با انواع اندروید تی‌وی',
      icon: '🚀',
      scheme: (url) => `hiddify://install-sub?url=${encodeURIComponent(url)}`,
      badges: ['📺 Android TV']
    },
    {
      id: 'shadowrocket',
      name: 'Shadowrocket',
      version: '2.2.62',
      desc: 'کلاینت پیشرفته و بسیار قدرتمند tvOS برای اپل تی‌وی با مسیریابی هوشمند',
      icon: '🚀',
      scheme: (url) => `sub://${btoa(url)}`,
      badges: ['📺 Apple TV']
    },
    {
      id: 'happ',
      name: 'Happ',
      version: '3.1.2',
      desc: 'کلاینت پرسرعت و مدرن با پشتیبانی از تلویزیون‌های هوشمند و اپل تی‌وی',
      icon: '🚀',
      scheme: (url) => `happ://add/${url}`,
      badges: ['📺 Apple TV', '📺 Android TV']
    },
    {
      id: 'incy',
      name: 'Incy',
      version: '1.0.8',
      desc: 'رابط کاربری خلوت با اتصال یک‌کلیکه و سازگار با اندروید تی‌وی',
      icon: '⚡',
      scheme: (url) => `incy://import/${url}`,
      badges: ['📺 Android TV']
    }
  ]
};
// Backward compatibility mirror
CLIENT_APPS_DATA.desktop = CLIENT_APPS_DATA.windows;

function detectUserOS() {
  const ua = navigator.userAgent || '';
  if (/iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)) {
    return 'ios';
  }
  if (/Android/i.test(ua)) {
    return 'android';
  }
  if (/Macintosh|MacIntel|MacPPC|Mac68K/i.test(ua)) {
    return 'macos';
  }
  if (/Linux/i.test(ua)) {
    return 'linux';
  }
  return 'windows';
}

let currentTutorialOS = 'ios';

const DL_ICON_PLAYSTORE = '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24"><path fill="#4285F4" d="M3.61 1.814L13.793 12 3.61 22.186a1.75 1.75 0 01-.61-1.34V3.154c0-.517.225-.996.61-1.34z"/><path fill="#34A853" d="M17.224 8.568L13.793 12 3.61 1.814c.36-.306.883-.39 1.384-.105l12.23 6.859z"/><path fill="#EA4335" d="M13.793 12l3.431 3.432-12.23 6.859c-.501.285-1.024.201-1.384-.105L13.793 12z"/><path fill="#FBBC04" d="M21.02 10.695l-3.796-2.127L13.793 12l3.431 3.432 3.796-2.127c.845-.474.845-2.136 0-2.61z"/></svg>';
const DL_ICON_APPSTORE = '<svg class="w-3.5 h-3.5 fill-current shrink-0" viewBox="0 0 24 24"><path d="M18.71 19.5c-.83 1.24-1.71 2.45-3.05 2.47-1.34.03-1.77-.79-3.29-.79-1.53 0-2 .77-3.27.82-1.31.05-2.3-1.32-3.14-2.53C4.25 17 2.94 12.45 4.7 9.39c.87-1.52 2.43-2.48 4.12-2.51 1.28-.02 2.5.87 3.29.87.78 0 2.26-1.07 3.81-.91.65.03 2.47.26 3.64 1.98-.09.06-2.17 1.28-2.15 3.81.03 3.02 2.65 4.03 2.68 4.04-.03.07-.42 1.44-1.38 2.83M13 3.5c.73-.83 1.94-1.46 2.94-1.5.13 1.17-.34 2.35-1.04 3.19-.69.85-1.83 1.51-2.95 1.42-.15-1.15.41-2.35 1.05-3.11z"/></svg>';
const DL_ICON_DIRECT = '<svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" stroke-width="2.2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 16v2a2 2 0 002 2h12a2 2 0 002-2v-2M7 10l5 5 5-5M12 15V3"/></svg>';
const DL_ICON_PORTABLE = '<svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4"/></svg>';
const DL_ICON_GITHUB = '<svg class="w-3.5 h-3.5 fill-current shrink-0" viewBox="0 0 24 24"><path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/></svg>';

function getDownloadButtonInfo(url, defaultLabel, defaultIcon = DL_ICON_DIRECT) {
  const fallbackLbl = defaultLabel || _appTr('دانلود مستقیم', 'Direct Download');
  if (!url) return { label: fallbackLbl, icon: defaultIcon };
  const lower = url.toLowerCase();
  const cleanPath = lower.split(/[?#]/)[0];
  if (lower.includes('play.google.com') || lower.includes('market://') || lower.includes('google.com/store')) {
    return { label: _appTr('گوگل‌پلی', 'Google Play'), icon: DL_ICON_PLAYSTORE };
  }
  if (lower.includes('apps.apple.com') || lower.includes('itunes.apple.com')) {
    return { label: _appTr('اپ‌استور', 'App Store'), icon: DL_ICON_APPSTORE };
  }
  if (
    lower.includes('/releases/download/') ||
    /\.(apk|exe|msi|dmg|pkg|appimage|deb|rpm|zip|7z|tar\.gz|tar\.xz)$/.test(cleanPath)
  ) {
    return { label: _appTr('دانلود مستقیم', 'Direct Download'), icon: DL_ICON_DIRECT };
  }
  if (lower.includes('github.com')) {
    return { label: _appTr('گیت‌هاب', 'GitHub'), icon: DL_ICON_GITHUB };
  }
  return { label: fallbackLbl, icon: defaultIcon };
}

const DEFAULT_TV_DNS_LIST = [
  // 1. Anti-Sanction / Gaming DNS (Iran)
  { name: 'Electro', primary: '78.157.42.101', secondary: '78.157.42.100', doh: 'https://elc.elcdn.ir/dns-query', dot: 'elc.elcdn.ir' },
  { name: 'Shecan', primary: '178.22.122.100', secondary: '185.51.200.2', doh: 'https://free.shecan.ir/dns-query', dot: 'free.shecan.ir' },
  { name: 'Radar Plus', primary: '10.202.10.10', secondary: '10.202.10.11', doh: 'https://dns.radar.game/dns-query', dot: 'dns.radar.game' },
  { name: 'Begzar', primary: '185.55.226.26', secondary: '185.55.225.25', doh: 'https://dns.begzar.ir/dns-query', dot: '' },
  { name: 'Shelter', primary: '87.107.206.15', secondary: '87.107.206.16', doh: '', dot: '' },
  { name: 'XoDNS', primary: '85.208.255.71', secondary: '85.208.255.182', doh: '', dot: '' },
  { name: 'TIC DNS', primary: '217.218.127.127', secondary: '217.218.155.155', doh: '', dot: '' },

  // 2. Cloudflare
  { name: 'Cloudflare', primary: '1.1.1.1', secondary: '1.0.0.1', doh: 'https://1.1.1.1/dns-query', dot: 'one.one.one.one' },
  { name: 'Cloudflare Security', primary: '1.1.1.2', secondary: '1.0.0.2', doh: 'https://security.cloudflare-dns.com/dns-query', dot: '' },
  { name: 'Cloudflare (Family)', primary: '1.1.1.3', secondary: '1.0.0.3', doh: 'https://family.cloudflare-dns.com/dns-query', dot: 'family.cloudflare-dns.com' },
  { name: 'Cloudflare (IPv6)', primary: '2606:4700:4700::1111', secondary: '2606:4700:4700::1001', doh: '', dot: '' },
  { name: 'Cloudflare (Family IPv6)', primary: '2606:4700:4700::1113', secondary: '2606:4700:4700::1003', doh: '', dot: '' },

  // 3. Google
  { name: 'Google', primary: '8.8.8.8', secondary: '8.8.4.4', doh: 'https://dns.google/dns-query', dot: 'dns.google' },
  { name: 'Google (IPv6)', primary: '2001:4860:4860::8888', secondary: '2001:4860:4860::8844', doh: '', dot: '' },

  // 4. Quad9
  { name: 'Quad9', primary: '9.9.9.9', secondary: '149.112.112.112', doh: 'https://9.9.9.9/dns-query', dot: 'dns.quad9.net' },
  { name: 'Quad9 (Uncensored)', primary: '9.9.9.10', secondary: '149.112.112.10', doh: 'https://dns10.quad9.net/dns-query', dot: 'dns10.quad9.net' },
  { name: 'Quad9 (IPv6)', primary: '2620:fe::fe', secondary: '2620:fe::9', doh: '', dot: '' },

  // 5. AdGuard
  { name: 'AdGuard', primary: '94.140.14.14', secondary: '94.140.15.15', doh: 'https://dns.adguard-dns.com/dns-query', dot: 'dns.adguard-dns.com' },
  { name: 'AdGuard (Family)', primary: '94.140.14.15', secondary: '94.140.15.16', doh: 'https://family.adguard-dns.com/dns-query', dot: 'family.adguard-dns.com' },
  { name: 'AdGuard (IPv6)', primary: '2a10:50c0::ad1:ff', secondary: '2a10:50c0::ad2:ff', doh: '', dot: '' },
  { name: 'AdGuard (Family IPv6)', primary: '2a10:50c0::bad1:ff', secondary: '2a10:50c0::bad2:ff', doh: '', dot: '' },

  // 6. CleanBrowsing
  { name: 'CleanBrowsing (Family)', primary: '185.228.168.168', secondary: '185.228.169.168', doh: 'https://doh.cleanbrowsing.org/doh/family-filter/', dot: 'family-filter-dns.cleanbrowsing.org' },

  // 7. OpenDNS
  { name: 'OpenDNS', primary: '208.67.222.222', secondary: '208.67.220.220', doh: 'https://doh.opendns.com/dns-query', dot: 'dns.opendns.com' },
  { name: 'OpenDNS (Family)', primary: '208.67.222.123', secondary: '208.67.220.123', doh: 'https://doh.familyshield.opendns.com/dns-query', dot: 'dns.opendns.com' },
  { name: 'OpenDNS (IPv6)', primary: '2620:119:35::35', secondary: '2620:119:53::53', doh: '', dot: '' },

  // 8. Yandex
  { name: 'Yandex', primary: '77.88.8.8', secondary: '77.88.8.1', doh: 'https://common.dot.dns.yandex.net/dns-query', dot: 'common.dot.dns.yandex.net' },
  { name: 'Yandex (IPv6)', primary: '2a02:6b8::feed:0ff', secondary: '2a02:6b8:0:1::feed:0ff', doh: '', dot: '' }
];

const PREREQUISITES_DATA = [
  {
    titleFa: 'بسته‌های ضروری و پایه‌ای سیستم',
    titleEn: 'Visual C++',
    items: [
      {
        id: 'vcredist_all',
        name: 'Visual C++ All-in-One Package',
        version: '2026-10-14',
        arch: 'x86 / x64',
        desc: 'مجموعه جامع تمامی ران‌تایم‌های ویژوال سی‌پلاس‌پلاس (2005 تا 2026) جهت اجرای بدون خطای تمامی کلاینت‌ها و رفع ارورهای DLL',
        descEn: 'Complete bundle of Microsoft Visual C++ runtimes (2005–2026) to fix DLL errors and run desktop VPN clients smoothly.',
        url: 'https://dl2.soft98.ir/soft/m/Microsoft.Visual.C.All.Package.2026-10-14.rar'
      }
    ]
  },
  {
    titleFa: 'مایکروسافت دات‌نت',
    titleEn: '.NET Desktop Runtime',
    items: [
      {
        id: 'dotnet10',
        name: '.NET Desktop Runtime 10',
        version: '10.0.14',
        arch: 'x64',
        desc: 'جدیدترین نسخه ران‌تایم دسکتاپ دات‌نت 10 مایکروسافت ویژه کلاینت‌ها و هسته‌های نسل جدید',
        descEn: 'Latest Microsoft .NET 10 Desktop Runtime required for next-generation clients and cores.',
        url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.10.0.14.x64.rar'
      },
      {
        id: 'dotnet9',
        name: '.NET Desktop Runtime 9',
        version: '9.0.22',
        arch: 'x64',
        desc: 'نسخه مدرن ران‌تایم دسکتاپ دات‌نت 9 مایکروسافت جهت پایداری ابزارهای شبکه',
        descEn: 'Microsoft .NET 9 Desktop Runtime for modern Windows networking tools and stability.',
        url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.9.0.22.x64.rar'
      },
      {
        id: 'dotnet8',
        name: '.NET Desktop Runtime 8',
        version: '8.0.33',
        arch: 'x64',
        desc: 'حیاتی‌ترین پیش‌نیاز موردنیاز برای v2rayN نسخه 7، کلاینت‌های sing-box و هسته‌های اصلی ویندوز',
        descEn: 'Essential prerequisite for v2rayN v7+, sing-box clients, and core Windows builds.',
        url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.8.0.33.x64.rar'
      },
      {
        id: 'dotnet6',
        name: '.NET Desktop Runtime 6',
        version: '6.0.10',
        arch: 'x64',
        desc: 'ران‌تایم پایدار (LTS) مایکروسافت جهت اجرای بدون خطای نرم‌افزارهای شبکه و کلاینت‌های دسکتاپ ویندوز',
        descEn: 'Stable Microsoft .NET 6 LTS Desktop Runtime for Windows desktop VPN apps.',
        url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.6.0.10.rar'
      },
      {
        id: 'dotnet5',
        name: '.NET Desktop Runtime 5',
        version: '5.0.11',
        arch: 'x64',
        desc: 'نسخه ران‌تایم دات‌نت 5 دسکتاپ برای ابزارها و کلاینت‌های کلاسیک',
        descEn: '.NET 5 Desktop Runtime for legacy tools and classic Windows clients.',
        url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.5.0.11.rar?1777793025'
      }
    ]
  },
  {
    titleFa: 'رابط کاربری و موتور وب',
    titleEn: 'Web & UI Runtimes',
    items: [
      {
        id: 'webview2',
        name: 'Microsoft Edge WebView2 Evergreen',
        version: 'Evergreen',
        arch: 'x86 / x64',
        desc: 'پیش‌نیاز حیاتی باز شدن رابط گرافیکی کلاینت‌های مدرن ویندوز (مانند Hiddify، Karing و FlClash)',
        descEn: 'Required UI runtime for rendering modern Windows client interfaces like Hiddify, Karing, and FlClash.',
        url: 'https://go.microsoft.com/fwlink/p/?LinkId=2124703'
      },
      {
        id: 'directx',
        name: 'DirectX End-User Runtimes',
        version: 'June 2010',
        arch: 'All Windows',
        desc: 'بسته‌های گرافیکی و سیستمی DirectX جهت رفع کامل ارورهای راه‌اندازی در انواع ویندوز',
        descEn: 'DirectX End-User runtime libraries to resolve graphics and startup errors on Windows.',
        url: 'https://download.microsoft.com/download/1/7/1/1718CCC4-6316-4480-95AA-914D0E342C3D/directx_Jun2010_redist.exe'
      }
    ]
  }
];

const DEFAULT_DNS_CHANGER_TOOLS = [
  {
    id: 'dnsjumper',
    name: 'DNS Jumper',
    version: '2.3',
    platform: 'ویندوز (پرتابل)',
    platformEn: 'Windows (Portable)',
    desc: 'محبوب‌ترین و سبک‌ترین ابزار تغییر سریع DNS در ویندوز بدون نیاز به نصب و کاملاً رایگان',
    descEn: 'Lightweight, portable free Windows utility to benchmark and switch DNS servers in one click.',
    icon: 'desktop',
    url: 'https://www.sordum.org/files/download/dns-jumper/dnsjumper.zip'
  },
  {
    id: 'yogadns',
    name: 'YogaDNS',
    version: '1.43',
    platform: 'ویندوز (DoH/DoT)',
    platformEn: 'Windows (DoH/DoT)',
    desc: 'کلاینت پیشرفته DNS برای ویندوز با پشتیبانی از پروتکل‌های امن DoH، DoT و قوانین ترافیک',
    descEn: 'Advanced Windows DNS client supporting encrypted DoH/DoT resolvers and custom routing rules.',
    icon: 'desktop',
    url: 'https://yogadns.com/download/'
  },
  {
    id: 'intra',
    name: 'Intra',
    version: 'Google Jigsaw',
    platform: 'اندروید',
    platformEn: 'Android',
    desc: 'برنامه رسمی شرکت گوگل/Jigsaw جهت اتصال مستقیم به DNSهای رمزنگاری‌شده (DNS over HTTPS)',
    descEn: 'Official Google/Jigsaw app for Android that encrypts DNS queries using DNS-over-HTTPS.',
    icon: 'phone',
    url: 'https://play.google.com/store/apps/details?id=app.intra'
  },
  {
    id: 'dnschanger',
    name: 'DNS Changer (Lilly)',
    version: 'Android',
    platform: 'اندروید (بدون روت)',
    platformEn: 'Android (No Root)',
    desc: 'نرم‌افزار سبک و بسیار محبوب تغییر و تنظیم انواع سرورهای DNS در اندروید بدون نیاز به روت',
    descEn: 'Popular, lightweight Android app for switching Wi-Fi and mobile data DNS without root.',
    icon: 'phone',
    url: 'https://play.google.com/store/apps/details?id=com.frostnerd.dnschanger'
  }
];

const TV_COMPATIBLE_APPS = {
  karing: { ios: ['📺 Apple TV'], android: ['📺 Android TV'], tv: ['📺 Apple TV', '📺 Android TV'] },
  hiddify: { ios: ['📺 Apple TV'], android: ['📺 Android TV'], tv: ['📺 Android TV'] },
  shadowrocket: { ios: ['📺 Apple TV'], tv: ['📺 Apple TV'] },
  happ: { ios: ['📺 Apple TV'], android: ['📺 Android TV'], tv: ['📺 Apple TV', '📺 Android TV'] },
  incy: { ios: ['📺 Apple TV'], android: ['📺 Android TV'], tv: ['📺 Android TV'] }
};

let _currentDnsCategory = 'all';
window.setDnsCategory = function(cat) {
  _currentDnsCategory = cat || 'all';
  if (typeof renderTutorialApps === 'function') {
    renderTutorialApps('dns');
  }
  if (typeof hapticFeedback === 'function') {
    hapticFeedback('selection');
  }
};

function renderTutorialApps(osKey) {
  currentTutorialOS = osKey || 'ios';
  const listContainer = $('tutorialAppsList');
  if (!listContainer) return;

  document.querySelectorAll('.tutorial-os-tab').forEach(tab => {
    const isTarget = tab.getAttribute('data-os') === currentTutorialOS;
    if (isTarget) {
      tab.classList.add('bg-cyan-600', 'text-white', 'shadow', 'font-bold');
      tab.classList.remove('t-muted', 'text-slate-400', 'font-medium');
    } else {
      tab.classList.remove('bg-cyan-600', 'text-white', 'shadow', 'font-bold');
      tab.classList.add('t-muted', 'font-medium');
    }
  });

  let overrides = {};
  if (window.lastUserData?.client_apps_override) {
    try {
      overrides = typeof window.lastUserData.client_apps_override === 'string'
        ? JSON.parse(window.lastUserData.client_apps_override)
        : window.lastUserData.client_apps_override;
    } catch (e) {}
  }

  // Dedicated Prerequisites Tab Rendering
  if (currentTutorialOS === 'prerequisites') {
    const isEn = _appIsEn();
    listContainer.innerHTML = PREREQUISITES_DATA.map(group => `
      <div class="space-y-2">
        <div class="flex items-center gap-1.5 px-1 pt-1">
          <span class="w-1.5 h-3.5 rounded-full bg-cyan-500 shrink-0"></span>
          <b class="text-xs t-main font-bold">
            ${isEn
              ? `<span>${escapeHtml(group.titleEn)}</span>`
              : `<span>${escapeHtml(group.titleFa)}</span> <span dir="ltr" class="inline-block text-[11px] t-muted font-sans font-medium">(${escapeHtml(group.titleEn)})</span>`}
          </b>
        </div>
        <div class="space-y-2">
          ${group.items.map(item => {
            const itemCfg = overrides?.prerequisites?.[item.id];
            const itemUrl = itemCfg?.download_url?.trim() || item.url;
            const itemVer = itemCfg?.version?.trim() || item.version;
            const itemDesc = isEn ? (item.descEn || item.desc) : item.desc;
            return `
            <div class="tutorial-app-card rounded-2xl p-2.5 card-inset border border-card-border space-y-2 transition" dir="ltr">
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-2.5 min-w-0">
                  <div class="w-9 h-9 rounded-xl card-inset p-1.5 flex items-center justify-center flex-shrink-0 shadow-inner">
                    <img src="/static/img/icons/package.svg?v=fl2" class="ui-icon-img w-5 h-5 text-cyan-700 dark:text-cyan-400" width="20" height="20" alt="" />
                  </div>
                  <div class="min-w-0 flex-1 text-left">
                    <div class="flex items-center gap-1.5 flex-wrap">
                      <b class="text-xs t-main font-bold font-sans truncate" dir="ltr">${escapeHtml(item.name)}</b>
                      <span class="text-[10px] px-1.5 py-0.5 rounded-md s-accent-soft border border-cyan-500/30 text-cyan-700 dark:text-cyan-300 font-mono font-bold">${escapeHtml(itemVer)}</span>
                      <span class="text-[9px] px-1.5 py-0.5 rounded-md card-inset border border-card-border t-muted font-sans font-bold">${escapeHtml(item.arch)}</span>
                    </div>
                  </div>
                </div>
                <button type="button" class="btn-download-prereq shrink-0 w-8 h-8 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white transition flex items-center justify-center active:scale-95 shadow-sm" data-url="${escapeHtml(itemUrl)}" title="${_appTr('دانلود', 'Download')}">
                  <img src="/static/img/icons/download.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 brightness-0 invert" width="16" height="16" alt="${_appTr('دانلود', 'Download')}" />
                </button>
              </div>
              <p class="text-[11px] t-muted leading-relaxed ${isEn ? 'text-left' : 'text-right'} font-medium" dir="${isEn ? 'ltr' : 'rtl'}">${escapeHtml(itemDesc)}</p>
            </div>
            `;
          }).join('')}
        </div>
      </div>
    `).join('');

    listContainer.querySelectorAll('.btn-download-prereq').forEach(btn => {
      btn.addEventListener('click', () => {
        const url = btn.getAttribute('data-url');
        if (!url) return;
        try {
          if (window.Telegram?.WebApp?.openLink) {
            window.Telegram.WebApp.openLink(url);
          } else {
            window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
          }
        } catch (e) {
          window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
        }
        hapticFeedback('impact');
      });
    });
    return;
  }

  // Dedicated DNS Tab Rendering (Clean, LTR, High Contrast in Light Theme, Icon-only copy, Categorized tabs & badges)
  if (currentTutorialOS === 'dns') {
    let tvDnsList = (Array.isArray(overrides?.tv_dns_list) && overrides.tv_dns_list.length > 0)
      ? overrides.tv_dns_list.map(x => ({ ...x }))
      : DEFAULT_TV_DNS_LIST.map(x => ({ ...x }));

    // Auto-enrich existing list with defaults (fill missing doh/dot and missing presets like Quad9)
    const defMap = new Map();
    DEFAULT_TV_DNS_LIST.forEach(d => {
      defMap.set(String(d.name || '').toLowerCase(), d);
      if (d.primary) defMap.set(String(d.primary).toLowerCase(), d);
    });

    tvDnsList.forEach(item => {
      const match = defMap.get(String(item.name || '').toLowerCase()) || defMap.get(String(item.primary || '').toLowerCase());
      if (match) {
        if (!item.doh && match.doh) item.doh = match.doh;
        if (!item.dot && match.dot) item.dot = match.dot;
        if (!item.secondary && match.secondary) item.secondary = match.secondary;
      }
    });

    const existingNames = new Set(tvDnsList.map(x => String(x.name || '').trim().toLowerCase()));
    DEFAULT_TV_DNS_LIST.forEach(defDns => {
      const defKey = String(defDns.name || '').trim().toLowerCase();
      if (!existingNames.has(defKey)) {
        tvDnsList.push({ ...defDns });
        existingNames.add(defKey);
      }
    });

    const IRAN_DNS_NAMES = ['electro', 'shecan', 'radar plus', 'begzar', 'shelter', 'xodns', 'tic dns'];
    const GLOBAL_DNS_NAMES = ['cloudflare', 'google', 'quad9', 'adguard', 'opendns', 'yandex', 'cleanbrowsing'];

    const categorizedList = tvDnsList.map((dns, idx) => {
      const lowerName = String(dns.name || '').toLowerCase();
      const hasDoh = !!(dns.doh && dns.doh.trim());
      const hasDot = !!(dns.dot && dns.dot.trim());
      const isSecure = hasDoh || hasDot || lowerName.includes('doh') || lowerName.includes('dot') || String(dns.primary || '').startsWith('https://') || String(dns.secondary || '').startsWith('https://') || String(dns.primary || '').startsWith('tls://') || String(dns.secondary || '').startsWith('tls://') || String(dns.primary || '').includes('dns.');
      const isIran = IRAN_DNS_NAMES.some(k => lowerName.startsWith(k));
      const isGlobal = GLOBAL_DNS_NAMES.some(k => lowerName.startsWith(k));
      const isFamily = lowerName.includes('family') || lowerName.includes('familyshield');
      return {
        ...dns,
        originalIdx: idx,
        isSecure,
        isIran,
        isGlobal,
        isFamily
      };
    });

    const totalCount = categorizedList.length;
    const iranCount = categorizedList.filter(d => d.isIran).length;
    const globalCount = categorizedList.filter(d => d.isGlobal).length;
    const secureCount = categorizedList.filter(d => d.isSecure).length;
    const familyCount = categorizedList.filter(d => d.isFamily).length;

    const filteredDnsList = categorizedList.filter(d => {
      if (_currentDnsCategory === 'antisanction') return d.isIran;
      if (_currentDnsCategory === 'global') return d.isGlobal;
      if (_currentDnsCategory === 'secure') return d.isSecure;
      if (_currentDnsCategory === 'family') return d.isFamily;
      return true;
    });

    const dnsCardsHtml = filteredDnsList.map((dns, idx) => {
      const cleanName = (dns.name || `DNS ${idx + 1}`).replace(/[\u0600-\u06FF]/g, '').trim() || (dns.name || `DNS ${idx + 1}`);
      const isUrlOrLong = (dns.primary && dns.primary.length > 18) || (dns.secondary && dns.secondary.length > 18);
      const gridClass = isUrlOrLong
        ? (dns.secondary ? 'grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-xs' : 'grid grid-cols-1 gap-1.5 text-xs')
        : 'grid grid-cols-2 gap-2 text-xs';

      let badgeHtml = '';
      let displayName = cleanName;
      if (cleanName.includes('(DoH)')) {
        displayName = cleanName.replace('(DoH)', '').trim();
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">DoH</span>';
      } else if (cleanName.includes('(DoT)')) {
        displayName = cleanName.replace('(DoT)', '').trim();
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30">DoT</span>';
      } else if (cleanName.includes('(Family IPv6)')) {
        displayName = cleanName.replace('(Family IPv6)', '').trim();
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30">Family IPv6</span>';
      } else if (cleanName.includes('(IPv6)')) {
        displayName = cleanName.replace('(IPv6)', '').trim();
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-purple-500/15 text-purple-700 dark:text-purple-300 border border-purple-500/30">IPv6</span>';
      } else if (cleanName.includes('(Uncensored)')) {
        displayName = cleanName.replace('(Uncensored)', '').trim();
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">NoFilter</span>';
      } else if (cleanName.includes('(Security)')) {
        displayName = cleanName.replace('(Security)', '').trim();
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30">Security</span>';
      } else if (cleanName.includes('(Family)')) {
        displayName = cleanName.replace('(Family)', '').trim();
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30">Family</span>';
      } else if (dns.doh && dns.dot) {
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">DoH+DoT</span>';
      } else if (dns.doh) {
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">DoH</span>';
      } else if (dns.dot) {
        badgeHtml = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30">DoT</span>';
      }

      const hasPrimary = !!(dns.primary && dns.primary.trim());
      const hasSecondary = !!(dns.secondary && dns.secondary.trim());
      const hasDoh = !!(dns.doh && dns.doh.trim());
      const hasDot = !!(dns.dot && dns.dot.trim());

      return `
        <div class="tutorial-app-card rounded-2xl p-3 card-inset border border-card-border space-y-2.5 transition" dir="ltr">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2.5 min-w-0">
              <div class="w-8 h-8 rounded-xl card-inset p-1 flex items-center justify-center flex-shrink-0 shadow-inner">
                <img src="/static/img/icons/globe.svg?v=fl2" class="ui-icon-img w-4 h-4 text-cyan-600 dark:text-cyan-400" width="16" height="16" alt="" />
              </div>
              <div class="flex items-center gap-1.5 min-w-0">
                <b class="text-xs t-main font-bold truncate font-sans">${escapeHtml(displayName)}</b>
                ${badgeHtml}
              </div>
            </div>
            ${hasPrimary ? `
            <button type="button" class="btn-copy-dns-pair p-2 rounded-xl card-inset border border-card-border hover:border-cyan-500/40 text-cyan-700 dark:text-cyan-300 transition active:scale-95 shadow-sm" data-primary="${escapeHtml(dns.primary || '')}" data-secondary="${escapeHtml(dns.secondary || '')}" title="${_appTr('کپی هر دو DNS', 'Copy Both DNS')}">
              <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="Copy Both" />
            </button>
            ` : ''}
          </div>
          ${hasPrimary ? `
          <div class="${gridClass}" dir="ltr">
            <button type="button" class="btn-copy-dns py-2 px-2.5 rounded-xl card-inset border border-card-border flex items-center justify-center font-bold text-cyan-800 dark:text-cyan-300 hover:border-cyan-500/50 bg-slate-100/70 dark:bg-slate-900/40 transition active:scale-95 shadow-inner truncate text-[11px] sm:text-xs" data-ip="${escapeHtml(dns.primary || '')}" title="${escapeHtml(dns.primary || '')}">
              ${escapeHtml(dns.primary || '-')}
            </button>
            ${hasSecondary ? `
            <button type="button" class="btn-copy-dns py-2 px-2.5 rounded-xl card-inset border border-card-border flex items-center justify-center font-bold text-cyan-800 dark:text-cyan-300 hover:border-cyan-500/50 bg-slate-100/70 dark:bg-slate-900/40 transition active:scale-95 shadow-inner truncate text-[11px] sm:text-xs" data-ip="${escapeHtml(dns.secondary || '')}" title="${escapeHtml(dns.secondary || '')}">
              ${escapeHtml(dns.secondary || '-')}
            </button>
            ` : ''}
          </div>
          ` : ''}
          ${hasDoh ? `
          <div class="flex items-center gap-1.5" dir="ltr">
            <span class="text-[9px] px-1.5 py-1 rounded-lg font-mono font-bold bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30 shrink-0">DoH</span>
            <button type="button" class="btn-copy-dns flex-1 py-1.5 px-2 rounded-xl card-inset border border-card-border flex items-center justify-between font-mono font-bold text-cyan-800 dark:text-cyan-300 hover:border-cyan-500/50 bg-slate-100/70 dark:bg-slate-900/40 transition active:scale-95 text-[11px] truncate" data-ip="${escapeHtml(dns.doh)}" title="${escapeHtml(dns.doh)}">
              <span class="truncate">${escapeHtml(dns.doh)}</span>
              <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 opacity-70 ml-1" alt="" />
            </button>
          </div>
          ` : ''}
          ${hasDot ? `
          <div class="flex items-center gap-1.5" dir="ltr">
            <span class="text-[9px] px-1.5 py-1 rounded-lg font-mono font-bold bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30 shrink-0">DoT</span>
            <button type="button" class="btn-copy-dns flex-1 py-1.5 px-2 rounded-xl card-inset border border-card-border flex items-center justify-between font-mono font-bold text-indigo-800 dark:text-indigo-300 hover:border-indigo-500/50 bg-slate-100/70 dark:bg-slate-900/40 transition active:scale-95 text-[11px] truncate" data-ip="${escapeHtml(dns.dot)}" title="${escapeHtml(dns.dot)}">
              <span class="truncate">${escapeHtml(dns.dot)}</span>
              <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 opacity-70 ml-1" alt="" />
            </button>
          </div>
          ` : ''}
        </div>
      `;
    }).join('');

    const isEn = _appIsEn();
    const dnsFilterTabsHtml = `
      <div class="flex items-center gap-1.5 overflow-x-auto pb-1 custom-scroll" dir="${isEn ? 'ltr' : 'rtl'}">
        <button type="button" data-act="setDnsCategory" data-arg="all" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap ${_currentDnsCategory === 'all' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">${_appTr('همه', 'All')} (${totalCount})</button>
        <button type="button" data-act="setDnsCategory" data-arg="antisanction" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap ${_currentDnsCategory === 'antisanction' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">${_appTr('ضدتحریم', 'Anti-Sanction')} 🇮🇷 (${iranCount})</button>
        <button type="button" data-act="setDnsCategory" data-arg="global" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap ${_currentDnsCategory === 'global' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">${_appTr('بین‌المللی', 'Global')} 🌐 (${globalCount})</button>
        <button type="button" data-act="setDnsCategory" data-arg="family" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap ${_currentDnsCategory === 'family' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">${_appTr('خانواده', 'Family')} 👨‍👩‍👧 (${familyCount})</button>
        <button type="button" data-act="setDnsCategory" data-arg="secure" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap ${_currentDnsCategory === 'secure' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">DoH / DoT 🔒 (${secureCount})</button>
      </div>
    `;

    const dnsToolsHtml = DEFAULT_DNS_CHANGER_TOOLS.map(tool => {
      const toolCfg = overrides?.dns_tools?.[tool.id];
      const toolUrl = toolCfg?.download_url?.trim() || tool.url;
      const toolVer = toolCfg?.version?.trim() || tool.version;
      const toolPlat = isEn ? (tool.platformEn || tool.platform) : tool.platform;
      const toolDesc = isEn ? (tool.descEn || tool.desc) : tool.desc;
      return `
      <div class="tutorial-app-card rounded-2xl p-2.5 card-inset border border-card-border space-y-2 transition" dir="ltr">
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2.5 min-w-0">
            <div class="w-9 h-9 rounded-xl card-inset p-1.5 flex items-center justify-center flex-shrink-0 shadow-inner">
              <img src="/static/img/icons/${tool.icon}.svg?v=fl2" class="ui-icon-img w-5 h-5 text-cyan-700 dark:text-cyan-400" width="20" height="20" alt="" />
            </div>
            <div class="min-w-0 flex-1 text-left">
              <div class="flex items-center gap-1.5 flex-wrap">
                <b class="text-xs t-main font-bold font-sans truncate" dir="ltr">${escapeHtml(tool.name)}</b>
                <span class="text-[10px] px-1.5 py-0.5 rounded-md s-accent-soft border border-cyan-500/30 text-cyan-700 dark:text-cyan-300 font-mono font-bold">${escapeHtml(toolVer)}</span>
                <span class="text-[9px] px-1.5 py-0.5 rounded-md card-inset border border-card-border t-muted font-sans font-bold" dir="${isEn ? 'ltr' : 'rtl'}">${escapeHtml(toolPlat)}</span>
              </div>
            </div>
          </div>
          <button type="button" class="btn-download-dnstool shrink-0 w-8 h-8 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white transition flex items-center justify-center active:scale-95 shadow-sm" data-url="${escapeHtml(toolUrl)}" title="${_appTr('دریافت نرم‌افزار', 'Download Tool')}">
            <img src="/static/img/icons/download.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 brightness-0 invert" width="16" height="16" alt="${_appTr('دانلود', 'Download')}" />
          </button>
        </div>
        <p class="text-[11px] t-muted leading-relaxed ${isEn ? 'text-left' : 'text-right'} font-medium" dir="${isEn ? 'ltr' : 'rtl'}">${escapeHtml(toolDesc)}</p>
      </div>
    `;
    }).join('');

    listContainer.innerHTML = `
      <div class="space-y-2.5">
        <div class="flex items-center justify-between px-1 pt-1">
          <div class="flex items-center gap-1.5">
            <span class="w-1.5 h-3.5 rounded-full bg-cyan-500 shrink-0"></span>
            <b class="text-xs t-main font-bold">${_appTr('آدرس سرورهای DNS', 'DNS Server Addresses')}</b>
          </div>
        </div>
        ${dnsFilterTabsHtml}
        <div class="space-y-2">
          ${dnsCardsHtml || `<div class="card-inset p-4 rounded-2xl text-center text-xs t-muted">${_appTr('هیچ سرور DNS در این دسته‌بندی یافت نشد.', 'No DNS servers found in this category.')}</div>`}
        </div>
      </div>

      <div class="space-y-2 pt-2 border-t border-card-border mt-3">
        <div class="flex items-center gap-1.5 px-1 pt-1">
          <span class="w-1.5 h-3.5 rounded-full bg-cyan-500 shrink-0"></span>
          <b class="text-xs t-main font-bold">${_appTr('نرم‌افزارهای پیشنهادی تنظیم DNS', 'Recommended DNS Switcher Tools')}</b>
        </div>
        <div class="space-y-2">
          ${dnsToolsHtml}
        </div>
      </div>
    `;

    listContainer.querySelectorAll('.btn-copy-dns').forEach(btn => {
      btn.addEventListener('click', () => {
        const ip = btn.getAttribute('data-ip');
        if (ip && ip !== '-') {
          copyToClipboard(ip, _appTr(`آدرس DNS (${ip}) با موفقیت کپی شد.`, `DNS address (${ip}) copied.`), 'success');
          hapticFeedback('success');
        }
      });
    });

    listContainer.querySelectorAll('.btn-copy-dns-pair').forEach(btn => {
      btn.addEventListener('click', () => {
        const p = btn.getAttribute('data-primary');
        const s = btn.getAttribute('data-secondary');
        if (p || s) {
          const text = [p, s].filter(Boolean).join('\n');
          copyToClipboard(text, _appTr('هر دو آدرس DNS با موفقیت کپی شدند.', 'Both DNS addresses copied.'), 'success');
          hapticFeedback('success');
        }
      });
    });

    listContainer.querySelectorAll('.btn-download-dnstool').forEach(btn => {
      btn.addEventListener('click', () => {
        const url = btn.getAttribute('data-url');
        if (!url) return;
        try {
          if (window.Telegram?.WebApp?.openLink) {
            window.Telegram.WebApp.openLink(url);
          } else {
            window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
          }
        } catch (e) {
          window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
        }
        hapticFeedback('impact');
      });
    });
    return;
  }

  // OS Apps Rendering
  const allApps = CLIENT_APPS_DATA[currentTutorialOS] || CLIENT_APPS_DATA.windows || [];

  const recommendedAppId = overrides?.recommended?.[currentTutorialOS] || (currentTutorialOS === 'windows' ? overrides?.recommended?.desktop : '') || '';
  const alternativeAppId = overrides?.alternative?.[currentTutorialOS] || (currentTutorialOS === 'windows' ? overrides?.alternative?.desktop : '') || '';
  const thirdAppId = overrides?.third?.[currentTutorialOS] || (currentTutorialOS === 'windows' ? overrides?.third?.desktop : '') || '';

  // Filter apps: only show if enabled and has a download URL set by admin
  const activeApps = allApps.map(app => {
    let osOverrides = (overrides && overrides[currentTutorialOS]) || (currentTutorialOS === 'windows' ? overrides?.desktop : null);
    let appCfg = (osOverrides && osOverrides[app.id])
      || (overrides && typeof overrides[app.id] === 'string' ? { enabled: true, download_url: overrides[app.id], tutorial_url: '' } : null);

    if (currentTutorialOS === 'tv') {
      if (!appCfg || (!appCfg.download_url && !appCfg.download_portable_url && !appCfg.download_extra_url)) {
        const fallbackCfg = (app.id === 'shadowrocket')
          ? overrides?.ios?.shadowrocket
          : (overrides?.android?.[app.id] || overrides?.ios?.[app.id]);
        if (fallbackCfg && (fallbackCfg.download_url || fallbackCfg.download_portable_url || fallbackCfg.download_extra_url)) {
          appCfg = fallbackCfg;
        }
      }
      if (!appCfg || (!appCfg.download_url && !appCfg.download_portable_url && !appCfg.download_extra_url)) {
        const defaultUrls = {
          karing: 'https://github.com/KaringX/karing/releases',
          hiddify: 'https://github.com/hiddify/hiddify-next/releases',
          shadowrocket: 'https://apps.apple.com/app/shadowrocket/id932747118',
          happ: 'https://github.com/Happ-proxy/happ-desktop/releases/latest',
          incy: 'https://play.google.com/store/apps/details?id=llc.itdev.incy'
        };
        appCfg = {
          enabled: true,
          download_url: defaultUrls[app.id] || '',
          download_portable_url: '',
          download_extra_url: '',
          tutorial_url: '',
          version: app.version
        };
      }
    }

    const downloadUrl = (appCfg && appCfg.download_url) ? appCfg.download_url.trim() : '';
    const downloadPortableUrl = (appCfg && appCfg.download_portable_url) ? appCfg.download_portable_url.trim() : '';
    const downloadExtraUrl = (appCfg && appCfg.download_extra_url) ? appCfg.download_extra_url.trim() : '';
    const isEnabled = appCfg ? (appCfg.enabled !== false && Boolean(downloadUrl || downloadPortableUrl || downloadExtraUrl)) : false;
    const tutorialUrl = (appCfg && appCfg.tutorial_url) ? appCfg.tutorial_url.trim() : '';
    const version = (appCfg && appCfg.version) ? appCfg.version.trim() : app.version;
    const isRecommended = Boolean(recommendedAppId && recommendedAppId.toLowerCase() === app.id.toLowerCase());
    const isAlternative = Boolean(!isRecommended && alternativeAppId && alternativeAppId.toLowerCase() === app.id.toLowerCase());
    const isThird = Boolean(!isRecommended && !isAlternative && thirdAppId && thirdAppId.toLowerCase() === app.id.toLowerCase());
    const autoTvBadges = TV_COMPATIBLE_APPS[app.id]?.[currentTutorialOS] || [];
    const combinedBadges = Array.from(new Set([...(app.badges || []), ...autoTvBadges]));
    return { ...app, badges: combinedBadges, isEnabled, downloadUrl, downloadPortableUrl, downloadExtraUrl, tutorialUrl, version, isRecommended, isAlternative, isThird };
  }).filter(app => app.isEnabled && (app.downloadUrl || app.downloadPortableUrl || app.downloadExtraUrl));

  // Recommended app comes 1st, Alternative app comes 2nd, Third app comes 3rd
  activeApps.sort((a, b) => {
    const rank = (x) => (x.isRecommended ? 3 : (x.isAlternative ? 2 : (x.isThird ? 1 : 0)));
    return rank(b) - rank(a);
  });

  if (activeApps.length === 0) {
    listContainer.innerHTML = `
      <div class="py-8 px-4 text-center space-y-2.5">
        <div class="w-12 h-12 rounded-2xl card-inset mx-auto flex items-center justify-center text-2xl">
          📱
        </div>
        <b class="text-xs t-main block">${_appTr('برنامه‌ای برای نمایش یافت نشد', 'No apps available')}</b>
        <p class="text-[11px] t-muted max-w-[260px] mx-auto leading-relaxed">
          ${_appTr('هنوز لینک دانلودی برای برنامه‌های این سیستم‌عامل ثبت نشده است. لطفاً از طریق پشتیبانی پیگیری فرمایید.', 'No download links are configured for this platform yet. Please contact support.')}
        </p>
      </div>
    `;
    return;
  }

  let appsHtml = activeApps.map(app => {
    const dlButtons = [];
    const addedUrls = new Set();

    if (app.downloadUrl && !addedUrls.has(app.downloadUrl)) {
      const d = getDownloadButtonInfo(app.downloadUrl, _appTr('دانلود مستقیم', 'Direct Download'), DL_ICON_DIRECT);
      dlButtons.push({ url: app.downloadUrl, label: d.label, icon: d.icon });
      addedUrls.add(app.downloadUrl);
    }
    if (app.downloadPortableUrl && !addedUrls.has(app.downloadPortableUrl)) {
      dlButtons.push({ url: app.downloadPortableUrl, label: _appTr('نسخه Portable', 'Portable'), icon: DL_ICON_PORTABLE });
      addedUrls.add(app.downloadPortableUrl);
    }
    if (app.downloadExtraUrl && !addedUrls.has(app.downloadExtraUrl)) {
      let d = getDownloadButtonInfo(app.downloadExtraUrl, _appTr('دانلود مستقیم', 'Direct Download'), DL_ICON_DIRECT);
      if (dlButtons.length > 0 && dlButtons[0].label === d.label) {
        d = { label: _appTr('لینک کمکی', 'Mirror Link'), icon: d.icon };
      }
      dlButtons.push({ url: app.downloadExtraUrl, label: d.label, icon: d.icon });
      addedUrls.add(app.downloadExtraUrl);
    }

    const tutorialBtnHtml = app.tutorialUrl ? `
      <button type="button" class="btn-tutorial-app s-info-soft border text-[11px] font-bold py-1 px-2 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 shadow-sm" data-url="${escapeHtml(app.tutorialUrl)}">
        <span>📖</span> ${_appTr('آموزش', 'Guide')}
      </button>
    ` : '';

    let actionButtonsHtml = '';

    if (dlButtons.length === 1) {
      const d = dlButtons[0];
      actionButtonsHtml = `
        <div class="grid grid-cols-2 gap-1.5 pt-0.5">
          <button type="button" class="btn-download-app btn-secondary text-xs font-bold py-1.5 px-2 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 shadow-sm truncate" data-url="${escapeHtml(d.url)}">
            <span>${d.icon}</span> <span class="truncate">${d.label}</span>
          </button>
          <button type="button" class="btn-autoconnect-app text-xs font-bold py-1.5 px-2 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 shadow-sm" data-id="${app.id}" data-name="${escapeHtml(app.name)}">
            <span>⚡️</span> ${_appTr('اتصال خودکار', 'Auto Connect')}
          </button>
        </div>
      `;
    } else if (dlButtons.length >= 2) {
      actionButtonsHtml = `
        <div class="space-y-1.5 pt-0.5">
          <div class="grid grid-cols-2 gap-1.5">
            <button type="button" class="btn-download-app btn-secondary text-xs font-bold py-1.5 px-2 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 shadow-sm truncate" data-url="${escapeHtml(dlButtons[0].url)}">
              <span>${dlButtons[0].icon}</span> <span class="truncate">${dlButtons[0].label}</span>
            </button>
            <button type="button" class="btn-download-app btn-secondary text-xs font-bold py-1.5 px-2 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 shadow-sm truncate" data-url="${escapeHtml(dlButtons[1].url)}">
              <span>${dlButtons[1].icon}</span> <span class="truncate">${dlButtons[1].label}</span>
            </button>
          </div>
          <div>
            <button type="button" class="btn-autoconnect-app w-full text-xs font-bold py-1.5 px-2 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 shadow-sm" data-id="${app.id}" data-name="${escapeHtml(app.name)}">
              <span>⚡️</span> ${_appTr('اتصال خودکار', 'Auto Connect')}
            </button>
          </div>
        </div>
      `;
    }

    const cardBorder = app.isRecommended
      ? 'border-amber-500/60 dark:border-amber-500/50 card-inset shadow-md ring-1 ring-amber-500/30'
      : (app.isAlternative
        ? 'border-sky-500/50 dark:border-sky-500/40 card-inset shadow-sm ring-1 ring-sky-500/20'
        : (app.isThird
          ? 'border-emerald-500/50 dark:border-emerald-500/40 card-inset shadow-sm ring-1 ring-emerald-500/20'
          : 'card-inset'));

    return `
      <div class="tutorial-app-card rounded-2xl p-2.5 ${cardBorder} space-y-1.5 transition">
        <div class="flex items-center justify-between gap-2" dir="ltr">
          <!-- Left side: App Icon + Name -->
          <div class="flex items-center gap-2.5 min-w-0">
            <div class="w-10 h-10 rounded-2xl flex items-center justify-center flex-shrink-0 shadow-sm overflow-hidden relative">
              <img src="/static/img/apps/${app.id}.webp?v=fl4" alt="${escapeHtml(app.name)}" class="w-full h-full object-cover rounded-2xl" data-img-fallback="src" data-fallback-src="/static/img/apps/${escapeHtml(app.id)}.png?v=fl4" data-fallback-next="flex" />
              <span class="text-xl items-center justify-center hidden">${app.icon || '📱'}</span>
            </div>
            <div class="min-w-0 flex-1 text-left">
              <div class="flex items-center gap-1.5 min-w-0 flex-wrap">
                <b class="text-xs t-main font-bold truncate">${escapeHtml(app.name)}</b>
                ${app.version ? `<span class="text-[11px] t-muted font-sans font-medium flex-shrink-0">v${toEnglishDigits(app.version)}</span>` : ''}
              </div>
              ${app.badges && app.badges.length > 0 ? `
                <div class="flex items-center gap-1 flex-wrap mt-0.5">
                  ${app.badges.map(b => `<span class="text-[9px] px-1.5 py-0.5 rounded-md s-accent-soft border border-cyan-500/30 text-cyan-700 dark:text-cyan-300 font-medium inline-flex items-center gap-0.5">${escapeHtml(b)}</span>`).join('')}
                </div>
              ` : ''}
            </div>
          </div>
          <!-- Right side: Recommended/Alternative/Third badge + Tutorial button -->
          <div class="flex items-center gap-1.5 flex-shrink-0">
            ${app.isRecommended ? `<span class="medal-pulse-gold inline-flex items-center justify-center text-2xl leading-none bg-transparent border-0 shadow-none flex-shrink-0" title="${_appTr('پیشنهادی', 'Recommended')}">🥇</span>` : ''}
            ${app.isAlternative ? `<span class="medal-pulse-silver inline-flex items-center justify-center text-2xl leading-none bg-transparent border-0 shadow-none flex-shrink-0" title="${_appTr('جایگزین', 'Alternative')}">🥈</span>` : ''}
            ${app.isThird ? `<span class="medal-pulse-bronze inline-flex items-center justify-center text-2xl leading-none bg-transparent border-0 shadow-none flex-shrink-0" title="${_appTr('رتبه سوم', '3rd Choice')}">🥉</span>` : ''}
            ${tutorialBtnHtml}
          </div>
        </div>
        ${actionButtonsHtml}
      </div>
    `;
  }).join('');

  listContainer.innerHTML = appsHtml;

  listContainer.querySelectorAll('.btn-download-app').forEach(btn => {
    btn.addEventListener('click', () => {
      const url = btn.getAttribute('data-url');
      if (!url) return;
      try {
        if (window.Telegram?.WebApp?.openLink) {
          window.Telegram.WebApp.openLink(url);
        } else {
          window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
        }
      } catch (e) {
        window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
      }
      hapticFeedback('impact');
    });
  });

  listContainer.querySelectorAll('.btn-tutorial-app').forEach(btn => {
    btn.addEventListener('click', () => {
      const url = btn.getAttribute('data-url');
      if (!url) return;
      try {
        if (window.Telegram?.WebApp?.openLink) {
          window.Telegram.WebApp.openLink(url);
        } else {
          window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
        }
      } catch (e) {
        window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
      }
      hapticFeedback('impact');
    });
  });

  listContainer.querySelectorAll('.btn-autoconnect-app').forEach(btn => {
    btn.addEventListener('click', () => {
      const appId = btn.getAttribute('data-id');
      const appName = btn.getAttribute('data-name');
      const url = getSubUrl();
      if (!url) return;
      const appDef = (CLIENT_APPS_DATA[currentTutorialOS] || []).find(a => a.id === appId);
      if (appDef && appDef.scheme) {
        copyAndLaunch(appDef.scheme, appName || appDef.name);
      } else {
        copyToClipboard(
          url,
          _appTr(
            `📋 لینک اشتراک کپی شد. لطفاً آن را داخل نرم‌افزار ${appName || ''} وارد کنید.`,
            `📋 Subscription link copied. Please import it into ${appName || 'your app'}.`
          )
        );
        hapticFeedback('success');
      }
    });
  });
}

function getAllAppVersionsMap() {
  const map = {};
  let overrides = {};
  if (window.lastUserData?.client_apps_override) {
    try {
      overrides = typeof window.lastUserData.client_apps_override === 'string'
        ? JSON.parse(window.lastUserData.client_apps_override)
        : window.lastUserData.client_apps_override;
    } catch (e) {}
  }
  for (const [os, apps] of Object.entries(CLIENT_APPS_DATA)) {
    if (os === 'desktop') continue;
    const osOverrides = overrides[os] || (os === 'windows' ? overrides.desktop : null);
    for (const app of apps) {
      const appCfg = osOverrides?.[app.id];
      const ver = (appCfg && appCfg.version) ? appCfg.version.trim() : app.version;
      const url = (appCfg && appCfg.download_url) ? appCfg.download_url.trim() : '';
      if (app.id && (ver || url)) {
        map[`${os}_${app.id}`] = `${ver}|${url}`;
      }
    }
  }
  if (Array.isArray(overrides?.tv_dns_list)) {
    map['tv_dns_list'] = JSON.stringify(overrides.tv_dns_list);
  }
  if (overrides?.dns_tools) {
    map['dns_tools'] = JSON.stringify(overrides.dns_tools);
  }
  if (overrides?.prerequisites) {
    map['prerequisites'] = JSON.stringify(overrides.prerequisites);
  }
  return map;
}

function checkTutorialAppUpdates() {
  const badge = $('tutorialBadge');
  if (!badge) return;
  try {
    const seenRaw = localStorage.getItem('seen_app_versions');
    const currentMap = getAllAppVersionsMap();
    if (!seenRaw) {
      // First visit: show update badge
      badge.classList.remove('hidden');
      return;
    }
    const seenMap = JSON.parse(seenRaw);
    let hasNewUpdate = false;
    for (const [k, v] of Object.entries(currentMap)) {
      if (seenMap[k] !== v) {
        hasNewUpdate = true;
        break;
      }
    }
    if (hasNewUpdate) {
      badge.classList.remove('hidden');
    } else {
      badge.classList.add('hidden');
    }
  } catch (e) {
    badge.classList.add('hidden');
  }
}

function markTutorialAppsSeen() {
  const currentMap = getAllAppVersionsMap();
  try {
    localStorage.setItem('seen_app_versions', JSON.stringify(currentMap));
  } catch (e) {}
  const badge = $('tutorialBadge');
  if (badge) badge.classList.add('hidden');
}

let _phoneVerifyPollTimer = null;
function _schedulePhoneVerifySync(attempt = 0) {
  if (_phoneVerifyPollTimer) {
    clearTimeout(_phoneVerifyPollTimer);
    _phoneVerifyPollTimer = null;
  }
  const delays = [600, 1400, 2600, 4500];
  if (attempt >= delays.length) return;
  _phoneVerifyPollTimer = setTimeout(async () => {
    _phoneVerifyPollTimer = null;
    if (typeof syncUserDataWithApi === 'function') {
      await syncUserDataWithApi(window.currentAccountId, { refresh: true });
    }
    if (typeof window.refreshTopupModalState === 'function') {
      await window.refreshTopupModalState({ refresh: true });
    }
    const verifiedNow = Boolean(window.lastUserData?.user?.phone_number || window.storeSettings?.is_phone_verified);
    if (!verifiedNow) {
      _schedulePhoneVerifySync(attempt + 1);
    }
  }, delays[attempt]);
}

function verifyPhoneNative() {
  hapticFeedback('impact');
  const tg = window.Telegram?.WebApp;

  if (typeof tg?.requestContact === 'function') {
    try {
      console.info('[PhoneAuth] Native requestContact supported, invoking Telegram client...');
      tg.requestContact((granted) => {
        if (granted) {
          console.info('[PhoneAuth] Contact permission granted by user.');
          showToast(_appTr('✅ شماره تماس با موفقیت ثبت شد. در حال به‌روزرسانی...', '✅ Phone number verified. Refreshing...'));
          hapticFeedback('success');
          _schedulePhoneVerifySync(0);
        } else {
          console.warn('[PhoneAuth] User declined or cancelled contact sharing.');
          showToast(_appTr('اشتراک‌گذاری شماره تماس لغو گردید.', 'Contact sharing cancelled.'));
        }
      });
      return;
    } catch (e) {
      console.warn('[PhoneAuth] requestContact threw error, falling back to bot deep link:', e);
    }
  } else {
    console.warn('[PhoneAuth] Native requestContact unavailable on this platform/version, falling back to bot deep link.');
  }

  // Graceful fallback for desktop browser dev/preview or clients without requestContact support
  const botUsername = window.lastUserData?.bot_username || '';
  if (!botUsername) {
    showToast(_appTr('نام کاربری ربات در دسترس نیست.', 'Bot username is unavailable.'));
    return;
  }
  const verifyLink = `https://t.me/${botUsername}?start=verify_phone`;
  try {
    if (tg?.openTelegramLink) {
      tg.openTelegramLink(verifyLink);
    } else {
      window.openExternalUrl ? window.openExternalUrl(verifyLink) : window.open(verifyLink, '_blank', 'noopener,noreferrer');
    }
  } catch (e) {
    window.openExternalUrl ? window.openExternalUrl(verifyLink) : window.open(verifyLink, '_blank', 'noopener,noreferrer');
  }
}
window.verifyPhoneNative = verifyPhoneNative;

const JALALI_MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور', 'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند'];
const JALALI_MONTHS_EN = ['Farvardin', 'Ordibehesht', 'Khordad', 'Tir', 'Mordad', 'Shahrivar', 'Mehr', 'Aban', 'Azar', 'Dey', 'Bahman', 'Esfand'];

let currentBdayTab = 'day';

function switchBdayPickerTab(tab) {
  currentBdayTab = tab;
  ['day', 'month', 'year'].forEach(t => {
    const pane = $(`bdayPane${t.charAt(0).toUpperCase() + t.slice(1)}`);
    const tabBtn = $(`bdayTab${t.charAt(0).toUpperCase() + t.slice(1)}`);
    if (t === tab) {
      if (pane) pane.classList.remove('hidden');
      if (tabBtn) {
        tabBtn.className = 'flex-1 py-1.5 rounded-xl font-bold text-xs bg-indigo-600 text-white shadow transition flex items-center justify-center gap-1';
      }
    } else {
      if (pane) pane.classList.add('hidden');
      if (tabBtn) {
        tabBtn.className = 'flex-1 py-1.5 rounded-xl font-medium text-xs text-slate-400 hover:text-white transition flex items-center justify-center gap-1';
      }
    }
  });
  if (tab === 'year') {
    setTimeout(() => {
      const yPane = $('bdayPaneYear');
      const curYear = $('birthdayYearSelect')?.value || '1375';
      const activeYearBtn = yPane?.querySelector('.active-bday-item') || yPane?.querySelector(`[data-val="${curYear}"]`);
      if (yPane && activeYearBtn) {
        const topPos = activeYearBtn.offsetTop - yPane.offsetTop - (yPane.clientHeight / 2) + (activeYearBtn.clientHeight / 2);
        if (typeof yPane.scrollTo === 'function') {
          yPane.scrollTo({ top: Math.max(0, topPos), behavior: 'smooth' });
        } else if (typeof activeYearBtn.scrollIntoView === 'function') {
          activeYearBtn.scrollIntoView({ block: 'center' });
        }
      }
    }, 40);
  }
  hapticFeedback('selection');
}
window.switchBdayPickerTab = switchBdayPickerTab;

function selectBdayItem(type, val, displayText, autoAdvance = false) {
  const hiddenInp = $(`birthday${type.charAt(0).toUpperCase() + type.slice(1)}Select`);
  if (hiddenInp) hiddenInp.value = String(val);
  
  const disp = $(`bday${type.charAt(0).toUpperCase() + type.slice(1)}Display`);
  const pillVal = $(`bday${type.charAt(0).toUpperCase() + type.slice(1)}PillVal`);
  const showText = displayText || String(val);
  if (disp) disp.innerText = showText;
  if (pillVal) pillVal.innerText = showText;

  const container = $(`bday${type.charAt(0).toUpperCase() + type.slice(1)}sGrid`);
  if (container) {
    container.querySelectorAll('.bday-grid-btn').forEach(btn => {
      const bVal = btn.getAttribute('data-val');
      if (String(bVal) === String(val)) {
        btn.classList.add('active-bday-item', 'bg-indigo-600', 'text-white', 'font-bold', 'border-indigo-400');
        btn.classList.remove('t-main', 'card-inset', 'border-card-border');
      } else {
        btn.classList.remove('active-bday-item', 'bg-indigo-600', 'text-white', 'font-bold', 'border-indigo-400');
        btn.classList.add('t-main', 'card-inset', 'border-card-border');
      }
    });
  }

  hapticFeedback('selection');

  if (autoAdvance) {
    if (type === 'year') {
      switchBdayPickerTab('month');
    } else if (type === 'month') {
      switchBdayPickerTab('day');
    }
  }

  if (type === 'year' || type === 'month') {
    updateBdayDaysGrid();
  }
}
window.selectBdayItem = selectBdayItem;

function isJalaliLeapYear(jy) {
  // Standard 33-year Jalali cycle (Ahmad Birashk / jalaali-js standard)
  const rem = ((jy % 33) + 33) % 33;
  return rem === 1 || rem === 5 || rem === 9 || rem === 13 || rem === 17 || rem === 22 || rem === 26 || rem === 30;
}

function getJalaliMonthDays(year, month) {
  const m = parseInt(month, 10);
  const y = parseInt(year, 10);
  if (m >= 1 && m <= 6) return 31;
  if (m >= 7 && m <= 11) return 30;
  if (m === 12) return isJalaliLeapYear(y) ? 30 : 29;
  return 31;
}

function updateBdayDaysGrid() {
  const dayGrid = $('bdayDaysGrid');
  if (!dayGrid) return;
  const m = parseInt($('birthdayMonthSelect')?.value || '1', 10);
  const y = parseInt($('birthdayYearSelect')?.value || '1375', 10);
  const maxDays = getJalaliMonthDays(y, m);

  const currentDay = parseInt($('birthdayDaySelect')?.value || '1', 10);
  if (currentDay > maxDays) {
    selectBdayItem('day', maxDays, String(maxDays), false);
  }

  dayGrid.querySelectorAll('.bday-grid-btn').forEach(btn => {
    const d = parseInt(btn.getAttribute('data-val'), 10);
    if (d > maxDays) {
      btn.classList.add('hidden');
    } else {
      btn.classList.remove('hidden');
    }
  });
}

function initBirthdaySelects() {
  const dayGrid = $('bdayDaysGrid');
  const monthGrid = $('bdayMonthsGrid');
  const yearGrid = $('bdayYearsGrid');

  if (dayGrid && dayGrid.children.length === 0) {
    for (let d = 1; d <= 31; d++) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('data-val', d);
      btn.className = 'bday-grid-btn py-1.5 px-1 h-8 min-h-[32px] text-center text-xs font-bold t-main card-inset hover:t-accent border border-card-border rounded-xl transition font-sans active:scale-95 flex items-center justify-center';
      btn.textContent = String(d);
      btn.onclick = () => selectBdayItem('day', d, String(d), false);
      dayGrid.appendChild(btn);
    }
  }

  if (monthGrid) {
    const langKey = _appIsEn() ? 'en' : 'fa';
    if (monthGrid.dataset.lang !== langKey || monthGrid.children.length === 0) {
      monthGrid.innerHTML = '';
      monthGrid.dataset.lang = langKey;
      const monthNames = _appIsEn() ? JALALI_MONTHS_EN : JALALI_MONTHS;
      monthNames.forEach((mName, idx) => {
        const mVal = idx + 1;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.setAttribute('data-val', mVal);
        btn.className = 'bday-grid-btn py-2 px-1 text-center text-xs t-main card-inset hover:t-accent border border-card-border rounded-xl transition font-medium active:scale-95';
        btn.textContent = mName;
        btn.onclick = () => selectBdayItem('month', mVal, mName, false);
        monthGrid.appendChild(btn);
      });
    }
  }

  if (yearGrid && yearGrid.children.length === 0) {
    for (let y = 1406; y >= 1350; y--) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('data-val', y);
      btn.className = 'bday-grid-btn py-1.5 px-0.5 text-center text-xs t-main card-inset hover:t-accent border border-card-border rounded-xl transition font-sans active:scale-95';
      btn.textContent = String(y);
      btn.onclick = () => selectBdayItem('year', y, String(y), false);
      yearGrid.appendChild(btn);
    }
  }
}

function openBirthdayModal() {
  const existingDate = window.lastUserData?.user?.birth_date || '';
  if (existingDate && String(existingDate).trim()) {
    if (typeof window.openBirthdayCountdownModal === 'function') {
      window.openBirthdayCountdownModal();
    } else {
      showToast(_appTr('تاریخ تولد شما قبلاً ثبت شده و قابل تغییر نیست.', 'Your birth date is already saved and cannot be changed.'));
    }
    return;
  }
  initBirthdaySelects();
  selectBdayItem('year', 1375, '1375', false);
  selectBdayItem('month', 1, _appTr('فروردین', 'Farvardin'), false);
  selectBdayItem('day', 1, '1', false);
  updateBdayDaysGrid();
  switchBdayPickerTab('day');
  openModal('birthdayModal');
  hapticFeedback('selection');
}

function closeBirthdayModal() {
  closeModal('birthdayModal');
}
window.openBirthdayModal = openBirthdayModal;
window.closeBirthdayModal = closeBirthdayModal;

function openAlertPickerModal(type) {
  const modal = $('alertThresholdModal');
  const titleEl = $('alertThresholdModalTitle');
  const subEl = $('alertThresholdModalSubtitle');
  const iconBox = $('alertThresholdIconBox');
  const listEl = $('alertThresholdOptionsList');
  if (!modal || !listEl) return;
  const isEn = _appIsEn();

  if (type === 'traffic') {
    if (titleEl) titleEl.innerText = _appTr('تنظیم درصد هشدار مصرف ترافیک', 'Data Usage Alert Threshold');
    if (subEl) subEl.innerText = _appTr('هنگامی که مصرف بسته به این درصد برسد، ربات پیام هشدار ارسال می‌کند.', 'Receive a bot alert when your data usage reaches this percentage.');
    if (iconBox) {
      iconBox.className = 'w-10 h-10 rounded-2xl bg-cyan-500/20 t-accent border border-cyan-500/30 flex items-center justify-center text-lg flex-shrink-0';
      iconBox.innerHTML = '<img src="/static/img/icons/warning.svg?v=fl2" class="ui-icon-img w-5 h-5 shrink-0" width="20" height="20" alt="" />';
    }
    const currentVal = parseInt($('settingTrafficPercentSelect')?.value || '80', 10);
    const options = isEn
      ? [
          { val: 70, label: '70% — Early Alert', desc: 'Send alert when 70% of data quota is used' },
          { val: 75, label: '75% — Three-Quarters Used', desc: 'Send alert at 75% data consumption' },
          { val: 80, label: '80% — Standard (Recommended ⭐)', desc: 'Best balance to renew or add data on time' },
          { val: 85, label: '85% — High Usage', desc: 'Warn when approaching your traffic cap' },
          { val: 90, label: '90% — Almost Exhausted', desc: 'Immediate warning when 10% data remains' },
          { val: 95, label: '95% — Urgent Alert', desc: 'Last warning before service disconnects' },
        ]
      : [
          { val: 70, label: '70% — هشدار زودهنگام', desc: 'ارسال هشدار هنگام مصرف 70% حجم بسته' },
          { val: 75, label: '75% — سه‌چهارم حجم', desc: 'ارسال هشدار هنگام مصرف سه‌چهارم ترافیک' },
          { val: 80, label: '80% — حد استاندارد (پیشنهادی ⭐)', desc: 'بهترین تعادل برای خرید یا تمدید به‌موقع' },
          { val: 85, label: '85% — مصرف بالا', desc: 'ارسال هشدار در آستانه اتمام حجم' },
          { val: 90, label: '90% — نزدیک به پایان کامل', desc: 'هشدار فوری هنگام باقی‌ماندن 10% حجم' },
          { val: 95, label: '95% — هشدار اضطراری', desc: 'آخرین فرصت پیش از قطع دسترسی اینترنت' },
        ];
    listEl.innerHTML = options.map(opt => `
      <div data-act="selectAlertSetting" data-args='["traffic", ${Number(opt.val)}]' class="alert-picker-option cursor-pointer p-2.5 rounded-2xl border transition flex items-center justify-between ${opt.val === currentVal ? 'active-alert-opt s-accent-soft' : 'card-inset t-main hover:border-slate-500'}">
        <div>
          <b class="text-xs block">${opt.label}</b>
          <span class="text-[11px] t-muted block mt-0.5">${opt.desc}</span>
        </div>
        <div class="w-6 h-6 rounded-full flex items-center justify-center border transition-all ${opt.val === currentVal ? 'bg-cyan-500 border-cyan-500 text-white shadow-xs' : 'border-card-border bg-slate-500/5'}">
          ${opt.val === currentVal ? '<svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" stroke-width="3" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>' : ''}
        </div>
      </div>
    `).join('');
  } else if (type === 'expire') {
    if (titleEl) titleEl.innerText = _appTr('تنظیم زمان هشدار پایان اعتبار سرویس', 'Expiry Reminder Timing');
    if (subEl) subEl.innerText = _appTr('چند روز مانده به پایان مدت اشتراک پیام یادآوری تمدید ارسال شود؟', 'How many days before expiration should the bot remind you?');
    if (iconBox) {
      iconBox.className = 'w-10 h-10 rounded-2xl s-warn-soft border flex items-center justify-center text-lg flex-shrink-0';
      iconBox.innerHTML = '<img src="/static/img/icons/clock.svg?v=fl2" class="ui-icon-img w-5 h-5 shrink-0" width="20" height="20" alt="" />';
    }
    const currentVal = parseInt($('settingExpireDaysSelect')?.value || '3', 10);
    const options = isEn
      ? [
          { val: 1, label: '1 day before expiry', desc: 'Send reminder on your final day of validity' },
          { val: 2, label: '2 days before expiry', desc: 'Notify 2 days before subscription ends' },
          { val: 3, label: '3 days before expiry (Recommended ⭐)', desc: 'Ideal timing to avoid any interruption' },
          { val: 5, label: '5 days before expiry', desc: 'Early reminder 5 days before expiry' },
          { val: 7, label: '7 days before expiry', desc: 'One week notice before plan expiration' },
        ]
      : [
          { val: 1, label: '1 روز قبل از پایان', desc: 'ارسال پیام یادآوری در روز پایانی اعتبار' },
          { val: 2, label: '2 روز قبل از پایان', desc: 'ارسال پیام دو روز مانده به انقضای اشتراک' },
          { val: 3, label: '3 روز قبل از پایان (پیشنهادی ⭐)', desc: 'زمان استاندارد جهت جلوگیری از قطعی اتصال' },
          { val: 5, label: '5 روز قبل از پایان', desc: 'اطلاع‌رسانی زودهنگام 5 روز مانده به انقضا' },
          { val: 7, label: '7 روز قبل از پایان', desc: 'اطلاع‌رسانی یک هفته قبل از اتمام زمان سرویس' },
        ];
    listEl.innerHTML = options.map(opt => `
      <div data-act="selectAlertSetting" data-args='["expire", ${Number(opt.val)}]' class="alert-picker-option cursor-pointer p-2.5 rounded-2xl border transition flex items-center justify-between ${opt.val === currentVal ? 'active-alert-opt s-warn-soft' : 'card-inset t-main hover:border-slate-500'}">
        <div>
          <b class="text-xs block">${opt.label}</b>
          <span class="text-[11px] t-muted block mt-0.5">${opt.desc}</span>
        </div>
        <div class="w-6 h-6 rounded-full flex items-center justify-center border transition-all ${opt.val === currentVal ? 'bg-amber-500 border-amber-500 text-white shadow-xs' : 'border-card-border bg-slate-500/5'}">
          ${opt.val === currentVal ? '<svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" stroke-width="3" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>' : ''}
        </div>
      </div>
    `).join('');
  }

  openModal('alertThresholdModal');
  hapticFeedback('selection');
}
window.openAlertPickerModal = openAlertPickerModal;

function closeAlertThresholdModal() {
  closeModal('alertThresholdModal');
}
window.closeAlertThresholdModal = closeAlertThresholdModal;

async function selectAlertSetting(type, val) {
  closeAlertThresholdModal();
  const isEn = _appIsEn();

  if (type === 'traffic') {
    const hiddenInp = $('settingTrafficPercentSelect');
    if (hiddenInp) hiddenInp.value = String(val);
    const disp = $('trafficPercentDisplay');
    if (disp) disp.innerText = `${val}%`;
    const trafSub = $('settingTrafficSubtext');
    if (trafSub) {
      trafSub.innerText = isEn
        ? `Alert before data limit (${toEnglishDigits(val)}%)`
        : `هشدار قبل از پایان ترافیک (${toEnglishDigits(val)}%)`;
    }

    try {
      const res = await window.api.saveSetting('traffic_percent', val);
      if (res && res.ok) {
        showToast(isEn ? `✅ Usage alert threshold set to ${val}%.` : `✅ درصد هشدار مصرف روی ${val}% تنظیم شد.`);
        hapticFeedback('success');
      } else {
        showToast(_appTr('❌ خطا در ذخیره تنظیمات', '❌ Failed to save settings'));
      }
    } catch (e) {
      showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'));
    }
  } else if (type === 'expire') {
    const hiddenInp = $('settingExpireDaysSelect');
    if (hiddenInp) hiddenInp.value = String(val);
    const disp = $('expireDaysDisplay');
    if (disp) disp.innerText = isEn ? `${val} days` : `${val} روز`;
    const expSub = $('settingExpireSubtext');
    if (expSub) {
      expSub.innerText = isEn
        ? `Notify ${toEnglishDigits(val)} day${Number(val) === 1 ? '' : 's'} before expiry`
        : `اطلاع‌رسانی ${toEnglishDigits(val)} روز مانده به انقضا`;
    }

    try {
      const res = await window.api.saveSetting('expire_days', val);
      if (res && res.ok) {
        showToast(isEn ? `✅ Expiry alert set to ${val} day${Number(val) === 1 ? '' : 's'} before.` : `✅ مهلت هشدار انقضا روی ${val} روز تنظیم شد.`);
        hapticFeedback('success');
      } else {
        showToast(_appTr('❌ خطا در ذخیره تنظیمات', '❌ Failed to save settings'));
      }
    } catch (e) {
      showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'));
    }
  }
}
window.selectAlertSetting = selectAlertSetting;

async function saveBirthday() {
  const day = parseInt($('birthdayDaySelect')?.value || '1', 10);
  const month = parseInt($('birthdayMonthSelect')?.value || '1', 10);
  const year = parseInt($('birthdayYearSelect')?.value || '1375', 10);

  const formattedDate = `${year}/${String(month).padStart(2, '0')}/${String(day).padStart(2, '0')}`;
  const saveBtn = $('saveBirthdayBtn');
  if (saveBtn) {
    saveBtn.disabled = true;
    saveBtn.innerText = _appTr('در حال ذخیره...', 'Saving...');
  }

  try {
    const res = await window.api.setBirthday(formattedDate);
    const isOk = res.ok && (res.data ? res.data.ok !== false : true);
    if (isOk) {
      showToast(_appTr('🎉 تاریخ زادروز شما با موفقیت ثبت گردید.', '🎉 Your birth date has been saved!'));
      hapticFeedback('success');
      closeBirthdayModal();

      // Immediately reflect in UI without delay
      const profBirth = $('profileBirthDate');
      if (profBirth) profBirth.innerText = toEnglishDigits(formattedDate);
      const bdayBtn = $('openBirthdayModalBtn');
      if (bdayBtn) bdayBtn.classList.add('hidden');

      if (window.lastUserData?.user) {
        window.lastUserData.user.birth_date = formattedDate;
        renderDashboardBirthdayCountdown(window.lastUserData.user);
      }

      if (typeof syncUserDataWithApi === 'function') {
        syncUserDataWithApi(window.currentAccountId);
      }
    } else {
      const errMsg = res.data?.error || res.data?.message || _appTr('خطا در ثبت تاریخ تولد', 'Error saving birth date');
      showToast(`⚠️ ${errMsg}`);
      hapticFeedback('error');
    }
  } catch (err) {
    showToast(_appTr('خطای شبکه در ذخیره تاریخ زادروز', 'Network error while saving birth date'));
  } finally {
    if (saveBtn) {
      saveBtn.disabled = false;
      saveBtn.innerText = _appTr('ثبت تاریخ تولد 🎉', 'Save Birth Date 🎉');
    }
  }
}

window.openBirthdayModal = openBirthdayModal;
window.closeBirthdayModal = closeBirthdayModal;
window.saveBirthday = saveBirthday;

const PERSIAN_MONTH_TRAITS = {
  1: {
    name: 'فروردین',
    nameEn: 'Farvardin',
    symbol: 'قوچ ♈️',
    symbolEn: 'Aries ♈️',
    description: 'پرانرژی، پیشرو، شجاع و بااراده آهنین. متولدین فروردین ماجراجو، باانگیزه و رهبرانی پرشور و مثبت‌اندیش هستند.',
    descriptionEn: 'Energetic, bold, determined, and a natural pioneer. Born under the spring equinox with an adventurous and inspiring spirit.'
  },
  2: {
    name: 'اردیبهشت',
    nameEn: 'Ordibehesht',
    symbol: 'گاو ♉️',
    symbolEn: 'Taurus ♉️',
    description: 'صبور، وفادار، پرمحبت، آرام و قابل اعتماد. متولدین اردیبهشت اهل عمل، زیبایی‌دوست و تکیه‌گاهی امن و استوارند.',
    descriptionEn: 'Patient, loyal, warm-hearted, calm, and dependable. Appreciates harmony, craftsmanship, and steady dedication.'
  },
  3: {
    name: 'خرداد',
    nameEn: 'Khordad',
    symbol: 'دوقلو ♊️',
    symbolEn: 'Gemini ♊️',
    description: 'باهوش، خلاق، کنجکاو، اجتماعی و خوش‌بیان. متولدین خرداد سازگار با تغییرات، شوخ‌طبع و سرشار از ایده‌های تازه و نوآورانه‌اند.',
    descriptionEn: 'Bright, creative, curious, witty, and adaptable. Quick thinkers brimming with fresh ideas and lively conversation.'
  },
  4: {
    name: 'تیر',
    nameEn: 'Tir',
    symbol: 'خرچنگ ♋️',
    symbolEn: 'Cancer ♋️',
    description: 'مهربان، فداکار، بااحساس و دارای حس ششم قوی. متولدین تیر خانواده‌دوست، حامی، دل‌رحم و صاحب قلبی بسیار زلال و باوفا هستند.',
    descriptionEn: 'Caring, intuitive, devoted, and deeply empathetic. Protects loved ones with genuine warmth and quiet strength.'
  },
  5: {
    name: 'مرداد',
    nameEn: 'Mordad',
    symbol: 'شیر ♌️',
    symbolEn: 'Leo ♌️',
    description: 'شجاع، سخاوتمند، جذاب، باوقار و پرتو‌افشان. متولدین مرداد پرصلابت، وفادار، الهام‌بخش و مدیرانی کاردان و حامی اطرافیانند.',
    descriptionEn: 'Courageous, generous, charismatic, and dignified. Radiates confidence and uplifts everyone around them.'
  },
  6: {
    name: 'شهریور',
    nameEn: 'Shahrivar',
    symbol: 'خوشه ♍️',
    symbolEn: 'Virgo ♍️',
    description: 'دقیق، منظم، متفکر، تحلیل‌گر و یاری‌رسان. متولدین شهریور با تدبیر و هوش سرشار خویش همواره راه‌حل‌های بی‌نقص می‌آفرینند.',
    descriptionEn: 'Precise, organized, thoughtful, and analytical. Always spots details others miss and delivers smart solutions.'
  },
  7: {
    name: 'مهر',
    nameEn: 'Mehr',
    symbol: 'ترازو ♎️',
    symbolEn: 'Libra ♎️',
    description: 'باانصاف، صلح‌طلب، جذاب، خوش‌سلیقه و اهل دوستی. متولدین مهر مظهر تعادل، عدالت، مهربانی و درک عمیق دیگران هستند.',
    descriptionEn: 'Fair-minded, graceful, diplomatic, and friendly. Values balance, kindness, and deep mutual understanding.'
  },
  8: {
    name: 'آبان',
    nameEn: 'Aban',
    symbol: 'عقرب ♏️',
    symbolEn: 'Scorpio ♏️',
    description: 'وفادار، رازدار، بااراده، پرشور و پرجاذبه. متولدین آبان مصمم، تیزبین و دارای قدرتی درونی برای فائق آمدن بر هر چالشی هستند.',
    descriptionEn: 'Loyal, perceptive, passionate, and resilient. Possesses quiet inner strength capable of overcoming any challenge.'
  },
  9: {
    name: 'آذر',
    nameEn: 'Azar',
    symbol: 'کماندار ♐️',
    symbolEn: 'Sagittarius ♐️',
    description: 'آزادی‌خواه، خوش‌بین، پرانرژی، صادق و ماجراجو. متولدین آذر گشاده‌رو، روشن‌بین، اهل سفر و یادگیری و سرشار از امیدند.',
    descriptionEn: 'Optimistic, sincere, adventurous, and free-spirited. Loves exploration, continuous learning, and big horizons.'
  },
  10: {
    name: 'دی',
    nameEn: 'Dey',
    symbol: 'بز ♑️',
    symbolEn: 'Capricorn ♑️',
    description: 'هدفمند، صبور، مستقل، باانضباط و خستگی‌ناپذیر. متولدین دی با پشتکار بی‌نظیر، پختگی و دوراندیشی قله‌های موفقیت را فتح می‌کنند.',
    descriptionEn: 'Ambitious, disciplined, wise, and tireless. Climbs steadily toward every goal with patience and foresight.'
  },
  11: {
    name: 'بهمن',
    nameEn: 'Bahman',
    symbol: 'دلو ♒️',
    symbolEn: 'Aquarius ♒️',
    description: 'نوآور، آینده‌نگر، مستقل، پیشرو و انسان‌دوست. متولدین بهمن مبتکر، خلاق، بدون تعصب و پرچمدار تغییرات مثبت و بنیادین هستند.',
    descriptionEn: 'Innovative, forward-thinking, independent, and humanitarian. Champions creative breakthroughs and positive change.'
  },
  12: {
    name: 'اسفند',
    nameEn: 'Esfand',
    symbol: 'ماهی ♓️',
    symbolEn: 'Pisces ♓️',
    description: 'خلاق، خیال‌پرداز، مهربان، دل‌نازک و سرشار از شهود معنوی. متولدین اسفند زلال، باگذشت، عاطفی و الهام‌بخش اطرافیان خود هستند.',
    descriptionEn: 'Imaginative, compassionate, artistic, and intuitive. Pure-hearted dreamers who inspire empathy everywhere.'
  }
};

let bdayCountdownInterval = null;

function openBirthdayCountdownModal() {
  const user = window.lastUserData?.user;
  if (!user || !user.birth_date) {
    openBirthdayModal();
    return;
  }

  const isEn = _appIsEn();
  const parts = user.birth_date.replace(/-/g, '/').split('/').map(Number);
  const monthNum = parts.length >= 2 ? parts[1] : 1;
  const trait = PERSIAN_MONTH_TRAITS[monthNum] || PERSIAN_MONTH_TRAITS[1];

  const monthEl = $('bdayTraitMonthName');
  if (monthEl) {
    monthEl.innerText = isEn ? `${trait.nameEn} (${trait.symbolEn})` : `${trait.name} (${trait.symbol})`;
  }
  const descEl = $('bdayTraitDescription');
  if (descEl) descEl.innerText = isEn ? trait.descriptionEn : trait.description;

  const daysLeft = Number(user.days_until_birthday ?? 0);
  const isToday = Boolean(user.is_birthday_today || daysLeft === 0);

  const titleEl = $('bdayModalUserTitle');
  if (isToday) {
    if (titleEl) titleEl.innerText = _appTr('🎉 امروز روز زادروز شماست! مبارک باد 🎂', '🎉 Happy Birthday! Enjoy Your Special Day 🎂');
  } else {
    if (titleEl) {
      titleEl.innerText = isEn
        ? `Only ${toEnglishDigits(daysLeft)} day${Number(daysLeft) === 1 ? '' : 's'} left until your birthday`
        : `تنها ${toEnglishDigits(daysLeft)} روز تا روز زادروز شما باقی است`;
    }
  }

  const now = new Date();
  const midnightToday = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 0, 0, 0).getTime();
  const msUntilMidnight = Math.max(0, midnightToday - now.getTime());
  const extraDays = Math.max(0, daysLeft - 1);
  const totalRemainingMs = isToday ? 0 : (extraDays * 86400000) + msUntilMidnight;
  const targetEpoch = Date.now() + totalRemainingMs;

  function updateTicker() {
    if (isToday) {
      if ($('bdayCountdownDays')) $('bdayCountdownDays').innerText = '0';
      if ($('bdayCountdownHours')) $('bdayCountdownHours').innerText = '00';
      if ($('bdayCountdownMinutes')) $('bdayCountdownMinutes').innerText = '00';
      if ($('bdayCountdownSeconds')) $('bdayCountdownSeconds').innerText = '00';
      return;
    }
    const diff = Math.max(0, targetEpoch - Date.now());
    const d = Math.floor(diff / (1000 * 60 * 60 * 24));
    const h = Math.floor((diff % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
    const m = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
    const s = Math.floor((diff % (1000 * 60)) / 1000);

    if ($('bdayCountdownDays')) $('bdayCountdownDays').innerText = String(d);
    if ($('bdayCountdownHours')) $('bdayCountdownHours').innerText = String(h).padStart(2, '0');
    if ($('bdayCountdownMinutes')) $('bdayCountdownMinutes').innerText = String(m).padStart(2, '0');
    if ($('bdayCountdownSeconds')) $('bdayCountdownSeconds').innerText = String(s).padStart(2, '0');
  }

  updateTicker();
  if (bdayCountdownInterval) clearInterval(bdayCountdownInterval);
  bdayCountdownInterval = setInterval(updateTicker, 1000);

  openModal('birthdayCountdownModal');
  hapticFeedback('selection');
}

function closeBirthdayCountdownModal() {
  if (bdayCountdownInterval) {
    clearInterval(bdayCountdownInterval);
    bdayCountdownInterval = null;
  }
  closeModal('birthdayCountdownModal');
}

window.openBirthdayCountdownModal = openBirthdayCountdownModal;
window.closeBirthdayCountdownModal = closeBirthdayCountdownModal;

function openMembershipModal() {
  const user = window.lastUserData?.user;
  const sub = window.lastUserData?.active_sub || window.lastUserData?.active_subscription || window.lastUserData?.subscription || {};
  if (!user) return;

  const joinEl = $('membershipDaysCount');
  const sinceEl = $('membershipSinceDate');
  const spentEl = $('membershipTotalSpent');
  const trafEl = $('membershipTotalTraffic');
  const tierEl = $('membershipLoyaltyTier');
  const nameEl = $('membershipUserName');
  const titleEl = $('membershipUserTitle');

  const isEn = _appIsEn();
  const moneyUnit = _appTr('تومان', 'Toman');
  const displayName = sub?.username || user.first_name || user.username || _appTr('کاربر گرامی', 'Valued User');
  if (nameEl) nameEl.innerText = displayName;
  if (titleEl) titleEl.innerText = _appTr('همسفر همیشگی رمنا', 'Remna Companion Member');

  let daysPassed = 1;
  if (user.created_at) {
    const createdTime = new Date(user.created_at).getTime();
    if (!isNaN(createdTime) && createdTime > 0) {
      daysPassed = Math.max(1, Math.floor((Date.now() - createdTime) / (1000 * 60 * 60 * 24)));
    }
  }
  if (joinEl) joinEl.innerText = toEnglishDigits(daysPassed);
  if (sinceEl) {
    const joinedDateStr = isEn
      ? (user.created_at ? new Date(user.created_at).toLocaleDateString('en-US') : '')
      : (user.created_at_jalali || (user.created_at && window.formatDateToJalali ? window.formatDateToJalali(user.created_at) : ''));
    sinceEl.innerText = joinedDateStr
      ? (isEn ? `Since ${toEnglishDigits(joinedDateStr)}` : `از تاریخ ${toEnglishDigits(joinedDateStr)}`)
      : _appTr('عضویت از روز نخست', 'Member since day one');
  }

  let totalSpentVal = Number(window.lastUserData?.loyalty?.total_spent ?? 0);
  if (totalSpentVal <= 0) {
    totalSpentVal = Number(user.total_spent || user.total_payments || user.lifetime_spent || 0);
  }
  if (totalSpentVal <= 0 && Array.isArray(window.lastUserData?.transactions)) {
    totalSpentVal = window.lastUserData.transactions
      .filter(tx => tx.type === 'order' || (tx.status && (tx.status === 'موفق' || tx.status === 'تایید شده' || tx.status === 'Paid' || tx.status === 'Approved')))
      .reduce((sum, tx) => sum + (Number(tx.amount) || 0), 0);
  }
  if (spentEl) {
    const spentDisp = typeof window.formatDisplayMoneyParts === 'function'
      ? window.formatDisplayMoneyParts(totalSpentVal)
      : { valueText: totalSpentVal.toLocaleString('en-US'), unit: moneyUnit };
    spentEl.dir = isEn ? 'ltr' : 'rtl';
    spentEl.innerHTML = `<span class="font-sans font-bold num-bidi" dir="ltr">${spentDisp.valueText}</span> <span>${spentDisp.unit}</span>`;
  }

  let usedGb = Number(sub?.lifetime_used_traffic_gb ?? sub?.traffic_used_gb ?? sub?.used_traffic_gb ?? 0);
  if (usedGb <= 0 && sub?.traffic_total_gb && sub?.traffic_remaining_gb) {
    usedGb = Math.max(0, Number(sub.traffic_total_gb) - Number(sub.traffic_remaining_gb));
  }
  if (usedGb <= 0) {
    const rawBytes = Number(user.total_traffic_bytes || user.lifetime_used_bytes || user.used_traffic_bytes || sub?.used_traffic_bytes || 0);
    if (rawBytes > 0) usedGb = rawBytes / (1024 * 1024 * 1024);
  }
  if (trafEl) {
    trafEl.innerHTML = fmtTraffic(usedGb.toFixed(2), { html: false });
  }

  const tierName = window.lastUserData?.loyalty?.name || window.lastUserData?.loyalty?.current_tier?.name || user.loyalty_tier_name || _appTr('کاربر همراه', 'Member');
  if (tierEl) tierEl.innerText = tierName;

  openModal('membershipModal');
  hapticFeedback('selection');
}

function closeMembershipModal() {
  closeModal('membershipModal');
}

window.openMembershipModal = openMembershipModal;
window.closeMembershipModal = closeMembershipModal;

function renderDashboardBirthdayCountdown(user) {
  const card = $('dashboardBirthdayCard');
  if (card) {
    card.classList.add('hidden');
  }

  const birthDate = user?.birth_date;
  const daysLeft = user?.days_until_birthday;
  const isToday = user?.is_birthday_today;
  const titleEl = $('birthdayCardTitle');
  const subEl = $('birthdayCardSubtitle');
  const badgeEl = $('birthdayCardBadge');

  if (!birthDate || !birthDate.trim()) {
    if (titleEl) titleEl.innerText = _appTr('🎂 ثبت تاریخ زادروز و دریافت هدیه', '🎂 Set Birthday & Get a Gift');
    if (subEl) subEl.innerText = _appTr('با ثبت روز تولدتان، بسته ترافیک پرسرعت هدیه بگیرید', 'Add your birth date to receive a free birthday traffic gift');
    if (badgeEl) badgeEl.innerHTML = `<span class="text-xs">${_appTr('ثبت کنید ✨', 'Set Now ✨')}</span>`;
  }

  const profBadge = $('profileBirthdayCountdownBadge');
  const isEn = _appIsEn();

  if (profBadge) {
    if (!birthDate || !String(birthDate).trim()) {
      profBadge.classList.add('hidden');
    } else if (isToday || daysLeft === 0) {
      profBadge.classList.remove('hidden');
      profBadge.innerHTML = `<span class="inline-flex items-center gap-1" dir="${isEn ? 'ltr' : 'rtl'}">${uiIcon('cake', 'w-3 h-3 text-pink-400 shrink-0')} ${_appTr('امروز (مبارک!)', 'Today (Happy B-Day!)')}</span>`;
      profBadge.className = 'px-2 py-0.5 rounded-lg bg-pink-500/15 border border-pink-500/30 text-[11px] t-pink font-bold cursor-pointer transition';
    } else if (daysLeft !== null && daysLeft !== undefined) {
      profBadge.classList.remove('hidden');
      const unitTxt = isEn ? (Number(daysLeft) === 1 ? 'day' : 'days') : 'روز';
      profBadge.innerHTML = `<span class="inline-flex items-center gap-1" dir="${isEn ? 'ltr' : 'rtl'}">${uiIcon('clock', 'w-3 h-3 text-cyan-400 shrink-0')} ${toEnglishDigits(daysLeft)} ${unitTxt}</span>`;
      profBadge.className = 'px-2 py-0.5 rounded-lg card-inset border border-card-border text-[11px] t-accent font-bold cursor-pointer hover:border-accent transition';
    } else {
      profBadge.classList.add('hidden');
    }
  }
}

let _renderedBadgesList = [];
let _selectedBadgeId = null;

function renderProfileBadges(data) {
  const grid = $('profileBadgesGrid');
  const countEl = $('profileBadgesCount');
  if (!grid || !data) return;

  const user = data.user || {};
  const ach = data.achievements || {};
  const loyalty = data.loyalty || {};
  const wheelStatus = data.wheel_status || {};

  let membershipDays = Number(ach.membership_days || 0);
  if (!membershipDays && user.created_at) {
    const parsed = new Date(user.created_at).getTime();
    if (!isNaN(parsed)) {
      membershipDays = Math.max(0, Math.floor((Date.now() - parsed) / 86400000));
    }
  }
  const wheelStreak = Number(ach.wheel_streak ?? wheelStatus.streak ?? 0);
  const refCount = Number(user.referrals_count || 0);
  const totalSpent = Number(loyalty.total_spent || 0);
  const easterClaimed = Boolean(ach.easter_egg_claimed);
  if (easterClaimed) {
    localStorage.setItem('remna_vip_easter_claimed', '1');
  } else if (ach.easter_egg_claimed === false) {
    localStorage.removeItem('remna_vip_easter_claimed');
  }

  _renderedBadgesList = [
    {
      id: 'veteran',
      title: _appTr('عضو قدیمی', 'Veteran Member'),
      icon: 'clock',
      unlocked: membershipDays >= 30,
      desc: '',
      activeClass: 'border-cyan-500/50 bg-cyan-500/15 text-cyan-500 dark:text-cyan-300 shadow-[0_0_12px_rgba(6,182,212,0.18)]',
    },
    {
      id: 'vip_easter',
      title: _appTr('کاشف VIP', 'VIP Explorer'),
      icon: 'sparkles',
      unlocked: easterClaimed,
      desc: '',
      activeClass: 'border-amber-500/50 bg-amber-500/15 text-amber-500 dark:text-amber-300 shadow-[0_0_12px_rgba(245,158,11,0.22)]',
    },
    {
      id: 'wheel_streak',
      title: _appTr('استریک 7 روز گردونه', '7-Day Wheel Streak'),
      icon: 'wheel',
      unlocked: wheelStreak >= 7,
      desc: '',
      activeClass: 'border-purple-500/50 bg-purple-500/15 text-purple-500 dark:text-purple-300 shadow-[0_0_12px_rgba(168,85,247,0.2)]',
    },
    {
      id: 'ambassador',
      title: _appTr('سفیر معرفی دوستان', 'Referral Ambassador'),
      icon: 'users',
      unlocked: refCount >= 3,
      desc: '',
      activeClass: 'border-emerald-500/50 bg-emerald-500/15 text-emerald-500 dark:text-emerald-300 shadow-[0_0_12px_rgba(16,185,129,0.2)]',
    },
    {
      id: 'verified_phone',
      title: _appTr('امنیت و شماره تاییدشده', 'Verified Phone Security'),
      icon: 'shield',
      unlocked: Boolean(user.is_phone_verified || user.phone_number),
      desc: '',
      activeClass: 'border-blue-500/50 bg-blue-500/15 text-blue-500 dark:text-blue-300 shadow-[0_0_12px_rgba(59,130,246,0.2)]',
    },
    {
      id: 'first_purchase',
      title: _appTr('خریدار ویژه', 'Premium Buyer'),
      icon: 'trophy',
      unlocked: totalSpent > 0,
      desc: '',
      activeClass: 'border-rose-500/50 bg-rose-500/15 text-rose-500 dark:text-rose-300 shadow-[0_0_12px_rgba(244,63,94,0.2)]',
    },
  ];

  const unlockedCount = _renderedBadgesList.filter(b => b.unlocked).length;
  if (countEl) {
    countEl.innerText = `${toEnglishDigits(unlockedCount)} / ${toEnglishDigits(_renderedBadgesList.length)}`;
  }

  grid.innerHTML = _renderedBadgesList.map(b => {
    const stateCls = b.unlocked
      ? `${b.activeClass} opacity-100 scale-100`
      : 'border-card-border card-inset t-muted opacity-40 grayscale';
    const selectedRing = _selectedBadgeId === b.id ? 'ring-2 ring-cyan-400/70' : '';
    return `
      <button type="button" data-act="showProfileBadgeDetail" data-arg="${escapeHtml(b.id)}" class="aspect-square rounded-2xl border flex flex-col items-center justify-center p-1 transition-all duration-200 cursor-pointer active:scale-90 ${stateCls} ${selectedRing}" title="${escapeHtml(b.title)}" aria-label="${escapeHtml(b.title)}">
        ${uiIcon(b.icon, 'w-5 h-5 shrink-0')}
      </button>
    `;
  }).join('');

  if (_selectedBadgeId) {
    window.showProfileBadgeDetail(_selectedBadgeId, true);
  }
}

window.showProfileBadgeDetail = function(badgeId, silent = false) {
  const badge = _renderedBadgesList.find(b => b.id === badgeId);
  const box = $('profileBadgeDetailBox');
  if (!badge || !box) return;

  if (!silent && _selectedBadgeId === badgeId && !box.classList.contains('hidden')) {
    _selectedBadgeId = null;
    box.classList.add('hidden');
    renderProfileBadges(window.lastUserData);
    return;
  }

  _selectedBadgeId = badgeId;
  if (!silent) {
    if (window.hapticFeedback) window.hapticFeedback('selection');
    if (typeof window.playSubtleSound === 'function') window.playSubtleSound(badge.unlocked ? 'success' : 'tap');
  }

  const iconEl = $('profileBadgeDetailIcon');
  const titleEl = $('profileBadgeDetailTitle');
  const statusEl = $('profileBadgeDetailStatus');
  const descEl = $('profileBadgeDetailDesc');

  if (iconEl) iconEl.innerHTML = uiIcon(badge.icon, 'w-4 h-4 shrink-0');
  if (titleEl) titleEl.innerText = badge.title;
  if (descEl) {
    descEl.innerText = badge.desc || '';
    descEl.classList.toggle('hidden', !badge.desc);
  }
  if (statusEl) {
    if (badge.unlocked) {
      statusEl.innerText = _appTr('کسب‌شده', 'Unlocked');
      statusEl.className = 'text-[10px] font-bold px-2 py-0.5 rounded-full shrink-0 bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30';
    } else {
      statusEl.innerText = _appTr('قفل', 'Locked');
      statusEl.className = 'text-[10px] font-bold px-2 py-0.5 rounded-full shrink-0 card-inset t-muted border border-card-border';
    }
  }
  box.classList.remove('hidden');

  if (!silent && window.lastUserData) {
    const grid = $('profileBadgesGrid');
    if (grid) {
      grid.querySelectorAll('button').forEach((btn, idx) => {
        const b = _renderedBadgesList[idx];
        btn.classList.toggle('ring-2', b && b.id === _selectedBadgeId);
        btn.classList.toggle('ring-cyan-400/70', b && b.id === _selectedBadgeId);
      });
    }
  }
};

let expiryCountdownInterval = null;

function openExpiryCountdownModal() {
  const sub = window.lastUserData?.active_sub;
  const daysLeft = sub?.days_left ?? 0;
  const expireTimestamp = sub?.expire_timestamp;
  const expireAt = sub?.expire_at;
  const expireJalali = sub?.expire_jalali;
  const trafficRemainingGb = sub?.traffic_remaining_gb ?? 0;

  const isEn = _appIsEn();
  const modalAccountName = $('modalExpiryAccountName');
  if (modalAccountName) {
    const cleanUsername = sub?.username ? String(sub.username).replace(/^@+/, '') : '';
    modalAccountName.innerHTML = cleanUsername
      ? `${_appTr('سرویس', 'Plan')} <bdi dir="ltr" class="font-sans font-bold select-all">${escapeHtml(cleanUsername)}</bdi>`
      : _appTr('اشتراک فعال شما', 'Your active subscription');
  }

  const exactDateEl = $('modalExpiryExactDate');
  if (exactDateEl) {
    const expDate = isEn && expireAt
      ? new Date(expireAt).toLocaleDateString('en-US')
      : expireJalali;
    exactDateEl.innerText = expDate ? expDate : _appTr('نامحدود / بدون انقضا', 'Unlimited / Never expires');
  }

  const allowanceEl = $('modalExpiryDailyAllowance');
  if (allowanceEl) {
    if (daysLeft > 0 && trafficRemainingGb > 0) {
      const dailyGb = (trafficRemainingGb / daysLeft).toFixed(2);
      allowanceEl.innerHTML = fmtTraffic(dailyGb, { html: true });
    } else {
      allowanceEl.innerText = _appTr('نامحدود', 'Unlimited');
    }
  }

  const paceStatusEl = $('modalExpiryPaceStatus');
  if (paceStatusEl) {
    if (daysLeft <= 3 && daysLeft > 0) {
      paceStatusEl.className = 'font-bold text-[11px] t-warn';
      paceStatusEl.innerText = _appTr('مهلت رو به پایان است', 'Expiring soon');
    } else if (daysLeft === 0) {
      paceStatusEl.className = 'font-bold text-[11px] t-danger';
      paceStatusEl.innerText = _appTr('منقضی شده', 'Expired');
    } else {
      paceStatusEl.className = 'font-bold text-[11px] t-success';
      paceStatusEl.innerText = _appTr('بهینه', 'Healthy');
    }
  }

  function tickCountdown() {
    let targetTime = null;
    if (expireTimestamp && !isNaN(expireTimestamp)) {
      targetTime = expireTimestamp * 1000;
    } else if (expireAt) {
      targetTime = new Date(expireAt).getTime();
    } else if (daysLeft > 0) {
      targetTime = Date.now() + daysLeft * 86400 * 1000;
    }

    if (!targetTime || isNaN(targetTime)) {
      if ($('countdownDays')) $('countdownDays').innerText = '∞';
      if ($('countdownHours')) $('countdownHours').innerText = '∞';
      if ($('countdownMinutes')) $('countdownMinutes').innerText = '∞';
      if ($('countdownSeconds')) $('countdownSeconds').innerText = '∞';
      return;
    }

    const diff = targetTime - Date.now();
    if (diff <= 0) {
      if ($('countdownDays')) $('countdownDays').innerText = '00';
      if ($('countdownHours')) $('countdownHours').innerText = '00';
      if ($('countdownMinutes')) $('countdownMinutes').innerText = '00';
      if ($('countdownSeconds')) $('countdownSeconds').innerText = '00';
      if (expiryCountdownInterval) clearInterval(expiryCountdownInterval);
      return;
    }

    const d = Math.floor(diff / (1000 * 60 * 60 * 24));
    const h = Math.floor((diff / (1000 * 60 * 60)) % 24);
    const m = Math.floor((diff / (1000 * 60)) % 60);
    const s = Math.floor((diff / 1000) % 60);

    const pad = n => String(n).padStart(2, '0');
    if ($('countdownDays')) $('countdownDays').innerText = pad(d);
    if ($('countdownHours')) $('countdownHours').innerText = pad(h);
    if ($('countdownMinutes')) $('countdownMinutes').innerText = pad(m);
    if ($('countdownSeconds')) $('countdownSeconds').innerText = pad(s);
  }

  tickCountdown();
  if (expiryCountdownInterval) clearInterval(expiryCountdownInterval);
  expiryCountdownInterval = setInterval(tickCountdown, 1000);

  openModal('expiryCountdownModal');
  hapticFeedback('selection');
}

function closeExpiryCountdownModal() {
  if (expiryCountdownInterval) {
    clearInterval(expiryCountdownInterval);
    expiryCountdownInterval = null;
  }
  closeModal('expiryCountdownModal');
}

window.openExpiryCountdownModal = openExpiryCountdownModal;
window.closeExpiryCountdownModal = closeExpiryCountdownModal;

function openTutorialModal() {
  const modal = $('tutorialModal');
  if (!modal) return;

  renderTutorialApps(detectUserOS());
  markTutorialAppsSeen();
  openModal('tutorialModal');
  syncTelegramBackButton();
  hapticFeedback('selection');
}

function setupTutorialModal() {
  document.querySelectorAll('.tutorial-os-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      const os = tab.getAttribute('data-os');
      if (os) {
        renderTutorialApps(os);
        hapticFeedback('selection');
      }
    });
  });

  $('closeTutorialModalBtn')?.addEventListener('click', () => {
    closeModal('tutorialModal');
    syncTelegramBackButton();
  });

  $('tutorialCopySubBtn')?.addEventListener('click', async () => {
    const url = getSubUrl();
    if (!url) return;
    await copyToClipboard(url, _appTr('📋 لینک اشتراک با موفقیت در کلیپ‌بورد کپی شد.', '📋 Subscription link copied to clipboard.'));
    hapticFeedback('success');
  });

  const modal = $('tutorialModal');
  modal?.addEventListener('click', (e) => {
    if (e.target === modal) {
      closeModal('tutorialModal');
      syncTelegramBackButton();
    }
  });

  $('openTutorialModalBtn')?.addEventListener('click', openTutorialModal);
  window.openTutorialModal = openTutorialModal;
}

// 8. Dark / Light Mode Toggle
function setupThemeToggle() {
  const themeToggle = $('themeToggle');
  const themeIcon = $('themeIcon');

  const getInitialUserTheme = () => {
    const saved = localStorage.getItem('remna_user_theme');
    if (saved) return saved === 'dark';
    if (window.Telegram?.WebApp?.colorScheme) {
      return window.Telegram.WebApp.colorScheme === 'dark';
    }
    return !(window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches);
  };

  let isDark = getInitialUserTheme();

  const applyTheme = () => {
    if (isDark) {
      document.documentElement.classList.remove('theme-light');
      document.documentElement.classList.add('dark');
      if (themeIcon) themeIcon.innerHTML = `<img src="/static/img/icons/sun.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 transition" alt="${_appTr('تم روشن', 'Light theme')}" width="16" height="16" />`;
    } else {
      document.documentElement.classList.remove('dark');
      document.documentElement.classList.add('theme-light');
      if (themeIcon) themeIcon.innerHTML = `<img src="/static/img/icons/moon.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 transition" alt="${_appTr('تم تاریک', 'Dark theme')}" width="16" height="16" />`;
    }
    if (typeof window.syncTelegramChromeColors === 'function') {
      window.syncTelegramChromeColors(!isDark);
    }
    window.syncTelegramThemeParams?.();

    const speedModal = $('speedTestModal');
    if (speedModal) {
      speedModal.style.backgroundColor = '';
    }

    // Defer chart updates asynchronously so UI theme transition is 100% instantaneous & 60+ FPS
    setTimeout(() => {
      const curIsLight = !isDark;
      const chartTokens = typeof getChartThemeTokens === 'function' ? getChartThemeTokens(curIsLight) : null;
      const curTextColor = chartTokens ? chartTokens.legend : (curIsLight ? '#0f172a' : '#e2e8f0');
      const curTickColor = chartTokens ? chartTokens.tick : (curIsLight ? '#475569' : '#94a3b8');
      const curGridColor = chartTokens ? chartTokens.grid : (curIsLight ? 'rgba(148, 163, 184, 0.28)' : 'rgba(148, 163, 184, 0.14)');

      if (typeof Chart !== 'undefined') {
        Chart.defaults.color = curTickColor;
      }

      if (window.chartInstances) {
        Object.values(window.chartInstances).forEach(chart => {
          if (!chart) return;
          if (chart.options?.plugins?.legend?.labels) {
            chart.options.plugins.legend.labels.color = curTextColor;
          }
          if (chart.legend?.legendItems) {
            chart.legend.legendItems.forEach(item => {
              item.fontColor = curTextColor;
              item.color = curTextColor;
            });
          }
          if (chart.options?.scales) {
            if (chart.options.scales.x?.ticks) chart.options.scales.x.ticks.color = curTickColor;
            if (chart.options.scales.y?.ticks) chart.options.scales.y.ticks.color = curTickColor;
            if (chart.options.scales.y?.grid) chart.options.scales.y.grid.color = curGridColor;
            if (chart.options.scales.x?.grid) chart.options.scales.x.grid.color = curGridColor;
          }
          try { chart.update('none'); } catch(e) {}
        });
      }

      if (isTabVisible('tab-reports')) {
        if (typeof renderReportsCharts === 'function') {
          renderReportsCharts();
        }
      } else {
        _dirtyTabs.reports = true;
      }
    }, 60);
  };

  applyTheme();

  try {
    window.Telegram?.WebApp?.onEvent('themeChanged', () => {
      if (!localStorage.getItem('remna_user_theme')) {
        isDark = window.Telegram.WebApp.colorScheme === 'dark';
        applyTheme();
      }
    });
  } catch(e) {}

  themeToggle?.addEventListener('click', () => {
    isDark = !isDark;
    localStorage.setItem('remna_user_theme', isDark ? 'dark' : 'light');

    if (themeIcon) {
      themeIcon.style.transition = 'transform 180ms cubic-bezier(0.16, 1, 0.3, 1)';
      themeIcon.style.transform = 'scale(0.75) rotate(25deg)';
      requestAnimationFrame(() => {
        applyTheme();
        themeIcon.style.transform = 'scale(1) rotate(0deg)';
      });
    } else {
      applyTheme();
    }

    if (window.hapticFeedback) window.hapticFeedback('impact');
    if (typeof window.playSubtleSound === 'function') window.playSubtleSound('light');
  });
}

// 10. Support Chat Center
function setupSupportChat() {
  const openSupportBtn = $('openSupportBtn');
  const closeSupportChatBtn = $('closeSupportChatBtn');
  const chatInput = $('chatInput');
  const sendMessageBtn = $('sendMessageBtn');
  const dynamicChatContainer = $('dynamicChatContainer');
  const chatMessages = $('chatMessages');
  const chatLoadingState = $('chatLoadingState');
  const chatEmptyState = $('chatEmptyState');

  let pollInterval = null;
  let lastMessageCount = 0;

  function renderMessageItem(msg) {
    const isUser = msg.sender === 'user';
    const timeStr = msg.created_at ? toEnglishDigits(msg.created_at) : '';
    const safeText = escapeHtml(msg.text || '').replace(/\n/g, '<br/>');

    const bubble = document.createElement('div');
    if (isUser) {
      bubble.className = 'self-start ml-auto mr-0 max-w-[85%] animate-fadeIn';
      bubble.innerHTML = `
        <div class="chat-user-bubble chat-bubble-user rounded-2xl rounded-tr-none p-2.5 leading-relaxed shadow-sm text-right">
          ${safeText}
          <span class="text-[11px] text-blue-500 dark:text-blue-300 block text-left mt-1 font-sans" dir="ltr">${timeStr}</span>
        </div>
      `;
    } else {
      bubble.className = 'self-end mr-auto ml-0 max-w-[85%] flex items-start gap-2 animate-fadeIn';
      bubble.innerHTML = `
        <div class="w-6 h-6 rounded-full bg-emerald-600 flex items-center justify-center shrink-0 text-white mt-0.5 shadow-sm">${uiIcon('support', 'w-3.5 h-3.5 icon-white')}</div>
        <div class="chat-admin-bubble chat-bubble-admin rounded-2xl rounded-tl-none p-2.5 leading-relaxed shadow-md text-right">
          ${safeText}
          <span class="text-[11px] t-muted block text-left mt-1 font-sans" dir="ltr">${timeStr}</span>
        </div>
      `;
    }
    return bubble;
  }

  async function loadChatMessages(isSilent = false) {
    try {
      if (!isSilent && chatLoadingState) {
        chatLoadingState.classList.remove('hidden');
      }
      const res = await window.api.getSupportMessages();
      if (chatLoadingState) chatLoadingState.classList.add('hidden');

      if (res.ok) {
        const messages = res.messages || [];
        if (messages.length === 0) {
          if (chatEmptyState) chatEmptyState.classList.remove('hidden');
          if (dynamicChatContainer) dynamicChatContainer.innerHTML = '';
          lastMessageCount = 0;
        } else {
          if (chatEmptyState) chatEmptyState.classList.add('hidden');
          if (messages.length !== lastMessageCount || !isSilent) {
            if (dynamicChatContainer) {
              dynamicChatContainer.innerHTML = '';
              messages.forEach(m => dynamicChatContainer.appendChild(renderMessageItem(m)));
            }
            lastMessageCount = messages.length;
            if (chatMessages) chatMessages.scrollTop = chatMessages.scrollHeight;
          }
        }
      }
    } catch (err) {
      if (chatLoadingState) chatLoadingState.classList.add('hidden');
    }
  }

  function startPolling() {
    loadChatMessages(false);
    if (pollInterval) clearInterval(pollInterval);
    pollInterval = setInterval(() => {
      const modal = $('supportChatModal');
      if (modal && !modal.classList.contains('hidden')) {
        loadChatMessages(true);
      } else {
        clearInterval(pollInterval);
        pollInterval = null;
      }
    }, 4000);
  }

  function stopPolling() {
    if (pollInterval) {
      clearInterval(pollInterval);
      pollInterval = null;
    }
  }

  openSupportBtn?.addEventListener('click', () => {
    openModal('supportChatModal');
    startPolling();
  });

  closeSupportChatBtn?.addEventListener('click', () => {
    stopPolling();
    closeModal('supportChatModal');
  });

  async function handleSendMessage(text) {
    if (!text || !text.trim()) return;
    const cleanText = text.trim();
    if (chatInput) chatInput.value = '';

    if (chatEmptyState) chatEmptyState.classList.add('hidden');
    const tempMsg = {
      sender: 'user',
      text: cleanText,
      created_at: new Date().toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit' }),
    };
    dynamicChatContainer?.appendChild(renderMessageItem(tempMsg));
    lastMessageCount += 1;
    if (chatMessages) chatMessages.scrollTop = chatMessages.scrollHeight;

    try {
      const res = await window.api.sendSupportMessage(cleanText);
      if (!res.ok) {
        showToast(`❌ ${res.error || _appTr('خطا در ارسال پیام', 'Failed to send message')}`);
      } else {
        hapticFeedback('success');
      }
    } catch (e) {
      showToast(_appTr('خطا در ارسال پیام به سرور.', 'Failed to send message to server.'));
    }
  }

  sendMessageBtn?.addEventListener('click', () => handleSendMessage(chatInput?.value));
  chatInput?.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') handleSendMessage(chatInput?.value);
  });

  document.querySelectorAll('.quick-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      handleSendMessage(chip.innerText.replace(/^[^\w\s\u0600-\u06FF]+/, '').trim());
    });
  });
}

// 11. Telegram WebApp SDK Lifecycle & BackButton
const tg = window.Telegram?.WebApp;

// Single source of truth for modal ids used by the Telegram BackButton sync
const APP_MODAL_IDS = [
  'revokeModal', 'switchAccountModal', 'activeSessionsModal',
  'topupModal', 'walletCurrencyModal', 'luckyWheelModal', 'storyCardModal',
  'supportChatModal', 'purchaseSuccessModal',
  'qrModal', 'checkoutConfirmModal', 'configsModal', 'tutorialModal',
  'shopGuidanceModal', 'speedTestModal', 'wheelResultModal',
  'speedResultsModal', 'birthdayModal', 'alertThresholdModal',
  'expiryCountdownModal', 'birthdayCountdownModal', 'membershipModal', 'giftModal',
  'giftServiceSelectModal', 'invoiceModal', 'loyaltyModal', 'killAllSessionsModal', 'killSingleDeviceModal',
  'walletTransferModal', 'weeklyQuestsModal',
];

function applyUserTopPadding() {
  if (typeof window.updateTopPadding === 'function') {
    window.updateTopPadding('topHeaderBar');
  } else {
    const topBar = $('topHeaderBar');
    if (!topBar) return;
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
  }
}

function syncTelegramBackButton() {
  if (!tg?.BackButton) return;
  const modalIds = APP_MODAL_IDS;
  const hasOpenModal = modalIds.some(id => {
    const el = $(id);
    return el && !el.classList.contains('hidden');
  });

  const qr = $('qrContainer');
  const hasOpenQr = qr && !qr.classList.contains('hidden');

  const activeTabBtn = document.querySelector('.nav-btn.is-active, .nav-btn[aria-selected="true"], .nav-btn.text-blue-400');
  const activeTab = activeTabBtn?.getAttribute('data-tab');
  const isSubTab = activeTab && activeTab !== 'tab-dashboard';

  if (hasOpenModal || hasOpenQr || isSubTab) {
    tg.BackButton.show();
  } else {
    tg.BackButton.hide();
  }
}

function setupTelegramSDK() {
  if (tg) {
    try {
      tg.ready();
      tg.expand();
      if (tg.disableVerticalSwipes) tg.disableVerticalSwipes();
      const curLight = document.documentElement.classList.contains('theme-light');
      if (typeof window.syncTelegramChromeColors === 'function') {
        window.syncTelegramChromeColors(curLight, tg);
      } else {
        if (tg.setHeaderColor) tg.setHeaderColor(curLight ? '#ffffff' : '#111a2e');
        if (tg.setBackgroundColor) tg.setBackgroundColor(curLight ? '#f1f5f9' : '#0c1220');
      }
      window.syncTelegramThemeParams?.(tg);
    } catch (e) {}

    applyUserTopPadding();
    try {
      if (tg.onEvent) {
        tg.onEvent('contentSafeAreaChanged', applyUserTopPadding);
        tg.onEvent('safeAreaChanged', applyUserTopPadding);
        tg.onEvent('viewportChanged', () => {
          applyUserTopPadding();
          window.syncTelegramThemeParams?.(tg);
        });
        tg.onEvent('themeChanged', () => window.syncTelegramThemeParams?.(tg));
      }
    } catch (e) {}

    if (tg.initData) {
      $('closeBtn')?.classList.add('hidden');
    }

    if (tg.BackButton) {
      tg.BackButton.onClick(() => {
        const topEl = typeof window.getTopOpenModal === 'function' ? window.getTopOpenModal(APP_MODAL_IDS) : null;
        if (topEl) {
          if (topEl.id === 'revokeModal') {
            $('cancelRevokeBtn')?.click();
          } else {
            const closeBtn = topEl.querySelector('.modal-close-btn');
            if (closeBtn && typeof closeBtn.click === 'function') {
              closeBtn.click();
            } else if (typeof window.closeModal === 'function' && topEl.id) {
              window.closeModal(topEl.id);
            } else {
              topEl.classList.add('hidden');
            }
          }
          syncTelegramBackButton();
          return;
        }
        const qr = $('qrContainer');
        if (qr && !qr.classList.contains('hidden')) {
          qr.classList.add('hidden');
          const qrToggle = $('qrToggleBtn');
          if (qrToggle) qrToggle.innerHTML = '<span class="text-sm">📷</span>';
          syncTelegramBackButton();
          return;
        }

        const dashBtn = document.querySelector('.nav-btn[data-tab="tab-dashboard"]');
        dashBtn?.click();
      });

      const observedModalIds = [...APP_MODAL_IDS, 'qrContainer'];
      observedModalIds.forEach(id => {
        const el = $(id);
        if (el) {
          const obs = new MutationObserver(() => syncTelegramBackButton());
          obs.observe(el, { attributes: true, attributeFilter: ['class'] });
        }
      });
      syncTelegramBackButton();
    }

    $('closeBtn')?.addEventListener('click', () => {
      if (tg) tg.close();
      else showToast(_appTr('این دکمه در تلگرام واقعی، پنجره مینی‌اپ را می‌بندد.', 'This button closes the Mini App inside Telegram.'));
    });
  } else {
    applyUserTopPadding();
  }
}

// 12. Multi-Account Switcher
function setupAccountSwitcher() {
  const switchAccountModal = $('switchAccountModal');
  const switchAccountBtn = $('switchAccountBtn');
  const closeSwitchAccountBtn = $('closeSwitchAccountBtn');
  const switchAccountList = $('switchAccountList');

  switchAccountBtn?.addEventListener('click', () => {
    const accounts = window.lastUserData?.accounts || [];
    if (!switchAccountList) return;
    switchAccountList.innerHTML = accounts.map(acc => {
      const usedStr = fmtTraffic(acc.used_gb, { html: false });
      const totalStr = acc.total_gb > 0 ? fmtTraffic(acc.total_gb, { html: false }) : _appTr('نامحدود', 'Unlimited');
      return `
      <button class="select-acc-item w-full p-2.5 rounded-xl border ${acc.is_active ? 'border-blue-500 bg-transparent' : 'border-card-border bg-transparent hover:border-cyan-500/40'} text-start flex items-center justify-between gap-2 transition" data-id="${acc.id}">
        <div class="min-w-0 flex-1 text-start">
          <div class="font-bold t-main text-xs flex items-center gap-1.5">
            <span>👤</span> <span class="truncate">${escapeHtml(acc.username || '')}</span>
          </div>
          <div class="text-[11px] t-muted mt-0.5 text-start"><span class="font-sans num-bidi" dir="ltr">${usedStr} / ${totalStr}</span></div>
        </div>
        ${acc.is_active ? `<span class="text-xs text-blue-600 dark:text-blue-400 font-bold bg-blue-500/10 px-2 py-0.5 rounded-full border border-blue-500/30 inline-flex items-center gap-1 shrink-0"><img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 inline-block" width="14" height="14" alt="" /><span>${_appTr('فعال', 'Active')}</span></span>` : `<span class="text-xs t-muted bg-transparent border border-card-border px-2 py-0.5 rounded-full shrink-0">${_appTr('انتخاب', 'Select')}</span>`}
      </button>
    `;
    }).join('');

    document.querySelectorAll('.select-acc-item').forEach(btn => {
      btn.addEventListener('click', () => {
        const accId = btn.getAttribute('data-id');
        window.currentAccountId = accId;
        closeModal('switchAccountModal');
        syncUserDataWithApi(accId);
        showToast(_appTr('🔄 اکانت فعال تغییر یافت.', '🔄 Active account switched.'));
      });
    });

    openModal('switchAccountModal');
  });

  closeSwitchAccountBtn?.addEventListener('click', () => {
    closeModal('switchAccountModal');
  });
}

// 13. Profile Switches & Actions
function setupProfileHandlers() {
  $('langFaBtn')?.addEventListener('click', () => changeAppLanguage('fa'));
  $('langEnBtn')?.addEventListener('click', () => changeAppLanguage('en'));

  async function changeAppLanguage(lang) {
    try {
      const res = await window.api.changeLanguage(lang);
      if (res && res.ok) {
        const targetLang = res.language || lang;
        const appliedLang = window.applyAppLocale ? window.applyAppLocale(targetLang) : targetLang;
        try {
          localStorage.setItem('user_wallet_currency', appliedLang === 'fa' ? 'toman' : 'ton');
          localStorage.removeItem('user_wallet_currency_manual');
        } catch (_) {}
        if (window.lastUserData) {
          window.lastUserData.user = window.lastUserData.user || {};
          window.lastUserData.user.language = appliedLang;
          try { saveUserCache(window.lastUserData); } catch (_) {}
        }
        if (window.lastUserData && typeof hydrateUserInterface === 'function') {
          try { hydrateUserInterface(window.lastUserData); } catch (_) {}
        }
        if (typeof window.applyUserWalletCardColor === 'function') {
          try { window.applyUserWalletCardColor(); } catch (_) {}
        }
        if (typeof window.syncAllCurrencyViews === 'function') {
          try { window.syncAllCurrencyViews(); } catch (_) {}
        }
        if (typeof window.renderUserWalletCard === 'function') {
          try { window.renderUserWalletCard(); } catch (_) {}
        }
        if (isTabVisible('tab-wallet')) {
          _syncWalletTabIfDirty(true);
        } else {
          _dirtyTabs.wallet = true;
        }
        if (isTabVisible('tab-shop')) {
          _syncShopTabIfDirty(true);
        } else {
          _dirtyTabs.shop = true;
        }
        if (isTabVisible('tab-reports')) {
          _syncReportsTabIfDirty(true);
        } else {
          _dirtyTabs.reports = true;
        }
        if (typeof window.renderEngagementFeatures === 'function' && window.lastUserData) {
          window.renderEngagementFeatures(window.lastUserData);
        }
        showToast(appliedLang === 'en' ? '✅ Language changed to English.' : '✅ زبان به فارسی تغییر یافت.', 'success');
        await syncUserDataWithApi(window.currentAccountId, { refresh: true });
        if (typeof window.applyAppLocale === 'function') {
          try { window.applyAppLocale(appliedLang); } catch (_) {}
        }
        if (isTabVisible('tab-reports')) {
          if (typeof cachedPeakHoursSub !== 'undefined' && cachedPeakHoursSub && typeof updateUserPeakHoursView === 'function') {
            try { updateUserPeakHoursView(cachedPeakHoursSub); } catch (_) {}
          }
          _syncReportsTabIfDirty(true);
        } else {
          _dirtyTabs.reports = true;
        }
      } else {
        showToast(window.t ? window.t('lang_save_error', '❌ خطا در ذخیره تنظیمات زبان.') : '❌ خطا در ذخیره تنظیمات زبان.', 'error');
      }
    } catch (e) {
      showToast(window.t ? window.t('lang_save_error', '❌ خطا در ذخیره تنظیمات زبان.') : '❌ خطا در ذخیره تنظیمات زبان.', 'error');
    }
  }

  $('copyProfileIdBtn')?.addEventListener('click', () => {
    const idVal = $('profileTelegramId')?.innerText;
    if (idVal && idVal !== '--') {
      copyToClipboard(idVal, _appTr('📋 شناسه عددی تلگرام در کلیپ‌بورد کپی شد.', '📋 Telegram ID copied to clipboard.'));
    }
  });

  $('copyProfileRefBtn')?.addEventListener('click', () => {
    const refVal = $('profileRefCode')?.innerText;
    if (refVal && refVal !== '--') {
      copyToClipboard(refVal, _appTr('📋 کد معرف در کلیپ‌بورد کپی شد.', '📋 Referral code copied to clipboard.'));
    }
  });

  $('gotoShopFromWallet')?.addEventListener('click', () => {
    const shopNav = document.querySelector('.nav-btn[data-tab="tab-shop"]');
    shopNav?.click();
  });

  // Referral Link Copy & Share Actions
  $('copyReferralLinkBtn')?.addEventListener('click', async () => {
    const link = $('profileReferralLinkInput')?.value || '';
    if (link && !link.includes('در حال') && !link.includes('Loading')) {
      await copyToClipboard(link, _appTr('📋 لینک اختصاصی دعوت با موفقیت کپی شد.', '📋 Referral link copied to clipboard.'));
      hapticFeedback('success');
    }
  });

  $('shareReferralLinkBtn')?.addEventListener('click', () => {
    const link = $('profileReferralLinkInput')?.value || '';
    const lastData = window.lastUserData || {};
    const botName = lastData.bot_username ? `@${lastData.bot_username}` : '';
    const hasTrial = Boolean(lastData.trial_enabled);
    const hasRewardOrComm = Number(lastData.referral_reward_gb ?? 0) > 0 || Number(lastData.referral_commission_percent ?? 0) > 0;
    const secondLine = _appIsEn()
      ? (hasTrial
          ? 'Sign up and claim your free trial account!'
          : (hasRewardOrComm ? 'Join with this invite link for high-speed VPN access!' : 'Open the bot to view plans and get your subscription!'))
      : (hasTrial
          ? 'ثبت‌نام کنید و اکانت تست رایگان دریافت کنید!'
          : (hasRewardOrComm ? 'با این لینک اختصاصی عضو شوید و اشتراک پرسرعت تهیه کنید!' : 'برای مشاهده تعرفه‌ها و خرید اشتراک وارد ربات شوید!'));
    const shareText = `${_appTr('🚀 اتصال پرسرعت و پایدار', '🚀 Fast & reliable VPN')} ${botName}\n${secondLine}`.trim();
    const shareUrl = `https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(shareText)}`;
    try {
      if (window.Telegram?.WebApp?.openTelegramLink) {
        window.Telegram.WebApp.openTelegramLink(shareUrl);
      } else {
        window.openExternalUrl ? window.openExternalUrl(shareUrl) : window.open(shareUrl, '_blank', 'noopener,noreferrer');
      }
    } catch (e) {
      window.openExternalUrl ? window.openExternalUrl(shareUrl) : window.open(shareUrl, '_blank', 'noopener,noreferrer');
    }
    hapticFeedback('impact');
  });
}

function resetActiveSubAnalytics() {
  // 1. Destroy all charts to prevent ghost/dummy rendering
  ['repDailyChartCanvas', 'repNightlyChartCanvas', 'repWeeklyChartCanvas', 'repMonthlyChartCanvas', 'repPeakHoursChartCanvas', 'repPeakHoursBarCanvas', 'userLeaderboardChartCanvas'].forEach(id => {
    if (window.chartInstances && window.chartInstances[id]) {
      try { window.chartInstances[id].destroy(); } catch(e) {}
      delete window.chartInstances[id];
    }
  });

  // 2. Hide canvases and display clean empty states on daily, nightly, weekly & monthly cards
  const dailyCanvas = $('repDailyChartCanvas');
  const dailyEmpty = $('repDailyEmptyState');
  if (dailyCanvas) dailyCanvas.classList.add('hidden');
  if (dailyEmpty) dailyEmpty.classList.remove('hidden');

  const nightlyCanvas = $('repNightlyChartCanvas');
  const nightlyEmpty = $('repNightlyEmptyState');
  if (nightlyCanvas) nightlyCanvas.classList.add('hidden');
  if (nightlyEmpty) nightlyEmpty.classList.remove('hidden');

  const weeklyCanvas = $('repWeeklyChartCanvas');
  const weeklyEmpty = $('repWeeklyEmptyState');
  if (weeklyCanvas) weeklyCanvas.classList.add('hidden');
  if (weeklyEmpty) weeklyEmpty.classList.remove('hidden');

  const monthlyCanvas = $('repMonthlyChartCanvas');
  const monthlyEmpty = $('repMonthlyEmptyState');
  if (monthlyCanvas) monthlyCanvas.classList.add('hidden');
  if (monthlyEmpty) monthlyEmpty.classList.remove('hidden');

  const canvasEl = $('repPeakHoursChartCanvas');
  const emptyStateEl = $('repPeakHoursEmptyState');
  const peakBadge = $('repPeakHourBadge');
  const barContainer = $('repPeakHoursBarContainer');
  if (canvasEl) {
    canvasEl.classList.add('hidden');
    canvasEl.style.display = 'none';
  }
  if (barContainer) barContainer.classList.add('hidden');
  if (emptyStateEl) emptyStateEl.classList.remove('hidden');
  if (peakBadge) peakBadge.innerText = _appTr('بدون داده', 'No data');
  if (window.chartInstances) {
    if (window.chartInstances['repPeakHoursChartCanvas']) {
      try { window.chartInstances['repPeakHoursChartCanvas'].destroy(); } catch (e) {}
      delete window.chartInstances['repPeakHoursChartCanvas'];
    }
    if (window.chartInstances['repPeakHoursBarCanvas']) {
      try { window.chartInstances['repPeakHoursBarCanvas'].destroy(); } catch (e) {}
      delete window.chartInstances['repPeakHoursBarCanvas'];
    }
  }

  const repSessionsBadge = $('reportsSessionsBadge');
  if (repSessionsBadge) {
    repSessionsBadge.dir = _appIsEn() ? 'ltr' : 'rtl';
    repSessionsBadge.innerText = _appTr('0 دستگاه', '0 devices');
  }

  const devContainer = $('activeDevicesContainer');
  if (devContainer) {
    devContainer.innerHTML = `
      <div class="card-inset p-4 rounded-2xl border border-card-border text-center text-xs t-muted">
        <span>${_appTr('📱 در حال حاضر هیچ اشتراک یا دستگاه فعالی روی حساب شما وجود ندارد.', '📱 No active subscription or online device found on your account.')}</span>
      </div>
    `;
  }

  // Clear report breakdown containers from 'در حال دریافت داده‌ها...'
  ['repNightlyNodesContainer', 'repWeeklyNodesContainer', 'repMonthlyNodesContainer'].forEach(id => {
    const el = $(id);
    if (el) {
      el.innerHTML = `<div class="col-span-2 text-center py-3 t-muted text-xs">${_appTr('اشتراک فعالی برای نمایش آمار وجود ندارد.', 'No active subscription to display statistics.')}</div>`;
    }
  });

  const repNightlyTotal = $('repNightlyTotal');
  if (repNightlyTotal) repNightlyTotal.innerText = '0 GB';
  const repNightlyUsed = $('repNightlyUsed');
  if (repNightlyUsed) repNightlyUsed.innerText = '0 GB';
  const repNightlyRemain = $('repNightlyRemain');
  if (repNightlyRemain) repNightlyRemain.innerText = '0 GB';
  const repNightlyYesterday = $('repNightlyYesterday');
  if (repNightlyYesterday) repNightlyYesterday.innerText = '0 GB';
  const repNightlyExpire = $('repNightlyExpire');
  if (repNightlyExpire) repNightlyExpire.innerText = _appTr('غیرفعال', 'Inactive');
  const repWeeklyTotal = $('repWeeklyTotal');
  if (repWeeklyTotal) repWeeklyTotal.innerText = '0 GB';
  const repWeeklyBusiest = $('repWeeklyBusiest');
  if (repWeeklyBusiest) repWeeklyBusiest.innerText = '—';
  const repMonthlyTotal = $('repMonthlyTotal');
  if (repMonthlyTotal) repMonthlyTotal.innerText = '0 GB';
  currentMonthlyIndex = 0;
  const repMonthlyCurrentLabel = $('repMonthlyCurrentLabel');
  if (repMonthlyCurrentLabel) repMonthlyCurrentLabel.innerText = '—';
  const repMonthlyPeriodBadge = $('repMonthlyPeriodBadge');
  if (repMonthlyPeriodBadge) repMonthlyPeriodBadge.innerText = _appTr('ماه جاری', 'Current month');
  const prevMonthBtn = $('repMonthPrevBtn');
  const nextMonthBtn = $('repMonthNextBtn');
  if (prevMonthBtn) {
    prevMonthBtn.disabled = true;
    prevMonthBtn.classList.add('opacity-40', 'cursor-not-allowed');
  }
  if (nextMonthBtn) {
    nextMonthBtn.disabled = true;
    nextMonthBtn.classList.add('opacity-40', 'cursor-not-allowed');
  }

  // 3. Reset Burn Rate & Analytics
  const speedBadge = document.getElementById('repBurnSpeedBadge');
  if (speedBadge) speedBadge.innerText = _appTr('غیرفعال', 'Inactive');
  const avgDailyEl = document.getElementById('repBurnAvgDaily');
  if (avgDailyEl) avgDailyEl.innerText = '0 GB';
  const projectedDaysEl = document.getElementById('repBurnProjectedDays');
  if (projectedDaysEl) {
    projectedDaysEl.innerText = '—';
    projectedDaysEl.className = 'font-sans text-slate-400 text-xs';
  }
  const analysisTextEl = document.getElementById('repBurnAnalysisText');
  if (analysisTextEl) analysisTextEl.innerText = _appTr('اشتراک فعالی برای تحلیل الگوی مصرف ثبت نشده است.', 'No active subscription found to analyze usage patterns.');
  const statusIconEl = document.getElementById('repBurnStatusIcon');
  if (statusIconEl) statusIconEl.innerText = 'ℹ️';
  const analysisBox = document.getElementById('repBurnAnalysisBox');
  if (analysisBox) analysisBox.className = 'p-2 rounded-xl text-xs t-muted flex items-start gap-2 bg-transparent border-0';

  ['periodDawnVal', 'periodMorningVal', 'periodAfternoonVal', 'periodNightVal',
   'repDailyPeriodDawnVal', 'repDailyPeriodMornVal', 'repDailyPeriodAftVal', 'repDailyPeriodNgtVal',
   'repNightlyPeriodDawnVal', 'repNightlyPeriodMornVal', 'repNightlyPeriodAftVal', 'repNightlyPeriodNgtVal'
  ].forEach(id => { const el = $(id); if (el) el.innerText = '0.00 GB'; });

  ['periodDawnPercent', 'periodMorningPercent', 'periodAfternoonPercent', 'periodNightPercent',
   'repDailyPeriodDawnPct', 'repDailyPeriodMornPct', 'repDailyPeriodAftPct', 'repDailyPeriodNgtPct',
   'repNightlyPeriodDawnPct', 'repNightlyPeriodMornPct', 'repNightlyPeriodAftPct', 'repNightlyPeriodNgtPct'
  ].forEach(id => { const el = $(id); if (el) el.innerText = '0%'; });

  const countryCanvas = $('repCountryChartCanvas');
  const countryEmpty = $('repCountryEmptyState');
  if (countryCanvas) countryCanvas.classList.add('hidden');
  if (countryEmpty) countryEmpty.classList.remove('hidden');

  const devCanvas = $('repDeviceChartCanvas');
  const devEmpty = $('repDeviceEmptyState');
  if (devCanvas) devCanvas.classList.add('hidden');
  if (devEmpty) devEmpty.classList.remove('hidden');
}
window.resetActiveSubAnalytics = resetActiveSubAnalytics;

// 14. Active Subscription Analytics Visualizers
let currentUserPeakHoursMode = 'today';
let cachedPeakHoursSub = null;

function formatSinglePeakHour(rawPeak, labels24, dataArr, limitLen = null) {
  if (Array.isArray(dataArr) && dataArr.length > 0) {
    const end = limitLen !== null ? Math.min(dataArr.length, limitLen + 1) : dataArr.length;
    let bestIdx = 0;
    let bestVal = -1;
    for (let i = 0; i < end; i++) {
      const v = Number(dataArr[i]) || 0;
      if (v > bestVal) {
        bestVal = v;
        bestIdx = i;
      }
    }
    if (bestVal > 0 && labels24?.[bestIdx]) {
      return toEnglishDigits(String(labels24[bestIdx]));
    }
  }
  if (!rawPeak) return '';
  const clean = toEnglishDigits(String(rawPeak).trim());
  const firstMatch = clean.match(/\d{2}:\d{2}/);
  return firstMatch ? firstMatch[0] : clean;
}

function updateUserPeakHoursView(sub) {
  if (!sub) return;
  cachedPeakHoursSub = sub;

  const yBtn = $('repPeakModeYesterdayBtn');
  const tBtn = $('repPeakModeTodayBtn');
  const cBtn = $('repPeakModeCompareBtn');
  const activeCls = 'py-1 px-2 rounded-lg font-bold text-[11px] bg-amber-500 text-slate-950 shadow-sm transition';
  const inactiveCls = 'py-1 px-2 rounded-lg font-medium text-[11px] t-muted hover:t-main bg-transparent transition';
  if (yBtn) yBtn.className = currentUserPeakHoursMode === 'yesterday' ? activeCls : inactiveCls;
  if (tBtn) tBtn.className = currentUserPeakHoursMode === 'today' ? activeCls : inactiveCls;
  if (cBtn) cBtn.className = currentUserPeakHoursMode === 'compare' ? activeCls : inactiveCls;

  const canvasEl = $('repPeakHoursChartCanvas');
  const emptyStateEl = $('repPeakHoursEmptyState');
  const peakBadge = $('repPeakHourBadge');
  const barContainer = $('repPeakHoursBarContainer');

  const labels12 = sub.hourly_usage?.labels || [
    '00-02','02-04','04-06','06-08','08-10','10-12',
    '12-14','14-16','16-18','18-20','20-22','22-24'
  ];
  const labels24 = sub.hourly_usage?.hourly_labels_24 || Array.from({ length: 24 }, (_, h) => `${String(h).padStart(2, '0')}:00`);
  const today12 = sub.hourly_usage?.data || Array(12).fill(0);
  const yest12 = sub.yesterday_hourly_usage?.data || Array(12).fill(0);
  const today24 = sub.hourly_usage?.hourly_data_24 || today12.flatMap(v => [Number(v) / 2, Number(v) / 2]);
  const yest24 = sub.yesterday_hourly_usage?.hourly_data_24 || yest12.flatMap(v => [Number(v) / 2, Number(v) / 2]);
  const currHour = Number.isInteger(sub.hourly_usage?.current_hour) ? sub.hourly_usage.current_hour : 23;

  let plotLabels = labels24;
  let plotData = today24;
  let barData = today12;
  let barLabels = labels12;
  let peakHour = null;
  let extraOpts = {};

  if (currentUserPeakHoursMode === 'yesterday') {
    plotLabels = sub.yesterday_hourly_usage?.hourly_labels_24 || labels24;
    plotData = yest24;
    barData = yest12;
    peakHour = formatSinglePeakHour(sub.yesterday_hourly_usage?.peak_hour, plotLabels, plotData, 23);
  } else if (currentUserPeakHoursMode === 'compare') {
    // Continuous rolling 24h timeline: yesterday (currHour+1..23) -> today (0..currHour).
    // As each new hour arrives, today's hour replaces that hour from yesterday cleanly.
    const todayCount = Math.min(24, Math.max(1, currHour + 1));
    const yLabels = sub.yesterday_hourly_usage?.hourly_labels_24 || labels24;
    const rollingLabels = [];
    const rollingData = [];
    const rollingTooltipTitles = [];
    const rawHours = [];
    for (let h = currHour + 1; h < 24; h++) {
      const lbl = yLabels[h] || `${String(h).padStart(2, '0')}:00`;
      rollingLabels.push(h === currHour + 1 ? `${_appTr('دیروز', 'Yesterday')} ${lbl}` : lbl);
      rollingData.push(Number(yest24[h]) || 0);
      rollingTooltipTitles.push(_appTr(`دیروز - ساعت ${toEnglishDigits(lbl)}`, `Yesterday - ${toEnglishDigits(lbl)}`));
      rawHours.push({ hour: h, val: Number(yest24[h]) || 0 });
    }
    const splitTodayIndex = rollingLabels.length;
    for (let h = 0; h < todayCount; h++) {
      const lbl = labels24[h] || `${String(h).padStart(2, '0')}:00`;
      rollingLabels.push(h === 0 ? `${_appTr('امروز', 'Today')} ${lbl}` : lbl);
      rollingData.push(Number(today24[h]) || 0);
      rollingTooltipTitles.push(_appTr(`امروز - ساعت ${toEnglishDigits(lbl)}`, `Today - ${toEnglishDigits(lbl)}`));
      rawHours.push({ hour: h, val: Number(today24[h]) || 0 });
    }

    plotLabels = rollingLabels;
    plotData = rollingData;
    extraOpts = {
      tooltipTitles: rollingTooltipTitles,
      splitTodayIndex,
    };
    peakHour = formatSinglePeakHour(
      null,
      rawHours.map(item => `${String(item.hour).padStart(2, '0')}:00`),
      plotData,
      plotData.length - 1,
    );
    barLabels = [];
    barData = [];
    const groupHoursIntoBars = (slice) => {
      for (let i = 0; i < slice.length; i += 2) {
        const a = slice[i];
        const b = slice[i + 1];
        const endH = ((b ? b.hour : a.hour) + 1) % 24;
        barLabels.push(`${String(a.hour).padStart(2, '0')}-${String(endH).padStart(2, '0')}`);
        barData.push(Number(((a.val || 0) + (b?.val || 0)).toFixed(3)));
      }
    };
    groupHoursIntoBars(rawHours.slice(0, splitTodayIndex));
    groupHoursIntoBars(rawHours.slice(splitTodayIndex));
  } else {
    plotLabels = labels24;
    plotData = today24;
    barData = today12;
    extraOpts = { cutoffIndex: currHour };
    peakHour = formatSinglePeakHour(sub.hourly_usage?.peak_hour, plotLabels, plotData, currHour);
  }

  const hasModeTraffic = Array.isArray(plotData) && plotData.some(v => Number(v) > 0);
  if (!hasModeTraffic) {
    if (canvasEl) {
      canvasEl.classList.add('hidden');
      canvasEl.style.display = 'none';
    }
    if (barContainer) barContainer.classList.add('hidden');
    if (emptyStateEl) emptyStateEl.classList.remove('hidden');
    if (peakBadge) peakBadge.innerText = _appTr('بدون داده', 'No data');
    if (window.chartInstances) {
      if (window.chartInstances['repPeakHoursChartCanvas']) {
        try { window.chartInstances['repPeakHoursChartCanvas'].destroy(); } catch (e) {}
        delete window.chartInstances['repPeakHoursChartCanvas'];
      }
      if (window.chartInstances['repPeakHoursBarCanvas']) {
        try { window.chartInstances['repPeakHoursBarCanvas'].destroy(); } catch (e) {}
        delete window.chartInstances['repPeakHoursBarCanvas'];
      }
    }
  } else {
    if (canvasEl) {
      canvasEl.classList.remove('hidden');
      canvasEl.style.display = '';
    }
    if (barContainer) barContainer.classList.remove('hidden');
    if (emptyStateEl) emptyStateEl.classList.add('hidden');
    if (typeof renderLineCurveChart === 'function') {
      renderLineCurveChart('repPeakHoursChartCanvas', plotLabels, plotData, peakHour, extraOpts);
    }
    if (peakBadge) {
      peakBadge.innerText = peakHour ? `Peak: ${toEnglishDigits(peakHour)}` : '---';
    }
  }

  if (typeof renderBarChart === 'function') {
    if (hasModeTraffic) {
      renderBarChart('repPeakHoursBarCanvas', barData, barLabels, false);
    }
    renderBarChart('repDailyChartCanvas', today12, labels12, false);
    const hasY = Boolean((sub.yesterday_used_gb && Number(sub.yesterday_used_gb) > 0) || yest12.some(v => Number(v) > 0));
    const nCanvas = $('repNightlyChartCanvas');
    const nEmpty = $('repNightlyEmptyState');
    if (nCanvas) nCanvas.classList.toggle('hidden', !hasY);
    if (nEmpty) nEmpty.classList.toggle('hidden', hasY);
    if (hasY) {
      renderBarChart('repNightlyChartCanvas', yest12, labels12, false);
    }
  }

  try {
    let dawnSum = 0, morningSum = 0, afternoonSum = 0, nightSum = 0;
    barLabels.forEach((lbl, idx) => {
      const val = parseFloat(barData[idx]) || 0;
      const startHour = parseInt(String(lbl).split('-')[0] || String(idx * 2), 10);
      if (startHour >= 0 && startHour < 6) dawnSum += val;
      else if (startHour >= 6 && startHour < 12) morningSum += val;
      else if (startHour >= 12 && startHour < 18) afternoonSum += val;
      else nightSum += val;
    });
    const totalPeriods = (dawnSum + morningSum + afternoonSum + nightSum) || 1;
    const dawnPct = `${Math.round((dawnSum / totalPeriods) * 100)}%`;
    const mornPct = `${Math.round((morningSum / totalPeriods) * 100)}%`;
    const aftPct = `${Math.round((afternoonSum / totalPeriods) * 100)}%`;
    const ngtPct = `${Math.round((nightSum / totalPeriods) * 100)}%`;

    const dawnTraffic = fmtTraffic(dawnSum, { isBytes: false });
    const mornTraffic = fmtTraffic(morningSum, { isBytes: false });
    const aftTraffic = fmtTraffic(afternoonSum, { isBytes: false });
    const ngtTraffic = fmtTraffic(nightSum, { isBytes: false });

    ['periodDawnVal', 'repDailyPeriodDawnVal', 'repNightlyPeriodDawnVal'].forEach(id => { const el = $(id); if (el) el.innerHTML = dawnTraffic; });
    ['periodDawnPercent', 'repDailyPeriodDawnPct', 'repNightlyPeriodDawnPct'].forEach(id => { const el = $(id); if (el) el.innerText = dawnPct; });

    ['periodMorningVal', 'repDailyPeriodMornVal', 'repNightlyPeriodMornVal'].forEach(id => { const el = $(id); if (el) el.innerHTML = mornTraffic; });
    ['periodMorningPercent', 'repDailyPeriodMornPct', 'repNightlyPeriodMornPct'].forEach(id => { const el = $(id); if (el) el.innerText = mornPct; });

    ['periodAfternoonVal', 'repDailyPeriodAftVal', 'repNightlyPeriodAftVal'].forEach(id => { const el = $(id); if (el) el.innerHTML = aftTraffic; });
    ['periodAfternoonPercent', 'repDailyPeriodAftPct', 'repNightlyPeriodAftPct'].forEach(id => { const el = $(id); if (el) el.innerText = aftPct; });

    ['periodNightVal', 'repDailyPeriodNgtVal', 'repNightlyPeriodNgtVal'].forEach(id => { const el = $(id); if (el) el.innerHTML = ngtTraffic; });
    ['periodNightPercent', 'repDailyPeriodNgtPct', 'repNightlyPeriodNgtPct'].forEach(id => { const el = $(id); if (el) el.innerText = ngtPct; });
  } catch (perr) {
    console.debug('Error computing diurnal periods:', perr);
  }
}

window.switchUserPeakHoursMode = function (mode = 'today') {
  currentUserPeakHoursMode = ['yesterday', 'today', 'compare'].includes(mode) ? mode : 'today';
  if (cachedPeakHoursSub) {
    updateUserPeakHoursView(cachedPeakHoursSub);
  }
  if (typeof hapticFeedback === 'function') hapticFeedback('selection');
};

function renderActiveSubAnalytics(sub) {
  if (!sub) {
    resetActiveSubAnalytics();
    return;
  }

  // 1. Traffic Split (Download vs Upload)
  if (typeof renderTrafficSplit === 'function') {
    try {
      renderTrafficSplit(sub.traffic_split);
    } catch (e) {
      console.warn('Error rendering traffic split', e);
    }
  }

  // 1.5 Burn Rate & Projected Expiry
  if (typeof renderBurnRate === 'function') {
    try {
      renderBurnRate(sub.burn_rate, sub);
    } catch (e) {
      console.warn('Error rendering burn rate', e);
    }
  }

  // 2. 24h Peak Usage Area Curve
  try {
    updateUserPeakHoursView(sub);
  } catch (e) {
    console.warn('Error rendering peak hours chart', e);
  }

  // 3. Country / Cluster Donut Chart
  if (typeof renderDonutChart === 'function') {
    try {
      const countryCanvas = $('repCountryChartCanvas');
      const countryEmpty = $('repCountryEmptyState');
      const countryLabels = sub.country_share?.labels?.length ? sub.country_share.labels : [];
      const countryData = sub.country_share?.data?.length ? sub.country_share.data : [];
      const hasCountryData = countryData.some(v => Number(v) > 0);

      if (!hasCountryData) {
        if (countryCanvas) countryCanvas.classList.add('hidden');
        if (countryEmpty) countryEmpty.classList.remove('hidden');
      } else {
        if (countryCanvas) countryCanvas.classList.remove('hidden');
        if (countryEmpty) countryEmpty.classList.add('hidden');
        renderDonutChart('repCountryChartCanvas', countryLabels, countryData, false);
      }
    } catch (e) {
      console.warn('Error rendering country donut chart', e);
    }

    // 4. Device Platform Donut Chart
    try {
      const devCanvas = $('repDeviceChartCanvas');
      const devEmpty = $('repDeviceEmptyState');
      const devLabels = sub.device_share?.labels?.length ? sub.device_share.labels : [];
      const devData = sub.device_share?.data?.length ? sub.device_share.data : [];
      const hasDevData = devData.some(v => Number(v) > 0);

      if (!hasDevData) {
        if (devCanvas) devCanvas.classList.add('hidden');
        if (devEmpty) devEmpty.classList.remove('hidden');
      } else {
        if (devCanvas) devCanvas.classList.remove('hidden');
        if (devEmpty) devEmpty.classList.add('hidden');
        renderDonutChart('repDeviceChartCanvas', devLabels, devData, true);
      }
    } catch (e) {
      console.warn('Error rendering device donut chart', e);
    }
  }
}

// 15. Phased, Resilient UI Hydration Logic
function applySystemBlockScreen(mode, data = {}) {
  const rawSupportContact = data.support_contact || '';
  const supportLink = data.support_link || '';
  const hasSupportContact = Boolean(supportLink && rawSupportContact && rawSupportContact !== '—' && rawSupportContact !== '-');

  ['maintSupportBox', 'inviteSupportBox', 'bannedSupportBox', 'joinGateSupportBox'].forEach(boxId => {
    const el = $(boxId);
    if (el) el.classList.toggle('hidden', !hasSupportContact);
  });

  const maintScreen = $('systemMaintenanceScreen');
  const inviteScreen = $('systemInviteOnlyScreen');
  const bannedScreen = $('systemBannedScreen');
  const joinGateScreen = $('systemJoinGateScreen');

  if (maintScreen) maintScreen.classList.toggle('hidden', mode !== 'maintenance');
  if (inviteScreen) inviteScreen.classList.toggle('hidden', mode !== 'invite_only');
  if (bannedScreen) bannedScreen.classList.toggle('hidden', mode !== 'banned');
  if (joinGateScreen) joinGateScreen.classList.toggle('hidden', mode !== 'join_gate');

  if (mode === 'join_gate') {
    const chName = $('joinGateChannelName');
    const chLink = $('joinGateChannelLinkBtn');
    if (chName && data.join_gate_channel) {
      const rawCh = String(data.join_gate_channel).trim();
      chName.innerText = rawCh;
      chName.dir = /^[@a-zA-Z0-9:/._-]+$/.test(rawCh) ? 'ltr' : 'rtl';
    }
    if (chLink && data.join_gate_channel_link) {
      chLink.href = data.join_gate_channel_link;
      chLink.onclick = (e) => {
        if (window.Telegram?.WebApp?.openTelegramLink) {
          e.preventDefault();
          window.Telegram.WebApp.openTelegramLink(data.join_gate_channel_link);
        }
      };
    }
  }

  const isBlocked = Boolean(mode);
  window.isSystemBlocked = isBlocked;

  const contentArea = $('contentArea');
  if (contentArea) {
    contentArea.classList.toggle('system-blocked-active', isBlocked);
    contentArea.classList.toggle('overflow-y-auto', !isBlocked);
    contentArea.classList.toggle('overflow-hidden', isBlocked);
    contentArea.classList.toggle('flex', isBlocked);
    contentArea.classList.toggle('flex-col', isBlocked);
    contentArea.classList.toggle('justify-center', isBlocked);
    contentArea.classList.toggle('pb-4', isBlocked);
    contentArea.classList.toggle('pb-[calc(6.5rem+env(safe-area-inset-bottom,0px))]', !isBlocked);
    if (isBlocked) contentArea.scrollTop = 0;
  }

  if (!isBlocked) {
    $('bottomNavigationBar')?.classList.remove('hidden');
    $('navBottom')?.classList.remove('hidden');
    document.querySelector('nav')?.classList.remove('hidden');
    const hasVisibleTab = Array.from(document.querySelectorAll('.tab-pane')).some(
      el => !el.classList.contains('hidden')
    );
    if (!hasVisibleTab) {
      const activeBtn = document.querySelector('.nav-btn.is-active, .nav-btn[aria-selected="true"]');
      const targetTab = activeBtn?.getAttribute('data-tab') || 'tab-dashboard';
      if (typeof switchTab === 'function') {
        switchTab(targetTab);
      } else {
        $('tab-dashboard')?.classList.remove('hidden');
      }
    }
    return false;
  }

  const splash = $('splashScreen');
  if (splash) splash.classList.add('hidden');
  if (typeof hideBanner === 'function') {
    hideBanner('authErrorBanner');
    hideBanner('apiErrorBanner');
    hideBanner('partialBanner');
  }
  $('topHeaderBar')?.classList.remove('hidden');
  $('bottomNavigationBar')?.classList.add('hidden');
  $('navBottom')?.classList.add('hidden');
  document.querySelector('nav')?.classList.add('hidden');
  document.querySelectorAll('.tab-pane').forEach(el => el.classList.add('hidden'));

  const user = data.user || {};
  const tgUser = window.Telegram?.WebApp?.initDataUnsafe?.user;
  const sub = data.active_sub;
  const avatarEl = $('headerUserAvatarInitial') || $('headerUserAvatar');
  if (avatarEl) {
    avatarEl.innerText = (user.first_name || user.username || tgUser?.first_name || tgUser?.username || 'U')[0].toUpperCase();
  }
  const usernameEl = $('headerUsername');
  if (usernameEl) {
    usernameEl.innerText = sub?.username || user.username || user.first_name || tgUser?.username || tgUser?.first_name || _appTr('کاربر', 'User');
  }
  return true;
}

let _hydratingUserUi = false;

function _appFmtMoney(amt, opts = {}) {
  if (typeof window.formatDisplayMoneyParts === 'function') {
    return window.formatDisplayMoneyParts(amt, opts);
  }
  const unit = _appTr('تومان', 'Toman');
  const valStr = Number(amt || 0).toLocaleString('en-US');
  return { valueText: valStr, unit, fullText: `${valStr} ${unit}` };
}

function renderWalletAndShopCurrency(data = window.lastUserData) {
  const user = data?.user || {};
  const walletEl = $('shopWalletBalance');
  const shopBalAmt = $('shopWalletBalanceAmount');
  const shopBalUnit = $('shopWalletBalanceUnit');
  const walletTabBal = $('walletTabBalance');
  const balDisp = _appFmtMoney(user.wallet_balance || 0, { floorStars: true });
  if (walletEl) walletEl.innerText = _appIsEn() ? `Balance: ${balDisp.fullText}` : `موجودی: ${balDisp.fullText}`;
  if (shopBalAmt) shopBalAmt.innerText = balDisp.valueText;
  if (shopBalUnit) shopBalUnit.innerText = balDisp.unit;
  if (walletTabBal) walletTabBal.innerText = balDisp.fullText;
  if (typeof window.renderUserWalletCard === 'function') {
    window.renderUserWalletCard(user);
  }
  if (isTabVisible('tab-shop')) {
    _dirtyTabs.shop = false;
    if (typeof window.renderShopPlans === 'function' && data) {
      window.renderShopPlans(data);
    }
    if (typeof window.updateCustomPlanCalculation === 'function') {
      window.updateCustomPlanCalculation();
    }
  } else {
    _dirtyTabs.shop = true;
  }
}

function renderLoyaltyCurrencySummary(loyalty = window.lastUserData?.loyalty) {
  if (!loyalty) return;
  const isEn = _appIsEn();
  const totalSpent = $('loyaltyTotalSpent');
  const targetSpent = $('loyaltyNextTierTarget');
  if (totalSpent) {
    const spentFull = _appFmtMoney(loyalty.total_spent || 0).fullText;
    totalSpent.innerText = isEn ? `Total spent: ${spentFull}` : `مجموع خرید: ${spentFull}`;
  }
  if (targetSpent && loyalty.next_tier_name && loyalty.next_tier_threshold) {
    const goalFull = _appFmtMoney(loyalty.next_tier_threshold).fullText;
    targetSpent.innerText = isEn ? `Next goal: ${goalFull}` : `هدف بعدی: ${goalFull}`;
  }
}

function renderReferralCommissionStat(data = window.lastUserData) {
  const user = data?.user || {};
  const isEn = _appIsEn();
  const refEarnedComm = Number(user.referral_earned_commission ?? 0);
  const refCommissionPct = Math.max(0, Math.min(50, Number(data?.referral_commission_percent ?? 0)));
  const refStatsGrid = document.getElementById('profileReferralStatsGrid');
  const refCommBox = document.getElementById('profileReferralCommissionStatBox');
  const refCommWrap = document.getElementById('profileReferralCommissionWrap');
  const refCommTotalEl = document.getElementById('profileReferralCommissionTotal');
  const refCommUnitEl = document.getElementById('profileReferralCommissionUnit');
  const showCommStat = refCommissionPct > 0 || refEarnedComm > 0;
  if (refStatsGrid) {
    refStatsGrid.classList.toggle('grid-cols-3', showCommStat);
    refStatsGrid.classList.toggle('grid-cols-2', !showCommStat);
  }
  if (refCommBox) {
    refCommBox.classList.toggle('hidden', !showCommStat);
  }
  const commDisp = _appFmtMoney(refEarnedComm);
  if (refCommWrap) refCommWrap.dir = isEn ? 'ltr' : 'rtl';
  if (refCommTotalEl) refCommTotalEl.innerText = toEnglishDigits(commDisp.valueText);
  if (refCommUnitEl) refCommUnitEl.innerText = commDisp.unit;
}

function hydrateUserInterface(data) {
  if (!data || typeof data !== 'object') return;

  const isAdmin = Boolean(data.user?.is_admin);
  let blockMode = null;
  if (!isAdmin) {
    if (data.is_banned) blockMode = 'banned';
    else if (data.is_maintenance) blockMode = 'maintenance';
    else if (data.is_invite_only) blockMode = 'invite_only';
    else if (data.is_join_gate) blockMode = 'join_gate';
  }
  if (applySystemBlockScreen(blockMode, data)) return;

  $('navBottom')?.classList.remove('hidden');

  const safeStep = (stepName, fn) => {
    try {
      fn();
    } catch (err) {
      console.warn(`[hydrateUserInterface] Error in ${stepName}:`, err);
    }
  };

  const user = data.user || {};
  const tgUser = window.Telegram?.WebApp?.initDataUnsafe?.user;
  const sub = data.active_sub;
  if ((sub?.account_id || sub?.id) && !window.currentAccountId) {
    window.currentAccountId = sub.account_id || sub.id;
  }

  // Sync static DOM strings & direction before hydrating dynamic user values (without re-entrant currency loop)
  _hydratingUserUi = true;
  let currentLang = user.language || 'fa';
  try {
    currentLang = window.applyAppLocale
      ? window.applyAppLocale(user.language || 'fa')
      : (user.language || 'fa');
  } finally {
    _hydratingUserUi = false;
  }

  // --- PHASE 1: Core User Identity & Top Header (DB Data) ---
  safeStep('identityAndHeader', () => {
    const isEn = _appIsEn();
    const avatarEl = $('headerUserAvatarInitial') || $('headerUserAvatar');
    if (avatarEl && (user.first_name || user.username)) {
      avatarEl.innerText = (user.first_name || user.username || 'U')[0].toUpperCase();
    }

    const usernameEl = $('headerUsername');
    if (usernameEl) {
      usernameEl.innerText = sub?.username || user.username || user.first_name || _appTr('کاربر', 'User');
    }

    const onlineCount = sub?.devices_count ?? (sub?.devices ? sub.devices.length : 0);
    const onlineCountEl = $('headerOnlineCount');
    if (onlineCountEl) {
      onlineCountEl.innerText = isEn
        ? `${toEnglishDigits(onlineCount)} device${Number(onlineCount) === 1 ? '' : 's'} online`
        : `${toEnglishDigits(onlineCount)} دستگاه آنلاین`;
    }

    const profName = $('profileFullName');
    const profUser = $('profileUsername');
    const profAvatar = $('profileAvatarInitial');
    const profStatusBadge = $('profileStatusBadge');
    const profAuthBadge = $('profileAuthBadge');
    const profId = $('profileTelegramId');
    const profRef = $('profileRefCode');
    const profPhone = $('profilePhone');
    const profJoin = $('profileJoinDate');
    const profBirth = $('profileBirthDate');
    const profSub = $('profileSubStatus');

    const userDisplayName = sub?.username || user.first_name || user.username || _appTr('کاربر گرامی', 'Valued User');
    if (profName) profName.innerText = userDisplayName;
    if (profUser) profUser.innerText = user.username ? `@${user.username}` : `${_appTr('شناسه:', 'ID:')} ${user.id || ''}`;
    if (profAvatar) profAvatar.innerText = userDisplayName.charAt(0).toUpperCase();
    if (profId) profId.innerText = user.id ? String(user.id) : '--';
    if (profRef) profRef.innerText = user.id ? String(user.id) : '--';
    const hasPhone = Boolean(user.phone_number);
    const phoneRewardCard = $('profilePhoneRewardCard');
    const warningCard = $('cardPhoneVerificationWarning');
    const verifyBtn = $('verifyPhoneInBotBtn');

    if (hasPhone) {
      if (phoneRewardCard) phoneRewardCard.classList.add('hidden');
      if (warningCard) warningCard.classList.add('hidden');
      if (verifyBtn) verifyBtn.classList.add('hidden');
      const needsTopupRefresh = Boolean(window.storeSettings && window.storeSettings.is_phone_verified === false);
      if (typeof window.unlockTopupPhoneVerificationUI === 'function') {
        window.unlockTopupPhoneVerificationUI();
      }
      const topupModalEl = $('topupModal');
      if (topupModalEl && !topupModalEl.classList.contains('hidden') && needsTopupRefresh && typeof window.refreshTopupModalState === 'function') {
        window.refreshTopupModalState({ refresh: true }).catch(() => {});
      }
      if (profPhone) {
        profPhone.innerHTML = `<span class="t-main font-sans font-bold select-all" dir="ltr">${escapeHtml(toEnglishDigits(user.phone_number))}</span> <span class="inline-flex items-center justify-center select-none translate-y-1" title="${_appTr('شماره همراه تأیید شده', 'Verified phone number')}"><img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-4 h-4 inline-block" alt="${_appTr('تأییدشده', 'Verified')}" /></span>`;
      }
    } else {
      if (phoneRewardCard) phoneRewardCard.classList.remove('hidden');
      if (warningCard) warningCard.classList.remove('hidden');
      if (verifyBtn) verifyBtn.classList.remove('hidden');
      if (profPhone) {
        profPhone.innerText = _appTr('وارد نشده', 'Not set');
      }
    }
    const profJoinBadge = $('profileJoinDaysBadge');
    if (profJoin) {
      const enJoinDate = user.created_at ? new Date(user.created_at).toLocaleDateString('en-US', { year: 'numeric', month: '2-digit', day: '2-digit' }) : '';
      profJoin.innerText = isEn
        ? (enJoinDate || (user.created_at_jalali ? toEnglishDigits(user.created_at_jalali) : '—'))
        : (user.created_at_jalali ? toEnglishDigits(user.created_at_jalali) : '—');
    }
    if (profJoinBadge) {
      let daysPassed = 1;
      if (user.created_at) {
        const ct = new Date(user.created_at).getTime();
        if (!isNaN(ct) && ct > 0) {
          daysPassed = Math.max(1, Math.floor((Date.now() - ct) / (1000 * 60 * 60 * 24)));
        }
      }
      const joinDaysText = isEn
        ? `${toEnglishDigits(daysPassed)} ${daysPassed === 1 ? 'day' : 'days'}`
        : `${toEnglishDigits(daysPassed)} روز`;
      profJoinBadge.innerHTML = `<span class="inline-flex items-center gap-1" dir="${isEn ? 'ltr' : 'rtl'}">${uiIcon('clock', 'w-3 h-3 text-cyan-400 shrink-0')} ${joinDaysText}</span>`;
      profJoinBadge.classList.remove('hidden');
    }
    const hasBirthDate = Boolean(user.birth_date && String(user.birth_date).trim());
    if (profBirth) {
      profBirth.innerText = hasBirthDate ? toEnglishDigits(user.birth_date) : _appTr('ثبت‌نشده', 'Not set');
      profBirth.onclick = () => {
        if (hasBirthDate) {
          if (typeof window.openBirthdayCountdownModal === 'function') window.openBirthdayCountdownModal();
        } else {
          if (typeof window.openBirthdayModal === 'function') window.openBirthdayModal();
        }
      };
    }

    const bdayBtn = $('openBirthdayModalBtn');
    if (bdayBtn) {
      if (hasBirthDate) {
        bdayBtn.classList.add('hidden');
      } else {
        bdayBtn.classList.remove('hidden');
        bdayBtn.className = 't-pink hover:text-pink-300 text-xs transition active:scale-95 bg-transparent border-0 p-0 shadow-none';
        bdayBtn.innerHTML = '<span>✏️</span>';
        bdayBtn.title = _appTr('ثبت تاریخ تولد', 'Set birth date');
      }
    }
    renderDashboardBirthdayCountdown(user);

    const hasActiveSub = Boolean(data.has_active_sub && (sub?.status === 'ACTIVE' || !sub?.status));
    if (profStatusBadge) {
      if (hasActiveSub) {
        profStatusBadge.innerHTML = `<span class="inline-flex items-center gap-1.5"><span class="w-2 h-2 rounded-full bg-emerald-500 inline-block shadow-sm"></span><span>${_appTr('کاربر فعال', 'Active User')}</span></span>`;
        profStatusBadge.className = 'px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-transparent text-emerald-600 dark:text-emerald-400 border border-emerald-500/40 inline-flex items-center gap-1.5';
      } else {
        profStatusBadge.innerHTML = `<span class="inline-flex items-center gap-1.5"><span class="w-2 h-2 rounded-full bg-amber-500 inline-block shadow-sm"></span><span>${_appTr('بدون سرویس فعال', 'No Active Plan')}</span></span>`;
        profStatusBadge.className = 'px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-transparent text-amber-600 dark:text-amber-400 border border-amber-500/40 inline-flex items-center gap-1.5';
      }
    }

    if (profAuthBadge) {
      if (hasPhone) {
        profAuthBadge.innerHTML = `<span class="inline-flex items-center gap-1.5"><img src="/static/img/icons/shield.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" width="14" height="14" alt="" /><span>${_appTr('حساب تأییدشده', 'Verified Account')}</span></span>`;
        profAuthBadge.className = 'px-2.5 py-0.5 rounded-full text-[10.5px] font-bold bg-transparent text-emerald-600 dark:text-emerald-400 border border-emerald-500/40 inline-flex items-center gap-1.5 transition';
      } else {
        profAuthBadge.innerHTML = `<span class="inline-flex items-center gap-1.5"><img src="/static/img/icons/warning.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" width="14" height="14" alt="" /><span>${_appTr('نیازمند احراز شماره', 'Verification Needed')}</span></span>`;
        profAuthBadge.className = 'px-2.5 py-0.5 rounded-full text-[10.5px] font-bold bg-transparent text-amber-600 dark:text-amber-400 border border-amber-500/40 inline-flex items-center gap-1.5 transition';
      }
    }

    if (profSub) {
      if (hasActiveSub) {
        profSub.innerHTML = `<span class="inline-flex items-center justify-center select-none translate-y-1" title="${_appTr('سرویس فعال', 'Active service')}"><img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-4 h-4 inline-block" alt="${_appTr('فعال', 'Active')}" /></span>`;
        profSub.className = 'inline-block';
      } else {
        profSub.innerHTML = `<span class="inline-flex items-center justify-center select-none translate-y-1" title="${_appTr('سرویس غیرفعال', 'Inactive service')}"><img src="/static/img/icons/close.svg?v=fl2" class="ui-icon-img w-4 h-4 inline-block" alt="${_appTr('غیرفعال', 'Inactive')}" /></span>`;
        profSub.className = 'inline-block';
      }
    }

    // Avatar Photos Loading (DRY with Fallback & no-referrer)
    const profUid = tgUser?.id || user.id;
    const directPhoto = tgUser?.photo_url || user.photo_url || '';
    const profImg = $('profileAvatarImg');
    const profAvatarInitial = $('profileAvatarInitial');
    const headImg = $('headerUserAvatarImg');
    const headAvatarInitial = $('headerUserAvatarInitial');

    loadAvatarWithFallback(profImg, profAvatarInitial, directPhoto, profUid);
    loadAvatarWithFallback(headImg, headAvatarInitial, directPhoto, profUid);
    if (typeof renderProfileBadges === 'function') {
      renderProfileBadges(data);
    }

    // Account Switcher Button Visibility
    const switchBtn = $('switchAccountBtn');
    const accounts = data.accounts || [];
    if (switchBtn) {
      if (accounts.length > 1) {
        switchBtn.classList.remove('hidden');
        if (usernameEl) {
          usernameEl.classList.add('cursor-pointer', 'hover:text-blue-200');
          usernameEl.onclick = () => switchBtn.click();
        }
      } else {
        switchBtn.classList.add('hidden');
        if (usernameEl) {
          usernameEl.classList.remove('cursor-pointer', 'hover:text-blue-200');
          usernameEl.onclick = null;
        }
      }
    }

    // --- VIP Loyalty Tier & Club Integration ---
    const loyalty = data.loyalty;
    const isLoyaltyEnabled = Boolean(loyalty && loyalty.enabled !== false);
    const tierPulseClass = (() => {
      const tid = String(loyalty?.id || loyalty?.tier_id || '').toLowerCase();
      if (tid === 'gold') return 'medal-pulse-gold';
      if (tid === 'silver') return 'medal-pulse-silver';
      if (tid === 'bronze') return 'medal-pulse-bronze';
      return '';
    })();
    const headerBadge = $('headerLoyaltyBadge');
    if (headerBadge) {
      if (isLoyaltyEnabled) {
        headerBadge.innerHTML = typeof uiEmojiIcon === 'function'
          ? uiEmojiIcon(loyalty.icon || '🥈', `w-5 h-5 ${tierPulseClass}`.trim())
          : `<img src="/static/img/icons/medal-silver.svg?v=fl2" class="ui-icon-img w-5 h-5 shrink-0 ${tierPulseClass}" width="20" height="20" alt="" />`;
        headerBadge.classList.remove('hidden');
        headerBadge.className = 'w-7 h-7 flex items-center justify-center bg-transparent border-0 transition cursor-pointer active:scale-95 shrink-0 select-none';
      } else {
        headerBadge.classList.add('hidden');
      }
    }

    const loyaltyCard = $('profileLoyaltyCard');
    if (loyaltyCard) {
      if (!isLoyaltyEnabled) {
        loyaltyCard.classList.add('hidden');
      } else {
        loyaltyCard.classList.remove('hidden');
        if ($('loyaltyTierIcon')) {
          $('loyaltyTierIcon').innerHTML = typeof uiEmojiIcon === 'function'
            ? uiEmojiIcon(loyalty.icon || '🥈', `w-6 h-6 ${tierPulseClass}`.trim())
            : escapeHtml(loyalty.icon || '🥈');
        }
        const tierId = String(loyalty.id || 'bronze').toLowerCase();
        const tierColorMap = {
          bronze: 'text-amber-600 dark:text-amber-500',
          silver: 'text-slate-600 dark:text-slate-100 font-black tracking-tight',
          gold: 'text-amber-500 dark:text-amber-400',
          platinum: 'text-cyan-500 dark:text-cyan-400',
          ruby: 'text-purple-500 dark:text-purple-400',
          emerald: 'text-emerald-500 dark:text-emerald-400',
          diamond: 'text-amber-400 dark:text-amber-300'
        };
        const isEn = _appIsEn();
        const tierColorClass = tierColorMap[tierId] || 'text-amber-500';
        if ($('loyaltyTierName')) {
          $('loyaltyTierName').innerText = loyalty.name || _appTr('برنزی', 'Bronze');
          $('loyaltyTierName').className = `text-xs font-black ${tierColorClass}`;
        }
        const discBadge = $('loyaltyDiscountBadge');
        if (discBadge) {
          if (loyalty.discount_percent > 0) {
            discBadge.className = 'px-2 py-0.5 rounded-lg text-[11px] font-bold bg-emerald-500/15 text-emerald-600 dark:text-emerald-400';
            discBadge.innerHTML = isEn
              ? `<span class="font-sans font-bold num-bidi" dir="ltr">${toEnglishDigits(loyalty.discount_percent)}%</span> OFF`
              : `<span class="font-sans font-bold num-bidi" dir="ltr">${toEnglishDigits(loyalty.discount_percent)}%</span> تخفیف`;
          } else {
            discBadge.className = 'px-2 py-0.5 rounded-lg text-[11px] font-medium bg-slate-500/10 text-slate-500 dark:text-slate-400';
            discBadge.innerText = _appTr('بدون تخفیف', 'No discount');
          }
        }
        const nextText = $('loyaltyNextTierText');
        const progPct = $('loyaltyProgressPct');
        const progBar = $('loyaltyProgressBar');
        const totalSpent = $('loyaltyTotalSpent');
        const targetSpent = $('loyaltyNextTierTarget');
        const benefitDesc = $('loyaltyBenefitDesc');

        renderLoyaltyCurrencySummary(loyalty);

        if (loyalty.next_tier_name && loyalty.next_tier_threshold) {
          const pct = loyalty.progress_percent ?? loyalty.progress_pct ?? 0;
          if (nextText) nextText.innerText = isEn ? `Next tier (${loyalty.next_tier_name}):` : `تا سطح بعدی (${loyalty.next_tier_name}):`;
          if (progPct) progPct.innerText = `${pct}%`;
          if (progBar) progBar.style.width = `${pct}%`;
        } else {
          if (nextText) nextText.innerText = _appTr('بالاترین سطح باشگاه مشتریان 🎉', 'Top Loyalty Club Tier Reached 🎉');
          if (progPct) progPct.innerText = '100%';
          if (progBar) progBar.style.width = '100%';
          if (targetSpent) targetSpent.innerText = `${loyalty.name || _appTr('الماس', 'Diamond')}`;
        }

        if (benefitDesc) {
          if (loyalty.discount_percent > 0) {
            benefitDesc.innerHTML = isEn
              ? `You enjoy a <span class="num-bidi font-sans font-bold" dir="ltr">${toEnglishDigits(loyalty.discount_percent)}%</span> loyalty discount on all plans. Shop more to unlock higher tiers and bigger savings!`
              : `شما دارای <span class="num-bidi font-sans font-bold" dir="ltr">${toEnglishDigits(loyalty.discount_percent)}%</span> تخفیف وفاداری روی تمامی بسته‌ها هستید. با افزایش خریدها، به سطوح بالاتر با تخفیف‌های بیشتر ارتقا&nbsp;می‌یابید!`;
          } else {
            benefitDesc.innerText = _appTr(
              'با خرید بیشتر از فروشگاه، سطح خود را ارتقا دهید و از تخفیف روی تمامی بسته‌ها بهره‌مند شوید.',
              'Purchase more plans in the Shop to level up your tier and unlock discounts on every order.'
            );
          }
        }
      }
    }
  });

  // --- PHASE 2: Wallet Balance & Shop Plans (DB Data) ---
  safeStep('walletAndShop', () => {
    renderWalletAndShopCurrency(data);
  });

  // --- PHASE 3: Profile Settings & Language Preferences ---
  safeStep('settingsAndToggles', () => {
    // Referral Card
    const refCard = $('profileReferralCard');
    const refLinkInp = $('profileReferralLinkInput');
    const refCountEl = $('profileReferralsCount');
    const refRewardTotalEl = $('profileReferralRewardTotal');
    const refRewardBadge = $('profileReferralRewardBadge');

    const refEnabled = data.referral_enabled !== false;
    if (refCard) {
      if (!refEnabled) {
        refCard.classList.add('hidden');
      } else {
        refCard.classList.remove('hidden');
      }
    }

    const referralLink = data.referral_link || (typeof window.buildRefLink === 'function' ? window.buildRefLink(data.bot_username, user.id) : '');
    if (refLinkInp) refLinkInp.value = referralLink;

    const isEn = _appIsEn();
    const refCount = Number(user.referrals_count || 0);
    const refEarnedGb = Number(user.referral_earned_gb ?? 0);
    const refEarnedComm = Number(user.referral_earned_commission ?? 0);
    const refRewardGb = Math.max(0, Number(data.referral_reward_gb ?? 0));
    const refCommissionPct = Math.max(0, Math.min(50, Number(data.referral_commission_percent ?? 0)));
    const refRenewCommission = Boolean(data.referral_renew_commission_enabled);
    if (refCountEl) {
      refCountEl.innerHTML = `<span class="font-sans font-bold">${toEnglishDigits(refCount)}</span> <span class="font-sans">${_appTr('نفر', refCount === 1 ? 'user' : 'users')}</span>`;
    }
    if (refRewardTotalEl) refRewardTotalEl.innerText = `${toEnglishDigits(refEarnedGb)}`;

    renderReferralCommissionStat(data);

    const refTitleEl = document.getElementById('profileReferralCardTitle');
    const refNoteEl = document.getElementById('profileReferralNoteText');
    const commissionScopeText = isEn
      ? (refRenewCommission ? 'their first purchase and renewals' : 'their first purchase')
      : (refRenewCommission ? 'اولین خرید و تمدیدهای او' : 'اولین خرید او');

    if (refTitleEl) {
      if (refCommissionPct > 0 && refRewardGb > 0) {
        refTitleEl.innerText = _appTr('دعوت دوستان و کسب درآمد و ترافیک', 'Invite Friends & Earn Cash + Data');
      } else if (refCommissionPct > 0) {
        refTitleEl.innerText = _appTr('دعوت دوستان و کسب پورسانت نقدی', 'Invite Friends & Earn Cash Commission');
      } else {
        refTitleEl.innerText = _appTr('دعوت دوستان و دریافت هدیه', 'Invite Friends & Earn Rewards');
      }
    }

    const rewardTrafficText = fmtTraffic(refRewardGb, { html: false });
    if (refRewardBadge) {
      if (refCommissionPct > 0 && refRewardGb > 0) {
        refRewardBadge.innerHTML = isEn
          ? `🎁 ${rewardTrafficText} + <span dir="ltr" class="inline-block font-sans num-bidi">${toEnglishDigits(refCommissionPct)}%</span> commission / invite`
          : `🎁 ${toEnglishDigits(refRewardGb)} گیگ + <span dir="ltr" class="inline-block font-sans num-bidi">${toEnglishDigits(refCommissionPct)}%</span> پورسانت به ازای دعوت`;
      } else if (refCommissionPct > 0) {
        refRewardBadge.innerHTML = isEn
          ? `💰 <span dir="ltr" class="inline-block font-sans num-bidi">${toEnglishDigits(refCommissionPct)}%</span> cash commission per invite`
          : `💰 <span dir="ltr" class="inline-block font-sans num-bidi">${toEnglishDigits(refCommissionPct)}%</span> پورسانت نقدی به ازای هر دعوت`;
      } else {
        refRewardBadge.innerText = isEn
          ? `🎁 ${rewardTrafficText} gift per invite`
          : `🎁 ${toEnglishDigits(refRewardGb)} گیگابایت هدیه به ازای هر دعوت`;
      }
    }

    if (refNoteEl) {
      const safeScope = escapeHtml(commissionScopeText);
      const pctHtml = `<span dir="ltr" class="inline-block font-sans num-bidi font-bold">${toEnglishDigits(refCommissionPct)}%</span>`;
      if (refCommissionPct > 0 && refRewardGb > 0) {
        refNoteEl.innerHTML = isEn
          ? `Invite friends! Once they purchase a plan, you receive ${rewardTrafficText} bonus traffic plus ${pctHtml} cash commission from ${safeScope}.`
          : `با دعوت هر دوست، پس از خرید موفق اشتراک، ${toEnglishDigits(refRewardGb)} گیگابایت ترافیک هدیه و ${pctHtml} پورسانت نقدی از ${safeScope} به حساب شما واریز می‌شود.`;
      } else if (refCommissionPct > 0) {
        refNoteEl.innerHTML = isEn
          ? `Invite a friend and earn ${pctHtml} cash commission directly in your wallet from ${safeScope}.`
          : `با دعوت هر دوست، ${pctHtml} پورسانت نقدی از ${safeScope} مستقیم به کیف پول شما واریز می‌شود.`;
      } else {
        refNoteEl.innerText = isEn
          ? `For every friend you invite who purchases a plan, you receive ${rewardTrafficText} free bonus traffic.`
          : `با دعوت هر دوست، پس از اولین خرید اشتراک، ${toEnglishDigits(refRewardGb)} گیگابایت ترافیک هدیه به اکانت شما اضافه می‌شود.`;
      }
    }

    // Notification Toggles
    const settings = data.settings || {};
    const togglesMap = [
      { id: 'settingToggleNightly', key: 'nightly', defaultVal: true },
      { id: 'settingToggleWeekly', key: 'weekly', defaultVal: true },
      { id: 'settingToggleMonthly', key: 'monthly', defaultVal: true },
      { id: 'settingToggleCleanReports', key: 'clean_reports', defaultVal: true },
      { id: 'settingToggleWheelNotify', key: 'wheel_notify', defaultVal: true },
      { id: 'settingToggleLowTraffic', key: 'low_traffic', defaultVal: true },
      { id: 'settingToggleExpireWarning', key: 'expire_warning', defaultVal: true },
    ];

    togglesMap.forEach(({ id, key, defaultVal }) => {
      const el = $(id);
      if (!el) return;
      const val = (settings[key] !== undefined) ? Boolean(settings[key]) : defaultVal;
      el.checked = val;

      el.onchange = async () => {
        const newVal = el.checked;
        try {
          const res = await window.api.saveSetting(key, newVal);
          if (res && res.ok) {
            showToast(_appTr('✅ تنظیمات با موفقیت ذخیره شد.', '✅ Settings saved successfully.'));
            hapticFeedback('success');
          } else {
            el.checked = !newVal;
            showToast(_appTr('❌ خطا در ذخیره تنظیمات', '❌ Failed to save settings'));
          }
        } catch (e) {
          el.checked = !newVal;
          showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'));
        }
      };
    });

    // Auto-Renew Toggle Wiring
    const autoRenewToggle = $('settingToggleAutoRenew');
    const modalAutoRenewToggle = $('modalExpiryAutoRenewSwitch');
    const autoRenewVal = Boolean(user.auto_renew);
    if (autoRenewToggle) autoRenewToggle.checked = autoRenewVal;
    if (modalAutoRenewToggle) modalAutoRenewToggle.checked = autoRenewVal;

    const handleAutoRenewChange = async (newVal, sourceEl) => {
      try {
        const res = await window.api.setAutoRenew(newVal);
        if (res && res.ok) {
          showToast(res.message || (newVal ? _appTr('تمدید خودکار فعال شد.', 'Auto-renew enabled.') : _appTr('تمدید خودکار غیرفعال شد.', 'Auto-renew disabled.')), 'success');
          hapticFeedback('success');
          if (autoRenewToggle) autoRenewToggle.checked = newVal;
          if (modalAutoRenewToggle) modalAutoRenewToggle.checked = newVal;
          user.auto_renew = newVal;
        } else {
          sourceEl.checked = !newVal;
          showToast(_appTr('❌ خطا در تغییر وضعیت تمدید خودکار', '❌ Failed to update auto-renew setting'), 'error');
        }
      } catch (e) {
        sourceEl.checked = !newVal;
        showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'), 'error');
      }
    };

    if (autoRenewToggle) {
      autoRenewToggle.onchange = () => handleAutoRenewChange(autoRenewToggle.checked, autoRenewToggle);
    }
    if (modalAutoRenewToggle) {
      modalAutoRenewToggle.onchange = () => handleAutoRenewChange(modalAutoRenewToggle.checked, modalAutoRenewToggle);
    }

    // Alert Subtexts & Selects
    const tr = (key, vars, faFallback) => (typeof window.t === 'function' ? window.t(key, vars, faFallback) : faFallback);
    function updateAlertSubtexts(percent, days) {
      if (percent !== undefined && percent !== null) {
        const traf = $('settingTrafficSubtext');
        if (traf) traf.innerText = tr('traffic_alert_sub', { percent: toEnglishDigits(percent) }, `هشدار قبل از پایان ترافیک (${toEnglishDigits(percent)}%)`);
        const disp = $('trafficPercentDisplay');
        if (disp) disp.innerText = `${percent}%`;
        const hiddenInp = $('settingTrafficPercentSelect');
        if (hiddenInp) hiddenInp.value = String(percent);
      }
      if (days !== undefined && days !== null) {
        const exp = $('settingExpireSubtext');
        if (exp) exp.innerText = tr('expire_alert_sub', { days: toEnglishDigits(days) }, `اطلاع‌رسانی ${toEnglishDigits(days)} روز مانده به انقضا`);
        const disp = $('expireDaysDisplay');
        if (disp) disp.innerText = tr('expire_days_badge', { days }, `${days} روز`);
        const hiddenInp = $('settingExpireDaysSelect');
        if (hiddenInp) hiddenInp.value = String(days);
      }
    }

    const trafficPercentSelect = $('settingTrafficPercentSelect');
    if (trafficPercentSelect) {
      if (settings.traffic_percent) trafficPercentSelect.value = String(settings.traffic_percent);
      trafficPercentSelect.onchange = async () => {
        const val = parseInt(trafficPercentSelect.value, 10);
        updateAlertSubtexts(val, undefined);
        try {
          const res = await window.api.saveSetting('traffic_percent', val);
          if (res && res.ok) {
            showToast(_appIsEn() ? `✅ Usage alert threshold set to ${val}%.` : `✅ درصد هشدار مصرف روی ${val}% تنظیم شد.`);
            hapticFeedback('success');
          } else {
            showToast(_appTr('❌ خطا در ذخیره تنظیمات', '❌ Failed to save settings'));
          }
        } catch (e) {
          showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'));
        }
      };
    }

    const expireDaysSelect = $('settingExpireDaysSelect');
    if (expireDaysSelect) {
      if (settings.expire_days) expireDaysSelect.value = String(settings.expire_days);
      expireDaysSelect.onchange = async () => {
        const val = parseInt(expireDaysSelect.value, 10);
        updateAlertSubtexts(undefined, val);
        try {
          const res = await window.api.saveSetting('expire_days', val);
          if (res && res.ok) {
            showToast(_appIsEn() ? `✅ Expiry alert threshold set to ${val} day${val === 1 ? '' : 's'}.` : `✅ مهلت هشدار انقضا روی ${val} روز تنظیم شد.`);
            hapticFeedback('success');
          } else {
            showToast(_appTr('❌ خطا در ذخیره تنظیمات', '❌ Failed to save settings'));
          }
        } catch (e) {
          showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'));
        }
      };
    }

    updateAlertSubtexts(settings.traffic_percent || 80, settings.expire_days || 3);

    // Wallet Display Currency Selector Sync
    if (typeof window.syncWalletCurrencySelectorUi === 'function') {
      window.syncWalletCurrencySelectorUi();
    } else {
      const curVal = typeof window.getEffectiveWalletCurrency === 'function'
        ? window.getEffectiveWalletCurrency()
        : (localStorage.getItem('user_wallet_currency') || (currentLang !== 'fa' ? 'ton' : 'toman'));
      const curInput = $('userCurrencyInput');
      const curDisp = $('userCurrencyDisplay');
      const curSub = $('userCurrencySubtext');
      if (curInput) curInput.value = curVal;
      const curLabels = {
        toman: { name: tr('cur_toman_name', null, 'تومان'), full: tr('cur_toman_full', null, 'تومان (IRT)') },
        ton: { name: tr('cur_ton_name', null, 'تون'), full: tr('cur_ton_full', null, 'تون (TON)') },
        usdt: { name: tr('cur_usdt_name', null, 'تتر'), full: tr('cur_usdt_full', null, 'تتر (USDT)') },
        trx: { name: tr('cur_trx_name', null, 'ترون'), full: tr('cur_trx_full', null, 'ترون (TRX)') },
        pol: { name: tr('cur_pol_name', null, 'پالیگان'), full: tr('cur_pol_full', null, 'پالیگان (POL / MATIC)') },
        stars: { name: tr('cur_stars_name', null, 'ستاره'), full: tr('cur_stars_full', null, 'ستاره تلگرام (Stars ⭐️)') },
      };
      if (curDisp && curLabels[curVal]) curDisp.innerText = curLabels[curVal].name;
      if (curSub && curLabels[curVal]) curSub.innerText = `${tr('primary_unit_prefix', null, 'واحد اصلی:')} ${curLabels[curVal].full}`;
    }

    // Wallet Card Graphic/Classic View Toggle Sync
    const isGraphicWallet = localStorage.getItem('user_wallet_card_view') !== 'classic';
    const walletViewToggle = $('settingToggleWalletCardView');
    if (walletViewToggle) walletViewToggle.checked = isGraphicWallet;
    if (window.toggleWalletCardView) {
      window.toggleWalletCardView(isGraphicWallet, false);
    }
  });

  // --- PHASE 4: Wallet Transactions History (DB Data) ---
  safeStep('transactions', () => {
    if (isTabVisible('tab-wallet')) {
      _dirtyTabs.wallet = false;
      if (typeof renderWalletTransactions === 'function') {
        renderWalletTransactions(data.transactions || []);
      }
    } else {
      _dirtyTabs.wallet = true;
    }
  });

  // --- PHASE 5: Active Subscription Gauge & Connection Link (Panel Data) ---
  safeStep('subscriptionAndGauge', () => {
    const hasActiveSub = Boolean(data.has_active_sub && sub && (sub.status === 'ACTIVE' || !sub.status));
    const subGaugeCard = $('dashboardSubGaugeCard');
    const noSubCard = $('dashboardNoSubCard');
    const countryCard = $('dashboardCountryBreakdownCard');
    const subAccordionCard = $('dashboardSubAccordionCard');
    const gaugeProgress = $('dashboardGaugeProgress') || $('gaugeProgress');

    if (hasActiveSub) {
      if (subGaugeCard) subGaugeCard.classList.remove('hidden');
      if (countryCard) countryCard.classList.remove('hidden');
      if (subAccordionCard) subAccordionCard.classList.remove('hidden');
      if (noSubCard) noSubCard.classList.add('hidden');

      const remainEl = $('dashboardRemainingTraffic');
      if (remainEl) remainEl.innerText = fmtTraffic(sub.traffic_remaining_gb, { html: false });

      const pctEl = $('dashboardPercentRemaining');
      if (pctEl) pctEl.innerText = `${toEnglishDigits(Math.round(sub.percent_remaining ?? 100))}%`;

      const pillEl = $('dashboardUsagePill');
      if (pillEl) pillEl.innerText = `${fmtTraffic(sub.traffic_used_gb ?? 0, { html: false })} / ${fmtTraffic(sub.traffic_total_gb ?? 0, { html: false })}`;

      const dLeft = sub.days_left ?? 0;
      const daysEl = $('dashboardDaysLeft');
      if (daysEl) daysEl.innerText = _appIsEn() ? `${dLeft} ${dLeft === 1 ? 'day' : 'days'}` : `${dLeft} روز`;

      const expireEl = $('dashboardExpireDate');
      if (expireEl) {
        expireEl.innerText = sub.expire_jalali
          ? (_appIsEn() ? `Until ${toEnglishDigits(sub.expire_jalali)}` : `تا ${sub.expire_jalali}`)
          : _appTr('نامحدود', 'Unlimited');
      }

      const todayEl = $('dashboardTodayUsed');
      if (todayEl) todayEl.innerText = fmtTraffic(sub.today_used_gb ?? '0.00', { html: false });

      if (gaugeProgress) {
        const circumference = 314.15;
        const pct = Math.max(0, Math.min(100, sub.percent_remaining ?? 100));
        const offset = circumference - (circumference * (pct / 100));
        gaugeProgress.style.strokeDashoffset = offset;

        // Dynamic color transition as remaining traffic decreases
        if (pct <= 15) {
          gaugeProgress.setAttribute('stroke', 'url(#gradientDanger)');
        } else if (pct <= 35) {
          gaugeProgress.setAttribute('stroke', 'url(#gradientWarn)');
        } else {
          gaugeProgress.setAttribute('stroke', 'url(#gradientMain)');
        }
      }

      const subInputEl = $('subInput');
      if (subInputEl && sub.subscription_url) subInputEl.value = sub.subscription_url;
      const subDisplayEl = $('subDisplayBox');
      if (subDisplayEl && sub.subscription_url) subDisplayEl.innerText = sub.subscription_url;
      const qrImg = $('qrImage');
      if (qrImg && sub.subscription_url) {
        if (typeof window.setAuthQrImage === 'function') {
          window.setAuthQrImage(qrImg, sub.subscription_url);
        } else {
          qrImg.src = `/api/user/qr?text=${encodeURIComponent(sub.subscription_url)}`;
        }
      }
      const modalQrImg = $('modalQrImage');
      if (modalQrImg && sub.subscription_url) {
        if (typeof window.setAuthQrImage === 'function') {
          window.setAuthQrImage(modalQrImg, sub.subscription_url);
        } else {
          modalQrImg.src = `/api/user/qr?text=${encodeURIComponent(sub.subscription_url)}`;
        }
      }
    } else {
      // User has no active subscription -> Show Empty State!
      if (subGaugeCard) subGaugeCard.classList.add('hidden');
      if (countryCard) countryCard.classList.add('hidden');
      if (subAccordionCard) subAccordionCard.classList.add('hidden');
      if (noSubCard) noSubCard.classList.remove('hidden');

      const noSubNameEl = $('noSubUserName');
      if (noSubNameEl) {
        noSubNameEl.innerText = user.first_name || user.username || tgUser?.first_name || _appTr('کاربر', 'User');
      }

      if (typeof resetActiveSubAnalytics === 'function') {
        resetActiveSubAnalytics();
      }

      const noSubMsg = _appTr(
        'اشتراک فعالی یافت نشد - لطفاً از تب فروشگاه اقدام فرمایید.',
        'No active subscription found — please purchase a plan in the Shop tab.'
      );
      const subInputEl = $('subInput');
      if (subInputEl) subInputEl.value = noSubMsg;
      const subDisplayEl = $('subDisplayBox');
      if (subDisplayEl) subDisplayEl.innerText = noSubMsg;
      const remainEl = $('dashboardRemainingTraffic');
      if (remainEl) remainEl.innerText = fmtTraffic(null, { html: false });
      const pctEl = $('dashboardPercentRemaining');
      if (pctEl) pctEl.innerText = '0%';
      const pillEl = $('dashboardUsagePill');
      if (pillEl) pillEl.innerText = `${fmtTraffic(0, { html: false })} / ${fmtTraffic(0, { html: false })}`;
      const daysEl = $('dashboardDaysLeft');
      if (daysEl) daysEl.innerText = _appTr('0 روز', '0 days');
      const expireEl = $('dashboardExpireDate');
      if (expireEl) expireEl.innerText = _appTr('غیرفعال', 'Inactive');
      const todayEl = $('dashboardTodayUsed');
      if (todayEl) todayEl.innerText = fmtTraffic(0, { html: false });
      if (gaugeProgress) { gaugeProgress.style.strokeDashoffset = 314.15; gaugeProgress.setAttribute('stroke', 'url(#gradientMain)'); }
    }
  });

  // --- PHASE 6: Active Devices & Sessions (Panel Data) ---
  safeStep('devicesAndSessions', () => {
    const isEn = _appIsEn();
    const devices = sub?.devices || [];
    const activeDevCount = sub?.devices_count ?? devices.length;
    const devLabel = isEn
      ? `${toEnglishDigits(activeDevCount)} ${Number(activeDevCount) === 1 ? 'device' : 'devices'}`
      : `${toEnglishDigits(activeDevCount)} دستگاه`;
    const repSessionsBadge = $('reportsSessionsBadge');
    if (repSessionsBadge) {
      repSessionsBadge.dir = isEn ? 'ltr' : 'rtl';
      repSessionsBadge.innerText = devLabel;
    }
    const mCountText = $('modalSessionsCount');
    if (mCountText) {
      mCountText.dir = isEn ? 'ltr' : 'rtl';
      mCountText.innerText = devLabel;
    }

    function renderDeviceList(container) {
      if (!container) return;
      if (devices.length === 0) {
        container.innerHTML = `
          <div class="card-inset p-4 rounded-2xl border border-card-border text-center text-xs t-muted">
            <span>${_appTr('📱 در حال حاضر هیچ دستگاه فعالی روی اشتراک شما ثبت نشده است.', '📱 No active devices currently connected to your subscription.')}</span>
          </div>
        `;
        return;
      }

      container.innerHTML = devices.map(d => {
        const meta = window.parseDeviceMeta ? window.parseDeviceMeta(d) : {
          icon: '📱',
          model: d.deviceModel || d.model || d.platform || _appTr('دستگاه متصل', 'Connected Device'),
          ip: d.requestIp || d.ip || d.clientIp || '—',
          hwid: d.hwid || '',
          ua: String(d.userAgent || d.user_agent || '').trim(),
          cleanUa: String(d.userAgent || d.user_agent || '').trim(),
          resolvedOs: String(d.platform || d.os || '').trim(),
          addedDate: '',
          updatedDate: '',
        };
        const { icon, model, ip, hwid, ua, cleanUa, resolvedOs, addedDate, updatedDate } = meta;

        const uaHtml = cleanUa ? `
          <div class="text-[10.5px] t-accent truncate mt-0.5 font-sans" title="${escapeHtml(ua)}">
            <span class="t-muted">${_appTr('کلاینت:', 'Client:')}</span> ${escapeHtml(cleanUa)}
          </div>
        ` : '';

        const updatedHtml = updatedDate ? `
          <div class="flex items-center justify-between t-muted">
            <span class="flex items-center gap-1"><img src="/static/img/icons/sync.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" /><span>${_appTr('آخرین فعالیت:', 'Last Seen:')}</span></span>
            <span class="font-sans font-medium t-main num-bidi" dir="ltr">${updatedDate}</span>
          </div>
        ` : '';

        const addedHtml = addedDate ? `
          <div class="flex items-center justify-between t-muted">
            <span class="flex items-center gap-1"><img src="/static/img/icons/calendar.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" /><span>${_appTr('زمان ثبت:', 'Registered:')}</span></span>
            <span class="font-sans font-medium t-muted num-bidi" dir="ltr">${addedDate}</span>
          </div>
        ` : '';

        return `
          <div class="card-inset rounded-2xl p-3 border border-card-border space-y-2 text-xs">
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2.5 min-w-0 flex-1">
                <span class="text-2xl shrink-0 flex items-center justify-center">${(typeof window.uiEmojiIcon === 'function') ? window.uiEmojiIcon(icon, 'w-6 h-6') : icon}</span>
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-1.5 flex-wrap">
                    <span class="text-xs font-bold t-main truncate">${escapeHtml(model)}</span>
                  </div>
                  ${uaHtml}
                </div>
              </div>
              <button class="kill-device-btn s-danger-soft hover:opacity-85 w-8 h-8 rounded-xl border text-xs transition active:scale-95 flex items-center justify-center shrink-0 cursor-pointer" title="${_appTr('قطع این دستگاه', 'Disconnect device')}" data-hwid="${escapeHtml(hwid)}" data-model="${escapeHtml(model)}" data-ip="${escapeHtml(ip)}">
                <svg class="w-4 h-4 t-danger" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>
              </button>
            </div>

            <!-- Device Meta: OS, IP, Added, Updated -->
            <div class="pt-1.5 border-t border-card-border text-[11px] font-sans space-y-1">
              ${resolvedOs ? `
                <div class="flex items-center justify-between t-muted">
                  <span class="flex items-center gap-1"><img src="/static/img/icons/desktop.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" /><span>${_appTr('سیستم‌عامل:', 'OS:')}</span></span>
                  <span class="font-sans font-bold t-main num-bidi" dir="ltr">${escapeHtml(resolvedOs)}</span>
                </div>
              ` : ''}
              <div class="flex items-center justify-between t-muted">
                <span class="flex items-center gap-1"><img src="/static/img/icons/globe.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" /><span>${_appTr('آی‌پی:', 'IP:')}</span></span>
                <span class="font-sans font-bold t-accent num-bidi" dir="ltr">${escapeHtml(ip)}</span>
              </div>
              ${addedHtml}
              ${updatedHtml}
            </div>
          </div>
        `;
      }).join('');

      container.querySelectorAll('.kill-device-btn').forEach(btn => {
        btn.onclick = () => {
          const hwid = btn.getAttribute('data-hwid');
          const model = btn.getAttribute('data-model') || _appTr('دستگاه متصل', 'Connected Device');
          const ip = btn.getAttribute('data-ip') || '';
          if (!hwid) return;
          openKillSingleDeviceModal(hwid, model, ip);
        };
      });
    }

    renderDeviceList($('activeDevicesContainer'));
    renderDeviceList($('modalSessionsList'));

    const openSessionsBtn = $('openDashboardSessionsBtn');
    if (openSessionsBtn) openSessionsBtn.onclick = () => openModal('activeSessionsModal');
    const onlineBadgeBtn = $('headerOnlineBadge');
    if (onlineBadgeBtn) onlineBadgeBtn.onclick = () => openModal('activeSessionsModal');
    const closeSessionsBtn = $('closeSessionsModalBtn');
    if (closeSessionsBtn) closeSessionsBtn.onclick = () => closeModal('activeSessionsModal');
    const modalKillAllBtn = $('modalKillAllBtn');
    if (modalKillAllBtn) {
      modalKillAllBtn.onclick = () => {
        $('killAllBtn')?.click();
      };
    }
  });

  // --- PHASE 7: Story Card & Referral Rewards ---
  safeStep('storyAndReferrals', () => {
    const storyName = $('storyCardName');
    const storyUser = $('storyCardUsername');
    const storyAvatarImg = $('storyCardAvatarImg');
    const storyAvatar = $('storyCardAvatarInitial');
    const storyTraffic = $('storyCardTraffic');
    const storyDays = $('storyCardDays');
    const storyQr = $('storyCardQr');
    const displayName = sub?.username || user.first_name || user.username || _appTr('کاربر گرامی', 'Valued User');
    if (storyName) storyName.innerText = displayName;
    if (storyUser) {
      if (user.username) {
        storyUser.innerText = `@${user.username.replace(/^@/, '')}`;
      } else {
        storyUser.innerText = `ID: ${user.id || ''}`;
      }
      storyUser.dir = 'ltr';
    }

    const rewardGb = data.referral_reward_gb ?? 5;
    const rewardEl = $('storyCardRewardGb');
    if (rewardEl) rewardEl.innerText = toEnglishDigits(rewardGb);
    const bannerRewardEl = $('storyRewardBannerGb');
    if (bannerRewardEl) bannerRewardEl.innerText = toEnglishDigits(rewardGb);

    const uid = user.id || tgUser?.id;
    const tgPhotoUrl = tgUser?.photo_url || user.photo_url || '';
    if (storyAvatar) {
      storyAvatar.innerText = displayName.charAt(0).toUpperCase();
    }
    if (storyAvatarImg) {
      storyAvatarImg.crossOrigin = 'anonymous';
      loadAvatarWithFallback(storyAvatarImg, storyAvatar, tgPhotoUrl, uid);
    } else if (storyAvatar) {
      storyAvatar.classList.remove('hidden');
    }

    if (storyTraffic) storyTraffic.innerText = fmtTraffic(sub?.traffic_remaining_gb, { html: false });
    if (storyDays) {
      const sDays = sub?.days_left ?? 0;
      storyDays.innerText = _appIsEn()
        ? `${toEnglishDigits(sDays)} ${sDays === 1 ? 'day' : 'days'} left`
        : `${toEnglishDigits(sDays)} روز اعتبار`;
    }
    const botUsername = data.bot_username || window.Telegram?.WebApp?.initDataUnsafe?.bot?.username || '';
    const refLink = typeof window.buildRefLink === 'function' ? window.buildRefLink(botUsername, user.id) : '';
    window.currentReferralLink = refLink;
    if (storyQr && refLink) {
      if (data.referral_qr_url) {
        storyQr.src = data.referral_qr_url;
      } else if (typeof window.setAuthQrImage === 'function') {
        window.setAuthQrImage(storyQr, refLink);
      } else {
        storyQr.src = `/api/user/qr?text=${encodeURIComponent(refLink)}`;
      }
    }
  });

  // --- PHASE 8: Reports Hub & Usage Breakdowns (Panel Data) ---
  safeStep('reportsAndAnalytics', () => {
    // Today Country Breakdown
    const countryList = $('countryBreakdownList');
    const countryTotalHeader = $('countryTodayTotalHeader');
    if (countryTotalHeader) countryTotalHeader.innerText = fmtTraffic(sub?.today_used_gb ?? '0.00', { html: false });
    if (countryList) {
      const bDown = sub?.today_breakdown || [];
      if (bDown.length === 0) {
        countryList.innerHTML = `
          <div class="p-3 card-inset text-center text-xs t-muted">
            <span>${_appTr('ℹ️ امروز هنوز ترافیکی روی سرورها ثبت نشده است.', 'ℹ️ No traffic recorded on servers today.')}</span>
          </div>
        `;
      } else {
        countryList.innerHTML = bDown.map(item => {
          return `
          <div class="p-2.5 card-inset">
            <div class="flex justify-between items-center text-xs" dir="ltr">
              <span class="flex items-center gap-2 font-bold t-main">
                <span class="text-base">${typeof renderFlagHtml === 'function' ? renderFlagHtml(item.flag || '🌐', 'w-4 h-3 inline-block rounded-xs shadow-xs object-cover align-middle') : escapeHtml(item.flag || '🌐')}</span>
                <span>${escapeHtml(item.name || '')}</span>
              </span>
              <span class="t-accent font-black text-xs font-sans num-bidi" dir="ltr">${fmtTraffic(item.total_formatted, { html: false })}</span>
            </div>
          </div>
          `;
        }).join('');
      }
    }

    if (isTabVisible('tab-reports')) {
      _dirtyTabs.reports = false;
      renderReportsHubData(data);
    } else {
      _dirtyTabs.reports = true;
    }
  });

  // --- PHASE 9: Gamification & Extras (Wheel & Birthday) ---
  safeStep('perksAndGamification', () => {
    // Wheel Status (lightweight dashboard badge even before wheel.js loads)
    if (data.wheel_status) {
      const ws = data.wheel_status;
      if (typeof updateWheelUIState === 'function') {
        updateWheelUIState(
          ws.can_spin,
          ws.has_active_sub,
          ws.next_spin_seconds || 0,
          ws.streak || 0,
          ws.streak_multiplier || 1.0,
          ws.spin_tickets || 0
        );
      } else {
        updateDashboardWheelBadge(
          ws.can_spin,
          ws.next_spin_seconds || 0,
          ws.spin_tickets || 0,
          ws.has_active_sub
        );
      }
    }

    // Dashboard Birthday Countdown
    if (data.user && typeof renderDashboardBirthdayCountdown === 'function') {
      renderDashboardBirthdayCountdown(data.user);
    }

    // User Achievements & Perks Card
    if (typeof renderUserAchievements === 'function') {
      renderUserAchievements(data);
    }

    // User Leaderboard (Top 20 Consumers - defer Chart canvas render until Reports tab is visible)
    if (data?.leaderboard) cachedUserLeaderboardData = data.leaderboard;
    if (isTabVisible('tab-reports') && typeof renderUserLeaderboard === 'function') {
      renderUserLeaderboard(data?.leaderboard, window.currentUserLbPeriod || 'weekly');
    } else if (data?.leaderboard) {
      _dirtyTabs.reports = true;
    }

    // Tutorial App Updates Badge
    if (typeof checkTutorialAppUpdates === 'function') {
      checkTutorialAppUpdates();
    }
  });
}

function renderReportsHubData(data) {
  if (!data || typeof data !== 'object') return;
  const sub = data.active_sub || window.currentSub;
    // Reports Hub
    if (data.today_jalali) {
      const repDailyDateEl = $('repDailyDate');
      if (repDailyDateEl) repDailyDateEl.innerText = `${toEnglishDigits(data.today_jalali)} - 23:59`;
    }
    if (data.yesterday_jalali) {
      const repDateEl = $('repNightlyDate');
      if (repDateEl) repDateEl.innerText = `${toEnglishDigits(data.yesterday_jalali)} - 23:59`;
    }

    if (sub && data.has_active_sub) {
      const weeklyCanvas = $('repWeeklyChartCanvas');
      const weeklyEmpty = $('repWeeklyEmptyState');
      if (weeklyCanvas) weeklyCanvas.classList.remove('hidden');
      if (weeklyEmpty) weeklyEmpty.classList.add('hidden');

      const monthlyCanvas = $('repMonthlyChartCanvas');
      const monthlyEmpty = $('repMonthlyEmptyState');
      if (monthlyCanvas) monthlyCanvas.classList.remove('hidden');
      if (monthlyEmpty) monthlyEmpty.classList.add('hidden');

      // Daily report card
      const repDailyTotal = $('repDailyTotal');
      if (repDailyTotal) repDailyTotal.innerText = fmtTraffic(sub.traffic_total_gb, { html: false });
      const repDailyUsed = $('repDailyUsed');
      if (repDailyUsed) repDailyUsed.innerText = fmtTraffic(sub.traffic_used_gb, { html: false });
      const repDailyRemain = $('repDailyRemain');
      if (repDailyRemain) repDailyRemain.innerText = fmtTraffic(sub.traffic_remaining_gb, { html: false });
      const repDailyToday = $('repDailyToday');
      if (repDailyToday) repDailyToday.innerText = fmtTraffic(sub.today_used_gb ?? '0.00', { html: false });
      const expFormatted = _appIsEn()
        ? `${toEnglishDigits(sub.days_left ?? 0)} ${Number(sub.days_left ?? 0) === 1 ? 'day' : 'days'} (${toEnglishDigits(sub.expire_jalali || 'Unlimited')})`
        : `${toEnglishDigits(sub.days_left ?? 0)} روز (${toEnglishDigits(sub.expire_jalali || 'نامحدود')})`;
      const repDailyExpire = $('repDailyExpire');
      if (repDailyExpire) repDailyExpire.innerText = expFormatted;

      // Nightly report card
      const repTotal = $('repNightlyTotal');
      if (repTotal) repTotal.innerText = fmtTraffic(sub.traffic_total_gb, { html: false });
      const repUsed = $('repNightlyUsed');
      if (repUsed) repUsed.innerText = fmtTraffic(sub.traffic_used_gb, { html: false });
      const repRemain = $('repNightlyRemain');
      if (repRemain) repRemain.innerText = fmtTraffic(sub.traffic_remaining_gb, { html: false });
      const repYesterday = $('repNightlyYesterday');
      if (repYesterday) repYesterday.innerText = fmtTraffic(sub.yesterday_used_gb ?? '0.00', { html: false });
      const repExpire = $('repNightlyExpire');
      if (repExpire) repExpire.innerText = expFormatted;

      if (typeof renderNodeBreakdown === 'function') {
        renderNodeBreakdown('repDailyNodesContainer', sub.today_breakdown || [], _appTr('امروز مصرفی روی سرورها ثبت نشده است.', 'No server usage recorded today.'));
        renderNodeBreakdown('repNightlyNodesContainer', sub.yesterday_breakdown || sub.today_breakdown || [], _appTr('دیشب مصرفی روی سرورها ثبت نشده است.', 'No server usage recorded yesterday.'));
        renderNodeBreakdown('repWeeklyNodesContainer', sub.week_breakdown || [], _appTr('مصرفی در 7 روز گذشته ثبت نشده است.', 'No usage recorded in the past 7 days.'));
      }

      const repWeeklyTotal = $('repWeeklyTotal');
      if (repWeeklyTotal) repWeeklyTotal.innerHTML = fmtTraffic(sub.week_used_gb ?? '0.00', { html: true });
      const repWeeklyBusiest = $('repWeeklyBusiest');
      if (repWeeklyBusiest) {
        repWeeklyBusiest.innerHTML = `${escapeHtml(sub.busiest_day_name || '—')} <span class="font-sans t-accent font-bold num-bidi">(${escapeHtml(fmtTraffic(sub.busiest_day_amount || '0 GB', { html: false }))})</span>`;
      }
    } else {
      const noSubHtml = `<div class="col-span-2 text-center py-2.5 t-muted text-[11px]" dir="${_appIsEn() ? 'ltr' : 'rtl'}">${_appTr('اشتراک فعالی برای نمایش تفکیک مصرف وجود ندارد.', 'No active subscription for usage breakdown.')}</div>`;
      ['repDailyNodesContainer', 'repNightlyNodesContainer', 'repWeeklyNodesContainer', 'repMonthlyNodesContainer'].forEach(cId => {
        const el = $(cId);
        if (el) el.innerHTML = noSubHtml;
      });
      if (typeof resetActiveSubAnalytics === 'function') {
        resetActiveSubAnalytics();
      }
    }
}
window.renderReportsHubData = renderReportsHubData;

function renderUserAchievements(data) {
  const ach = data?.achievements || {};
  const wonCoupons = data?.won_coupons || [];

  const giftTrafficEl = $('achieveGiftTraffic');
  if (giftTrafficEl) {
    const traf = Number(ach.total_gift_traffic_gb || 0);
    giftTrafficEl.innerText = typeof fmtTraffic === 'function' ? fmtTraffic(traf, { html: false }) : `${traf.toFixed(1)}`;
  }

  const wonCouponsEl = $('achieveWonCoupons');
  const couponsActionEl = $('achieveCouponsAction');
  if (wonCouponsEl) {
    const count = Number(ach.active_coupons_count ?? wonCoupons.length);
    wonCouponsEl.innerText = _appIsEn() ? `${count} ${count === 1 ? 'code' : 'codes'}` : `${count} کد`;
    if (couponsActionEl) {
      if (count > 0) {
        couponsActionEl.innerText = _appTr('کپی آخرین کد', 'Copy latest code');
        couponsActionEl.className = 'text-[11px] t-success mt-0.5 font-medium hover:underline bg-transparent border-0 p-0';
      } else {
        couponsActionEl.innerText = '';
        couponsActionEl.className = 'hidden';
      }
    }
  }

  const bdayStatusEl = $('achieveBdayStatus');
  const bdayBtn = $('achieveBdayBtn');
  if (bdayStatusEl) {
    if (ach.birthday_claimed) {
      bdayStatusEl.innerText = _appTr('🎁 دریافت شده', '🎁 Claimed');
      bdayStatusEl.className = 't-success text-[11px] font-bold truncate max-w-full';
      if (bdayBtn) bdayBtn.classList.add('hidden');
    } else if (ach.is_birthday_today) {
      bdayStatusEl.innerText = _appTr('🎉 امروز زادروز شماست!', '🎉 Happy Birthday Today!');
      bdayStatusEl.className = 'text-amber-500 dark:text-amber-300 text-[11px] font-bold truncate max-w-full';
      if (bdayBtn) bdayBtn.classList.add('hidden');
    } else if (ach.has_birthday_set) {
      bdayStatusEl.innerText = _appTr('🎂 ثبت شده', '🎂 Saved');
      bdayStatusEl.className = 't-accent text-[11px] font-bold truncate max-w-full';
      if (bdayBtn) bdayBtn.classList.add('hidden');
    } else {
      bdayStatusEl.innerText = _appTr('ثبت نشده', 'Not set');
      bdayStatusEl.className = 't-warn text-[11px] font-bold truncate max-w-full';
      if (bdayBtn) {
        bdayBtn.innerText = _appTr('ثبت تاریخ', 'Set date');
        bdayBtn.className = 'text-[11px] t-warn mt-0.5 hover:underline bg-transparent border-0 p-0';
        bdayBtn.onclick = () => window.openBirthdayModal();
      }
    }
  }

  const streakEl = $('achieveStreakCount');
  const isEn = _appIsEn();
  if (streakEl) {
    const s = Number(ach.wheel_streak ?? data?.wheel_status?.streak ?? 0);
    streakEl.dir = isEn ? 'ltr' : 'rtl';
    streakEl.innerText = isEn ? `${s} ${s === 1 ? 'day' : 'days'}` : `${s} روز`;
  }

  const spinTicketsEl = $('achieveSpinTickets');
  if (spinTicketsEl) {
    const t = Number(ach.spin_tickets ?? data?.wheel_status?.spin_tickets ?? 0);
    spinTicketsEl.dir = isEn ? 'ltr' : 'rtl';
    spinTicketsEl.innerText = isEn ? `${t} ${t === 1 ? 'ticket' : 'tickets'}` : `${t} عدد`;
  }
}
window.renderUserAchievements = renderUserAchievements;

let cachedUserLeaderboardData = null;
let currentUserLbPeriod = 'weekly';
let currentUserLbMonthIndex = 0;
let userLeaderboardChartInstance = null;

function switchUserLeaderboardPeriod(period) {
  currentUserLbPeriod = period;
  window.currentUserLbPeriod = period;
  const tabDaily = $('userLbTabDaily');
  const tabNightly = $('userLbTabNightly');
  const tabWeekly = $('userLbTabWeekly');
  const tabMonthly30d = $('userLbTabMonthly30d');
  const tabMonthly = $('userLbTabMonthly');
  const monthBar = $('userLbMonthBar');

  const tabs = [
    { el: tabDaily, id: 'daily' },
    { el: tabNightly, id: 'nightly' },
    { el: tabWeekly, id: 'weekly' },
    { el: tabMonthly30d, id: 'monthly_30d' },
    { el: tabMonthly, id: 'monthly' },
  ];

  tabs.forEach(t => {
    if (!t.el) return;
    if (t.id === period) {
      t.el.className = 'w-full py-2 px-0.5 rounded-lg font-bold transition bg-cyan-600 text-white shadow text-center text-[11px] sm:text-xs whitespace-nowrap';
    } else {
      t.el.className = 'w-full py-2 px-0.5 rounded-lg font-medium transition t-muted hover:t-main text-center text-[11px] sm:text-xs whitespace-nowrap';
    }
  });

  if (monthBar) {
    if (period === 'monthly') {
      monthBar.classList.remove('hidden');
      currentUserLbMonthIndex = 0;
    } else {
      monthBar.classList.add('hidden');
    }
  }

  if (cachedUserLeaderboardData) {
    renderUserLeaderboard(cachedUserLeaderboardData, period);
  }
}
window.switchUserLeaderboardPeriod = switchUserLeaderboardPeriod;

function navigateUserLbMonth(dir) {
  const avail = cachedUserLeaderboardData?.available_months || [];
  if (avail.length === 0) return;
  // dir = -1 (prev/older month) -> index increases
  // dir = 1 (next/newer month) -> index decreases
  currentUserLbMonthIndex = Math.max(0, Math.min(avail.length - 1, currentUserLbMonthIndex - dir));
  switchUserLbWeek('all');
}
window.navigateUserLbMonth = navigateUserLbMonth;

const JALALI_MONTHS_MAP = {
  'Farvardin': 'فروردین', 'Ordibehesht': 'اردیبهشت', 'Khordad': 'خرداد',
  'Tir': 'تیر', 'Mordad': 'مرداد', 'Shahrivar': 'شهریور',
  'Mehr': 'مهر', 'Aban': 'آبان', 'Azar': 'آذر',
  'Dey': 'دی', 'Bahman': 'بهمن', 'Esfand': 'اسفند'
};
const JALALI_MONTHS_FA_TO_EN = Object.assign(
  Object.fromEntries(Object.entries(JALALI_MONTHS_MAP).map(([en, fa]) => [fa, en])),
  { 'ابان': 'Aban', 'اذر': 'Azar', 'فروردين': 'Farvardin', 'ارديبهشت': 'Ordibehesht', 'تير': 'Tir', 'شهريور': 'Shahrivar', 'دي': 'Dey' }
);
function _normalizeFaMonthStr(s) {
  return String(s || '')
    .replace(/\u064a/g, 'ی')
    .replace(/\u0643/g, 'ک')
    .replace(/\u200c/g, '')
    .trim();
}
function toPersianMonthName(m) {
  if (!m) return '';
  return JALALI_MONTHS_MAP[m] || m;
}
function toLocalizedMonthName(m) {
  if (!m) return '';
  const str = _normalizeFaMonthStr(m);
  if (_appIsEn()) {
    const clean = str.replace(/^ماه\s+/, '');
    if (JALALI_MONTHS_FA_TO_EN[clean]) return JALALI_MONTHS_FA_TO_EN[clean];
    let out = clean;
    for (const [fa, en] of Object.entries(JALALI_MONTHS_FA_TO_EN)) {
      if (out.includes(fa)) out = out.replace(fa, en);
    }
    return out;
  }
  if (JALALI_MONTHS_MAP[str]) return JALALI_MONTHS_MAP[str];
  let out = str;
  for (const [en, fa] of Object.entries(JALALI_MONTHS_MAP)) {
    if (out.includes(en)) out = out.replace(en, fa);
  }
  return out;
}

let currentUserLbWeek = 'all';

function switchUserLbWeek(week) {
  currentUserLbWeek = week;
  const activeClass = 'py-1 rounded-lg bg-cyan-600 text-white shadow text-center transition font-bold';
  const inactiveClass = 'py-1 rounded-lg t-muted hover:t-main text-center transition';
  const weekMap = {
    all: 'userLbWeekAllBtn',
    week1: 'userLbWeek1Btn',
    week2: 'userLbWeek2Btn',
    week3: 'userLbWeek3Btn',
    week4: 'userLbWeek4Btn',
  };
  Object.entries(weekMap).forEach(([w, btnId]) => {
    const btn = $(btnId);
    if (btn) btn.className = (w === week) ? activeClass : inactiveClass;
  });
  renderUserLeaderboard();
}
window.switchUserLbWeek = switchUserLbWeek;

async function renderUserLeaderboard(leaderboardData, period = currentUserLbPeriod) {
  if (leaderboardData) cachedUserLeaderboardData = leaderboardData;
  if (!isTabVisible('tab-reports')) {
    _dirtyTabs.reports = true;
    return;
  }

  const avail = cachedUserLeaderboardData?.available_months || [];
  let periodData = null;
  let activeMonthName = '';
  let hasWeeks = false;

  if (period === 'monthly') {
    activeMonthName = avail[currentUserLbMonthIndex] || avail[0] || '';
    const fullMonthData = (activeMonthName && cachedUserLeaderboardData?.calendar_months?.[activeMonthName])
      || cachedUserLeaderboardData?.monthly
      || {};
    hasWeeks = Boolean(fullMonthData.weeks && Object.keys(fullMonthData.weeks).length > 0);
    if (currentUserLbWeek !== 'all' && fullMonthData.weeks?.[currentUserLbWeek]) {
      periodData = fullMonthData.weeks[currentUserLbWeek];
    } else {
      periodData = fullMonthData;
    }
  } else {
    periodData = cachedUserLeaderboardData?.[period] || cachedUserLeaderboardData?.weekly || {};
  }

  const top20 = periodData.top_20 || [];
  const inTop20 = Boolean(periodData.in_top_20);
  const myRank = periodData.my_rank;
  const myUsedGb = Number(periodData.my_used_gb || 0);
  const diffGb = Number(periodData.diff_gb || 0);

  // Sync month navigation bar and 4-week breakdown
  const monthBar = $('userLbMonthBar');
  const weekBar = $('userLbWeekBar');
  const prevBtn = $('userLbMonthPrevBtn');
  const nextBtn = $('userLbMonthNextBtn');
  const prevLabel = $('userLbMonthPrevLabel');
  const nextLabel = $('userLbMonthNextLabel');
  const curLabel = $('userLbMonthCurrentLabel');

  if (period !== 'monthly') {
    if (monthBar) monthBar.classList.add('hidden');
    if (weekBar) weekBar.classList.add('hidden');
  } else {
    if (monthBar) monthBar.classList.remove('hidden');
    if (weekBar) {
      if (hasWeeks) {
        weekBar.classList.remove('hidden');
      } else {
        weekBar.classList.add('hidden');
      }
    }
    if (curLabel) {
      const mLabel = toLocalizedMonthName(activeMonthName);
      curLabel.innerText = mLabel ? (_appIsEn() ? mLabel : `ماه ${mLabel}`) : '--';
    }

    const prevMName = avail[currentUserLbMonthIndex + 1] || '';
    const nextMName = avail[currentUserLbMonthIndex - 1] || '';

    if (prevLabel) prevLabel.innerText = toLocalizedMonthName(prevMName) || '---';
    if (nextLabel) nextLabel.innerText = toLocalizedMonthName(nextMName) || '---';

    if (prevBtn) {
      const hasPrev = Boolean(prevMName);
      prevBtn.disabled = !hasPrev;
      prevBtn.classList.toggle('opacity-40', !hasPrev);
      prevBtn.classList.toggle('cursor-not-allowed', !hasPrev);
    }
    if (nextBtn) {
      const hasNext = Boolean(nextMName);
      nextBtn.disabled = !hasNext;
      nextBtn.classList.toggle('opacity-40', !hasNext);
      nextBtn.classList.toggle('cursor-not-allowed', !hasNext);
    }
  }

  const noticeEl = $('userLeaderboardNotice');
  const noticeTextEl = $('userLbNoticeText');
  const noticeIconEl = $('userLbNoticeIcon');

  const isEn = _appIsEn();
  if (noticeTextEl) {
    let periodLabel = periodData.period_label || _appTr('7 روز اخیر', 'Last 7 Days');
    if (period === 'daily') {
      periodLabel = periodData.period_label || _appTr('روزانه (امروز - 00:00 تا 23:59)', 'Daily (Today 00:00 - 23:59)');
    } else if (period === 'nightly') {
      periodLabel = periodData.period_label || _appTr('شبانه (روز قبل - 00:00 تا 23:59)', 'Nightly (Yesterday 00:00 - 23:59)');
    } else if (period === 'weekly') {
      periodLabel = _appTr('7 روز اخیر', 'Last 7 Days');
    } else if (period === 'monthly_30d') {
      periodLabel = _appTr('30 روز اخیر', 'Last 30 Days');
    } else if (period === 'monthly') {
      const mLocalized = toLocalizedMonthName(activeMonthName) || (periodData.month_name ? toLocalizedMonthName(periodData.month_name) : _appTr('ماهانه', 'Monthly'));
      const wLabel = currentUserLbWeek === 'all' ? '' : ` - ${currentUserLbWeek.replace('week', isEn ? 'Week ' : 'هفته ')}`;
      periodLabel = isEn ? `${mLocalized}${wLabel}` : `ماه ${mLocalized}${wLabel}`;
    }

    const isPeriodEmpty = top20.length === 0 || top20.every(u => !u.used_gb || u.used_gb <= 0);
    const myTrafficHtml = fmtTraffic(myUsedGb, { html: true, persianDigits: false });

    if (isPeriodEmpty) {
      if (noticeEl) noticeEl.classList.add('hidden');
    } else {
      if (noticeEl) noticeEl.classList.remove('hidden');
      if (inTop20 && myRank && myUsedGb > 0) {
        if (noticeIconEl) noticeIconEl.innerText = '🎖️';
        noticeTextEl.innerHTML = isEn
          ? `Congrats! You rank <b class="font-sans font-bold">#${myRank}</b> out of top <b class="font-sans">20</b> users with ${myTrafficHtml}.`
          : `تبریک! شما با مصرف ${myTrafficHtml} در رتبه <b class="font-sans font-bold">${myRank}</b> از <b class="font-sans">20</b> کاربر برتر قرار دارید.`;
        if (noticeEl) {
          noticeEl.className = 'p-2.5 rounded-xl text-xs flex items-start gap-2 bg-emerald-500/10 border border-emerald-500/30 text-emerald-800 dark:text-emerald-300';
        }
      } else if (myRank && myRank > 20 && myUsedGb > 0) {
        if (noticeIconEl) noticeIconEl.innerText = '📊';
        const diffTrafficHtml = fmtTraffic(diffGb, { html: true, persianDigits: false });
        noticeTextEl.innerHTML = isEn
          ? `You rank <b class="font-sans font-bold">#${myRank}</b> with ${myTrafficHtml}. Use ${diffTrafficHtml} more to enter the top <b class="font-sans">20</b>.`
          : `شما با مصرف ${myTrafficHtml} در رتبه <b class="font-sans font-bold">${myRank}</b> قرار دارید. برای ورود به <b class="font-sans">20</b> کاربر برتر، به ${diffTrafficHtml} مصرف بیشتر نیاز دارید.`;
        if (noticeEl) {
          noticeEl.className = 'p-2.5 rounded-xl text-xs flex items-start gap-2 bg-slate-500/10 border border-card-border t-main';
        }
      } else if (myUsedGb > 0) {
        if (noticeIconEl) noticeIconEl.innerText = '📈';
        noticeTextEl.innerHTML = isEn
          ? `Your usage is ${myTrafficHtml}. Keep using to join the top <b class="font-sans">20</b> leaderboard!`
          : `مصرف شما برابر ${myTrafficHtml} است. با مصرف بیشتر به جمع <b class="font-sans">20</b> کاربر برتر بپیوندید!`;
        if (noticeEl) {
          noticeEl.className = 'p-2.5 rounded-xl text-xs flex items-start gap-2 bg-slate-500/10 border border-card-border t-main';
        }
      } else {
        if (noticeIconEl) noticeIconEl.innerText = 'ℹ️';
        noticeTextEl.innerHTML = _appTr('در این بازه هنوز مصرفی برای شما ثبت نشده است.', 'No usage recorded for you in this period yet.');
        if (noticeEl) {
          noticeEl.className = 'p-2.5 rounded-xl text-xs flex items-start gap-2 bg-slate-500/10 border border-card-border t-muted';
        }
      }
    }
  }

  const canvas = $('userLeaderboardChartCanvas');
  const emptyState = $('userLeaderboardEmptyState');
  if (!canvas) return;

  if (top20.length === 0 || top20.every(u => !u.used_gb || u.used_gb <= 0)) {
    if (userLeaderboardChartInstance) {
      userLeaderboardChartInstance.destroy();
      userLeaderboardChartInstance = null;
    }
    canvas.classList.add('hidden');
    canvas.style.display = 'none';
    if (emptyState) emptyState.classList.remove('hidden');
    return;
  }

  canvas.classList.remove('hidden');
  canvas.style.display = '';
  if (emptyState) emptyState.classList.add('hidden');

  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const labels = top20.map(u => u.username);
  const values = top20.map(u => u.used_gb);

  const bgColors = top20.map((u, i) => {
    if (u.is_me) return 'rgba(16, 185, 129, 0.85)';
    if (i === 0) return 'rgba(245, 158, 11, 0.85)';
    return 'rgba(99, 102, 241, 0.45)';
  });
  const borderColors = top20.map((u, i) => {
    if (u.is_me) return '#10b981';
    if (i === 0) return '#fbbf24';
    return '#818cf8';
  });
  const borderWidths = top20.map((u, i) => (u.is_me || i === 0 ? 2 : 1));

  if (userLeaderboardChartInstance) {
    userLeaderboardChartInstance.data.labels = labels;
    userLeaderboardChartInstance.data.datasets[0].label = _appTr('مصرف ترافیک', 'Data Usage');
    userLeaderboardChartInstance.data.datasets[0].data = values;
    userLeaderboardChartInstance.data.datasets[0].backgroundColor = bgColors;
    userLeaderboardChartInstance.data.datasets[0].borderColor = borderColors;
    userLeaderboardChartInstance.data.datasets[0].borderWidth = borderWidths;
    if (userLeaderboardChartInstance.options?.plugins?.tooltip) {
      userLeaderboardChartInstance.options.plugins.tooltip.rtl = !isEn;
    }
    userLeaderboardChartInstance.update();
    return;
  }

  const isLight = document.documentElement.classList.contains('theme-light');
  const gridColor = isLight ? 'rgba(0, 0, 0, 0.05)' : 'rgba(255, 255, 255, 0.05)';
  const tickColor = isLight ? '#475569' : '#94a3b8';

  if (typeof Chart === 'undefined' && typeof window.ensureChart === 'function') {
    try { await window.ensureChart(); } catch (e) {}
  }
  if (typeof Chart === 'undefined') return;

  const fontFam = isEn ? 'Inter, Vazirmatn, sans-serif' : 'Vazirmatn';
  userLeaderboardChartInstance = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: labels,
      datasets: [{
        label: _appTr('مصرف ترافیک', 'Data Usage'),
        data: values,
        backgroundColor: bgColors,
        borderColor: borderColors,
        borderWidth: borderWidths,
        borderRadius: 4,
        borderSkipped: false,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          rtl: !isEn,
          titleFont: { family: fontFam },
          bodyFont: { family: fontFam },
          callbacks: {
            label: (c) => {
              const u = top20[c.dataIndex] || {};
              const trafVal = typeof fmtTraffic === 'function' ? fmtTraffic(c.raw, { html: false, isolate: true, persianDigits: false }) : c.raw;
              const rankNum = c.dataIndex + 1;
              const prefix = _appIsEn()
                ? (u.is_me ? '👤 You: ' : (c.dataIndex === 0 ? '👑 #1: ' : `#${rankNum}: `))
                : (u.is_me ? '👤 شما: ' : (c.dataIndex === 0 ? '👑 رتبه 1: ' : `رتبه ${rankNum}: `));
              return `${prefix}${trafVal}`;
            },
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: {
            color: tickColor,
            font: { family: fontFam, size: 9 },
            maxRotation: 45,
            minRotation: 0,
          },
        },
        y: {
          grid: { color: gridColor },
          ticks: {
            color: tickColor,
            font: { family: fontFam, size: 9 },
            callback: (v) => typeof fmtTraffic === 'function' ? fmtTraffic(v, { html: false, isolate: true, persianDigits: false }) : v,
          },
        },
      },
    },
  });
  if (!window.chartInstances) window.chartInstances = {};
  window.chartInstances['userLeaderboardChartCanvas'] = userLeaderboardChartInstance;
}
window.renderUserLeaderboard = renderUserLeaderboard;

function copyActiveCoupon() {
  const coupons = window.lastUserData?.won_coupons || [];
  if (coupons.length === 0) {
    if (typeof showToast === 'function') {
      showToast(_appTr('کد تخفیف فعالی برای کپی وجود ندارد', 'No active promo code to copy'), 'info');
    }
    return;
  }
  const code = coupons[0]?.code;
  if (code) {
    const copyMsg = _appIsEn() ? `Promo code copied:\n${code}` : `کد تخفیف کپی شد:\n${code}`;
    if (typeof copyToClipboard === 'function') {
      copyToClipboard(code, copyMsg);
    } else if (navigator.clipboard) {
      navigator.clipboard.writeText(code);
      if (typeof showToast === 'function') showToast(copyMsg, 'success');
    }
    const couponInput = $('couponInput');
    if (couponInput) couponInput.value = code;
  }
}
window.copyActiveCoupon = copyActiveCoupon;

// 16. Versioned Cache Storage & Retrieval with Multi-Account Isolation
const USER_CACHE_VERSION = 5;
const USER_CACHE_TTL_MS = 24 * 3600 * 1000;

function _stripSensitiveSubFields(sub) {
  if (!sub || typeof sub !== 'object') return sub;
  const copy = { ...sub };
  delete copy.subscription_url;
  delete copy.subscriptionUrl;
  delete copy.sub_url;
  delete copy.happ;
  delete copy.configs;
  delete copy.raw_links;
  return copy;
}

function sanitizeUserCacheData(data) {
  if (!data || typeof data !== 'object') return data;
  const clone = { ...data };
  delete clone.transactions;
  delete clone.wallet_transactions;
  delete clone.subscription_url;
  delete clone.referral_link;
  delete clone.referral_qr_url;
  if (clone.user && typeof clone.user === 'object') {
    const u = { ...clone.user };
    u.is_phone_verified = Boolean(u.is_phone_verified || u.phone_number);
    delete u.phone_number;
    delete u.birth_date;
    delete u.referral_link;
    clone.user = u;
  }
  if (clone.active_sub) clone.active_sub = _stripSensitiveSubFields(clone.active_sub);
  if (clone.active_subscription) clone.active_subscription = _stripSensitiveSubFields(clone.active_subscription);
  if (Array.isArray(clone.accounts)) {
    clone.accounts = clone.accounts.map(_stripSensitiveSubFields);
  }
  return clone;
}

function getCurrentTelegramUserId() {
  const tgUser = window.Telegram?.WebApp?.initDataUnsafe?.user;
  if (tgUser?.id) return String(tgUser.id);
  const urlParams = new URLSearchParams(window.location.search);
  const devId = urlParams.get('dev_id') || urlParams.get('user_id');
  if (devId) return String(devId);
  return null;
}

function getScopedCacheKey(userId) {
  const uid = userId || getCurrentTelegramUserId();
  return uid ? `remna_user_cache_${uid}` : 'remna_user_cache';
}

function saveUserCache(data) {
  if (!data || typeof data !== 'object') return;
  try {
    const uid = data.user?.id || getCurrentTelegramUserId();
    const cacheKey = getScopedCacheKey(uid);
    const payload = {
      v: USER_CACHE_VERSION,
      ts: Date.now(),
      uid: uid ? String(uid) : null,
      data: sanitizeUserCacheData(data),
    };
    localStorage.setItem(cacheKey, JSON.stringify(payload));
  } catch (err) {
    console.warn('[Cache] Failed to save user cache:', err);
  }
}

function loadUserCache() {
  try {
    // Purge old un-isolated global cache
    try { localStorage.removeItem('remna_user_cache'); } catch (e) {}

    const currentUid = getCurrentTelegramUserId();
    const cacheKey = getScopedCacheKey(currentUid);
    const raw = localStorage.getItem(cacheKey);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === 'object') {
      if (parsed.v === USER_CACHE_VERSION && parsed.data && parsed.data.user) {
        // Multi-account guard: cache must belong to current user
        if (currentUid && parsed.data.user.id && String(parsed.data.user.id) !== currentUid) {
          localStorage.removeItem(cacheKey);
          return null;
        }
        const age = Date.now() - (parsed.ts || 0);
        if (age >= 0 && age < USER_CACHE_TTL_MS) {
          if (parsed.data?.wheel_status && typeof parsed.data.wheel_status.next_spin_seconds === 'number') {
            const elapsedSec = age / 1000;
            const adjustedRemaining = Math.max(0, Math.round(parsed.data.wheel_status.next_spin_seconds - elapsedSec));
            parsed.data.wheel_status.next_spin_seconds = adjustedRemaining;
            if (adjustedRemaining <= 0) {
              parsed.data.wheel_status.can_spin = true;
            }
          }
          return parsed.data;
        }
      }
    }
    localStorage.removeItem(cacheKey);
    return null;
  } catch (err) {
    console.warn('[Cache] Purging corrupted cache:', err);
    try { localStorage.removeItem(getScopedCacheKey()); } catch (e) {}
    return null;
  }
}

let _lastLiveWalletBalance = null;
let _walletPendingPollInterval = null;
let _awaitingTopupCreditUntil = 0;

function _hasPendingTopupTransactions(data) {
  return Array.isArray(data?.wallet_transactions)
    && data.wallet_transactions.some((tx) => tx?.type === 'topup' && tx?.status_color === 'amber');
}

function _updatePendingTopupPoller(hasPending) {
  const shouldPoll = Boolean(hasPending || Date.now() < _awaitingTopupCreditUntil);
  if (shouldPoll && !_walletPendingPollInterval) {
    _walletPendingPollInterval = setInterval(() => {
      if (document.hidden) return;
      if (Date.now() >= _awaitingTopupCreditUntil && !_hasPendingTopupTransactions(window.lastUserData)) {
        clearInterval(_walletPendingPollInterval);
        _walletPendingPollInterval = null;
        return;
      }
      syncUserDataWithApi(window.currentAccountId, { refresh: true });
    }, 8000);
  } else if (!shouldPoll && _walletPendingPollInterval) {
    clearInterval(_walletPendingPollInterval);
    _walletPendingPollInterval = null;
  }
}

window.markAwaitingTopupSync = function (durationMs = 300000) {
  _awaitingTopupCreditUntil = Math.max(_awaitingTopupCreditUntil, Date.now() + durationMs);
  _updatePendingTopupPoller(true);
};

function applySyncedUserData(data) {
  window.lastUserData = data;
  try {
    hydrateUserInterface(data);
  } catch (hydrateErr) {
    console.error('[applySyncedUserData] Error hydrating UI:', hydrateErr);
  }

  _updatePendingTopupPoller(_hasPendingTopupTransactions(data));

  if (isTabVisible('tab-reports')) {
    if (data.active_sub && typeof renderActiveSubAnalytics === 'function') {
      try {
        renderActiveSubAnalytics(data.active_sub);
      } catch (analyticsErr) {
        console.warn('[applySyncedUserData] Error rendering analytics:', analyticsErr);
      }
    } else if (typeof resetActiveSubAnalytics === 'function') {
      resetActiveSubAnalytics();
    }
  } else {
    _dirtyTabs.reports = true;
  }

  if (typeof window.renderEngagementFeatures === 'function') {
    try {
      window.renderEngagementFeatures(data);
    } catch (engErr) {
      console.warn('[applySyncedUserData] Error rendering engagement features:', engErr);
    }
  }

  saveUserCache(data);
}

// 17. Stale-While-Revalidate API Sync
let _syncUserSeq = 0;
async function syncUserDataWithApi(accountId, options = {}) {
  const currentSeq = ++_syncUserSeq;
  try {
    const res = await window.api.getMe(accountId, { refresh: Boolean(options?.refresh) });
    if (currentSeq !== _syncUserSeq) return;
    if (res && res.ok && res.data) {
      if (typeof hideBanner === 'function') {
        hideBanner('authErrorBanner');
        hideBanner('apiErrorBanner');
      }
      const nextBal = Number(res.data?.user?.wallet_balance);
      const prevBal = _lastLiveWalletBalance;
      const hadPendingAwaiting = Date.now() < _awaitingTopupCreditUntil;
      if (Number.isFinite(nextBal)) {
        if ((prevBal !== null && nextBal > prevBal) || (hadPendingAwaiting && prevBal === null && nextBal > 0)) {
          _awaitingTopupCreditUntil = 0;
          showToast(_appTr('🎉 موجودی کیف پول شما به‌روزرسانی شد!', '🎉 Your wallet balance has been updated!'));
          hapticFeedback('success');
        }
        _lastLiveWalletBalance = nextBal;
      }
      applySyncedUserData(res.data);
      dismissSplash();

      if (res.data.partial) {
        if (typeof showBanner === 'function') {
          showBanner(
            _appTr(
              '⚠️ ارتباط با سرور اشتراک موقتاً با تأخیر همراه است. اطلاعات کیف‌پول و پلن‌ها در دسترس است.',
              '⚠️ Subscription server is temporarily slow. Wallet and shop info remain available.'
            ),
            'warning',
            { id: 'partialBanner', dismissible: true }
          );
        }
      } else {
        if (typeof hideBanner === 'function') {
          hideBanner('partialBanner');
        }
      }
    } else if (res && !res.ok) {
      console.warn('Live API response not ok:', res);
      const statusCode = res._status || res.status;
      if ((statusCode === 403 && (res.error === 'banned' || res.is_banned)) || res.error === 'banned') {
        try {
          const uid = getCurrentTelegramUserId();
          localStorage.removeItem(getScopedCacheKey(uid));
        } catch (e) {}
        const banPayload = {
          is_banned: true,
          support_contact: res.support_contact || '',
          support_link: res.support_link || '',
          user: { is_admin: false },
        };
        window.lastUserData = banPayload;
        applySystemBlockScreen('banned', banPayload);
        return;
      }
      if (statusCode === 401 || res.error === 'Unauthorized') {
        if (typeof showBanner === 'function') {
          showBanner(_appTr('نشست کاربری شما منقضی شده است. لطفاً مینی‌اپ را ببندید و مجدداً باز فرمایید.', 'Your session has expired. Please close and reopen the Mini App.'), 'error', {
            id: 'authErrorBanner',
            actionText: _appTr('بستن برنامه', 'Close App'),
            onAction: () => {
              if (window.Telegram?.WebApp?.close) {
                window.Telegram.WebApp.close();
              } else {
                window.location.reload();
              }
            },
          });
        }
      } else if (statusCode === 408 || res.is_timeout) {
        if (typeof showBanner === 'function') {
          showBanner(_appTr('مهلت ارتباط با سرور به پایان رسید. در حال استفاده از آخرین اطلاعات ذخیره‌شده.', 'Connection timed out. Showing last cached data.'), 'warning', {
            id: 'apiErrorBanner',
            actionText: _appTr('تلاش مجدد', 'Retry'),
            onAction: () => syncUserDataWithApi(accountId),
          });
        }
      } else {
        if (typeof showBanner === 'function') {
          showBanner(res.error || res.message || _appTr('خطا در برقراری ارتباط با سرور. لطفاً مجدداً تلاش کنید.', 'Server connection error. Please try again.'), 'warning', {
            id: 'apiErrorBanner',
            actionText: _appTr('تلاش مجدد', 'Retry'),
            onAction: () => syncUserDataWithApi(accountId),
          });
        }
      }
    }
  } catch (err) {
    console.debug('Live API sync fallback to cache', err);
    if (typeof showBanner === 'function') {
      showBanner(_appTr('خطای شبکه در ارتباط با سرور. لطفاً مجدداً تلاش کنید.', 'Network error while connecting to server. Please try again.'), 'warning', {
        id: 'apiErrorBanner',
        actionText: _appTr('تلاش مجدد', 'Retry'),
        onAction: () => syncUserDataWithApi(accountId),
      });
    }
  }
}

let _lastResumeSyncAt = 0;
function _handleAppForegroundResume() {
  if (document.hidden) return;
  const now = Date.now();
  if (now - _lastResumeSyncAt < 2000) return;
  _lastResumeSyncAt = now;
  if (typeof syncUserDataWithApi === 'function') {
    syncUserDataWithApi(window.currentAccountId, { refresh: true });
  }
  const topupModalEl = $('topupModal');
  if (topupModalEl && !topupModalEl.classList.contains('hidden') && typeof window.refreshTopupModalState === 'function') {
    window.refreshTopupModalState({ refresh: true }).catch(() => {});
  }
}

function setupLiveSyncListeners() {
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) _handleAppForegroundResume();
  });
  window.addEventListener('focus', _handleAppForegroundResume);
  try {
    window.Telegram?.WebApp?.onEvent?.('activated', _handleAppForegroundResume);
  } catch (e) {}
}

// 18. Initialize Application
function initApp() {
  const safeRun = (name, fn) => {
    try {
      if (typeof fn === 'function') fn();
    } catch (err) {
      console.warn(`[initApp] Error in ${name}:`, err);
    }
  };

  safeRun('initImmediateUserIdentity', () => {
    const tgUser = window.Telegram?.WebApp?.initDataUnsafe?.user;
    if (tgUser) {
      const name = tgUser.first_name || tgUser.username || '';
      if (name) {
        const usernameEl = $('headerUsername');
        if (usernameEl && (usernameEl.innerText === 'کاربر' || usernameEl.innerText === 'User' || !usernameEl.innerText)) {
          usernameEl.innerText = name;
        }
        const avatarEl = $('headerUserAvatarInitial');
        if (avatarEl && (avatarEl.innerText === 'U' || !avatarEl.innerText)) {
          avatarEl.innerText = name[0].toUpperCase();
        }
        const profName = $('profileFullName');
        if (profName && (profName.innerText === 'کاربر گرامی' || profName.innerText === 'Valued User')) {
          profName.innerText = tgUser.first_name ? `${tgUser.first_name} ${tgUser.last_name || ''}`.trim() : name;
        }
        const profUser = $('profileUsername');
        if (profUser && tgUser.username && profUser.innerText === '@user') {
          profUser.innerText = `@${tgUser.username}`;
        }
        const profAvatar = $('profileAvatarInitial');
        if (profAvatar && (profAvatar.innerText === 'U' || !profAvatar.innerText)) {
          profAvatar.innerText = name[0].toUpperCase();
        }
      }

      const profId = $('profileTelegramId');
      if (profId && (profId.innerText === '--' || !profId.innerText) && tgUser.id) {
        profId.innerText = String(tgUser.id);
      }

      const directPhoto = tgUser?.photo_url || '';
      loadAvatarWithFallback($('headerUserAvatarImg'), $('headerUserAvatarInitial'), directPhoto, tgUser.id);
      loadAvatarWithFallback($('profileAvatarImg'), $('profileAvatarInitial'), directPhoto, tgUser.id);
    }
  });

  safeRun('setupTabNavigation', setupTabNavigation);
  safeRun('setupReportsSubtabs', setupReportsSubtabs);
  safeRun('setupSubscriptionActions', setupSubscriptionActions);
  safeRun('setupQrToggle', setupQrToggle);
  safeRun('setupConfigsModal', setupConfigsModal);
  safeRun('setupRevokeAndKill', setupRevokeAndKill);
  safeRun('setupClientImporters', setupClientImporters);
  safeRun('setupTutorialModal', setupTutorialModal);
  safeRun('setupThemeToggle', setupThemeToggle);
  safeRun('setupSupportChat', setupSupportChat);
  safeRun('setupTelegramSDK', setupTelegramSDK);
  safeRun('setupLiveSyncListeners', setupLiveSyncListeners);
  safeRun('setupAccountSwitcher', setupAccountSwitcher);
  safeRun('setupProfileHandlers', setupProfileHandlers);
  safeRun('setupWalletListeners', setupWalletListeners);

  if (typeof window.registerFeatureOnLoad === 'function') {
    window.registerFeatureOnLoad('shop', () => {
      _initShopModuleOnce();
      if (isTabVisible('tab-shop')) _syncShopTabIfDirty(true);
    });
    window.registerFeatureOnLoad('wheel', () => {
      if (typeof window.setupLuckyWheel === 'function') window.setupLuckyWheel();
    });
    window.registerFeatureOnLoad('story', () => {
      if (typeof window.setupStoryCard === 'function' && !window._storyCardBound) {
        window._storyCardBound = true;
        window.setupStoryCard();
      }
    });
  }
  if (typeof window.bindLazyGlobal === 'function') {
    window.bindLazyGlobal('wheel', 'openLuckyWheel');
    window.bindLazyGlobal('shop', 'switchShopCategory');
    window.bindLazyGlobal('shop', 'purchaseCustomPlan');
    window.bindLazyGlobal('speedtest', 'openSpeedTestModal');
    window.bindLazyGlobal('story', 'openStoryCard');
  }

  // DRY accordions
  safeRun('setupAccordions', () => {
    setupAccordion('toggleCountryBreakdownBtn', 'countryBreakdownBody', 'countryChevron');
    setupAccordion('toggleSessionsAccordionBtn', 'sessionsAccordionBody', 'sessionsChevron');
    setupAccordion('toggleSubAccordionBtn', 'subAccordionBody', 'subChevron');
    setupAccordion('toggleProfileBadgesBtn', 'profileBadgesBody', 'profileBadgesChevron');
  });

  safeRun('hydrateFromCache', () => {
    try {
      const cachedData = loadUserCache();
      if (cachedData) {
        window.lastUserData = cachedData;
        hydrateUserInterface(cachedData);
        dismissSplash();
      }
    } catch(e) {
      console.warn('[initApp] hydrateFromCache error:', e);
    }
  });

  safeRun('syncUserDataWithApi', syncUserDataWithApi);
}
window.initApp = initApp;

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initApp);
} else {
  initApp();
}

window.syncUserDataWithApi = syncUserDataWithApi;
window.hydrateUserInterface = hydrateUserInterface;
window.renderActiveSubAnalytics = renderActiveSubAnalytics;
window.saveUserCache = saveUserCache;
window.loadUserCache = loadUserCache;

function openSupportModal() {
  const btn = document.getElementById('openSupportBtn');
  if (btn) {
    btn.click();
  } else if (typeof openModal === 'function') {
    openModal('supportChatModal');
  }
}
window.openSupportModal = openSupportModal;

function openSupportContact() {
  const link = window.lastUserData?.support_link || window.lastUserData?.data?.support_link;
  if (link) {
    if (window.Telegram?.WebApp?.openTelegramLink && (link.includes('t.me') || link.startsWith('tg://'))) {
      window.Telegram.WebApp.openTelegramLink(link);
    } else if (window.Telegram?.WebApp?.openLink) {
      window.Telegram.WebApp.openLink(link);
    } else {
      window.openExternalUrl ? window.openExternalUrl(link) : window.open(link, '_blank', 'noopener,noreferrer');
    }
  } else if (typeof window.openSupportModal === 'function') {
    window.openSupportModal();
  } else {
    openSupportModal();
  }
}
window.openSupportContact = openSupportContact;

async function checkJoinGateMembership() {
  const btn = $('joinGateRecheckBtn');
  const origHtml = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="inline-flex items-center gap-1.5">${uiIcon('sync', 'w-3.5 h-3.5 animate-spin')}<span>${_appTr('در حال بررسی...', 'Checking...')}</span></span>`;
  }
  try {
    if (window.hapticFeedback) window.hapticFeedback('impact');
    const res = await window.api.getMe(window.currentAccountId || null, { refresh: true });
    if (res && (res.ok || res._httpOk) && res.data) {
      if (!res.data.is_join_gate) {
        if (window.showToast) window.showToast(_appTr('عضویت شما با موفقیت تأیید شد. خوش آمدید! 🎉', 'Membership verified! Welcome 🎉'));
        applySyncedUserData(res.data);
      dismissSplash();
      } else {
        if (window.showToast) window.showToast(_appTr('⚠️ هنوز در کانال عضو نشده‌اید. لطفاً ابتدا در کانال عضو شوید.', '⚠️ You have not joined the channel yet. Please join first.'));
      }
    } else {
      if (window.showToast) window.showToast(_appTr('❌ خطا در ارتباط با سرور.', '❌ Server connection error.'));
    }
  } catch (err) {
    if (window.showToast) window.showToast(_appTr('❌ خطا در بررسی عضویت کانال', '❌ Error checking channel membership'));
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origHtml || `<span class="inline-flex items-center gap-2">${uiIcon('sync', 'w-4 h-4')}<span>${_appTr('تأیید عضویت و ورود', 'Verify Membership & Enter')}</span></span>`;
    }
  }
}
window.checkJoinGateMembership = checkJoinGateMembership;

// ========================================================
// GIFT TO FRIENDS SYSTEM (ارسال هدیه به دوستان)
// ========================================================
let currentGiftType = 'BALANCE';
let currentGiftDelivery = 'DIRECT';

function _applyCurrencyPresetGrid(gridId, presets, inputId, activeCurr) {
  const grid = $(gridId);
  if (!grid || !Array.isArray(presets)) return;
  const btns = grid.querySelectorAll('button[data-toman]');
  btns.forEach((btn, idx) => {
    const item = presets[idx];
    if (!item) return;
    btn.innerText = item.label;
    btn.title = String(item.value);
  });
  const inp = inputId ? $(inputId) : null;
  if (inp) {
    const prevCurr = inp.dataset.curCurrency;
    if (prevCurr && prevCurr !== activeCurr && inp.value && typeof window.convertDisplayNumberToToman === 'function') {
      const prevToman = window.convertDisplayNumberToToman(inp.value, { currency: prevCurr });
      if (prevToman > 0) {
        const nextVal = window.convertTomanToDisplayNumber(prevToman, { currency: activeCurr });
        inp.value = nextVal > 0 ? String(nextVal) : '';
      }
    }
    inp.dataset.curCurrency = activeCurr;
  }
}

function syncGiftModalCurrencyUI() {
  const balCfg = typeof window.buildCurrencyInputConfig === 'function'
    ? window.buildCurrencyInputConfig([20000, 50000, 100000, 200000], 10000, { tomanStep: 5000 })
    : { currency: 'toman', isToman: true, unit: _appTr('تومان', 'Toman'), minDisp: 10000, stepAttr: '5000', presets: [] };
  const balLabel = $('giftBalanceAmountLabel');
  if (balLabel) {
    balLabel.innerText = _appTr(`مبلغ هدیه (${balCfg.unit}):`, `Gift Amount (${balCfg.unit}):`);
  }
  const balInp = $('giftBalanceAmount');
  if (balInp) {
    _applyCurrencyPresetGrid('giftBalancePresetsGrid', balCfg.presets, 'giftBalanceAmount', balCfg.currency);
    balInp.min = String(balCfg.minDisp);
    balInp.step = balCfg.stepAttr;
    balInp.placeholder = balCfg.isToman
      ? '50,000'
      : String(window.convertTomanToDisplayNumber?.(50000, { currency: balCfg.currency }) || balCfg.minDisp);
    balInp.dir = 'ltr';
  }

  const rpCfg = typeof window.buildCurrencyInputConfig === 'function'
    ? window.buildCurrencyInputConfig([50000, 100000, 200000, 500000], 10000, { tomanStep: 5000 })
    : { currency: 'toman', isToman: true, unit: _appTr('تومان', 'Toman'), minDisp: 10000, stepAttr: '5000', presets: [] };
  const rpLabel = $('redPacketAmountLabel');
  if (rpLabel) {
    rpLabel.innerText = _appTr(`مبلغ کل پاکت شانس گروهی (${rpCfg.unit}):`, `Total Red Packet Pool (${rpCfg.unit}):`);
  }
  const rpInp = $('redPacketAmountInput');
  if (rpInp) {
    _applyCurrencyPresetGrid('redPacketPresetsGrid', rpCfg.presets, 'redPacketAmountInput', rpCfg.currency);
    rpInp.min = String(rpCfg.minDisp);
    rpInp.step = rpCfg.stepAttr;
    const minPerSlotStr = typeof window.formatDisplayMoney === 'function'
      ? window.formatDisplayMoney(5000)
      : `5,000 ${_appTr('تومان', 'Toman')}`;
    rpInp.placeholder = _appTr(`حداقل ${minPerSlotStr} به ازای هر نفر`, `Min ${minPerSlotStr} per person`);
    rpInp.dir = 'ltr';
  }

  const bal = window.lastUserData?.user?.wallet_balance || 0;
  const balDisp = _appFmtMoney(bal, { floorStars: true });
  const currBalEl = $('giftCurrentBalanceDisplay');
  const currBalUnit = $('giftBalanceUnit');
  if (currBalEl) currBalEl.innerText = balDisp.valueText;
  if (currBalUnit) currBalUnit.innerText = balDisp.unit;
  updateGiftCostDisplay();
}
window.syncGiftModalCurrencyUI = syncGiftModalCurrencyUI;

function openGiftModal() {
  const modal = $('giftModal');
  if (!modal) return;
  modal.classList.remove('hidden');
  switchGiftModalTab('new');
  setGiftType('BALANCE');
  setGiftDeliveryType('DIRECT');
  populateGiftServices();
  syncGiftModalCurrencyUI();
  $('giftCreatedSuccessBox')?.classList.add('hidden');
}

function closeGiftModal() {
  $('giftModal')?.classList.add('hidden');
}

function switchGiftModalTab(tab) {
  $('giftNewView')?.classList.toggle('hidden', tab !== 'new');
  $('giftHistoryView')?.classList.toggle('hidden', tab !== 'history');

  const activeClass = 'flex-1 py-2 px-3 rounded-xl font-bold transition flex items-center justify-center gap-1.5 text-xs bg-pink-600 text-white shadow-sm border-0';
  const inactiveClass = 'flex-1 py-2 px-3 rounded-xl font-medium transition flex items-center justify-center gap-1.5 text-xs t-muted hover:t-main bg-transparent border-0';

  const btnNew = $('giftTabBtn-new');
  const btnHistory = $('giftTabBtn-history');

  if (btnNew) {
    btnNew.className = tab === 'new' ? activeClass : inactiveClass;
    btnNew.setAttribute('aria-selected', tab === 'new' ? 'true' : 'false');
  }
  if (btnHistory) {
    btnHistory.className = tab === 'history' ? activeClass : inactiveClass;
    btnHistory.setAttribute('aria-selected', tab === 'history' ? 'true' : 'false');
  }

  if (tab === 'history') {
    loadGiftsHistory();
  }
}

let _giftSelectedService = null;

function openGiftServiceSelectModal() {
  const modal = $('giftServiceSelectModal');
  if (!modal) return;
  modal.classList.remove('hidden');
  renderGiftServiceSelectModalList();
}
window.openGiftServiceSelectModal = openGiftServiceSelectModal;

function closeGiftServiceSelectModal() {
  $('giftServiceSelectModal')?.classList.add('hidden');
}
window.closeGiftServiceSelectModal = closeGiftServiceSelectModal;

function renderGiftServiceSelectModalList() {
  const container = $('giftServiceSelectModalList');
  if (!container) return;
  const isEn = _appIsEn();
  const plans = window.lastUserData?.plans || [];
  if (!plans.length) {
    container.innerHTML = `<div class="p-4 rounded-xl card-inset text-center text-xs t-muted">${_appTr('هیچ بسته فعالی یافت نشد.', 'No active plans found.')}</div>`;
    return;
  }

  container.innerHTML = plans.map(p => {
    const isSelected = _giftSelectedService && _giftSelectedService.id === p.id;
    const baseGiftPrice = Number(p.original_price ?? p.price ?? 0);
    const giftDisp = typeof window.formatDisplayMoneyParts === 'function'
      ? window.formatDisplayMoneyParts(baseGiftPrice)
      : { valueText: baseGiftPrice.toLocaleString('en-US'), unit: _appTr('تومان', 'Toman') };
    const priceStr = giftDisp.valueText;
    const giftUnit = giftDisp.unit;
    const isTimeOnly = p.plan_type === 'time' || (p.duration_days > 0 && (!p.traffic_gb || p.traffic_gb <= 0));
    const isTrafficOnly = p.plan_type === 'traffic' || (p.traffic_gb > 0 && (!p.duration_days || p.duration_days <= 0));
    const daysWord = _appTr('روز', p.duration_days === 1 ? 'day' : 'days');
    const unlimLabel = _appTr('نامحدود', 'Unlimited');
    const durLabel = p.duration_days > 0 ? `${p.duration_days} ${daysWord}` : unlimLabel;
    const trafLabel = p.traffic_gb > 0 ? fmtTraffic(p.traffic_gb, { html: false }) : unlimLabel;

    let specsHtml = '';
    if (isTimeOnly) {
      specsHtml = `<span class="inline-flex items-center gap-1 font-sans"><img src="/static/img/icons/clock.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 inline-block" alt="" /><b class="t-main">${durLabel}</b></span>`;
    } else if (isTrafficOnly) {
      specsHtml = `<span class="inline-flex items-center gap-1 font-sans" dir="ltr"><img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 inline-block" alt="" /><b class="font-sans num-bidi t-main">${fmtTraffic(p.traffic_gb, { html: false })}</b></span>`;
    } else {
      specsHtml = `
        <span class="inline-flex items-center gap-1 font-sans"><img src="/static/img/icons/clock.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 inline-block" alt="" /><b class="t-main">${durLabel}</b></span>
        <span class="inline-flex items-center gap-1 font-sans" dir="ltr"><img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 inline-block" alt="" /><b class="font-sans num-bidi t-main">${trafLabel}</b></span>
      `;
    }

    const priceHtml = `
      <div class="flex items-center gap-1 shrink-0" dir="${isEn ? 'ltr' : 'rtl'}">
        <span class="text-xs font-bold t-pink font-sans num-bidi">${priceStr}</span>
        <span class="text-[11px] t-muted">${giftUnit}</span>
      </div>
    `;
    const infoHtml = `
      <div class="space-y-1 min-w-0 ${isEn ? 'text-left' : 'text-left pl-1'} flex-1">
        <b class="text-xs t-main block truncate">${formatPlanTitle(p.name, { iconPosition: 'left' })}</b>
        <div class="flex items-center justify-start gap-2 text-[11px] t-muted" dir="ltr">
          ${specsHtml}
        </div>
      </div>
    `;

    return `
      <div data-act="selectGiftService" data-args="[${Number(p.id)}]" dir="${isEn ? 'ltr' : 'rtl'}" class="cursor-pointer card-inset p-3 rounded-2xl border ${isSelected ? 'border-pink-500 bg-pink-500/10' : 'border-card-border hover:border-pink-500/50'} flex items-center justify-between gap-2.5 transition">
        ${isEn ? `${infoHtml}${priceHtml}` : `${priceHtml}${infoHtml}`}
      </div>
    `;
  }).join('');
}

function selectGiftService(serviceId) {
  const plans = window.lastUserData?.plans || [];
  const chosen = plans.find(p => p.id === serviceId);
  if (!chosen) return;
  _giftSelectedService = chosen;

  const titleEl = $('giftSelectedServiceTitle');
  const specsEl = $('giftSelectedServiceSpecs');
  const hiddenInp = $('giftServiceSelect');

  const iconEl = $('giftSelectedServiceIcon');

  if (titleEl) titleEl.innerHTML = formatPlanTitle(chosen.name, { iconPosition: 'left' });
  if (iconEl) iconEl.classList.add('hidden');
  if (specsEl) {
    const parts = [];
    if (chosen.duration_days > 0) parts.push(`${chosen.duration_days} ${_appTr('روز', chosen.duration_days === 1 ? 'day' : 'days')}`);
    if (chosen.traffic_gb > 0) parts.push(fmtTraffic(chosen.traffic_gb, { html: false }));
    const priceText = _appFmtMoney(chosen.original_price ?? chosen.price ?? 0).fullText;
    parts.push(priceText);
    specsEl.innerText = parts.join(' • ');
    specsEl.classList.remove('hidden');
  }
  if (hiddenInp) hiddenInp.value = chosen.id;

  updateGiftCostDisplay();
  closeGiftServiceSelectModal();
  hapticFeedback('selection');
}
window.selectGiftService = selectGiftService;

function setGiftType(type) {
  currentGiftType = type;
  const isBal = type === 'BALANCE';
  const isSvc = type === 'SERVICE';
  const isDrop = type === 'RED_PACKET';
  $('giftBalanceSection')?.classList.toggle('hidden', !isBal);
  $('giftServiceSection')?.classList.toggle('hidden', !isSvc);
  $('giftRedPacketSection')?.classList.toggle('hidden', !isDrop);
  $('giftDeliveryModelSection')?.classList.toggle('hidden', isDrop);
  if (isDrop) {
    $('giftReceiverSection')?.classList.add('hidden');
  } else {
    $('giftReceiverSection')?.classList.toggle('hidden', currentGiftDelivery !== 'DIRECT');
  }

  const activeBtnClass = 'py-2 px-2.5 rounded-xl bg-pink-600 text-white font-bold text-xs flex items-center justify-center gap-1.5 transition shadow-sm border border-pink-500/40';
  const inactiveBtnClass = 'py-2 px-2.5 rounded-xl card-inset border border-card-border t-muted hover:t-main font-medium text-xs flex items-center justify-center gap-1.5 transition';

  const btnBal = $('giftTypeBtn-balance');
  const btnSvc = $('giftTypeBtn-service');
  const btnDrop = $('giftTypeBtn-redpacket');
  if (btnBal) {
    btnBal.className = isBal ? activeBtnClass : inactiveBtnClass;
    btnBal.setAttribute('aria-selected', isBal ? 'true' : 'false');
  }
  if (btnSvc) {
    btnSvc.className = isSvc ? activeBtnClass : inactiveBtnClass;
    btnSvc.setAttribute('aria-selected', isSvc ? 'true' : 'false');
  }
  if (btnDrop) {
    btnDrop.className = `col-span-2 ${isDrop ? activeBtnClass : inactiveBtnClass}`;
    btnDrop.setAttribute('aria-selected', isDrop ? 'true' : 'false');
  }
  updateGiftCostDisplay();
}

function setGiftDeliveryType(type) {
  currentGiftDelivery = type;
  const isDirect = type === 'DIRECT';
  $('giftReceiverSection')?.classList.toggle('hidden', !isDirect);

  const activeBtnClass = 'py-2.5 px-3 rounded-xl bg-pink-600 text-white font-bold text-xs flex items-center justify-center gap-1.5 transition shadow-sm border border-pink-500/40';
  const inactiveBtnClass = 'py-2.5 px-3 rounded-xl card-inset border border-card-border t-muted hover:t-main font-medium text-xs flex items-center justify-center gap-1.5 transition';

  const btnDir = $('giftDeliveryBtn-direct');
  const btnLink = $('giftDeliveryBtn-link');
  if (btnDir) {
    btnDir.className = isDirect ? activeBtnClass : inactiveBtnClass;
    btnDir.setAttribute('aria-selected', isDirect ? 'true' : 'false');
  }
  if (btnLink) {
    btnLink.className = !isDirect ? activeBtnClass : inactiveBtnClass;
    btnLink.setAttribute('aria-selected', !isDirect ? 'true' : 'false');
  }
}

function setGiftBalancePreset(amount) {
  const inp = $('giftBalanceAmount');
  if (inp) {
    const val = typeof window.convertTomanToDisplayNumber === 'function'
      ? window.convertTomanToDisplayNumber(amount)
      : amount;
    inp.value = val > 0 ? String(val) : '';
    updateGiftCostDisplay();
  }
}

function populateGiftServices() {
  const plans = window.lastUserData?.plans || [];
  if (plans.length > 0 && !_giftSelectedService) {
    selectGiftService(plans[0].id);
  }
}

function _readTomanFromDisplayInput(el) {
  if (!el) return 0;
  return typeof window.convertDisplayNumberToToman === 'function'
    ? window.convertDisplayNumberToToman(el.value)
    : Math.max(0, Math.round(Number(el.value || 0)));
}

function updateGiftCostDisplay() {
  let cost = 0;
  if (currentGiftType === 'BALANCE') {
    cost = Math.max(0, _readTomanFromDisplayInput($('giftBalanceAmount')));
  } else if (currentGiftType === 'RED_PACKET') {
    cost = Math.max(0, _readTomanFromDisplayInput($('redPacketAmountInput')));
  } else {
    cost = Math.max(0, Number(_giftSelectedService?.original_price ?? _giftSelectedService?.price ?? 0));
  }
  const costDisp = _appFmtMoney(cost);
  const costEl = $('giftCostDisplay');
  const costUnit = $('giftCostUnit');
  if (costEl) costEl.innerText = costDisp.valueText;
  if (costUnit) costUnit.innerText = costDisp.unit;
}

async function submitCreateGift() {
  if (currentGiftType === 'RED_PACKET') {
    if (typeof window.submitCreateRedPacket === 'function') {
      return window.submitCreateRedPacket();
    }
    return;
  }
  const btn = $('submitCreateGiftBtn');
  if (btn) btn.disabled = true;

  try {
    const payload = {
      delivery_type: currentGiftDelivery,
      gift_type: currentGiftType,
      message: $('giftMessageInput')?.value.trim() || ''
    };

    if (currentGiftType === 'BALANCE') {
      const amt = _readTomanFromDisplayInput($('giftBalanceAmount'));
      if (!amt || amt < 10000) {
        const minDispStr = _appFmtMoney(10000).fullText;
        showToast(_appTr(`⚠️ حداقل مبلغ هدیه اعتبار ${minDispStr} می‌باشد.`, `⚠️ Minimum balance gift amount is ${minDispStr}.`));
        if (btn) btn.disabled = false;
        return;
      }
      payload.amount = amt;
    } else {
      const svcId = _giftSelectedService?.id || $('giftServiceSelect')?.value;
      if (!svcId) {
        showToast(_appTr('⚠️ لطفاً بسته مورد نظر را انتخاب فرمایید.', '⚠️ Please select a plan.'));
        if (btn) btn.disabled = false;
        return;
      }
      payload.service_id = Number(svcId);
    }

    if (currentGiftDelivery === 'DIRECT') {
      let rec = $('giftReceiverInput')?.value.trim() || '';
      if (!rec) {
        showToast(_appTr('⚠️ لطفاً آیدی یا شناسه عددی تلگرام گیرنده را وارد فرمایید.', '⚠️ Please enter the recipient Telegram @username or numeric ID.'));
        if (btn) btn.disabled = false;
        return;
      }
      rec = rec.replace(/^@+/, '');
      payload.receiver = rec;
      payload.receiver_target = rec;
    }

    const res = await window.api.createGift(payload);
    if (!res || !res.ok) {
      const errMsg = res?.message || res?.data?.message || _appTr('خطا در ثبت هدیه', 'Failed to create gift');
      showToast(`❌ ${errMsg}`);
      hapticFeedback('error');
      return;
    }

    hapticFeedback('success');
    showToast(_appTr('🎉 کارت هدیه با موفقیت صادر شد!', '🎉 Gift created successfully!'));

    const d = res.data || res || {};
    const successBox = $('giftCreatedSuccessBox');
    if (successBox) {
      successBox.classList.remove('hidden');
      const codeInput = $('giftCreatedCodeInput');
      if (codeInput) codeInput.value = d.code || '';
      const linkInput = $('giftCreatedLinkInput');
      if (linkInput) linkInput.value = d.share_url || d.claim_url || (d.code ? `https://t.me/${window.botUsername || ''}?start=gift_${d.code}` : '');
      const notice = $('giftCreatedNotice');
      if (notice) {
        if (currentGiftDelivery === 'DIRECT') {
          notice.innerText = _appTr(
            'هدیه به دوستتان تحویل شد و پیام تبریک به همراه دکمه فعال‌سازی در تلگرام برای ایشان ارسال گردید.',
            'The gift has been delivered! Your friend received a Telegram notification with a button to claim it.'
          );
        } else {
          notice.innerText = _appTr(
            'لینک بالا را کپی کرده و برای دوستتان ارسال نمایید تا با یک کلیک هدیه را دریافت کند.',
            'Copy the link above and send it to your friend so they can claim it with one click.'
          );
        }
      }
    }

    if (d.cost) {
      const balEl = $('giftCurrentBalanceDisplay');
      const balUnitEl = $('giftBalanceUnit');
      if (balEl) {
        const cur = Number(window.lastUserData?.user?.wallet_balance || 0);
        const updDisp = _appFmtMoney(Math.max(0, cur - d.cost), { floorStars: true });
        balEl.innerText = updDisp.valueText;
        if (balUnitEl) balUnitEl.innerText = updDisp.unit;
      }
    }

    try {
      if (typeof window.syncUserDataWithApi === 'function') {
        window.syncUserDataWithApi();
      }
    } catch (e) {
      console.warn('Error syncing after gift create:', e);
    }
  } catch (err) {
    console.error('submitCreateGift error:', err);
    showToast(_appTr('❌ خطا در ارتباط با سرور.', '❌ Server connection error.'));
  } finally {
    if (btn) btn.disabled = false;
  }
}

function copyGiftShareLink() {
  const linkInp = $('giftCreatedLinkInput');
  if (!linkInp || !linkInp.value) return;
  copyToClipboard(linkInp.value);
  showToast(_appTr('📋 لینک هدیه در کلیپ‌بورد کپی شد!', '📋 Gift link copied to clipboard!'));
  hapticFeedback('selection');
}

function copyGiftCode() {
  const codeInp = $('giftCreatedCodeInput');
  if (!codeInp || !codeInp.value) return;
  copyToClipboard(codeInp.value);
  showToast(_appTr('📋 کد اختصاصی هدیه کپی شد!', '📋 Gift code copied to clipboard!'));
  hapticFeedback('selection');
}

async function submitClaimVoucher() {
  const inp = $('claimVoucherInput') || $('voucherCodeInput');
  const code = inp?.value.trim().toUpperCase();
  if (!code) {
    showToast(_appTr('⚠️ لطفاً کد هدیه را وارد فرمایید.', '⚠️ Please enter the gift code.'));
    return;
  }

  try {
    const res = await window.api.claimGift(code);
    if (!res || !res.ok) {
      showToast(`❌ ${res?.message || _appTr('کد هدیه نامعتبر است یا قبلاً استفاده شده.', 'Invalid or already used gift code.')}`);
      hapticFeedback('error');
      return;
    }
    hapticFeedback('success');
    const isEn = _appIsEn();
    const giftType = res.gift_type || res.data?.gift_type;
    const amount = res.amount || res.data?.amount;
    const serviceName = res.service_name || res.data?.service_name;
    const balDispText = _appFmtMoney(amount || 0).fullText;
    const giftTitle = giftType === 'BALANCE'
      ? (isEn ? `${balDispText} wallet credit` : `${balDispText} اعتبار کیف پول`)
      : (isEn ? `"${serviceName || 'Plan'}" subscription` : `اشتراک «${serviceName || 'سرویس'}»`);
    showToast(isEn ? `🎉 Congrats! Gift (${giftTitle}) claimed and added to your account!` : `🎉 تبریک! هدیه ${giftTitle} دریافت و به حسابتان اضافه شد!`);
    inp.value = '';
    try {
      if (typeof window.syncUserDataWithApi === 'function') window.syncUserDataWithApi();
    } catch (e) {
      console.warn('Error syncing after claim voucher:', e);
    }
    loadGiftsHistory();
  } catch (err) {
    showToast(_appTr('❌ خطا در دریافت کد هدیه.', '❌ Failed to claim gift code.'));
  }
}

async function loadGiftsHistory() {
  if (typeof window.renderRedPacketsHistory === 'function') {
    window.renderRedPacketsHistory();
  }
  const container = $('giftsHistoryContainer');
  if (!container) return;
  container.innerHTML = `<div class="p-3 rounded-xl card-inset text-center text-xs t-muted">${_appTr('در حال دریافت تاریخچه...', 'Loading history...')}</div>`;

  try {
    const isEn = _appIsEn();
    const res = await window.api.getGiftsHistory();
    const giftsObj = res?.gifts || res?.data?.gifts;
    const sent = giftsObj?.sent || res?.sent_gifts || res?.data?.sent_gifts || (Array.isArray(giftsObj) ? giftsObj : []);
    if (!res || !res.ok || !sent.length) {
      container.innerHTML = `<div class="p-3 rounded-xl card-inset text-center text-xs t-muted">${_appTr('هنوز هدیه‌ای ارسال نکرده‌اید.', 'You have not sent any gifts yet.')}</div>`;
      return;
    }
    container.innerHTML = sent.map(g => {
      const isClaimed = g.is_claimed;
      const statusBadge = isClaimed
        ? `<span class="text-emerald-500 font-bold text-[11px] bg-emerald-500/10 px-2 py-0.5 rounded-full inline-flex items-center gap-1"><img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3 h-3 inline-block" alt="" />${_appTr('دریافت شده', 'Claimed')}</span>`
        : `<span class="text-amber-500 font-bold text-[11px] bg-amber-500/10 px-2 py-0.5 rounded-full inline-flex items-center gap-1"><img src="/static/img/icons/clock.svg?v=fl2" class="ui-icon-img w-3 h-3 inline-block" alt="" />${_appTr('در انتظار دریافت', 'Pending')}</span>`;
      const desc = g.gift_type === 'BALANCE'
        ? (isEn ? `${_appFmtMoney(g.amount).fullText} wallet credit` : `${_appFmtMoney(g.amount).fullText} شارژ کیف پول`)
        : (isEn ? `${escapeHtml(g.service_name || 'Plan')} subscription` : `اشتراک ${escapeHtml(g.service_name || 'سرویس')}`);
      const rec = g.receiver_username
        ? `<span dir="ltr">@${escapeHtml(g.receiver_username)}</span>`
        : (g.receiver_telegram_id ? `<span dir="ltr">${escapeHtml(String(g.receiver_telegram_id))}</span>` : _appTr('از طریق لینک هدیه', 'Via gift link'));
      const dateStr = g.created_at_jalali || (g.created_at && window.formatDateToJalali ? window.formatDateToJalali(g.created_at) : '');
      const shareUrl = g.share_url || `https://t.me?start=gift_${g.code}`;
      return `
        <div class="card-inset p-2.5 rounded-xl space-y-1.5 text-xs">
          <div class="flex justify-between items-center">
            <b class="t-main text-[11px]">${desc}</b>
            ${statusBadge}
          </div>
          <div class="flex justify-between items-center text-[11px] t-muted">
            <span>${_appTr('گیرنده:', 'Recipient:')} <code class="font-sans num-bidi">${rec}</code></span>
            <span dir="ltr" class="font-sans num-bidi">${toEnglishDigits(dateStr)}</span>
          </div>
          <div class="flex items-center justify-between text-[11px] border-t border-card-border pt-1 gap-2" dir="ltr">
            <div class="flex items-center gap-1.5 min-w-0">
              <span class="font-sans num-bidi t-muted text-[11px] select-all">${escapeHtml(g.code || '')}</span>
              <button type="button" data-copy-code="${escapeHtml(g.code || '')}" class="btn-copy-gift-code p-1 rounded-md t-accent hover:text-cyan-300 hover:bg-cyan-500/10 active:scale-95 transition shrink-0" title="${_appTr('کپی کد', 'Copy code')}"><img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" alt="${_appTr('کپی', 'Copy')}" /></button>
            </div>
            ${!isClaimed ? `<button type="button" data-copy-link="${escapeHtml(shareUrl)}" class="btn-copy-gift-link text-[11px] t-pink hover:text-pink-300 font-bold flex items-center gap-1 active:scale-95 transition shrink-0" title="${_appTr('کپی لینک', 'Copy link')}"><img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" alt="" /> ${_appTr('کپی لینک', 'Copy Link')}</button>` : '<span></span>'}
          </div>
        </div>
      `;
    }).join('');

    container.querySelectorAll('.btn-copy-gift-link').forEach(btn => {
      btn.onclick = () => {
        if (btn.dataset.copyLink) {
          copyToClipboard(btn.dataset.copyLink);
          showToast(_appTr('لینک کپی شد!', 'Link copied!'));
        }
      };
    });
    container.querySelectorAll('.btn-copy-gift-code').forEach(btn => {
      btn.onclick = () => {
        if (btn.dataset.copyCode) {
          copyToClipboard(btn.dataset.copyCode);
          showToast(_appTr('کد کپی شد!', 'Code copied!'));
        }
      };
    });
  } catch (err) {
    container.innerHTML = `<div class="p-3 rounded-xl card-inset text-center text-xs t-muted">${_appTr('خطا در بارگذاری تاریخچه.', 'Failed to load history.')}</div>`;
  }
}

window.openGiftModal = openGiftModal;
window.closeGiftModal = closeGiftModal;
window.switchGiftModalTab = switchGiftModalTab;
window.setGiftType = setGiftType;
window.setGiftDeliveryType = setGiftDeliveryType;
window.setGiftBalancePreset = setGiftBalancePreset;
window.updateGiftCostDisplay = updateGiftCostDisplay;
window.submitCreateGift = submitCreateGift;
window.copyGiftShareLink = copyGiftShareLink;
window.copyGiftCode = copyGiftCode;
window.submitClaimVoucher = submitClaimVoucher;
window.loadGiftsHistory = loadGiftsHistory;
window.populateGiftServices = populateGiftServices;

// ========================================================
// DIGITAL INVOICE & OFFICIAL RECEIPT CONTROLLERS
// ========================================================
let currentInvoiceData = null;
let currentInvoiceType = '';

const invoiceClientCache = new Map();

function renderInvoiceModalFields(inv, orderId) {
  currentInvoiceData = inv;
  $('invNumberDisplay').innerText = inv.invoice_number || `INV-${orderId}`;
  $('invDateDisplay').innerText = `${inv.date_jalali} - ${inv.time_jalali}`;
  $('invSellerName').innerText = inv.seller?.name || _appTr('سرویس ابری رمنا', 'Remna Cloud Service');
  if ($('invSellerDefaultIcon')) $('invSellerDefaultIcon').classList.remove('hidden');
  const bName = inv.buyer?.name || _appTr('کاربر گرامی', 'Valued User');
  const bId = inv.buyer?.telegram_id || '';
  if ($('invBuyerName')) $('invBuyerName').innerText = bName;
  if ($('invBuyerId')) {
    $('invBuyerId').innerText = bId ? String(bId) : '';
    $('invBuyerId').className = bId ? 'text-[11px] text-slate-400 font-sans block w-full select-all text-left' : 'hidden';
  }

  const rawItemTitle = (inv.item?.title || _appTr('بسته اشتراک', 'Subscription Plan')).trim();
  const emojiRegex = /([\uD800-\uDBFF][\uDC00-\uDFFF]|[\u2600-\u27BF]|\p{Extended_Pictographic}|\p{Emoji_Presentation})/gu;
  const emojiMatches = rawItemTitle.match(emojiRegex);
  let cleanItemTitle = rawItemTitle.replace(emojiRegex, '').trim() || rawItemTitle;
  cleanItemTitle = cleanItemTitle.replace(/\s*\([^)]*(?:GB|روز|day)[^)]*\)/gi, '').trim();
  let itemIcon = (emojiMatches && emojiMatches[0]) ? emojiMatches[0] : 'package';
  if (!emojiMatches || !emojiMatches.length) {
    const lowerTitle = rawItemTitle.toLowerCase();
    if (lowerTitle.includes('طلایی') || lowerTitle.includes('gold')) itemIcon = 'medal-gold';
    else if (lowerTitle.includes('نقره') || lowerTitle.includes('silver')) itemIcon = 'medal-silver';
    else if (lowerTitle.includes('برنز') || lowerTitle.includes('bronze')) itemIcon = 'medal-bronze';
    else if (lowerTitle.includes('الماس') || lowerTitle.includes('diamond')) itemIcon = 'diamond';
    else if (lowerTitle.includes('ویژه') || lowerTitle.includes('vip')) itemIcon = 'crown';
    else if (lowerTitle.includes('حجم') || inv.item?.badge === 'traffic') itemIcon = 'zap';
    else if (lowerTitle.includes('زمان') || lowerTitle.includes('روز') || inv.item?.badge === 'time') itemIcon = 'clock';
  }

  $('invItemTitle').innerText = cleanItemTitle;
  if ($('invItemIcon')) {
    $('invItemIcon').innerHTML = typeof uiEmojiIcon === 'function' ? uiEmojiIcon(itemIcon, 'w-5 h-5 inline-block') : itemIcon;
  }
  $('invItemSpecs').innerText = `${inv.item?.traffic_text || ''} | ${inv.item?.duration_text || ''}`;
  const invAmtRaw = Number(inv.payment?.amount_toman || 0);
  const invDisp = _appFmtMoney(invAmtRaw);
  $('invItemAmount').innerText = invDisp.fullText;

  $('invFinalAmountToman').innerText = invDisp.valueText;
  if ($('invFinalAmountUnit')) $('invFinalAmountUnit').innerText = invDisp.unit;
  const rialEl = $('invFinalAmountRial');
  if (rialEl) {
    rialEl.classList.toggle('hidden', invDisp.currency !== 'toman');
    rialEl.innerHTML = `(<span class="num-bidi font-sans">${Number(invAmtRaw * 10).toLocaleString('en-US')}</span> ${_appTr('ریال', 'Rial')})`;
  }
  $('invTrackingCode').innerText = inv.payment?.tracking_code || `TRX-${orderId}`;

  const statusEl = $('invPaymentStatus');
  if (statusEl) {
    let statusText = inv.payment?.status || inv.payment?.status_label || _appTr('پرداخت شده', 'Paid');
    if (statusText === 'پرداخت شده و فعال') statusText = _appIsEn() ? 'Paid & Active' : 'پرداخت شده';
    const lowerStatus = String(statusText).toLowerCase();
    let iconSvg = '<img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3 h-3 inline-block" alt="" />';
    let badgeClass = 'bg-emerald-500/15 border-emerald-500/30 text-emerald-600 dark:text-emerald-400';
    if (lowerStatus.includes('ناموفق') || lowerStatus.includes('لغو') || lowerStatus.includes('fail') || lowerStatus.includes('cancel') || lowerStatus.includes('reject')) {
      iconSvg = '<img src="/static/img/icons/close.svg?v=fl2" class="ui-icon-img w-3 h-3 inline-block" alt="" />';
      badgeClass = 'bg-rose-500/15 border-rose-500/30 text-rose-600 dark:text-rose-400';
    } else if (lowerStatus.includes('انتظار') || lowerStatus.includes('pending')) {
      iconSvg = '<img src="/static/img/icons/clock.svg?v=fl2" class="ui-icon-img w-3 h-3 inline-block" alt="" />';
      badgeClass = 'bg-amber-500/15 border-amber-500/30 text-amber-600 dark:text-amber-400';
    } else if (lowerStatus.includes('مسترد') || lowerStatus.includes('refund')) {
      iconSvg = '<img src="/static/img/icons/sync.svg?v=fl2" class="ui-icon-img w-3 h-3 inline-block" alt="" />';
      badgeClass = 'bg-purple-500/15 border-purple-500/30 text-purple-600 dark:text-purple-400';
    }
    let icon = iconSvg;
    statusEl.className = 'inline-block';
    statusEl.innerHTML = `<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full border ${badgeClass} text-[11px] font-bold shadow-xs select-none"><span>${escapeHtml(statusText)}</span> <span>${icon}</span></span>`;
  }

  const dedStatusEl = $('invWalletDeductionStatus');
  if (dedStatusEl) {
    const note = inv.payment?.deduction_note || (inv.payment?.is_paid ? _appTr('کسر شده از موجودی کیف پول', 'Deducted from wallet balance') : _appTr('هیچ هزینه‌ای کسر نشده است', 'No amount deducted'));
    const isPaid = inv.payment?.is_paid;
    dedStatusEl.innerText = note;
    dedStatusEl.className = `text-xs font-semibold ${isPaid ? 'text-emerald-500' : 'text-slate-400'}`;
  }
}

async function openInvoiceModal(orderId, itemType = '') {
  if (!orderId) return;
  const modal = $('invoiceModal');
  if (!modal) return;
  window.activeInvoiceModalOrderId = String(orderId);

  let effectiveType = itemType || '';
  if (!effectiveType) {
    const tx = (window.lastUserData?.transactions || []).find(t => String(t.id) === String(orderId));
    if (tx && tx.type) effectiveType = tx.type;
  }
  const clientKey = `${effectiveType || 'ord'}:${orderId}`;

  // SWR: Instant render if cached in client memory (0ms perceived wait)
  if (invoiceClientCache.has(clientKey) || invoiceClientCache.has(orderId)) {
    currentInvoiceType = effectiveType;
    const cachedData = invoiceClientCache.get(clientKey);
    if (cachedData) {
      renderInvoiceModalFields(cachedData, orderId);
    } else {
      renderInvoiceModalFields(invoiceClientCache.get(orderId), orderId);
    }
    modal.classList.remove('hidden');
    // Silently revalidate in background
    window.api.getInvoice(orderId, effectiveType).then(res => {
      if (res && res.ok && res.data) {
        invoiceClientCache.set(clientKey, res.data);
        if (window.activeInvoiceModalOrderId === String(orderId)) {
          renderInvoiceModalFields(res.data, orderId);
        }
      }
    }).catch(() => {});
    return;
  }

  // SWR 2: Immediate synthesize from transaction history in memory for 0ms perceived latency
  const tx = (window.lastUserData?.transactions || []).find(t => String(t.id) === String(orderId));
  if (tx) {
    if (!effectiveType && tx.type) effectiveType = tx.type;
    const fallbackInv = {
      order_id: tx.id,
      invoice_number: `INV-${String(tx.id).padStart(5, '0')}`,
      date_jalali: tx.date_jalali ? String(tx.date_jalali).split(' ')[0] : '—',
      time_jalali: tx.date_jalali && String(tx.date_jalali).includes('-') ? String(tx.date_jalali).split('-')[1]?.trim() : '—',
      seller: {
        name: _appTr('سرویس ابری رمنا', 'Remna Cloud Service'),
        support: _appTr('پشتیبانی ربات تلگرام', 'Telegram Bot Support'),
      },
      buyer: {
        name: window.lastUserData?.user?.first_name || window.lastUserData?.user?.username || _appTr('کاربر گرامی', 'Valued User'),
        telegram_id: window.lastUserData?.user?.id,
        phone: window.lastUserData?.user?.phone_number || '—'
      },
      item: {
        title: tx.title || (tx.type === 'order' ? (_appIsEn() ? `Subscription Order #${tx.id}` : `سفارش اشتراک #${tx.id}`) : _appTr('تراکنش کیف پول', 'Wallet Transaction')),
        specs: tx.traffic_gb ? `${fmtTraffic(tx.traffic_gb, { html: false })} — ${tx.duration_days || 30} ${_appTr('روز', 'days')}` : _appTr('خدمات شبکه ابری', 'Cloud Network Services'),
        amount_toman: tx.amount || 0,
        amount_rial: (tx.amount || 0) * 10
      },
      payment: {
        is_paid: tx.status === 'موفق' || tx.status === 'تایید شده' || tx.status === 'approved' || tx.status === 'paid' || tx.status === 'Completed' || tx.status === 'Success',
        status: tx.status || (tx.type === 'topup' ? _appTr('تایید و شارژ شده', 'Confirmed & Credited') : _appTr('پرداخت شده', 'Paid')),
        status_label: tx.status || _appTr('موفق', 'Success'),
        tracking_code: tx.type === 'topup'
          ? `TRX-TOP-${String(((Number(tx.id) || 1) * 7919) % 100000000).padStart(8, '0')}`
          : `TRX-${String(((Number(tx.id) || 1) * 7919) % 100000000).padStart(8, '0')}`,
        deduction_note: tx.type === 'topup' ? _appTr('واریز به موجودی کیف پول', 'Added to wallet balance') : _appTr('کسر شده از موجودی کیف پول', 'Deducted from wallet balance')
      }
    };
    invoiceClientCache.set(clientKey, fallbackInv);
    currentInvoiceType = effectiveType;
    renderInvoiceModalFields(fallbackInv, orderId);
    modal.classList.remove('hidden');

    window.api.getInvoice(orderId, effectiveType).then(res => {
      if (res && res.ok && res.data) {
        invoiceClientCache.set(clientKey, res.data);
        if (window.activeInvoiceModalOrderId === String(orderId)) {
          renderInvoiceModalFields(res.data, orderId);
        }
      }
    }).catch(() => {});
    return;
  }

  modal.classList.remove('hidden');
  $('invNumberDisplay').innerText = _appTr('در حال استخراج...', 'Loading...');
  $('invDateDisplay').innerText = '--';
  $('invSellerName').innerText = '...';
  if ($('invBuyerName')) $('invBuyerName').innerText = '...';
  if ($('invBuyerId')) $('invBuyerId').innerText = '--';
  $('invItemTitle').innerText = _appTr('در حال دریافت اطلاعات فاکتور...', 'Fetching invoice details...');
  $('invItemSpecs').innerText = '';
  $('invItemAmount').innerText = '--';
  $('invFinalAmountToman').innerText = '--';
  $('invFinalAmountRial').innerText = '';
  $('invTrackingCode').innerText = 'TRX-........';

  try {
    const res = await window.api.getInvoice(orderId, effectiveType);
    if (!res || !res.ok || !res.data) {
      showToast(`❌ ${res?.message || _appTr('فاکتور یافت نشد.', 'Invoice not found.')}`);
      closeInvoiceModal();
      return;
    }

    currentInvoiceType = effectiveType || res.data.type || '';
    invoiceClientCache.set(clientKey, res.data);
    renderInvoiceModalFields(res.data, orderId);
  } catch (err) {
    console.warn('Failed loading invoice:', err);
    showToast(_appTr('❌ خطا در بارگذاری اطلاعات فاکتور.', '❌ Failed to load invoice details.'));
    closeInvoiceModal();
  }
}

function closeInvoiceModal() {
  $('invoiceModal')?.classList.add('hidden');
}

async function sendCurrentInvoiceTelegram() {
  if (!currentInvoiceData || !currentInvoiceData.order_id) {
    showToast(_appTr('⚠️ اطلاعات فاکتور در دسترس نیست.', '⚠️ Invoice details unavailable.'));
    return;
  }
  const btn = $('sendInvoiceTelegramBtn');
  if (btn) btn.disabled = true;

  try {
    const res = await window.api.sendInvoiceToTelegram(
      currentInvoiceData.order_id,
      currentInvoiceType || currentInvoiceData.type || ''
    );
    if (res && res.ok) {
      hapticFeedback('success');
      showToast(_appTr('🎉 فاکتور رسمی به پیوی تلگرام شما ارسال شد!', '🎉 Official invoice sent to your Telegram DM!'));
    } else {
      showToast(`❌ ${res?.message || _appTr('خطا در ارسال پیام به تلگرام', 'Failed to send message to Telegram')}`);
    }
  } catch (err) {
    showToast(_appTr('❌ خطا در ارتباط با سرور.', '❌ Server connection error.'));
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function generateInvoiceShareCard(invData) {
  const inv = invData || currentInvoiceData;
  if (!inv) return null;

  const canvas = document.createElement('canvas');
  canvas.width = 640;
  canvas.height = 840;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;

  // 1. Dark Luxury Obsidian Gradient Background
  const bgGrad = ctx.createLinearGradient(0, 0, 640, 840);
  bgGrad.addColorStop(0, '#0a0f1d');
  bgGrad.addColorStop(0.5, '#0f172a');
  bgGrad.addColorStop(1, '#1e1b4b');
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, 640, 840);

  // 2. Ambient Glowing Orbs
  const glow1 = ctx.createRadialGradient(80, 80, 10, 80, 80, 240);
  glow1.addColorStop(0, 'rgba(6, 182, 212, 0.22)');
  glow1.addColorStop(1, 'transparent');
  ctx.fillStyle = glow1;
  ctx.fillRect(0, 0, 640, 840);

  const glow2 = ctx.createRadialGradient(560, 760, 10, 560, 760, 260);
  glow2.addColorStop(0, 'rgba(139, 92, 246, 0.22)');
  glow2.addColorStop(1, 'transparent');
  ctx.fillStyle = glow2;
  ctx.fillRect(0, 0, 640, 840);

  // 3. Inner Card Border & Glass Container
  ctx.save();
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.12)';
  ctx.lineWidth = 2;
  ctx.strokeRect(24, 24, 592, 792);

  // 4. Header Badge: Official Digital Receipt
  const isEn = _appIsEn();
  const canvasFont = isEn ? 'Inter, sans-serif' : 'Vazirmatn, sans-serif';
  const primaryAlign = isEn ? 'left' : 'right';
  const oppAlign = isEn ? 'right' : 'left';
  const primaryOuterX = isEn ? 48 : 592;
  const oppOuterX = isEn ? 592 : 48;
  const boxPrimaryX = isEn ? 68 : 572;
  const boxOppX = isEn ? 572 : 68;
  const ticketPrimaryX = isEn ? 70 : 570;

  ctx.fillStyle = '#06b6d4';
  ctx.font = `bold 22px ${canvasFont}`;
  ctx.textAlign = primaryAlign;
  ctx.fillText(_appTr('⚡ رسید رسمی پرداخت و اشتراک رمنا', '⚡ Remna Official Payment Receipt'), primaryOuterX, 72);

  ctx.fillStyle = '#94a3b8';
  ctx.font = `13px ${canvasFont}`;
  ctx.fillText(_appTr('تاییدیه رسمی تراکنش معتبر سرویس ابری', 'Official Verified Cloud Transaction'), primaryOuterX, 98);

  // Invoice Number & Date (Opposite corner)
  ctx.textAlign = oppAlign;
  ctx.fillStyle = '#38bdf8';
  ctx.font = 'bold 15px sans-serif';
  const invNumber = inv.invoice_number || `INV-${inv.order_id || '00000'}`;
  ctx.fillText(invNumber, oppOuterX, 72);

  ctx.fillStyle = '#94a3b8';
  ctx.font = '13px sans-serif';
  ctx.fillText(`${inv.date_jalali || '—'} ${inv.time_jalali || ''}`, oppOuterX, 96);

  // Divider Line
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.1)';
  ctx.beginPath();
  ctx.moveTo(48, 120);
  ctx.lineTo(592, 120);
  ctx.stroke();

  // 5. Buyer Box
  ctx.fillStyle = 'rgba(255, 255, 255, 0.04)';
  ctx.fillRect(48, 140, 544, 88);
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
  ctx.strokeRect(48, 140, 544, 88);

  ctx.textAlign = primaryAlign;
  ctx.fillStyle = '#94a3b8';
  ctx.font = `13px ${canvasFont}`;
  ctx.fillText(_appTr('👤 مشترک سرویس:', '👤 Subscriber:'), boxPrimaryX, 172);

  ctx.fillStyle = '#ffffff';
  ctx.font = `bold 16px ${canvasFont}`;
  const buyerName = inv.buyer?.name || window.lastUserData?.user?.first_name || _appTr('کاربر گرامی', 'Valued User');
  ctx.fillText(buyerName, boxPrimaryX, 204);

  ctx.textAlign = oppAlign;
  ctx.fillStyle = '#94a3b8';
  ctx.font = `12px ${canvasFont}`;
  ctx.fillText(_appTr('شناسه کاربری:', 'User ID:'), boxOppX, 172);
  ctx.fillStyle = '#38bdf8';
  ctx.font = 'bold 14px sans-serif';
  const buyerId = String(inv.buyer?.telegram_id || window.lastUserData?.user?.id || '—');
  ctx.fillText(buyerId, boxOppX, 204);

  // 6. Plan Details Section (The Cyber Ticket)
  ctx.fillStyle = 'rgba(6, 182, 212, 0.06)';
  ctx.fillRect(48, 252, 544, 215);
  ctx.strokeStyle = 'rgba(6, 182, 212, 0.28)';
  ctx.strokeRect(48, 252, 544, 215);

  // Plan Title
  ctx.textAlign = primaryAlign;
  ctx.fillStyle = '#38bdf8';
  ctx.font = `bold 20px ${canvasFont}`;
  const rawItemTitle = (inv.item?.title || _appTr('اشتراک ویژه اینترنت آزاد', 'Premium Cloud Subscription')).replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/gu, '').trim();
  ctx.fillText(`🚀 ${rawItemTitle}`, ticketPrimaryX, 298);

  // Specs
  ctx.fillStyle = '#cbd5e1';
  ctx.font = `15px ${canvasFont}`;
  const specs = `${inv.item?.traffic_text || ''} | ${inv.item?.duration_text || ''}`;
  ctx.fillText(specs, ticketPrimaryX, 338);

  // Perforated line (Ticket Notch effect)
  ctx.setLineDash([8, 6]);
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.2)';
  ctx.beginPath();
  ctx.moveTo(48, 375);
  ctx.lineTo(592, 375);
  ctx.stroke();
  ctx.setLineDash([]);

  // Amount
  ctx.textAlign = primaryAlign;
  ctx.fillStyle = '#94a3b8';
  ctx.font = `14px ${canvasFont}`;
  ctx.fillText(_appTr('مبلغ پرداخت شده:', 'Amount Paid:'), ticketPrimaryX, 422);

  ctx.textAlign = oppAlign;
  ctx.fillStyle = '#10b981';
  ctx.font = 'bold 24px sans-serif';
  const canvasDisp = _appFmtMoney(inv.payment?.amount_toman || 0);
  ctx.fillText(canvasDisp.fullText, boxOppX, 426);

  // 7. Status & Tracking
  ctx.fillStyle = 'rgba(16, 185, 129, 0.12)';
  ctx.fillRect(48, 495, 544, 70);
  ctx.strokeStyle = 'rgba(16, 185, 129, 0.35)';
  ctx.strokeRect(48, 495, 544, 70);

  ctx.textAlign = primaryAlign;
  ctx.fillStyle = '#10b981';
  ctx.font = `bold 15px ${canvasFont}`;
  ctx.fillText(_appTr('وضعیت: پرداخت موفقیت‌آمیز و فعال ✅', 'Status: Paid & Active ✅'), ticketPrimaryX, 538);

  ctx.textAlign = oppAlign;
  ctx.fillStyle = '#64748b';
  ctx.font = '12px sans-serif';
  const trxCode = inv.payment?.tracking_code || `TRX-${inv.order_id || 'SUCCESS'}`;
  ctx.fillText(trxCode, boxOppX, 538);

  // 8. Footer Remna Seal
  ctx.textAlign = 'center';
  ctx.fillStyle = '#64748b';
  ctx.font = 'bold 13px sans-serif';
  ctx.fillText('REMNAWAVE SECURE CLOUD NETWORK • 2026', 320, 770);
  ctx.restore();

  return canvas;
}

window.generateInvoiceShareCard = generateInvoiceShareCard;

async function _deliverCanvasCardToChatOrDownload(canvas, filename, { orderId = null, itemType = 'order', buttonEl = null, downloadToast = _appTr('📸 تصویر باکیفیت ذخیره شد.', '📸 High-resolution image saved.') } = {}) {
  if (!canvas) return;
  const dataUrl = canvas.toDataURL('image/png');
  const inTelegramWebApp = Boolean(window.Telegram?.WebApp?.initData);

  if (inTelegramWebApp && orderId && window.api?.sendInvoiceToTelegram) {
    if (buttonEl) buttonEl.disabled = true;
    try {
      const res = await window.api.sendInvoiceToTelegram(orderId, itemType || '', dataUrl);
      if (res && res.ok) {
        if (typeof showToast === 'function') showToast(_appTr('📸 تصویر فاکتور با موفقیت به چت تلگرام شما ارسال شد!', '📸 Invoice image sent to your Telegram chat!'), 'success');
        if (window.hapticFeedback) window.hapticFeedback('success');
        if (typeof window.playSubtleSound === 'function') window.playSubtleSound('success');
        return;
      }
      if (typeof showToast === 'function') showToast(`❌ ${res?.message || _appTr('خطا در ارسال تصویر به تلگرام', 'Failed to send image to Telegram')}`);
      return;
    } finally {
      if (buttonEl) buttonEl.disabled = false;
    }
  }

  const link = document.createElement('a');
  link.download = filename;
  link.href = dataUrl;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);

  if (typeof showToast === 'function') showToast(downloadToast, 'success');
  if (window.hapticFeedback) window.hapticFeedback('success');
  if (typeof window.playSubtleSound === 'function') window.playSubtleSound('success');
}

window.downloadInvoiceShareCard = async function() {
  if (!currentInvoiceData) return;
  if (window.hapticFeedback) window.hapticFeedback('selection');
  if (typeof window.playSubtleSound === 'function') window.playSubtleSound('tap');

  try {
    const canvas = await generateInvoiceShareCard(currentInvoiceData);
    if (!canvas) {
      if (typeof showToast === 'function') showToast(_appTr('خطا در تولید تصویر فاکتور', 'Failed to generate invoice image'), 'error');
      return;
    }
    const invNum = currentInvoiceData.invoice_number || `INV-${currentInvoiceData.order_id || 'receipt'}`;
    await _deliverCanvasCardToChatOrDownload(canvas, `Invoice-${invNum}.png`, {
      orderId: currentInvoiceData.order_id || window.activeInvoiceModalOrderId,
      itemType: currentInvoiceType || currentInvoiceData.type || '',
      buttonEl: $('downloadInvoiceCardBtn'),
      downloadToast: _appTr('📸 تصویر باکیفیت فاکتور رسمی ذخیره گردید.', '📸 Official invoice image downloaded.'),
    });
  } catch (err) {
    console.warn('Failed to export invoice card:', err);
    if (typeof showToast === 'function') showToast(_appTr('❌ خطا در ارسال تصویر فاکتور.', '❌ Failed to send invoice image.'));
  }
};

window.downloadPurchaseSuccessCard = async function() {
  if (window.hapticFeedback) window.hapticFeedback('selection');
  if (typeof window.playSubtleSound === 'function') window.playSubtleSound('tap');

  try {
    const name = document.getElementById('psvcName')?.innerText || _appTr('اشتراک ویژه', 'Premium Subscription');
    const traffic = document.getElementById('psvcTraffic')?.innerText || '';
    const days = document.getElementById('psvcDays')?.innerText || '';
    const price = document.getElementById('psvcPrice')?.innerText || '';
    const user = document.getElementById('psvcUser')?.innerText || '';

    const realOrderId = window.lastPurchaseOrderId || window.lastUserData?.transactions?.[0]?.id || null;
    const invMock = {
      order_id: realOrderId || Date.now().toString().slice(-6),
      invoice_number: `REC-${realOrderId || Date.now().toString().slice(-6)}`,
      date_jalali: new Date().toLocaleDateString(_appIsEn() ? 'en-US' : 'fa-IR'),
      time_jalali: '',
      item: { title: name, traffic_text: traffic, duration_text: days },
      payment: { amount_toman: Number(String(price).replace(/[^0-9]/g, '')), status: _appTr('پرداخت شده و فعال', 'Paid & Active') },
      buyer: { name: user, telegram_id: window.lastUserData?.user?.id }
    };

    const canvas = await generateInvoiceShareCard(invMock);
    if (!canvas) return;

    await _deliverCanvasCardToChatOrDownload(canvas, `Receipt-${invMock.order_id}.png`, {
      orderId: realOrderId,
      itemType: 'order',
      buttonEl: $('psvcShareCardBtn'),
      downloadToast: _appTr('📸 تصویر رسید سفارش ذخیره شد.', '📸 Order receipt image downloaded.'),
    });
  } catch (err) {
    console.warn('Failed sending purchase card:', err);
  }
};

function printCurrentInvoice() {
  if (!currentInvoiceData) return;
  hapticFeedback('selection');
  if (typeof window.downloadInvoiceShareCard === 'function') {
    window.downloadInvoiceShareCard();
    return;
  }
  try {
    window.print();
  } catch (e) {}
}

window.openInvoiceModal = openInvoiceModal;
window.closeInvoiceModal = closeInvoiceModal;
window.sendCurrentInvoiceTelegram = sendCurrentInvoiceTelegram;
window.printCurrentInvoice = printCurrentInvoice;

// VIP Loyalty Modal Handler
function openLoyaltyModal() {
  const modal = $('loyaltyModal');
  if (!modal) return;
  const loyalty = window.lastUserData?.loyalty;
  if (loyalty) {
    const _loyTid = String(loyalty.tier_id || loyalty.id || '').toLowerCase();
    const _loyPulseCls = _loyTid === 'gold'
      ? 'medal-pulse-gold'
      : (_loyTid === 'silver' ? 'medal-pulse-silver' : (_loyTid === 'bronze' ? 'medal-pulse-bronze' : ''));
    if ($('loyaltyModalCurrentIcon')) {
      $('loyaltyModalCurrentIcon').innerHTML = typeof uiEmojiIcon === 'function'
        ? uiEmojiIcon(loyalty.icon || '🥈', `w-4 h-4 ${_loyPulseCls}`.trim())
        : `<img src="/static/img/icons/medal-silver.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 ${_loyPulseCls}" width="16" height="16" alt="" />`;
    }
    const isEn = _appIsEn();
    const _loyFmtMoney = (amt) => (typeof window.formatDisplayMoneyParts === 'function'
      ? window.formatDisplayMoneyParts(amt).fullText
      : `${Number(amt || 0).toLocaleString('en-US')} ${_appTr('تومان', 'Toman')}`);
    if ($('loyaltyModalCurrentName')) $('loyaltyModalCurrentName').innerText = loyalty.name || _appTr('برنزی', 'Bronze');
    if ($('loyaltyModalTotalSpent')) $('loyaltyModalTotalSpent').innerText = _loyFmtMoney(loyalty.total_spent || 0);
    if ($('loyaltyModalCurrentDiscount')) {
      const disc = toEnglishDigits(loyalty.discount_percent || 0);
      $('loyaltyModalCurrentDiscount').innerHTML = Number(disc) > 0
        ? (isEn ? `<span class="font-sans font-bold num-bidi" dir="ltr">${disc}%</span> OFF` : `<span class="font-sans font-bold num-bidi" dir="ltr">${disc}%</span> تخفیف`)
        : _appTr('بدون تخفیف', 'No discount');
      $('loyaltyModalCurrentDiscount').className = Number(disc) > 0 ? 'text-xs font-bold text-emerald-500' : 'text-xs font-medium t-muted';
    }
    if ($('loyaltyModalProgressText')) {
      const isMaxTier = Boolean(loyalty.is_max_tier || (loyalty.tier_id === 'diamond'));
      const nextTier = loyalty.next_tier || (loyalty.next_tier_name ? {
        name: loyalty.next_tier_name,
        remaining_amount: loyalty.amount_to_next,
        discount_percent: loyalty.next_tier_discount,
      } : null);

      if (!isMaxTier && nextTier && nextTier.name) {
        const neededStr = _loyFmtMoney(nextTier.remaining_amount || loyalty.amount_to_next || 0);
        const nextDisc = toEnglishDigits(nextTier.discount_percent ?? loyalty.next_tier_discount ?? 0);
        $('loyaltyModalProgressText').innerHTML = isEn
          ? `Spend ${neededStr} more to reach ${escapeHtml(nextTier.name)} and unlock a <span class="num-bidi font-sans font-bold" dir="ltr">${nextDisc}%</span> discount.`
          : `با ${neededStr} خرید دیگر، به سطح ${escapeHtml(nextTier.name)} ارتقا می‌یابید و از <span class="num-bidi font-sans font-bold" dir="ltr">${nextDisc}%</span> تخفیف بهره‌مند می‌شوید.`;
      } else if (isMaxTier) {
        $('loyaltyModalProgressText').innerText = _appTr(
          'تبریک! شما به بالاترین سطح باشگاه مشتریان (الماس) دست یافته‌اید.',
          'Congratulations! You have reached the highest Loyalty Club tier (Diamond).'
        );
      } else {
        $('loyaltyModalProgressText').innerText = _appTr(
          'با خرید بسته‌های بیشتر، سطح شما در باشگاه مشتریان ارتقا یافته و تخفیف دریافت می‌کنید.',
          'Purchase more plans to upgrade your Loyalty Club tier and earn permanent discounts.'
        );
      }
    }

    // Dynamic thresholds update if all_tiers is provided
    const bronzeSpentEl = $('loyaltyTierCard_bronze_spent');
    if (bronzeSpentEl) {
      bronzeSpentEl.innerText = _appIsEn() ? `From ${_loyFmtMoney(0)}` : `از ${_loyFmtMoney(0)}`;
    }
    if (Array.isArray(loyalty.all_tiers)) {
      loyalty.all_tiers.forEach(t => {
        const spentEl = $(`loyaltyTierCard_${t.id}_spent`);
        const pctEl = $(`loyaltyTierCard_${t.id}_pct`);
        if (spentEl && t.min_spent !== undefined) {
          spentEl.innerText = _loyFmtMoney(t.min_spent);
        }
        if (pctEl && t.discount_percent !== undefined) {
          pctEl.innerHTML = `<span class="num-bidi font-sans font-bold" dir="ltr">${toEnglishDigits(t.discount_percent)}%</span>`;
        }
      });
    }

    // Highlight user's active tier card
    const activeTierId = (loyalty.tier_id || 'bronze').toLowerCase();
    ['bronze', 'silver', 'gold', 'platinum', 'ruby', 'emerald', 'diamond'].forEach(t => {
      const card = $(`loyaltyTierCard_${t}`);
      if (card) {
        if (t === activeTierId) {
          card.classList.add('ring-2', 'ring-cyan-500', 'bg-cyan-500/10');
          card.classList.remove('opacity-60');
        } else {
          card.classList.remove('ring-2', 'ring-cyan-500', 'bg-cyan-500/10');
          card.classList.add('opacity-75');
        }
      }
    });
  }
  hapticFeedback('selection');
  modal.classList.remove('hidden');
}

function closeLoyaltyModal() {
  $('loyaltyModal')?.classList.add('hidden');
}

window.openLoyaltyModal = openLoyaltyModal;
window.closeLoyaltyModal = closeLoyaltyModal;

function openKillAllSessionsModal() {
  const m = $('killAllSessionsModal');
  if (m) m.classList.remove('hidden');
  hapticFeedback('warning');
}

function closeKillAllSessionsModal() {
  const m = $('killAllSessionsModal');
  if (m) m.classList.add('hidden');
}

async function confirmKillAllSessions() {
  closeKillAllSessionsModal();
  try {
    const res = await window.api.revokeSub();
    if (res && res.ok) {
      showToast(_appTr('✅ تمام نشست‌های فعال مسدود و لینک اشتراک امن جدید صادر شد.', '✅ All active sessions terminated and a new secure subscription link was issued.'));
      syncUserDataWithApi();
    } else {
      showToast(`❌ ${res?.error || res?.message || _appTr('خطا در قطع نشست‌ها.', 'Failed to terminate sessions.')}`);
    }
  } catch (err) {
    showToast(_appTr('❌ خطا در برقراری ارتباط با سرور.', '❌ Server connection error.'));
  }
}
window.openKillAllSessionsModal = openKillAllSessionsModal;
window.closeKillAllSessionsModal = closeKillAllSessionsModal;
window.confirmKillAllSessions = confirmKillAllSessions;

let pendingKillSingleHwid = null;

function openKillSingleDeviceModal(hwid, model, ip) {
  pendingKillSingleHwid = hwid;
  if ($('killDeviceModalModel')) $('killDeviceModalModel').innerText = model || _appTr('دستگاه متصل', 'Connected Device');
  if ($('killDeviceModalIp')) $('killDeviceModalIp').innerText = ip || '—';
  const m = $('killSingleDeviceModal');
  if (m) m.classList.remove('hidden');
  hapticFeedback('warning');
}

function closeKillSingleDeviceModal() {
  pendingKillSingleHwid = null;
  const m = $('killSingleDeviceModal');
  if (m) m.classList.add('hidden');
}

async function confirmKillSingleDevice() {
  const hwid = pendingKillSingleHwid;
  closeKillSingleDeviceModal();
  if (!hwid) return;
  try {
    const res = await window.api.killDevice(hwid, window.currentAccountId);
    if (res && res.ok) {
      showToast(_appTr('✅ دستگاه با موفقیت قطع شد.', '✅ Device disconnected successfully.'));
      syncUserDataWithApi();
    } else {
      showToast(`❌ ${res?.error || _appTr('خطا در قطع دستگاه', 'Failed to disconnect device')}`);
    }
  } catch (e) {
    showToast(_appTr('❌ خطا در برقراری ارتباط با سرور.', '❌ Server connection error.'));
  }
}

// VIP 5-tap Avatar / Diamond Easter Egg (grants +1 Lucky Wheel ticket once)
let _logoTapTimes = [];
let _easterEggInFlight = false;
window.triggerLogoEasterEgg = async function() {
  const now = Date.now();
  _logoTapTimes.push(now);
  _logoTapTimes = _logoTapTimes.filter(t => now - t <= 2400);

  if (window.hapticFeedback) window.hapticFeedback('light');
  if (typeof window.playSubtleSound === 'function') window.playSubtleSound('tap');

  if (_logoTapTimes.length >= 5) {
    _logoTapTimes = [];
    if (_easterEggInFlight) return;

    if (window.hapticFeedback) window.hapticFeedback('success');
    if (typeof window.playSubtleSound === 'function') window.playSubtleSound('coin_success');
    if (typeof window.launchCelebrationConfetti === 'function') {
      window.launchCelebrationConfetti();
    }

    const serverAlreadyClaimed = Boolean(window.lastUserData?.achievements?.easter_egg_claimed);
    if (serverAlreadyClaimed && localStorage.getItem('remna_vip_easter_claimed') === '1') {
      if (typeof showToast === 'function') {
        showToast(_appTr(
          '✨ باشگاه VIP رمنا! هدیه مخفی (1 تیکت رایگان گردونه) قبلاً دریافت شده است.',
          '✨ Remna VIP Club! Secret reward (1 free Lucky Wheel ticket) has already been claimed.'
        ), 'success', 4000);
      }
      return;
    }

    _easterEggInFlight = true;
    try {
      const res = window.api?.claimEasterEgg ? await window.api.claimEasterEgg() : null;
      if (res && res.ok) {
        localStorage.setItem('remna_vip_easter_claimed', '1');
        if (typeof renderProfileBadges === 'function' && window.lastUserData) {
          window.lastUserData.achievements = window.lastUserData.achievements || {};
          window.lastUserData.achievements.easter_egg_claimed = true;
          renderProfileBadges(window.lastUserData);
        }
        if (typeof res.spin_tickets === 'number' && window.lastUserData?.wheel_status) {
          window.lastUserData.wheel_status.spin_tickets = res.spin_tickets;
          const ws = window.lastUserData.wheel_status;
          if (typeof window.updateWheelUIState === 'function') {
            window.updateWheelUIState(
              Boolean(window.lastUserData?.active_sub) && (ws.remaining_seconds <= 0 || res.spin_tickets > 0),
              Boolean(window.lastUserData?.active_sub),
              ws.remaining_seconds || 0,
              ws.streak || 0,
              ws.streak_multiplier || 1,
              res.spin_tickets
            );
          }
        }
        if (typeof showToast === 'function') {
          showToast(
            res.message || _appTr(
              '🎉 تبریک! ایستراگ مخفی را باز کردید و 1 تیکت رایگان گردونه شانس گرفتید ✨',
              '🎉 Congrats! You unlocked the secret Easter Egg and earned 1 free Lucky Wheel ticket ✨'
            ),
            'success',
            5000
          );
        }
        if (!res.already_claimed && typeof syncUserDataWithApi === 'function') {
          syncUserDataWithApi(window.currentAccountId);
        }
      } else if (typeof showToast === 'function') {
        showToast(res?.error || _appTr('✨ تبریک! عضویت در باشگاه VIP رمنا فعال شد.', '✨ Congrats! Remna VIP Club membership activated.'), 'success', 4000);
      }
    } catch (e) {
      if (typeof showToast === 'function') {
        showToast(_appTr('✨ تبریک! عضویت در باشگاه VIP رمنا فعال شد.', '✨ Congrats! Remna VIP Club membership activated.'), 'success', 4000);
      }
    } finally {
      _easterEggInFlight = false;
    }
  }
};

window.openKillSingleDeviceModal = openKillSingleDeviceModal;
window.closeKillSingleDeviceModal = closeKillSingleDeviceModal;
window.confirmKillSingleDevice = confirmKillSingleDevice;
window.renderUserLeaderboard = renderUserLeaderboard;
window.syncAllCurrencyViews = function() {
  if (_hydratingUserUi) return;
  try {
    const data = window.lastUserData;
    if (typeof window.syncWalletCurrencySelectorUi === 'function') {
      window.syncWalletCurrencySelectorUi();
    }
    renderWalletAndShopCurrency(data);
    renderReferralCommissionStat(data);
    renderLoyaltyCurrencySummary(data?.loyalty);
    if (typeof window.renderWalletTransactions === 'function') {
      window.renderWalletTransactions();
    }
    if ($('giftModal') && !$('giftModal').classList.contains('hidden')) {
      syncGiftModalCurrencyUI();
      if (typeof renderGiftServiceSelectModalList === 'function') renderGiftServiceSelectModalList();
      if (!_giftSelectedService) populateGiftServices();
      if ($('giftHistoryView') && !$('giftHistoryView').classList.contains('hidden')) {
        loadGiftsHistory();
      }
    }
    if (typeof window.syncTransferModalCurrencyUI === 'function' && $('walletTransferModal') && !$('walletTransferModal').classList.contains('hidden')) {
      window.syncTransferModalCurrencyUI();
    }
    if (typeof window.syncTopupModalCurrencyUI === 'function' && $('topupModal') && !$('topupModal').classList.contains('hidden')) {
      window.syncTopupModalCurrencyUI();
    }
    if ($('loyaltyModal') && !$('loyaltyModal').classList.contains('hidden') && typeof openLoyaltyModal === 'function') {
      openLoyaltyModal();
    }
  } catch (err) {
    console.warn('[syncAllCurrencyViews] Error:', err);
  }
};
