/**
 * RemnaStore Pro - Modular Domain Chunk (lazy-loaded)
 */
(function () {
const $ = id => (window.$app ? window.$app(id) : document.getElementById(id));
const _appIsEn = () => Boolean(window._appIsEn?.());
const _appTr = (fa, en) => (window._appTr ? window._appTr(fa, en) : (_appIsEn() ? en : fa));
const _appFmtMoney = (amt, opts = {}) => (window._appFmtMoney ? window._appFmtMoney(amt, opts) : { fullText: String(amt || 0), valueText: String(amt || 0), unit: "" });
const isTabVisible = id => Boolean(window.isTabVisible?.(id));
const _dirtyTabs = window._dirtyTabs || (window._dirtyTabs = {});

let currentMonthlyIndex = 0;
window._currentMonthlyIndex = 0;

function updateMonthlyReportView(index) {
  if (typeof index === 'number') { currentMonthlyIndex = index; window._currentMonthlyIndex = currentMonthlyIndex; }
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

  // Monthly comparison vs previous month & 7-day average remaining-days forecast
  const compareEl = $('repMonthlyCompareVal');
  if (compareEl) {
    const parseGbVal = (v) => {
      const n = parseFloat(String(v ?? '').replace(/[^\d.-]/g, ''));
      return Number.isFinite(n) ? Math.max(0, n) : 0;
    };
    const prevMonth = history[currentMonthlyIndex + 1];
    if (prevMonth) {
      const curGb = parseGbVal(mData.total_used_gb);
      const prevGb = parseGbVal(prevMonth.total_used_gb);
      if (prevGb > 0) {
        compareEl.dir = 'ltr';
        const diffPct = Math.round(((curGb - prevGb) / prevGb) * 100);
        if (diffPct > 0) {
          compareEl.textContent = `↑ ${diffPct}%`;
          compareEl.className = 'text-xs font-sans font-extrabold t-danger num-bidi block';
        } else if (diffPct < 0) {
          compareEl.textContent = `↓ ${Math.abs(diffPct)}%`;
          compareEl.className = 'text-xs font-sans font-extrabold t-success num-bidi block';
        } else {
          compareEl.textContent = '0%';
          compareEl.className = 'text-xs font-sans font-extrabold t-muted num-bidi block';
        }
      } else {
        if (curGb > 0) {
          compareEl.dir = isEn ? 'ltr' : 'rtl';
          compareEl.innerHTML = isEn
            ? 'Prev: <span dir="ltr">0 GB</span>'
            : 'ماه قبل: <span dir="ltr">0 GB</span>';
        } else {
          compareEl.dir = 'ltr';
          compareEl.textContent = '0%';
        }
        compareEl.className = 'text-[11px] font-sans font-extrabold t-info num-bidi block';
      }
    } else {
      compareEl.textContent = '—';
      compareEl.className = 'text-xs font-sans font-extrabold t-muted num-bidi block';
    }
  }

  const forecastEl = $('repMonthlyForecastVal');
  if (forecastEl) {
    const totalGb = Number(sub.traffic_total_gb || 0);
    const remRaw = sub.traffic_remaining_gb;
    const remGb = (remRaw !== undefined && remRaw !== null && remRaw !== '') ? Number(remRaw) : NaN;
    const weekUsed = Number(sub.week_used_gb || 0);
    const dailyAvg = weekUsed > 0 ? (weekUsed / 7) : 0;
    if (totalGb <= 0) {
      forecastEl.textContent = _appTr('نامحدود', 'Unlimited');
      forecastEl.className = 'text-xs font-sans font-extrabold t-success num-bidi block';
    } else if (Number.isFinite(remGb) && remGb <= 0) {
      forecastEl.textContent = _appTr('تمام شده', 'Depleted');
      forecastEl.className = 'text-xs font-sans font-extrabold t-danger num-bidi block';
    } else if (Number.isFinite(remGb) && dailyAvg > 0.01) {
      const estDays = Math.max(1, Math.min(999, Math.round(remGb / dailyAvg)));
      forecastEl.dir = isEn ? 'ltr' : 'rtl';
      forecastEl.innerHTML = isEn
        ? `<span dir="ltr">~${estDays}</span> ${estDays === 1 ? 'day' : 'days'}`
        : `<span dir="ltr">~${estDays}</span> روز`;
      forecastEl.className = `text-xs font-sans font-extrabold num-bidi block ${estDays <= 3 ? 't-danger' : (estDays <= 7 ? 't-warn' : 't-accent')}`;
    } else {
      forecastEl.textContent = '—';
      forecastEl.className = 'text-xs font-sans font-extrabold t-muted num-bidi block';
    }
  }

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
        true,
        mData.month_weeks_countries || sub.month_weeks_countries || null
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

function resetActiveSubAnalytics() {
  // 1. Destroy all charts to prevent ghost/dummy rendering
  ['repDailyChartCanvas', 'repNightlyChartCanvas', 'repWeeklyChartCanvas', 'repMonthlyChartCanvas', 'repPeakHoursChartCanvas', 'repPeakHoursBarCanvas', 'userLeaderboardChartCanvas'].forEach(id => {
    if (window.chartInstances && window.chartInstances[id]) {
      try { window.chartInstances[id].destroy(); } catch(e) {}
      delete window.chartInstances[id];
    }
  });
  userLeaderboardChartInstance = null;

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
      <div class="card-inset p-4 rounded-xl border border-card-border text-center text-xs t-muted">
        <span class="inline-flex items-center justify-center gap-1.5">${typeof uiIcon === 'function' ? uiIcon('phone', 'w-4 h-4 shrink-0') : ''}<span>${_appTr('در حال حاضر هیچ اشتراک یا دستگاه فعالی روی حساب شما وجود ندارد.', 'No active subscription or online device found on your account.')}</span></span>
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
  window.clearSkeletonValues?.('#tab-reports');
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
  window.cachedPeakHoursSub = sub;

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

  const todayCountries12 = sub.hourly_usage?.countries || null;
  const yestCountries12 = sub.yesterday_hourly_usage?.countries || null;
  const todayCountries24 = sub.hourly_usage?.hourly_countries_24 || [];
  const yestCountries24 = sub.yesterday_hourly_usage?.hourly_countries_24 || [];

  let plotLabels = labels24;
  let plotData = today24;
  let barData = today12;
  let barLabels = labels12;
  let barCountries = todayCountries12;
  let peakHour = null;
  let extraOpts = {};

  if (currentUserPeakHoursMode === 'yesterday') {
    plotLabels = sub.yesterday_hourly_usage?.hourly_labels_24 || labels24;
    plotData = yest24;
    barData = yest12;
    barCountries = yestCountries12;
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
      rawHours.push({ hour: h, val: Number(yest24[h]) || 0, cc: yestCountries24[h] || (yestCountries12?.[Math.floor(h / 2)] || null) });
    }
    const splitTodayIndex = rollingLabels.length;
    for (let h = 0; h < todayCount; h++) {
      const lbl = labels24[h] || `${String(h).padStart(2, '0')}:00`;
      rollingLabels.push(h === 0 ? `${_appTr('امروز', 'Today')} ${lbl}` : lbl);
      rollingData.push(Number(today24[h]) || 0);
      rollingTooltipTitles.push(_appTr(`امروز - ساعت ${toEnglishDigits(lbl)}`, `Today - ${toEnglishDigits(lbl)}`));
      rawHours.push({ hour: h, val: Number(today24[h]) || 0, cc: todayCountries24[h] || (todayCountries12?.[Math.floor(h / 2)] || null) });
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
    barCountries = [];
    const groupHoursIntoBars = (slice) => {
      for (let i = 0; i < slice.length; i += 2) {
        const a = slice[i];
        const b = slice[i + 1];
        const endH = ((b ? b.hour : a.hour) + 1) % 24;
        barLabels.push(`${String(a.hour).padStart(2, '0')}-${String(endH).padStart(2, '0')}`);
        barData.push(Number(((a.val || 0) + (b?.val || 0)).toFixed(3)));
        barCountries.push(((b?.val || 0) > (a.val || 0) ? b?.cc : a.cc) || b?.cc || a.cc || null);
      }
    };
    groupHoursIntoBars(rawHours.slice(0, splitTodayIndex));
    groupHoursIntoBars(rawHours.slice(splitTodayIndex));
  } else {
    plotLabels = labels24;
    plotData = today24;
    barData = today12;
    barCountries = todayCountries12;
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
      renderBarChart('repPeakHoursBarCanvas', barData, barLabels, false, barCountries);
    }
    const dCanvas = $('repDailyChartCanvas');
    const dEmpty = $('repDailyEmptyState');
    if (dCanvas) dCanvas.classList.remove('hidden');
    if (dEmpty) dEmpty.classList.add('hidden');
    renderBarChart('repDailyChartCanvas', today12, labels12, false, todayCountries12);

    const nCanvas = $('repNightlyChartCanvas');
    const nEmpty = $('repNightlyEmptyState');
    if (nCanvas) nCanvas.classList.remove('hidden');
    if (nEmpty) nEmpty.classList.add('hidden');
    renderBarChart('repNightlyChartCanvas', yest12, labels12, false, yestCountries12);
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

function renderReportsHubData(data) {
  if (!data || typeof data !== 'object') return;
  const sub = data.active_sub || window.currentSub;
    // Reports Hub
    const isEn = _appIsEn();
    const todayDisplay = isEn
      ? (data.today_gregorian || new Date().toISOString().slice(0, 10))
      : toEnglishDigits(data.today_jalali || '');
    if (todayDisplay) {
      const repDailyDateEl = $('repDailyDate');
      if (repDailyDateEl) repDailyDateEl.innerText = `${todayDisplay} - 23:59`;
    }
    const yesterdayDisplay = isEn
      ? (data.yesterday_gregorian || new Date(Date.now() - 86400000).toISOString().slice(0, 10))
      : toEnglishDigits(data.yesterday_jalali || '');
    if (yesterdayDisplay) {
      const repDateEl = $('repNightlyDate');
      if (repDateEl) repDateEl.innerText = `${yesterdayDisplay} - 23:59`;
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
      const expDateText = isEn
        ? (sub.expire_gregorian || (sub.expire_at ? window.formatLocalizedDate?.(sub.expire_at) : '') || 'Unlimited')
        : (toEnglishDigits(sub.expire_jalali || '') || 'نامحدود');
      const expFormatted = isEn
        ? `${toEnglishDigits(sub.days_left ?? 0)} ${Number(sub.days_left ?? 0) === 1 ? 'day' : 'days'} (${toEnglishDigits(expDateText)})`
        : `${toEnglishDigits(sub.days_left ?? 0)} روز (${expDateText})`;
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
    window.clearSkeletonValues?.('#tab-reports');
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
  if (wonCouponsEl) {
    const count = Number(ach.active_coupons_count ?? wonCoupons.length);
    wonCouponsEl.innerText = _appIsEn() ? `${count} ${count === 1 ? 'code' : 'codes'}` : `${count} کد`;
  }

  const bdayStatusEl = $('achieveBdayStatus');
  const bdayBtn = $('achieveBdayBtn');
  if (bdayStatusEl) {
    const _bdayBadgeHtml = (iconName, label) =>
      `<span class="inline-flex items-center gap-1">${typeof uiIcon === 'function' ? uiIcon(iconName, 'w-3.5 h-3.5 shrink-0') : ''}<span>${label}</span></span>`;
    if (ach.birthday_claimed) {
      bdayStatusEl.innerHTML = _bdayBadgeHtml('gift', _appTr('دریافت شده', 'Claimed'));
      bdayStatusEl.className = 't-success text-[11px] font-bold truncate max-w-full';
      if (bdayBtn) bdayBtn.classList.add('hidden');
    } else if (ach.is_birthday_today) {
      bdayStatusEl.innerHTML = _bdayBadgeHtml('gift', _appTr('امروز زادروز شماست!', 'Happy Birthday Today!'));
      bdayStatusEl.className = 'text-amber-500 dark:text-amber-300 text-[11px] font-bold truncate max-w-full';
      if (bdayBtn) bdayBtn.classList.add('hidden');
    } else if (ach.has_birthday_set) {
      bdayStatusEl.innerHTML = _bdayBadgeHtml('cake', _appTr('ثبت شده', 'Saved'));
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

let cachedUserLeaderboardData = window._cachedUserLeaderboardData || null;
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
      t.el.className = 'w-full py-2 px-0.5 rounded-lg font-bold transition tab-pill-active text-center text-[11px] sm:text-xs whitespace-nowrap';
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

function _getUserLbCalendarSource() {
  const hasGregorian = _appIsEn()
    && Array.isArray(cachedUserLeaderboardData?.gregorian_available_months)
    && cachedUserLeaderboardData.gregorian_available_months.length > 0
    && cachedUserLeaderboardData?.gregorian_months;
  return hasGregorian
    ? {
        monthsMap: cachedUserLeaderboardData.gregorian_months,
        avail: cachedUserLeaderboardData.gregorian_available_months,
      }
    : {
        monthsMap: cachedUserLeaderboardData?.calendar_months || {},
        avail: cachedUserLeaderboardData?.available_months || [],
      };
}

function navigateUserLbMonth(dir) {
  const { avail } = _getUserLbCalendarSource();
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
const JALALI_TO_GREGORIAN_EN = {
  'Farvardin': 'April', 'Ordibehesht': 'May', 'Khordad': 'June',
  'Tir': 'July', 'Mordad': 'August', 'Shahrivar': 'September',
  'Mehr': 'October', 'Aban': 'November', 'Azar': 'December',
  'Dey': 'January', 'Bahman': 'February', 'Esfand': 'March'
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
    let out = str.replace(/^ماه\s+/, '');
    if (JALALI_MONTHS_FA_TO_EN[out]) out = JALALI_MONTHS_FA_TO_EN[out];
    for (const [fa, en] of Object.entries(JALALI_MONTHS_FA_TO_EN)) {
      if (out.includes(fa)) out = out.replace(fa, en);
    }
    if (JALALI_TO_GREGORIAN_EN[out]) return JALALI_TO_GREGORIAN_EN[out];
    for (const [jEn, gEn] of Object.entries(JALALI_TO_GREGORIAN_EN)) {
      if (out.includes(jEn)) out = out.replace(jEn, gEn);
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
  const activeClass = 'py-1 rounded-lg tab-pill-active text-center transition font-bold';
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
  if (leaderboardData) { cachedUserLeaderboardData = leaderboardData; window._cachedUserLeaderboardData = leaderboardData; }
  if (!isTabVisible('tab-reports')) {
    _dirtyTabs.reports = true;
    return;
  }

  const { monthsMap, avail } = _getUserLbCalendarSource();
  let periodData = null;
  let activeMonthName = '';
  let hasWeeks = false;

  if (period === 'monthly') {
    activeMonthName = avail[currentUserLbMonthIndex] || avail[0] || '';
    const fullMonthData = (activeMonthName && monthsMap?.[activeMonthName])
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

    const _setNoticeIcon = (emoji) => {
      if (!noticeIconEl) return;
      noticeIconEl.innerHTML = typeof uiEmojiIcon === 'function' ? uiEmojiIcon(emoji, 'w-4 h-4 shrink-0') : emoji;
    };
    if (isPeriodEmpty) {
      if (noticeEl) noticeEl.classList.add('hidden');
    } else {
      if (noticeEl) noticeEl.classList.remove('hidden');
      if (inTop20 && myRank && myUsedGb > 0) {
        _setNoticeIcon('🎖️');
        noticeTextEl.innerHTML = isEn
          ? `Congrats! You rank <b class="font-sans font-bold">#${myRank}</b> out of top <b class="font-sans">20</b> users with ${myTrafficHtml}.`
          : `تبریک! شما با مصرف ${myTrafficHtml} در رتبه <b class="font-sans font-bold">${myRank}</b> از <b class="font-sans">20</b> کاربر برتر قرار دارید.`;
        if (noticeEl) {
          noticeEl.className = 'p-2.5 rounded-xl text-xs flex items-start gap-2 bg-emerald-500/10 border border-emerald-500/30 text-emerald-800 dark:text-emerald-300';
        }
      } else if (myRank && myRank > 20 && myUsedGb > 0) {
        _setNoticeIcon('📊');
        const diffTrafficHtml = fmtTraffic(diffGb, { html: true, persianDigits: false });
        noticeTextEl.innerHTML = isEn
          ? `You rank <b class="font-sans font-bold">#${myRank}</b> with ${myTrafficHtml}. Use ${diffTrafficHtml} more to enter the top <b class="font-sans">20</b>.`
          : `شما با مصرف ${myTrafficHtml} در رتبه <b class="font-sans font-bold">${myRank}</b> قرار دارید. برای ورود به <b class="font-sans">20</b> کاربر برتر، به ${diffTrafficHtml} مصرف بیشتر نیاز دارید.`;
        if (noticeEl) {
          noticeEl.className = 'p-2.5 rounded-xl text-xs flex items-start gap-2 bg-slate-500/10 border border-card-border t-main';
        }
      } else if (myUsedGb > 0) {
        _setNoticeIcon('📈');
        noticeTextEl.innerHTML = isEn
          ? `Your usage is ${myTrafficHtml}. Keep using to join the top <b class="font-sans">20</b> leaderboard!`
          : `مصرف شما برابر ${myTrafficHtml} است. با مصرف بیشتر به جمع <b class="font-sans">20</b> کاربر برتر بپیوندید!`;
        if (noticeEl) {
          noticeEl.className = 'p-2.5 rounded-xl text-xs flex items-start gap-2 bg-slate-500/10 border border-card-border t-main';
        }
      } else {
        _setNoticeIcon('ℹ️');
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
  const isLightTheme = document.documentElement.classList.contains('theme-light');
  const lbColors = typeof window.getUserLeaderboardColors === 'function'
    ? window.getUserLeaderboardColors(isLightTheme)
    : {
        base: { fill: 'rgba(56, 189, 248, 0.72)', border: '#38bdf8' },
        top1: { fill: 'rgba(245, 158, 11, 0.85)', border: '#fbbf24' },
        me: { fill: 'rgba(16, 185, 129, 0.85)', border: '#10b981' },
      };

  const bgColors = top20.map((u, i) => {
    if (u.is_me) return lbColors.me.fill;
    if (i === 0) return lbColors.top1.fill;
    return lbColors.base.fill;
  });
  const borderColors = top20.map((u, i) => {
    if (u.is_me) return lbColors.me.border;
    if (i === 0) return lbColors.top1.border;
    return lbColors.base.border;
  });
  const borderWidths = top20.map((u, i) => (u.is_me || i === 0 ? 2 : 1));

  if (
    userLeaderboardChartInstance
    && userLeaderboardChartInstance.canvas === canvas
    && document.contains(canvas)
    && window.chartInstances?.['userLeaderboardChartCanvas'] === userLeaderboardChartInstance
  ) {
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

  const isLight = isLightTheme;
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
      animation: {
        duration: window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches ? 0 : 700,
        easing: 'easeOutCubic',
        delay: (ctx) => (ctx && ctx.type === 'data' && ctx.mode === 'default' ? Math.min(ctx.dataIndex, 20) * 28 : 0),
      },
      transitions: {
        active: { animation: { duration: 180 } },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          rtl: !isEn,
          backgroundColor: isLight ? 'rgba(255, 255, 255, 0.90)' : 'rgba(15, 23, 42, 0.85)',
          titleColor: isLight ? '#0f172a' : '#f8fafc',
          bodyColor: isLight ? '#0369a1' : '#38bdf8',
          borderColor: isLight ? 'rgba(148, 163, 184, 0.45)' : 'rgba(56, 189, 248, 0.35)',
          borderWidth: 1,
          padding: 10,
          cornerRadius: 10,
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

function _buildMonthlyWrappedSummary() {
  const isEn = _appIsEn();
  const sub = window.lastUserData?.active_sub || window.currentSub || window.lastUserData?.active_subscription || {};
  const history = (Array.isArray(sub.monthly_history) && sub.monthly_history.length > 0)
    ? sub.monthly_history
    : [{
        month_name: sub.current_month_name || _appTr('ماه جاری', 'This Month'),
        full_name: sub.current_month_name || _appTr('ماه جاری', 'This Month'),
        total_used_gb: sub.month_used_gb ?? 0,
        nodes_breakdown: sub.week_breakdown || sub.today_breakdown || [],
      }];
  const idx = Math.max(0, Math.min(currentMonthlyIndex || 0, Math.max(0, history.length - 1)));
  const mData = history[idx] || {};
  const prevMonth = history[idx + 1] || null;
  const monthLabel = toLocalizedMonthName(mData.full_name || mData.month_name || '') || _appTr('ماه جاری', 'This Month');
  const parseNum = (v) => {
    const n = parseFloat(String(v ?? '').replace(/[^\d.-]/g, ''));
    return Number.isFinite(n) ? Math.max(0, n) : 0;
  };
  const totalGb = parseNum(mData.total_used_gb ?? sub.month_used_gb ?? 0);
  const totalStr = fmtTraffic(totalGb, { html: false });

  // Top server / country from real breakdown (prefer selected month, fallback to week/all breakdown)
  const nodes = (Array.isArray(mData.nodes_breakdown) && mData.nodes_breakdown.length > 0)
    ? mData.nodes_breakdown
    : (Array.isArray(sub.all_nodes_breakdown) && sub.all_nodes_breakdown.length > 0
        ? sub.all_nodes_breakdown
        : (Array.isArray(sub.week_breakdown) ? sub.week_breakdown : []));
  let topName = '—';
  let topCc = '';
  if (nodes.length > 0) {
    const sorted = [...nodes].sort(
      (a, b) => Number(b.total_bytes || b.total_gb || b.used_gb || 0) - Number(a.total_bytes || a.total_gb || a.used_gb || 0)
    );
    topName = String(sorted[0]?.country_name || sorted[0]?.name || sorted[0]?.node_name || '—').trim();
    topCc = String(sorted[0]?.country_code || '').trim().toUpperCase();
  }

  // Peak hour & persona derived from real hourly_usage.peak_hour
  const rawPeak = String(sub.hourly_usage?.peak_hour || sub.yesterday_hourly_usage?.peak_hour || sub.peak_hour || '').trim();
  const peakMatch = rawPeak.match(/(\d{1,2})/);
  const peakH = peakMatch ? Number(peakMatch[1]) : null;
  const peakStr = rawPeak && rawPeak !== '--' ? rawPeak : '—';
  let persona = _appTr('کاربر فعال', 'Active User');
  if (peakH !== null && rawPeak && rawPeak !== '--') {
    if (peakH >= 22 || peakH < 5) persona = _appTr('جغد شب', 'Night Owl');
    else if (peakH >= 5 && peakH < 12) persona = _appTr('سحرخیز', 'Early Bird');
    else persona = _appTr('پراکتیو روز', 'Day Cruiser');
  }

  // Comparison vs previous month (real data only)
  let vsPrevStr = '—';
  if (prevMonth) {
    const prevGb = parseNum(prevMonth.total_used_gb);
    if (prevGb > 0) {
      const pct = Math.round(((totalGb - prevGb) / prevGb) * 100);
      vsPrevStr = `${pct >= 0 ? '+' : ''}${pct}%`;
    } else if (totalGb > 0) {
      vsPrevStr = isEn ? 'Prev: 0 GB' : 'ماه قبل: 0 GB';
    }
  }

  const loyalty = window.lastUserData?.loyalty;
  const tierName = (loyalty && loyalty.enabled !== false && (loyalty.name_fa || loyalty.name_en || loyalty.name))
    ? (isEn ? (loyalty.name_en || loyalty.name || loyalty.name_fa) : (loyalty.name_fa || loyalty.name || loyalty.name_en))
    : _appTr('عادی', 'Standard');

  const refLink = String(window.lastUserData?.referral_link || '').trim();
  const storeName = String(window.lastUserData?.store_name || 'Remna Hub').trim();
  const shareText = isEn
    ? `My ${monthLabel} recap on ${storeName}\nData used: ${totalStr}\nTop server: ${topName}\nPeak hour: ${peakStr} (${persona})${refLink ? `\n\nTry it here:\n${refLink}` : ''}`
    : `خلاصه ماهانه من (${monthLabel}) در ${storeName}\nکل مصرف: ${totalStr}\nمحبوب‌ترین سرور: ${topName}\nساعت اوج: ${peakStr} (${persona})${refLink ? `\n\nلینک عضویت:\n${refLink}` : ''}`;

  return { monthLabel, totalStr, topName, topCc, peakStr, persona, vsPrevStr, tierName, refLink, shareText };
}

window.openMonthlyWrappedModal = function() {
  const s = _buildMonthlyWrappedSummary();
  const setTxt = (id, val) => { const el = $(id); if (el) el.innerText = val; };
  setTxt('wrappedMonthLabel', s.monthLabel);
  setTxt('wrappedPersonaBadge', s.persona);
  setTxt('wrappedTotalTraffic', s.totalStr);
  const topEl = $('wrappedTopCountry');
  if (topEl) {
    const flagHtml = (s.topCc && typeof renderFlagHtml === 'function')
      ? renderFlagHtml(s.topCc, 'w-3.5 h-2.5 inline-block rounded-[2px] object-cover shrink-0')
      : '';
    topEl.innerHTML = flagHtml ? `<span class="inline-flex items-center gap-1">${flagHtml}<span>${escapeHtml(s.topName)}</span></span>` : escapeHtml(s.topName);
  }
  setTxt('wrappedPeakHour', s.peakStr);
  setTxt('wrappedVsPrev', s.vsPrevStr);
  setTxt('wrappedLoyaltyTier', s.tierName);
  if (typeof openModal === 'function') openModal('monthlyWrappedModal');
  window.hapticFeedback?.('selection');
};

window.shareMonthlyWrapped = function() {
  const s = _buildMonthlyWrappedSummary();
  const shareUrl = `https://t.me/share/url?url=${encodeURIComponent(s.refLink || window.location.origin)}&text=${encodeURIComponent(s.shareText)}`;
  if (window.Telegram?.WebApp?.openTelegramLink) {
    window.Telegram.WebApp.openTelegramLink(shareUrl);
  } else if (typeof window.openExternalUrl === 'function') {
    window.openExternalUrl(shareUrl);
  } else {
    window.open(shareUrl, '_blank', 'noopener,noreferrer');
  }
  window.hapticFeedback?.('success');
};

window.copyMonthlyWrapped = function() {
  const s = _buildMonthlyWrappedSummary();
  if (typeof copyToClipboard === 'function') {
    copyToClipboard(s.shareText, _appTr('خلاصه ماهانه و لینک دعوت کپی شد.', 'Monthly recap & invite link copied.'));
  }
  window.hapticFeedback?.('success');
};

window.renderActiveSubAnalytics = renderActiveSubAnalytics;
window.updateUserPeakHoursView = updateUserPeakHoursView;
window.toLocalizedMonthName = toLocalizedMonthName;
window.toPersianMonthName = toPersianMonthName;
})();
