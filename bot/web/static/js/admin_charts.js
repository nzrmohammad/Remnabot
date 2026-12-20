/**
 * RemnaAdmin Pro - Charts & Telemetry Module (admin_charts.js)
 * High-performance analytics, chart renderers and cluster overview.
 */
(function (window) {
  'use strict';

  const $ = id => document.getElementById(id);
  const api = window.api;
  const tg = window.Telegram?.WebApp;
  const formatNumber = window.formatNumber || (n => String(n));
  const dismissSplash = window.dismissSplash || (() => {});
  window.adminActions = window.adminActions || {};

  let cachedOverviewData = null;

  function animateCountUp(element, endVal, duration = 380) {
    if (!element) return;
    const target = Number(endVal);
    if (isNaN(target) || target <= 0) {
      element.innerText = formatNumber(endVal || 0);
      return;
    }
    const startTime = performance.now();
    function step(now) {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      const easeOut = 1 - Math.pow(1 - progress, 3);
      const current = Math.round(target * easeOut);
      element.innerText = formatNumber(current);
      if (progress < 1) {
        requestAnimationFrame(step);
      } else {
        element.innerText = formatNumber(target);
      }
    }
    requestAnimationFrame(step);
  }

  // --- 3. Theme Toggle ---
  const adminThemeToggle = $('adminThemeToggle');
  const adminThemeIcon = $('adminThemeIcon');
  const getInitialAdminTheme = () => {
    const saved = localStorage.getItem('remna_admin_theme');
    if (saved) return saved === 'dark';
    if (window.Telegram?.WebApp?.colorScheme) {
      return window.Telegram.WebApp.colorScheme === 'dark';
    }
    return !(window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches);
  };
  let isDark = getInitialAdminTheme();

  const getThemeColors = () => {
    if (typeof getChartThemeTokens === 'function') {
      const tokens = getChartThemeTokens(!isDark);
      return {
        ...tokens,
        legendText: tokens.legend,
      };
    }
    return {
      success: isDark ? '#34d399' : '#047857',
      accent: isDark ? '#38bdf8' : '#0369a1',
      warn: isDark ? '#fbbf24' : '#b45309',
      grid: isDark ? 'rgba(148, 163, 184, 0.14)' : 'rgba(148, 163, 184, 0.28)',
      tick: isDark ? '#94a3b8' : '#475569',
      legendText: isDark ? '#e2e8f0' : '#0f172a',
      pointBorder: isDark ? '#111a2e' : '#ffffff',
    };
  };

  const updateChartsTheme = () => {
    const colors = getThemeColors();
    const { grid, pointBorder, success, accent, warn } = colors;
    const tick = _getChartTickColor();
    const legendText = _getDoughnutLegendTextColor();
    if (typeof Chart !== 'undefined') {
      Chart.defaults.color = legendText;
    }

    const updateScaleChart = (chart) => {
      if (!chart) return;
      if (chart.options?.scales?.x?.ticks) chart.options.scales.x.ticks.color = tick;
      if (chart.options?.scales?.y?.ticks) chart.options.scales.y.ticks.color = tick;
      if (chart.options?.scales?.y?.grid) chart.options.scales.y.grid.color = grid;
      if (chart.options?.scales?.x?.grid) chart.options.scales.x.grid.color = grid;
      chart.update('none');
    };

    const updateDoughnutChart = (chart) => {
      if (!chart) return;
      _syncDoughnutLegendText(chart, legendText);
      chart.update('none');
    };

    updateScaleChart(salesChartInstance);
    if (monthlySalesChartInstance) {
      if (monthlySalesChartInstance.data?.datasets?.[0]) {
        monthlySalesChartInstance.data.datasets[0].borderColor = success;
        monthlySalesChartInstance.data.datasets[0].pointBackgroundColor = success;
        monthlySalesChartInstance.data.datasets[0].pointBorderColor = pointBorder;
      }
      updateScaleChart(monthlySalesChartInstance);
    }
    if (trafficChartInstance) {
      if (trafficChartInstance.data?.datasets?.[0]) {
        trafficChartInstance.data.datasets[0].borderColor = accent;
        trafficChartInstance.data.datasets[0].pointBackgroundColor = accent;
        trafficChartInstance.data.datasets[0].pointBorderColor = pointBorder;
      }
      updateScaleChart(trafficChartInstance);
    }
    if (hourlyChartInstance) {
      if (hourlyChartInstance.data?.datasets?.[0]) {
        const vals = currentHourlyDay === 'today' ? (lastHourlyDist?.data || []) : (lastHourlyDist?.yesterday_data || []);
        const curH = lastHourlyDist?.current_hour ?? 24;
        hourlyChartInstance.data.datasets[0].backgroundColor = _hourlyBarColors(vals, currentHourlyDay, curH);
        hourlyChartInstance.data.datasets[0].borderColor = warn;
        hourlyChartInstance.data.datasets[0].hoverBackgroundColor = isDark ? 'rgba(251, 191, 36, 0.95)' : 'rgba(217, 119, 6, 0.95)';
      }
      if (hourlyChartInstance.options?.plugins?.tooltip) {
        hourlyChartInstance.options.plugins.tooltip.backgroundColor = isDark ? '#0f172a' : '#ffffff';
        hourlyChartInstance.options.plugins.tooltip.titleColor = isDark ? '#ffffff' : '#0f172a';
        hourlyChartInstance.options.plugins.tooltip.bodyColor = isDark ? warn : '#b45309';
        hourlyChartInstance.options.plugins.tooltip.borderColor = isDark ? '#334155' : '#e2e8f0';
      }
      updateScaleChart(hourlyChartInstance);
    }
    updateScaleChart(retentionChartInstance);
    updateScaleChart(hwidChartInstance);
    updateScaleChart(topConsumersChartInstance);

    updateDoughnutChart(locationChartInstance);
    updateDoughnutChart(planSalesChartInstance);
    updateDoughnutChart(platformChartInstance);
    updateDoughnutChart(paymentChartInstance);
    updateDoughnutChart(churnChartInstance);
  };

  const applyThemeClasses = () => {
    if (isDark) {
      document.documentElement.classList.add('dark');
      document.documentElement.classList.remove('theme-light');
      if (adminThemeIcon) adminThemeIcon.innerHTML = `<img src="/static/img/icons/sun.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 transition" alt="تم روشن" width="16" height="16" />`;
    } else {
      document.documentElement.classList.remove('dark');
      document.documentElement.classList.add('theme-light');
      if (adminThemeIcon) adminThemeIcon.innerHTML = `<img src="/static/img/icons/moon.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 transition" alt="تم تاریک" width="16" height="16" />`;
    }
    try {
      const tg = window.Telegram?.WebApp;
      if (tg) {
        if (typeof window.syncTelegramChromeColors === 'function') {
          window.syncTelegramChromeColors(!isDark, tg);
        } else {
          const hColor = isDark ? '#111a2e' : '#ffffff';
          const bColor = isDark ? '#0c1220' : '#f8fafc';
          if (tg.setHeaderColor) tg.setHeaderColor(hColor);
          if (tg.setBackgroundColor) tg.setBackgroundColor(bColor);
        }
        window.syncTelegramThemeParams?.(tg);
      }
    } catch (e) {}
  };

  // Apply initial theme immediately (saved or auto-detected)
  applyThemeClasses();

  try {
    window.Telegram?.WebApp?.onEvent('themeChanged', () => {
      if (!localStorage.getItem('remna_admin_theme')) {
        isDark = window.Telegram.WebApp.colorScheme === 'dark';
        applyThemeClasses();
        updateChartsTheme();
      } else {
        window.syncTelegramThemeParams?.(window.Telegram.WebApp);
      }
    });
  } catch (e) {}

  adminThemeToggle?.addEventListener('click', () => {
    isDark = !isDark;
    localStorage.setItem('remna_admin_theme', isDark ? 'dark' : 'light');
    applyThemeClasses();
    updateChartsTheme();
    if (window.hapticFeedback) window.hapticFeedback('impact');
  });


  // --- 4. Overview & Cluster Metrics ---
  async function syncAdminOverview(isForce = false) {
    try {
      const params = isForce ? { refresh: 1, t: Date.now() } : {};
      const res = await window.api.getAdminOverview(params);
      if (!res || !res.ok || !res.data) {
        dismissSplash();
        return;
      }

      const data = res.data;
      cachedOverviewData = data;
      window.lastAdminOverview = data;
      window.applyAdminRbacPermissions?.(data.admin_role, data.admin_permissions);
      const m = data.metrics || {};
      const nodes = data.nodes || [];

      // KPI Cards with smooth CountUp ticker
      const totalU = $('adminTotalUsers');
      if (totalU) animateCountUp(totalU, m.total_users || 0);

      const activeU = $('adminActiveUsers');
      if (activeU) activeU.innerText = `${formatNumber(m.active_panel_users || 0)} اکانت فعال پنل`;

      const rev = $('adminTodayRevenue');
      if (rev) animateCountUp(rev, m.today_revenue_toman || 0);

      // Traffic: format via SSOT fmtTraffic (handles TB auto-conversion & BiDi isolation)
      const bw = $('adminMonthTraffic');
      if (bw) {
        bw.innerHTML = fmtTraffic(m.month_traffic_gb, { html: true });
      }

      const onDev = $('adminOnlineDevices');
      if (onDev) animateCountUp(onDev, m.online_devices || 0);

      // Infra-Billing & Net Profit Analytics
      const mRev = $('adminMonthlyRevenue');
      if (mRev) animateCountUp(mRev, m.monthly_revenue_toman || 0);

      const splitRow = $('adminRevenueSplitRow');
      if (splitRow) {
        const newAmt = Number(m.new_sales_30d_toman || 0);
        const renAmt = Number(m.renewals_30d_toman || 0);
        if (newAmt > 0 || renAmt > 0) {
          splitRow.innerHTML = `<span class="t-accent font-bold">جدید: <b class="font-sans num-bidi">${formatNumber(newAmt)}</b></span><span>·</span><span class="t-success font-bold">تمدید: <b class="font-sans num-bidi">${formatNumber(renAmt)}</b></span>`;
          splitRow.classList.remove('hidden');
        } else {
          splitRow.classList.add('hidden');
        }
      }

      const topPartnersRow = $('adminTopPartnersRow');
      if (topPartnersRow) {
        const topP = Array.isArray(m.top_partners) ? m.top_partners : [];
        if (topP.length) {
          const best = topP[0];
          const pName = best.username ? `@${best.username}` : (best.full_name || String(best.telegram_id));
          topPartnersRow.innerHTML = `<span>🏆 همکار برتر:</span> <b dir="ltr" class="t-main">${escapeHtml(pName)}</b> <span dir="rtl" class="t-success font-sans inline-flex items-center gap-0.5">(<span dir="ltr" class="num-bidi">${formatNumber(best.commission_toman || 0)}</span><span>ت</span>)</span>`;
          topPartnersRow.classList.remove('hidden');
        } else {
          topPartnersRow.classList.add('hidden');
        }
      }

      const iCost = $('adminTotalInfraCost');
      if (iCost) animateCountUp(iCost, m.total_infra_cost_toman || 0);

      const nProf = $('adminNetProfit');
      if (nProf) {
        const netVal = Number(m.net_profit_toman || 0);
        const sign = netVal > 0 ? '+' : (netVal < 0 ? '-' : '');
        nProf.innerHTML = `<span dir="ltr">${sign}${formatNumber(Math.abs(netVal))}</span>`;
        nProf.className = netVal >= 0
          ? 't-success font-sans font-black text-lg'
          : 't-danger font-sans font-black text-lg';
      }

      const pMargin = $('adminProfitMarginBadge');
      if (pMargin) {
        const hasRevenue = Number(m.monthly_revenue_toman || 0) > 0;
        const marginVal = m.profit_margin_percent;
        if (!hasRevenue || marginVal === null || marginVal === undefined) {
          pMargin.innerText = 'مارجین: —';
          pMargin.className = 'text-[10px] font-sans font-bold bg-transparent text-slate-400 border border-slate-600/40 px-1.5 py-0.5 rounded-md';
        } else {
          const sign = marginVal > 0 ? '+' : (marginVal < 0 ? '-' : '');
          const absVal = Math.abs(marginVal);
          pMargin.innerHTML = `<span class="inline-flex items-center gap-0.5" dir="rtl"><span>مارجین:</span><span class="inline-flex items-center font-sans" dir="ltr"><span>${sign}</span><span>${absVal}</span><span>%</span></span></span>`;
          pMargin.className = marginVal >= 0
            ? 'text-[10px] font-sans font-bold bg-transparent text-emerald-400 border border-emerald-500/30 px-1.5 py-0.5 rounded-md'
            : 'text-[10px] font-sans font-bold bg-transparent text-rose-400 border border-rose-500/30 px-1.5 py-0.5 rounded-md';
        }
      }

      const costGb = $('adminAvgCostPerGb');
      if (costGb) costGb.innerText = formatNumber(m.avg_cost_per_gb || 0);
      window.clearSkeletonValues?.('#tab-admin-overview');

      // Dynamic Pending Tasks Alert Banner (Hidden if no pending tasks)
      const pendingBox = $('adminPendingBanner');
      const pendingSum = $('adminPendingSummary');
      const viewPendingBtn = $('viewPendingBtn');
      const pTopups = m.pending_topups || 0;
      const offNodes = m.offline_nodes || 0;

      if (pTopups > 0 || offNodes > 0) {
        const parts = [];
        if (pTopups > 0) parts.push(`${formatNumber(pTopups)} فیش واریزی در انتظار`);
        if (offNodes > 0) parts.push(`${formatNumber(offNodes)} سرور آفلاین`);

        if (pendingSum) pendingSum.innerText = parts.join(' + ');
        if (pendingBox) pendingBox.classList.remove('hidden');
        if (viewPendingBtn) viewPendingBtn.classList.remove('hidden');
      } else {
        if (pendingBox) pendingBox.classList.add('hidden');
      }

      // Notification Ping Badges for Pending Topups
      const topupPing = $('topupsPendingPingBadge');
      const financeNavPing = $('financeNavPingBadge');
      if (pTopups > 0) {
        topupPing?.classList.remove('hidden');
        financeNavPing?.classList.remove('hidden');
      } else {
        topupPing?.classList.add('hidden');
        financeNavPing?.classList.add('hidden');
      }

      // Cluster Status Header Bar
      const onlineNodes = nodes.filter(n => (n.status || '').toUpperCase() === 'ONLINE').length;
      const clusterText = $('adminClusterStatusText');
      if (clusterText) {
        clusterText.innerHTML = `وضعیت کلاستر: <b class="text-emerald-400">${formatNumber(onlineNodes)} از ${formatNumber(nodes.length)} نود آنلاین</b>`;
      }
      const syncText = $('adminLastSyncText');
      if (syncText) syncText.innerText = 'Sync: آنلاین';

      // Render Dashboard Analytics Charts
      cachedOverviewData = data;
      if (data.rates) {
        if (data.rates.usdt_rate_toman) window.currentUsdRate = Number(data.rates.usdt_rate_toman);
        if (data.rates.eur_rate_toman) window.currentEurRate = Number(data.rates.eur_rate_toman);
      }
      if (data.charts) {
        const c = data.charts;
        if (typeof Chart === 'undefined' && typeof window.ensureChart === 'function') {
          try { await window.ensureChart(); } catch (e) {}
        }
        if (typeof Chart !== 'undefined') {
          Chart.defaults.color = isDark ? '#f8fafc' : '#0f172a';
          Chart.defaults.font.family = 'Vazirmatn';
          _renderedOverviewTabs.clear();
          _renderedOverviewTabs.add(_activeOverviewSubtab);
          renderActiveOverviewSubtabCharts(c, _activeOverviewSubtab);
        }
      }

      // Render Accordion Nodes
      if (window.renderOverviewNodes) window.renderOverviewNodes(nodes);
      if (window.renderFullNodes) window.renderFullNodes(nodes);
      dismissSplash();
    } catch (err) {
      console.error('Failed to sync admin overview:', err);
      dismissSplash();
    }
  }

  if (typeof Chart !== 'undefined') {
    Chart.defaults.color = isDark ? '#f8fafc' : '#0f172a';
    Chart.defaults.font.family = 'Vazirmatn';
  }
  function _toggleAdminChartEmpty(overlayId, hasData, hideCanvas = null) {
    const el = $(overlayId);
    if (el) el.classList.toggle('hidden', Boolean(hasData));
    if (hideCanvas) hideCanvas.classList.toggle('invisible', !hasData);
  }

  let salesChartInstance = null;
  function renderAdminSalesChart(labels, values) {
    const canvas = $('adminSalesChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const totalSum = (values || []).reduce((a, b) => a + b, 0);
    const totalEl = $('salesChartTotal');
    if (totalEl) totalEl.innerHTML = `<span class="font-sans font-bold t-main">${formatNumber(totalSum)}</span> <span class="t-muted">تومان</span>`;

    _toggleAdminChartEmpty('adminSalesEmptyOverlay', totalSum > 0);

    if (salesChartInstance) {
      salesChartInstance.data.labels = labels;
      salesChartInstance.data.datasets[0].data = values;
      salesChartInstance.update();
      return;
    }

    salesChartInstance = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: [{
          label: 'درآمد (تومان)',
          data: values,
          backgroundColor: 'rgba(59, 130, 246, 0.75)',
          hoverBackgroundColor: 'rgba(96, 165, 250, 1)',
          borderRadius: 6,
          borderSkipped: false,
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: _chartWaveAnimation(28),
        plugins: {
          legend: { display: false },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            callbacks: {
              label: (ctx) => typeof fmtMoney === 'function' ? fmtMoney(ctx.raw) : `${formatNumber(ctx.raw)} تومان`
            }
          }
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: isDark ? '#cbd5e1' : '#0f172a', font: { family: 'Vazirmatn', size: 9 } }
          },
          y: {
            beginAtZero: true,
            suggestedMax: (values && values.some(v => v > 0)) ? undefined : 100000,
            grid: { color: isDark ? 'rgba(51, 65, 85, 0.3)' : 'rgba(203, 213, 225, 0.7)' },
            ticks: {
              color: isDark ? '#cbd5e1' : '#0f172a',
              font: { family: 'Vazirmatn', size: 9 },
              callback: (val) => typeof fmtCompact === 'function' ? fmtCompact(val) : (val >= 1000000 ? `${(val/1000000).toFixed(1)}M` : (val >= 1000 ? `${(val/1000).toFixed(0)}K` : val))
            }
          }
        }
      }
    });
  }

  let monthlySalesChartInstance = null;
  function renderAdminMonthlySalesChart(labels, values, totalSum) {
    const canvas = $('adminMonthlySalesChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const total = totalSum != null ? totalSum : (values || []).reduce((a, b) => a + b, 0);
    const totalEl = $('monthlySalesChartTotal');
    if (totalEl) totalEl.innerHTML = `<span class="font-sans font-bold t-main">${formatNumber(total)}</span> <span class="t-muted">تومان</span>`;

    const emptyMonthlyOverlay = $('adminMonthlySalesEmptyOverlay');
    if (emptyMonthlyOverlay) {
      if (total === 0) emptyMonthlyOverlay.classList.remove('hidden');
      else emptyMonthlyOverlay.classList.add('hidden');
    }

    if (monthlySalesChartInstance) {
      monthlySalesChartInstance.data.labels = labels || [];
      monthlySalesChartInstance.data.datasets[0].data = values || [];
      monthlySalesChartInstance.update();
      return;
    }

    const gradient = ctx.createLinearGradient(0, 0, 0, 140);
    gradient.addColorStop(0, 'rgba(16, 185, 129, 0.40)');
    gradient.addColorStop(1, 'rgba(16, 185, 129, 0.0)');

    const tc = getThemeColors();
    monthlySalesChartInstance = new Chart(ctx, {
      type: 'line',
      data: {
        labels: labels || [],
        datasets: [{
          label: 'فروش 30 روزه (تومان)',
          data: values || [],
          borderColor: tc.success,
          borderWidth: 2,
          backgroundColor: gradient,
          fill: true,
          tension: 0.35,
          pointRadius: (ctx) => ((labels || []).length > 15 ? 1 : 2),
          pointHoverRadius: 5,
          pointBackgroundColor: tc.success,
          pointBorderColor: tc.pointBorder,
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: _chartWaveAnimation(28),
        plugins: {
          legend: { display: false },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            callbacks: {
              label: (ctx) => typeof fmtMoney === 'function' ? fmtMoney(ctx.raw) : `${formatNumber(ctx.raw)} تومان`
            }
          }
        },
        scales: {
          x: {
            grid: { display: true, color: tc.grid },
            ticks: {
              color: tc.tick,
              font: { family: 'Vazirmatn', size: 9 },
              maxTicksLimit: 10,
            }
          },
          y: {
            beginAtZero: true,
            suggestedMax: (values && values.some(v => v > 0)) ? undefined : 100000,
            grid: { color: tc.grid },
            ticks: {
              color: tc.tick,
              font: { family: 'Vazirmatn', size: 9 },
              callback: (val) => typeof fmtCompact === 'function' ? fmtCompact(val) : (val >= 1000000 ? `${(val/1000000).toFixed(1)}M` : (val >= 1000 ? `${(val/1000).toFixed(0)}K` : val))
            }
          }
        }
      }
    });
  }

  let trafficChartInstance = null;
  function renderAdminTrafficChart(labels, values, totalGb, todayGb) {
    const canvas = $('adminTrafficChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const currentToday = Number(todayGb || (values && values[values.length - 1]) || 0);
    const totalEl = $('trafficChartTotal');
    if (totalEl) {
      totalEl.innerHTML = `<span class="t-main font-bold font-sans text-xs">${fmtTraffic(totalGb || currentToday || 0, { html: true })}</span>`;
    }
    const hasTrafficData = Array.isArray(values) && values.some(v => Number(v) > 0);
    _toggleAdminChartEmpty('adminTrafficEmptyOverlay', hasTrafficData);

    if (trafficChartInstance) {
      trafficChartInstance.data.labels = labels;
      trafficChartInstance.data.datasets[0].data = values;
      trafficChartInstance.update();
      return;
    }

    const gradient = ctx.createLinearGradient(0, 0, 0, 140);
    gradient.addColorStop(0, 'rgba(6, 182, 212, 0.45)');
    gradient.addColorStop(1, 'rgba(6, 182, 212, 0.0)');

    const tc = getThemeColors();
    trafficChartInstance = new Chart(ctx, {
      type: 'line',
      data: {
        labels: labels,
        datasets: [{
          label: 'مصرف ترافیک (GB)',
          data: values,
          borderColor: tc.accent,
          borderWidth: 2.5,
          backgroundColor: gradient,
          fill: true,
          tension: 0.35,
          pointBackgroundColor: tc.accent,
          pointBorderColor: tc.pointBorder,
          pointBorderWidth: 1.5,
          pointRadius: 3.5,
          pointHoverRadius: 5.5,
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: _chartWaveAnimation(28),
        plugins: {
          legend: { display: false },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            callbacks: {
              label: (ctx) => `مصرف: ${fmtTraffic(ctx.raw, { html: false, isolate: true })}`
            }
          }
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: tc.tick, font: { family: 'Vazirmatn', size: 9 } }
          },
          y: {
            beginAtZero: true,
            suggestedMax: (values && values.some(v => v > 0)) ? undefined : 10,
            grid: { color: tc.grid },
            ticks: {
              color: tc.tick,
              font: { family: 'Vazirmatn', size: 9 },
              callback: (val) => fmtTraffic(val, { html: false, isolate: true })
            }
          }
        }
      }
    });
  }

  function _isAdminChartDark() {
    return !document.documentElement.classList.contains('theme-light');
  }

  function _getDoughnutLegendTextColor() {
    return _isAdminChartDark() ? '#f1f5f9' : '#0f172a';
  }

  function _getChartTickColor() {
    return _isAdminChartDark() ? '#cbd5e1' : '#334155';
  }

  function _syncDoughnutLegendText(chart, explicitColor) {
    if (!chart) return;
    const textColor = explicitColor || _getDoughnutLegendTextColor();
    if (chart.options?.plugins?.legend?.labels) {
      chart.options.plugins.legend.labels.color = textColor;
    }
    if (chart.legend?.options?.labels) {
      chart.legend.options.labels.color = textColor;
    }
    if (chart.legend?.legendItems) {
      chart.legend.legendItems.forEach((item) => {
        item.fontColor = textColor;
        item.color = textColor;
      });
    }
  }

  const _doughnutLegendThemePlugin = {
    id: 'remnaDoughnutLegendTheme',
    beforeDraw(chart) {
      _syncDoughnutLegendText(chart);
    }
  };

  function createDoughnutLegendLabels() {
    const initialColor = _getDoughnutLegendTextColor();
    return {
      usePointStyle: true,
      pointStyle: 'circle',
      boxWidth: 7,
      boxHeight: 7,
      padding: 10,
      color: initialColor,
      font: { family: 'Vazirmatn', size: 10.5, weight: '700' },
      generateLabels: (chart) => {
        const data = chart.data;
        if (!data.labels?.length || !data.datasets?.length) return [];
        const dataset = data.datasets[0];
        const textColor = _getDoughnutLegendTextColor();
        return data.labels.map((label, i) => {
          const fill = Array.isArray(dataset.backgroundColor) ? dataset.backgroundColor[i] : dataset.backgroundColor;
          return {
            text: label,
            fontColor: textColor,
            color: textColor,
            fillStyle: fill,
            strokeStyle: fill,
            lineWidth: 0,
            pointStyle: 'circle',
            hidden: isNaN(dataset.data[i]) || chart.getDataVisibility(i) === false,
            index: i,
            datasetIndex: 0
          };
        });
      }
    };
  }

  let locationChartInstance = null;
  function renderAdminLocationChart(locationShare) {
    const canvas = $('adminLocationChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const hasData = Boolean(locationShare?.has_data && locationShare?.data?.length && locationShare.data.some(v => v > 0));
    _toggleAdminChartEmpty('adminLocationEmptyOverlay', hasData, canvas);
    const labels = hasData
      ? (locationShare.labels || []).map(l => (l || '').trim() || '🌐')
      : ['بدون مصرف'];
    const values = hasData ? locationShare.data : [1];
    const unit = locationShare?.unit || 'GB';
    const bgColors = hasData ? getDonutPalette(!isDark) : ['rgba(100, 116, 139, 0.4)'];

    if (locationChartInstance) {
      locationChartInstance.data.labels = labels;
      locationChartInstance.data.datasets[0].data = values;
      locationChartInstance.data.datasets[0].backgroundColor = bgColors;
      _syncDoughnutLegendText(locationChartInstance);
      locationChartInstance.update();
      return;
    }

    locationChartInstance = new Chart(ctx, {
      type: 'doughnut',
      plugins: [_doughnutLegendThemePlugin],
      data: {
        labels: labels,
        datasets: [{
          data: values,
          backgroundColor: bgColors,
          borderWidth: 0,
          borderColor: 'transparent',
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '68%',
        plugins: {
          legend: {
            position: 'bottom',
            rtl: false,
            textDirection: 'ltr',
            labels: createDoughnutLegendLabels()
          },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            callbacks: {
              label: (ctx) => hasData ? `${ctx.label}: ${typeof fmtTraffic === 'function' ? fmtTraffic(ctx.raw, { html: false, isolate: true }) : `${formatNumber(ctx.raw)} ${unit}`}` : 'داده‌ای برای سرورها ثبت نشده است'
            }
          }
        }
      }
    });
  }

  let hourlyChartInstance = null;
  let currentHourlyDay = 'today';
  let lastHourlyDist = null;

  function updateHourlyBadge() {
    const peakBadge = $('peakHourBadge');
    if (!peakBadge || !lastHourlyDist) return;
    const isToday = currentHourlyDay === 'today';
    const peakStr = isToday ? lastHourlyDist.peak_hour : lastHourlyDist.yesterday_peak_hour;
    if (peakStr) {
      peakBadge.innerText = `Peak: ${peakStr}`;
    } else if (lastHourlyDist.is_real_telemetry) {
      peakBadge.innerText = isToday ? 'تله‌متری زنده' : 'ترافیک نامشخص';
    } else {
      peakBadge.innerText = 'در حال ثبت اسنپ‌شات';
    }
  }

  function _hourlyBarCountries(dist, day) {
    const raw = day === 'today' ? (dist?.today_countries || []) : (dist?.yesterday_countries || []);
    return Array.isArray(raw) ? raw.map(c => (c ? String(c).trim().toUpperCase() : '')) : [];
  }

  function _hasValidBarCountries(countries) {
    return Array.isArray(countries) && countries.some(c => /^[A-Z]{2}$/.test(c));
  }

  const _HOURLY_COUNTRY_RGB = {
    TR: [244, 63, 94],    // Crimson / Rose Red (Turkey)
    NL: [56, 189, 248],   // Luminous Ocean Sky (Netherlands)
    DE: [245, 158, 11],   // Warm German Gold / Amber (Germany)
    US: [99, 102, 241],   // Electric Indigo (USA)
    GB: [168, 85, 247],   // Royal Violet (UK)
    FR: [59, 130, 246],   // Cobalt Blue (France)
    FI: [34, 211, 238],   // Nordic Ice Cyan (Finland)
    SE: [14, 165, 233],   // Arctic Sky (Sweden)
    IR: [16, 185, 129],   // Emerald Green (Iran)
    AE: [20, 184, 166],   // Persian Gulf Teal (UAE)
    CA: [239, 68, 68],    // Maple Red (Canada)
    JP: [236, 72, 153],   // Sakura Pink (Japan)
    SG: [251, 113, 133],  // Coral Rose (Singapore)
    PL: [225, 29, 72],    // Ruby Red (Poland)
    AT: [249, 115, 22],   // Warm Orange (Austria)
  };

  function _hourlyBarPalette(values, day, curH, countries = [], ctx = null) {
    const arr = Array.isArray(values) ? values.map(v => Number(v) || 0) : [];
    const ccArr = Array.isArray(countries) ? countries : [];
    const maxVal = arr.length ? Math.max(...arr) : 0;
    const peakThreshold = maxVal > 0 ? maxVal * 0.85 : Infinity;
    const canGrad = Boolean(ctx && typeof ctx.createLinearGradient === 'function');
    const h = (ctx && ctx.canvas && ctx.canvas.clientHeight) ? ctx.canvas.clientHeight : 160;
    const bgColors = [];
    const borderColors = [];
    const hoverColors = [];

    arr.forEach((val, idx) => {
      const isFuture = day === 'today' && idx > curH;
      if (isFuture || val <= 0) {
        bgColors.push(isDark ? 'rgba(148, 163, 184, 0.14)' : 'rgba(148, 163, 184, 0.20)');
        borderColors.push(isDark ? 'rgba(148, 163, 184, 0.24)' : 'rgba(100, 116, 139, 0.26)');
        hoverColors.push(isDark ? 'rgba(148, 163, 184, 0.28)' : 'rgba(148, 163, 184, 0.34)');
        return;
      }
      const cc = String(ccArr[idx] || '').trim().toUpperCase();
      const isPeak = val >= peakThreshold;
      const ratio = maxVal > 0 ? Math.min(1, val / maxVal) : 0;
      const rgb = _HOURLY_COUNTRY_RGB[cc]
        || (isPeak ? [249, 115, 22] : (isDark ? [56, 189, 248] : [14, 165, 233]));
      const [r, g, b] = rgb;
      const topA = isPeak ? 0.96 : (isDark ? (0.72 + ratio * 0.22) : (0.86 + ratio * 0.12));
      const botA = isPeak ? (isDark ? 0.42 : 0.72) : (isDark ? 0.26 : 0.62);
      const lr = Math.min(255, r + 26);
      const lg = Math.min(255, g + 26);
      const lb = Math.min(255, b + 26);

      if (canGrad) {
        const grad = ctx.createLinearGradient(0, 16, 0, Math.max(96, h - 14));
        grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${topA.toFixed(2)})`);
        grad.addColorStop(1, isDark
          ? `rgba(${r}, ${g}, ${b}, ${botA.toFixed(2)})`
          : `rgba(${lr}, ${lg}, ${lb}, ${botA.toFixed(2)})`);
        bgColors.push(grad);
      } else {
        bgColors.push(`rgba(${r}, ${g}, ${b}, ${topA.toFixed(2)})`);
      }
      borderColors.push(isPeak
        ? `rgba(${Math.min(255, r + 45)}, ${Math.min(255, g + 45)}, ${Math.min(255, b + 45)}, 0.98)`
        : `rgba(${r}, ${g}, ${b}, ${isDark ? '0.88' : '0.92'})`);
      hoverColors.push(`rgba(${r}, ${g}, ${b}, 1)`);
    });
    return { bgColors, borderColors, hoverColors };
  }

  function _chartWaveAnimation(staggerMs = 18) {
    const reduced = typeof window !== 'undefined'
      && typeof window.matchMedia === 'function'
      && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced) return false;
    return {
      duration: 680,
      easing: 'easeOutQuart',
      delay: (c) => (c.type === 'data' && c.mode === 'default' ? Math.min(c.dataIndex * staggerMs, 420) : 0),
    };
  }

  function switchHourlyChartDay(day = 'today') {
    currentHourlyDay = day;
    const todayBtn = $('hourlyChartTodayBtn');
    const yestBtn = $('hourlyChartYesterdayBtn');
    if (todayBtn && yestBtn) {
      const activeCls = 'px-2.5 py-1 rounded-lg font-bold text-xs bg-amber-500 text-slate-950 shadow-sm transition';
      const inactiveCls = 'px-2.5 py-1 rounded-lg font-medium text-xs t-muted hover:t-main bg-transparent transition';
      if (day === 'today') {
        todayBtn.className = activeCls;
        yestBtn.className = inactiveCls;
      } else {
        yestBtn.className = activeCls;
        todayBtn.className = inactiveCls;
      }
    }
    updateHourlyBadge();
    if (!hourlyChartInstance || !lastHourlyDist) return;
    const vals = day === 'today' ? (lastHourlyDist.data || []) : (lastHourlyDist.yesterday_data || []);
    const countries = _hourlyBarCountries(lastHourlyDist, day);
    const showFlags = _hasValidBarCountries(countries);
    const curH = lastHourlyDist.current_hour ?? 24;
    _toggleAdminChartEmpty('adminHourlyEmptyOverlay', Array.isArray(vals) && vals.some(v => Number(v) > 0));
    hourlyChartInstance.data.datasets[0].data = vals;
    const pal = _hourlyBarPalette(vals, day, curH, countries, hourlyChartInstance.ctx || $('adminHourlyChart')?.getContext?.('2d'));
    hourlyChartInstance.data.datasets[0].backgroundColor = pal.bgColors;
    hourlyChartInstance.data.datasets[0].borderColor = pal.borderColors;
    hourlyChartInstance.data.datasets[0].hoverBackgroundColor = pal.hoverColors;
    if (hourlyChartInstance.options?.layout?.padding) {
      hourlyChartInstance.options.layout.padding.top = showFlags ? 20 : 4;
    }
    if (hourlyChartInstance.options?.plugins) {
      hourlyChartInstance.options.plugins.barCountryFlags = showFlags ? { countries } : undefined;
    }
    hourlyChartInstance.update();
    if (window.hapticFeedback) window.hapticFeedback('selection');
  }
  window.switchHourlyChartDay = switchHourlyChartDay;

  function renderAdminHourlyChart(hourlyDist) {
    const canvas = $('adminHourlyChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    lastHourlyDist = hourlyDist;
    const labels = hourlyDist?.labels || [];
    const values = currentHourlyDay === 'today' ? (hourlyDist?.data || []) : (hourlyDist?.yesterday_data || []);
    const countries = _hourlyBarCountries(hourlyDist, currentHourlyDay);
    const showFlags = _hasValidBarCountries(countries);
    const curH = hourlyDist?.current_hour ?? 24;
    const pal = _hourlyBarPalette(values, currentHourlyDay, curH, countries, ctx);
    _toggleAdminChartEmpty('adminHourlyEmptyOverlay', Array.isArray(values) && values.some(v => Number(v) > 0));
    updateHourlyBadge();

    const barFlagFillMode = typeof window.getUserChartBarFlagFillMode === 'function'
      ? window.getUserChartBarFlagFillMode()
      : 'off';
    const hasBarCountries = _hasValidBarCountries(countries);
    const barFlagsCfg = hasBarCountries && (showFlags || barFlagFillMode !== 'off')
      ? { countries, showTopFlags: showFlags, fillMode: barFlagFillMode }
      : undefined;

    if (hourlyChartInstance) {
      hourlyChartInstance.data.labels = labels;
      hourlyChartInstance.data.datasets[0].data = values;
      hourlyChartInstance.data.datasets[0].backgroundColor = pal.bgColors;
      hourlyChartInstance.data.datasets[0].borderColor = pal.borderColors;
      hourlyChartInstance.data.datasets[0].hoverBackgroundColor = pal.hoverColors;
      if (hourlyChartInstance.options?.layout?.padding) {
        hourlyChartInstance.options.layout.padding.top = showFlags ? 20 : 4;
      }
      if (hourlyChartInstance.options?.plugins) {
        hourlyChartInstance.options.plugins.barCountryFlags = barFlagsCfg;
      }
      hourlyChartInstance.options.scales.y.suggestedMax = (values && values.some(v => v > 0)) ? undefined : 1;
      hourlyChartInstance.update();
      return;
    }

    const tc = getThemeColors();
    const flagPlugin = (typeof window._barCountryFlagsPlugin === 'object' && window._barCountryFlagsPlugin)
      ? [window._barCountryFlagsPlugin]
      : [];
    hourlyChartInstance = new Chart(ctx, {
      type: 'bar',
      plugins: flagPlugin,
      data: {
        labels: labels,
        datasets: [{
          label: 'مصرف ساعتی (GB)',
          data: values,
          backgroundColor: pal.bgColors,
          hoverBackgroundColor: pal.hoverColors,
          borderColor: pal.borderColors,
          borderWidth: 1,
          borderRadius: 6,
          borderSkipped: false,
          maxBarThickness: 18,
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: _chartWaveAnimation(18),
        layout: {
          padding: { top: showFlags ? 20 : 4 }
        },
        plugins: {
          barCountryFlags: barFlagsCfg,
          legend: { display: false },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            backgroundColor: isDark ? '#0f172a' : '#ffffff',
            titleColor: isDark ? '#ffffff' : '#0f172a',
            bodyColor: isDark ? tc.warn : '#b45309',
            borderColor: isDark ? '#334155' : '#e2e8f0',
            borderWidth: 1,
            callbacks: {
              label: (ctx) => {
                const val = ctx.raw != null ? ctx.raw : 0;
                const usageLine = `ساعت ${ctx.label}: ${fmtTraffic(val, { html: false, isolate: true })}`;
                const ccList = ctx.chart?.options?.plugins?.barCountryFlags?.countries || [];
                const cc = String(ccList[ctx.dataIndex] || '').trim().toUpperCase();
                if (Number(val) > 0 && /^[A-Z]{2}$/.test(cc)) {
                  const info = typeof getCountryInfo === 'function' ? getCountryInfo(cc) : null;
                  const cName = info ? info.nameFa : cc;
                  const cFlag = typeof getFlagEmoji === 'function' ? getFlagEmoji(cc) : cc;
                  return [usageLine, `کشور غالب: ${cFlag} ${cName}`];
                }
                return usageLine;
              }
            }
          }
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: {
              color: tc.tick,
              font: { family: 'Vazirmatn', size: 10 },
              maxTicksLimit: 12,
            }
          },
          y: {
            beginAtZero: true,
            suggestedMax: (values && values.some(v => v > 0)) ? undefined : 1,
            grid: { color: tc.grid },
            ticks: {
              color: tc.tick,
              font: { family: 'Vazirmatn', size: 10 },
              callback: (val) => fmtTraffic(val, { html: false, isolate: true })
            }
          }
        }
      }
    });
  }
  window.renderAdminHourlyChart = renderAdminHourlyChart;

  let retentionChartInstance = null;
  function renderAdminRetentionChart(retentionTrend) {
    const canvas = $('adminRetentionChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const labels = retentionTrend?.labels || [];
    const newSales = retentionTrend?.new_sales || [];
    const renewalSales = retentionTrend?.renewal_sales || [];
    const totalRetentionUsers = [...(newSales || []), ...(renewalSales || [])].reduce((a, b) => a + b, 0);

    _toggleAdminChartEmpty('adminRetentionEmptyOverlay', totalRetentionUsers > 0);

    if (retentionChartInstance) {
      retentionChartInstance.data.labels = labels;
      retentionChartInstance.data.datasets[0].data = newSales;
      retentionChartInstance.data.datasets[1].data = renewalSales;
      retentionChartInstance.options.scales.y.suggestedMax = (totalRetentionUsers > 0) ? undefined : 5;
      retentionChartInstance.update();
      return;
    }

    retentionChartInstance = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: [
          {
            label: 'کاربر جدید',
            data: newSales,
            backgroundColor: 'rgba(16, 185, 129, 0.85)',
            hoverBackgroundColor: 'rgba(52, 211, 153, 1)',
            borderRadius: 4,
            borderSkipped: false,
          },
          {
            label: 'تمدید اشتراک',
            data: renewalSales,
            backgroundColor: 'rgba(59, 130, 246, 0.85)',
            hoverBackgroundColor: 'rgba(96, 165, 250, 1)',
            borderRadius: 4,
            borderSkipped: false,
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: _chartWaveAnimation(28),
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${formatNumber(ctx.raw)} کاربر`
            }
          }
        },
        scales: {
          x: {
            stacked: true,
            grid: { display: false },
            ticks: { color: isDark ? '#cbd5e1' : '#0f172a', font: { family: 'Vazirmatn', size: 9 } }
          },
          y: {
            stacked: true,
            beginAtZero: true,
            suggestedMax: (newSales.some(v => v > 0) || renewalSales.some(v => v > 0)) ? undefined : 5,
            grid: { color: isDark ? 'rgba(51, 65, 85, 0.3)' : 'rgba(203, 213, 225, 0.7)' },
            ticks: {
              color: isDark ? '#cbd5e1' : '#0f172a',
              font: { family: 'Vazirmatn', size: 9 },
              precision: 0,
            }
          }
        }
      }
    });
  }

  let planSalesChartInstance = null;
  function renderAdminPlanSalesChart(planDist) {
    const canvas = $('adminPlanSalesChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const hasSales = Boolean(planDist?.has_data ?? (planDist?.sales_count && planDist.sales_count.some(c => c > 0)));
    _toggleAdminChartEmpty('adminPlanSalesEmptyOverlay', hasSales, canvas);
    const labels = hasSales
      ? (planDist.labels || []).map(l => formatPlanTitle(l, { plainText: true, raw: true }))
      : ['بدون سفارش ثبت‌شده'];
    const values = hasSales ? planDist.sales_count : [1];
    const bgColors = hasSales ? getDonutPalette(!isDark) : ['rgba(100, 116, 139, 0.4)'];

    if (planSalesChartInstance) {
      planSalesChartInstance.data.labels = labels;
      planSalesChartInstance.data.datasets[0].data = values;
      planSalesChartInstance.data.datasets[0].backgroundColor = bgColors;
      _syncDoughnutLegendText(planSalesChartInstance);
      planSalesChartInstance.update();
      return;
    }

    planSalesChartInstance = new Chart(ctx, {
      type: 'doughnut',
      plugins: [_doughnutLegendThemePlugin],
      data: {
        labels: labels,
        datasets: [{
          data: values,
          backgroundColor: bgColors,
          borderWidth: 0,
          borderColor: 'transparent',
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '66%',
        plugins: {
          legend: {
            position: 'bottom',
            rtl: false,
            textDirection: 'ltr',
            labels: createDoughnutLegendLabels()
          },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            callbacks: {
              label: (ctx) => hasSales ? `${ctx.label}: ${formatNumber(ctx.raw)} سفارش` : 'سفارشی برای پلن‌ها ثبت نشده است'
            }
          }
        }
      }
    });
  }

  // OS & Platform Share Chart
  let platformChartInstance = null;
  function renderAdminPlatformChart(platformDist) {
    const canvas = $('adminPlatformChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const labels = platformDist?.labels || ['اندروید (Android)', 'آیفون (iOS)', 'ویندوز (Windows)', 'مک و لینوکس', 'سایر'];
    const values = platformDist?.data || [0, 0, 0, 0, 0];
    const hasPlatformData = Array.isArray(values) && values.some(v => Number(v) > 0);
    _toggleAdminChartEmpty('adminPlatformEmptyOverlay', hasPlatformData, canvas);

    const platformColors = [
      'rgba(16, 185, 129, 0.9)', // Android: Emerald Green
      'rgba(99, 102, 241, 0.9)', // iPhone (iOS): Royal Indigo / Blue
      'rgba(245, 158, 11, 0.9)', // Windows: Amber / Vibrant Orange
      'rgba(244, 63, 94, 0.9)',  // macOS / Linux: Rose / Coral
      'rgba(6, 182, 212, 0.9)',  // Other: Cyan
    ];

    if (platformChartInstance) {
      platformChartInstance.data.labels = labels;
      platformChartInstance.data.datasets[0].data = values;
      platformChartInstance.data.datasets[0].backgroundColor = platformColors;
      _syncDoughnutLegendText(platformChartInstance);
      platformChartInstance.update();
      return;
    }

    platformChartInstance = new Chart(ctx, {
      type: 'doughnut',
      plugins: [_doughnutLegendThemePlugin],
      data: {
        labels: labels,
        datasets: [{
          data: values,
          backgroundColor: platformColors,
          borderWidth: 0,
          borderColor: 'transparent',
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '66%',
        plugins: {
          legend: {
            position: 'bottom',
            rtl: false,
            textDirection: 'ltr',
            labels: createDoughnutLegendLabels()
          },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            callbacks: {
              label: (ctx) => `${ctx.label}: ${formatNumber(ctx.raw)} دستگاه`
            }
          }
        }
      }
    });
  }

  // Payment Methods Breakdown Chart (Card-to-card vs Crypto)
  let paymentChartInstance = null;
  function renderAdminPaymentChart(paymentDist) {
    const canvas = $('adminPaymentChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const labels = paymentDist?.labels || [
      'کارت به کارت (دستی)',
      'کارت به کارت (خودکار)',
      'تون‌کوین (TON)',
      'ترون (TRX)',
      'پلیگان (POL)',
      'تلگرام استارز (XTR)',
    ];
    const values = paymentDist?.counts || [0, 0, 0, 0, 0, 0];
    const volumes = paymentDist?.volumes || [0, 0, 0, 0, 0, 0];
    const hasPaymentData = Array.isArray(values) && values.some(v => Number(v) > 0);
    _toggleAdminChartEmpty('adminPaymentEmptyOverlay', hasPaymentData, canvas);

    const chartColors = [
      'rgba(6, 182, 212, 0.88)',
      'rgba(16, 185, 129, 0.88)',
      'rgba(59, 130, 246, 0.88)',
      'rgba(244, 63, 94, 0.88)',
      'rgba(168, 85, 247, 0.88)',
      'rgba(250, 204, 21, 0.88)',
      'rgba(249, 115, 22, 0.88)',
      'rgba(20, 184, 166, 0.88)',
    ];

    if (paymentChartInstance) {
      paymentChartInstance.data.labels = labels;
      paymentChartInstance.data.datasets[0].data = values;
      paymentChartInstance.data.datasets[0].backgroundColor = chartColors.slice(0, labels.length);
      _syncDoughnutLegendText(paymentChartInstance);
      paymentChartInstance.update();
      return;
    }

    paymentChartInstance = new Chart(ctx, {
      type: 'doughnut',
      plugins: [_doughnutLegendThemePlugin],
      data: {
        labels: labels,
        datasets: [{
          data: values,
          backgroundColor: chartColors.slice(0, labels.length),
          borderWidth: 0,
          borderColor: 'transparent',
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '66%',
        plugins: {
          legend: {
            position: 'bottom',
            rtl: false,
            textDirection: 'ltr',
            labels: createDoughnutLegendLabels()
          },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            callbacks: {
              label: (ctx) => {
                const vol = volumes[ctx.dataIndex] || 0;
                return `${ctx.label}: ${formatNumber(ctx.raw)} تراکنش (${formatNumber(vol)} تومان)`;
              }
            }
          }
        }
      }
    });
  }

  // Retention & Churn Rate Chart
  let churnChartInstance = null;
  function renderAdminRetentionStatsChart(retentionStats) {
    const canvas = $('adminChurnChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const labels = retentionStats?.labels || ['تمدید شده (مشتریان وفادار)', 'دوره اول (فعال)', 'ریزش (عدم تمدید)'];
    const values = retentionStats?.data || [0, 0, 0];
    const retRate = retentionStats?.retention_rate !== undefined ? retentionStats.retention_rate : 0;
    const hasChurnData = Array.isArray(values) && values.some(v => Number(v) > 0);
    _toggleAdminChartEmpty('adminChurnEmptyOverlay', hasChurnData, canvas);

    const badge = $('churnRateBadge');
    if (badge) badge.innerText = `تمدید: ${retRate}%`;

    if (churnChartInstance) {
      churnChartInstance.data.labels = labels;
      churnChartInstance.data.datasets[0].data = values;
      _syncDoughnutLegendText(churnChartInstance);
      churnChartInstance.update();
      return;
    }

    churnChartInstance = new Chart(ctx, {
      type: 'doughnut',
      plugins: [_doughnutLegendThemePlugin],
      data: {
        labels: labels,
        datasets: [{
          data: values,
          backgroundColor: [
            'rgba(99, 102, 241, 0.85)',
            'rgba(16, 185, 129, 0.85)',
            'rgba(244, 63, 94, 0.85)',
          ],
          borderWidth: 0,
          borderColor: 'transparent',
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '66%',
        plugins: {
          legend: {
            position: 'bottom',
            rtl: false,
            textDirection: 'ltr',
            labels: createDoughnutLegendLabels()
          },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            callbacks: {
              label: (ctx) => `${ctx.label}: ${formatNumber(ctx.raw)} کاربر`
            }
          }
        }
      }
    });
  }

  // HWID Inspector Distribution & Account Sharing Risk Chart
  let hwidChartInstance = null;
  function renderAdminHwidChart(hwidDist) {
    const canvas = $('adminHwidChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const labels = hwidDist?.labels || ['1 دستگاه', '2 دستگاه', '3 دستگاه', 'ریسک بالا (4+)'];
    const values = hwidDist?.data || [0, 0, 0, 0];
    const riskCount = hwidDist?.high_risk_count || 0;
    const hasHwidData = Array.isArray(values) && values.some(v => Number(v) > 0);
    _toggleAdminChartEmpty('adminHwidEmptyOverlay', hasHwidData);

    window.currentHighRiskUsers = hwidDist?.high_risk_users || [];
    const badge = $('hwidRiskBadge');
    if (badge) {
      badge.innerText = riskCount > 0 ? `⚠️ ${riskCount} کاربر پرخطر` : 'توزیع HWID';
      badge.className = riskCount > 0
        ? 'text-[10px] text-rose-700 dark:text-rose-400 font-bold font-sans animate-pulse cursor-pointer hover:underline'
        : 'text-[10px] text-slate-700 dark:text-slate-300 font-bold font-sans cursor-pointer hover:underline';
      badge.onclick = () => window.adminActions.openHighRiskUsersModal();
    }

    if (hwidChartInstance) {
      hwidChartInstance.data.labels = labels;
      hwidChartInstance.data.datasets[0].data = values;
      hwidChartInstance.update();
      return;
    }

    const { grid: gridColor } = getThemeColors();
    const tickColor = _getChartTickColor();

    hwidChartInstance = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: [{
          label: 'تعداد کاربران',
          data: values,
          backgroundColor: [
            'rgba(16, 185, 129, 0.8)',
            'rgba(59, 130, 246, 0.8)',
            'rgba(245, 158, 11, 0.8)',
            'rgba(244, 63, 94, 0.85)',
          ],
          borderRadius: 6,
          borderSkipped: false,
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: _chartWaveAnimation(28),
        plugins: {
          legend: { display: false },
          tooltip: {
            rtl: true,
            textDirection: 'rtl',
            callbacks: {
              label: (ctx) => `${ctx.label}: ${formatNumber(ctx.raw)} کاربر`
            }
          }
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: {
              color: tickColor,
              font: { family: 'Vazirmatn', size: 10, weight: '600' },
            }
          },
          y: {
            grid: { color: gridColor },
            ticks: {
              color: tickColor,
              font: { family: 'Vazirmatn', size: 10, weight: '600' },
              precision: 0,
            }
          }
        }
      }
    });
  }


  // High Risk Users Modal Actions
  Object.assign(window.adminActions, {
async openHighRiskUsersModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      const modal = $('highRiskUsersModal');
      const list = $('highRiskUsersModalList');
      if (!modal || !list) return;

      const users = window.currentHighRiskUsers || [];
      if (users.length === 0) {
        list.innerHTML = `
          <div class="text-center py-8 t-muted space-y-2">
            <img src="/static/img/icons/shield.svg?v=fl2" class="ui-icon-img w-10 h-10 mx-auto" width="40" height="40" alt="" />
            <div class="text-xs font-bold t-main">هیچ کاربر پرخطری یافت نشد</div>
            <div class="text-[11px] t-muted">تمام کاربران دارای 3 دستگاه متصل یا کمتر هستند.</div>
          </div>
        `;
      } else {
        list.innerHTML = users.map((u, idx) => {
          const accountName = escapeHtml(u.name || u.username || `اکانت #${u.user_id}`);
          const tgId = u.telegram_id || u.user_id;
          const tgInfo = tgId ? `شناسه: ${tgId}` : '';
          const devCount = u.device_count ?? 0;
          const pUserId = u.user_id ? String(u.user_id) : '';
          return `
            <div class="p-3 card-inset border border-card-border rounded-2xl flex items-center justify-between gap-2.5 transition mx-0.5 hover:border-cyan-500/40">
              <div class="flex items-center gap-2.5 min-w-0 flex-1">
                <span class="w-6 text-center font-sans num-bidi font-bold text-xs text-rose-600 dark:text-rose-400 shrink-0">
                  ${idx + 1}.
                </span>
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-2">
                    <span class="font-bold t-main text-xs truncate font-sans num-bidi" dir="ltr">${accountName}</span>
                    <span dir="rtl" class="text-[10px] font-sans inline-flex items-center gap-1 text-rose-600 dark:text-rose-400 font-bold shrink-0">
                      <span>🔥</span><bdi dir="ltr" class="num-bidi font-bold">${devCount}</bdi><span>دستگاه</span>
                    </span>
                  </div>
                  ${tgInfo ? `<span class="text-[10px] t-muted block truncate mt-0.5 font-sans num-bidi" dir="rtl">${escapeHtml(tgInfo)}</span>` : ''}
                </div>
              </div>
              <div class="flex items-center gap-1.5 shrink-0">
                <button type="button" data-tg-id="${escapeHtml(String(tgId))}" data-account-name="${escapeHtml(String(u.name || u.username || 'کاربر'))}" data-p-user-id="${escapeHtml(String(pUserId))}" data-act="adminActions.inspectHighRiskUser" data-args="${escapeHtml(JSON.stringify([String(tgId), String(u.name || u.username || 'کاربر'), String(pUserId)]))}" class="px-2.5 py-1.5 rounded-xl bg-transparent hover:bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/40 text-[11px] font-bold transition active:scale-95 flex items-center gap-1">
                  <img src="/static/img/icons/search.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" /><span>بررسی</span>
                </button>
              </div>
            </div>
          `;
        }).join('');
      }

      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    closeHighRiskUsersModal() {
      $('highRiskUsersModal')?.classList.add('hidden');
    },

    async inspectHighRiskUser(telegramId, name, panelUserId = null) {
      this.closeHighRiskUsersModal();
      if (typeof window.ensureFeatureScript === 'function') {
        await window.ensureFeatureScript('admin_users');
      }
      if (this.openHwidModal) {
        this.openHwidModal(telegramId, name || telegramId, 'hwid', panelUserId);
      } else if (this.openModifyModal) {
        this.openModifyModal(telegramId);
      }
    }
  });

  // Top Consumers & Daily Champion Chart
  let topConsumersChartInstance = null;
  let cachedTopConsumersData = null;
  let currentTopConsumersPeriod = 'daily';
  let adminTopConsumersMonthIndex = 0;
  let adminTopConsumersWeek = 'all';

  const JALALI_MONTHS_MAP = {
    'Farvardin': 'فروردین', 'Ordibehesht': 'اردیبهشت', 'Khordad': 'خرداد',
    'Tir': 'تیر', 'Mordad': 'مرداد', 'Shahrivar': 'شهریور',
    'Mehr': 'مهر', 'Aban': 'آبان', 'Azar': 'آذر',
    'Dey': 'دی', 'Bahman': 'بهمن', 'Esfand': 'اسفند'
  };
  function toPersianMonthName(m) {
    if (!m) return '';
    return JALALI_MONTHS_MAP[m] || m;
  }

  function switchAdminTopConsumersWeek(week) {
    adminTopConsumersWeek = week;
    const weekMap = {
      all: 'adminTopWeekAllBtn',
      week1: 'adminTopWeek1Btn',
      week2: 'adminTopWeek2Btn',
      week3: 'adminTopWeek3Btn',
      week4: 'adminTopWeek4Btn',
    };
    Object.entries(weekMap).forEach(([w, btnId]) => {
      const btn = $(btnId);
      if (btn) {
        btn.classList.toggle('is-active', w === week);
      }
    });
    if (cachedTopConsumersData) {
      renderAdminTopConsumersChart(cachedTopConsumersData, 'monthly');
    }
  }
  window.switchAdminTopConsumersWeek = switchAdminTopConsumersWeek;

  function switchAdminTopConsumersPeriod(period) {
    currentTopConsumersPeriod = period;
    const btnDaily = $('adminTopConsumersPeriodDaily');
    const btnNightly = $('adminTopConsumersPeriodNightly');
    const btnWeek = $('adminTopConsumersPeriodWeekly');
    const btnMonth30d = $('adminTopConsumersPeriodMonthly30d');
    const btnMonth = $('adminTopConsumersPeriodMonthly');
    const monthBar = $('adminTopConsumersMonthBar');
    const weekBar = $('adminTopConsumersWeekBar');

    const buttons = [
      { el: btnDaily, id: 'daily' },
      { el: btnNightly, id: 'nightly' },
      { el: btnWeek, id: 'weekly' },
      { el: btnMonth30d, id: 'monthly_30d' },
      { el: btnMonth, id: 'monthly' },
    ];

    buttons.forEach(b => {
      if (!b.el) return;
      if (b.id === period) {
        b.el.classList.add('bg-blue-600', 'text-white', 'shadow-sm');
        b.el.classList.remove('t-muted');
      } else {
        b.el.classList.remove('bg-blue-600', 'text-white', 'shadow-sm');
        b.el.classList.add('t-muted');
      }
    });

    if (period === 'monthly') {
      if (monthBar) monthBar.classList.remove('hidden');
      if (weekBar) weekBar.classList.remove('hidden');
      adminTopConsumersMonthIndex = 0;
    } else {
      if (monthBar) monthBar.classList.add('hidden');
      if (weekBar) weekBar.classList.add('hidden');
    }

    if (cachedTopConsumersData) {
      renderAdminTopConsumersChart(cachedTopConsumersData, period);
    }
  }
  window.switchAdminTopConsumersPeriod = switchAdminTopConsumersPeriod;

  function navigateAdminTopConsumersMonth(dir) {
    const avail = cachedTopConsumersData?.available_months || [];
    if (avail.length === 0) return;
    adminTopConsumersMonthIndex = Math.max(0, Math.min(avail.length - 1, adminTopConsumersMonthIndex - dir));
    switchAdminTopConsumersWeek('all');
  }
  window.navigateAdminTopConsumersMonth = navigateAdminTopConsumersMonth;

  function renderAdminTopConsumersChart(topData, period = currentTopConsumersPeriod) {
    if (topData) cachedTopConsumersData = topData;
    const avail = cachedTopConsumersData?.available_months || [];
    let activeData = null;
    let activeMonthName = '';
    let hasWeeks = false;

    if (period === 'monthly') {
      activeMonthName = avail[adminTopConsumersMonthIndex] || avail[0] || '';
      const fullMonthData = (activeMonthName && cachedTopConsumersData?.calendar_months?.[activeMonthName])
        || cachedTopConsumersData?.monthly
        || {};
      hasWeeks = Boolean(fullMonthData.weeks && Object.keys(fullMonthData.weeks).length > 0);
      if (adminTopConsumersWeek !== 'all' && fullMonthData.weeks?.[adminTopConsumersWeek]) {
        activeData = fullMonthData.weeks[adminTopConsumersWeek];
      } else {
        activeData = fullMonthData;
      }
    } else {
      activeData = cachedTopConsumersData?.[period] || cachedTopConsumersData?.weekly || cachedTopConsumersData || {};
    }

    // Sync admin month navigation bar
    const monthBar = $('adminTopConsumersMonthBar');
    const weekBar = $('adminTopConsumersWeekBar');
    const prevBtn = $('adminTopMonthPrevBtn');
    const nextBtn = $('adminTopMonthNextBtn');
    const prevLabel = $('adminTopMonthPrevLabel');
    const nextLabel = $('adminTopMonthNextLabel');
    const curLabel = $('adminTopMonthCurrentLabel');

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
      if (curLabel) curLabel.innerText = activeMonthName ? `ماه ${toPersianMonthName(activeMonthName)}` : '--';

      const prevMName = avail[adminTopConsumersMonthIndex + 1] || '';
      const nextMName = avail[adminTopConsumersMonthIndex - 1] || '';

      if (prevLabel) prevLabel.innerText = toPersianMonthName(prevMName) || '---';
      if (nextLabel) nextLabel.innerText = toPersianMonthName(nextMName) || '---';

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

    const canvas = $('adminTopConsumersChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const labels = (activeData?.labels || []).slice(0, 10);
    const topUsers = (activeData?.top_users || []).slice(0, 10);
    const champion = activeData?.champion || topUsers[0] || null;

    // Update champion badge: show ONLY name without @ and without GB
    const badgeLabel = $('championUserLabel');
    if (badgeLabel) {
      badgeLabel.innerText = champion && champion.username ? champion.username : '--';
    }

    // Render leaderboard without @ prefix and without crown
    const usersListEl = $('adminTopUsersList');
    if (usersListEl) {
      if (topUsers.length === 0) {
        usersListEl.innerHTML = '<div class="text-slate-400 text-[11px] text-center py-4">داده‌ای در این بازه ثبت نشده است</div>';
      } else {
        const medalIcons = [
          '<img src="/static/img/icons/medal-gold.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block align-middle" width="16" height="16" alt="1" />',
          '<img src="/static/img/icons/medal-silver.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block align-middle" width="16" height="16" alt="2" />',
          '<img src="/static/img/icons/medal-bronze.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block align-middle" width="16" height="16" alt="3" />',
        ];
        usersListEl.innerHTML = topUsers.map((u, i) => {
          const medal = medalIcons[i] || `<span class="w-4 h-4 rounded-full card-inset t-main border border-card-border font-sans text-[10px] font-bold inline-flex items-center justify-center shrink-0">${i + 1}</span>`;
          const userTrafStr = typeof fmtTraffic === 'function' ? fmtTraffic(u.used_gb, { html: false }) : u.used_gb;
          return `
            <div class="flex items-center justify-between p-1.5 rounded-lg border border-card-border bg-transparent">
              <div class="flex items-center gap-1.5 min-w-0">
                <span class="text-xs flex items-center justify-center">${medal}</span>
                <span class="font-sans text-xs t-main font-semibold truncate max-w-[120px]" dir="ltr">${typeof escapeHtml === 'function' ? escapeHtml(u.username || '—') : (u.username || '—')}</span>
              </div>
              <span class="font-sans text-xs text-cyan-600 dark:text-cyan-400 font-bold" dir="ltr">${userTrafStr}</span>
            </div>
          `;
        }).join('');
      }
    }

    const values = (activeData?.data || []).slice(0, 10);
    const emptyState = $('adminTopConsumersEmptyState');
    const hasData = topUsers.length > 0 && values.some(v => v && v > 0);

    if (topConsumersChartInstance) {
      topConsumersChartInstance.destroy();
      topConsumersChartInstance = null;
    }

    if (!hasData) {
      canvas.classList.add('hidden');
      if (emptyState) emptyState.classList.remove('hidden');
      return;
    }
    canvas.classList.remove('hidden');
    if (emptyState) emptyState.classList.add('hidden');

    const datasets = [{
      label: 'مصرف ترافیک',
      data: values,
      backgroundColor: 'rgba(99, 102, 241, 0.7)',
      borderColor: '#6366f1',
      borderWidth: 1,
      borderRadius: 4,
      borderSkipped: false,
    }];

    const { grid: gridColor, tick: tickColor } = getThemeColors();

    topConsumersChartInstance = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: datasets,
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: _chartWaveAnimation(28),
        plugins: {
          legend: {
            display: false,
          },
          tooltip: {
            rtl: true,
            titleFont: { family: 'Vazirmatn' },
            bodyFont: { family: 'Vazirmatn' },
            callbacks: {
              label: (c) => {
                const trafVal = typeof fmtTraffic === 'function' ? fmtTraffic(c.raw, { html: false, isolate: true, persianDigits: false }) : c.raw;
                return `مصرف: ${trafVal}`;
              },
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: tickColor, font: { family: 'Vazirmatn', size: 10 } },
          },
          y: {
            grid: { color: gridColor },
            ticks: {
              color: tickColor,
              font: { family: 'Vazirmatn', size: 10 },
              callback: (v) => typeof fmtTraffic === 'function' ? fmtTraffic(v, { html: false, isolate: true, persianDigits: false }) : v,
            },
            beginAtZero: true,
          },
        },
      },
    });
  }

  let _activeOverviewSubtab = 'sales';
  const _renderedOverviewTabs = new Set();

  function renderActiveOverviewSubtabCharts(c, subtab = _activeOverviewSubtab) {
    if (!c || typeof Chart === 'undefined') return;
    if (subtab === 'users') {
      renderAdminHourlyChart(c.hourly_distribution);
      renderAdminRetentionChart(c.retention_trend);
      renderAdminPlatformChart(c.platform_distribution);
      renderAdminRetentionStatsChart(c.retention_stats);
      renderAdminHwidChart(c.hwid_distribution);
    } else if (subtab === 'traffic') {
      renderAdminTrafficChart(c.traffic_labels, c.traffic_data, c.traffic_total_gb, c.today_traffic_gb);
      renderAdminLocationChart(c.location_share);
      if (c.top_consumers) {
        if (!currentTopConsumersPeriod || currentTopConsumersPeriod === 'daily') {
          renderAdminTopConsumersChart(c.top_consumers, 'daily');
          switchAdminTopConsumersPeriod('daily');
        } else {
          renderAdminTopConsumersChart(c.top_consumers, currentTopConsumersPeriod);
          switchAdminTopConsumersPeriod(currentTopConsumersPeriod);
        }
      }
    } else {
      renderAdminSalesChart(c.sales_labels, c.sales_data);
      renderAdminMonthlySalesChart(c.sales_30d_labels, c.sales_30d_data, c.sales_30d_total);
      renderAdminPlanSalesChart(c.plan_distribution);
      renderAdminPaymentChart(c.payment_distribution);
    }
  }

  window.switchOverviewSubtab = async function (subtab = 'sales') {
    const key = ['sales', 'users', 'traffic'].includes(subtab) ? subtab : 'sales';
    _activeOverviewSubtab = key;
    ['sales', 'users', 'traffic'].forEach(t => {
      const btn = $(`overviewSubtabBtn_${t}`);
      const pane = $(`overviewSubtabContent_${t}`);
      const isAct = t === key;
      btn?.classList.toggle('is-active', isAct);
      btn?.setAttribute('aria-selected', isAct ? 'true' : 'false');
      pane?.classList.toggle('hidden', !isAct);
    });
    window.hapticFeedback?.('selection');
    if (cachedOverviewData?.charts) {
      if (typeof Chart === 'undefined' && typeof window.ensureChart === 'function') {
        try { await window.ensureChart(); } catch (e) {}
      }
      if (typeof Chart !== 'undefined') {
        Chart.defaults.color = isDark ? '#f8fafc' : '#0f172a';
        Chart.defaults.font.family = 'Vazirmatn';
        if (!_renderedOverviewTabs.has(key)) {
          _renderedOverviewTabs.add(key);
          renderActiveOverviewSubtabCharts(cachedOverviewData.charts, key);
        }
      }
    }
    requestAnimationFrame(() => window.adminCharts?.resizeAll?.());
  };

  // Global exports
  window.syncAdminOverview = syncAdminOverview;
  window.updateChartsTheme = updateChartsTheme;
  window.applyThemeClasses = applyThemeClasses;
  window.adminCharts = {
    resizeAll() {
      salesChartInstance?.resize();
      monthlySalesChartInstance?.resize();
      trafficChartInstance?.resize();
      locationChartInstance?.resize();
      hourlyChartInstance?.resize();
      retentionChartInstance?.resize();
      planSalesChartInstance?.resize();
      platformChartInstance?.resize();
      paymentChartInstance?.resize();
      churnChartInstance?.resize();
      hwidChartInstance?.resize();
      topConsumersChartInstance?.resize();
    }
  };
})(window);
