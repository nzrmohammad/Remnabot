
/**
 * RemnaStore Pro - Charts & Reporting Visualizers
 * DRY reusable chart and breakdown generators using Chart.js.
 */

function _chartIsEn() {
  return typeof window !== 'undefined' && (Boolean(window.isAppEn?.()) || window.getAppLanguage?.() === 'en');
}
function _chartTr(fa, en) {
  return (typeof window !== 'undefined' && typeof window.trText === 'function')
    ? window.trText(fa, en)
    : (_chartIsEn() ? en : fa);
}
function _chartFontFamily() {
  if (typeof window !== 'undefined' && typeof window.getAppFontFamily === 'function') {
    return window.getAppFontFamily();
  }
  return (typeof document !== 'undefined' && document.documentElement.classList.contains('font-dastkhat'))
    ? "'Dastkhat', 'Vazirmatn', sans-serif"
    : 'Vazirmatn';
}

function _buildChartMotion(kind = 'bar', stepMs = 40) {
  const reduced = typeof window !== 'undefined' && Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches);
  if (reduced) return { duration: 0 };
  if (kind === 'doughnut') {
    return {
      animateRotate: true,
      animateScale: true,
      duration: 760,
      easing: 'easeOutQuart',
    };
  }
  return {
    duration: kind === 'line' ? 820 : 720,
    easing: kind === 'line' ? 'easeOutQuart' : 'easeOutCubic',
    delay: (ctx) => (ctx && ctx.type === 'data' && ctx.mode === 'default' ? Math.min(ctx.dataIndex, 20) * stepMs : 0),
  };
}

const _chartFlagImageCache = new Map();

function _getChartFlagEntry(cc, chart) {
  const code = String(cc || '').trim().toLowerCase();
  if (!/^[a-z]{2}$/.test(code)) return null;
  let entry = _chartFlagImageCache.get(code);
  if (!entry) {
    entry = { img: null, loaded: false, failed: false, pendingCharts: new Set() };
    _chartFlagImageCache.set(code, entry);
    const img = new Image();
    entry.img = img;
    img.onload = () => {
      entry.loaded = true;
      entry.pendingCharts.forEach((ch) => {
        if (ch && ch.ctx && ch.canvas && document.contains(ch.canvas)) {
          try { ch.draw('none'); } catch (_) {}
        }
      });
      entry.pendingCharts.clear();
    };
    img.onerror = () => {
      entry.failed = true;
      entry.pendingCharts.forEach((ch) => {
        if (ch && ch.ctx && ch.canvas && document.contains(ch.canvas)) {
          try { ch.draw('none'); } catch (_) {}
        }
      });
      entry.pendingCharts.clear();
    };
    img.src = `/static/img/flags/${code}.svg`;
  }
  if (!entry.loaded && !entry.failed && chart) {
    entry.pendingCharts.add(chart);
  }
  return entry;
}

const CHART_BAR_PALETTES = {
  ocean: {
    id: 'ocean',
    name: 'آبی اقیانوسی',
    nameEn: 'Ocean Blue',
    lightFill: 'rgba(3, 105, 161, 0.80)',
    lightBorder: '#0369a1',
    darkFill: 'rgba(56, 189, 248, 0.82)',
    darkBorder: '#38bdf8',
  },
  emerald: {
    id: 'emerald',
    name: 'سبز زمردی',
    nameEn: 'Emerald',
    lightFill: 'rgba(5, 150, 105, 0.80)',
    lightBorder: '#059669',
    darkFill: 'rgba(16, 185, 129, 0.82)',
    darkBorder: '#34d399',
  },
  violet: {
    id: 'violet',
    name: 'بنفش کهکشانی',
    nameEn: 'Violet',
    lightFill: 'rgba(124, 58, 237, 0.80)',
    lightBorder: '#7c3aed',
    darkFill: 'rgba(139, 92, 246, 0.82)',
    darkBorder: '#a78bfa',
  },
  amber: {
    id: 'amber',
    name: 'کهربایی طلایی',
    nameEn: 'Amber',
    lightFill: 'rgba(217, 119, 6, 0.82)',
    lightBorder: '#d97706',
    darkFill: 'rgba(245, 158, 11, 0.84)',
    darkBorder: '#fbbf24',
  },
  rose: {
    id: 'rose',
    name: 'یاقوتی رز',
    nameEn: 'Rose',
    lightFill: 'rgba(225, 29, 72, 0.80)',
    lightBorder: '#e11d48',
    darkFill: 'rgba(244, 63, 94, 0.82)',
    darkBorder: '#fb7185',
  },
  cyan: {
    id: 'cyan',
    name: 'فیروزه‌ای',
    nameEn: 'Teal Cyan',
    lightFill: 'rgba(13, 148, 136, 0.80)',
    lightBorder: '#0d9488',
    darkFill: 'rgba(45, 212, 191, 0.82)',
    darkBorder: '#2dd4bf',
  },
};

function getChartBarPaletteByKey(storageKey, defaultKey = 'ocean', isLight = false) {
  let key = defaultKey;
  try {
    const raw = String(localStorage.getItem(storageKey) || '').trim().toLowerCase();
    if (Object.prototype.hasOwnProperty.call(CHART_BAR_PALETTES, raw)) key = raw;
  } catch (_) {}
  const pal = CHART_BAR_PALETTES[key] || CHART_BAR_PALETTES[defaultKey] || CHART_BAR_PALETTES.ocean;
  return {
    ...pal,
    fill: isLight ? pal.lightFill : pal.darkFill,
    border: isLight ? pal.lightBorder : pal.darkBorder,
  };
}

function getUserChartBarColorKey() {
  return getChartBarPaletteByKey('remna_chart_bar_color', 'ocean').id;
}

function getUserChartBarPalette(isLight = false) {
  return getChartBarPaletteByKey('remna_chart_bar_color', 'ocean', isLight);
}

function getUserLeaderboardColors(isLight = false) {
  return {
    base: getChartBarPaletteByKey('remna_chart_bar_color', 'ocean', isLight),
    top1: getChartBarPaletteByKey('remna_chart_top1_color', 'amber', isLight),
    me: getChartBarPaletteByKey('remna_chart_me_color', 'emerald', isLight),
  };
}

function _formatHourRangeLabel(lbl, isEn) {
  const s = toEnglishDigits(String(lbl ?? '')).trim();
  const m = s.match(/^(\d{1,2})\s*-\s*(\d{1,2})$/);
  if (!m) return s;
  const lo = Math.min(Number(m[1]), Number(m[2]));
  const hi = Math.max(Number(m[1]), Number(m[2]));
  const range = `${String(lo).padStart(2, '0')}-${String(hi).padStart(2, '0')}`;
  return isEn ? range : `\u2066${range}\u2069`;
}

const COUNTRY_FLAG_COLORS = {
  NL: { dir: 'v', stripes: ['#ae1c28', '#f8fafc', '#21468b'] },
  DE: { dir: 'v', stripes: ['#111827', '#dd0000', '#ffce00'] },
  IR: { dir: 'v', stripes: ['#239f40', '#f8fafc', '#da0000'] },
  RU: { dir: 'v', stripes: ['#f8fafc', '#0039a6', '#d52b1e'] },
  AT: { dir: 'v', stripes: ['#ed2939', '#f8fafc', '#ed2939'] },
  UA: { dir: 'v', stripes: ['#0057b7', '#ffd700'] },
  PL: { dir: 'v', stripes: ['#f8fafc', '#dc143c'] },
  AZ: { dir: 'v', stripes: ['#00b5e2', '#ef3340', '#509e2f'] },
  ES: { dir: 'v', stripes: ['#aa151b', '#f1bf00', '#f1bf00', '#aa151b'] },
  SG: { dir: 'v', stripes: ['#ef3340', '#f8fafc'] },
  FR: { dir: 'h', stripes: ['#0055a4', '#f8fafc', '#ef4135'] },
  IT: { dir: 'h', stripes: ['#009246', '#f8fafc', '#ce2b37'] },
  RO: { dir: 'h', stripes: ['#002b7f', '#fcd116', '#ce1126'] },
  CA: { dir: 'h', stripes: ['#d80621', '#f8fafc', '#f8fafc', '#d80621'] },
  US: { dir: 'v', stripes: ['#3c3b6e', '#b22234', '#f8fafc', '#b22234', '#f8fafc', '#b22234'] },
  GB: { dir: 'v', stripes: ['#012169', '#f8fafc', '#c8102e', '#f8fafc', '#012169'] },
  TR: { dir: 'v', stripes: ['#e30a17', '#f8fafc', '#e30a17'] },
  FI: { dir: 'v', stripes: ['#f8fafc', '#003580', '#f8fafc'] },
  SE: { dir: 'v', stripes: ['#006aa7', '#fecc00', '#006aa7'] },
  CH: { dir: 'v', stripes: ['#da291c', '#f8fafc', '#da291c'] },
  JP: { dir: 'v', stripes: ['#f8fafc', '#bc002d', '#f8fafc'] },
  AE: { dir: 'v', stripes: ['#00732f', '#f8fafc', '#111827'] },
};

function getUserChartBarFlagFillMode() {
  try {
    const raw = String(localStorage.getItem('remna_chart_bar_flag_fill') || '').trim().toLowerCase();
    return ['off', 'color', 'flag'].includes(raw) ? raw : 'off';
  } catch (_) {
    return 'off';
  }
}

function _drawRoundedBarPath(ctx, x, y, w, h, r) {
  const rad = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  if (ctx.roundRect) ctx.roundRect(x, y, w, h, [rad, rad, Math.min(rad, 4), Math.min(rad, 4)]);
  else ctx.rect(x, y, w, h);
}

function _fillBarWithFlagColors(ctx, x, y, w, h, cc) {
  const spec = COUNTRY_FLAG_COLORS[cc];
  if (!spec || !Array.isArray(spec.stripes) || !spec.stripes.length) return false;
  const n = spec.stripes.length;
  spec.stripes.forEach((col, i) => {
    ctx.fillStyle = col;
    if (spec.dir === 'h') {
      const sx = x + (w * i) / n;
      ctx.fillRect(sx, y, w / n + 0.6, h);
    } else {
      const sy = y + (h * i) / n;
      ctx.fillRect(x, sy, w, h / n + 0.6);
    }
  });
  return true;
}

function _drawBarFlagFill(ctx, bar, cc, fillMode, chart, isLight) {
  if (fillMode !== 'color' && fillMode !== 'flag') return;
  const barW = Math.max(2, Number(bar.width || 16));
  const topY = Math.min(bar.y, bar.base);
  const botY = Math.max(bar.y, bar.base);
  const barH = Math.max(2, botY - topY);
  const leftX = bar.x - barW / 2;
  const radius = Math.min(6, barW / 2, barH / 2);

  let painted = false;
  ctx.save();
  _drawRoundedBarPath(ctx, leftX, topY, barW, barH, radius);
  ctx.clip();

  if (fillMode === 'flag') {
    const entry = _getChartFlagEntry(cc, chart);
    if (entry?.loaded && entry.img) {
      const img = entry.img;
      const iw = img.naturalWidth || img.width || 3;
      const ih = img.naturalHeight || img.height || 2;
      const imgAspect = iw / Math.max(1, ih);
      const boxAspect = barW / Math.max(1, barH);
      let dw = barW, dh = barH, dx = leftX, dy = topY;
      if (boxAspect > imgAspect) {
        dh = barW / imgAspect;
        dy = topY + (barH - dh) / 2;
      } else {
        dw = barH * imgAspect;
        dx = leftX + (barW - dw) / 2;
      }
      ctx.drawImage(img, dx, dy, dw, dh);
      painted = true;
    }
  }

  if (!painted) {
    painted = _fillBarWithFlagColors(ctx, leftX, topY, barW, barH, cc);
  }
  ctx.restore();

  if (painted) {
    ctx.save();
    _drawRoundedBarPath(ctx, leftX, topY, barW, barH, radius);
    ctx.strokeStyle = isLight ? 'rgba(15, 23, 42, 0.20)' : 'rgba(255, 255, 255, 0.26)';
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.restore();
  }
}

const _barCountryFlagsPlugin = {
  id: 'barCountryFlags',
  afterDatasetsDraw(chart) {
    const cfg = chart.options?.plugins?.barCountryFlags;
    const codes = cfg?.countries;
    if (!Array.isArray(codes) || !codes.length) return;
    const showTopFlags = cfg.showTopFlags !== false;
    const fillMode = cfg.fillMode || 'off';
    const meta = chart.getDatasetMeta(0);
    if (!meta || !Array.isArray(meta.data) || !meta.data.length) return;

    const ctx = chart.ctx;
    const chartTop = chart.chartArea?.top ?? 0;
    const isLight = document.documentElement.classList.contains('theme-light');
    meta.data.forEach((bar, idx) => {
      const val = Number(chart.data?.datasets?.[0]?.data?.[idx] || 0);
      const rawCc = codes[idx];
      if (!rawCc || val <= 0) return;
      const cc = String(rawCc).trim().toUpperCase();
      if (!/^[A-Z]{2}$/.test(cc)) return;

      if (fillMode === 'color' || fillMode === 'flag') {
        _drawBarFlagFill(ctx, bar, cc, fillMode, chart, isLight);
      }

      if (!showTopFlags) return;

      const barW = bar.width || 16;
      const flagW = Math.min(18, Math.max(10, Math.round(barW * 0.85)));
      const flagH = Math.round(flagW * 0.68);
      const x = Math.round(bar.x - flagW / 2);
      const y = Math.round(Math.max(Math.max(2, chartTop - flagH - 4), bar.y - flagH - 4));

      const entry = _getChartFlagEntry(cc, chart);
      ctx.save();
      if (entry?.loaded && entry.img) {
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(x, y, flagW, flagH, 2.5);
        else ctx.rect(x, y, flagW, flagH);
        ctx.clip();
        ctx.drawImage(entry.img, x, y, flagW, flagH);
        ctx.restore();

        ctx.save();
        ctx.strokeStyle = isLight ? 'rgba(15, 23, 42, 0.22)' : 'rgba(255, 255, 255, 0.28)';
        ctx.lineWidth = 0.8;
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(x, y, flagW, flagH, 2.5);
        else ctx.rect(x, y, flagW, flagH);
        ctx.stroke();
        ctx.restore();
      } else {
        ctx.fillStyle = isLight ? 'rgba(241, 245, 249, 0.92)' : 'rgba(30, 41, 59, 0.92)';
        ctx.strokeStyle = isLight ? 'rgba(100, 116, 139, 0.4)' : 'rgba(148, 163, 184, 0.35)';
        ctx.lineWidth = 0.8;
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(x, y, flagW, flagH, 2.5);
        else ctx.rect(x, y, flagW, flagH);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = isLight ? '#0f172a' : '#e2e8f0';
        ctx.font = `bold 8px ${_chartFontFamily()}`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(cc, bar.x, y + flagH / 2 + 0.5);
        ctx.restore();
      }
    });
  }
};

window.chartInstances = window.chartInstances || {};
window._barCountryFlagsPlugin = _barCountryFlagsPlugin;

let chartLoadPromise = null;
function ensureChart() {
  if (typeof Chart !== 'undefined') {
    return Promise.resolve(window.Chart);
  }
  if (!chartLoadPromise) {
    chartLoadPromise = new Promise((resolve, reject) => {
      const existingScript = document.querySelector('script[src*="chart.umd.min.js"]');
      if (existingScript) {
        if (typeof Chart !== 'undefined') return resolve(window.Chart);
        existingScript.addEventListener('load', () => resolve(window.Chart));
        existingScript.addEventListener('error', (e) => { chartLoadPromise = null; reject(e); });
        return;
      }
      const s = document.createElement('script');
      let assetVer = '';
      const refScript = document.querySelector('script[src*="/static/js/"][src*="?v="]');
      if (refScript) {
        const m = String(refScript.getAttribute('src') || '').match(/\?v=([a-zA-Z0-9_.-]+)/);
        if (m) assetVer = `?v=${m[1]}`;
      }
      s.src = `/static/js/chart.umd.min.js${assetVer}`;
      s.async = true;
      s.onload = () => resolve(window.Chart);
      s.onerror = (e) => {
        chartLoadPromise = null;
        reject(e);
      };
      document.head.appendChild(s);
    });
  }
  return chartLoadPromise;
}

async function renderBarChart(containerId, totals, labels, isMonthly = false, countries = null) {
  let canvas = document.getElementById(containerId);
  if (!canvas) return;

  if (typeof Chart === 'undefined') {
    try {
      await ensureChart();
    } catch (e) {
      return;
    }
  }
  if (typeof Chart === 'undefined') return;

  // If container is a div instead of a canvas, find or create canvas inside it
  if (canvas.tagName.toLowerCase() !== 'canvas') {
    let innerCanvas = canvas.querySelector('canvas');
    if (!innerCanvas) {
      canvas.innerHTML = '<canvas dir="ltr" class="w-full h-full"></canvas>';
      innerCanvas = canvas.querySelector('canvas');
    }
    canvas = innerCanvas;
  }
  if (canvas && !canvas.getAttribute('dir')) {
    canvas.setAttribute('dir', 'ltr');
  }

  const isLight = document.documentElement.classList.contains('theme-light');
  const tokens = typeof getChartThemeTokens === 'function' ? getChartThemeTokens(isLight) : null;
  const barPal = getUserChartBarPalette(isLight);
  const textColor = tokens ? tokens.tick : (isLight ? '#475569' : '#94a3b8');
  const gridColor = tokens ? tokens.grid : (isLight ? 'rgba(148, 163, 184, 0.28)' : 'rgba(148, 163, 184, 0.14)');
  const borderColor = barPal.border;
  const mainColor = barPal.fill;

  // Clean English data & labels
  const cleanData = (totals || []).map(v => {
    const num = parseFloat(toEnglishDigits(v));
    return isNaN(num) ? 0 : num;
  });
  const cleanLabels = (labels || []).map(l => toEnglishDigits(l));

  // Destroy previous instance on this canvas
  const chartKey = canvas.id || containerId;
  if (window.chartInstances[chartKey]) {
    try {
      window.chartInstances[chartKey].destroy();
    } catch (e) {}
    delete window.chartInstances[chartKey];
  }

  const isEn = _chartIsEn();
  const fontFam = _chartFontFamily();
  let flagsSettingOn = true;
  if (typeof window.isChartBarFlagsEnabled === 'function') {
    flagsSettingOn = window.isChartBarFlagsEnabled();
  } else {
    try { flagsSettingOn = localStorage.getItem('remna_chart_flags') !== 'simple'; } catch (_) {}
  }
  const cleanCountries = Array.isArray(countries) ? countries.map(c => (c ? String(c).trim().toUpperCase() : '')) : [];
  const hasCountries = cleanCountries.some(c => /^[A-Z]{2}$/.test(c));
  const showFlags = flagsSettingOn && hasCountries;
  const barFlagFillMode = typeof window.getUserChartBarFlagFillMode === 'function'
    ? window.getUserChartBarFlagFillMode()
    : getUserChartBarFlagFillMode();
  const useBarPlugin = hasCountries && (showFlags || barFlagFillMode !== 'off');

  const zeroFill = isLight ? 'rgba(148, 163, 184, 0.28)' : 'rgba(148, 163, 184, 0.22)';
  const zeroBorder = isLight ? 'rgba(100, 116, 139, 0.45)' : 'rgba(148, 163, 184, 0.45)';
  const barColors = cleanData.map(v => (Number(v) > 0 ? mainColor : zeroFill));
  const barBorders = cleanData.map(v => (Number(v) > 0 ? borderColor : zeroBorder));
  const ctx = canvas.getContext('2d');
  window.chartInstances[chartKey] = new Chart(ctx, {
    type: 'bar',
    plugins: useBarPlugin ? [_barCountryFlagsPlugin] : [],
    data: {
      labels: cleanLabels,
      datasets: [{
        data: cleanData,
        backgroundColor: barColors,
        borderColor: barBorders,
        borderWidth: 1.5,
        borderRadius: 6,
        borderSkipped: false,
        minBarLength: 4,
        maxBarThickness: isMonthly ? 32 : 22,
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      layout: {
        padding: { top: showFlags ? 20 : 0 }
      },
      animation: _buildChartMotion('bar', isMonthly ? 55 : 42),
      transitions: {
        active: { animation: { duration: 200 } },
      },
      plugins: {
        barCountryFlags: useBarPlugin ? { countries: cleanCountries, showTopFlags: showFlags, fillMode: barFlagFillMode } : undefined,
        legend: { display: false },
        tooltip: {
          rtl: !isEn,
          textDirection: isEn ? 'ltr' : 'rtl',
          displayColors: false,
          backgroundColor: isLight ? 'rgba(255, 255, 255, 0.90)' : 'rgba(15, 23, 42, 0.85)',
          titleColor: tokens?.tooltipTitle || (isLight ? '#0f172a' : '#e2e8f0'),
          borderColor: isLight ? 'rgba(148, 163, 184, 0.45)' : 'rgba(56, 189, 248, 0.35)',
          borderWidth: 1,
          bodyColor: tokens?.tooltipBody || (isLight ? '#0369a1' : '#38bdf8'),
          titleFont: { family: fontFam, size: 11, weight: 'bold' },
          bodyFont: { family: fontFam, size: 12, weight: 'bold' },
          padding: 10,
          cornerRadius: 10,
          callbacks: {
            title: function(context) {
              const lbl = context[0]?.label || '';
              if (isMonthly) {
                if (isEn) {
                  const sLbl = toEnglishDigits(lbl).trim();
                  if (/^W\d+$/i.test(sLbl) || sLbl.toLowerCase().startsWith('week')) return sLbl;
                  if (sLbl.startsWith('هفته')) return `Week ${sLbl.replace('هفته', '').trim()}`;
                  return `Week ${sLbl}`;
                }
                return String(lbl).startsWith('هفته') ? toEnglishDigits(lbl) : `هفته ${toEnglishDigits(lbl)}`;
              }
              if (chartKey === 'repPeakHoursBarCanvas' || String(lbl).includes('-') || String(lbl).includes(':')) {
                const dispLbl = _formatHourRangeLabel(lbl, isEn);
                return String(lbl).includes('-')
                  ? `${_chartTr('بازه ساعتی:', 'Interval:')} ${dispLbl}`
                  : `${_chartTr('ساعت:', 'Hour:')} ${dispLbl}`;
              }
              if (isEn) {
                const enDaysMap = {
                  'ش': 'Saturday', 'شنبه': 'Saturday', 'Sat': 'Saturday',
                  'ی': 'Sunday', 'یکشنبه': 'Sunday', 'Sun': 'Sunday',
                  'د': 'Monday', 'دوشنبه': 'Monday', 'Mon': 'Monday',
                  'س': 'Tuesday', 'سه‌شنبه': 'Tuesday', 'Tue': 'Tuesday',
                  'چ': 'Wednesday', 'چهارشنبه': 'Wednesday', 'Wed': 'Wednesday',
                  'پ': 'Thursday', 'پنج‌شنبه': 'Thursday', 'Thu': 'Thursday',
                  'ج': 'Friday', 'جمعه': 'Friday', 'Fri': 'Friday'
                };
                return enDaysMap[lbl] || lbl;
              }
              const faDaysMap = {
                'ش': 'شنبه', 'شنبه': 'شنبه', 'Sat': 'شنبه',
                'ی': 'یکشنبه', 'یکشنبه': 'یکشنبه', 'Sun': 'یکشنبه',
                'د': 'دوشنبه', 'دوشنبه': 'دوشنبه', 'Mon': 'دوشنبه',
                'س': 'سه‌شنبه', 'سه‌شنبه': 'سه‌شنبه', 'Tue': 'سه‌شنبه',
                'چ': 'چهارشنبه', 'چهارشنبه': 'چهارشنبه', 'Wed': 'چهارشنبه',
                'پ': 'پنج‌شنبه', 'پنج‌شنبه': 'پنج‌شنبه', 'Thu': 'پنج‌شنبه',
                'ج': 'جمعه', 'جمعه': 'جمعه', 'Fri': 'جمعه'
              };
              const dayName = faDaysMap[lbl] || lbl;
              return `روز ${dayName}`;
            },
            label: function(context) {
              const val = context.raw != null ? context.raw : 0;
              const usageLine = `${_chartTr('مصرف:', 'Usage:')} ${fmtTraffic(val, { html: false, isolate: true })}`;
              if (showFlags && Number(val) > 0) {
                const cc = cleanCountries[context.dataIndex];
                if (/^[A-Z]{2}$/.test(cc)) {
                  const info = typeof getCountryInfo === 'function' ? getCountryInfo(cc) : null;
                  const cName = info ? (isEn ? info.nameEn : info.nameFa) : cc;
                  const cFlag = typeof getFlagEmoji === 'function' ? getFlagEmoji(cc) : cc;
                  return [usageLine, `${_chartTr('کشور غالب:', 'Top Server:')} ${cFlag} ${cName}`];
                }
              }
              return usageLine;
            }
          }
        }
      },
      scales: {
        x: {
          grid: { display: false },
          border: { display: false },
          ticks: (chartKey === 'repPeakHoursBarCanvas' || chartKey === 'repDailyChartCanvas' || chartKey === 'repNightlyChartCanvas') ? {
            color: textColor,
            autoSkip: false,
            maxTicksLimit: 12,
            maxRotation: 45,
            minRotation: 45,
            font: { family: fontFam, size: 8.5, weight: '600' },
            callback: function(val, index) {
              const raw = cleanLabels[index] ?? this.getLabelForValue(val);
              return _formatHourRangeLabel(raw, isEn);
            }
          } : {
            color: textColor,
            font: { family: fontFam, size: 10, weight: isLight ? '600' : '500' }
          }
        },
        y: {
          position: 'left',
          beginAtZero: true,
          suggestedMax: cleanData.some(v => v > 0) ? undefined : 1,
          grid: {
            color: gridColor,
          },
          border: { display: false },
          ticks: {
            color: textColor,
            font: { family: fontFam, size: 9, weight: isLight ? '600' : '500' },
            callback: function(val) {
              return fmtTraffic(val, { html: false, isolate: true });
            }
          }
        }
      }
    }
  });
}

function _fmtCompactNodeTraffic(raw) {
  const formatted = fmtTraffic(raw || '0 GB', { html: false });
  return String(formatted).replace(/^(\d+)\.\d+(\s*(?:MB|KB|مگابایت|کیلوبایت))$/i, (_, whole, unit) => {
    return Number(whole) >= 1 ? `${whole}${unit}` : formatted;
  });
}

function renderNodeBreakdown(containerId, nodes, emptyText) {
  const container = document.getElementById(containerId);
  if (!container) return;
  const resolvedEmpty = emptyText || _chartTr('مصرفی ثبت نشده است.', 'No traffic usage recorded.');

  if (!nodes || nodes.length === 0) {
    container.innerHTML = `
      <div class="col-span-2 text-center py-2 t-muted text-[11px]" dir="${_chartIsEn() ? 'ltr' : 'rtl'}">
        ${resolvedEmpty}
      </div>
    `;
    return;
  }

  container.innerHTML = nodes.map(n => {
    const label = escapeHtml(String(n.name || n.country_name || n.country_code || '').trim());
    return `
    <div dir="ltr" class="card-inset px-2 py-2 rounded-xl flex items-center justify-between gap-1 min-w-0">
      <span class="inline-flex items-center gap-1 min-w-0">
        <span class="text-sm shrink-0">${typeof renderFlagHtml === 'function' ? renderFlagHtml(n.flag || '🌐', 'w-4 h-3 inline-block rounded-xs shadow-xs object-cover align-middle') : (n.flag || '🌐')}</span>
        ${label ? `<span class="t-main font-semibold text-[11px] truncate">${label}</span>` : ''}
      </span>
      <span class="font-bold t-main font-sans text-[10.5px] num-bidi shrink-0" dir="ltr">${_fmtCompactNodeTraffic(n.total_formatted)}</span>
    </div>
  `;
  }).join('');
}

async function renderDonutChart(containerId, labels, data, isDevice = false) {
  let canvas = document.getElementById(containerId);
  if (!canvas) return;

  if (typeof Chart === 'undefined') {
    try {
      await ensureChart();
    } catch (e) {
      return;
    }
  }
  if (typeof Chart === 'undefined') return;

  if (canvas.tagName.toLowerCase() !== 'canvas') {
    let innerCanvas = canvas.querySelector('canvas');
    if (!innerCanvas) {
      canvas.innerHTML = '<canvas dir="ltr" class="w-full h-full"></canvas>';
      innerCanvas = canvas.querySelector('canvas');
    }
    canvas = innerCanvas;
  }
  if (canvas && !canvas.getAttribute('dir')) {
    canvas.setAttribute('dir', 'ltr');
  }

  const isLight = document.documentElement.classList.contains('theme-light') || !document.documentElement.classList.contains('dark');
  const tokens = typeof getChartThemeTokens === 'function' ? getChartThemeTokens(isLight) : null;
  const textColor = tokens ? tokens.legend : (isLight ? '#0f172a' : '#f8fafc');

  const defaultColors = getDonutPalette(isLight);

  const cleanData = (data || []).map(v => {
    const num = parseFloat(toEnglishDigits(v));
    return isNaN(num) ? 0 : num;
  });
  const cleanLabels = (labels || []).map(l => toEnglishDigits(l));

  const hasData = cleanData.some(v => v > 0);
  const isEn = _chartIsEn();
  const chartLabels = hasData ? cleanLabels : [isDevice ? _chartTr('بدون دستگاه', 'No Devices') : _chartTr('بدون مصرف', 'No Usage')];
  const chartValues = hasData ? cleanData : [1];
  const chartColors = hasData
    ? cleanLabels.map((lbl, idx) => {
        return defaultColors[idx % defaultColors.length];
      })
    : ['#334155'];

  const chartKey = canvas.id || containerId;
  if (window.chartInstances[chartKey]) {
    try {
      window.chartInstances[chartKey].destroy();
    } catch (e) {}
    delete window.chartInstances[chartKey];
  }

  const ctx = canvas.getContext('2d');
  window.chartInstances[chartKey] = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: chartLabels,
      datasets: [{
        data: chartValues,
        backgroundColor: chartColors,
        borderColor: tokens ? tokens.pointBorder : (isLight ? '#ffffff' : '#0f172a'),
        borderWidth: 2,
        hoverOffset: 7,
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '62%',
      animation: _buildChartMotion('doughnut'),
      transitions: {
        active: { animation: { duration: 220 } },
      },
      plugins: {
        legend: {
          display: true,
          position: 'bottom',
          rtl: !isEn,
          labels: {
            boxWidth: 9,
            boxHeight: 9,
            usePointStyle: true,
            pointStyle: 'circle',
            color: () => {
              const curIsLight = document.documentElement.classList.contains('theme-light') || !document.documentElement.classList.contains('dark');
              return typeof getChartThemeTokens === 'function' ? getChartThemeTokens(curIsLight).legend : (curIsLight ? '#0f172a' : '#f8fafc');
            },
            font: { family: _chartFontFamily(), size: 10.5, weight: '600' },
            padding: 8,
            generateLabels: function(chart) {
              const data = chart.data;
              if (!data.labels?.length || !data.datasets?.length) return [];
              const dataset = data.datasets[0];
              const curIsLight = document.documentElement.classList.contains('theme-light') || !document.documentElement.classList.contains('dark');
              const curTextColor = typeof getChartThemeTokens === 'function' ? getChartThemeTokens(curIsLight).legend : (curIsLight ? '#0f172a' : '#f8fafc');
              return data.labels.map((label, i) => {
                const fill = Array.isArray(dataset.backgroundColor) ? dataset.backgroundColor[i] : dataset.backgroundColor;
                return {
                  text: label,
                  fontColor: curTextColor,
                  color: curTextColor,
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
          }
        },
        tooltip: {
          rtl: !isEn,
          textDirection: isEn ? 'ltr' : 'rtl',
          displayColors: true,
          backgroundColor: tokens?.tooltipBg || (isLight ? '#ffffff' : '#111a2e'),
          titleColor: tokens?.tooltipTitle || (isLight ? '#0f172a' : '#e2e8f0'),
          borderColor: tokens?.tooltipBorder || (isLight ? '#cbd5e1' : '#334155'),
          borderWidth: 1,
          bodyColor: tokens?.tooltipBody || (isLight ? '#0369a1' : '#38bdf8'),
          titleFont: { family: _chartFontFamily(), size: 10, weight: 'bold' },
          bodyFont: { family: _chartFontFamily(), size: 11, weight: 'bold' },
          padding: 8,
          cornerRadius: 8,
          callbacks: {
            label: function(ctx) {
              if (!hasData) return isDevice ? _chartTr('بدون دستگاه ثبت‌شده', 'No registered devices') : _chartTr('بدون مصرف ثبت‌شده', 'No recorded usage');
              const val = ctx.raw;
              if (isDevice) {
                return `${ctx.label}: ${toEnglishDigits(val)} ${_chartTr('دستگاه', Number(val) === 1 ? 'device' : 'devices')}`;
              }
              return `${ctx.label}: ${fmtTraffic(val, { html: false, isolate: true })}`;
            }
          }
        }
      }
    }
  });
}

async function renderLineCurveChart(containerId, labels, data, peakHour = null, extraOpts = {}) {
  let canvas = document.getElementById(containerId);
  if (!canvas) return;

  if (typeof Chart === 'undefined') {
    try {
      await ensureChart();
    } catch (e) {
      return;
    }
  }
  if (typeof Chart === 'undefined') return;

  if (canvas.tagName.toLowerCase() !== 'canvas') {
    let innerCanvas = canvas.querySelector('canvas');
    if (!innerCanvas) {
      canvas.innerHTML = '<canvas dir="ltr" class="w-full h-full"></canvas>';
      innerCanvas = canvas.querySelector('canvas');
    }
    canvas = innerCanvas;
  }
  if (canvas && !canvas.getAttribute('dir')) {
    canvas.setAttribute('dir', 'ltr');
  }

  const isLight = document.documentElement.classList.contains('theme-light');
  const tokens = typeof getChartThemeTokens === 'function' ? getChartThemeTokens(isLight) : null;
  const textColor = tokens ? tokens.tick : (isLight ? '#1e293b' : '#cbd5e1');
  const gridColor = tokens ? tokens.grid : (isLight ? 'rgba(0, 0, 0, 0.06)' : 'rgba(255, 255, 255, 0.06)');

  if (typeof Chart !== 'undefined') {
    Chart.defaults.color = textColor;
  }

  const cleanData = (data || []).map(v => {
    const num = parseFloat(toEnglishDigits(v));
    return isNaN(num) ? 0 : num;
  });
  const cleanLabels = (labels || []).map(l => toEnglishDigits(l));
  const cutoffIndex = Number.isInteger(extraOpts?.cutoffIndex) ? extraOpts.cutoffIndex : null;
  const splitTodayIndex = Number.isInteger(extraOpts?.splitTodayIndex) ? extraOpts.splitTodayIndex : null;
  const tooltipTitles = Array.isArray(extraOpts?.tooltipTitles) ? extraOpts.tooltipTitles : null;

  const chartKey = canvas.id || containerId;
  if (window.chartInstances[chartKey]) {
    try {
      window.chartInstances[chartKey].destroy();
    } catch (e) {}
    delete window.chartInstances[chartKey];
  }

  const ctx = canvas.getContext('2d');
  const barPal = getUserChartBarPalette(isLight);
  const hasCustomBar = (() => {
    try { return Boolean(localStorage.getItem('remna_chart_bar_color')); } catch (_) { return false; }
  })();
  const lineColor = hasCustomBar ? barPal.border : (tokens ? tokens.warn : (isLight ? '#d97706' : '#f59e0b'));
  const lineTopAlpha = hasCustomBar
    ? barPal.fill.replace(/[\d.]+\)\s*$/, isLight ? '0.35)' : '0.30)')
    : (isLight ? 'rgba(245, 158, 11, 0.35)' : 'rgba(245, 158, 11, 0.30)');
  const lineBottomAlpha = hasCustomBar
    ? barPal.fill.replace(/[\d.]+\)\s*$/, '0.0)')
    : 'rgba(245, 158, 11, 0.0)';
  const gradient = ctx.createLinearGradient(0, 0, 0, 150);
  gradient.addColorStop(0, lineTopAlpha);
  gradient.addColorStop(1, lineBottomAlpha);

  const isEn = _chartIsEn();
  const warnColor = lineColor;
  const yestColor = isLight ? 'rgba(14, 116, 144, 0.72)' : 'rgba(56, 189, 248, 0.75)';
  const todayPointBg = lineColor;
  const datasetCfg = {
    label: _chartTr('مصرف ساعتی', 'Hourly Usage'),
    data: cleanData,
    borderColor: warnColor,
    borderWidth: 2,
    backgroundColor: gradient,
    fill: true,
    tension: 0.38,
    pointRadius: cutoffIndex !== null ? (c => (c.dataIndex > cutoffIndex ? 0 : 2)) : 2,
    pointHoverRadius: 5,
    pointBackgroundColor: splitTodayIndex !== null && splitTodayIndex > 0
      ? (c => (c.dataIndex < splitTodayIndex ? yestColor : todayPointBg))
      : todayPointBg,
    pointBorderColor: tokens ? tokens.pointBorder : (isLight ? '#ffffff' : '#0f172a'),
  };
  if (cutoffIndex !== null) {
    datasetCfg.segment = {
      borderDash: (c) => (c.p0DataIndex >= cutoffIndex ? [5, 5] : undefined),
      borderColor: (c) => (c.p0DataIndex >= cutoffIndex ? 'rgba(148, 163, 184, 0.35)' : warnColor),
    };
  } else if (splitTodayIndex !== null && splitTodayIndex > 0) {
    datasetCfg.segment = {
      borderDash: (c) => (c.p0DataIndex < splitTodayIndex ? [4, 4] : undefined),
      borderColor: (c) => (c.p0DataIndex < splitTodayIndex ? yestColor : warnColor),
    };
  }

  window.chartInstances[chartKey] = new Chart(ctx, {
    type: 'line',
    data: {
      labels: cleanLabels,
      datasets: [datasetCfg]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      animation: _buildChartMotion('line', 20),
      transitions: {
        active: { animation: { duration: 200 } },
      },
      elements: {
        point: { hoverRadius: 6, hoverBorderWidth: 2.5 },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          rtl: !isEn,
          textDirection: isEn ? 'ltr' : 'rtl',
          displayColors: false,
          backgroundColor: isLight ? 'rgba(255, 255, 255, 0.90)' : 'rgba(15, 23, 42, 0.85)',
          titleColor: tokens?.tooltipTitle || (isLight ? '#0f172a' : '#ffffff'),
          borderColor: isLight ? 'rgba(148, 163, 184, 0.45)' : 'rgba(56, 189, 248, 0.35)',
          borderWidth: 1,
          bodyColor: tokens?.warn || '#fbbf24',
          titleFont: { family: _chartFontFamily(), size: 10, weight: 'bold' },
          bodyFont: { family: _chartFontFamily(), size: 11, weight: 'bold' },
          padding: 10,
          cornerRadius: 10,
          callbacks: {
            title: (items) => {
              const idx = items[0]?.dataIndex;
              if (tooltipTitles && idx !== undefined && tooltipTitles[idx]) {
                return tooltipTitles[idx];
              }
              return isEn ? `Hour ${items[0]?.label || ''}` : `ساعت ${items[0]?.label || ''}`;
            },
            label: (ctx) => `${_chartTr('مصرف:', 'Usage:')} ${fmtTraffic(ctx.raw, { html: false, isolate: true })}`
          }
        }
      },
      scales: {
        x: {
          grid: { display: false },
          border: { display: false },
          ticks: {
            color: textColor,
            font: { family: _chartFontFamily(), size: 9.5, weight: isLight ? '600' : '500' },
            maxTicksLimit: cleanLabels.length > 24 ? 10 : 12,
          }
        },
        y: {
          position: 'left',
          beginAtZero: true,
          suggestedMax: cleanData.some(v => v > 0) ? undefined : 1,
          grid: { color: gridColor },
          border: { display: false },
          ticks: {
            color: textColor,
            font: { family: _chartFontFamily(), size: 9, weight: isLight ? '600' : '500' },
            callback: (v) => fmtTraffic(v, { html: false, isolate: true })
          }
        }
      }
    }
  });

  const peakBadge = document.getElementById('repPeakHourBadge');
  if (peakBadge && peakHour) {
    peakBadge.innerText = `Peak: ${toEnglishDigits(peakHour)}`;
  }
}

function renderTrafficSplit(splitData) {
  if (!splitData) return;
  // Split card retired from UI; retained calculation for backward compatibility
  const _downPct = splitData.download_percent || 0;
  const _upPct = splitData.upload_percent || 0;
}

function renderBurnRate(burnRate, sub) {
  if (!burnRate) return;
  const speedBadge = document.getElementById('repBurnSpeedBadge');
  const avgDailyEl = document.getElementById('repBurnAvgDaily');
  const projectedDaysEl = document.getElementById('repBurnProjectedDays');
  const analysisTextEl = document.getElementById('repBurnAnalysisText');
  const statusIconEl = document.getElementById('repBurnStatusIcon');
  const analysisBox = document.getElementById('repBurnAnalysisBox');

  const isEn = _chartIsEn();
  const avgGb = burnRate.avg_daily_gb || 0;
  if (speedBadge) {
    speedBadge.innerText = avgGb > 0 ? fmtTraffic(avgGb, { html: false, isolate: true }) : _chartTr('کم‌مصرف', 'Low');
  }

  if (avgDailyEl) {
    avgDailyEl.innerHTML = fmtTraffic(avgGb, { html: true });
  }

  const projDays = burnRate.projected_days;
  if (projectedDaysEl) {
    if (projDays != null && projDays > 0) {
      projectedDaysEl.innerText = isEn ? `~${toEnglishDigits(projDays)} days` : `حدود ${toEnglishDigits(projDays)} روز`;
      projectedDaysEl.dir = isEn ? 'ltr' : 'rtl';
      if (burnRate.status === 'fast') {
        projectedDaysEl.className = 'font-sans text-amber-600 dark:text-amber-400 font-bold text-xs';
      } else {
        projectedDaysEl.className = 'font-sans text-emerald-600 dark:text-emerald-400 font-bold text-xs';
      }
    } else if (burnRate.status === 'unlimited') {
      projectedDaysEl.innerText = _chartTr('نامحدود ♾️', 'Unlimited ♾️');
      projectedDaysEl.className = 'font-sans text-cyan-600 dark:text-cyan-400 font-bold text-xs';
    } else if (burnRate.status === 'exhausted') {
      projectedDaysEl.innerText = _chartTr('پایان‌یافته', 'Exhausted');
      projectedDaysEl.className = 'font-sans text-rose-600 dark:text-rose-400 font-bold text-xs';
    } else {
      projectedDaysEl.innerText = '—';
      projectedDaysEl.className = 'font-sans text-slate-400 text-xs';
    }
  }

  if (analysisTextEl && burnRate.text) {
    analysisTextEl.innerText = burnRate.text;
  }

  const _burnIcon = (name, cls = 'w-4 h-4 shrink-0') => (
    typeof window.uiIcon === 'function' ? window.uiIcon(name, cls) : ''
  );
  if (statusIconEl) {
    if (burnRate.status === 'fast') {
      statusIconEl.innerHTML = _burnIcon('warning');
      if (analysisBox) {
        analysisBox.className = 'p-2.5 rounded-xl s-warn-soft text-xs flex items-start gap-2';
      }
    } else if (burnRate.status === 'safe') {
      statusIconEl.innerHTML = _burnIcon('check');
      if (analysisBox) {
        analysisBox.className = 'p-2.5 rounded-xl s-success-soft text-xs flex items-start gap-2';
      }
    } else if (burnRate.status === 'unlimited') {
      statusIconEl.innerHTML = _burnIcon('sparkles');
      if (analysisBox) {
        analysisBox.className = 'p-2.5 rounded-xl s-accent-soft text-xs flex items-start gap-2';
      }
    } else {
      statusIconEl.innerHTML = _burnIcon('zap');
      if (analysisBox) {
        analysisBox.className = 'p-2.5 rounded-xl card-inset text-xs t-muted flex items-start gap-2';
      }
    }
  }
}

window.renderBarChart = renderBarChart;
window.renderNodeBreakdown = renderNodeBreakdown;
window.renderDonutChart = renderDonutChart;
window.renderLineCurveChart = renderLineCurveChart;
window.renderTrafficSplit = renderTrafficSplit;
window.renderBurnRate = renderBurnRate;
window.ensureChart = ensureChart;
window.CHART_BAR_PALETTES = CHART_BAR_PALETTES;
window.getChartBarPaletteByKey = getChartBarPaletteByKey;
window.getUserChartBarColorKey = getUserChartBarColorKey;
window.getUserChartBarPalette = getUserChartBarPalette;
window.getUserLeaderboardColors = getUserLeaderboardColors;
window.getUserChartBarFlagFillMode = getUserChartBarFlagFillMode;
window.COUNTRY_FLAG_COLORS = COUNTRY_FLAG_COLORS;
