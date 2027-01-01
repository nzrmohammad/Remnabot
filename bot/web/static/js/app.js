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

// 1. Splash Screen & Manual Reload Logic (dismissSplash provided by utils.js)
function runSplash() {
  const splashScreen = $('splashScreen');
  const splashBar = $('splashBar');
  if (!splashScreen || !splashBar) return;

  splashScreen.classList.remove('hidden');
  splashScreen.style.opacity = '1';
  splashScreen.style.pointerEvents = 'auto';
  splashBar.style.width = '0%';
  setTimeout(() => { splashBar.style.width = '100%'; }, 25);
  setTimeout(() => window.dismissSplash?.(), 260);
}

$('reloadBtn')?.addEventListener('click', async () => {
  if (typeof syncUserDataWithApi === 'function') {
    await syncUserDataWithApi(window.currentAccountId, { refresh: true });
    showToast(_appTr('اطلاعات به‌روزرسانی شد.', 'Data refreshed.'), 'success', 2000);
  } else {
    runSplash();
  }
});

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
window.$app = $;
window._appIsEn = _appIsEn;
window._appTr = _appTr;

// 2. Tab Navigation (5 Tabs)
const _dirtyTabs = { reports: false, shop: false, wallet: false };
window._dirtyTabs = _dirtyTabs;

function isTabVisible(tabId) {
  const el = $(tabId);
  return Boolean(el && !el.classList.contains('hidden'));
}
window.isTabVisible = isTabVisible;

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
    badge.className = 'text-[9.5px] sm:text-[10px] font-sans font-bold px-1 sm:px-1.5 py-0.5 rounded-lg border border-cyan-500/30 bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 leading-tight whitespace-nowrap shrink-0 inline-flex items-center justify-center';
    badge.innerText = _appTr(`${tickets} تیکت`, `${tickets} ${tickets === 1 ? 'ticket' : 'tickets'}`);
  } else if (rem > 0) {
    badge.className = 'text-[9.5px] sm:text-[10px] font-sans font-bold px-1 sm:px-1.5 py-0.5 rounded-lg border border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400 leading-tight whitespace-nowrap shrink-0 inline-flex items-center justify-center';
    badge.innerText = typeof formatCountdown === 'function' ? formatCountdown(rem) : `${Math.ceil(rem / 60)}m`;
  } else {
    badge.className = 'w-2.5 h-2.5 rounded-full bg-emerald-500 inline-flex items-center justify-center';
    badge.innerHTML = '';
  }
}
window.updateDashboardWheelBadge = updateDashboardWheelBadge;

function _initShopModuleOnce() {
  if (!window._shopModuleInitialized) {
    window._shopModuleInitialized = true;
    if (typeof window.setupCouponInput === 'function') window.setupCouponInput();
  }
}

function _initWalletModuleOnce() {
  if (window._walletModuleInitialized) return;
  if (typeof window.setupWalletListeners !== 'function') return;
  window._walletModuleInitialized = true;
  window.setupWalletListeners();
  if (window.lastUserData) {
    window.renderUserWalletCard?.(window.lastUserData.user);
    window.applyUserWalletCardColor?.();
    window.syncWalletCurrencySelectorUi?.();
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

const _lazyHydrated = { transactions: false, leaderboard: false };
const _lazyHydratePromises = { transactions: null, leaderboard: null };

async function hydrateLazyUserSection(section, { force = false } = {}) {
  if (typeof window === 'undefined' || !window.api) return null;
  if (section === 'transactions') {
    if (!force && _lazyHydrated.transactions && Array.isArray(window.lastUserData?.transactions)) {
      return window.lastUserData.transactions;
    }
    if (!force && _lazyHydratePromises.transactions) return _lazyHydratePromises.transactions;
    const run = (async () => {
      try {
        const res = await window.api.getUserTransactions?.(force);
        if (res && res.ok && Array.isArray(res.transactions)) {
          _lazyHydrated.transactions = true;
          if (window.lastUserData) {
            window.lastUserData.transactions = res.transactions;
            window.lastUserData.transactions_loaded = true;
          }
          if (typeof window.renderWalletTransactions === 'function') {
            window.renderWalletTransactions(res.transactions);
          }
          return res.transactions;
        }
      } catch (e) {
        console.debug('[lazy] transactions hydrate error:', e);
      } finally {
        _lazyHydratePromises.transactions = null;
      }
      return window.lastUserData?.transactions || [];
    })();
    _lazyHydratePromises.transactions = run;
    return run;
  }
  if (section === 'leaderboard') {
    if (!force && _lazyHydrated.leaderboard && window._cachedUserLeaderboardData) {
      return window._cachedUserLeaderboardData;
    }
    if (!force && _lazyHydratePromises.leaderboard) return _lazyHydratePromises.leaderboard;
    const run = (async () => {
      try {
        const res = await window.api.getUserLeaderboard?.(window.currentAccountId || null, force);
        if (res && res.ok && res.leaderboard) {
          _lazyHydrated.leaderboard = true;
          window._cachedUserLeaderboardData = res.leaderboard;
          if (window.lastUserData) {
            window.lastUserData.leaderboard = res.leaderboard;
            window.lastUserData.leaderboard_loaded = true;
            if (res.leaderboard_badge !== undefined) {
              window.lastUserData.leaderboard_badge = res.leaderboard_badge;
            }
          }
          if (typeof window.renderLeaderboardChampionBadge === 'function' && window.lastUserData) {
            window.renderLeaderboardChampionBadge(window.lastUserData);
          }
          if (isTabVisible('tab-reports') && typeof window.renderUserLeaderboard === 'function') {
            await window.renderUserLeaderboard(res.leaderboard, window.currentUserLbPeriod || 'weekly');
          }
          return res.leaderboard;
        }
      } catch (e) {
        console.debug('[lazy] leaderboard hydrate error:', e);
      } finally {
        _lazyHydratePromises.leaderboard = null;
      }
      return window._cachedUserLeaderboardData || {};
    })();
    _lazyHydratePromises.leaderboard = run;
    return run;
  }
  return null;
}

async function _syncWalletTabIfDirty(force = false) {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'tab_wallet', 'tab-wallet');
  }
  if (!_lazyHydrated.transactions) {
    await hydrateLazyUserSection('transactions');
  }
  window.loadWalletPayLinks?.(false);
  if (!force && !_dirtyTabs.wallet) return;
  const d = window.lastUserData;
  if (!d || typeof window.renderWalletTransactions !== 'function') return;
  _dirtyTabs.wallet = false;
  window.renderWalletTransactions(d.transactions || []);
}

let _syncReportsInFlight = null;
let _reportsPrefetchScheduled = false;

function _scheduleReportsIdlePrefetch() {
  if (_reportsPrefetchScheduled) return;
  _reportsPrefetchScheduled = true;
  const runPrefetch = () => {
    Promise.all([
      typeof window.ensureFeatureScript === 'function' ? window.ensureFeatureScript('charts') : Promise.resolve(),
      typeof window.ensureFeatureScript === 'function' ? window.ensureFeatureScript('reports_hub') : Promise.resolve(),
      typeof window.ensureHtmlPartial === 'function' ? window.ensureHtmlPartial('app', 'tab_reports', 'tab-reports') : Promise.resolve(),
      typeof Chart === 'undefined' && typeof window.ensureChart === 'function'
        ? Promise.resolve(window.ensureChart()).catch(() => {})
        : Promise.resolve(),
    ]).catch(() => {});
  };
  if (typeof window.requestIdleCallback === 'function') {
    window.requestIdleCallback(runPrefetch, { timeout: 2000 });
  } else {
    setTimeout(runPrefetch, 900);
  }
}

async function _syncReportsTabIfDirty(force = false, { skipEngagement = false } = {}) {
  if (_syncReportsInFlight) {
    try { await _syncReportsInFlight; } catch (e) {}
    if (!force && !_dirtyTabs.reports) return;
  }
  const run = (async () => {
    if (!_lazyHydrated.leaderboard) {
      Promise.resolve(hydrateLazyUserSection('leaderboard')).then(() => {
        const cur = window.lastUserData;
        if (cur && isTabVisible('tab-reports') && typeof window.renderUserLeaderboard === 'function') {
          window.renderUserLeaderboard(cur.leaderboard, window.currentUserLbPeriod || 'weekly');
        }
      }).catch(() => {});
    }
    await Promise.all([
      typeof window.ensureFeatureScript === 'function' ? window.ensureFeatureScript('charts') : Promise.resolve(),
      typeof window.ensureFeatureScript === 'function' ? window.ensureFeatureScript('reports_hub') : Promise.resolve(),
      typeof window.ensureHtmlPartial === 'function' ? window.ensureHtmlPartial('app', 'tab_reports', 'tab-reports') : Promise.resolve(),
      typeof Chart === 'undefined' && typeof window.ensureChart === 'function'
        ? Promise.resolve(window.ensureChart()).catch(() => {})
        : Promise.resolve(),
    ]);
    const d = window.lastUserData;
    if (!d) return;
    if (force || _dirtyTabs.reports) {
      _dirtyTabs.reports = false;
      if (typeof window.renderReportsHubData === 'function') {
        window.renderReportsHubData(d);
      }
      renderReportsCharts(d.active_sub);
      if (typeof window.renderUserAchievements === 'function') {
        window.renderUserAchievements(d);
      }
      if (!skipEngagement && typeof window.renderEngagementFeatures === 'function') {
        window.renderEngagementFeatures(d);
      }
      if (_lazyHydrated.leaderboard && typeof window.renderUserLeaderboard === 'function') {
        window.renderUserLeaderboard(d.leaderboard, window.currentUserLbPeriod || 'weekly');
      }
    }
  })();
  _syncReportsInFlight = run;
  try {
    await run;
  } finally {
    if (_syncReportsInFlight === run) _syncReportsInFlight = null;
  }
}

function _getActiveReportsSubKey() {
  if ($('viewRepNightly') && !$('viewRepNightly').classList.contains('hidden')) return 'nightly';
  if ($('viewRepWeekly') && !$('viewRepWeekly').classList.contains('hidden')) return 'weekly';
  if ($('viewRepMonthly') && !$('viewRepMonthly').classList.contains('hidden')) return 'monthly';
  if ($('viewRepAnalytics') && !$('viewRepAnalytics').classList.contains('hidden')) return 'analytics';
  return 'daily';
}

function renderReportsCharts(sub, targetSub = null) {
  if (!isTabVisible('tab-reports')) {
    _dirtyTabs.reports = true;
    return;
  }
  const currentSub = sub || window.lastUserData?.active_sub;
  const hasActiveSub = Boolean(window.lastUserData?.has_active_sub && currentSub);
  if (!hasActiveSub) {
    if (typeof window.resetActiveSubAnalytics === 'function') {
      window.resetActiveSubAnalytics();
    }
    return;
  }

  const activeSub = targetSub || _getActiveReportsSubKey();
  const defaultHourlyLabels = [
    '00-02','02-04','04-06','06-08','08-10','10-12',
    '12-14','14-16','16-18','18-20','20-22','22-24'
  ];

  if (activeSub === 'daily') {
    const dailyCanvas = $('repDailyChartCanvas');
    const dailyEmpty = $('repDailyEmptyState');
    if (dailyCanvas) dailyCanvas.classList.remove('hidden');
    if (dailyEmpty) dailyEmpty.classList.add('hidden');
    if (typeof renderBarChart === 'function') {
      renderBarChart(
        'repDailyChartCanvas',
        currentSub.hourly_usage?.data || Array(12).fill(0),
        currentSub.hourly_usage?.labels || defaultHourlyLabels,
        false,
        currentSub.hourly_usage?.countries || null
      );
    }
    return;
  }

  if (activeSub === 'nightly') {
    const nightlyCanvas = $('repNightlyChartCanvas');
    const nightlyEmpty = $('repNightlyEmptyState');
    const yHourlyData = currentSub.yesterday_hourly_usage?.data || Array(12).fill(0);
    const yHourlyLabels = currentSub.yesterday_hourly_usage?.labels || currentSub.hourly_usage?.labels || defaultHourlyLabels;
    const hasYTraffic = Boolean(
      (currentSub.yesterday_used_gb && Number(currentSub.yesterday_used_gb) > 0) ||
      yHourlyData.some(v => Number(v) > 0)
    );
    if (nightlyCanvas) nightlyCanvas.classList.toggle('hidden', !hasYTraffic);
    if (nightlyEmpty) nightlyEmpty.classList.toggle('hidden', hasYTraffic);
    if (hasYTraffic && typeof renderBarChart === 'function') {
      renderBarChart('repNightlyChartCanvas', yHourlyData, yHourlyLabels, false, currentSub.yesterday_hourly_usage?.countries || null);
    }
    return;
  }

  if (activeSub === 'weekly') {
    const weeklyCanvas = $('repWeeklyChartCanvas');
    const weeklyEmpty = $('repWeeklyEmptyState');
    if (weeklyCanvas) weeklyCanvas.classList.remove('hidden');
    if (weeklyEmpty) weeklyEmpty.classList.add('hidden');
    if (typeof renderBarChart === 'function') {
      const isEn = _appIsEn();
      renderBarChart(
        'repWeeklyChartCanvas',
        currentSub.week_daily_totals_gb || [0, 0, 0, 0, 0, 0, 0],
        currentSub.week_day_labels || (isEn ? ['Sat', 'Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri'] : ['ش', 'ی', 'د', 'س', 'چ', 'پ', 'ج']),
        false,
        currentSub.week_day_countries || null
      );
    }
    return;
  }

  if (activeSub === 'monthly') {
    const monthlyCanvas = $('repMonthlyChartCanvas');
    const monthlyEmpty = $('repMonthlyEmptyState');
    if (monthlyCanvas) monthlyCanvas.classList.remove('hidden');
    if (monthlyEmpty) monthlyEmpty.classList.add('hidden');
    if (typeof window.updateMonthlyReportView === 'function') {
      window.updateMonthlyReportView(window._currentMonthlyIndex || 0);
    } else if (typeof renderBarChart === 'function') {
      renderBarChart(
        'repMonthlyChartCanvas',
        currentSub.month_weeks_totals_gb || [0, 0, 0, 0],
        _appIsEn() ? ['Week 1', 'Week 2', 'Week 3', 'Week 4'] : ['هفته 1', 'هفته 2', 'هفته 3', 'هفته 4'],
        true,
        currentSub.month_weeks_countries || null
      );
    }
    return;
  }

  if (activeSub === 'analytics' && typeof window.renderActiveSubAnalytics === 'function') {
    window.renderActiveSubAnalytics(currentSub);
  }
}
window.renderReportsCharts = renderReportsCharts;

let _lastSwitchSeq = 0;
const _tabScrollMemory = {};
async function switchTab(targetId) {
  if (!targetId || window.isSystemBlocked) return;
  const currentSeq = ++_lastSwitchSeq;
  const navButtons = document.querySelectorAll('.nav-btn');
  const tabPanes = document.querySelectorAll('.tab-pane');
  const contentAreaEl = document.getElementById('contentArea');
  const prevPane = Array.from(tabPanes).find(p => !p.classList.contains('hidden'));
  if (prevPane && prevPane.id !== targetId && contentAreaEl) {
    _tabScrollMemory[prevPane.id] = contentAreaEl.scrollTop || 0;
  }
  const alreadyVisible = Array.from(tabPanes).some(p => p.id === targetId && !p.classList.contains('hidden'));

  if (!alreadyVisible) {
    tabPanes.forEach(pane => {
      if (pane.id === targetId) {
        pane.classList.remove('hidden');
      } else {
        pane.classList.add('hidden');
      }
    });
  }

  if (targetId !== 'tab-shop' && typeof window.dismissToast === 'function') {
    window.dismissToast();
  }

  navButtons.forEach(b => {
    const isTarget = b.getAttribute('data-tab') === targetId;
    b.classList.toggle('is-active', isTarget);
    b.setAttribute('aria-selected', isTarget ? 'true' : 'false');
  });
  _syncBottomNavIndicator?.();
  if (typeof syncTelegramBackButton === 'function') {
    syncTelegramBackButton();
  }

  const nextFrame = () => new Promise(resolve => {
    if (typeof requestAnimationFrame === 'function') requestAnimationFrame(() => resolve());
    else resolve();
  });
  if (!alreadyVisible) {
    await nextFrame();
    if (currentSeq !== _lastSwitchSeq) return;
    const savedY = targetId === 'tab-profile' ? (_tabScrollMemory[targetId] || 0) : 0;
    contentAreaEl?.scrollTo({ top: savedY, behavior: 'instant' });
  }

  if (targetId === 'tab-shop') {
    const firstShopLoad = typeof window.showShopGuidanceToast !== 'function';
    if (typeof window.ensureFeatureScript === 'function') {
      await window.ensureFeatureScript('shop');
    }
    if (currentSeq !== _lastSwitchSeq) return;
    _initShopModuleOnce();
    _syncShopTabIfDirty();
    if (typeof window.showShopGuidanceToast === 'function') {
      const fireShopToast = () => {
        if (isTabVisible('tab-shop')) window.showShopGuidanceToast?.();
      };
      if (firstShopLoad && typeof requestAnimationFrame === 'function') {
        requestAnimationFrame(() => setTimeout(fireShopToast, 90));
      } else {
        fireShopToast();
      }
    }
  } else if (targetId === 'tab-reports') {
    await _syncReportsTabIfDirty();
  } else if (targetId === 'tab-wallet') {
    await Promise.all([
      typeof window.ensureFeatureScript === 'function' ? window.ensureFeatureScript('wallet') : Promise.resolve(),
      typeof window.ensureHtmlPartial === 'function' ? window.ensureHtmlPartial('app', 'tab_wallet', 'tab-wallet') : Promise.resolve(),
    ]);
    if (currentSeq !== _lastSwitchSeq) return;
    _initWalletModuleOnce();
    await _syncWalletTabIfDirty();
  } else if (targetId === 'tab-profile') {
    await Promise.all([
      typeof window.ensureFeatureScript === 'function' ? window.ensureFeatureScript('app_account_tools') : Promise.resolve(),
      typeof window.ensureHtmlPartial === 'function' ? window.ensureHtmlPartial('app', 'tab_profile', 'tab-profile') : Promise.resolve(),
    ]);
    if (currentSeq !== _lastSwitchSeq) return;
    _syncUserAppearanceControls();
    if (window.lastUserData) window.renderProfileBadges?.(window.lastUserData);
  }
}
window.switchTab = switchTab;

function _syncBottomNavIndicator() {
  window.syncSlidingNavIndicator?.('navBottom', 'bottomNavIndicator', '.nav-btn.is-active, .nav-btn[aria-selected="true"]');
}

function setupTabNavigation() {
  const navButtons = document.querySelectorAll('.nav-btn');
  navButtons.forEach(btn => {
    if (btn.getAttribute('data-act') === 'switchTab') return;
    btn.onclick = () => {
      if (window.isSystemBlocked) return;
      const targetId = btn.getAttribute('data-tab');
      if (targetId) switchTab(targetId);
    };
  });
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(() => _syncBottomNavIndicator());
  else _syncBottomNavIndicator();
  if (!window._navIndicatorResizeBound) {
    window._navIndicatorResizeBound = true;
    window.addEventListener('resize', () => _syncBottomNavIndicator(), { passive: true });
  }
}
window.setupTabNavigation = setupTabNavigation;

// 3. Sub-tabs in Reports Hub
function setupReportsSubtabs() {
  const repSubDaily = $('repSubDaily');
  if (!repSubDaily || repSubDaily.dataset.repSubBound === '1') return;
  repSubDaily.dataset.repSubBound = '1';
  const repSubNightly = $('repSubNightly');
  const repSubWeekly = $('repSubWeekly');
  const repSubMonthly = $('repSubMonthly');
  const repSubAnalytics = $('repSubAnalytics');
  const viewRepDaily = $('viewRepDaily');
  const viewRepNightly = $('viewRepNightly');
  const viewRepWeekly = $('viewRepWeekly');
  const viewRepMonthly = $('viewRepMonthly');
  const viewRepAnalytics = $('viewRepAnalytics');

  function setRepSub(activeBtn, activeView, subKey) {
    const baseCls = 'flex-1 min-w-0 py-1.5 px-1 rounded-lg transition text-center flex flex-col sm:flex-row items-center justify-center gap-0.5 sm:gap-1 whitespace-nowrap text-[10px] sm:text-xs';
    [repSubDaily, repSubNightly, repSubWeekly, repSubMonthly, repSubAnalytics].forEach(b => {
      if (b) b.className = `${baseCls} font-medium t-muted hover:t-main`;
    });
    if (activeBtn) activeBtn.className = `${baseCls} font-bold tab-pill-active`;

    [viewRepDaily, viewRepNightly, viewRepWeekly, viewRepMonthly, viewRepAnalytics].forEach(v => v?.classList.add('hidden'));
    activeView?.classList.remove('hidden');

    const drawSub = () => renderReportsCharts(null, subKey);
    if (typeof requestAnimationFrame === 'function') requestAnimationFrame(drawSub);
    else drawSub();
  }

  repSubDaily?.addEventListener('click', () => setRepSub(repSubDaily, viewRepDaily, 'daily'));
  repSubNightly?.addEventListener('click', () => setRepSub(repSubNightly, viewRepNightly, 'nightly'));
  repSubWeekly?.addEventListener('click', () => setRepSub(repSubWeekly, viewRepWeekly, 'weekly'));
  repSubMonthly?.addEventListener('click', () => setRepSub(repSubMonthly, viewRepMonthly, 'monthly'));
  repSubAnalytics?.addEventListener('click', () => {
    setRepSub(repSubAnalytics, viewRepAnalytics, 'analytics');
    if (typeof window.celebrateReadyQuestsIfAny === 'function') {
      window.celebrateReadyQuestsIfAny();
    }
  });

  $('repMonthPrevBtn')?.addEventListener('click', () => {
    if (typeof window.updateMonthlyReportView === 'function') {
      window.updateMonthlyReportView((window._currentMonthlyIndex || 0) + 1);
    }
    if (typeof hapticFeedback === 'function') hapticFeedback('selection');
  });
  $('repMonthNextBtn')?.addEventListener('click', () => {
    if (typeof window.updateMonthlyReportView === 'function') {
      window.updateMonthlyReportView((window._currentMonthlyIndex || 0) - 1);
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
      showToast(_appTr('لینک اشتراکی برای کپی یافت نشد.', 'No subscription link found to copy.'));
      return;
    }
    const ok = await copyToClipboard(urlToCopy, _appTr('📋 لینک اشتراک با موفقیت در کلیپ‌بورد کپی شد.', '📋 Subscription link copied to clipboard.'), 'success', copySubBtn);
    if (ok) {
      if (typeof triggerMicroAnim === 'function') triggerMicroAnim(copySubBtn, 'copy-ripple', 480);
      copySubBtn.classList.add('t-success');
      copySubBtn.classList.remove('t-muted');
      setTimeout(() => {
        copySubBtn.classList.remove('t-success');
        copySubBtn.classList.add('t-muted');
      }, 1500);
    }
  });

  $('subBoxWrapper')?.addEventListener('click', () => {
    const url = ($('subInput')?.value || '').trim();
    if (url && !_isUnsetSubPlaceholder(url)) {
      copyToClipboard(url, _appTr('📋 لینک اشتراک با موفقیت در کلیپ‌بورد کپی شد.', '📋 Subscription link copied to clipboard.'));
      hapticFeedback('success');
      if (typeof triggerMicroAnim === 'function') triggerMicroAnim($('subBoxWrapper'), 'copy-ripple', 480);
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

function syncMainQrModalImage(uriOverride = null) {
  const targetUri = (uriOverride || window.currentModalQrUri || window.lastUserData?.active_sub?.subscription_url || $('subInput')?.value || '').trim();
  const modalQrImg = $('modalQrImage');
  if (!modalQrImg || !targetUri || _isUnsetSubPlaceholder(targetUri)) return;
  if (typeof window.setAuthQrImage === 'function') {
    window.setAuthQrImage(modalQrImg, targetUri);
  } else {
    modalQrImg.src = `/api/user/qr?text=${encodeURIComponent(targetUri)}`;
  }
}

function _bindQrModalInner() {
  const qrModal = $('qrModal');
  if (!qrModal || qrModal.dataset.qrBound === '1') return;
  qrModal.dataset.qrBound = '1';
  syncMainQrModalImage();

  $('closeQrModalBtn')?.addEventListener('click', () => {
    window.currentModalQrUri = null;
    closeModal('qrModal');
    syncTelegramBackButton();
  });

  $('copySubFromQrModalBtn')?.addEventListener('click', () => {
    const url = (window.currentModalQrUri || $('subInput')?.value || '').trim();
    if (url && !_isUnsetSubPlaceholder(url)) {
      copyToClipboard(url, _appTr('📋 لینک اشتراک با موفقیت در کلیپ‌بورد کپی شد.', '📋 Subscription link copied to clipboard.'));
    }
  });

  qrModal.addEventListener('click', (e) => {
    if (e.target === qrModal) {
      window.currentModalQrUri = null;
      closeModal('qrModal');
      syncTelegramBackButton();
    }
  });
}

// 5. Toggle QR Code (Dedicated Modern Modal)
function setupQrToggle() {
  const qrToggleBtn = $('qrToggleBtn');

  qrToggleBtn?.addEventListener('click', async () => {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('app', 'account_modals');
    }
    _bindQrModalInner();
    window.currentModalQrUri = null;
    syncMainQrModalImage();
    openModal('qrModal');
    syncTelegramBackButton();
  });

  _bindQrModalInner();
}

// 5.1 Subscription Configs & 6. Revoke Modals (Lazy via app_account_tools.js)
function setupConfigsModal() {
  $('openConfigsModalBtn')?.addEventListener('click', async () => {
    if (typeof window.ensureFeatureScript === 'function') {
      await window.ensureFeatureScript('app_account_tools');
    }
    window.openConfigsModalTool?.();
  });
}

function setupRevokeAndKill() {
  const launchRevoke = async () => {
    if (typeof window.ensureFeatureScript === 'function') {
      await window.ensureFeatureScript('app_account_tools');
    }
    window.openRevokeModalTool?.();
  };
  const openBtn = $('openRevokeModalBtn');
  if (openBtn && !openBtn.dataset.revokeBound) {
    openBtn.dataset.revokeBound = '1';
    openBtn.addEventListener('click', launchRevoke);
  }
  const topBtn = $('revokeSubBtnTop');
  if (topBtn && !topBtn.dataset.revokeBound) {
    topBtn.dataset.revokeBound = '1';
    topBtn.addEventListener('click', launchRevoke);
  }
}

// 7. 1-Click Client Importers & Tutorial Guide System
const getSubUrl = () => {
  const url = (window.lastUserData?.active_sub?.subscription_url || $('subInput')?.value || '').trim();
  if (_isUnsetSubPlaceholder(url)) {
    showToast(_appTr('اشتراک فعالی برای اتصال یافت نشد.', 'No active subscription found to connect.'));
    return null;
  }
  return url;
};
window.getSubUrl = getSubUrl;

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

  showToast(_appTr(`در حال انتقال به ${appName} (لینک در کلیپ‌بورد کپی شد)`, `Opening ${appName} (subscription link copied)`));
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
    },
    {
      id: 'dodo',
      name: 'DoDo APP',
      version: '2.5.5',
      desc: 'کلاینت مدرن و سبک در اپ‌استور با پشتیبانی از لینک رمزنگاری‌شده و اتصال سریع',
      icon: '🐦',
      scheme: (url) => `dodoapp://import?url=${encodeURIComponent(url)}`
    },
    {
      id: 'ghostlane',
      name: 'Ghostlane',
      version: '1.0.514',
      desc: 'تانل امن و منبع‌باز چندپروتکله مبتنی بر عبور از ترافیک تماس ویدیویی، سبک و بدون نیاز به اکانت',
      icon: '👻',
      scheme: null,
      defaultDownloadUrl: 'https://apps.apple.com/app/id6795355210'
    },
    {
      id: 'anywhere',
      name: 'Anywhere',
      version: '2.7',
      desc: 'کلاینت تماماً بومی iOS و Apple TV نوشته‌شده با Swift با هسته اختصاصی بدون سربار اضافه',
      icon: '⚡',
      badges: ['📺 Apple TV'],
      scheme: null,
      defaultDownloadUrl: 'https://apps.apple.com/us/app/anywhere-proxy/id6758235178'
    },
    {
      id: 'rabbithole',
      name: 'RabbitHole',
      version: '1.7.2',
      desc: 'کلاینت سریع و مدرن اپ‌استور برای آیفون، آیپد و مک با رابط کاربری ساده',
      icon: '🐇',
      scheme: null,
      defaultDownloadUrl: 'https://apps.apple.com/us/app/rabbithole-vpn-client/id6683309629'
    },
    {
      id: 'stash',
      name: 'Stash',
      version: '5.0.0',
      desc: 'کلاینت پیشرفته مبتنی بر قوانین (Rule-Based) در اپ‌استور با پشتیبانی کامل از Clash و فرمت‌های مدرن',
      icon: '🧰',
      scheme: (url) => `stash://install-config?url=${encodeURIComponent(url)}&name=${encodeURIComponent(window.lastUserData?.bot_username || 'Subscription')}`,
      defaultDownloadUrl: 'https://apps.apple.com/us/app/stash-rule-based-proxy/id1596063349'
    },
    {
      id: 'nimb',
      name: 'Nimb',
      version: '1.1.1',
      desc: 'کلاینت مدرن و سریع VLESS و Xray برای آیفون و آیپد با پشتیبانی کامل از لینک اشتراک',
      icon: '🛡️',
      scheme: null,
      defaultDownloadUrl: 'https://apps.apple.com/us/app/nimb-vless-xray-client/id6835415042'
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
    },
    {
      id: 'dodo',
      name: 'DoDo APP',
      version: '2.2.0-2107',
      desc: 'کلاینت سریع و روان اندروید مبتنی بر Xray با پشتیبانی کامل از اشتراک‌های رمناویو',
      icon: '🐦',
      scheme: (url) => `dodoapp://import?url=${encodeURIComponent(url)}`
    },
    {
      id: 'rawline',
      name: 'Rawline',
      version: '1.1.8',
      desc: 'کلاینت مدرن اندروید بر پایه هسته‌های قدرتمند sing-box و Xray با پشتیبانی از تانل‌های پیشرفته',
      icon: '⚡️',
      scheme: null,
      defaultExtraUrl: 'https://github.com/ttrroyy/RawlineMobile/releases/download/rawline-1.1.8/RawlineMobile-1.1.8-arm64-v8a.apk'
    },
    {
      id: 'ghostlane',
      name: 'Ghostlane',
      version: '1.0.514',
      desc: 'کلاینت منبع‌باز چندپلتفرمه با تانل رمزنگاری‌شده داخل تماس ویدیویی و پایداری فوق‌العاده در محدودیت‌ها',
      icon: '👻',
      scheme: null,
      defaultDownloadUrl: 'https://play.google.com/store/apps/details?id=org.proofkit.app',
      defaultExtraUrl: 'https://github.com/ghostlane-project/ghostlane/releases/download/v1.0.514/Ghostlane-universal.apk'
    },
    {
      id: 'v2open',
      name: 'V2Open',
      version: '1.5.2',
      desc: 'کلاینت مدرن و منبع‌باز اندروید بر پایه هسته‌های sing-box و Xray با مدیریت قوانین مسیریابی و DNS',
      icon: '🛡️',
      scheme: null,
      defaultDownloadUrl: 'https://github.com/DinonowDev/v2open/releases/download/v1.5.2/V2Open-1.5.2-build13-android-universal.apk',
      defaultExtraUrl: 'https://github.com/DinonowDev/v2open/releases/latest'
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
    },
    {
      id: 'dodo',
      name: 'DoDo APP',
      version: '1.0.2',
      desc: 'نسخه ویندوز کلاینت DoDo APP با رابط کاربری ساده و مدیریت یکپارچه اشتراک',
      icon: '🐦',
      scheme: (url) => `dodoapp://import?url=${encodeURIComponent(url)}`
    },
    {
      id: 'tunray',
      name: 'TunRay',
      version: '0.2.6',
      desc: 'کلاینت سریع و سبک ویندوز با هسته‌های Xray و OpenVPN، تست پینگ واقعی سرورها و تفکیک سایت‌ها',
      icon: '🛡️',
      scheme: null,
      defaultDownloadUrl: 'https://github.com/Mahan-Imanian/tunray/releases/download/v0.2.6/TunRay_0.2.6_x64-setup.exe',
      defaultPortableUrl: 'https://github.com/Mahan-Imanian/tunray/releases/download/v0.2.6/TunRay_0.2.6_x64-portable.zip'
    },
    {
      id: 'ghostlane',
      name: 'Ghostlane',
      version: '1.0.514',
      desc: 'نسخه ویندوز کلاینت منبع‌باز Ghostlane با تانل مخفی، رابط ساده و نسخه پرتابل',
      icon: '👻',
      scheme: null,
      defaultDownloadUrl: 'https://github.com/ghostlane-project/ghostlane/releases/download/v1.0.514/Ghostlane-1.0.514-windows-amd64.exe',
      defaultPortableUrl: 'https://github.com/ghostlane-project/ghostlane/releases/download/v1.0.514/Ghostlane-1.0.514-windows-amd64-portable.zip'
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
    },
    {
      id: 'ghostlane',
      name: 'Ghostlane',
      version: '1.0.514',
      desc: 'نسخه macOS کلاینت منبع‌باز Ghostlane ویژه مک بوک‌های Apple Silicon و اینتل',
      icon: '👻',
      scheme: null,
      defaultDownloadUrl: 'https://apps.apple.com/app/id6795355210',
      defaultExtraUrl: 'https://github.com/ghostlane-project/ghostlane/releases/download/v1.0.514/Ghostlane-1.0.514-macos-arm64.dmg'
    },
    {
      id: 'rabbithole',
      name: 'RabbitHole',
      version: '1.7.2',
      desc: 'نسخه بومی macOS اپلیکیشن RabbitHole در اپ‌استور با اتصال روان و سبک',
      icon: '🐇',
      scheme: null,
      defaultDownloadUrl: 'https://apps.apple.com/us/app/rabbithole-vpn-client/id6683309629'
    },
    {
      id: 'v2open',
      name: 'V2Open',
      version: '1.5.2',
      desc: 'کلاینت بومی macOS (SwiftUI + Rust) مبتنی بر هسته‌های sing-box و Xray برای اپل سیلیکون و اینتل',
      icon: '🛡️',
      scheme: null,
      defaultDownloadUrl: 'https://github.com/DinonowDev/v2open/releases/latest',
      defaultExtraUrl: 'https://github.com/DinonowDev/v2open/releases/download/v1.5.2/V2Open-1.5.2-build13-macos-arm64.zip'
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
    },
    {
      id: 'ghostlane',
      name: 'Ghostlane',
      version: '1.0.514',
      desc: 'نسخه لینوکس کلاینت منبع‌باز Ghostlane در قالب AppImage با پایداری بالا',
      icon: '👻',
      scheme: null,
      defaultDownloadUrl: 'https://github.com/ghostlane-project/ghostlane/releases/download/v1.0.514/Ghostlane-1.0.514-linux-amd64.AppImage'
    },
    {
      id: 'flowvy',
      name: 'Flowvy',
      version: '0.3.6',
      desc: 'کلاینت مدرن و سبک لینوکس (بسته .deb) مبتنی بر هسته mihomo و نوشته شده با Rust',
      icon: '🌊',
      scheme: null,
      defaultDownloadUrl: 'https://github.com/flowvy/desktop/releases/latest'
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
    },
    {
      id: 'anywhere',
      name: 'Anywhere',
      version: '2.7',
      desc: 'کلاینت تماماً بومی tvOS برای اپل تی‌وی نوشته‌شده با Swift و عملکرد بهینه',
      icon: '⚡',
      scheme: null,
      badges: ['📺 Apple TV']
    }
  ],
  openwrt: [
    {
      id: 'gatygo',
      name: 'gatygo',
      version: '20261125.1231',
      desc: 'کلاینت VPN مخصوص روترهای OpenWrt (نسخه 25.12) با پشتیبانی از اشتراک Xray-JSON و مسیریابی کامل شبکه خانگی',
      icon: '📡',
      iconImg: '/static/img/apps/gatygo.svg?v=fl2',
      scheme: null,
      defaultDownloadUrl: 'https://github.com/id-filatov/gatygo/releases/latest',
      badges: ['📡 OpenWrt Router', '⚙️ Xray-JSON']
    },
    {
      id: 'gozarbin',
      name: 'Gozarbin',
      version: '5.9.7r1',
      desc: 'کلاینت هسته Rust (Aether) و sing-box مخصوص روترهای OpenWrt با رابط فارسی LuCI، تانل TUN و WARP',
      icon: '📡',
      iconImg: '/static/img/icons/router.svg?v=fl2',
      scheme: null,
      defaultDownloadUrl: 'https://github.com/dreamboxone/gozarbin/releases/latest',
      badges: ['📡 OpenWrt Router', '⚙️ LuCI UI']
    },
    {
      id: 'zirgozar',
      name: 'Zirgozar',
      version: '5.9.21',
      desc: 'مرکز مدیریت جامع VPN برای روترهای OpenWrt با پشتیبانی از Xray، sing-box، WireGuard، AmneziaWG و Hysteria2',
      icon: '📡',
      iconImg: '/static/img/icons/router.svg?v=fl2',
      scheme: null,
      defaultDownloadUrl: 'https://github.com/dreamboxone/zirgozar/releases/latest',
      badges: ['📡 OpenWrt Router', '⚙️ All-in-One']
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
    /\.(apk|ipk|exe|msi|dmg|pkg|appimage|deb|rpm|zip|7z|tar\.gz|tar\.xz)$/.test(cleanPath)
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
  { name: 'ZoneGate', primary: '92.114.24.24', secondary: '87.107.94.94', doh: '', dot: '' },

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

window.renderDashboardBirthdayCountdown = renderDashboardBirthdayCountdown;

// --- Visual Tutorials, App Media Showcase & Lightbox Helpers (Phase 4) ---
function _getClientAppsOverride() {
  const raw = window.lastUserData?.client_apps_override;
  if (!raw) return {};
  if (typeof raw === 'object') return raw;
  try {
    return JSON.parse(raw) || {};
  } catch (e) {
    return {};
  }
}

function _getAppMediaEntry(appId) {
  const raw = _getClientAppsOverride()?.app_media?.[appId];
  const screenshots = Array.isArray(raw?.screenshots)
    ? raw.screenshots.map(s => ({ url: String(s?.url || '').trim(), caption: String(s?.caption || '').trim() })).filter(s => s.url)
    : [];
  const guide_steps = Array.isArray(raw?.guide_steps)
    ? raw.guide_steps.map(x => String(x || '').trim()).filter(Boolean)
    : [];
  return { screenshots, guide_steps };
}

function _getVisualTutorialsList() {
  const raw = window.lastUserData?.visual_tutorials;
  let arr = [];
  if (Array.isArray(raw)) arr = raw;
  else if (typeof raw === 'string') {
    try { arr = JSON.parse(raw); } catch (e) { arr = []; }
  }
  return (Array.isArray(arr) ? arr : []).filter(t => t && t.active !== false && (t.title || (t.steps && t.steps.length)));
}

function _syncTutorialTabHighlight(targetOs) {
  document.querySelectorAll('.tutorial-os-tab').forEach(tab => {
    const isTarget = tab.getAttribute('data-os') === targetOs;
    if (isTarget) {
      tab.classList.add('tab-pill-active', 'shadow', 'font-bold');
      tab.classList.remove('t-muted', 'text-slate-400', 'font-medium');
    } else {
      tab.classList.remove('tab-pill-active', 'text-white', 'shadow', 'font-bold');
      tab.classList.add('t-muted', 'font-medium');
    }
  });
}

function _buildTutorialCodeBlockHtml(codeText, langLabel = 'JSON / Code') {
  const cleanCode = String(codeText || '').replace(/^\n+|\n+$/g, '');
  if (!cleanCode) return '';
  const safeLbl = escapeHtml(String(langLabel || 'JSON / Code').toUpperCase());
  return `
    <div class="mt-1.5 rounded-xl border border-card-border card overflow-hidden" dir="ltr">
      <div class="flex items-center justify-between px-2.5 py-1.5 border-b border-card-border card-inset text-[10px]">
        <span class="font-mono font-bold t-accent tracking-wide">${safeLbl}</span>
        <button type="button" class="btn-copy-tut-code inline-flex items-center gap-1 px-2 py-0.5 rounded-lg card border border-card-border t-main hover:border-cyan-500/40 font-bold text-[10px] transition active:scale-95" data-code="${escapeHtml(encodeURIComponent(cleanCode))}">
          ${uiIcon('copy', 'w-3 h-3 shrink-0')}
          <span>${_appTr('کپی کد', 'Copy code')}</span>
        </button>
      </div>
      <pre class="p-2.5 text-[11px] font-mono t-main overflow-x-auto custom-scroll whitespace-pre leading-relaxed text-left"><code>${escapeHtml(cleanCode)}</code></pre>
    </div>`;
}

function _buildTutorialLinkChipHtml(rawUrl, customLabel = '') {
  const safeUrl = typeof window.safeHttpUrl === 'function'
    ? window.safeHttpUrl(rawUrl)
    : (/^https?:\/\//i.test(String(rawUrl || '').trim()) ? String(rawUrl).trim() : '');
  if (!safeUrl) return '';
  const displayLbl = String(customLabel || '').trim() || safeUrl.replace(/^https?:\/\//i, '');
  return `
    <div class="mt-1.5 flex items-center gap-1.5" dir="ltr">
      <button type="button" class="btn-open-tut-link flex-1 min-w-0 px-2.5 py-1.5 rounded-xl s-info-soft border text-[11px] font-bold flex items-center justify-between gap-2 transition active:scale-[0.99] text-left" data-url="${escapeHtml(safeUrl)}" title="${escapeHtml(safeUrl)}">
        <span class="flex items-center gap-1.5 min-w-0">
          ${uiIcon('link', 'w-3.5 h-3.5 shrink-0')}
          <span class="truncate font-sans">${escapeHtml(displayLbl)}</span>
        </span>
        <span class="text-[10px] opacity-80 shrink-0">${_appTr('باز کردن', 'Open')}</span>
      </button>
      <button type="button" class="btn-copy-tut-link w-8 h-8 rounded-xl card border border-card-border flex items-center justify-center t-muted hover:t-accent hover:border-cyan-500/40 transition active:scale-95 shrink-0" data-url="${escapeHtml(safeUrl)}" title="${_appTr('کپی لینک', 'Copy link')}">
        ${uiIcon('copy', 'w-3.5 h-3.5 shrink-0')}
      </button>
    </div>`;
}

function _renderTutorialTextWithLinksHtml(textPart) {
  const raw = String(textPart || '').trim();
  if (!raw) return '';
  const extractedUrls = [];
  const cleanedText = raw.replace(/https?:\/\/[^\s<>"')]+/gi, (m) => {
    const safeU = typeof window.safeHttpUrl === 'function' ? window.safeHttpUrl(m) : m;
    if (safeU && !extractedUrls.includes(safeU)) extractedUrls.push(safeU);
    return m;
  });
  const paraHtml = `<p class="text-[11px] t-muted leading-relaxed whitespace-pre-line">${escapeHtml(cleanedText)}</p>`;
  const linksHtml = extractedUrls.map(u => _buildTutorialLinkChipHtml(u)).join('');
  return paraHtml + linksHtml;
}

function _renderTutorialStepRichContent(st) {
  const rawDesc = String(st?.desc || '');
  let html = '';
  if (rawDesc.trim()) {
    const fenceRe = /```([A-Za-z0-9_-]*)[ \t]*\r?\n?([\s\S]*?)```/g;
    let lastIdx = 0;
    let match;
    while ((match = fenceRe.exec(rawDesc)) !== null) {
      if (match.index > lastIdx) {
        html += _renderTutorialTextWithLinksHtml(rawDesc.slice(lastIdx, match.index));
      }
      const fenceLang = (match[1] || 'JSON').toUpperCase();
      html += _buildTutorialCodeBlockHtml(match[2], fenceLang);
      lastIdx = fenceRe.lastIndex;
    }
    if (lastIdx < rawDesc.length) {
      html += _renderTutorialTextWithLinksHtml(rawDesc.slice(lastIdx));
    }
  }
  if (st?.code && String(st.code).trim()) {
    html += _buildTutorialCodeBlockHtml(st.code, 'JSON / Code');
  }
  if (st?.link && String(st.link).trim()) {
    html += _buildTutorialLinkChipHtml(st.link, st.link_label || '');
  }
  return html;
}

function _renderVisualTutorialAccordionsHtml(tutorials, compact) {
  if (!tutorials.length) return '';
  const dirAttr = _appIsEn() ? 'ltr' : 'rtl';
  const cards = tutorials.map((tut, tIdx) => {
    const osBadgeMap = {
      all: _appTr('همه پلتفرم‌ها', 'All Platforms'),
      android: 'Android',
      ios: 'iOS',
      windows: 'Windows',
      macos: 'macOS',
      linux: 'Linux',
      openwrt: 'OpenWrt',
    };
    const osLabel = osBadgeMap[tut.os] || osBadgeMap.all;
    const stepsHtml = (tut.steps || []).map((st, sIdx) => {
      const stepImgs = (Array.isArray(st.images) && st.images.length ? st.images : (st.image ? [st.image] : [])).filter(Boolean);
      const imgHtml = stepImgs.length === 1
        ? `<button type="button" class="btn-open-lightbox mt-2 w-full rounded-xl overflow-hidden border border-card-border block card-inset p-1.5 cursor-pointer group" data-src="${escapeHtml(stepImgs[0])}" data-caption="${escapeHtml(st.title || tut.title || '')}">
             <img src="${escapeHtml(stepImgs[0])}" alt="${escapeHtml(st.title || '')}" class="tutorial-step-thumb" loading="lazy" />
             <span class="pt-1.5 pb-0.5 px-2 text-[10px] t-accent font-bold inline-flex items-center justify-center gap-1 w-full">${uiIcon('search', 'w-3 h-3 shrink-0')}<span>${_appTr('برای بزرگ‌نمایی لمس کنید', 'Tap to zoom')}</span></span>
           </button>`
        : (stepImgs.length > 1
          ? `<div class="grid grid-cols-2 gap-2 mt-2">${stepImgs.map((imgUrl, iIdx) => `
              <button type="button" class="btn-open-lightbox rounded-xl overflow-hidden border border-card-border block card-inset p-1 cursor-pointer group" data-src="${escapeHtml(imgUrl)}" data-caption="${escapeHtml((st.title || tut.title || '') + ' (' + (iIdx + 1) + ')')}">
                <img src="${escapeHtml(imgUrl)}" alt="${escapeHtml(st.title || '')}" class="app-showcase-thumb" loading="lazy" />
                <span class="pt-1 pb-0.5 text-[10px] t-accent font-bold inline-flex items-center justify-center gap-1 w-full">${uiIcon('search', 'w-3 h-3 shrink-0')}<span>${_appTr('بزرگ‌نمایی', 'Zoom')}</span></span>
              </button>`).join('')}
            </div>`
          : '');
      const richStepHtml = _renderTutorialStepRichContent(st);
      return `
        <div class="p-2.5 rounded-xl card-inset border border-card-border space-y-1">
          <div class="flex items-center gap-2">
            <span class="step-num-badge bg-cyan-500/20 border border-cyan-500/40 t-accent">${sIdx + 1}</span>
            <b class="text-xs t-main font-bold">${escapeHtml(st.title || _appTr(`مرحله ${sIdx + 1}`, `Step ${sIdx + 1}`))}</b>
          </div>
          ${richStepHtml}
          ${imgHtml}
        </div>`;
    }).join('');

    return `
      <div class="tut-acc-card rounded-xl card-inset border border-card-border overflow-hidden">
        <button type="button" class="btn-tut-accordion w-full p-3 flex items-center justify-between gap-2 text-start bg-transparent border-0 cursor-pointer" aria-expanded="false">
          <div class="flex items-center gap-2 min-w-0">
            <span class="px-2 py-0.5 rounded-lg bg-amber-500/15 t-warn border border-amber-500/30 text-[10px] font-bold shrink-0">${escapeHtml(tut.category || _appTr('آموزش', 'Guide'))}</span>
            <b class="text-xs t-main font-bold truncate">${escapeHtml(tut.title || _appTr('راهنمای اتصال', 'Connection Guide'))}</b>
          </div>
          <div class="flex items-center gap-1.5 shrink-0">
            <span class="text-[10px] t-muted">${escapeHtml(osLabel)}</span>
            <svg class="tut-acc-chevron w-4 h-4 t-muted transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/></svg>
          </div>
        </button>
        <div class="tut-acc-body p-3 pt-2 border-t border-card-border space-y-2 hidden">
          ${stepsHtml || `<div class="text-[11px] t-muted text-center py-2">${_appTr('مرحله‌ای ثبت نشده است.', 'No steps configured.')}</div>`}
        </div>
      </div>`;
  }).join('');

  if (compact) {
    return `
      <div class="pt-3 mt-2 border-t border-card-border space-y-2" dir="${dirAttr}">
        <div class="flex items-center justify-between px-1">
          <b class="text-xs t-main flex items-center gap-1.5">
            <img src="/static/img/icons/tutorial.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
            <span>${_appTr('آموزش‌های تصویری مرتبط', 'Related Visual Guides')}</span>
          </b>
          <span class="text-[10px] t-muted num-bidi">${tutorials.length}</span>
        </div>
        ${cards}
      </div>`;
  }
  return `<div class="space-y-2.5" dir="${dirAttr}">${cards}</div>`;
}

function _bindVisualTutorialAccordions(rootEl) {
  if (!rootEl) return;
  rootEl.querySelectorAll('.btn-tut-accordion').forEach(btn => {
    btn.addEventListener('click', () => {
      const card = btn.closest('.tut-acc-card');
      const body = card?.querySelector('.tut-acc-body');
      const chevron = btn.querySelector('.tut-acc-chevron');
      if (!body) return;
      const opening = body.classList.contains('hidden');
      body.classList.toggle('hidden', !opening);
      btn.setAttribute('aria-expanded', opening ? 'true' : 'false');
      chevron?.classList.toggle('rotate-180', opening);
      hapticFeedback('selection');
    });
  });
  rootEl.querySelectorAll('.btn-open-lightbox').forEach(btn => {
    btn.addEventListener('click', () => {
      const groupEl = btn.closest('.card-inset, .space-y-2') || rootEl;
      const peers = Array.from(groupEl.querySelectorAll('.btn-open-lightbox'));
      const gallery = peers.map(p => ({
        url: p.getAttribute('data-src') || '',
        caption: p.getAttribute('data-caption') || '',
      })).filter(x => x.url);
      const idx = Math.max(0, peers.indexOf(btn));
      if (gallery.length > 1) openMediaLightbox(gallery, idx);
      else openMediaLightbox(btn.getAttribute('data-src'), btn.getAttribute('data-caption'));
    });
  });
  rootEl.querySelectorAll('.btn-copy-tut-code').forEach(btn => {
    btn.addEventListener('click', async () => {
      let codeVal = '';
      try { codeVal = decodeURIComponent(btn.getAttribute('data-code') || ''); } catch (_) { codeVal = btn.getAttribute('data-code') || ''; }
      if (!codeVal) return;
      await copyToClipboard(codeVal, _appTr('📋 کد با موفقیت کپی شد.', '📋 Code copied to clipboard.'));
      hapticFeedback('success');
      if (typeof window.flashCopyIconFeedback === 'function') window.flashCopyIconFeedback(btn);
    });
  });
  rootEl.querySelectorAll('.btn-copy-tut-link').forEach(btn => {
    btn.addEventListener('click', async () => {
      const linkVal = btn.getAttribute('data-url') || '';
      if (!linkVal) return;
      await copyToClipboard(linkVal, _appTr('📋 لینک با موفقیت کپی شد.', '📋 Link copied to clipboard.'));
      hapticFeedback('success');
      if (typeof window.flashCopyIconFeedback === 'function') window.flashCopyIconFeedback(btn);
    });
  });
  rootEl.querySelectorAll('.btn-open-tut-link').forEach(btn => {
    btn.addEventListener('click', () => {
      const linkVal = btn.getAttribute('data-url') || '';
      if (!linkVal) return;
      try {
        if (window.Telegram?.WebApp?.openLink) window.Telegram.WebApp.openLink(linkVal);
        else if (window.openExternalUrl) window.openExternalUrl(linkVal);
        else window.open(linkVal, '_blank', 'noopener,noreferrer');
      } catch (_) {
        if (window.openExternalUrl) window.openExternalUrl(linkVal);
      }
      hapticFeedback('impact');
    });
  });
}

function renderVisualGuidesTab() {
  currentTutorialOS = 'guides';
  _syncTutorialTabHighlight('guides');
  const listContainer = $('tutorialAppsList');
  if (!listContainer) return;
  const tutorials = _getVisualTutorialsList();
  if (!tutorials.length) {
    const dirAttr = _appIsEn() ? 'ltr' : 'rtl';
    listContainer.innerHTML = `<div class="p-6 text-center space-y-2 card-inset rounded-xl border border-card-border" dir="${dirAttr}"><div class="flex justify-center t-accent">${uiIcon('tutorial', 'w-7 h-7')}</div><b class="text-xs t-main block">${_appTr('هنوز آموزش تصویری ثبت نشده است', 'No visual guides yet')}</b><span class="text-[11px] t-muted block">${_appTr('آموزش‌های فعال مثل تنظیم IPv6 به محض ثبت در این بخش نمایش داده می‌شوند.', 'Step-by-step guides published by admin will appear here.')}</span></div>`;
    return;
  }
  listContainer.innerHTML = _renderVisualTutorialAccordionsHtml(tutorials, false);
  _bindVisualTutorialAccordions(listContainer);
}

let _mediaLightboxZoomLevel = 0;
let _mediaLightboxGallery = [];
let _mediaLightboxIdx = 0;

function _applyMediaLightboxZoom(level) {
  const img = $('mediaLightboxImg');
  const vp = $('mediaLightboxViewport');
  const lbl = $('mediaLightboxZoomLabel');
  const clamped = Math.max(0, Math.min(2, Number(level) || 0));
  _mediaLightboxZoomLevel = clamped;
  if (img) {
    img.classList.toggle('is-zoomed-1', clamped === 1);
    img.classList.toggle('is-zoomed-2', clamped === 2);
  }
  if (vp) {
    vp.classList.toggle('items-start', clamped > 0);
    vp.classList.toggle('justify-start', clamped > 0);
    vp.classList.toggle('items-center', clamped === 0);
    vp.classList.toggle('justify-center', clamped === 0);
  }
  if (lbl) {
    lbl.textContent = clamped === 2 ? '210%' : (clamped === 1 ? '145%' : '100%');
  }
}

function _renderMediaLightboxSlide() {
  const img = $('mediaLightboxImg');
  const capEl = $('mediaLightboxCaption');
  const navEl = $('mediaLightboxNav');
  const counterEl = $('mediaLightboxCounter');
  const prevBtn = $('mediaLightboxPrevBtn');
  const nextBtn = $('mediaLightboxNextBtn');
  const item = _mediaLightboxGallery[_mediaLightboxIdx];
  if (!item || !img) return;
  _applyMediaLightboxZoom(0);
  img.src = item.url;
  if (capEl) {
    const cleanCap = String(item.caption || '').trim();
    capEl.textContent = cleanCap;
    capEl.classList.toggle('hidden', !cleanCap);
  }
  const count = _mediaLightboxGallery.length;
  if (navEl) navEl.classList.toggle('hidden', count <= 1);
  if (counterEl) counterEl.textContent = `${_mediaLightboxIdx + 1} / ${count}`;
  if (prevBtn) prevBtn.disabled = _mediaLightboxIdx <= 0;
  if (nextBtn) nextBtn.disabled = _mediaLightboxIdx >= count - 1;
}

function stepMediaLightbox(delta) {
  const count = _mediaLightboxGallery.length;
  if (count <= 1) return;
  const next = _mediaLightboxIdx + (Number(delta) || 0);
  if (next < 0 || next >= count) return;
  _mediaLightboxIdx = next;
  _renderMediaLightboxSlide();
  hapticFeedback('selection');
}

function setMediaLightboxZoom(arg) {
  const step = Number(arg);
  if (step === 0) _applyMediaLightboxZoom(0);
  else _applyMediaLightboxZoom(_mediaLightboxZoomLevel + (step > 0 ? 1 : -1));
  hapticFeedback('selection');
}

function cycleMediaLightboxZoom() {
  _applyMediaLightboxZoom((_mediaLightboxZoomLevel + 1) % 3);
  hapticFeedback('selection');
}

function _bindMediaLightboxInteractions() {
  const modal = $('mediaLightboxModal');
  if (!modal || modal.dataset.lbNavBound === '1') return;
  modal.dataset.lbNavBound = '1';
  let touchStartX = null;
  const vp = $('mediaLightboxViewport');
  vp?.addEventListener('touchstart', (e) => {
    if (_mediaLightboxZoomLevel === 0 && e.touches?.length === 1) {
      touchStartX = e.touches[0].clientX;
    } else {
      touchStartX = null;
    }
  }, { passive: true });
  vp?.addEventListener('touchend', (e) => {
    if (touchStartX === null || _mediaLightboxZoomLevel > 0) return;
    const endX = e.changedTouches?.[0]?.clientX;
    if (typeof endX !== 'number') return;
    const dx = endX - touchStartX;
    touchStartX = null;
    if (Math.abs(dx) < 42) return;
    stepMediaLightbox(dx < 0 ? 1 : -1);
  }, { passive: true });
  const _closeMediaLightboxOnEsc = () => {
    const m = $('mediaLightboxModal');
    if (!m || m.classList.contains('hidden')) return false;
    closeMediaLightbox();
    return true;
  };
  if (typeof window.registerEscapeHandler === 'function') {
    window.registerEscapeHandler('mediaLightbox', _closeMediaLightboxOnEsc, { priority: 90 });
  }
  document.addEventListener('keydown', (e) => {
    const m = $('mediaLightboxModal');
    if (!m || m.classList.contains('hidden')) return;
    if (e.key === 'Escape' && typeof window.registerEscapeHandler !== 'function') {
      closeMediaLightbox();
    } else if (e.key === 'ArrowRight') {
      stepMediaLightbox(1);
    } else if (e.key === 'ArrowLeft') {
      stepMediaLightbox(-1);
    }
  });
}

function openMediaLightbox(srcOrGallery, captionOrIdx) {
  const modal = $('mediaLightboxModal');
  if (!modal || !srcOrGallery) return;
  _bindMediaLightboxInteractions();
  if (Array.isArray(srcOrGallery)) {
    _mediaLightboxGallery = srcOrGallery
      .map(it => ({ url: String(it?.url || '').trim(), caption: String(it?.caption || '').trim() }))
      .filter(it => it.url);
    if (!_mediaLightboxGallery.length) return;
    const startIdx = Number(captionOrIdx) || 0;
    _mediaLightboxIdx = Math.max(0, Math.min(_mediaLightboxGallery.length - 1, startIdx));
  } else {
    const singleUrl = String(srcOrGallery || '').trim();
    if (!singleUrl) return;
    _mediaLightboxGallery = [{ url: singleUrl, caption: String(captionOrIdx || '').trim() }];
    _mediaLightboxIdx = 0;
  }
  _renderMediaLightboxSlide();
  openModal('mediaLightboxModal');
  syncTelegramBackButton();
  hapticFeedback('impact');
}

function closeMediaLightbox() {
  closeModal('mediaLightboxModal');
  _applyMediaLightboxZoom(0);
  _mediaLightboxGallery = [];
  _mediaLightboxIdx = 0;
  const img = $('mediaLightboxImg');
  if (img) img.src = '';
  $('mediaLightboxNav')?.classList.add('hidden');
  syncTelegramBackButton();
}
window.setMediaLightboxZoom = setMediaLightboxZoom;
window.cycleMediaLightboxZoom = cycleMediaLightboxZoom;
window.stepMediaLightbox = stepMediaLightbox;

let _activeShowcaseCtx = null;

function _findClientAppDef(os, appId) {
  const list = CLIENT_APPS_DATA[os] || [];
  const exact = list.find(a => a.id === appId);
  if (exact) return { appDef: exact, os };
  for (const [k, arr] of Object.entries(CLIENT_APPS_DATA)) {
    const found = (arr || []).find(a => a.id === appId);
    if (found) return { appDef: found, os: k };
  }
  return { appDef: null, os };
}

function _renderAppShowcaseBody() {
  const bodyEl = $('appShowcaseContent');
  const ctx = _activeShowcaseCtx;
  if (!bodyEl || !ctx) return;
  const dirAttr = _appIsEn() ? 'ltr' : 'rtl';
  bodyEl.setAttribute('dir', dirAttr);
  const tabsBar = $('appShowcaseTabsBar');
  if (tabsBar) tabsBar.setAttribute('dir', dirAttr);
  const badgeEl = $('appShowcaseBadge');
  if (badgeEl) badgeEl.setAttribute('dir', dirAttr);
  const footerEl = $('appShowcaseFooter');
  if (footerEl) footerEl.setAttribute('dir', dirAttr);

  const baseTabCls = 'flex-1 min-w-0 py-1.5 px-1 rounded-xl transition text-center flex flex-col sm:flex-row items-center justify-center gap-0.5 sm:gap-1 whitespace-nowrap text-[10px] sm:text-xs';
  ['screenshots', 'guide', 'download'].forEach(tab => {
    const btn = $(`appShowcaseTab_${tab}`);
    if (!btn) return;
    const isAct = ctx.activeTab === tab;
    btn.className = isAct
      ? `${baseTabCls} font-bold tab-pill-active`
      : `${baseTabCls} font-medium t-muted hover:t-main`;
  });

  if (ctx.activeTab === 'screenshots') {
    const shots = ctx.mediaEntry.screenshots || [];
    if (!shots.length) {
      bodyEl.innerHTML = `<div class="p-5 text-center rounded-xl card-inset border border-card-border space-y-1.5"><div class="flex justify-center t-accent">${uiIcon('photo', 'w-7 h-7')}</div><b class="text-xs t-main block">${_appTr('اسکرین‌شاتی ثبت نشده است', 'No screenshots available')}</b><span class="text-[11px] t-muted block">${_appTr('می‌توانید از تب «آموزش اتصال» یا «دانلود» استفاده کنید.', 'Use Setup Guide or Download tabs above.')}</span></div>`;
      return;
    }
    const galleryItems = shots.map(it => ({ url: it.url, caption: it.caption || ctx.name }));
    bodyEl.innerHTML = `
      <div class="grid grid-cols-2 gap-2.5">
        ${shots.map((s, sIdx) => `
          <button type="button" class="btn-open-lightbox card-inset border border-card-border rounded-xl overflow-hidden flex flex-col text-start p-0 cursor-pointer active:scale-95 transition" data-idx="${sIdx}" data-src="${escapeHtml(s.url)}" data-caption="${escapeHtml(s.caption || ctx.name)}">
            <img src="${escapeHtml(s.url)}" alt="${escapeHtml(s.caption || ctx.name)}" class="app-showcase-thumb" loading="lazy" />
            ${s.caption ? `<span class="p-2 text-[10px] t-main leading-snug block w-full">${escapeHtml(s.caption)}</span>` : `<span class="p-1.5 text-[10px] t-accent font-bold inline-flex items-center justify-center gap-1 w-full">${uiIcon('search', 'w-3 h-3 shrink-0')}<span>${_appTr('بزرگ‌نمایی', 'Zoom')}</span></span>`}
          </button>`).join('')}
      </div>`;
    bodyEl.querySelectorAll('.btn-open-lightbox').forEach(btn => {
      btn.addEventListener('click', () => {
        const clickedIdx = Number(btn.getAttribute('data-idx') || 0);
        openMediaLightbox(galleryItems, clickedIdx);
      });
    });
    return;
  }

  if (ctx.activeTab === 'guide') {
    const steps = ctx.mediaEntry.guide_steps || [];
    const defaultSteps = [
      _appTr('دکمه «کپی لینک اشتراک» یا «اتصال خودکار» را در پایین صفحه لمس کنید.', 'Tap "Copy Subscription Link" or "Auto Connect" below.'),
      _appTr(`برنامه ${ctx.name} را باز کرده و لینک اشتراک را از کلیپ‌بورد وارد (Import) کنید.`, `Open ${ctx.name} and import the subscription link from clipboard.`),
      _appTr('سپس یکی از سرورهای فعال را انتخاب کرده و دکمه اتصال را روشن کنید.', 'Select an active server and toggle connect on.'),
    ];
    const items = steps.length ? steps : defaultSteps;
    bodyEl.innerHTML = `
      <div class="space-y-2 text-start" dir="${dirAttr}">
        ${items.map((txt, idx) => `
          <div class="p-2.5 rounded-xl card-inset border border-card-border flex items-start gap-2.5">
            <span class="step-num-badge bg-cyan-500/20 border border-cyan-500/40 t-accent mt-0.5">${idx + 1}</span>
            <p class="text-xs t-main leading-relaxed flex-1 text-start">${escapeHtml(txt)}</p>
          </div>`).join('')}
        ${ctx.tutorialUrl ? `<button type="button" class="btn-showcase-ext w-full btn btn-secondary text-xs py-2 rounded-xl font-bold t-accent border border-cyan-500/30" data-url="${escapeHtml(ctx.tutorialUrl)}">${_appTr('📖 مشاهده آموزش تکمیلی', '📖 Open External Guide')}</button>` : ''}
      </div>`;
  } else {
    const links = [];
    if (ctx.downloadUrl) links.push({ label: _appTr('📥 دانلود نسخه اصلی / فروشگاه', '📥 Download Main Release'), url: ctx.downloadUrl, primary: true });
    if (ctx.extraUrl) links.push({ label: _appTr('📦 دانلود مستقیم (APK / Direct)', '📦 Direct Download'), url: ctx.extraUrl, primary: false });
    if (ctx.portableUrl) links.push({ label: _appTr('⚡ دانلود نسخه پرتابل (Portable)', '⚡ Download Portable'), url: ctx.portableUrl, primary: false });
    bodyEl.innerHTML = `
      <div class="space-y-2.5">
        ${links.length
          ? links.map(l => `<button type="button" class="btn-showcase-ext w-full ${l.primary ? 'btn btn-primary' : 'btn btn-secondary'} text-xs py-2.5 rounded-xl font-bold flex items-center justify-center gap-2 active:scale-95 transition" data-url="${escapeHtml(l.url)}">${l.label}</button>`).join('')
          : `<div class="p-4 text-center text-xs t-muted card-inset rounded-xl border border-card-border">${_appTr('لینک دانلود برای این برنامه ثبت نشده است.', 'No download URL available.')}</div>`}
      </div>`;
  }

  bodyEl.querySelectorAll('.btn-showcase-ext').forEach(btn => {
    btn.addEventListener('click', () => {
      const url = btn.getAttribute('data-url');
      if (!url) return;
      try {
        if (window.Telegram?.WebApp?.openLink) window.Telegram.WebApp.openLink(url);
        else window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
      } catch (e) {
        window.openExternalUrl ? window.openExternalUrl(url) : window.open(url, '_blank', 'noopener,noreferrer');
      }
      hapticFeedback('impact');
    });
  });
}

async function openAppShowcaseModal(os, appId) {
  if (!appId) return;
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }
  const modal = $('appShowcaseModal');
  if (!modal) return;

  const { appDef, os: resolvedOs } = _findClientAppDef(os || currentTutorialOS, appId);
  const overrides = _getClientAppsOverride();
  const osOv = overrides?.[resolvedOs]?.[appId] || (resolvedOs === 'windows' ? overrides?.desktop?.[appId] : null) || {};
  const mediaEntry = _getAppMediaEntry(appId);
  const name = appDef?.name || appId;
  const version = osOv.version || appDef?.version || '';
  const initialTab = mediaEntry.screenshots.length > 0
    ? 'screenshots'
    : (mediaEntry.guide_steps.length > 0 ? 'guide' : 'download');

  _activeShowcaseCtx = {
    os: resolvedOs,
    appId,
    name,
    scheme: appDef?.scheme || '',
    version,
    downloadUrl: osOv.download_url || appDef?.defaultDownloadUrl || appDef?.downloadUrl || '',
    portableUrl: osOv.download_portable_url || appDef?.defaultPortableUrl || appDef?.downloadPortableUrl || '',
    extraUrl: osOv.download_extra_url || appDef?.defaultExtraUrl || appDef?.downloadExtraUrl || '',
    tutorialUrl: osOv.tutorial_url || overrides?.tutorial_channel_url || appDef?.tutorialUrl || '',
    mediaEntry,
    activeTab: initialTab,
  };

  const titleEl = $('appShowcaseTitle');
  if (titleEl) titleEl.textContent = name;
  const verEl = $('appShowcaseVersion');
  if (verEl) {
    verEl.textContent = version ? `v${toEnglishDigits(version)}` : '';
    verEl.classList.toggle('hidden', !version);
  }
  const badgeEl = $('appShowcaseBadge');
  if (badgeEl) {
    const shotCount = mediaEntry.screenshots.length;
    if (shotCount > 0) {
      badgeEl.innerHTML = `<span class="num-bidi font-bold" dir="ltr">${shotCount}</span> <span>${_appTr('تصویر', shotCount === 1 ? 'shot' : 'shots')}</span>`;
      badgeEl.classList.remove('hidden');
    } else {
      badgeEl.innerHTML = '';
      badgeEl.classList.add('hidden');
    }
  }
  const iconEl = $('appShowcaseIcon');
  const fallbackEl = $('appShowcaseFallbackIcon');
  if (iconEl) {
    const customIcon = appDef?.iconImg;
    iconEl.classList.remove('hidden');
    iconEl.dataset.triedFallback = '';
    iconEl.src = customIcon || `/static/img/apps/${appId}.webp?v=fl4`;
    iconEl.onerror = () => {
      if (!customIcon && !iconEl.dataset.triedFallback) {
        iconEl.dataset.triedFallback = '1';
        iconEl.src = `/static/img/apps/${appId}.png?v=fl4`;
      } else {
        iconEl.classList.add('hidden');
        if (fallbackEl) {
          fallbackEl.innerHTML = uiIcon('phone', 'w-6 h-6 shrink-0');
          fallbackEl.classList.remove('hidden');
        }
      }
    };
  }
  if (fallbackEl) fallbackEl.classList.add('hidden');

  const footerEl = $('appShowcaseFooter');
  if (footerEl) {
    footerEl.innerHTML = `
      ${_activeShowcaseCtx.scheme ? `<button type="button" id="appShowcaseAutoBtn" class="flex-1 btn btn-primary text-xs py-2.5 rounded-xl font-bold flex items-center justify-center gap-1.5 active:scale-95 transition">${uiIcon('zap', 'w-3.5 h-3.5 shrink-0')} <span>${_appTr('اتصال خودکار', 'Auto Connect')}</span></button>` : ''}
      <button type="button" id="appShowcaseCopySubBtn" class="${_activeShowcaseCtx.scheme ? 'flex-1' : 'w-full'} btn btn-secondary t-accent text-xs py-2.5 rounded-xl border border-cyan-500/30 font-bold flex items-center justify-center gap-1.5 active:scale-95 transition">
        <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
        <span>${_appTr('کپی لینک اشتراک', 'Copy Sub Link')}</span>
      </button>`;
    $('appShowcaseAutoBtn')?.addEventListener('click', () => {
      if (_activeShowcaseCtx?.scheme) copyAndLaunch(_activeShowcaseCtx.scheme, _activeShowcaseCtx.name);
    });
    $('appShowcaseCopySubBtn')?.addEventListener('click', async () => {
      const subUrl = getSubUrl();
      if (!subUrl) return;
      await copyToClipboard(subUrl, _appTr('📋 لینک اشتراک با موفقیت کپی شد.', '📋 Subscription link copied.'));
      hapticFeedback('success');
    });
  }

  _renderAppShowcaseBody();
  openModal('appShowcaseModal');
  syncTelegramBackButton();
  hapticFeedback('selection');
}

function switchAppShowcaseTab(tabName) {
  if (!_activeShowcaseCtx || !['screenshots', 'guide', 'download'].includes(tabName)) return;
  _activeShowcaseCtx.activeTab = tabName;
  _renderAppShowcaseBody();
  hapticFeedback('selection');
}

function closeAppShowcaseModal() {
  closeModal('appShowcaseModal');
  syncTelegramBackButton();
}

window.openMediaLightbox = openMediaLightbox;
window.closeMediaLightbox = closeMediaLightbox;
window.openAppShowcaseModal = openAppShowcaseModal;
window.switchAppShowcaseTab = switchAppShowcaseTab;
window.closeAppShowcaseModal = closeAppShowcaseModal;

const EXTERNAL_TOOL_GROUPS = [
  {
    id: 'leak_identity',
    titleFa: 'بررسی جامع هویت و نشت',
    titleEn: 'Identity & Leak Checkers',
    accentCls: 'bg-emerald-500',
    items: [
      { id: 'whoer', icon: 'shield', domain: 'whoer.net', url: 'https://whoer.net/' },
      { id: 'whox', icon: 'globe', domain: 'whox.com', url: 'https://whox.com/' },
      { id: 'browserleaks', icon: 'lock-shield', domain: 'browserleaks.com', url: 'https://browserleaks.com/' },
      { id: 'ipdata', icon: 'database', domain: 'ipdata.co', url: 'https://ipdata.co/' },
      { id: 'ipok', icon: 'verified', domain: 'ipok.io', url: 'https://ipok.io/' },
    ],
  },
  {
    id: 'dns_speed',
    titleFa: 'تست تخصصی DNS و سرعت',
    titleEn: 'DNS & Speed Diagnostics',
    accentCls: 'bg-cyan-500',
    items: [
      { id: 'ipleak', icon: 'nodes', domain: 'ipleak.net', url: 'https://ipleak.net/' },
      { id: 'cf_help', icon: 'cloud', domain: '1.1.1.1/help', url: 'https://1.1.1.1/help' },
      { id: 'dnscheck', icon: 'globe', domain: 'dnscheck.tools', url: 'https://dnscheck.tools/' },
      { id: 'speedtest_net', icon: 'zap', domain: 'speedtest.net', url: 'https://www.speedtest.net/' },
      { id: 'fast_com', icon: 'zap', domain: 'fast.com', url: 'https://fast.com/' },
    ],
  },
];

function _readLastPrivacySnapshot() {
  try {
    const raw = localStorage.getItem('remna_last_privacy_check');
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : null;
  } catch (_) {
    return null;
  }
}

function _formatRelativeAge(tsMs) {
  if (!tsMs) return '';
  const diffSec = Math.max(0, Math.floor((Date.now() - Number(tsMs)) / 1000));
  if (diffSec < 60) return _appTr('لحظاتی پیش', 'Just now');
  if (diffSec < 3600) {
    const mins = Math.floor(diffSec / 60);
    return _appTr(`${mins} دقیقه پیش`, `${mins}m ago`);
  }
  if (diffSec < 86400) {
    const hrs = Math.floor(diffSec / 3600);
    return _appTr(`${hrs} ساعت پیش`, `${hrs}h ago`);
  }
  const days = Math.floor(diffSec / 86400);
  return _appTr(`${days} روز پیش`, `${days}d ago`);
}

function _renderConnectionToolsTab(listContainer) {
  if (!listContainer) return;
  const isEn = _appIsEn();
  const openUrl = (url) => {
    if (!url) return;
    try {
      if (window.Telegram?.WebApp?.openLink) {
        window.Telegram.WebApp.openLink(url);
      } else if (typeof window.openExternalUrl === 'function') {
        window.openExternalUrl(url);
      } else {
        window.open(url, '_blank', 'noopener,noreferrer');
      }
    } catch (_) {
      window.open(url, '_blank', 'noopener,noreferrer');
    }
    window.hapticFeedback?.('impact');
  };

  const snap = _readLastPrivacySnapshot();
  const snapFlag = (snap?.cc && typeof renderFlagHtml === 'function')
    ? renderFlagHtml(snap.cc, 'w-4 h-3 inline-block rounded-[2px] object-cover shrink-0')
    : '';
  const snapScoreTone = !snap ? 't-muted' : (snap.score >= 80 ? 't-success' : (snap.score >= 50 ? 't-warn' : 't-danger'));

  const summaryCardHtml = snap
    ? `
      <div role="button" tabindex="0" data-act="openPrivacyCheckModal" class="card-inset rounded-xl p-3 border border-card-border hover:border-cyan-500/45 transition cursor-pointer active:scale-[0.99]" dir="${isEn ? 'ltr' : 'rtl'}">
        <div class="flex items-center justify-between gap-2.5">
          <div class="flex items-center gap-2.5 min-w-0">
            <span class="w-9 h-9 rounded-xl s-accent-soft border border-cyan-500/30 flex items-center justify-center shrink-0">
              ${uiIcon('shield', 'w-4 h-4 shrink-0 t-accent')}
            </span>
            <div class="min-w-0">
              <b class="text-xs t-main font-bold block truncate">${escapeHtml(_appTr('آخرین بررسی شما', 'Last Security Check'))}</b>
              <span class="text-[10.5px] t-muted block mt-0.5">${escapeHtml(_formatRelativeAge(snap.ts))}</span>
            </div>
          </div>
          <div class="flex flex-col items-end gap-0.5 shrink-0">
            <div class="inline-flex items-center gap-1.5" dir="ltr">
              ${snapFlag}
              <b class="font-sans text-xs font-bold t-main">${escapeHtml(snap.ip || '--')}</b>
            </div>
            <span class="font-sans font-black text-xs ${snapScoreTone}" dir="ltr">${escapeHtml(String(snap.score ?? 0))}%</span>
          </div>
        </div>
      </div>
    `
    : `
      <div class="card-inset rounded-xl p-3 border border-card-border flex items-center justify-between gap-2.5" dir="${isEn ? 'ltr' : 'rtl'}">
        <div class="flex items-center gap-2 min-w-0">
          <span class="w-8 h-8 rounded-xl s-accent-soft border border-cyan-500/30 flex items-center justify-center shrink-0">
            ${uiIcon('shield', 'w-4 h-4 shrink-0 t-accent')}
          </span>
          <div class="min-w-0">
            <b class="text-xs t-main font-bold block truncate">${escapeHtml(_appTr('بررسی امنیت و نشت اتصال', 'Connection Security Check'))}</b>
            <span class="text-[10.5px] t-muted block truncate">${escapeHtml(_appTr('بررسی IP، DNS، WebRTC، پینگ و مسیریابی', 'Check real IP, DNS, WebRTC, ping & routing'))}</span>
          </div>
        </div>
        <button type="button" data-act="openPrivacyCheckModal" class="btn btn-primary px-3 py-1.5 rounded-lg text-[11px] font-bold shrink-0">
          ${escapeHtml(_appTr('شروع بررسی', 'Scan Now'))}
        </button>
      </div>
    `;

  const groupsHtml = EXTERNAL_TOOL_GROUPS.map((grp) => `
    <div class="space-y-2">
      <div class="flex items-center justify-between gap-2 px-1 pt-0.5" dir="${isEn ? 'ltr' : 'rtl'}">
        <div class="flex items-center gap-1.5">
          <span class="w-1.5 h-3.5 rounded-full ${grp.accentCls} shrink-0"></span>
          <b class="text-xs t-main font-bold">${escapeHtml(isEn ? grp.titleEn : grp.titleFa)}</b>
        </div>
        <span class="text-[10px] t-muted">${escapeHtml(_appTr('سایت‌های تخصصی', 'External Tools'))}</span>
      </div>
      <div class="space-y-1.5">
        ${grp.items.map((tool) => `
          <button type="button" dir="ltr" data-ext-tool-url="${escapeHtml(tool.url)}" class="w-full card-inset rounded-xl p-2.5 border border-card-border hover:border-cyan-500/45 transition text-left flex items-center justify-between gap-2.5 active:scale-[0.98]">
            <div class="flex items-center gap-2.5 min-w-0 flex-1">
              <span class="w-8 h-8 rounded-xl card-inset border border-card-border flex items-center justify-center shrink-0 t-accent">
                <img src="/static/img/icons/${tool.icon}.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" aria-hidden="true" />
              </span>
              <b class="text-xs t-main font-bold font-sans truncate">${escapeHtml(tool.domain)}</b>
            </div>
            <span class="w-7 h-7 rounded-lg card border border-card-border flex items-center justify-center shrink-0 t-accent" aria-hidden="true">
              <img src="/static/img/icons/link.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
            </span>
          </button>
        `).join('')}
      </div>
    </div>
  `).join('');

  const faqHtml = `
    <div class="card-inset rounded-xl border border-card-border overflow-hidden" dir="${isEn ? 'ltr' : 'rtl'}">
      <button type="button" data-tools-faq-toggle="1" class="w-full p-2.5 flex items-center justify-between gap-2 text-start hover:bg-slate-500/5 transition">
        <span class="flex items-center gap-1.5 text-[11.5px] font-bold t-main">
          ${uiIcon('lightbulb', 'w-4 h-4 shrink-0 text-amber-500')}
          <span>${escapeHtml(_appTr('راهنمای تفسیر سریع نتایج', 'Quick Result Guide'))}</span>
        </span>
        <img data-tools-faq-chev="1" src="/static/img/icons/chevron-down.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 t-muted transition-transform duration-200" width="14" height="14" alt="" />
      </button>
      <div data-tools-faq-body="1" class="hidden px-3 pb-3 pt-1.5 space-y-2 border-t border-card-border text-[11px] t-muted leading-relaxed">
        <p>${isEn
          ? '<b class="t-main">• Why .ir sites show local IP even with TUN:</b> Routing rules bypass <span dir="ltr">.ir</span> domains directly so local banking and Iranian websites stay accessible with VPN active.'
          : '• اگر با TUN روشن باز هم در سایت‌های <span dir="ltr" class="inline-block font-sans">.ir</span> یا ربات IP ایران دیده می‌شود به‌خاطر قوانین مسیریابی برای باز ماندن سایت‌ها و بانک‌های ایرانی با VPN روشن، دامنه‌های <span dir="ltr" class="inline-block font-sans">.ir</span> مستقیم عبور می‌کنند و نشانه نشت نیست.'}</p>
        <p><b class="t-main">• ${_appTr('چرا امتیاز Whoer مثلاً 65% یا 89% می‌شود؟', 'Why is score 65% or 89%?')}:</b> ${_appTr('در بیشتر مواقع صرفاً به‌خاطر اختلاف ساعت دستگاه با ساعت کشور سرور VPN است و هویت IP شما کاملاً امن است.', 'Usually caused only by device timezone differing from server timezone; IP tunnel remains secure.')}</p>
        <p><b class="t-main">• ${_appTr('دیدن کشور دیگر (مثل آلمان/کلادفلر) در تست DNS:', 'Different country (e.g. Cloudflare DE) in DNS test:')}:</b> ${_appTr('کاملاً عادی است؛ یعنی درخواست DNS از طریق گره‌های امن بین‌المللی سرور پاسخ داده شده و به اپراتور ایران نشت نکرده است.', 'Normal Anycast DNS routing via secure global resolvers; zero local ISP DNS leak.')}</p>
      </div>
    </div>
  `;

  listContainer.innerHTML = `
    <div class="space-y-3">
      ${summaryCardHtml}
      ${groupsHtml}
      ${faqHtml}
    </div>
  `;

  listContainer.querySelectorAll('[data-ext-tool-url]').forEach((btn) => {
    btn.addEventListener('click', () => openUrl(btn.getAttribute('data-ext-tool-url')));
  });
  const faqToggle = listContainer.querySelector('[data-tools-faq-toggle]');
  const faqBody = listContainer.querySelector('[data-tools-faq-body]');
  const faqChev = listContainer.querySelector('[data-tools-faq-chev]');
  faqToggle?.addEventListener('click', () => {
    faqBody?.classList.toggle('hidden');
    faqChev?.classList.toggle('rotate-180');
  });
}

function renderTutorialApps(osKey) {
  currentTutorialOS = osKey || 'ios';
  const listContainer = $('tutorialAppsList');
  if (!listContainer) return;

  _syncTutorialTabHighlight(currentTutorialOS);

  let overrides = {};
  if (window.lastUserData?.client_apps_override) {
    try {
      overrides = typeof window.lastUserData.client_apps_override === 'string'
        ? JSON.parse(window.lastUserData.client_apps_override)
        : window.lastUserData.client_apps_override;
    } catch (e) {}
  }

  // Dedicated Connection Tools & Leak Check Tab Rendering
  if (currentTutorialOS === 'tools') {
    _renderConnectionToolsTab(listContainer);
    return;
  }

  // Dedicated Telegram Proxies Tab Rendering
  if (currentTutorialOS === 'proxies') {
    const activeList = Array.isArray(window._latestTelegramProxies)
      ? window._latestTelegramProxies
      : (Array.isArray(window.lastUserData?.telegram_proxies) ? window.lastUserData.telegram_proxies.filter(p => p && p.url) : []);
    listContainer.innerHTML = _buildTelegramProxiesListHtml(activeList);
    _bindTelegramProxyListActions(listContainer);
    return;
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
            <div class="tutorial-app-card rounded-xl p-2.5 card-inset border border-card-border space-y-2 transition" dir="ltr">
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
                  <svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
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

    const IRAN_DNS_NAMES = ['electro', 'shecan', 'radar plus', 'begzar', 'shelter', 'xodns', 'tic dns', 'zonegate'];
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
        <div class="tutorial-app-card rounded-xl p-3 card-inset border border-card-border space-y-2.5 transition" dir="ltr">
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
    const dnsIrFlag = typeof renderFlagHtml === 'function' ? renderFlagHtml('IR', 'w-3.5 h-2.5 inline-block rounded-[2px] object-cover shrink-0') : '';
    const dnsFilterTabsHtml = `
      <div class="flex items-center gap-1.5 overflow-x-auto pb-1 no-scrollbar" dir="${isEn ? 'ltr' : 'rtl'}">
        <button type="button" data-act="setDnsCategory" data-arg="all" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap inline-flex items-center gap-1 ${_currentDnsCategory === 'all' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">${_appTr('همه', 'All')} (${totalCount})</button>
        <button type="button" data-act="setDnsCategory" data-arg="antisanction" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap inline-flex items-center gap-1 ${_currentDnsCategory === 'antisanction' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">${dnsIrFlag}<span>${_appTr('ضدتحریم', 'Anti-Sanction')}</span> (${iranCount})</button>
        <button type="button" data-act="setDnsCategory" data-arg="global" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap inline-flex items-center gap-1 ${_currentDnsCategory === 'global' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">${uiIcon('globe', 'w-3 h-3 shrink-0')}<span>${_appTr('بین‌المللی', 'Global')}</span> (${globalCount})</button>
        <button type="button" data-act="setDnsCategory" data-arg="family" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap inline-flex items-center gap-1 ${_currentDnsCategory === 'family' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">${uiIcon('users', 'w-3 h-3 shrink-0')}<span>${_appTr('خانواده', 'Family')}</span> (${familyCount})</button>
        <button type="button" data-act="setDnsCategory" data-arg="secure" class="px-2.5 py-1 rounded-xl text-[11px] font-bold transition active:scale-95 whitespace-nowrap inline-flex items-center gap-1 ${_currentDnsCategory === 'secure' ? 'bg-cyan-600 text-white shadow-xs' : 'card-inset t-muted hover:t-main border border-card-border'}">${uiIcon('lock-shield', 'w-3 h-3 shrink-0')}<span>DoH / DoT</span> (${secureCount})</button>
      </div>
    `;

    const dnsToolsHtml = DEFAULT_DNS_CHANGER_TOOLS.map(tool => {
      const toolCfg = overrides?.dns_tools?.[tool.id];
      const toolUrl = toolCfg?.download_url?.trim() || tool.url;
      const toolVer = toolCfg?.version?.trim() || tool.version;
      const toolPlat = isEn ? (tool.platformEn || tool.platform) : tool.platform;
      const toolDesc = isEn ? (tool.descEn || tool.desc) : tool.desc;
      return `
      <div class="tutorial-app-card rounded-xl p-2.5 card-inset border border-card-border space-y-2 transition" dir="ltr">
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
            <svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
          </button>
        </div>
        <p class="text-[11px] t-muted leading-relaxed ${isEn ? 'text-left' : 'text-right'} font-medium" dir="${isEn ? 'ltr' : 'rtl'}">${escapeHtml(toolDesc)}</p>
      </div>
    `;
    }).join('');

    const promoDns = window.getPromoDnsConfig?.();
    const promoDnsCardHtml = promoDns ? `
      <div class="rounded-xl p-3 border border-indigo-500/40 bg-indigo-500/10 flex items-center justify-between gap-2.5" dir="${isEn ? 'ltr' : 'rtl'}">
        <div class="flex items-start gap-2.5 min-w-0 flex-1">
          <div class="w-9 h-9 rounded-xl bg-indigo-500/20 border border-indigo-500/35 flex items-center justify-center shrink-0">
            ${uiIcon('gamepad', 'w-5 h-5 shrink-0')}
          </div>
          <div class="min-w-0 flex-1 space-y-0.5 text-start">
            <b class="text-xs t-main font-bold block truncate">${escapeHtml(promoDns.title)}</b>
            <span class="text-[10.5px] t-muted block leading-snug line-clamp-2">${escapeHtml(promoDns.desc)}</span>
          </div>
        </div>
        <button type="button" data-act="openPromoDnsBot" class="btn btn-primary shrink-0 px-3 py-1.5 rounded-xl text-[11px] font-bold whitespace-nowrap">${_appTr('مشاهده', 'Open')}</button>
      </div>
    ` : '';

    listContainer.innerHTML = `
      <div class="space-y-2.5">
        ${promoDnsCardHtml}
        <div class="flex items-center justify-between px-1 pt-1">
          <div class="flex items-center gap-1.5">
            <span class="w-1.5 h-3.5 rounded-full bg-cyan-500 shrink-0"></span>
            <b class="text-xs t-main font-bold">${_appTr('آدرس سرورهای DNS', 'DNS Server Addresses')}</b>
          </div>
        </div>
        ${dnsFilterTabsHtml}
        <div class="space-y-2">
          ${dnsCardsHtml || `<div class="card-inset p-4 rounded-xl text-center text-xs t-muted">${_appTr('هیچ سرور DNS در این دسته‌بندی یافت نشد.', 'No DNS servers found in this category.')}</div>`}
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

    if (!appCfg && (app.defaultDownloadUrl || app.defaultPortableUrl || app.defaultExtraUrl)) {
      appCfg = {
        enabled: true,
        download_url: app.defaultDownloadUrl || '',
        download_portable_url: app.defaultPortableUrl || '',
        download_extra_url: app.defaultExtraUrl || '',
        tutorial_url: '',
        version: app.version,
      };
    }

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
          incy: 'https://play.google.com/store/apps/details?id=llc.itdev.incy',
          anywhere: 'https://apps.apple.com/us/app/anywhere-proxy/id6758235178'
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
        <div class="w-12 h-12 rounded-xl card-inset mx-auto flex items-center justify-center t-accent">
          ${uiIcon('phone', 'w-6 h-6')}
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
        ${uiIcon('tutorial', 'w-3.5 h-3.5 shrink-0')} <span>${_appTr('آموزش', 'Guide')}</span>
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
            ${uiIcon('zap', 'w-3.5 h-3.5 shrink-0')} <span>${_appTr('اتصال خودکار', 'Auto Connect')}</span>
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
              ${uiIcon('zap', 'w-3.5 h-3.5 shrink-0')} <span>${_appTr('اتصال خودکار', 'Auto Connect')}</span>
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

    const appMediaEntry = _getAppMediaEntry(app.id);
    const hasAppMedia = appMediaEntry.screenshots.length > 0 || appMediaEntry.guide_steps.length > 0;
    return `
      <div class="tutorial-app-card rounded-xl p-2.5 ${cardBorder} space-y-1.5 transition">
        <div class="flex items-center justify-between gap-2" dir="ltr">
          <!-- Left side: App Icon (clickable showcase trigger) + Name -->
          <div class="flex items-center gap-2.5 min-w-0">
            <button type="button" class="btn-app-showcase relative w-10 h-10 rounded-xl shrink-0 cursor-pointer bg-transparent border-0 p-0 transition active:scale-95 ${hasAppMedia ? 'app-icon-has-media' : 'hover:opacity-90'}" data-id="${escapeHtml(app.id)}" data-os="${escapeHtml(currentTutorialOS)}" title="${_appTr('مشاهده محیط برنامه و آموزش', 'App preview & guide')}" aria-label="${escapeHtml(app.name)}">
              <span class="w-full h-full rounded-xl flex items-center justify-center shadow-sm overflow-hidden">
                <img src="${escapeHtml(app.iconImg || `/static/img/apps/${app.id}.webp?v=fl4`)}" alt="${escapeHtml(app.name)}" class="${app.iconImg?.includes('/static/img/icons/') ? 'ui-icon-img w-6 h-6 shrink-0 t-accent' : 'w-full h-full object-cover rounded-2xl'}" data-img-fallback="src" data-fallback-src="${escapeHtml(app.iconImg || `/static/img/apps/${app.id}.png?v=fl4`)}" data-fallback-next="flex" />
                <span class="items-center justify-center hidden t-accent">${uiIcon('phone', 'w-5 h-5')}</span>
              </span>
              ${hasAppMedia ? `<span class="app-media-badge inline-flex items-center justify-center" aria-hidden="true">${uiIcon('photo', 'w-2.5 h-2.5 shrink-0')}</span>` : ''}
            </button>
            <div class="min-w-0 flex-1 text-left">
              <div class="flex items-center gap-1.5 min-w-0 flex-wrap">
                <b class="text-xs t-main font-bold truncate">${escapeHtml(app.name)}</b>
                ${app.version ? `<span class="text-[11px] t-muted font-sans font-medium flex-shrink-0">v${toEnglishDigits(app.version)}</span>` : ''}
              </div>
              ${app.badges && app.badges.length > 0 ? `
                <div class="flex items-center gap-1 flex-wrap mt-0.5">
                  ${app.badges.map(b => {
                    const hasTv = /📺|\btv\b/i.test(String(b));
                    const cleanBadge = String(b || '').replace(/[\u{1F300}-\u{1FAFF}]/gu, '').trim();
                    return `<span class="text-[9px] px-1.5 py-0.5 rounded-md s-accent-soft border border-cyan-500/30 text-cyan-700 dark:text-cyan-300 font-medium inline-flex items-center gap-1">${hasTv ? uiIcon('tv', 'w-2.5 h-2.5 shrink-0') : ''}${escapeHtml(cleanBadge || b)}</span>`;
                  }).join('')}
                </div>
              ` : ''}
            </div>
          </div>
          <!-- Right side: Recommended/Alternative/Third badge + Tutorial button -->
          <div class="flex items-center gap-1.5 flex-shrink-0">
            ${app.isRecommended ? `<span class="medal-pulse-gold inline-flex items-center justify-center leading-none bg-transparent border-0 shadow-none flex-shrink-0" title="${_appTr('پیشنهادی', 'Recommended')}">${uiIcon('medal_gold', 'w-6 h-6 shrink-0')}</span>` : ''}
            ${app.isAlternative ? `<span class="medal-pulse-silver inline-flex items-center justify-center leading-none bg-transparent border-0 shadow-none flex-shrink-0" title="${_appTr('جایگزین', 'Alternative')}">${uiIcon('medal_silver', 'w-6 h-6 shrink-0')}</span>` : ''}
            ${app.isThird ? `<span class="medal-pulse-bronze inline-flex items-center justify-center leading-none bg-transparent border-0 shadow-none flex-shrink-0" title="${_appTr('رتبه سوم', '3rd Choice')}">${uiIcon('medal_bronze', 'w-6 h-6 shrink-0')}</span>` : ''}
            ${tutorialBtnHtml}
          </div>
        </div>
        ${actionButtonsHtml}
      </div>
    `;
  }).join('');

  const matchingVisualTuts = _getVisualTutorialsList().filter(t => t.os === 'all' || t.os === currentTutorialOS);
  const relatedTutsHtml = _renderVisualTutorialAccordionsHtml(matchingVisualTuts, true);
  listContainer.innerHTML = appsHtml + relatedTutsHtml;
  _bindVisualTutorialAccordions(listContainer);

  listContainer.querySelectorAll('.btn-app-showcase').forEach(btn => {
    btn.addEventListener('click', () => {
      openAppShowcaseModal(btn.getAttribute('data-os'), btn.getAttribute('data-id'));
    });
  });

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
          showToast(_appTr('شماره تماس با موفقیت ثبت شد. در حال به‌روزرسانی...', 'Phone number verified. Refreshing...'));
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
function _buildTelegramProxiesListHtml(proxies) {
  const activeList = Array.isArray(proxies) ? proxies.filter(p => p && p.url) : [];
  const dirAttr = _appIsEn() ? 'ltr' : 'rtl';
  if (!activeList.length) {
    return `
      <div class="py-8 px-4 text-center space-y-2.5" dir="${dirAttr}">
        <div class="w-12 h-12 rounded-xl card-inset mx-auto flex items-center justify-center t-accent">
          ${uiIcon('globe', 'w-6 h-6')}
        </div>
        <b class="text-xs t-main block">${_appTr('پروکسی فعالی ثبت نشده است', 'No active Telegram proxies')}</b>
        <p class="text-[11px] t-muted max-w-[260px] mx-auto leading-relaxed">
          ${_appTr('در حال حاضر پروکسی تلگرامی توسط مدیریت تعریف نشده است.', 'No active Telegram proxy is configured at this time.')}
        </p>
      </div>
    `;
  }
  const rowsHtml = activeList.map((p, idx) => {
    const title = escapeHtml(String(p.title || `${_appTr('پروکسی', 'Proxy')} ${idx + 1}`));
    const meta = escapeHtml(p.server && p.port ? `${p.server}:${p.port}` : String(p.url || ''));
    const safeUrl = escapeHtml(String(p.url || ''));
    return `
      <div class="card-inset rounded-xl p-2.5 border border-card-border flex items-center justify-between gap-2" dir="${dirAttr}">
        <div class="min-w-0 flex-1">
          <div class="text-xs font-bold t-main truncate">${title}</div>
          <div dir="ltr" class="text-[10.5px] t-muted font-sans num-bidi truncate mt-0.5">${meta}</div>
        </div>
        <div class="flex items-center gap-1.5 shrink-0">
          <button type="button" data-tg-proxy-copy="${safeUrl}" class="sub-action-btn px-2.5 py-1.5 rounded-xl text-[11px] font-bold flex items-center gap-1 active:scale-95" title="${_appTr('کپی لینک پروکسی', 'Copy proxy link')}">
            ${typeof window.uiIcon === 'function' ? window.uiIcon('copy', 'w-3.5 h-3.5 shrink-0') : ''}
            <span>${_appTr('کپی', 'Copy')}</span>
          </button>
          <button type="button" data-tg-proxy-connect="${safeUrl}" class="btn btn-primary px-2.5 py-1.5 rounded-xl text-[11px] font-bold flex items-center gap-1 active:scale-95">
            <svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>
            <span>${_appTr('اتصال', 'Connect')}</span>
          </button>
        </div>
      </div>
    `;
  }).join('');
  return rowsHtml;
}

function _bindTelegramProxyListActions(listEl) {
  if (!listEl || listEl._tgProxyBound) return;
  listEl._tgProxyBound = true;
  listEl.addEventListener('click', (e) => {
    const copyBtn = e.target.closest('[data-tg-proxy-copy]');
    if (copyBtn) {
      const url = copyBtn.getAttribute('data-tg-proxy-copy');
      if (url && typeof copyText === 'function') {
        copyText(url, _appTr('✅ لینک پروکسی کپی شد.', '✅ Proxy link copied.'));
      } else if (url && navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(url).then(() => {
          showToast(_appTr('لینک پروکسی کپی شد.', 'Proxy link copied.'), 'success');
        }).catch(() => {});
      }
      return;
    }
    const connBtn = e.target.closest('[data-tg-proxy-connect]');
    if (connBtn) {
      const url = connBtn.getAttribute('data-tg-proxy-connect');
      if (!url) return;
      window.hapticFeedback?.('selection');
      if (typeof tg?.openTelegramLink === 'function' && url.startsWith('https://t.me/')) {
        tg.openTelegramLink(url);
      } else {
        window.open(url, '_blank', 'noopener,noreferrer');
      }
    }
  });
}

function renderUserTelegramProxies(proxies) {
  const activeList = Array.isArray(proxies) ? proxies.filter(p => p && p.url) : [];
  window._latestTelegramProxies = activeList;

  const tabBtn = $('tutorialProxiesTabBtn');
  if (tabBtn) tabBtn.classList.toggle('hidden', !activeList.length);
  if (currentTutorialOS === 'proxies') {
    const listContainer = $('tutorialAppsList');
    if (listContainer) {
      listContainer.innerHTML = _buildTelegramProxiesListHtml(activeList);
      _bindTelegramProxyListActions(listContainer);
    }
  }
}

window.renderDashboardBirthdayCountdown = renderDashboardBirthdayCountdown;


function _bindTutorialModalInner() {
  const modal = $('tutorialModal');
  if (!modal || modal.dataset.tutBound === '1') return;
  modal.dataset.tutBound = '1';

  document.querySelectorAll('.tutorial-os-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      const os = tab.getAttribute('data-os');
      if (os) {
        if (os === 'guides') {
          renderVisualGuidesTab();
        } else {
          renderTutorialApps(os);
        }
        hapticFeedback('selection');
      }
    });
  });

  $('closeTutorialModalBtn')?.addEventListener('click', () => {
    closeModal('tutorialModal');
    syncTelegramBackButton();
  });

  modal.addEventListener('click', (e) => {
    if (e.target === modal) {
      closeModal('tutorialModal');
      syncTelegramBackButton();
    }
  });
}

async function openTutorialModal() {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }
  _bindTutorialModalInner();
  const modal = $('tutorialModal');
  if (!modal) return;

  renderUserTelegramProxies(window._latestTelegramProxies || window.lastUserData?.telegram_proxies || []);
  renderTutorialApps(detectUserOS());
  markTutorialAppsSeen();
  openModal('tutorialModal');
  syncTelegramBackButton();
  hapticFeedback('selection');
}

function setupTutorialModal() {
  $('openTutorialModalBtn')?.addEventListener('click', openTutorialModal);
  window.openTutorialModal = openTutorialModal;
  _bindTutorialModalInner();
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
  window._resetUserThemeToDefault = () => {
    try { localStorage.removeItem('remna_user_theme'); } catch (_) {}
    isDark = getInitialUserTheme();
    applyTheme();
  };

  try {
    window.Telegram?.WebApp?.onEvent('themeChanged', () => {
      if (!localStorage.getItem('remna_user_theme')) {
        isDark = window.Telegram.WebApp.colorScheme === 'dark';
        applyTheme();
  window._resetUserThemeToDefault = () => {
    try { localStorage.removeItem('remna_user_theme'); } catch (_) {}
    isDark = getInitialUserTheme();
    applyTheme();
  };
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
  window._resetUserThemeToDefault = () => {
    try { localStorage.removeItem('remna_user_theme'); } catch (_) {}
    isDark = getInitialUserTheme();
    applyTheme();
  };
        themeIcon.style.transform = 'scale(1) rotate(0deg)';
      });
    } else {
      applyTheme();
  window._resetUserThemeToDefault = () => {
    try { localStorage.removeItem('remna_user_theme'); } catch (_) {}
    isDark = getInitialUserTheme();
    applyTheme();
  };
    }

    if (window.hapticFeedback) window.hapticFeedback('impact');
    if (typeof window.playSubtleSound === 'function') window.playSubtleSound('light');
    window.reportPersonalizationQuestAction?.();
  });
}

// 10. Support Chat Center (Lazy via app_account_tools.js)
function setupSupportChat() {
  $('openSupportBtn')?.addEventListener('click', async () => {
    if (typeof window.ensureFeatureScript === 'function') {
      await window.ensureFeatureScript('app_account_tools');
    }
    window.openSupportChatTool?.();
  });
}

// 11. Telegram WebApp SDK Lifecycle & BackButton
const tg = window.Telegram?.WebApp;

// Single source of truth for modal ids used by the Telegram BackButton sync
const APP_MODAL_IDS = [
  'revokeModal', 'switchAccountModal', 'activeSessionsModal',
  'topupModal', 'walletCurrencyModal', 'luckyWheelModal', 'storyCardModal',
  'supportChatModal', 'purchaseSuccessModal',
  'qrModal', 'checkoutConfirmModal', 'configsModal', 'tutorialModal', 'appShowcaseModal', 'mediaLightboxModal',
  'shopGuidanceModal', 'speedTestModal', 'privacyCheckModal', 'wheelResultModal',
  'speedResultsModal', 'birthdayModal', 'alertThresholdModal',
  'expiryCountdownModal', 'birthdayCountdownModal', 'membershipModal', 'giftModal',
  'giftServiceSelectModal', 'invoiceModal', 'loyaltyModal', 'killAllSessionsModal', 'killSingleDeviceModal',
  'walletTransferModal', 'weeklyQuestsModal', 'sharedPayLinkModal',
  'profileAvatarModal', 'headerAccountModal',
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
window.syncTelegramBackButton = syncTelegramBackButton;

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
        if (tg.setHeaderColor) tg.setHeaderColor(curLight ? '#f1f5f9' : '#111a2e');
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
          if (qrToggle && !qrToggle.querySelector('img')) {
            qrToggle.innerHTML = typeof window.uiIcon === 'function' ? window.uiIcon('qr', 'w-4 h-4 shrink-0') : '';
          }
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

function _getMeteredActiveAccounts() {
  const accounts = Array.isArray(window.lastUserData?.accounts) ? window.lastUserData.accounts : [];
  return accounts.filter((acc) => {
    const status = String(acc?.status || '').toUpperCase();
    const limitGb = Number(acc?.limit_gb || 0);
    return status !== 'DELETED' && limitGb > 0;
  });
}

window.syncTrafficTransferOptions = function () {
  const entryWrap = $('trafficTransferEntryWrap');
  const fromSel = $('trafficTransferFromSelect');
  const toSel = $('trafficTransferToSelect');
  if (!entryWrap || !fromSel || !toSel) return;

  const metered = _getMeteredActiveAccounts();
  if (metered.length < 2) {
    entryWrap.classList.add('hidden');
    $('switchAccTransferTrafficBox')?.classList.add('hidden');
    return;
  }
  entryWrap.classList.remove('hidden');

  const isEn = _appIsEn();
  const prevFrom = fromSel.value;
  const prevTo = toSel.value;

  const buildOpt = (acc) => {
    const id = String(acc.account_id || acc.id || '');
    const remGb = Math.max(0, Number(acc.limit_gb || 0) - Number(acc.used_gb || 0));
    const remTxt = `${fmtTraffic(remGb, { html: false })} ${isEn ? 'left' : 'باقی‌مانده'}`;
    return `<option value="${escapeHtml(id)}">${escapeHtml(acc.username || `#${id}`)} (${remTxt})</option>`;
  };
  fromSel.innerHTML = metered.map(buildOpt).join('');
  toSel.innerHTML = metered.map(buildOpt).join('');

  if (prevFrom && metered.some((a) => String(a.account_id || a.id) === prevFrom)) {
    fromSel.value = prevFrom;
  } else {
    const sorted = [...metered].sort((a, b) => (Number(b.limit_gb || 0) - Number(b.used_gb || 0)) - (Number(a.limit_gb || 0) - Number(a.used_gb || 0)));
    fromSel.value = String(sorted[0].account_id || sorted[0].id);
  }
  if (prevTo && prevTo !== fromSel.value && metered.some((a) => String(a.account_id || a.id) === prevTo)) {
    toSel.value = prevTo;
  } else {
    const alt = metered.find((a) => String(a.account_id || a.id) !== fromSel.value) || metered[1];
    toSel.value = String(alt.account_id || alt.id);
  }

  fromSel.onchange = () => {
    if (toSel.value === fromSel.value) {
      const alt = metered.find((a) => String(a.account_id || a.id) !== fromSel.value);
      if (alt) toSel.value = String(alt.account_id || alt.id);
    }
  };
};

window.toggleTrafficTransferBox = function () {
  window.syncTrafficTransferOptions();
  const box = $('switchAccTransferTrafficBox');
  const chev = $('trafficTransferToggleChevron');
  if (!box) return;
  const willShow = box.classList.contains('hidden');
  box.classList.toggle('hidden', !willShow);
  if (chev) chev.innerText = willShow ? '▴' : '▾';
  if (typeof hapticFeedback === 'function') hapticFeedback('selection');
};

window.setTrafficTransferPresetGb = function (gbVal) {
  const inp = $('trafficTransferGbInput');
  if (!inp) return;
  inp.value = String(Math.max(1, Math.min(500, Number(gbVal || 1))));
  if (typeof hapticFeedback === 'function') hapticFeedback('selection');
};

let _trafficTransferInFlight = false;
window.submitTrafficTransfer = async function () {
  if (_trafficTransferInFlight) return;
  const fromId = Number($('trafficTransferFromSelect')?.value || 0);
  const toId = Number($('trafficTransferToSelect')?.value || 0);
  const gbVal = parseInt($('trafficTransferGbInput')?.value || '0', 10) || 0;
  if (!fromId || !toId || fromId === toId) {
    showToast(_appTr('سرویس مبدا و مقصد باید متفاوت باشند.', 'Source and destination accounts must differ.'), 'warning');
    return;
  }
  if (gbVal < 1 || gbVal > 500) {
    showToast(_appTr('حجم انتقال باید بین 1 تا 500 GB باشد.', 'Transfer amount must be 1-500 GB.'), 'warning');
    return;
  }
  const btn = $('trafficTransferSubmitBtn');
  _trafficTransferInFlight = true;
  if (btn) btn.disabled = true;
  try {
    const res = await window.api.transferTraffic({
      from_account_id: fromId,
      to_account_id: toId,
      transfer_gb: gbVal,
    });
    if (res?.ok && res?.data?.ok !== false) {
      if (typeof hapticFeedback === 'function') hapticFeedback('success');
      showToast(res.data?.message || _appTr('انتقال حجم انجام شد.', 'Traffic transferred.'), 'success', 4500);
      closeModal('switchAccountModal');
      if (typeof syncUserDataWithApi === 'function') {
        await syncUserDataWithApi(window.currentAccountId || toId, { refresh: true });
      }
    } else {
      if (typeof hapticFeedback === 'function') hapticFeedback('error');
      showToast(res?.data?.message || _appTr('انتقال حجم انجام نشد.', 'Traffic transfer failed.'), 'warning', 4500);
    }
  } catch (_) {
    showToast(_appTr('خطا در ارتباط با سرور.', 'Server connection error.'), 'error');
  } finally {
    _trafficTransferInFlight = false;
    if (btn) btn.disabled = false;
  }
};

window.renderSquadMaintenanceBanner = function (notice) {
  const banner = $('squadMaintenanceBanner');
  if (!banner) return;
  if (!notice || !notice.enabled || !notice.message) {
    banner.classList.add('hidden');
    banner.hidden = true;
    return;
  }
  const sig = `${notice.message}|${(notice.squad_uuids || []).join(',')}`;
  if (sessionStorage.getItem('dismissed_squad_maint') === sig) {
    banner.classList.add('hidden');
    banner.hidden = true;
    return;
  }
  banner.dataset.noticeSig = sig;
  const badgeEl = $('squadMaintenanceSquadsBadge');
  const msgEl = $('squadMaintenanceMessage');
  const titleEl = $('squadMaintenanceTitle');
  if (titleEl) {
    titleEl.innerText = _appTr('اطلاعیه وضعیت سرورها', 'Server Maintenance Notice');
  }
  if (badgeEl) {
    badgeEl.textContent = '';
    badgeEl.classList.add('hidden');
  }
  if (msgEl) msgEl.innerText = String(notice.message || '');
  banner.hidden = false;
  banner.classList.remove('hidden');
};

window.dismissSquadMaintenanceBanner = function () {
  const banner = $('squadMaintenanceBanner');
  if (!banner) return;
  const sig = banner.dataset.noticeSig || '';
  if (sig) sessionStorage.setItem('dismissed_squad_maint', sig);
  banner.classList.add('hidden');
  banner.hidden = true;
};

function _bindSwitchAccountModalInner() {
  const modal = $('switchAccountModal');
  if (!modal || modal.dataset.switchAccBound === '1') return;
  modal.dataset.switchAccBound = '1';
  $('closeSwitchAccountBtn')?.addEventListener('click', () => {
    closeModal('switchAccountModal');
  });
  window.syncTrafficTransferOptions?.();
}

// 12. Multi-Account Switcher (unified via headerAccountModal; switchAccountModal kept for traffic transfer)
function setupAccountSwitcher() {
  _bindSwitchAccountModalInner();
}

function _applySegmentedPillState(activeBtn, inactiveBtn) {
  const activeCls = 'px-2.5 py-1 text-[11px] rounded-md font-bold transition tab-pill-active whitespace-nowrap';
  const inactiveCls = 'px-2.5 py-1 text-[11px] rounded-md font-medium transition t-muted hover:t-main whitespace-nowrap';
  if (activeBtn) {
    activeBtn.className = activeCls;
    activeBtn.setAttribute('aria-pressed', 'true');
  }
  if (inactiveBtn) {
    inactiveBtn.className = inactiveCls;
    inactiveBtn.setAttribute('aria-pressed', 'false');
  }
}

function getUserFont() {
  try {
    return localStorage.getItem('remna_user_font') === 'vazirmatn' ? 'vazirmatn' : 'dastkhat';
  } catch (_) {
    return 'dastkhat';
  }
}

function getAppFontFamily() {
  return getUserFont() === 'dastkhat'
    ? "'Dastkhat', 'Vazirmatn', sans-serif"
    : 'Vazirmatn';
}

function getUserChartFlagMode() {
  try {
    return localStorage.getItem('remna_chart_flags') === 'simple' ? 'simple' : 'flags';
  } catch (_) {
    return 'flags';
  }
}

function isChartBarFlagsEnabled() {
  return getUserChartFlagMode() !== 'simple';
}

const _CHART_COLOR_GROUPS = [
  { group: 'bar', storageKey: 'remna_chart_bar_color', defaultKey: 'ocean', subId: 'userChartBarColorSubtext', labelFa: 'رنگ ستون نمودارها', labelEn: 'Chart bar color' },
  { group: 'top1', storageKey: 'remna_chart_top1_color', defaultKey: 'amber', subId: 'userChartTop1ColorSubtext', labelFa: 'رنگ ستون نفر اول', labelEn: 'Top #1 bar color' },
  { group: 'me', storageKey: 'remna_chart_me_color', defaultKey: 'emerald', subId: 'userChartMeColorSubtext', labelFa: 'رنگ ستون شما', labelEn: 'Your bar color' },
];

function getUserChartBarFlagFillMode() {
  return _readPrefLS('remna_chart_bar_flag_fill', ['off', 'color'], 'off');
}

const _ACCENT_META = {
  blue: { fa: 'آبی اقیانوسی', en: 'Ocean Blue' },
  emerald: { fa: 'سبز زمردی', en: 'Emerald' },
  purple: { fa: 'بنفش کهکشانی', en: 'Purple' },
  amber: { fa: 'کهربایی طلایی', en: 'Amber' },
  rose: { fa: 'یاقوتی رز', en: 'Rose' },
};

function _applyMultiPillState(entries, activeKey) {
  const activeCls = 'px-2 py-1 text-[10.5px] rounded-md font-bold transition tab-pill-active whitespace-nowrap';
  const inactiveCls = 'px-2 py-1 text-[10.5px] rounded-md font-medium transition t-muted hover:t-main whitespace-nowrap';
  entries.forEach(([key, btn]) => {
    if (!btn) return;
    const isAct = key === activeKey;
    btn.className = isAct ? activeCls : inactiveCls;
    btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
  });
}

function _readPrefLS(lsKey, validSet, fallback) {
  try {
    const raw = String(localStorage.getItem(lsKey) || '').trim().toLowerCase();
    if (validSet.includes(raw)) return raw;
  } catch (_) {}
  return fallback;
}

function _applyAccentColorToRoot(accentKey) {
  const root = document.documentElement;
  if (!root) return;
  if (['emerald', 'purple', 'amber', 'rose'].includes(accentKey)) {
    if (typeof root.setAttribute === 'function') root.setAttribute('data-accent', accentKey);
  } else if (typeof root.removeAttribute === 'function') {
    root.removeAttribute('data-accent');
  }
}

function _getDefaultSurfaceStyle() {
  const tgPlat = String(window.Telegram?.WebApp?.platform || '').toLowerCase();
  if (tgPlat === 'ios') return 'glass';
  if (typeof window.__remnaIsIosClient === 'function' && window.__remnaIsIosClient()) return 'glass';
  return 'classic';
}

function _applySurfaceStyleToRoot(surfaceKey) {
  const root = document.documentElement;
  if (!root) return;
  if (surfaceKey === 'glass') {
    if (typeof root.setAttribute === 'function') root.setAttribute('data-surface', 'glass');
  } else if (typeof root.removeAttribute === 'function') {
    root.removeAttribute('data-surface');
  }
  window.applyIconPackToRoot?.(document);
}

function _applyGlassOpacityToRoot(level) {
  const root = document.documentElement;
  if (!root) return;
  if (level === 'balanced' || level === 'frosted') {
    if (typeof root.setAttribute === 'function') root.setAttribute('data-glass-level', level);
  } else if (typeof root.removeAttribute === 'function') {
    root.removeAttribute('data-glass-level');
  }
}

const _VALID_PROFILE_TABS = ['account', 'appearance', 'alerts', 'security'];
const _PROFILE_BOX_TO_TAB = {
  userBoxIdentity: 'account',
  userBoxReseller: 'account',
  userBoxLoyalty: 'account',
  userBoxReferral: 'account',
  userBoxWalletSettings: 'appearance',
  'appSubpane-display': 'appearance',
  'appSubpane-wallet': 'appearance',
  'appSubpane-charts': 'appearance',
  userBoxReports: 'alerts',
  userBoxWarnings: 'alerts',
  userBoxSecurity: 'security',
  userBoxIdentityPrefs: 'security',
};
let _activeProfileTabKey = 'account';

function _applyProfileLayoutToDom(mode) {
  const norm = mode === 'classic' ? 'classic' : 'tabs';
  const pane = $('tab-profile');
  if (pane && typeof pane.setAttribute === 'function') {
    pane.setAttribute('data-profile-layout', norm);
    if (!pane.getAttribute('data-profile-tab')) {
      pane.setAttribute('data-profile-tab', _activeProfileTabKey);
    }
  }
  _applyMultiPillState([
    ['tabs', $('profileLayoutTabsBtn')],
    ['classic', $('profileLayoutClassicBtn')],
  ], norm);
  if (norm === 'tabs') {
    _applyProfileTabToDom(_activeProfileTabKey);
  }
}

function _applyProfileTabToDom(tabKey) {
  const norm = _VALID_PROFILE_TABS.includes(tabKey) ? tabKey : 'account';
  _activeProfileTabKey = norm;
  const pane = $('tab-profile');
  if (pane && typeof pane.setAttribute === 'function') {
    pane.setAttribute('data-profile-tab', norm);
  }
  const baseCls = 'min-w-0 py-1.5 px-1.5 rounded-lg transition text-center flex items-center justify-center gap-1.5 whitespace-nowrap text-[11px]';
  _VALID_PROFILE_TABS.forEach((k) => {
    const btn = $(`profileTabBtn-${k}`);
    if (!btn) return;
    const isAct = k === norm;
    btn.className = `${baseCls} ${isAct ? 'font-bold tab-pill-active' : 'font-medium t-muted hover:t-main'}`;
    if (typeof btn.setAttribute === 'function') {
      btn.setAttribute('aria-selected', isAct ? 'true' : 'false');
    }
  });
}

function _persistUserPref(key, val) {
  if (window.lastUserData?.settings) {
    window.lastUserData.settings[key] = val;
  }
  if (window.api?.saveSetting) {
    Promise.resolve(window.api.saveSetting(key, val)).catch(() => {});
  }
}

function _syncUserPersonalizationFromServer(settings) {
  if (!settings || typeof settings !== 'object') return;
  const syncMap = [
    ['accent_color', 'remna_user_accent', ['blue', 'emerald', 'purple', 'amber', 'rose']],
    ['glass_opacity', 'remna_user_glass_opacity', ['clear', 'balanced', 'frosted']],
    ['profile_layout', 'remna_user_profile_layout', ['tabs', 'classic']],
    ['gauge_mode', 'user_gauge_mode', ['remaining', 'used']],
    ['gauge_style', 'user_gauge_style', ['standard', 'segmented', 'minimal']],
    ['unit_format', 'user_unit_format', ['auto', 'gb_only']],
    ['date_format', 'user_date_format', ['days_first', 'date_first']],
    ['haptic_profile', 'user_haptic_profile', ['all', 'important', 'off']],
    ['leaderboard_alias_mode', 'user_lb_alias_mode', ['telegram', 'alias', 'anonymous']],
  ];
  syncMap.forEach(([srvKey, lsKey, valid]) => {
    let v = String(settings[srvKey] || '').trim().toLowerCase();
    if (srvKey === 'gauge_style' && v === 'neon') v = 'segmented';
    if (valid.includes(v)) {
      try { localStorage.setItem(lsKey, v); } catch (_) {}
    }
  });
  const srvSurface = String(settings.surface_style || '').trim().toLowerCase();
  if (['classic', 'glass'].includes(srvSurface) && (settings.surface_style_manual === true || srvSurface === 'glass')) {
    try {
      localStorage.setItem('remna_user_surface', srvSurface);
      localStorage.setItem('remna_user_surface_manual', '1');
    } catch (_) {}
  } else if (settings.surface_style_manual === false) {
    try {
      localStorage.removeItem('remna_user_surface');
      localStorage.removeItem('remna_user_surface_manual');
    } catch (_) {}
  }
  const cardNameInp = $('cardInvoiceNameInput');
  if (cardNameInp && typeof settings.card_invoice_name === 'string' && document.activeElement !== cardNameInp) {
    cardNameInp.value = settings.card_invoice_name;
  }
  const aliasInp = $('leaderboardAliasInput');
  if (aliasInp && typeof settings.leaderboard_alias_name === 'string' && document.activeElement !== aliasInp) {
    aliasInp.value = settings.leaderboard_alias_name;
  }
}

function _resolveChartPaletteMeta(storageKey, defaultKey) {
  if (typeof window.getChartBarPaletteByKey === 'function') {
    return window.getChartBarPaletteByKey(storageKey, defaultKey);
  }
  const fallback = {
    ocean: { id: 'ocean', name: 'آبی اقیانوسی', nameEn: 'Ocean Blue' },
    emerald: { id: 'emerald', name: 'سبز زمردی', nameEn: 'Emerald' },
    violet: { id: 'violet', name: 'بنفش کهکشانی', nameEn: 'Violet' },
    amber: { id: 'amber', name: 'کهربایی طلایی', nameEn: 'Amber' },
    rose: { id: 'rose', name: 'یاقوتی رز', nameEn: 'Rose' },
    cyan: { id: 'cyan', name: 'فیروزه‌ای', nameEn: 'Teal Cyan' },
  };
  let key = defaultKey;
  try {
    const raw = String(localStorage.getItem(storageKey) || '').trim().toLowerCase();
    if (Object.prototype.hasOwnProperty.call(fallback, raw)) key = raw;
  } catch (_) {}
  return fallback[key] || fallback[defaultKey] || fallback.ocean;
}

function _syncUserAppearanceControls() {
  const isDastkhat = getUserFont() === 'dastkhat';
  document.documentElement.classList.toggle('font-dastkhat', isDastkhat);
  document.documentElement.classList.toggle('font-vazirmatn', !isDastkhat);
  const vazirBtn = $('fontVazirBtn');
  const dastBtn = $('fontDastkhatBtn');
  if (isDastkhat) _applySegmentedPillState(dastBtn, vazirBtn);
  else _applySegmentedPillState(vazirBtn, dastBtn);

  const flagsOn = isChartBarFlagsEnabled();
  const flagsBtn = $('chartFlagModeFlagsBtn');
  const simpleBtn = $('chartFlagModeSimpleBtn');
  if (flagsOn) _applySegmentedPillState(flagsBtn, simpleBtn);
  else _applySegmentedPillState(simpleBtn, flagsBtn);

  const barColorFillOn = getUserChartBarFlagFillMode() === 'color';
  const fillOffBtn = $('chartBarFlagFillOffBtn');
  const fillColorBtn = $('chartBarFlagFillColorBtn');
  if (barColorFillOn) _applySegmentedPillState(fillColorBtn, fillOffBtn);
  else _applySegmentedPillState(fillOffBtn, fillColorBtn);

  const pack = typeof window.getUserIconPack === 'function' ? window.getUserIconPack() : 'telegram';
  document.documentElement.classList.remove('iconpack-fluent', 'iconpack-solar', 'iconpack-lucide', 'iconpack-phosphor', 'iconpack-mingcute', 'iconpack-telegram');
  document.documentElement.classList.add(`iconpack-${pack}`);
  const activePackCls = 'px-1.5 py-1 text-[10.5px] rounded-md font-bold transition tab-pill-active whitespace-nowrap inline-flex items-center justify-center gap-1';
  const inactivePackCls = 'px-1.5 py-1 text-[10.5px] rounded-md font-medium transition t-muted hover:t-main whitespace-nowrap inline-flex items-center justify-center gap-1';
  [
    ['telegram', $('iconPackTelegramBtn')],
    ['solar', $('iconPackSolarBtn')],
    ['lucide', $('iconPackLucideBtn')],
  ].forEach(([pKey, btn]) => {
    if (!btn) return;
    const isAct = pKey === pack;
    btn.className = isAct ? activePackCls : inactivePackCls;
    btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
  });
  window.applyIconPackToRoot?.(document);
  window.ensureIconPackObserver?.();

  const rmToggle = $('settingToggleReduceMotion');
  if (rmToggle) {
    let rmOn = false;
    try { rmOn = localStorage.getItem('user_reduce_motion') === '1'; } catch (_) {}
    rmToggle.checked = rmOn;
    document.documentElement.classList.toggle('reduce-motion', rmOn);
  }

  _CHART_COLOR_GROUPS.forEach((cfg) => {
    const pal = _resolveChartPaletteMeta(cfg.storageKey, cfg.defaultKey);
    const subEl = $(cfg.subId);
    if (subEl) {
      subEl.innerText = _appIsEn()
        ? (pal.nameEn || pal.id)
        : pal.name;
    }
    document.querySelectorAll(`.chart-bar-color-swatch[data-color-group="${cfg.group}"]`).forEach((btn) => {
      const isAct = btn.getAttribute('data-color-key') === pal.id;
      btn.classList.toggle('ring-2', isAct);
      btn.classList.toggle('ring-offset-2', isAct);
      btn.classList.toggle('ring-cyan-500', isAct);
      btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
    });
  });

  // Accent color swatches + CSS token root attribute
  const accentKey = _readPrefLS('remna_user_accent', ['blue', 'emerald', 'purple', 'amber', 'rose'], 'blue');
  _applyAccentColorToRoot(accentKey);
  const accentMeta = _ACCENT_META[accentKey] || _ACCENT_META.blue;
  const accentSub = $('userAccentColorSubtext');
  if (accentSub) {
    accentSub.innerText = _appIsEn() ? accentMeta.en : accentMeta.fa;
  }
  document.querySelectorAll('.user-accent-swatch[data-accent-key]').forEach((btn) => {
    const isAct = btn.getAttribute('data-accent-key') === accentKey;
    btn.classList.toggle('ring-2', isAct);
    btn.classList.toggle('ring-offset-2', isAct);
    btn.classList.toggle('ring-cyan-500', isAct);
    btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
  });

  // Surface Style (Classic vs iOS Liquid Glass; defaults to glass on iOS, classic elsewhere)
  const rawSurfLs = _readPrefLS('remna_user_surface', ['classic', 'glass'], '');
  let isManualSurf = false;
  try { isManualSurf = localStorage.getItem('remna_user_surface_manual') === '1'; } catch (_) {}
  const surfaceKey = (isManualSurf && rawSurfLs) || (rawSurfLs === 'glass' ? 'glass' : _getDefaultSurfaceStyle());
  _applySurfaceStyleToRoot(surfaceKey);
  if (typeof window.syncTelegramChromeColors === 'function') {
    window.syncTelegramChromeColors(document.documentElement.classList.contains('theme-light'));
  }
  const surfClassicBtn = $('surfaceClassicBtn');
  const surfGlassBtn = $('surfaceGlassBtn');
  if (surfaceKey === 'glass') _applySegmentedPillState(surfGlassBtn, surfClassicBtn);
  else _applySegmentedPillState(surfClassicBtn, surfGlassBtn);

  const glassLevel = _readPrefLS('remna_user_glass_opacity', ['clear', 'balanced', 'frosted'], 'clear');
  _applyGlassOpacityToRoot(glassLevel);
  const glassOpRow = $('glassOpacitySettingRow');
  if (glassOpRow) glassOpRow.classList.toggle('hidden', surfaceKey !== 'glass');
  _applyMultiPillState([
    ['clear', $('glassOpacityClearBtn')],
    ['balanced', $('glassOpacityBalancedBtn')],
    ['frosted', $('glassOpacityFrostedBtn')],
  ], glassLevel);

  const profileLayout = _readPrefLS('remna_user_profile_layout', ['tabs', 'classic'], 'tabs');
  _applyProfileLayoutToDom(profileLayout);

  // Gauge mode, Gauge style, Units, Date Priority, Haptics & Leaderboard Alias
  const gMode = _readPrefLS('user_gauge_mode', ['remaining', 'used'], 'remaining');
  _applyMultiPillState([['remaining', $('gaugeModeRemainingBtn')], ['used', $('gaugeModeUsedBtn')]], gMode);

  const gStyle = _readPrefLS('user_gauge_style', ['standard', 'segmented', 'minimal'], 'standard');
  _applyMultiPillState([['standard', $('gaugeStyleStandardBtn')], ['segmented', $('gaugeStyleSegmentedBtn')], ['minimal', $('gaugeStyleMinimalBtn')]], gStyle);
  const gaugeCardEl = $('dashboardSubGaugeCard');
  if (gaugeCardEl) {
    gaugeCardEl.classList.toggle('gauge-style-segmented', gStyle === 'segmented');
    gaugeCardEl.classList.toggle('gauge-style-minimal', gStyle === 'minimal');
  }

  const uFmt = _readPrefLS('user_unit_format', ['auto', 'gb_only'], 'auto');
  _applyMultiPillState([['auto', $('unitFormatAutoBtn')], ['gb_only', $('unitFormatGbBtn')]], uFmt);

  const dFmt = _readPrefLS('user_date_format', ['days_first', 'date_first'], 'days_first');
  _applyMultiPillState([['days_first', $('dateFormatDaysBtn')], ['date_first', $('dateFormatDateBtn')]], dFmt);

  const hProf = _readPrefLS('user_haptic_profile', ['all', 'important', 'off'], 'all');
  _applyMultiPillState([['all', $('hapticAllBtn')], ['important', $('hapticImportantBtn')], ['off', $('hapticOffBtn')]], hProf);

  const lbMode = _readPrefLS('user_lb_alias_mode', ['telegram', 'alias', 'anonymous'], 'telegram');
  _applyMultiPillState([['telegram', $('lbModeTelegramBtn')], ['alias', $('lbModeAliasBtn')], ['anonymous', $('lbModeAnonBtn')]], lbMode);
  const lbWrap = $('leaderboardAliasWrap');
  if (lbWrap) lbWrap.classList.toggle('hidden', lbMode !== 'alias');
}

function _refreshReportsVisualsIfReady() {
  if (!window.lastUserData?.active_sub && !window.cachedPeakHoursSub && !window._cachedUserLeaderboardData) return;
  if (isTabVisible('tab-reports')) {
    if (window.lastUserData?.active_sub) {
      try { renderReportsCharts(); } catch (_) {}
    }
    if (window.cachedPeakHoursSub && typeof window.updateUserPeakHoursView === 'function') {
      try { window.updateUserPeakHoursView(window.cachedPeakHoursSub); } catch (_) {}
    }
    if (typeof window.renderUserLeaderboard === 'function') {
      try { window.renderUserLeaderboard(); } catch (_) {}
    }
  } else {
    _dirtyTabs.reports = true;
  }
}

window.setUserFont = function(fontName, showFeedback = true) {
  const norm = String(fontName || '').trim().toLowerCase() === 'vazirmatn' ? 'vazirmatn' : 'dastkhat';
  try { localStorage.setItem('remna_user_font', norm); } catch (_) {}
  _syncUserAppearanceControls();
  window.hapticFeedback?.('selection');
  _refreshReportsVisualsIfReady();
  if (showFeedback) {
    showToast(
      norm === 'dastkhat'
        ? _appTr('✅ فونت برنامه به «دستخط» تغییر یافت.', '✅ Font changed to Dastkhat.')
        : _appTr('✅ فونت برنامه به «وزیرمتن» تغییر یافت.', '✅ Font changed to Vazirmatn.'),
      'success'
    );
    window.reportPersonalizationQuestAction?.();
  }
};

window.setUserChartBarFlagFill = function(mode, showFeedback = true) {
  const norm = String(mode || '').trim().toLowerCase() === 'color' ? 'color' : 'off';
  try { localStorage.setItem('remna_chart_bar_flag_fill', norm); } catch (_) {}
  _syncUserAppearanceControls();
  window.hapticFeedback?.('selection');
  _refreshReportsVisualsIfReady();
  if (showFeedback) {
    showToast(
      norm === 'color'
        ? _appTr('✅ رنگ‌بندی تک‌رنگ ستون‌ها بر اساس کشور فعال شد.', '✅ Country-colored bars enabled.')
        : _appTr('✅ رنگ کشور روی ستون‌ها خاموش شد.', '✅ Country-colored bars turned off.'),
      'success'
    );
    window.reportPersonalizationQuestAction?.();
  }
};

window.setUserChartFlagMode = function(mode, showFeedback = true) {
  const norm = String(mode || '').trim().toLowerCase() === 'simple' ? 'simple' : 'flags';
  try { localStorage.setItem('remna_chart_flags', norm); } catch (_) {}
  _syncUserAppearanceControls();
  window.hapticFeedback?.('selection');
  _refreshReportsVisualsIfReady();
  if (showFeedback) {
    showToast(
      norm === 'flags'
        ? _appTr('✅ نمایش پرچم کشور روی نمودارهای میله‌ای فعال شد.', '✅ Country flags enabled on usage bar charts.')
        : _appTr('✅ نمودارهای میله‌ای روی حالت ساده تنظیم شد.', '✅ Bar charts switched to simple mode.'),
      'success'
    );
    window.reportPersonalizationQuestAction?.();
  }
};

function _setChartPaletteSetting(groupKey, colorKey, showFeedback = true) {
  const cfg = _CHART_COLOR_GROUPS.find(c => c.group === groupKey) || _CHART_COLOR_GROUPS[0];
  const palettes = window.CHART_BAR_PALETTES || {
    ocean: { id: 'ocean', name: 'آبی اقیانوسی', nameEn: 'Ocean Blue' },
    emerald: { id: 'emerald', name: 'سبز زمردی', nameEn: 'Emerald' },
    violet: { id: 'violet', name: 'بنفش کهکشانی', nameEn: 'Violet' },
    amber: { id: 'amber', name: 'کهربایی طلایی', nameEn: 'Amber' },
    rose: { id: 'rose', name: 'یاقوتی رز', nameEn: 'Rose' },
    cyan: { id: 'cyan', name: 'فیروزه‌ای', nameEn: 'Teal Cyan' },
  };
  const raw = String(colorKey || '').trim().toLowerCase();
  const pal = Object.prototype.hasOwnProperty.call(palettes, raw) ? palettes[raw] : (palettes[cfg.defaultKey] || palettes.ocean);
  try { localStorage.setItem(cfg.storageKey, pal.id); } catch (_) {}
  _syncUserAppearanceControls();
  window.hapticFeedback?.('selection');
  window.playSubtleSound?.('color_switch');
  _refreshReportsVisualsIfReady();
  if (showFeedback) {
    showToast(
      _appTr(
        `🎨 ${cfg.labelFa} به «${pal.name}» تغییر یافت.`,
        `🎨 ${cfg.labelEn} changed to ${pal.nameEn}.`
      ),
      'success'
    );
    window.reportPersonalizationQuestAction?.();
  }
}

window.setUserChartBarColor = function(colorKey, showFeedback = true) {
  _setChartPaletteSetting('bar', colorKey, showFeedback);
};

window.setUserChartTop1Color = function(colorKey, showFeedback = true) {
  _setChartPaletteSetting('top1', colorKey, showFeedback);
};

window.setUserChartMeColor = function(colorKey, showFeedback = true) {
  _setChartPaletteSetting('me', colorKey, showFeedback);
};

window.setUserIconPack = function(packName, showFeedback = true) {
  const raw = String(packName || '').trim().toLowerCase();
  const norm = ['telegram', 'solar', 'lucide'].includes(raw) ? raw : 'telegram';
  try { localStorage.setItem('remna_user_icon_pack', norm); } catch (_) {}
  window.ensureIconPackObserver?.();
  _syncUserAppearanceControls();
  window.hapticFeedback?.('selection');
  if (showFeedback) {
    const labelMap = {
      telegram: _appTr('تلگرام (Telegram iOS)', 'Telegram iOS'),
      solar: _appTr('سولار دورنگ (Solar Duotone)', 'Solar Duotone'),
      lucide: _appTr('لوسید خطی (Lucide Minimal)', 'Lucide Minimal'),
    };
    showToast(
      _appTr(`پک آیکون به «${labelMap[norm]}» تغییر یافت.`, `Icon pack switched to ${labelMap[norm]}.`),
      'success'
    );
    window.reportPersonalizationQuestAction?.();
  }
};

window.setUserAppearanceSubtab = function(tabKey) {
  const map = {
    appearance: 'userBoxWalletSettings',
    display: 'appSubpane-display',
    wallet: 'appSubpane-wallet',
    charts: 'appSubpane-charts',
  };
  const boxId = map[String(tabKey || '').toLowerCase()] || 'userBoxWalletSettings';
  const body = $(boxId);
  if (body && body.classList.contains('hidden')) {
    toggleSettingsBox(boxId);
  }
  window.hapticFeedback?.('selection');
};

window.setUserAccentColor = function(accentKey, showFeedback = true) {
  const norm = ['blue', 'emerald', 'purple', 'amber', 'rose'].includes(String(accentKey || '').toLowerCase())
    ? String(accentKey).toLowerCase()
    : 'blue';
  try { localStorage.setItem('remna_user_accent', norm); } catch (_) {}
  _persistUserPref('accent_color', norm);
  _syncUserAppearanceControls();
  _refreshReportsVisualsIfReady();
  window.hapticFeedback?.('selection');
  if (showFeedback) {
    const meta = _ACCENT_META[norm] || _ACCENT_META.blue;
    showToast(_appTr(`رنگ اصلی برنامه به «${meta.fa}» تغییر یافت.`, `Accent color set to ${meta.en}.`), 'success');
    window.reportPersonalizationQuestAction?.();
  }
};

window.setUserSurfaceStyle = function(styleName, showFeedback = true) {
  const norm = String(styleName || '').toLowerCase() === 'glass' ? 'glass' : 'classic';
  try {
    localStorage.setItem('remna_user_surface', norm);
    localStorage.setItem('remna_user_surface_manual', '1');
  } catch (_) {}
  if (window.lastUserData?.settings) {
    window.lastUserData.settings.surface_style = norm;
    window.lastUserData.settings.surface_style_manual = true;
  }
  if (window.api?.saveSettings) {
    Promise.resolve(window.api.saveSettings({ surface_style: norm, surface_style_manual: true })).catch(() => {});
  } else {
    _persistUserPref('surface_style', norm);
  }
  _applySurfaceStyleToRoot(norm);
  _syncUserAppearanceControls();
  if (typeof requestAnimationFrame === 'function') {
    requestAnimationFrame(() => {
      window.updateTopPadding?.('topHeaderBar');
      _syncBottomNavIndicator?.();
    });
  } else {
    window.updateTopPadding?.('topHeaderBar');
    _syncBottomNavIndicator?.();
  }
  if (typeof window.syncTelegramChromeColors === 'function') {
    window.syncTelegramChromeColors(document.documentElement.classList.contains('theme-light'));
  }
  window.hapticFeedback?.('selection');
  if (showFeedback) {
    showToast(
      norm === 'glass'
        ? _appTr('تم شیشه‌ای (iOS Glass) فعال شد.', 'iOS Liquid Glass surface enabled.')
        : _appTr('✅ استایل رابط کاربری به حالت کلاسیک بازگشت.', '✅ Classic surface style restored.'),
      'success'
    );
  }
};

window.setUserGlassOpacity = function(level, showFeedback = true) {
  const norm = ['clear', 'balanced', 'frosted'].includes(String(level || '').toLowerCase())
    ? String(level).toLowerCase()
    : 'clear';
  try { localStorage.setItem('remna_user_glass_opacity', norm); } catch (_) {}
  _persistUserPref('glass_opacity', norm);
  _applyGlassOpacityToRoot(norm);
  _syncUserAppearanceControls();
  window.hapticFeedback?.('selection');
  if (showFeedback) {
    const labels = {
      clear: _appTr('کریستالی', 'Clear'),
      balanced: _appTr('متعادل', 'Balanced'),
      frosted: _appTr('مات', 'Frosted'),
    };
    showToast(_appTr(`شفافیت شیشه روی «${labels[norm]}» تنظیم شد.`, `Glass transparency set to ${labels[norm]}.`), 'success');
  }
};

window.setUserProfileTab = function(tabKey, haptic = true) {
  const norm = _VALID_PROFILE_TABS.includes(String(tabKey || '').toLowerCase())
    ? String(tabKey).toLowerCase()
    : 'account';
  _applyProfileTabToDom(norm);
  if (haptic) window.hapticFeedback?.('selection');
};

window.setUserProfileLayout = function(mode, showFeedback = true) {
  const norm = String(mode || '').toLowerCase() === 'classic' ? 'classic' : 'tabs';
  try { localStorage.setItem('remna_user_profile_layout', norm); } catch (_) {}
  _persistUserPref('profile_layout', norm);
  _applyProfileLayoutToDom(norm);
  window.hapticFeedback?.('selection');
  if (showFeedback) {
    showToast(
      norm === 'tabs'
        ? _appTr('✅ بخش حساب من به حالت تب‌بندی تغییر یافت.', '✅ Profile switched to tabbed layout.')
        : _appTr('✅ بخش حساب من به حالت لیستی کلاسیک بازگشت.', '✅ Profile restored to classic list layout.'),
      'success'
    );
  }
};

function _rehydrateDashboardPrefsChange() {
  if (!window.lastUserData) return;
  try {
    hydrateUserInterface(window.lastUserData);
    _refreshReportsVisualsIfReady();
  } catch (_) {}
}

window.setUserGaugeMode = function(mode, showFeedback = true) {
  const norm = String(mode || '').toLowerCase() === 'used' ? 'used' : 'remaining';
  try { localStorage.setItem('user_gauge_mode', norm); } catch (_) {}
  _persistUserPref('gauge_mode', norm);
  _syncUserAppearanceControls();
  _rehydrateDashboardPrefsChange();
  window.hapticFeedback?.('selection');
  if (showFeedback) {
    showToast(
      norm === 'used'
        ? _appTr('✅ حلقه داشبورد روی نمایش «مصرف‌شده» تنظیم شد.', '✅ Gauge switched to consumed traffic.')
        : _appTr('✅ حلقه داشبورد روی نمایش «باقی‌مانده» تنظیم شد.', '✅ Gauge switched to remaining traffic.'),
      'success'
    );
  }
};

window.setUserGaugeStyle = function(styleName, showFeedback = true) {
  let raw = String(styleName || '').toLowerCase();
  if (raw === 'neon') raw = 'segmented';
  const norm = ['standard', 'segmented', 'minimal'].includes(raw) ? raw : 'standard';
  try { localStorage.setItem('user_gauge_style', norm); } catch (_) {}
  _persistUserPref('gauge_style', norm);
  _syncUserAppearanceControls();
  window.hapticFeedback?.('selection');
  if (showFeedback) {
    const mapFa = { standard: 'استاندارد', segmented: 'مدرج', minimal: 'مینیمال' };
    showToast(_appTr(`استایل حلقه روی «${mapFa[norm]}» قرار گرفت.`, `Gauge style set to ${norm}.`), 'success');
  }
};

window.setUserUnitFormat = function(fmt, showFeedback = true) {
  const norm = String(fmt || '').toLowerCase() === 'gb_only' ? 'gb_only' : 'auto';
  try { localStorage.setItem('user_unit_format', norm); } catch (_) {}
  _persistUserPref('unit_format', norm);
  _syncUserAppearanceControls();
  _rehydrateDashboardPrefsChange();
  window.hapticFeedback?.('selection');
  if (showFeedback) {
    showToast(
      norm === 'gb_only'
        ? _appTr('✅ واحد نمایش حجم روی «فقط GB» تنظیم شد.', '✅ Traffic units fixed to GB.')
        : _appTr('✅ واحد نمایش حجم روی «خودکار (GB / TB)» تنظیم شد.', '✅ Traffic units set to Auto (GB / TB).'),
      'success'
    );
  }
};

window.setUserDateFormat = function(fmt, showFeedback = true) {
  const norm = String(fmt || '').toLowerCase() === 'date_first' ? 'date_first' : 'days_first';
  try { localStorage.setItem('user_date_format', norm); } catch (_) {}
  _persistUserPref('date_format', norm);
  _syncUserAppearanceControls();
  _rehydrateDashboardPrefsChange();
  window.hapticFeedback?.('selection');
  if (showFeedback) {
    showToast(
      norm === 'date_first'
        ? _appTr('✅ تاریخ دقیق انقضا در اولویت نمایش قرار گرفت.', '✅ Exact expiry date prioritized.')
        : _appTr('✅ تعداد روز باقیمانده در اولویت نمایش قرار گرفت.', '✅ Remaining days prioritized.'),
      'success'
    );
  }
};

window.setUserHapticProfile = function(profile, showFeedback = true) {
  const raw = String(profile || '').toLowerCase();
  const norm = ['all', 'important', 'off'].includes(raw) ? raw : 'all';
  try { localStorage.setItem('user_haptic_profile', norm); } catch (_) {}
  _persistUserPref('haptic_profile', norm);
  _syncUserAppearanceControls();
  if (norm !== 'off') window.hapticFeedback?.('impact');
  if (showFeedback) {
    const faMap = { all: 'کامل', important: 'فقط اقدامات مهم', off: 'خاموش' };
    showToast(_appTr(`بازخورد ویبره روی حالت «${faMap[norm]}» تنظیم شد.`, `Haptic profile set to ${norm}.`), 'success');
  }
};

window.resetUserAppearanceDefaults = function() {
  const defaultSurf = _getDefaultSurfaceStyle();
  const lsResets = {
    remna_user_accent: 'blue',
    remna_user_font: 'dastkhat',
    remna_user_icon_pack: 'telegram',
    user_haptic_profile: 'all',
    user_gauge_mode: 'remaining',
    user_gauge_style: 'standard',
    user_unit_format: 'auto',
    user_date_format: 'days_first',
    user_wallet_card_view: 'graphic',
    user_wallet_card_color: 'auto',
    remna_chart_flags: 'flags',
    remna_chart_bar_flag_fill: 'off',
    remna_chart_bar_color: 'ocean',
    remna_chart_top1_color: 'amber',
    remna_chart_me_color: 'emerald',
  };
  try {
    localStorage.removeItem('remna_user_theme');
    localStorage.removeItem('remna_user_surface');
    localStorage.removeItem('remna_user_surface_manual');
    localStorage.removeItem('remna_user_glass_opacity');
    localStorage.removeItem('remna_user_profile_layout');
    localStorage.removeItem('user_sound_fx_disabled');
    localStorage.removeItem('user_reduce_motion');
    localStorage.removeItem('user_chart_bar_color');
    localStorage.removeItem('user_chart_top1_color');
    localStorage.removeItem('user_chart_me_color');
    Object.entries(lsResets).forEach(([k, v]) => localStorage.setItem(k, v));
  } catch (_) {}

  window._resetUserThemeToDefault?.();
  const soundToggle = $('settingToggleSoundFx');
  if (soundToggle) soundToggle.checked = true;
  if (typeof window.toggleReduceMotion === 'function') {
    window.toggleReduceMotion(false, false);
  } else {
    document.documentElement.classList.remove('reduce-motion');
    const rmToggle = $('settingToggleReduceMotion');
    if (rmToggle) rmToggle.checked = false;
  }
  if (typeof window.toggleWalletCardView === 'function') {
    window.toggleWalletCardView(true, false);
  }
  if (typeof window.applyUserWalletCardColor === 'function') {
    window.applyUserWalletCardColor('auto');
  }
  const srvDefaults = {
    accent_color: 'blue',
    surface_style: defaultSurf,
    surface_style_manual: false,
    glass_opacity: 'clear',
    profile_layout: 'tabs',
    gauge_mode: 'remaining',
    gauge_style: 'standard',
    unit_format: 'auto',
    date_format: 'days_first',
    haptic_profile: 'all',
  };
  if (window.lastUserData?.settings) {
    Object.assign(window.lastUserData.settings, srvDefaults);
    saveUserCache?.(window.lastUserData);
  }
  if (window.api?.saveSettings) {
    Promise.resolve(window.api.saveSettings(srvDefaults)).catch(() => {});
  }
  _syncUserAppearanceControls();
  _rehydrateDashboardPrefsChange();
  _refreshReportsVisualsIfReady();
  window.hapticFeedback?.('success');
  showToast(
    _appTr('♻️ تمام تنظیمات ظاهر و شخصی‌سازی به حالت پیش‌فرض بازگشت.', '♻️ Appearance and personalization reset to defaults.'),
    'success'
  );
};

window.saveCardInvoiceName = async function() {
  const inp = $('cardInvoiceNameInput');
  const val = String(inp?.value || '').trim().slice(0, 48);
  if (!window.api?.saveSetting) return;
  try {
    const res = await window.api.saveSetting('card_invoice_name', val);
    if (res && res.ok) {
      if (window.lastUserData?.user) window.lastUserData.user.card_invoice_name = val;
      if (window.lastUserData?.settings) window.lastUserData.settings.card_invoice_name = val;
      if (window.lastUserData) saveUserCache(window.lastUserData);
      if (window.lastUserData?.user && typeof window.renderUserWalletCard === 'function') {
        window.renderUserWalletCard(window.lastUserData.user);
      }
      window.hapticFeedback?.('success');
      showToast(
        val
          ? _appTr(`✅ نام «${val}» روی کارت کیف پول و فاکتورها ثبت شد.`, `✅ Name "${val}" saved for card & invoices.`)
          : _appTr('✅ نام کارت و فاکتور به پیش‌فرض تلگرام بازگشت.', '✅ Card & invoice name reset to Telegram default.'),
        'success'
      );
    } else {
      showToast(_appTr('خطا در ذخیره نام کارت و فاکتور.', 'Failed to save card & invoice name.'), 'error');
    }
  } catch (_) {
    showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'), 'error');
  }
};

window.setUserLeaderboardMode = async function(mode) {
  const raw = String(mode || '').toLowerCase();
  const norm = ['telegram', 'alias', 'anonymous'].includes(raw) ? raw : 'telegram';
  try { localStorage.setItem('user_lb_alias_mode', norm); } catch (_) {}
  _syncUserAppearanceControls();
  window.hapticFeedback?.('selection');
  try {
    const res = await window.api?.saveSetting?.('leaderboard_alias_mode', norm);
    if (res && res.ok) {
      if (window.lastUserData?.settings) window.lastUserData.settings.leaderboard_alias_mode = norm;
      const faMap = { telegram: 'نام پیش‌فرض تلگرام', alias: 'نام مستعار دلخواه', anonymous: 'ناشناس' };
      showToast(_appTr(`حالت نمایش در جدول برترین‌ها: ${faMap[norm]}`, `Leaderboard mode set to ${norm}.`), 'success');
      window._cachedUserLeaderboardData = null;
    }
  } catch (_) {}
};

window.saveLeaderboardAliasName = async function() {
  const inp = $('leaderboardAliasInput');
  const val = String(inp?.value || '').trim().slice(0, 32);
  if (!val) {
    showToast(_appTr('لطفاً یک نام مستعار معتبر وارد کنید.', 'Please enter a valid alias.'), 'warning');
    return;
  }
  try {
    const res = await window.api?.saveSetting?.('leaderboard_alias_name', val);
    if (res && res.ok) {
      try { localStorage.setItem('user_lb_alias_mode', 'alias'); } catch (_) {}
      await window.api?.saveSetting?.('leaderboard_alias_mode', 'alias');
      if (window.lastUserData?.settings) {
        window.lastUserData.settings.leaderboard_alias_name = val;
        window.lastUserData.settings.leaderboard_alias_mode = 'alias';
      }
      _syncUserAppearanceControls();
      window.hapticFeedback?.('success');
      window._cachedUserLeaderboardData = null;
      showToast(_appTr(`نام مستعار «${val}» در جدول برترین‌ها ذخیره شد.`, `Leaderboard alias "${val}" saved.`), 'success');
    } else {
      showToast(_appTr('خطا در ذخیره نام مستعار.', 'Failed to save leaderboard alias.'), 'error');
    }
  } catch (_) {
    showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'), 'error');
  }
};

window.getAppFontFamily = getAppFontFamily;
window.isChartBarFlagsEnabled = isChartBarFlagsEnabled;
window.getUserChartBarFlagFillMode = getUserChartBarFlagFillMode;

function _getUserAccountSnapshot() {
  const data = window.lastUserData || {};
  const user = data.user || {};
  const sub = data.active_sub || null;
  const tgUser = window.Telegram?.WebApp?.initDataUnsafe?.user;
  const tgFullName = tgUser ? [tgUser.first_name, tgUser.last_name].filter(Boolean).join(' ').trim() : '';
  const fullName = user.full_name || tgFullName || user.first_name || sub?.username || user.username || _appTr('کاربر گرامی', 'Valued User');
  const cleanUsername = user.username ? String(user.username).replace(/^@+/, '') : '';
  const uid = tgUser?.id || user.id || '';
  const photoUrl = tgUser?.photo_url || user.photo_url || '';
  let joinDays = 0;
  if (user.created_at) {
    const ct = new Date(user.created_at).getTime();
    if (!Number.isNaN(ct)) {
      joinDays = Math.max(1, Math.floor((Date.now() - ct) / 86400000));
    }
  }
  const hasBirth = Boolean(user.birth_date && String(user.birth_date).trim());
  const birthStr = hasBirth
    ? (typeof window.formatBirthDateForDisplay === 'function'
      ? window.formatBirthDateForDisplay(user.birth_date, _appIsEn())
      : toEnglishDigits(user.birth_date))
    : '';
  const streak = Math.max(0, Number(data.wheel_status?.streak || 0));
  const loyalty = data.loyalty || null;
  const loyaltyName = (loyalty && loyalty.enabled !== false && (loyalty.name || loyalty.tier_name))
    ? String(loyalty.name || loyalty.tier_name)
    : (sub && sub.status === 'ACTIVE' ? _appTr('اشتراک فعال', 'Active') : _appTr('حساب عادی', 'Standard'));
  const hasActiveSub = Boolean(sub && String(sub.status || '').toUpperCase() === 'ACTIVE');
  return {
    uid: uid ? String(uid) : '',
    fullName,
    cleanUsername,
    photoUrl,
    initial: (fullName || 'U').charAt(0).toUpperCase(),
    joinDays,
    birthStr,
    streak,
    walletBalance: Number(user.wallet_balance || 0),
    activeSub: sub,
    hasActiveSub,
    loyaltyName,
    accounts: Array.isArray(data.accounts) ? data.accounts : [],
  };
}

function _renderSwitchableAccountsList(containerEl, accounts, onSelectDone) {
  if (!containerEl) return;
  containerEl.innerHTML = accounts.map((acc) => {
    const usedStr = fmtTraffic(acc.used_gb, { html: false });
    const totalStr = acc.total_gb > 0 ? fmtTraffic(acc.total_gb, { html: false }) : _appTr('نامحدود', 'Unlimited');
    return `
      <button type="button" class="hdr-switch-acc-item w-full p-2.5 rounded-xl border ${acc.is_active ? 'border-cyan-500/60 s-accent-soft' : 'border-card-border card-inset hover:border-cyan-500/40'} flex items-center justify-between gap-2 transition active:scale-[0.99]" data-id="${escapeHtml(String(acc.id || ''))}">
        ${acc.is_active
          ? `<span class="badge s-accent-soft border text-[10px] font-bold shrink-0 inline-flex items-center gap-1"><img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3 h-3 shrink-0" width="12" height="12" alt="" /><span>${_appTr('فعال', 'Active')}</span></span>`
          : `<span class="badge s-neutral-soft border text-[10px] shrink-0">${_appTr('انتخاب', 'Select')}</span>`}
        <div class="min-w-0 flex-1 text-left">
          <div class="font-bold t-main text-xs truncate font-sans" dir="ltr">${escapeHtml(acc.username || '')}</div>
          <div class="text-[10.5px] t-muted mt-0.5"><span class="font-sans num-bidi" dir="ltr">${usedStr} / ${totalStr}</span></div>
        </div>
      </button>
    `;
  }).join('');

  containerEl.querySelectorAll('.hdr-switch-acc-item').forEach((btn) => {
    btn.addEventListener('click', () => {
      const accId = btn.getAttribute('data-id');
      if (!accId) return;
      window.currentAccountId = accId;
      onSelectDone?.();
      document.querySelectorAll('#dashboardSubGaugeCard #dashboardRemainingTraffic, #dashboardSubGaugeCard #dashboardPercentRemaining, #dashboardSubGaugeCard #dashboardUsagePill, #dashboardSubGaugeCard #dashboardDaysLeft, #dashboardSubGaugeCard #dashboardTodayUsed').forEach((el) => el.classList.add('skeleton-val'));
      syncUserDataWithApi(accId);
      showToast(_appTr('اکانت فعال تغییر یافت.', 'Active account switched.'));
      window.hapticFeedback?.('selection');
    });
  });
}

window.copyProfileShowcaseId = function() {
  const snap = _getUserAccountSnapshot();
  if (!snap.uid) return;
  copyToClipboard(snap.uid, _appTr('✅ شناسه کاربری کپی شد.', '✅ User ID copied.'));
};

window.openProfileAvatarModal = async function() {
  window.hapticFeedback?.('light');
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }
  const snap = _getUserAccountSnapshot();
  const imgEl = $('showcaseAvatarImg');
  const initEl = $('showcaseAvatarInitial');
  if (initEl) initEl.textContent = snap.initial;
  if (imgEl && initEl) loadAvatarWithFallback(imgEl, initEl, snap.photoUrl, snap.uid);

  const nameEl = $('showcaseFullName');
  const sepEl = $('showcaseNameSep');
  const userEl = $('showcaseUsername');
  const idEl = $('showcaseTelegramId');
  if (nameEl) nameEl.textContent = snap.fullName;
  if (userEl) userEl.textContent = snap.cleanUsername ? `@${snap.cleanUsername}` : '';
  if (sepEl) sepEl.classList.toggle('hidden', !snap.cleanUsername);
  if (idEl) idEl.textContent = snap.uid || '—';

  const tierTxt = $('showcaseTierText');
  if (tierTxt) tierTxt.textContent = snap.loyaltyName;

  const birthBadge = $('showcaseBirthBadge');
  const birthTxt = $('showcaseBirthText');
  if (birthBadge && birthTxt) {
    if (snap.birthStr) {
      birthTxt.textContent = snap.birthStr;
      birthBadge.classList.remove('hidden');
    } else {
      birthBadge.classList.add('hidden');
    }
  }

  const streakBadge = $('showcaseStreakBadge');
  const streakTxt = $('showcaseStreakText');
  if (streakBadge && streakTxt) {
    if (snap.streak > 0) {
      streakTxt.textContent = _appTr(`${toEnglishDigits(snap.streak)} روز زنجیره`, `${snap.streak}d streak`);
      streakBadge.classList.remove('hidden');
    } else {
      streakBadge.classList.add('hidden');
    }
  }

  const tenureBadge = $('showcaseTenureBadge');
  if (tenureBadge) {
    if (snap.joinDays > 0) {
      tenureBadge.textContent = _appTr(`${toEnglishDigits(snap.joinDays)} روز همراهی`, `${snap.joinDays}d member`);
      tenureBadge.classList.remove('hidden');
    } else {
      tenureBadge.classList.add('hidden');
    }
  }

  const usedEl = $('showcaseUsedTraffic');
  if (usedEl) {
    const lifetimeGb = Number(snap.activeSub?.lifetime_used_traffic_gb || 0);
    const activeUsedGb = Number(snap.activeSub?.traffic_used_gb ?? snap.activeSub?.used_gb ?? 0);
    const accountsSumGb = snap.accounts.reduce((acc, item) => acc + Number(item?.used_gb || item?.traffic_used_gb || 0), 0);
    const usedGb = lifetimeGb > 0 ? lifetimeGb : (activeUsedGb > 0 ? activeUsedGb : accountsSumGb);
    usedEl.textContent = fmtTraffic(usedGb, { html: false });
  }
  const balEl = $('showcaseWalletBalance');
  if (balEl) {
    const m = _appFmtMoney(snap.walletBalance, { floorStars: true });
    balEl.textContent = m.fullText;
  }

  openModal('profileAvatarModal');
  syncTelegramBackButton();
};

window.closeProfileAvatarModal = function() {
  closeModal('profileAvatarModal');
  syncTelegramBackButton();
};

window.openHeaderAccountModal = async function() {
  window.hapticFeedback?.('light');
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }
  const snap = _getUserAccountSnapshot();
  const imgEl = $('hdrModalAvatarImg');
  const initEl = $('hdrModalAvatarInitial');
  if (initEl) initEl.textContent = snap.initial;
  if (imgEl && initEl) loadAvatarWithFallback(imgEl, initEl, snap.photoUrl, snap.uid);

  const nameEl = $('hdrModalFullName');
  const nameSepEl = $('hdrModalNameSep');
  const userEl = $('hdrModalUsername');
  const hintEl = $('hdrModalSubHint');
  const balEl = $('hdrModalBalance');
  const svcEl = $('hdrModalActiveService');
  const tierEl = $('hdrModalTier');
  const userText = snap.cleanUsername ? `@${snap.cleanUsername}` : (snap.uid ? `ID: ${snap.uid}` : '');
  if (nameEl) nameEl.textContent = snap.fullName;
  if (userEl) userEl.textContent = userText;
  if (nameSepEl) nameSepEl.classList.toggle('hidden', !userText);
  if (hintEl) {
    hintEl.textContent = snap.hasActiveSub
      ? _appTr(`${toEnglishDigits(snap.activeSub.days_left ?? 0)} روز باقی‌مانده`, `${snap.activeSub.days_left ?? 0} days left`)
      : _appTr('فاقد اشتراک فعال', 'No active subscription');
  }
  if (balEl) {
    const m = _appFmtMoney(snap.walletBalance, { floorStars: true });
    balEl.textContent = m.fullText;
  }
  if (svcEl) {
    if (snap.activeSub) {
      const totalGb = Number(snap.activeSub.traffic_total_gb ?? snap.activeSub.total_gb ?? 0);
      const remGb = snap.activeSub.traffic_remaining_gb !== undefined
        ? Math.max(0, Number(snap.activeSub.traffic_remaining_gb || 0))
        : Math.max(0, totalGb - Number(snap.activeSub.traffic_used_gb ?? snap.activeSub.used_gb ?? 0));
      const rem = totalGb > 0
        ? fmtTraffic(remGb, { html: false })
        : _appTr('نامحدود', 'Unlimited');
      svcEl.textContent = `${snap.activeSub.username || '—'} · ${rem}`;
    } else {
      svcEl.textContent = _appTr('بدون سرویس', 'None');
    }
  }
  if (tierEl) tierEl.textContent = snap.loyaltyName;

  const accWrap = $('hdrModalAccountsWrap');
  const accList = $('hdrModalAccountsList');
  if (accWrap && accList) {
    if (snap.accounts.length > 1) {
      accWrap.classList.remove('hidden');
      _renderSwitchableAccountsList(accList, snap.accounts, () => closeModal('headerAccountModal'));
    } else {
      accWrap.classList.add('hidden');
      accList.innerHTML = '';
    }
  }

  openModal('headerAccountModal');
  syncTelegramBackButton();
};

window.closeHeaderAccountModal = function() {
  closeModal('headerAccountModal');
  syncTelegramBackButton();
};

window.openAdvancedAccountSwitcher = function() {
  closeModal('headerAccountModal');
  const btn = $('switchAccountBtn');
  if (btn) {
    // Open the full switchAccountModal directly (with traffic transfer)
    (async () => {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('app', 'account_modals');
      }
      _bindSwitchAccountModalInner();
      const accounts = window.lastUserData?.accounts || [];
      const list = $('switchAccountList');
      if (list) _renderSwitchableAccountsList(list, accounts, () => closeModal('switchAccountModal'));
      openModal('switchAccountModal');
      syncTelegramBackButton();
    })();
  }
};

window.quickTopupFromHeaderModal = function() {
  closeModal('headerAccountModal');
  window.openTopupModal?.();
};

window.quickPrivacyFromHeaderModal = function() {
  closeModal('headerAccountModal');
  window.openPrivacyCheckModal?.();
};

window.refreshFromHeaderAccountModal = function() {
  closeModal('headerAccountModal');
  window.hapticFeedback?.('impact');
  syncUserDataWithApi(window.currentAccountId, { refresh: true });
  showToast(_appTr('اطلاعات حساب در حال بروزرسانی است...', 'Refreshing account info...'));
};

window.goToProfileFromHeaderAccountModal = function() {
  closeModal('headerAccountModal');
  switchTab('tab-profile');
};

window.jumpToProfileSetting = function(boxId, subTarget = null) {
  const layout = _readPrefLS('remna_user_profile_layout', ['tabs', 'classic'], 'tabs');
  if (layout === 'tabs' && _PROFILE_BOX_TO_TAB[boxId]) {
    _applyProfileTabToDom(_PROFILE_BOX_TO_TAB[boxId], false);
  }
  const body = $(boxId);
  if (body && body.classList.contains('hidden')) {
    toggleSettingsBox(boxId);
  }
  if (boxId === 'userBoxWalletSettings' && subTarget && typeof window.setUserAppearanceSubtab === 'function') {
    window.setUserAppearanceSubtab(subTarget);
  }
  const scrollTarget = (subTarget && $(subTarget)) || body?.closest('.settings-box') || body;
  setTimeout(() => {
    scrollTarget?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, 60);
  window.hapticFeedback?.('selection');
};

// 13. Profile Switches & Actions
function setupProfileHandlers() {
  const _bindClickOnce = (el, fn) => {
    if (!el || el.dataset.profBound === '1') return;
    el.dataset.profBound = '1';
    el.addEventListener('click', fn);
  };
  const searchInp = $('profileSettingsSearchInput');
  if (searchInp && searchInp.dataset.profBound !== '1') {
    searchInp.dataset.profBound = '1';
    searchInp.addEventListener('input', () => {
      const q = String(searchInp.value || '').trim().toLowerCase();
      const group = $('profileSettingsGroup');
      if (!group) return;
      group.querySelectorAll('.settings-box').forEach((box) => {
        const body = box.querySelector('.settings-box-body');
        const chevron = box.querySelector('.settings-box-chevron');
        if (!q) {
          box.classList.remove('hidden');
          return;
        }
        const txt = String(box.textContent || '').toLowerCase();
        const matches = txt.includes(q);
        box.classList.toggle('hidden', !matches);
        if (matches && body && body.classList.contains('hidden')) {
          body.classList.remove('hidden');
          chevron?.classList.add('rotate-180');
        }
      });
    });
  }
  _bindClickOnce($('langFaBtn'), () => changeAppLanguage('fa'));
  _bindClickOnce($('langEnBtn'), () => changeAppLanguage('en'));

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
        showToast(appliedLang === 'en' ? 'Language changed to English.' : 'زبان به فارسی تغییر یافت.', 'success');
        await syncUserDataWithApi(window.currentAccountId, { refresh: true });
        if (typeof window.applyAppLocale === 'function') {
          try { window.applyAppLocale(appliedLang); } catch (_) {}
        }
        if (isTabVisible('tab-reports')) {
          if (window.cachedPeakHoursSub && typeof window.updateUserPeakHoursView === 'function') {
            try { window.updateUserPeakHoursView(window.cachedPeakHoursSub); } catch (_) {}
          }
          _syncReportsTabIfDirty(true);
        } else {
          _dirtyTabs.reports = true;
        }
      } else {
        showToast(window.t ? window.t('lang_save_error', 'خطا در ذخیره تنظیمات زبان.') : 'خطا در ذخیره تنظیمات زبان.', 'error');
      }
    } catch (e) {
      showToast(window.t ? window.t('lang_save_error', 'خطا در ذخیره تنظیمات زبان.') : 'خطا در ذخیره تنظیمات زبان.', 'error');
    }
  }

  _bindClickOnce($('copyProfileIdBtn'), () => {
    const idVal = $('profileTelegramId')?.innerText;
    if (idVal && idVal !== '--') {
      copyToClipboard(idVal, _appTr('📋 شناسه عددی تلگرام در کلیپ‌بورد کپی شد.', '📋 Telegram ID copied to clipboard.'), 'success', $('copyProfileIdBtn'));
    }
  });

  _bindClickOnce($('copyProfileRefBtn'), () => {
    const refVal = $('profileRefCode')?.innerText;
    if (refVal && refVal !== '--') {
      copyToClipboard(refVal, _appTr('📋 کد معرف در کلیپ‌بورد کپی شد.', '📋 Referral code copied to clipboard.'), 'success', $('copyProfileRefBtn'));
    }
  });

  _bindClickOnce($('gotoShopFromWallet'), () => {
    const shopNav = document.querySelector('.nav-btn[data-tab="tab-shop"]');
    shopNav?.click();
  });

  // Referral Link Copy & Share Actions
  _bindClickOnce($('copyReferralLinkBtn'), async () => {
    const link = $('profileReferralLinkInput')?.value || '';
    if (link && !link.includes('در حال') && !link.includes('Loading')) {
      await copyToClipboard(link, _appTr('📋 لینک اختصاصی دعوت با موفقیت کپی شد.', '📋 Referral link copied to clipboard.'), 'success', $('copyReferralLinkBtn'));
    }
  });

  _bindClickOnce($('shareReferralLinkBtn'), () => {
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

  _bindClickOnce($('copyReferralPromoBtn'), async () => {
    const link = $('profileReferralLinkInput')?.value || '';
    if (!link || link.includes('در حال') || link.includes('Loading')) return;
    const lastData = window.lastUserData || {};
    const storeTitle = lastData.store_name || (lastData.bot_username ? `@${lastData.bot_username}` : 'VPN');
    const hasTrial = Boolean(lastData.trial_enabled);
    const promoText = _appIsEn()
      ? [
          `🚀 Fast & stable internet with ${storeTitle}`,
          hasTrial ? '🎁 Claim a free trial right after joining!' : '⚡ Instant activation + live traffic dashboard',
          `🔗 Start now: ${link}`,
        ].join('\n')
      : [
          `🚀 اینترنت آزاد، پرسرعت و پایدار با ${storeTitle}`,
          hasTrial ? '🎁 همین الان تست رایگان دریافت کن!' : '⚡ تحویل آنی + پنل مدیریت حرفه‌ای مصرف',
          `🔗 لینک عضویت اختصاصی:\n${link}`,
        ].join('\n');
    await copyToClipboard(
      promoText,
      _appTr('✅ متن تبلیغاتی آماده با لینک شما کپی شد.', '✅ Ready promo message copied with your invite link.'),
      'success',
      $('copyReferralPromoBtn'),
    );
  });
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
window._appFmtMoney = _appFmtMoney;

function renderWalletAndShopCurrency(data = window.lastUserData) {
  const user = data?.user || {};
  const walletEl = $('shopWalletBalance');
  const shopBalAmt = $('shopWalletBalanceAmount');
  const shopBalUnit = $('shopWalletBalanceUnit');
  const walletTabBal = $('walletTabBalance');
  const rawBal = Number(user.wallet_balance || 0);
  const balDisp = _appFmtMoney(rawBal, { floorStars: true });
  if (walletEl) walletEl.innerText = _appIsEn() ? `Balance: ${balDisp.fullText}` : `موجودی: ${balDisp.fullText}`;
  if (shopBalAmt) {
    const prevShopBal = Number(shopBalAmt.dataset.prevBalPop);
    shopBalAmt.innerText = balDisp.valueText;
    if (Number.isFinite(rawBal)) {
      if (Number.isFinite(prevShopBal) && rawBal > prevShopBal && typeof triggerMicroAnim === 'function') {
        triggerMicroAnim(shopBalAmt, 'value-pop', 480);
      }
      shopBalAmt.dataset.prevBalPop = String(rawBal);
    }
  }
  if (shopBalUnit) shopBalUnit.innerText = balDisp.unit;
  if (walletTabBal) {
    const prevTabBal = Number(walletTabBal.dataset.prevBalPop);
    walletTabBal.innerText = balDisp.fullText;
    if (Number.isFinite(rawBal)) {
      if (Number.isFinite(prevTabBal) && rawBal > prevTabBal && typeof triggerMicroAnim === 'function') {
        triggerMicroAnim(walletTabBal, 'value-pop', 480);
      }
      walletTabBal.dataset.prevBalPop = String(rawBal);
    }
  }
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
  const refCommissionPct = Math.max(0, Math.min(50, Number(data?.referral_effective_commission_percent ?? data?.referral_commission_percent ?? 0)));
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

  safeStep('squadMaintenanceNotice', () => {
    window.renderSquadMaintenanceBanner?.(data.squad_maintenance_notice);
  });
  safeStep('trafficTransferOptions', () => {
    window.syncTrafficTransferOptions?.();
  });

  // --- PHASE 1: Core User Identity & Top Header (DB Data) ---
  safeStep('identityAndHeader', () => {
    const isEn = _appIsEn();
    const avatarEl = $('headerUserAvatarInitial') || $('headerUserAvatar');
    if (avatarEl && (user.first_name || user.username)) {
      avatarEl.innerText = (user.first_name || user.username || 'U')[0].toUpperCase();
    }

    const usernameEl = $('headerUsername');
    if (usernameEl) {
      usernameEl.innerText = sub?.username || user.full_name || user.username || user.first_name || _appTr('کاربر', 'User');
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

    const tgFullName = tgUser
      ? [tgUser.first_name, tgUser.last_name].filter(Boolean).join(' ').trim()
      : '';
    const userDisplayName = user.full_name || tgFullName || user.first_name || sub?.username || user.username || _appTr('کاربر گرامی', 'Valued User');
    if (profName) profName.innerText = userDisplayName;
    const cleanUsername = user.username ? String(user.username).replace(/^@+/, '') : '';
    if (profUser) profUser.innerText = cleanUsername ? `@${cleanUsername}` : `${_appTr('شناسه:', 'ID:')} ${user.id || ''}`;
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
    const profEmail = $('profileEmail');
    const profEmailVal = typeof user.email === 'string' ? user.email.trim() : '';
    if (profEmail) {
      if (profEmailVal) {
        profEmail.dataset.empty = '0';
        profEmail.className = 't-main font-bold font-sans truncate max-w-[190px] select-all';
        profEmail.innerText = profEmailVal;
      } else {
        profEmail.dataset.empty = '1';
        profEmail.className = 't-muted font-medium font-sans truncate max-w-[190px]';
        profEmail.innerText = _appTr('ثبت‌نشده', 'Not set');
      }
    }
    const profEmailEditor = $('profileEmailEditor');
    const profEmailInput = $('profileEmailInput');
    if (profEmailInput && (!profEmailEditor || profEmailEditor.classList.contains('hidden'))) {
      profEmailInput.value = profEmailVal;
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
      const formattedBday = hasBirthDate
        ? (typeof window.formatBirthDateForDisplay === 'function' ? window.formatBirthDateForDisplay(user.birth_date, isEn) : toEnglishDigits(user.birth_date))
        : _appTr('ثبت‌نشده', 'Not set');
      profBirth.innerText = formattedBday;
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
        bdayBtn.innerHTML = typeof uiIcon === 'function' ? uiIcon('edit', 'w-3.5 h-3.5 shrink-0') : '<span>✏️</span>';
        bdayBtn.title = _appTr('ثبت تاریخ تولد', 'Set birth date');
      }
    }
    renderDashboardBirthdayCountdown(user);

    const hasActiveSub = Boolean(sub && data.has_active_sub && (sub.status === 'ACTIVE' || !sub.status));
    if (profStatusBadge) {
      if (hasActiveSub) {
        profStatusBadge.innerHTML = `<span class="inline-flex items-center gap-1.5"><span class="relative flex h-2 w-2 shrink-0"><span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span><span class="relative inline-flex rounded-full h-2 w-2 bg-emerald-500 shadow-sm"></span></span><span>${_appTr('کاربر فعال', 'Active User')}</span></span>`;
        profStatusBadge.className = 'profile-badge-live px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-transparent text-emerald-600 dark:text-emerald-400 border border-emerald-500/45 inline-flex items-center gap-1.5';
      } else {
        profStatusBadge.innerHTML = `<span class="inline-flex items-center gap-1.5"><span class="w-2 h-2 rounded-full bg-amber-500 inline-block shadow-sm"></span><span>${_appTr('بدون سرویس فعال', 'No Active Plan')}</span></span>`;
        profStatusBadge.className = 'px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-transparent text-amber-600 dark:text-amber-400 border border-amber-500/40 inline-flex items-center gap-1.5';
      }
    }

    if (profAuthBadge) {
      if (hasPhone) {
        profAuthBadge.innerHTML = `<span class="inline-flex items-center gap-1.5"><img src="/static/img/icons/shield.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" width="14" height="14" alt="" /><span>${_appTr('حساب تأییدشده', 'Verified Account')}</span></span>`;
        profAuthBadge.className = 'profile-badge-live px-2.5 py-0.5 rounded-full text-[10.5px] font-bold bg-transparent text-emerald-600 dark:text-emerald-400 border border-emerald-500/45 inline-flex items-center gap-1.5 transition';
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
    if (typeof window.renderProfileBadges === 'function') {
      window.renderProfileBadges(data);
    }

    // Account Switcher Button Visibility
    const switchBtn = $('switchAccountBtn');
    const accounts = data.accounts || [];
    if (switchBtn) {
      if (accounts.length > 1) {
        switchBtn.classList.remove('hidden');
      } else {
        switchBtn.classList.add('hidden');
      }
    }
    if (usernameEl) {
      usernameEl.classList.remove('cursor-pointer', 'hover:text-blue-200');
      usernameEl.onclick = null;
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

    const resellerCard = $('profileResellerCard');
    if (resellerCard) {
      if (user.is_reseller) {
        resellerCard.classList.remove('hidden');
        const rDisc = Number(user.reseller_discount_pct || 0);
        const rStats = user.reseller_stats || {};
        const rBrand = String(user.reseller_brand_name || '').trim();
        const rBadge = $('resellerDiscountBadge');
        if (rBadge) {
          rBadge.innerHTML = _appIsEn()
            ? `<span class="font-sans font-bold num-bidi" dir="ltr">${toEnglishDigits(rDisc)}%</span> OFF`
            : `<span class="font-sans font-bold num-bidi" dir="ltr">${toEnglishDigits(rDisc)}%</span> تخفیف`;
        }
        const rBrandPill = $('resellerBrandPill');
        if (rBrandPill) {
          if (rBrand) {
            rBrandPill.textContent = rBrand;
            rBrandPill.classList.remove('hidden');
          } else {
            rBrandPill.classList.add('hidden');
          }
        }
        const rBrandInp = $('resellerBrandInput');
        if (rBrandInp && !rBrandInp.matches?.(':focus')) rBrandInp.value = rBrand;
        if ($('resellerStatAccounts')) $('resellerStatAccounts').textContent = String(Number(rStats.accounts_count ?? accounts.length ?? 0));
        if ($('resellerStatUsers')) $('resellerStatUsers').textContent = String(Number(rStats.registered_users_count ?? user.referrals_count ?? 0));
        if ($('resellerStatOrders')) $('resellerStatOrders').textContent = String(Number(rStats.orders_count ?? 0));
        if ($('resellerStatSavings')) $('resellerStatSavings').textContent = Number(rStats.estimated_savings || 0).toLocaleString('en-US');
        if ($('resellerCalcRateLabel')) $('resellerCalcRateLabel').textContent = `${rDisc}%`;
        _bindResellerCalculator(rDisc);
        _renderResellerManageList();
      } else {
        resellerCard.classList.add('hidden');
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
          silver: 'text-sky-600 dark:text-sky-300 font-black tracking-tight',
          gold: 'text-amber-500 dark:text-amber-400',
          platinum: 'text-cyan-600 dark:text-cyan-400',
          ruby: 'text-purple-600 dark:text-purple-400',
          emerald: 'text-emerald-600 dark:text-emerald-400',
          diamond: 'text-amber-500 dark:text-amber-300'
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
          if (progBar) {
            progBar.style.width = `${pct}%`;
            progBar.classList.toggle('shimmer-bar', Number(pct) > 0);
          }
        } else {
          if (nextText) nextText.innerText = _appTr('بالاترین سطح باشگاه مشتریان 🎉', 'Top Loyalty Club Tier Reached 🎉');
          if (progPct) progPct.innerText = '100%';
          if (progBar) {
            progBar.style.width = '100%';
            progBar.classList.add('shimmer-bar');
          }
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
    const partnerData = data.referral_partner || null;
    const refCommissionPct = Math.max(0, Math.min(50, Number(data.referral_effective_commission_percent ?? data.referral_commission_percent ?? 0)));
    const refRenewCommission = Boolean(data.referral_renew_commission_enabled);
    if (refCountEl) {
      refCountEl.innerHTML = `<span class="font-sans font-bold">${toEnglishDigits(refCount)}</span> <span class="font-sans">${_appTr('نفر', refCount === 1 ? 'user' : 'users')}</span>`;
    }
    if (refRewardTotalEl) refRewardTotalEl.innerText = `${toEnglishDigits(refEarnedGb)}`;

    renderReferralCommissionStat(data);
    renderProfileCompletion(data);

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
      const giftIco = uiIcon('gift', 'w-3.5 h-3.5 shrink-0 inline-block align-middle');
      const coinIco = uiIcon('coins', 'w-3.5 h-3.5 shrink-0 inline-block align-middle');
      if (refCommissionPct > 0 && refRewardGb > 0) {
        refRewardBadge.innerHTML = isEn
          ? `${giftIco}<span>${rewardTrafficText} + <span dir="ltr" class="inline-block font-sans num-bidi">${toEnglishDigits(refCommissionPct)}%</span> commission / invite</span>`
          : `${giftIco}<span>${toEnglishDigits(refRewardGb)} گیگ + <span dir="ltr" class="inline-block font-sans num-bidi">${toEnglishDigits(refCommissionPct)}%</span> پورسانت به ازای دعوت</span>`;
      } else if (refCommissionPct > 0) {
        refRewardBadge.innerHTML = isEn
          ? `${coinIco}<span><span dir="ltr" class="inline-block font-sans num-bidi">${toEnglishDigits(refCommissionPct)}%</span> cash commission per invite</span>`
          : `${coinIco}<span><span dir="ltr" class="inline-block font-sans num-bidi">${toEnglishDigits(refCommissionPct)}%</span> پورسانت نقدی به ازای هر دعوت</span>`;
      } else {
        refRewardBadge.innerHTML = isEn
          ? `${giftIco}<span>${rewardTrafficText} gift per invite</span>`
          : `${giftIco}<span>${toEnglishDigits(refRewardGb)} گیگابایت هدیه به ازای هر دعوت</span>`;
      }
    }

    if (refNoteEl) {
      const safeScope = escapeHtml(commissionScopeText);
      const pctHtml = `<span dir="ltr" class="inline-block font-sans num-bidi font-bold">${toEnglishDigits(refCommissionPct)}%</span>`;
      const notePrefix = isEn ? '<b>Note:</b> ' : '<b>نکته مهم:</b> ';
      if (refCommissionPct > 0 && refRewardGb > 0) {
        refNoteEl.innerHTML = isEn
          ? `${notePrefix}Invite friends! Once they purchase a plan, you receive ${rewardTrafficText} bonus traffic plus ${pctHtml} cash commission from ${safeScope}.`
          : `${notePrefix}با دعوت هر دوست، پس از خرید موفق اشتراک، ${toEnglishDigits(refRewardGb)} گیگابایت ترافیک هدیه و ${pctHtml} پورسانت نقدی از ${safeScope} به حساب شما واریز می‌شود.`;
      } else if (refCommissionPct > 0) {
        refNoteEl.innerHTML = isEn
          ? `${notePrefix}Invite a friend and earn ${pctHtml} cash commission directly in your wallet from ${safeScope}.`
          : `${notePrefix}با دعوت هر دوست، ${pctHtml} پورسانت نقدی از ${safeScope} مستقیم به کیف پول شما واریز می‌شود.`;
      } else {
        refNoteEl.innerHTML = isEn
          ? `${notePrefix}Referral traffic rewards (${rewardTrafficText}) are credited once your invited friend completes their <b>first purchase</b>.`
          : `${notePrefix}با دعوت هر دوست، پس از <b>اولین خرید</b> اشتراک، ${toEnglishDigits(refRewardGb)} گیگابایت ترافیک هدیه به اکانت شما اضافه می‌شود.`;
      }
    }

    const partnerBox = document.getElementById('profilePartnerProgramBox');
    if (partnerBox) {
      if (partnerData && partnerData.enabled) {
        partnerBox.classList.remove('hidden');
        const curLbl = document.getElementById('profilePartnerCurrentLabel');
        const pctBadge = document.getElementById('profilePartnerPctBadge');
        const progBar = document.getElementById('profilePartnerProgressBar');
        const progTxt = document.getElementById('profilePartnerProgressText');
        const tiersGrid = document.getElementById('profilePartnerTiersGrid');

        const curTier = partnerData.current_tier;
        const nxtTier = partnerData.next_tier;
        const effPct = Number(partnerData.effective_commission_percent ?? refCommissionPct ?? 0);
        const qInv = Number(partnerData.qualified_invites ?? 0);
        const pPct = Math.max(0, Math.min(100, Number(partnerData.progress_pct ?? 0)));

        if (curLbl) {
          curLbl.innerText = curTier
            ? `${curTier.icon || ''} ${curTier.name || ''}`.trim()
            : _appTr('برنامه همکاری در فروش (سطح پایه)', 'Affiliate Partner Program');
        }
        if (pctBadge) {
          pctBadge.innerText = isEn ? `${toEnglishDigits(effPct)}%` : `%${toEnglishDigits(effPct)}`;
        }
        if (progBar) progBar.style.width = `${pPct}%`;
        if (progTxt) {
          if (nxtTier) {
            const rem = Number(partnerData.remaining_invites ?? 0);
            const qualLabel = partnerData.only_paying
              ? _appTr('خریدار معرفی‌شده', 'paying invites')
              : _appTr('دعوت موفق', 'invites');
            progTxt.innerHTML = isEn
              ? `<span class="font-sans">${toEnglishDigits(qInv)} / ${toEnglishDigits(nxtTier.min_invites)}</span> ${qualLabel} — <span class="font-sans font-bold">${toEnglishDigits(rem)}</span> more for ${escapeHtml(nxtTier.icon || '')} <b>${escapeHtml(nxtTier.name || '')} (${toEnglishDigits(nxtTier.commission_pct)}%)</b>`
              : `<span class="font-sans font-bold">${toEnglishDigits(qInv)} از ${toEnglishDigits(nxtTier.min_invites)}</span> ${qualLabel} — <span class="font-sans font-bold">${toEnglishDigits(rem)}</span> نفر مانده تا ${escapeHtml(nxtTier.icon || '')} <b>${escapeHtml(nxtTier.name || '')} (<span dir="ltr" class="inline-block font-sans">%${toEnglishDigits(nxtTier.commission_pct)}</span>)</b>`;
          } else {
            progTxt.innerText = _appTr('تبریک! به بالاترین سطح همکاری رسیده‌اید.', 'Congrats! Highest partner level unlocked.');
          }
        }
        if (tiersGrid) {
          const tiersList = Array.isArray(partnerData.tiers) ? partnerData.tiers : [];
          tiersGrid.innerHTML = tiersList.map((tier) => {
            const cls = tier.is_current
              ? 'text-emerald-600 dark:text-emerald-300 font-extrabold'
              : (tier.unlocked ? 't-main font-bold' : 't-muted opacity-80');
            const activeBadge = tier.is_current
              ? `<span class="text-[10px] font-bold text-emerald-600 dark:text-emerald-300">${_appTr('(فعلی)', '(Current)')}</span>`
              : '';
            const rightSpecHtml = isEn
              ? `<span class="text-[11px] font-sans num-bidi shrink-0" dir="ltr">+${toEnglishDigits(tier.min_invites)} → <b>${toEnglishDigits(tier.commission_pct)}%</b></span>`
              : `<span class="text-[11px] font-sans shrink-0 inline-flex items-center gap-1" dir="rtl"><span dir="ltr" class="font-bold num-bidi">+${toEnglishDigits(tier.min_invites)}</span><span>کاربر ←</span><b dir="ltr" class="num-bidi">%${toEnglishDigits(tier.commission_pct)}</b></span>`;
            return `<div class="py-1.5 flex items-center justify-between gap-2 ${cls}">
              <span class="text-[11px] flex items-center gap-1 min-w-0 truncate">${escapeHtml(tier.icon || '')} <span>${escapeHtml(tier.name || '')}</span> ${activeBadge}</span>
              ${rightSpecHtml}
            </div>`;
          }).join('');
        }
        const dailyStrip = document.getElementById('profilePartnerDailyStrip');
        if (dailyStrip) {
          const todayComm = Number(partnerData.today_commission ?? 0);
          const recentList = Array.isArray(partnerData.recent_commissions) ? partnerData.recent_commissions : [];
          if (todayComm > 0 || recentList.length > 0) {
            dailyStrip.classList.remove('hidden');
            const todayLbl = document.getElementById('profilePartnerTodayLabel');
            const todayAmtEl = document.getElementById('profilePartnerTodayAmount');
            const recentEl = document.getElementById('profilePartnerRecentList');
            if (todayLbl) todayLbl.innerText = _appTr('پورسانت امروز:', 'Today Commission:');
            if (todayAmtEl) {
              todayAmtEl.innerText = typeof fmtMoney === 'function'
                ? fmtMoney(todayComm)
                : `${toEnglishDigits(todayComm)} ${_appTr('تومان', 'Toman')}`;
            }
            if (recentEl) {
              recentEl.innerHTML = recentList.slice(0, 3).map((rc) => {
                const amtTxt = typeof fmtMoney === 'function'
                  ? `+${fmtMoney(Number(rc.amount || 0))}`
                  : `+${toEnglishDigits(rc.amount || 0)} ${_appTr('تومان', 'Toman')}`;
                const dtTxt = toEnglishDigits(rc.created_at_jalali || rc.reference || '');
                return `<div class="flex items-center justify-between gap-2 t-muted">
                  <span dir="ltr" class="font-sans num-bidi truncate">${escapeHtml(dtTxt)}</span>
                  <span dir="ltr" class="font-sans font-bold t-success num-bidi shrink-0">${escapeHtml(amtTxt)}</span>
                </div>`;
              }).join('');
            }
          } else {
            dailyStrip.classList.add('hidden');
          }
        }
        const funnelBar = document.getElementById('profilePartnerFunnelBar');
        if (funnelBar) {
          const totInv = Number(partnerData.total_invites ?? 0);
          const convPct = Number(partnerData.conversion_pct ?? 0);
          const recentRefs = Array.isArray(partnerData.recent_referrals) ? partnerData.recent_referrals : [];
          if (totInv > 0 || recentRefs.length > 0) {
            funnelBar.classList.remove('hidden');
            const fLbl = document.getElementById('profilePartnerFunnelLabel');
            const convBadge = document.getElementById('profilePartnerConversionBadge');
            const refListEl = document.getElementById('profilePartnerRecentReferrals');
            if (fLbl) {
              fLbl.innerText = isEn
                ? `Funnel: ${toEnglishDigits(qInv)} / ${toEnglishDigits(totInv)} paying`
                : `قیف تبدیل: ${toEnglishDigits(qInv)} خریدار از ${toEnglishDigits(totInv)} دعوت`;
            }
            if (convBadge) {
              convBadge.innerText = isEn ? `${toEnglishDigits(convPct)}%` : `%${toEnglishDigits(convPct)}`;
            }
            if (refListEl) {
              refListEl.innerHTML = recentRefs.slice(0, 5).map((rf) => {
                const badgeCls = rf.is_qualified ? 't-success' : 't-muted';
                const statusTxt = rf.is_qualified
                  ? _appTr('تاییدشده ✅', 'Paid ✅')
                  : _appTr('در انتظار خرید ⏳', 'Pending ⏳');
                return `<div class="flex items-center justify-between gap-2">
                  <span class="${badgeCls} font-medium shrink-0">${statusTxt}</span>
                  <span class="t-main font-sans num-bidi truncate" dir="ltr">${escapeHtml(rf.label || '')}</span>
                </div>`;
              }).join('');
            }
          } else {
            funnelBar.classList.add('hidden');
          }
        }
      } else {
        partnerBox.classList.add('hidden');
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
      { id: 'settingToggleAutoRenewShortage', key: 'auto_renew_shortage_notify', defaultVal: true },
      { id: 'settingToggleSilentBotAlerts', key: 'silent_bot_alerts', defaultVal: false },
    ];

    togglesMap.forEach(({ id, key, defaultVal }) => {
      const el = $(id);
      if (!el) return;
      const val = (settings[key] !== undefined) ? Boolean(settings[key]) : defaultVal;
      el.checked = val;

      el.onchange = async () => {
        const newVal = el.checked;
        if (key === 'clean_reports') {
          _syncCleanScopesDisabledState(newVal);
        }
        try {
          const res = await window.api.saveSetting(key, newVal);
          if (res && res.ok) {
            showToast(_appTr('تنظیمات با موفقیت ذخیره شد.', 'Settings saved successfully.'));
            hapticFeedback('success');
          } else {
            el.checked = !newVal;
            if (key === 'clean_reports') _syncCleanScopesDisabledState(!newVal);
            showToast(_appTr('خطا در ذخیره تنظیمات', 'Failed to save settings'));
          }
        } catch (e) {
          el.checked = !newVal;
          if (key === 'clean_reports') _syncCleanScopesDisabledState(!newVal);
          showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'));
        }
      };
    });

    const cleanScopesBox = $('cleanReportsScopesBox');
    const cleanScopeInputs = cleanScopesBox ? Array.from(cleanScopesBox.querySelectorAll('[data-clean-scope]')) : [];
    const _syncCleanScopesDisabledState = (masterOn) => {
      if (!cleanScopesBox) return;
      cleanScopesBox.classList.toggle('opacity-50', !masterOn);
      cleanScopesBox.classList.toggle('pointer-events-none', !masterOn);
      cleanScopeInputs.forEach(inp => { inp.disabled = !masterOn; });
    };
    const savedScopes = (settings.clean_scopes && typeof settings.clean_scopes === 'object') ? settings.clean_scopes : {};
    cleanScopeInputs.forEach(inp => {
      const sk = inp.getAttribute('data-clean-scope');
      inp.checked = savedScopes[sk] !== undefined ? Boolean(savedScopes[sk]) : true;
      inp.onchange = async () => {
        const nv = inp.checked;
        try {
          const res = await window.api.saveSetting(`clean_scope_${sk}`, nv);
          if (res && res.ok) {
            showToast(_appTr('تنظیمات با موفقیت ذخیره شد.', 'Settings saved successfully.'));
            hapticFeedback('success');
            if (typeof triggerMicroAnim === 'function') {
              triggerMicroAnim(inp.closest('label'), 'copy-ripple', 480);
            }
          } else {
            inp.checked = !nv;
            showToast(_appTr('خطا در ذخیره تنظیمات', 'Failed to save settings'));
          }
        } catch (_) {
          inp.checked = !nv;
          showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'));
        }
      };
    });
    _syncCleanScopesDisabledState(settings.clean_reports !== false);

    // Auto-Renew Toggle Wiring
    const autoRenewToggle = $('settingToggleAutoRenew');
    const autoRenewVal = Boolean(user.auto_renew);
    if (autoRenewToggle) autoRenewToggle.checked = autoRenewVal;

    const handleAutoRenewChange = async (newVal, sourceEl, accountId = null) => {
      try {
        const res = await window.api.setAutoRenew(newVal, accountId);
        if (res && res.ok) {
          showToast(res.message || (newVal ? _appTr('تمدید خودکار فعال شد.', 'Auto-renew enabled.') : _appTr('تمدید خودکار غیرفعال شد.', 'Auto-renew disabled.')), 'success');
          hapticFeedback('success');
          const mToggle = $('modalExpiryAutoRenewSwitch');
          if (accountId) {
            const actSub = window.lastUserData?.active_sub;
            if (actSub && String(actSub.id) === String(accountId)) actSub.auto_renew = newVal;
            const listItem = (window.lastUserData?.accounts || []).find(a => String(a.id) === String(accountId));
            if (listItem) listItem.auto_renew = newVal;
            if (mToggle) mToggle.checked = newVal;
          } else {
            if (autoRenewToggle) autoRenewToggle.checked = newVal;
            user.auto_renew = newVal;
          }
        } else {
          sourceEl.checked = !newVal;
          showToast(_appTr('خطا در تغییر وضعیت تمدید خودکار', 'Failed to update auto-renew setting'), 'error');
        }
      } catch (e) {
        sourceEl.checked = !newVal;
        showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'), 'error');
      }
    };
    window._handleAutoRenewChange = handleAutoRenewChange;
    window.syncModalExpiryAutoRenewState = function () {
      const mToggle = $('modalExpiryAutoRenewSwitch');
      const curUser = window.lastUserData?.user;
      const actSub = window.lastUserData?.active_sub;
      if (!mToggle) return;
      if (actSub && typeof actSub.auto_renew === 'boolean') {
        mToggle.checked = actSub.auto_renew;
      } else if (curUser) {
        mToggle.checked = Boolean(curUser.auto_renew);
      }
      if (!mToggle.dataset.autoRenewBound) {
        mToggle.dataset.autoRenewBound = '1';
        mToggle.onchange = () => {
          const targetAccId = window.lastUserData?.active_sub?.id || window.currentAccountId || null;
          window._handleAutoRenewChange?.(mToggle.checked, mToggle, targetAccId);
        };
      }
    };

    if (autoRenewToggle) {
      autoRenewToggle.onchange = () => handleAutoRenewChange(autoRenewToggle.checked, autoRenewToggle, null);
    }
    window.syncModalExpiryAutoRenewState();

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
            showToast(_appIsEn() ? `Usage alert threshold set to ${val}%.` : `درصد هشدار مصرف روی ${val}% تنظیم شد.`);
            hapticFeedback('success');
          } else {
            showToast(_appTr('خطا در ذخیره تنظیمات', 'Failed to save settings'));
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
            showToast(_appIsEn() ? `Expiry alert threshold set to ${val} day${val === 1 ? '' : 's'}.` : `مهلت هشدار انقضا روی ${val} روز تنظیم شد.`);
            hapticFeedback('success');
          } else {
            showToast(_appTr('خطا در ذخیره تنظیمات', 'Failed to save settings'));
          }
        } catch (e) {
          showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'));
        }
      };
    }

    updateAlertSubtexts(settings.traffic_percent || 80, settings.expire_days || 3);

    // Per-Account Custom Alert Thresholds (Compact single-line rows, preset picker triggers)
    const perAccBox = $('perAccountAlertsBox');
    if (perAccBox) {
      const accList = Array.isArray(data.accounts) ? data.accounts : [];
      const accMap = (settings.account_alerts && typeof settings.account_alerts === 'object') ? settings.account_alerts : {};
      const globTp = settings.traffic_percent || 80;
      const globEd = settings.expire_days || 3;
      if (!accList.length) {
        perAccBox.innerHTML = `<div class="text-[11px] t-muted text-center py-1">${_appTr('اشتراکی برای تنظیم اختصاصی یافت نشد.', 'No subscriptions available for per-account overrides.')}</div>`;
      } else {
        perAccBox.innerHTML = accList.map((acc) => {
          const aid = String(acc.id || '');
          const ov = accMap[aid] || {};
          const tpVal = ov.traffic_percent !== undefined ? ov.traffic_percent : globTp;
          const edVal = ov.expire_days !== undefined ? ov.expire_days : globEd;
          const tpText = _appIsEn() ? `Data ${toEnglishDigits(tpVal)}%` : `حجم ${toEnglishDigits(tpVal)}%`;
          const edText = _appIsEn() ? `Exp ${toEnglishDigits(edVal)}d` : `انقضا ${toEnglishDigits(edVal)} روز`;
          return `
            <div class="flex items-center justify-between gap-2 py-1.5 border-t border-card-border first:border-t-0 first:pt-0 text-[11px]">
              <div class="flex items-center gap-1.5 shrink-0">
                <button type="button" data-act="openAlertPickerModal" data-arg="per_traffic:${escapeHtml(aid)}" class="px-2 py-1 rounded-lg border border-card-border bg-transparent hover:border-cyan-500/50 t-accent font-sans font-bold transition active:scale-95 whitespace-nowrap">
                  ${escapeHtml(tpText)}
                </button>
                <button type="button" data-act="openAlertPickerModal" data-arg="per_expire:${escapeHtml(aid)}" class="px-2 py-1 rounded-lg border border-card-border bg-transparent hover:border-amber-500/50 t-warn font-sans font-bold transition active:scale-95 whitespace-nowrap">
                  ${escapeHtml(edText)}
                </button>
              </div>
              <span class="font-bold t-main font-sans truncate min-w-0 flex-1 text-left" dir="ltr">${escapeHtml(acc.username || aid)}</span>
            </div>`;
        }).join('');
      }
    }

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

    // Wallet Card Graphic/Classic View & Sound Toggle Sync
    const soundToggle = $('settingToggleSoundFx');
    if (soundToggle) {
      soundToggle.checked = localStorage.getItem('user_sound_fx_disabled') !== '1';
    }
    const isGraphicWallet = localStorage.getItem('user_wallet_card_view') !== 'classic';
    const walletViewToggle = $('settingToggleWalletCardView');
    if (walletViewToggle) walletViewToggle.checked = isGraphicWallet;
    if (window.toggleWalletCardView) {
      window.toggleWalletCardView(isGraphicWallet, false);
    }
    _syncUserPersonalizationFromServer(settings);
    _syncUserAppearanceControls();
    window.ensureIconPackObserver?.();
  });

  // --- PHASE 4: Wallet Transactions History (DB Data) ---
  safeStep('transactions', () => {
    if (data.transactions_loaded !== false && Array.isArray(data.transactions)) {
      _lazyHydrated.transactions = true;
    } else if ((!Array.isArray(data.transactions) || data.transactions.length === 0) && Array.isArray(window.lastUserData?.transactions) && _lazyHydrated.transactions) {
      data.transactions = window.lastUserData.transactions;
    }
    if (isTabVisible('tab-wallet')) {
      _dirtyTabs.wallet = false;
      if (typeof window.renderWalletTransactions === 'function' && (data.transactions_loaded !== false || _lazyHydrated.transactions)) {
        window.renderWalletTransactions(data.transactions || []);
      }
    } else {
      _dirtyTabs.wallet = true;
    }
  });

  // --- PHASE 5: Active Subscription Gauge & Connection Link (Panel Data) ---
  safeStep('subscriptionAndGauge', () => {
    const hasActiveSub = Boolean(sub && data.has_active_sub && (sub.status === 'ACTIVE' || !sub.status));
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

      const gaugeMode = _readPrefLS('user_gauge_mode', ['remaining', 'used'], 'remaining');
      const isUsedMode = gaugeMode === 'used';
      const unitFmt = _readPrefLS('user_unit_format', ['auto', 'gb_only'], 'auto');
      const dateFmt = _readPrefLS('user_date_format', ['days_first', 'date_first'], 'days_first');

      const gTopLabel = $('dashboardGaugeTopLabel');
      if (gTopLabel) gTopLabel.innerText = isUsedMode ? _appTr('مصرف‌شده', 'Used') : _appTr('مانده', 'Left');
      const gMainLabel = $('dashboardGaugeLabel');
      if (gMainLabel) gMainLabel.innerText = isUsedMode ? _appTr('مصرف‌شده', 'Used') : _appTr('باقی‌مانده', 'Remaining');

      const remainEl = $('dashboardRemainingTraffic');
      if (remainEl) {
        const rawMetric = isUsedMode ? (sub.traffic_used_gb ?? 0) : sub.traffic_remaining_gb;
        const metricNum = (rawMetric === null || rawMetric === undefined || rawMetric === 'نامحدود' || rawMetric === 'Unlimited')
          ? NaN
          : parseFloat(toEnglishDigits(rawMetric));
        const modeSig = `${gaugeMode}:${unitFmt}`;
        if (remainEl.dataset.prefSig !== modeSig) {
          remainEl.dataset.prefSig = modeSig;
          remainEl.innerText = fmtTraffic(rawMetric, { html: false });
        } else if (Number.isFinite(metricNum) && typeof animateCountUpOnce === 'function') {
          animateCountUpOnce(remainEl, metricNum, (val) => fmtTraffic(val, { html: false }), {
            duration: 650,
            decimals: metricNum % 1 !== 0 ? 2 : 0,
          });
        } else {
          remainEl.innerText = fmtTraffic(rawMetric, { html: false });
        }
      }

      const rawRemPct = Math.round(sub.percent_remaining ?? 100);
      const isUnlimTraffic = sub.traffic_total_gb === 'نامحدود' || sub.traffic_total_gb === 'Unlimited';
      const displayPct = isUsedMode ? (isUnlimTraffic ? 0 : Math.max(0, Math.min(100, 100 - rawRemPct))) : Math.max(0, Math.min(100, rawRemPct));
      const pctEl = $('dashboardPercentRemaining');
      if (pctEl) {
        if (pctEl.dataset.gaugeModeSig !== gaugeMode) {
          pctEl.dataset.gaugeModeSig = gaugeMode;
          pctEl.innerText = `${toEnglishDigits(displayPct)}%`;
        } else if (typeof animateCountUpOnce === 'function') {
          animateCountUpOnce(pctEl, displayPct, (val) => `${toEnglishDigits(Math.round(val))}%`, { duration: 650 });
        } else {
          pctEl.innerText = `${toEnglishDigits(displayPct)}%`;
        }
      }

      const pillEl = $('dashboardUsagePill');
      if (pillEl) pillEl.innerText = `${fmtTraffic(sub.traffic_used_gb ?? 0, { html: false })} / ${fmtTraffic(sub.traffic_total_gb ?? 0, { html: false })}`;

      const expDisplayVal = _appIsEn()
        ? (sub.expire_gregorian || (sub.expire_at ? window.formatLocalizedDate?.(sub.expire_at) : '') || '')
        : toEnglishDigits(sub.expire_jalali || '');
      const dLeft = sub.days_left ?? 0;
      const daysText = _appIsEn() ? `${dLeft} ${dLeft === 1 ? 'day' : 'days'}` : `${dLeft} روز`;
      const daysEl = $('dashboardDaysLeft');
      if (daysEl) {
        if (dateFmt === 'days_first') {
          daysEl.innerText = expDisplayVal
            ? (_appIsEn() ? `Until ${toEnglishDigits(expDisplayVal)}` : `تا ${toEnglishDigits(expDisplayVal)}`)
            : _appTr('نامحدود', 'Unlimited');
        } else {
          const dNum = Number(dLeft);
          if (daysEl.dataset.dateFmtSig !== dateFmt) {
            daysEl.dataset.dateFmtSig = dateFmt;
            daysEl.innerText = daysText;
          } else if (Number.isFinite(dNum) && typeof animateCountUpOnce === 'function') {
            animateCountUpOnce(daysEl, dNum, (val) => {
              const n = Math.round(val);
              return _appIsEn() ? `${n} ${n === 1 ? 'day' : 'days'}` : `${n} روز`;
            }, { duration: 600 });
          } else {
            daysEl.innerText = daysText;
          }
        }
      }

      const expireEl = $('dashboardExpireDate');
      if (expireEl) {
        if (dateFmt === 'days_first') {
          expireEl.innerText = _appIsEn() ? `${daysText} remaining` : `${daysText} باقیمانده`;
        } else {
          expireEl.innerText = expDisplayVal
            ? (_appIsEn() ? `Until ${toEnglishDigits(expDisplayVal)}` : `تا ${toEnglishDigits(expDisplayVal)}`)
            : _appTr('نامحدود', 'Unlimited');
        }
      }

      const todayEl = $('dashboardTodayUsed');
      if (todayEl) {
        const todayGbNum = Number(sub.today_used_gb ?? 0);
        if (Number.isFinite(todayGbNum) && typeof animateCountUpOnce === 'function') {
          animateCountUpOnce(todayEl, todayGbNum, (val) => fmtTraffic(val, { html: false }), { duration: 600 });
        } else {
          todayEl.innerText = fmtTraffic(sub.today_used_gb ?? '0.00', { html: false });
        }
      }
      window.clearSkeletonValues?.('#tab-dashboard');

      const quickRenewBar = $('dashboardQuickRenewBar');
      if (quickRenewBar) {
        const remPct = Number(sub.percent_remaining ?? 100);
        const remDays = sub.days_left !== null && sub.days_left !== undefined ? Number(sub.days_left) : 999;
        const needsQuickRenew = remPct < 15 || remDays < 3;
        if (needsQuickRenew) {
          const isUrgent = remPct < 5 || remDays <= 0;
          const accLabel = escapeHtml(sub.username || '');
          const reasonTxt = remDays < 3
            ? _appTr(`فقط ${Math.max(0, remDays)} روز از اشتراک باقی مانده`, `Only ${Math.max(0, remDays)} days left`)
            : _appTr('کمتر از 15% از حجم سرویس باقی مانده', 'Under 15% data quota left');
          quickRenewBar.innerHTML = `
            <div class="bg-transparent rounded-xl p-2.5 border ${isUrgent ? 'border-rose-500/45' : 'border-amber-500/45'} flex items-center justify-between gap-2.5 text-[11px]">
              <div class="flex items-start gap-2 min-w-0 flex-1">
                <img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 mt-0.5" width="16" height="16" alt="" />
                <div class="min-w-0 space-y-0.5 text-start">
                  <b class="t-main block font-bold leading-snug">${_appTr('تمدید همین سرویس', 'Renew This Service')}${accLabel ? ` (${accLabel})` : ''}</b>
                  <span class="t-muted block text-[10.5px] leading-snug">${escapeHtml(reasonTxt)}</span>
                </div>
              </div>
              <button type="button" id="dashboardQuickRenewBtn" class="btn btn-primary px-3 py-1.5 rounded-xl font-bold text-[11px] shrink-0 active:scale-95">
                ${_appTr('تمدید', 'Renew')}
              </button>
            </div>
          `;
          quickRenewBar.classList.remove('hidden');
          const qrBtn = $('dashboardQuickRenewBtn');
          if (qrBtn) {
            qrBtn.onclick = async () => {
              const targetId = sub.id || window.currentAccountId;
              window.currentAccountId = targetId;
              const plansList = Array.isArray(window.lastUserData?.plans) ? window.lastUserData.plans : [];
              const customEnabled = Boolean(window.lastUserData?.custom_plan_settings?.enabled ?? window.storeSettings?.custom_plan_settings?.enabled);
              const shopNav = document.querySelector('.nav-btn[data-tab="tab-shop"]');
              if (!plansList.length && !customEnabled) {
                showToast(_appTr(
                  '⚠️ در حال حاضر بسته‌ای برای تمدید در فروشگاه فعال نیست؛ لطفاً با پشتیبانی در ارتباط باشید.',
                  '⚠️ No renewal plans are currently active in the shop; please contact support.',
                ));
                if (typeof hapticFeedback === 'function') hapticFeedback('warning');
                return;
              }
              const lastServiceId = sub.last_service_id;
              const matchedPlan = lastServiceId
                ? plansList.find((p) => String(p.id) === String(lastServiceId))
                : null;
              if (shopNav) {
                shopNav.click();
              } else if (typeof window.switchTab === 'function') {
                window.switchTab('tab-shop');
              }
              if (matchedPlan && typeof window.openShopPlanCheckoutById === 'function') {
                const opened = await window.openShopPlanCheckoutById(matchedPlan.id, { targetAccountId: targetId });
                if (opened) {
                  if (typeof hapticFeedback === 'function') hapticFeedback('impact');
                  return;
                }
              }
              if (typeof window.switchShopCategory === 'function' && plansList.length) {
                window.switchShopCategory('full', true);
              }
              const subName = sub.username || '';
              showToast(_appTr(
                subName
                  ? `اشتراک «${subName}» برای تمدید انتخاب شد؛ بسته مورد نظر خود را انتخاب نمایید.`
                  : 'بسته مورد نظر خود را برای تمدید سرویس انتخاب نمایید.',
                subName
                  ? `Account "${subName}" selected for renewal; please choose a plan.`
                  : 'Please select a plan to renew your service.',
              ));
              if (typeof hapticFeedback === 'function') hapticFeedback('impact');
            };
          }
        } else {
          quickRenewBar.classList.add('hidden');
        }
      }

      const arWarnBar = $('dashboardAutoRenewWarnBar');
      if (arWarnBar) {
        const shortageVal = Number(sub.auto_renew_shortage || 0);
        if (sub.auto_renew && shortageVal > 0) {
          const shortDisp = typeof fmtMoney === 'function' ? fmtMoney(shortageVal) : `${toEnglishDigits(shortageVal)} ${_appTr('تومان', 'Toman')}`;
          arWarnBar.innerHTML = `
            <div class="bg-transparent rounded-xl p-2.5 text-[11px] flex items-center justify-between gap-2.5 border border-amber-500/45">
              <div class="flex items-start gap-2 min-w-0 flex-1">
                <img src="/static/img/icons/warning.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 mt-0.5" width="16" height="16" alt="" />
                <div class="min-w-0 space-y-0.5 text-start">
                  <b class="t-main block font-bold leading-snug">${_appTr('کسری موجودی تمدید خودکار', 'Auto-Renew Balance Shortage')}</b>
                  <span class="t-muted block text-[10.5px] leading-snug">${_appTr(`مبلغ کسری دوره بعد: ${shortDisp}`, `Amount needed next cycle: ${shortDisp}`)}</span>
                </div>
              </div>
              <button type="button" id="dashboardShortageTopupBtn" class="btn btn-primary px-2.5 py-1.5 rounded-xl font-bold text-[11px] shrink-0 active:scale-95">
                ${_appTr('شارژ کسری', 'Top Up')}
              </button>
            </div>
          `;
          arWarnBar.classList.remove('hidden');
          const topDiffBtn = $('dashboardShortageTopupBtn');
          if (topDiffBtn) {
            topDiffBtn.onclick = () => {
              if (typeof window.openTopupModal === 'function') window.openTopupModal(shortageVal);
              if (typeof hapticFeedback === 'function') hapticFeedback('impact');
            };
          }
        } else {
          arWarnBar.classList.add('hidden');
          arWarnBar.innerHTML = '';
        }
      }

      if (gaugeProgress) {
        const circumference = 314.15;
        const healthPct = Math.max(0, Math.min(100, sub.percent_remaining ?? 100));
        const ringPct = isUsedMode ? (isUnlimTraffic ? 0 : Math.max(0, Math.min(100, 100 - healthPct))) : healthPct;
        const offset = circumference - (circumference * (ringPct / 100));
        const reduced = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
        if (!gaugeProgress.dataset.gaugePainted && !reduced && typeof requestAnimationFrame === 'function') {
          gaugeProgress.style.strokeDashoffset = circumference;
          requestAnimationFrame(() => {
            requestAnimationFrame(() => {
              gaugeProgress.style.strokeDashoffset = offset;
              gaugeProgress.dataset.gaugePainted = '1';
            });
          });
        } else {
          gaugeProgress.style.strokeDashoffset = offset;
          gaugeProgress.dataset.gaugePainted = '1';
        }

        // Adaptive color transition: >=95% used or last day -> Danger; >=80% used -> Warn; else Accent
        const dLeftNum = sub.days_left !== null && sub.days_left !== undefined ? Number(sub.days_left) : null;
        const isLastDay = dLeftNum !== null && Number.isFinite(dLeftNum) && dLeftNum <= 1;
        if (healthPct <= 5 || isLastDay) {
          gaugeProgress.setAttribute('stroke', 'url(#gradientDanger)');
        } else if (healthPct <= 20) {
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

      if (typeof window.resetActiveSubAnalytics === 'function') {
        window.resetActiveSubAnalytics();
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
      window.clearSkeletonValues?.('#tab-dashboard');
    }
  });

  // --- PHASE 6: Active Devices & Sessions (Panel Data) ---
  window.renderActiveSessionsViews = function (targetData) {
    const activeSub = targetData?.active_sub || window.lastUserData?.active_sub;
    const isEn = _appIsEn();
    const devices = activeSub?.devices || [];
    const activeDevCount = activeSub?.devices_count ?? devices.length;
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
      container.removeAttribute?.('aria-busy');
      const devSig = `${isEn ? 'en' : 'fa'}|${devices.length
        ? devices.map(d => `${d.hwid || ''}:${d.updatedAt || d.updated_at || d.requestIp || d.ip || ''}:${d.userAgent || d.user_agent || ''}`).join(',')
        : 'empty'}`;
      if (container.dataset.renderSig === devSig) return;
      container.dataset.renderSig = devSig;
      if (devices.length === 0) {
        container.innerHTML = `
          <div class="card-inset p-4 rounded-xl border border-card-border text-center text-xs t-muted">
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
        const { icon, osIconName, model, ip, hwid, ua, cleanUa, resolvedOs, addedDate, updatedDate } = meta;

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
          <div class="card-inset rounded-xl p-3 border border-card-border space-y-2 text-xs">
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2.5 min-w-0 flex-1">
                <span class="w-6 h-6 shrink-0 flex items-center justify-center">${(typeof window.uiIcon === 'function' && osIconName) ? window.uiIcon(osIconName, 'w-6 h-6') : ((typeof window.uiEmojiIcon === 'function') ? window.uiEmojiIcon(icon, 'w-6 h-6') : icon)}</span>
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
          window.openKillSingleDeviceModal?.(hwid, model, ip);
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
        window.openKillAllSessionsModal?.();
      };
    }
  };
  safeStep('devicesAndSessions', () => window.renderActiveSessionsViews(data));

  // --- PHASE 7: Story Card & Referral Rewards ---
  window.renderStoryCardData = function (targetData) {
    const tUser = targetData?.user || {};
    const tSub = targetData?.active_sub;
    const tTgUser = window.Telegram?.WebApp?.initDataUnsafe?.user;
    const storyName = $('storyCardName');
    const storyUser = $('storyCardUsername');
    const storyAvatarImg = $('storyCardAvatarImg');
    const storyAvatar = $('storyCardAvatarInitial');
    const storyTraffic = $('storyCardTraffic');
    const storyDays = $('storyCardDays');
    const storyQr = $('storyCardQr');
    const displayName = tSub?.username || tUser.first_name || tUser.username || _appTr('کاربر گرامی', 'Valued User');
    if (storyName) storyName.innerText = displayName;
    if (storyUser) {
      if (tUser.username) {
        storyUser.innerText = `@${tUser.username.replace(/^@/, '')}`;
      } else {
        storyUser.innerText = `ID: ${tUser.id || ''}`;
      }
      storyUser.dir = 'ltr';
    }

    const rewardGb = targetData?.referral_reward_gb ?? 5;
    const rewardEl = $('storyCardRewardGb');
    if (rewardEl) rewardEl.innerText = toEnglishDigits(rewardGb);
    const bannerRewardEl = $('storyRewardBannerGb');
    if (bannerRewardEl) bannerRewardEl.innerText = toEnglishDigits(rewardGb);

    const uid = tUser.id || tTgUser?.id;
    const tgPhotoUrl = tTgUser?.photo_url || tUser.photo_url || '';
    if (storyAvatar) {
      storyAvatar.innerText = displayName.charAt(0).toUpperCase();
    }
    if (storyAvatarImg) {
      storyAvatarImg.crossOrigin = 'anonymous';
      loadAvatarWithFallback(storyAvatarImg, storyAvatar, tgPhotoUrl, uid);
    } else if (storyAvatar) {
      storyAvatar.classList.remove('hidden');
    }

    if (storyTraffic) storyTraffic.innerText = fmtTraffic(tSub?.traffic_remaining_gb, { html: false });
    if (storyDays) {
      const sDays = tSub?.days_left ?? 0;
      storyDays.innerText = _appIsEn()
        ? `${toEnglishDigits(sDays)} ${sDays === 1 ? 'day' : 'days'} left`
        : `${toEnglishDigits(sDays)} روز اعتبار`;
    }
    const botUsername = targetData?.bot_username || window.Telegram?.WebApp?.initDataUnsafe?.bot?.username || '';
    const refLink = typeof window.buildRefLink === 'function' ? window.buildRefLink(botUsername, tUser.id) : '';
    window.currentReferralLink = refLink;
    if (storyQr && refLink) {
      if (targetData?.referral_qr_url) {
        storyQr.src = targetData.referral_qr_url;
      } else if (typeof window.setAuthQrImage === 'function') {
        window.setAuthQrImage(storyQr, refLink);
      } else {
        storyQr.src = `/api/user/qr?text=${encodeURIComponent(refLink)}`;
      }
    }
  };
  safeStep('storyAndReferrals', () => window.renderStoryCardData(data));

  // --- PHASE 8: Reports Hub & Usage Breakdowns (Panel Data) ---
  safeStep('reportsAndAnalytics', () => {
    // Today Country Breakdown
    const countryList = $('countryBreakdownList');
    const countryTotalHeader = $('countryTodayTotalHeader');
    if (countryTotalHeader) countryTotalHeader.innerText = fmtTraffic(sub?.today_used_gb ?? '0.00', { html: false });
    if (countryList) {
      const bDown = sub?.today_breakdown || [];
      const countrySig = `${_appIsEn() ? 'en' : 'fa'}|${bDown.length
        ? bDown.map(i => `${i.flag || ''}:${i.name || ''}:${i.total_formatted || ''}`).join(',')
        : 'empty'}`;
      if (countryList.dataset.renderSig !== countrySig) {
        countryList.dataset.renderSig = countrySig;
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
    }

    if (isTabVisible('tab-reports')) {
      _dirtyTabs.reports = false;
      window.renderReportsHubData?.(data);
    } else {
      _dirtyTabs.reports = true;
    }
  });

  // --- PHASE 9: Gamification & Extras (Wheel & Birthday) ---
  safeStep('perksAndGamification', () => {
    // Wheel Status (lightweight dashboard badge even before wheel.js loads)
    if (data.wheel_status) {
      const ws = data.wheel_status;
      ws._syncedAt = Date.now();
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

    // Telegram MTProto Proxies Card
    renderUserTelegramProxies(data.telegram_proxies || []);

    // User Achievements & Perks Card
    if (typeof window.renderUserAchievements === 'function') {
      window.renderUserAchievements(data);
    }

    // User Leaderboard (Top 20 Consumers - defer Chart canvas render until Reports tab is visible)
    if (data?.leaderboard_loaded !== false && data?.leaderboard && Object.keys(data.leaderboard).length > 0) {
      _lazyHydrated.leaderboard = true;
      window._cachedUserLeaderboardData = data.leaderboard;
    } else if (data?.leaderboard && Object.keys(data.leaderboard).length > 0) {
      window._cachedUserLeaderboardData = data.leaderboard;
    } else if (window._cachedUserLeaderboardData && _lazyHydrated.leaderboard) {
      data.leaderboard = window._cachedUserLeaderboardData;
    }
    const activeLb = data?.leaderboard || window._cachedUserLeaderboardData;
    if (isTabVisible('tab-reports') && typeof window.renderUserLeaderboard === 'function' && activeLb && Object.keys(activeLb).length > 0) {
      window.renderUserLeaderboard(activeLb, window.currentUserLbPeriod || 'weekly');
    } else if (activeLb) {
      _dirtyTabs.reports = true;
    }

    // Tutorial App Updates Badge
    if (typeof checkTutorialAppUpdates === 'function') {
      checkTutorialAppUpdates();
    }
  });
}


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

window.getPromoDnsConfig = function() {
  const raw = window.lastUserData?.promo_dns;
  if (!raw || !raw.enabled) return null;
  const url = String(raw.url || '').trim();
  if (!/^(https?:\/\/|tg:\/\/)/i.test(url)) return null;
  return {
    url,
    title: String(raw.title || '').trim() || _appTr('DNS اختصاصی گیمینگ و رفع تحریم', 'Dedicated Gaming & Anti-Sanction DNS'),
    desc: String(raw.desc || '').trim() || _appTr('کاهش پینگ بازی‌های آنلاین روی کنسول و پی‌سی بدون افت سرعت', 'Lower ping for online games on console & PC without slowing down'),
  };
};

window.openPromoDnsBot = function() {
  const cfg = window.getPromoDnsConfig();
  if (!cfg) return;
  window.hapticFeedback?.('selection');
  if (window.Telegram?.WebApp?.openTelegramLink && (cfg.url.includes('t.me/') || cfg.url.startsWith('tg://'))) {
    window.Telegram.WebApp.openTelegramLink(cfg.url);
  } else if (typeof window.openExternalUrl === 'function') {
    window.openExternalUrl(cfg.url);
  } else {
    window.open(cfg.url, '_blank', 'noopener,noreferrer');
  }
};

function _syncPromoDnsProfileCard() {
  const card = document.getElementById('profilePromoDnsCard');
  if (!card) return;
  const cfg = window.getPromoDnsConfig();
  if (!cfg) {
    card.classList.add('hidden');
    return;
  }
  const tEl = document.getElementById('profilePromoDnsTitle');
  const dEl = document.getElementById('profilePromoDnsDesc');
  if (tEl) tEl.innerText = cfg.title;
  if (dEl) dEl.innerText = cfg.desc;
  card.classList.remove('hidden');
}

function applySyncedUserData(data) {
  window.lastUserData = data;
  try {
    hydrateUserInterface(data);
  } catch (hydrateErr) {
    console.error('[applySyncedUserData] Error hydrating UI:', hydrateErr);
  }
  _syncPromoDnsProfileCard();
  window.maybeTriggerSeasonalCelebration?.(data?.user);

  _updatePendingTopupPoller(_hasPendingTopupTransactions(data));

  if (isTabVisible('tab-reports')) {
    _syncReportsTabIfDirty(true, { skipEngagement: true });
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

let _secondaryWarmupScheduled = false;
function _scheduleSecondaryTabWarmup() {
  if (_secondaryWarmupScheduled || typeof window === 'undefined' || window.__REMNA_HEADLESS_TEST__) return;
  _secondaryWarmupScheduled = true;
  const runWarmup = () => {
    try {
      window.ensureFeatureScript?.('shop')?.catch?.(() => {});
      window.ensureFeatureScript?.('wallet')?.catch?.(() => {});
      window.ensureFeatureScript?.('app_account_tools')?.catch?.(() => {});
      setTimeout(() => {
        try {
          hydrateLazyUserSection('transactions')?.catch?.(() => {});
          hydrateLazyUserSection('leaderboard')?.catch?.(() => {});
          window.ensureHtmlPartial?.('app', 'tab_wallet', 'tab-wallet')?.catch?.(() => {});
          window.ensureHtmlPartial?.('app', 'tab_profile', 'tab-profile')?.catch?.(() => {});
        } catch (_) {}
      }, 450);
    } catch (_) {}
  };
  if (typeof window.requestIdleCallback === 'function') {
    window.requestIdleCallback(runWarmup, { timeout: 2500 });
  } else {
    setTimeout(runWarmup, 1400);
  }
}

// 17. Stale-While-Revalidate API Sync
let _syncUserSeq = 0;
let _lastFullApiSyncAt = 0;
async function syncUserDataWithApi(accountId, options = {}) {
  const currentSeq = ++_syncUserSeq;
  try {
    const isRefresh = Boolean(options?.refresh);
    const res = await window.api.getMe(accountId, {
      refresh: isRefresh,
      fast: options?.fast !== undefined ? Boolean(options.fast) : !options?.full,
    });
    if (currentSeq !== _syncUserSeq) return;
    if (res && res.ok && res.data) {
      _lastFullApiSyncAt = Date.now();
      if (isRefresh) {
        _lazyHydrated.transactions = false;
        _lazyHydrated.leaderboard = false;
      }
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
          showToast(_appTr('موجودی کیف پول شما به‌روزرسانی شد!', 'Your wallet balance has been updated!'));
          hapticFeedback('success');
        }
        _lastLiveWalletBalance = nextBal;
      }
      applySyncedUserData(res.data);
      dismissSplash();
      _scheduleSecondaryTabWarmup();
      if (isRefresh && res.data.transactions_loaded === false) {
        if (isTabVisible('tab-wallet') || _dirtyTabs.wallet === false) {
          hydrateLazyUserSection('transactions', { force: true })?.catch?.(() => {});
        }
      }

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
  } finally {
    window.dismissSplash?.();
  }
}

let _lastResumeSyncAt = 0;
function _handleAppForegroundResume() {
  if (document.hidden) return;
  const now = Date.now();
  if (now - _lastResumeSyncAt < 2000 || now - _lastFullApiSyncAt < 4000) return;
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

  function _applyTgProfileDefaults() {
    const tgUser = window.Telegram?.WebApp?.initDataUnsafe?.user;
    if (!tgUser) return;
    const name = tgUser.first_name || tgUser.username || '';
    if (name) {
      const fullTgName = tgUser.first_name ? `${tgUser.first_name} ${tgUser.last_name || ''}`.trim() : name;
      const profName = $('profileFullName');
      if (profName && fullTgName) {
        profName.innerText = fullTgName;
      }
      const profUser = $('profileUsername');
      if (profUser && tgUser.username) {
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
    loadAvatarWithFallback($('profileAvatarImg'), $('profileAvatarInitial'), tgUser?.photo_url || '', tgUser.id);
  }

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
      }
      const directPhoto = tgUser?.photo_url || '';
      loadAvatarWithFallback($('headerUserAvatarImg'), $('headerUserAvatarInitial'), directPhoto, tgUser.id);
      _applyTgProfileDefaults();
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
  if (typeof window.setupWalletListeners === 'function') {
    safeRun('_initWalletModuleOnce', _initWalletModuleOnce);
  }

  if (typeof window.registerModalPartials === 'function') {
    window.registerModalPartials(
      'app',
      {
        account_modals: [
          'revokeModal', 'qrModal', 'configsModal', 'switchAccountModal',
          'activeSessionsModal', 'supportChatModal', 'tutorialModal', 'appShowcaseModal', 'mediaLightboxModal', 'birthdayModal',
          'alertThresholdModal', 'expiryCountdownModal', 'birthdayCountdownModal',
          'membershipModal', 'killAllSessionsModal', 'killSingleDeviceModal',
        ],
        wallet_modals: ['topupModal', 'walletCurrencyModal', 'walletTransferModal'],
        commerce_modals: [
          'checkoutConfirmModal', 'shopGuidanceModal', 'purchaseSuccessModal',
          'giftModal', 'giftServiceSelectModal', 'invoiceModal', 'loyaltyModal',
          'weeklyQuestsModal',
        ],
        wheel_modals: ['luckyWheelModal', 'wheelResultModal'],
        tools_modals: ['storyCardModal', 'speedTestModal', 'speedResultsModal', 'privacyCheckModal'],
      },
      {
        openBirthdayModal: 'account_modals',
        openBirthdayCountdownModal: 'account_modals',
        openAlertPickerModal: 'account_modals',
        openExpiryCountdownModal: 'account_modals',
        openMembershipModal: 'account_modals',
        openKillAllSessionsModal: 'account_modals',
        openKillSingleDeviceModal: 'account_modals',
        openTutorialModal: 'account_modals',
        openTopupModal: 'wallet_modals',
        openWalletCurrencyModal: 'wallet_modals',
        openWalletTransferModal: 'wallet_modals',
        openGiftModal: 'commerce_modals',
        openGiftServiceSelectModal: 'commerce_modals',
        openInvoiceModal: 'commerce_modals',
        openLoyaltyModal: 'commerce_modals',
        openWeeklyQuestsModal: 'commerce_modals',
        openLuckyWheel: 'wheel_modals',
        openStoryCard: 'tools_modals',
        openSpeedTestModal: 'tools_modals',
        openPrivacyCheckModal: 'tools_modals',
      }
    );
  }

  if (typeof window.registerPartialOnLoad === 'function') {
    window.registerPartialOnLoad('app/tab_reports', () => {
      setupReportsSubtabs();
      setupAccordion('toggleSessionsAccordionBtn', 'sessionsAccordionBody', null);
      if (window.lastUserData) {
        window.renderActiveSessionsViews?.(window.lastUserData);
      }
      _dirtyTabs.reports = true;
      if (!_syncReportsInFlight && isTabVisible('tab-reports')) {
        _syncReportsTabIfDirty(true);
      }
    });
    window.registerPartialOnLoad('app/tab_wallet', () => {
      window.applyAppLocale?.();
      window.bindWalletTabListeners?.();
      if (window.lastUserData) {
        window.renderUserWalletCard?.(window.lastUserData.user || window.lastUserData);
        window.applyUserWalletCardColor?.();
        window.syncWalletCurrencySelectorUi?.();
        window.renderWalletAndShopCurrency?.(window.lastUserData);
        if (window.lastUserData.transactions_loaded !== false && typeof window.renderWalletTransactions === 'function') {
          window.renderWalletTransactions(window.lastUserData.transactions || []);
        }
      }
    });
    window.registerPartialOnLoad('app/tab_profile', () => {
      window.applyAppLocale?.();
      setupProfileHandlers();
      setupRevokeAndKill();
      setupAccordion('toggleProfileBadgesBtn', 'profileBadgesBody', null);
      _applyTgProfileDefaults();
      window.syncSeasonalSnowSettingsUI?.();
      if (window.lastUserData) {
        hydrateUserInterface(window.lastUserData);
        window.renderProfileBadges?.(window.lastUserData);
      }
    });
    window.registerPartialOnLoad('app/account_modals', () => {
      _bindQrModalInner();
      window.bindAccountToolsModalInner?.();
      _bindTutorialModalInner();
      _bindSwitchAccountModalInner();
      window.syncModalExpiryAutoRenewState?.();
      if (window.lastUserData) {
        window.renderActiveSessionsViews?.(window.lastUserData);
      }
    });
    window.registerPartialOnLoad('app/tools_modals', () => {
      if (window.lastUserData) {
        window.renderStoryCardData?.(window.lastUserData);
      }
    });
  }

  if (typeof window.registerFeatureOnLoad === 'function') {
    window.registerFeatureOnLoad('wallet', () => {
      _initWalletModuleOnce();
      if (isTabVisible('tab-wallet')) _syncWalletTabIfDirty(true);
    });
    window.registerFeatureOnLoad('reports_hub', () => {
      if (!_syncReportsInFlight && isTabVisible('tab-reports')) _syncReportsTabIfDirty(true);
    });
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
    window.registerFeatureOnLoad('app_account_tools', () => {
      window.bindAccountToolsModalInner?.();
      if (window.lastUserData) {
        window.renderProfileBadges?.(window.lastUserData);
      }
    });
  }
  if (typeof window.bindLazyGlobal === 'function') {
    window.bindLazyGlobal('wallet', 'openTopupModal', null, { scope: 'app', name: 'wallet_modals' });
    window.bindLazyGlobal('wallet', 'openWalletCurrencyModal', null, { scope: 'app', name: 'wallet_modals' });
    window.bindLazyGlobal('gift_invoice', 'openGiftModal', null, { scope: 'app', name: 'commerce_modals' });
    window.bindLazyGlobal('gift_invoice', 'openGiftServiceSelectModal', null, { scope: 'app', name: 'commerce_modals' });
    window.bindLazyGlobal('gift_invoice', 'openInvoiceModal', null, { scope: 'app', name: 'commerce_modals' });
    window.bindLazyGlobal('profile_modals', 'openBirthdayModal', null, { scope: 'app', name: 'account_modals' });
    window.bindLazyGlobal('profile_modals', 'openBirthdayCountdownModal', null, { scope: 'app', name: 'account_modals' });
    window.bindLazyGlobal('profile_modals', 'openAlertPickerModal', null, { scope: 'app', name: 'account_modals' });
    window.bindLazyGlobal('profile_modals', 'openMembershipModal', null, { scope: 'app', name: 'account_modals' });
    window.bindLazyGlobal('profile_modals', 'openExpiryCountdownModal', null, { scope: 'app', name: 'account_modals' });
    window.bindLazyGlobal('profile_modals', 'openLoyaltyModal', null, { scope: 'app', name: 'commerce_modals' });
    window.bindLazyGlobal('profile_modals', 'openKillAllSessionsModal', null, { scope: 'app', name: 'account_modals' });
    window.bindLazyGlobal('profile_modals', 'openKillSingleDeviceModal', null, { scope: 'app', name: 'account_modals' });
    window.bindLazyGlobal('reports_hub', 'renderUserLeaderboard');
    window.bindLazyGlobal('reports_hub', 'updateMonthlyReportView');
    window.bindLazyGlobal('reports_hub', 'switchUserLeaderboardPeriod');
    window.bindLazyGlobal('reports_hub', 'switchUserLbWeek');
    window.bindLazyGlobal('reports_hub', 'navigateUserLbMonth');
    window.bindLazyGlobal('reports_hub', 'copyActiveCoupon');
    window.bindLazyGlobal('wheel', 'openLuckyWheel', null, { scope: 'app', name: 'wheel_modals' });
    window.bindLazyGlobal('shop', 'switchShopCategory');
    window.bindLazyGlobal('shop', 'purchaseCustomPlan');
    window.bindLazyGlobal('shop', 'applyCustomPlanPreset');
    window.bindLazyGlobal('speedtest', 'openSpeedTestModal', null, { scope: 'app', name: 'tools_modals' });
    window.bindLazyGlobal('privacy_check', 'openPrivacyCheckModal', null, { scope: 'app', name: 'tools_modals' });
    window.bindLazyGlobal('story', 'openStoryCard', null, { scope: 'app', name: 'tools_modals' });
  }

  // Pull-to-refresh gesture on #contentArea
  safeRun('setupPullToRefresh', () => {
    const contentEl = $('contentArea');
    const indicator = $('pullRefreshIndicator');
    const labelEl = $('pullRefreshLabel');
    if (!contentEl || !indicator || contentEl.dataset.ptrBound === '1') return;
    contentEl.dataset.ptrBound = '1';

    let startY = 0;
    let pulling = false;
    let refreshing = false;
    const THRESHOLD = 52;

    const resetIndicator = () => {
      indicator.classList.remove('is-pulling');
      if (!refreshing) {
        indicator.style.height = '0px';
        indicator.style.opacity = '0';
      }
    };

    contentEl.addEventListener('touchstart', (e) => {
      if (refreshing || window.isSystemBlocked || !e.touches || e.touches.length !== 1) return;
      if (contentEl.scrollTop > 2) return;
      if (document.querySelector('.modal-backdrop:not(.hidden)')) return;
      if (e.target?.closest?.('input, textarea, select, [type="range"]')) return;
      startY = e.touches[0].clientY;
      pulling = true;
    }, { passive: true });

    contentEl.addEventListener('touchmove', (e) => {
      if (!pulling || refreshing || !e.touches || e.touches.length !== 1) return;
      if (contentEl.scrollTop > 2) {
        pulling = false;
        resetIndicator();
        return;
      }
      const dy = e.touches[0].clientY - startY;
      if (dy <= 6) {
        resetIndicator();
        return;
      }
      const damp = Math.min(68, (dy - 6) * 0.45);
      indicator.classList.add('is-pulling');
      indicator.style.height = `${damp}px`;
      indicator.style.opacity = String(Math.min(1, damp / 36));
      if (labelEl) {
        labelEl.textContent = damp >= THRESHOLD
          ? _appTr('رها کنید تا بروزرسانی شود', 'Release to refresh')
          : _appTr('بکشید برای بروزرسانی', 'Pull to refresh');
      }
    }, { passive: true });

    const finishPull = async () => {
      if (!pulling) return;
      pulling = false;
      const pulledH = parseFloat(indicator.style.height || '0');
      indicator.classList.remove('is-pulling');
      if (pulledH >= THRESHOLD && !refreshing) {
        refreshing = true;
        indicator.style.height = '';
        indicator.style.opacity = '';
        indicator.classList.add('is-refreshing');
        if (labelEl) labelEl.textContent = _appTr('در حال بروزرسانی...', 'Refreshing...');
        window.hapticFeedback?.('light');
        try {
          await syncUserDataWithApi(window.currentAccountId, { refresh: true });
          if (isTabVisible('tab-reports')) await _syncReportsTabIfDirty(true);
          else if (isTabVisible('tab-wallet')) await _syncWalletTabIfDirty(true);
        } catch (_) {
        } finally {
          refreshing = false;
          indicator.classList.remove('is-refreshing');
          resetIndicator();
        }
      } else {
        resetIndicator();
      }
    };

    contentEl.addEventListener('touchend', finishPull, { passive: true });
    contentEl.addEventListener('touchcancel', finishPull, { passive: true });
  });

  // DRY accordions
  safeRun('setupAccordions', () => {
    setupAccordion('toggleCountryBreakdownBtn', 'countryBreakdownBody', 'countryChevron');
    setupAccordion('toggleSubAccordionBtn', 'subAccordionBody', 'subChevron');
    setupAccordion('toggleProfileBadgesBtn', 'profileBadgesBody', null);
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
  safeRun('scheduleReportsIdlePrefetch', _scheduleReportsIdlePrefetch);

  const urlSearch = new URLSearchParams(window.location.search);
  const reqTab = urlSearch.get('tab');
  const reqTopupAmt = parseInt(urlSearch.get('topup') || '0', 10);
  if (reqTab && ['dashboard', 'reports', 'shop', 'wallet', 'profile'].includes(reqTab)) {
    setTimeout(() => {
      switchTab(`tab-${reqTab}`);
      if (reqTab === 'wallet' && Number.isFinite(reqTopupAmt) && reqTopupAmt > 0 && typeof window.openTopupModal === 'function') {
        setTimeout(() => window.openTopupModal(reqTopupAmt), 180);
      }
    }, 40);
  }
}
window.initApp = initApp;

function toggleEmailEditor(mode) {
  const editor = $('profileEmailEditor');
  const input = $('profileEmailInput');
  if (!editor) return;
  const shouldClose = mode === 'close' || (mode !== 'open' && !editor.classList.contains('hidden'));
  editor.classList.toggle('hidden', shouldClose);
  if (!shouldClose && input) {
    const curr = typeof window.lastUserData?.user?.email === 'string' ? window.lastUserData.user.email.trim() : '';
    input.value = curr;
    if (!input.dataset.emailKeysBound) {
      input.dataset.emailKeysBound = '1';
      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          saveUserEmail();
        } else if (e.key === 'Escape') {
          e.preventDefault();
          toggleEmailEditor('close');
        }
      });
    }
    setTimeout(() => { try { input.focus(); } catch (_) {} }, 30);
  }
}
window.toggleEmailEditor = toggleEmailEditor;

function _ensureProfileAccordionOpen(targetId) {
  if (typeof window.setUserProfileTab === 'function') {
    window.setUserProfileTab('account');
  }
  const body = $(targetId);
  if (body && body.classList.contains('hidden')) {
    toggleSettingsBox(targetId);
  }
  return body;
}

function toggleProfileCompletionBody(forceOpen) {
  const body = $('profileCompletionBody');
  const toggleBtn = $('profileCompletionToggleBtn');
  const chevron = $('profileCompletionChevron');
  if (!body) return;
  const shouldOpen = typeof forceOpen === 'boolean' ? forceOpen : body.classList.contains('hidden');
  body.classList.toggle('hidden', !shouldOpen);
  if (toggleBtn) toggleBtn.setAttribute('aria-expanded', shouldOpen ? 'true' : 'false');
  if (chevron) chevron.classList.toggle('rotate-180', shouldOpen);
  if (typeof forceOpen !== 'boolean' && typeof window.hapticFeedback === 'function') {
    window.hapticFeedback('selection');
  }
}
window.toggleProfileCompletionBody = toggleProfileCompletionBody;

function renderProfileCompletion(data) {
  const card = $('profileCompletionCard');
  if (!card) return;
  const srcData = data || window.lastUserData || {};
  const user = srcData.user || {};
  const achievements = srcData.achievements || {};
  const rewardClaimed = Boolean(achievements.profile_completion_reward_claimed);
  const hasPhone = Boolean(user.phone_number || user.is_phone_verified);
  const hasEmail = Boolean(typeof user.email === 'string' && user.email.trim());
  const hasBirthDate = Boolean(user.birth_date && String(user.birth_date).trim());
  const hasInvite = Number(user.referrals_count || 0) > 0;

  const isEn = _appIsEn();
  const steps = [
    { key: 'phone', done: hasPhone, label: isEn ? 'Phone' : 'شماره' },
    { key: 'email', done: hasEmail, label: isEn ? 'Email' : 'ایمیل' },
    { key: 'birthday', done: hasBirthDate, label: isEn ? 'Birthday' : 'تولد' },
    { key: 'invite', done: hasInvite, label: isEn ? 'Invite' : 'دعوت' },
  ];
  const doneCount = steps.filter((s) => s.done).length;
  const pct = Math.round((doneCount / steps.length) * 100);

  const phoneRewardCard = $('profilePhoneRewardCard');
  if (pct >= 100 && rewardClaimed) {
    card.classList.add('hidden');
    if (phoneRewardCard && hasPhone) phoneRewardCard.classList.add('hidden');
    return;
  }

  // Keep hero completion widget as the single phone prompt on the profile tab
  if (phoneRewardCard) phoneRewardCard.classList.add('hidden');

  card.classList.remove('hidden');
  card.dir = isEn ? 'ltr' : 'rtl';
  card.classList.toggle('text-left', isEn);
  card.classList.toggle('text-right', !isEn);

  const pctEl = $('profileCompletionPct');
  const barEl = $('profileCompletionBar');
  const trackEl = $('profileCompletionTrack');
  const chipsEl = $('profileCompletionChips');
  const claimBtn = $('profileCompletionClaimBtn');
  const hintEl = $('profileCompletionRewardHint');

  if (pctEl) pctEl.textContent = `${pct}%`;
  if (trackEl) trackEl.setAttribute('aria-valuenow', String(pct));
  if (barEl) barEl.style.width = `${Math.max(4, pct)}%`;
  if (hintEl) hintEl.classList.toggle('hidden', pct >= 100 || rewardClaimed);

  if (chipsEl) {
    const checkSvg = '<svg class="w-3 h-3 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>';
    chipsEl.innerHTML = steps
      .map((s) => {
        if (s.done) {
          return `<span class="profile-completion-chip is-done" aria-label="${escapeHtml(s.label)} — ${isEn ? 'Done' : 'انجام شده'}">${checkSvg}<span>${escapeHtml(s.label)}</span></span>`;
        }
        return `<button type="button" data-act="handleProfileCompletionStep" data-arg="${s.key}" class="profile-completion-chip"><span aria-hidden="true">+</span><span>${escapeHtml(s.label)}</span></button>`;
      })
      .join('');
  }
  const canClaim = pct >= 100 && !rewardClaimed;
  if (claimBtn) {
    claimBtn.classList.toggle('hidden', !canClaim);
  }
  // Auto-expand when reward is ready to claim so user never misses their free ticket
  if (canClaim) {
    toggleProfileCompletionBody(true);
  }
}
window.renderProfileCompletion = renderProfileCompletion;

async function claimProfileCompletionReward() {
  const btn = $('profileCompletionClaimBtn');
  if (!window.api?.claimProfileCompletionReward) return;
  if (btn) btn.disabled = true;
  try {
    const res = await window.api.claimProfileCompletionReward();
    if (!res || !res.ok) {
      if (typeof showToast === 'function') {
        showToast(res?.error || _appTr('دریافت جایزه ناموفق بود.', 'Could not claim reward.'), 'error');
      }
      if (window.hapticFeedback) window.hapticFeedback('error');
      return;
    }
    if (window.lastUserData) {
      window.lastUserData.achievements = window.lastUserData.achievements || {};
      window.lastUserData.achievements.profile_completion_reward_claimed = true;
      if (typeof res.spin_tickets === 'number') {
        window.lastUserData.achievements.spin_tickets = res.spin_tickets;
        if (window.lastUserData.wheel_status) {
          window.lastUserData.wheel_status.spin_tickets = res.spin_tickets;
        }
      }
      if (typeof window.syncWheelTicketsUI === 'function') {
        window.syncWheelTicketsUI(res.spin_tickets);
      }
    }
    if (typeof showToast === 'function') {
      showToast(
        res.message || _appTr('🎉 1 تیکت رایگان گردونه شانس اضافه شد!', '🎉 +1 free Lucky Wheel ticket added!'),
        'success'
      );
    }
    if (window.hapticFeedback) window.hapticFeedback('success');
    renderProfileCompletion(window.lastUserData);
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast(_appTr('خطا در ارتباط با سرور.', 'Connection error.'), 'error');
    }
  } finally {
    if (btn) btn.disabled = false;
  }
}
window.claimProfileCompletionReward = claimProfileCompletionReward;

function handleProfileCompletionStep(step) {
  if (typeof window.hapticFeedback === 'function') window.hapticFeedback('light');
  if (step === 'phone') {
    if (typeof window.verifyPhoneNative === 'function') window.verifyPhoneNative();
    return;
  }
  if (step === 'birthday') {
    if (typeof window.openBirthdayModal === 'function') window.openBirthdayModal();
    return;
  }
  if (step === 'email') {
    _ensureProfileAccordionOpen('userBoxIdentity');
    toggleEmailEditor('open');
    const editor = $('profileEmailEditor');
    if (editor) setTimeout(() => { try { editor.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (_) {} }, 80);
    return;
  }
  if (step === 'invite') {
    const refBody = _ensureProfileAccordionOpen('userBoxReferral');
    const banner = $('profileInviteReadyBanner');
    if (banner) {
      banner.classList.remove('hidden');
      banner.classList.add('ring-2', 'ring-cyan-400/50');
      setTimeout(() => banner.classList.remove('ring-2', 'ring-cyan-400/50'), 2200);
    }
    const target = refBody ? (refBody.closest('.settings-box') || refBody) : null;
    if (target) setTimeout(() => { try { target.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (_) {} }, 80);
  }
}
window.handleProfileCompletionStep = handleProfileCompletionStep;

const _ALLOWED_EMAIL_DOMAINS = new Set([
  'gmail.com', 'googlemail.com',
  'outlook.com', 'hotmail.com', 'live.com', 'msn.com', 'outlook.de', 'outlook.fr', 'outlook.co.uk', 'hotmail.co.uk',
  'yahoo.com', 'yahoo.co.uk', 'yahoo.de', 'yahoo.fr', 'ymail.com', 'rocketmail.com',
  'icloud.com', 'me.com', 'mac.com',
  'proton.me', 'protonmail.com', 'pm.me', 'protonmail.ch',
  'yandex.com', 'yandex.ru', 'ya.ru', 'mail.ru', 'inbox.ru', 'bk.ru', 'list.ru',
  'aol.com', 'zoho.com', 'zohomail.com', 'gmx.com', 'gmx.de', 'gmx.net',
  'fastmail.com', 'fastmail.fm', 'tuta.com', 'tutanota.com', 'tutanota.de',
]);

async function saveUserEmail() {
  const input = $('profileEmailInput');
  const saveBtn = $('saveProfileEmailBtn');
  if (!input || !window.api?.setEmail) return;
  const raw = String(input.value || '').trim().toLowerCase();
  if (raw) {
    const emailOk = /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$/.test(raw);
    const domain = raw.split('@')[1] || '';
    if (!emailOk || !_ALLOWED_EMAIL_DOMAINS.has(domain)) {
      if (typeof showToast === 'function') {
        showToast(
          _appTr(
            '⚠️ تنها ایمیل سرویس‌دهنده‌های معتبر (مانند Gmail، Outlook، Yahoo، iCloud و Proton) مجاز است.',
            '⚠️ Only trusted email providers (Gmail, Outlook, Yahoo, iCloud, Proton, etc.) are allowed.'
          ),
          'error'
        );
      }
      try { input.focus(); } catch (_) {}
      return;
    }
  }
  const origText = saveBtn ? saveBtn.innerText : '';
  if (saveBtn) {
    saveBtn.disabled = true;
    saveBtn.innerText = '...';
  }
  try {
    const res = await window.api.setEmail(raw);
    if (res && res.ok) {
      const savedEmail = typeof res.email === 'string' ? res.email.trim() : raw;
      if (window.lastUserData?.user) {
        window.lastUserData.user.email = savedEmail;
      }
      if (window.lastUserData) {
        hydrateUserInterface(window.lastUserData);
      }
      toggleEmailEditor('close');
      if (typeof showToast === 'function') {
        showToast(
          savedEmail
            ? _appTr('✅ ایمیل شما با موفقیت ثبت شد.', '✅ Your email address was saved.')
            : _appTr('✅ ایمیل از حساب کاربری حذف شد.', '✅ Email removed from your profile.'),
          'success'
        );
      }
      if (window.hapticFeedback) window.hapticFeedback('success');
      if (saveBtn && typeof window.flashSaveFeedback === 'function') {
        setTimeout(() => window.flashSaveFeedback(saveBtn, 1400), 10);
      }
    } else if (typeof showToast === 'function') {
      showToast(`${res?.error || res?.message || _appTr('خطا در ذخیره ایمیل', 'Failed to save email')}`, 'error');
    }
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'), 'error');
    }
  } finally {
    if (saveBtn) {
      saveBtn.disabled = false;
      saveBtn.innerText = origText || _appTr('ثبت', 'Save');
    }
  }
}
window.saveUserEmail = saveUserEmail;

function _bindResellerCalculator(discountPct) {
  const baseInp = $('resellerBasePriceInput');
  const sellInp = $('resellerCustomerPriceInput');
  const costOut = $('resellerNetCostOut');
  const profitOut = $('resellerProfitOut');
  if (!baseInp || !sellInp || !costOut || !profitOut) return;
  const recalc = () => {
    const pct = Math.max(0, Math.min(90, Number(window.lastUserData?.user?.reseller_discount_pct ?? discountPct ?? 0)));
    const baseVal = Math.max(0, Number(baseInp.value || 0));
    const sellVal = Math.max(0, Number(sellInp.value || 0));
    if (!baseVal) {
      costOut.textContent = '--';
      profitOut.textContent = '--';
      return;
    }
    const netCost = Math.round(baseVal * (1 - pct / 100));
    const profit = (sellVal > 0 ? sellVal : baseVal) - netCost;
    costOut.textContent = netCost.toLocaleString('en-US');
    profitOut.textContent = `${profit >= 0 ? '+' : ''}${profit.toLocaleString('en-US')}`;
  };
  if (!baseInp.dataset.boundResellerCalc) {
    baseInp.dataset.boundResellerCalc = '1';
    baseInp.addEventListener('input', recalc);
    sellInp.addEventListener('input', recalc);
  }
  recalc();
}

async function saveResellerBrand() {
  const inp = $('resellerBrandInput');
  const btn = $('saveResellerBrandBtn');
  if (!inp) return;
  const brand = String(inp.value || '').trim();
  const prev = btn ? btn.innerText : '';
  if (btn) {
    btn.disabled = true;
    btn.innerText = '...';
  }
  try {
    const res = await window.api.setResellerBrand(brand);
    if (res && res.ok) {
      if (window.lastUserData?.user) {
        window.lastUserData.user.reseller_brand_name = res.reseller_brand_name || '';
        hydrateUserInterface(window.lastUserData);
        saveUserCache(window.lastUserData);
      }
      showToast?.(_appTr('✅ نام برند همکار ذخیره شد.', '✅ Reseller brand updated.'), 'success');
      window.hapticFeedback?.('success');
      if (btn && typeof window.flashSaveFeedback === 'function') {
        setTimeout(() => window.flashSaveFeedback(btn, 1400), 10);
      }
    } else {
      showToast?.(`❌ ${res?.error || _appTr('خطا در ذخیره برند', 'Failed saving brand')}`, 'error');
    }
  } catch (_) {
    showToast?.(_appTr('❌ خطا در ارتباط با سرور.', '❌ Connection error.'), 'error');
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerText = prev || _appTr('ثبت', 'Save');
    }
  }
}
window.saveResellerBrand = saveResellerBrand;

let _resellerManageTab = 'accounts';

function _renderResellerManageList() {
  const listEl = $('resellerManageList');
  const accBtn = $('resellerTabAccountsBtn');
  const usrBtn = $('resellerTabUsersBtn');
  if (!listEl) return;

  const data = window.lastUserData || {};
  const accounts = Array.isArray(data.accounts) ? data.accounts : [];
  const rStats = data.user?.reseller_stats || {};
  const regUsers = Array.isArray(rStats.registered_users) ? rStats.registered_users : [];
  const regCount = Number(rStats.registered_users_count ?? data.user?.referrals_count ?? regUsers.length ?? 0);
  const payingCount = Number(rStats.paying_users_count ?? 0);

  if ($('resellerManageAccCount')) $('resellerManageAccCount').textContent = String(accounts.length);
  if ($('resellerManageUsersCount')) $('resellerManageUsersCount').textContent = String(regCount);

  _applySegmentedPillState(
    _resellerManageTab === 'accounts' ? accBtn : usrBtn,
    _resellerManageTab === 'accounts' ? usrBtn : accBtn,
  );

  if (_resellerManageTab === 'users') {
    const refLink = String(data.referral_link || '').trim();
    const headerBar = `
      <div class="flex items-center justify-between gap-2 pb-1 text-[10.5px]">
        <span class="t-muted">${_appTr('ثبت‌نامی:', 'Registered:')} <b class="t-main font-sans num-bidi">${regCount}</b> · ${_appTr('خریدار:', 'Paying:')} <b class="t-success font-sans num-bidi">${payingCount}</b></span>
        ${refLink ? `
          <button type="button" data-act="copyResellerInviteLink" class="btn btn-secondary px-2 py-0.5 rounded-lg text-[10px] font-bold inline-flex items-center gap-1 shrink-0">
            <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3 h-3 shrink-0" width="12" height="12" alt="" />
            <span>${_appTr('کپی لینک دعوت', 'Copy Invite')}</span>
          </button>
        ` : ''}
      </div>
    `;
    if (regUsers.length === 0) {
      listEl.innerHTML = `${headerBar}<div class="text-center py-3 text-[11px] t-muted">${_appTr('هنوز کاربری با لینک دعوت شما ثبت‌نام نکرده است.', 'No users have registered with your invite link yet.')}</div>`;
      return;
    }
    listEl.innerHTML = headerBar + regUsers.map((u) => {
      const dispAmt = typeof window.formatMoneyText === 'function'
        ? window.formatMoneyText(u.total_spent || 0)
        : `${Number(u.total_spent || 0).toLocaleString('en-US')} ${_appTr('تومان', 'Toman')}`;
      const usrStatusIcon = typeof window.renderUserStatusBadge === 'function'
        ? window.renderUserStatusBadge({ raw_status: u.is_paying ? 'ACTIVE' : '' }, { iconOnly: true, outlineOnly: true })
        : (u.is_paying ? '<span class="w-2 h-2 rounded-full bg-emerald-500 inline-block shrink-0"></span>' : '<span class="w-2 h-2 rounded-full bg-slate-400 inline-block shrink-0"></span>');
      return `
        <div class="flex items-center justify-between gap-2 p-2 rounded-xl card-inset text-[11px]">
          <div class="min-w-0 text-[10px] t-muted leading-tight">
            ${u.created_at_jalali ? `<span class="block">${escapeHtml(u.created_at_jalali)}</span>` : ''}
            ${u.is_paying ? `<span class="t-success font-semibold">${Number(u.orders_count || 0)} ${_appTr('سفارش', 'orders')} · ${escapeHtml(dispAmt)}</span>` : `<span>${_appTr('بدون خرید', 'No orders')}</span>`}
          </div>
          <div class="flex items-center justify-end gap-1.5 min-w-0 max-w-[58%]" dir="rtl">
            ${usrStatusIcon}
            <b class="t-main font-bold truncate">${escapeHtml(u.label || '--')}</b>
            ${u.username && u.label !== `@${u.username}` ? `<span dir="ltr" class="text-[10px] t-info font-sans truncate">@${escapeHtml(u.username)}</span>` : ''}
          </div>
        </div>
      `;
    }).join('');
    return;
  }

  if (accounts.length === 0) {
    listEl.innerHTML = `<div class="text-center py-3 text-[11px] t-muted">${_appTr('هنوز سرویسی برای مشتریان ساخته نشده است.', 'No client services created yet.')}</div>`;
    return;
  }

  listEl.innerHTML = accounts.map((acc) => {
    const st = String(acc.status || '').toUpperCase();
    const statusIcon = typeof window.renderUserStatusBadge === 'function'
      ? window.renderUserStatusBadge({
        raw_status: st,
        is_expired: st === 'EXPIRED',
        is_disabled: st === 'DISABLED',
      }, { iconOnly: true, outlineOnly: true })
      : '';
    const usedStr = typeof fmtTraffic === 'function' ? fmtTraffic(acc.used_gb || 0) : escapeHtml(String(Number(acc.used_gb || 0).toFixed(1)));
    const totalStr = Number(acc.total_gb || 0) > 0
      ? (typeof fmtTraffic === 'function' ? fmtTraffic(acc.total_gb) : escapeHtml(String(Number(acc.total_gb).toFixed(0))))
      : escapeHtml(_appTr('نامحدود', 'Unlimited'));
    const accIdStr = escapeHtml(String(acc.id || ''));
    return `
      <div class="p-2 rounded-xl card-inset text-[11px] space-y-1.5">
        <div class="flex items-center justify-between gap-2">
          <div class="text-[10px] t-muted font-sans flex items-center gap-1 shrink-0" dir="ltr">${usedStr} / ${totalStr}</div>
          <div class="flex items-center justify-end gap-1.5 min-w-0" dir="ltr">
            <b class="t-main font-bold font-sans truncate">${escapeHtml(acc.username || '--')}</b>
            ${statusIcon}
          </div>
        </div>
        <div class="flex items-center justify-start gap-1.5">
          <button type="button" data-act="selectResellerClient" data-arg="${accIdStr}" class="btn btn-secondary px-2.5 py-1 rounded-lg text-[10px] font-bold">${_appTr('مدیریت', 'Manage')}</button>
          <button type="button" data-act="renewResellerClient" data-arg="${accIdStr}" class="btn btn-primary px-2.5 py-1 rounded-lg text-[10px] font-bold">${_appTr('تمدید', 'Renew')}</button>
        </div>
      </div>
    `;
  }).join('');
}

window.setResellerManageTab = function (tab) {
  _resellerManageTab = tab === 'users' ? 'users' : 'accounts';
  _renderResellerManageList();
  window.hapticFeedback?.('light');
};

window.selectResellerClient = function (accountId) {
  if (!accountId) return;
  window.currentAccountId = accountId;
  syncUserDataWithApi(accountId);
  if (typeof window.switchTab === 'function') window.switchTab('tab-dashboard');
  showToast?.(_appTr('🔄 سرویس مشتری فعال شد.', '🔄 Client service selected.'), 'info');
};

window.renewResellerClient = function (accountId) {
  if (!accountId) return;
  window.currentAccountId = accountId;
  syncUserDataWithApi(accountId);
  if (typeof window.switchTab === 'function') window.switchTab('tab-shop');
  showToast?.(_appTr('🛒 پلن تمدید را برای این سرویس انتخاب کنید.', '🛒 Choose a renewal plan for this client.'), 'info');
};

window.copyResellerInviteLink = function () {
  const link = String(window.lastUserData?.referral_link || '').trim();
  if (!link) return;
  if (typeof copyText === 'function') {
    copyText(link, _appTr('✅ لینک دعوت همکار کپی شد.', '✅ Reseller invite link copied.'));
  }
};

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initApp);
} else {
  initApp();
}

window.syncUserDataWithApi = syncUserDataWithApi;
window.hydrateUserInterface = hydrateUserInterface;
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
        if (window.showToast) window.showToast(_appTr('عضویت شما با موفقیت تأیید شد. خوش آمدید!', 'Membership verified! Welcome'));
        applySyncedUserData(res.data);
      dismissSplash();
      _scheduleSecondaryTabWarmup();
      } else {
        if (window.showToast) window.showToast(_appTr('هنوز در کانال عضو نشده‌اید. لطفاً ابتدا در کانال عضو شوید.', 'You have not joined the channel yet. Please join first.'));
      }
    } else {
      if (window.showToast) window.showToast(_appTr('خطا در ارتباط با سرور.', 'Server connection error.'));
    }
  } catch (err) {
    if (window.showToast) window.showToast(_appTr('خطا در بررسی عضویت کانال', 'Error checking channel membership'));
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origHtml || `<span class="inline-flex items-center gap-2">${uiIcon('sync', 'w-4 h-4')}<span>${_appTr('تأیید عضویت و ورود', 'Verify Membership & Enter')}</span></span>`;
    }
  }
}
window.checkJoinGateMembership = checkJoinGateMembership;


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
          'باشگاه VIP رمنا! هدیه مخفی (1 تیکت رایگان گردونه) قبلاً دریافت شده است.',
          'Remna VIP Club! Secret reward (1 free Lucky Wheel ticket) has already been claimed.'
        ), 'success', 4000);
      }
      return;
    }

    _easterEggInFlight = true;
    try {
      const res = window.api?.claimEasterEgg ? await window.api.claimEasterEgg() : null;
      if (res && res.ok) {
        localStorage.setItem('remna_vip_easter_claimed', '1');
        if (typeof window.renderProfileBadges === 'function' && window.lastUserData) {
          window.lastUserData.achievements = window.lastUserData.achievements || {};
          window.lastUserData.achievements.easter_egg_claimed = true;
          window.renderProfileBadges(window.lastUserData);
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
              'تبریک! ایستراگ مخفی را باز کردید و 1 تیکت رایگان گردونه شانس گرفتید',
              'Congrats! You unlocked the secret Easter Egg and earned 1 free Lucky Wheel ticket'
            ),
            'success',
            5000
          );
        }
        if (!res.already_claimed && typeof syncUserDataWithApi === 'function') {
          syncUserDataWithApi(window.currentAccountId);
        }
      } else if (typeof showToast === 'function') {
        showToast(res?.error || _appTr('تبریک! عضویت در باشگاه VIP رمنا فعال شد.', 'Congrats! Remna VIP Club membership activated.'), 'success', 4000);
      }
    } catch (e) {
      if (typeof showToast === 'function') {
        showToast(_appTr('تبریک! عضویت در باشگاه VIP رمنا فعال شد.', 'Congrats! Remna VIP Club membership activated.'), 'success', 4000);
      }
    } finally {
      _easterEggInFlight = false;
    }
  }
};

window.syncAllCurrencyViews = function() {
  if (_hydratingUserUi) return;
  try {
    const data = window.lastUserData;
    if (typeof window.syncWalletCurrencySelectorUi === 'function') {
      window.syncWalletCurrencySelectorUi();
    }
    renderWalletAndShopCurrency(data);
    renderReferralCommissionStat(data);
    renderProfileCompletion(data);
    renderLoyaltyCurrencySummary(data?.loyalty);
    if (typeof window.renderWalletTransactions === 'function') {
      window.renderWalletTransactions();
    }
    if ($('giftModal') && !$('giftModal').classList.contains('hidden')) {
      window.syncGiftModalCurrencyUI?.();
      window.renderGiftServiceSelectModalList?.();
      if (!window._giftSelectedService) window.populateGiftServices?.();
      if ($('giftHistoryView') && !$('giftHistoryView').classList.contains('hidden')) {
        window.loadGiftsHistory?.();
      }
    }
    if (typeof window.syncTransferModalCurrencyUI === 'function' && $('walletTransferModal') && !$('walletTransferModal').classList.contains('hidden')) {
      window.syncTransferModalCurrencyUI();
    }
    if (typeof window.syncTopupModalCurrencyUI === 'function' && $('topupModal') && !$('topupModal').classList.contains('hidden')) {
      window.syncTopupModalCurrencyUI();
    }
    if ($('loyaltyModal') && !$('loyaltyModal').classList.contains('hidden') && typeof window.openLoyaltyModal === 'function') {
      window.openLoyaltyModal();
    }
  } catch (err) {
    console.warn('[syncAllCurrencyViews] Error:', err);
  }
};
