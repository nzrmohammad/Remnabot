/**
 * RemnaStore Pro - Modular Domain Chunk (lazy-loaded)
 */
(function () {
const $ = id => (window.$app ? window.$app(id) : document.getElementById(id));
const _appIsEn = () => Boolean(window._appIsEn?.());
const _appTr = (fa, en) => (window._appTr ? window._appTr(fa, en) : (_appIsEn() ? en : fa));
const _appFmtMoney = (amt, opts = {}) => (window._appFmtMoney ? window._appFmtMoney(amt, opts) : { fullText: String(amt || 0), valueText: String(amt || 0), unit: "" });

const JALALI_MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور', 'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند'];
const GREGORIAN_MONTHS_EN = (typeof window !== 'undefined' && Array.isArray(window.GREGORIAN_MONTHS))
  ? window.GREGORIAN_MONTHS
  : ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const GREGORIAN_MONTHS_SHORT_EN = (typeof window !== 'undefined' && Array.isArray(window.GREGORIAN_MONTHS_SHORT))
  ? window.GREGORIAN_MONTHS_SHORT
  : ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

let currentBdayTab = 'day';

function switchBdayPickerTab(tab) {
  currentBdayTab = tab;
  ['day', 'month', 'year'].forEach(t => {
    const pane = $(`bdayPane${t.charAt(0).toUpperCase() + t.slice(1)}`);
    const tabBtn = $(`bdayTab${t.charAt(0).toUpperCase() + t.slice(1)}`);
    if (t === tab) {
      if (pane) pane.classList.remove('hidden');
      if (tabBtn) {
        tabBtn.className = 'flex-1 py-1.5 rounded-xl font-bold text-xs tab-pill-active transition flex items-center justify-center gap-1';
      }
    } else {
      if (pane) pane.classList.add('hidden');
      if (tabBtn) {
        tabBtn.className = 'flex-1 py-1.5 rounded-xl font-medium text-xs t-muted hover:t-main transition flex items-center justify-center gap-1';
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
        btn.classList.add('active-bday-item', 'font-bold');
        btn.classList.remove('t-main', 'card-inset', 'border-card-border');
      } else {
        btn.classList.remove('active-bday-item', 'font-bold');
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
  const y = parseInt($('birthdayYearSelect')?.value || (_appIsEn() ? '1996' : '1375'), 10);
  const maxDays = _appIsEn()
    ? (window.getGregorianMonthDays ? window.getGregorianMonthDays(y, m) : 31)
    : getJalaliMonthDays(y, m);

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
  const isEn = _appIsEn();
  const langKey = isEn ? 'en' : 'fa';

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

  if (monthGrid && (monthGrid.dataset.lang !== langKey || monthGrid.children.length === 0)) {
    monthGrid.innerHTML = '';
    monthGrid.dataset.lang = langKey;
    const monthNames = isEn ? GREGORIAN_MONTHS_EN : JALALI_MONTHS;
    monthNames.forEach((mName, idx) => {
      const mVal = idx + 1;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('data-val', mVal);
      btn.className = 'bday-grid-btn py-2 px-1 text-center text-xs t-main card-inset hover:t-accent border border-card-border rounded-xl transition font-medium active:scale-95';
      btn.textContent = isEn ? GREGORIAN_MONTHS_SHORT_EN[idx] : mName;
      btn.onclick = () => selectBdayItem('month', mVal, mName, false);
      monthGrid.appendChild(btn);
    });
  }

  if (yearGrid && (yearGrid.dataset.lang !== langKey || yearGrid.children.length === 0)) {
    yearGrid.innerHTML = '';
    yearGrid.dataset.lang = langKey;
    const addYearBtn = (y) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('data-val', y);
      btn.className = 'bday-grid-btn py-1.5 px-0.5 text-center text-xs t-main card-inset hover:t-accent border border-card-border rounded-xl transition font-sans active:scale-95';
      btn.textContent = String(y);
      btn.onclick = () => selectBdayItem('year', y, String(y), false);
      yearGrid.appendChild(btn);
    };
    if (isEn) {
      for (let y = 2012; y >= 1945; y--) addYearBtn(y);
    } else {
      for (let y = 1406; y >= 1350; y--) addYearBtn(y);
    }
  }
}

async function openBirthdayModal() {
  const existingDate = window.lastUserData?.user?.birth_date || '';
  if (existingDate && String(existingDate).trim()) {
    if (typeof window.openBirthdayCountdownModal === 'function') {
      window.openBirthdayCountdownModal();
    } else {
      showToast(_appTr('تاریخ تولد شما قبلاً ثبت شده و قابل تغییر نیست.', 'Your birth date is already saved and cannot be changed.'));
    }
    return;
  }
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }
  const isEn = _appIsEn();
  const dirAttr = isEn ? 'ltr' : 'rtl';
  document.querySelector('#birthdayModal .bday-tabs-bar')?.setAttribute('dir', dirAttr);
  const previewDisp = document.querySelector('#birthdayModal .bday-preview-box > div');
  if (previewDisp) previewDisp.setAttribute('dir', dirAttr);
  initBirthdaySelects();
  if (isEn) {
    selectBdayItem('year', 1996, '1996', false);
    selectBdayItem('month', 4, 'April', false);
    selectBdayItem('day', 1, '1', false);
  } else {
    selectBdayItem('year', 1375, '1375', false);
    selectBdayItem('month', 1, 'فروردین', false);
    selectBdayItem('day', 1, '1', false);
  }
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

async function openAlertPickerModal(type) {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }
  const modal = $('alertThresholdModal');
  const titleEl = $('alertThresholdModalTitle');
  const subEl = $('alertThresholdModalSubtitle');
  const iconBox = $('alertThresholdIconBox');
  const listEl = $('alertThresholdOptionsList');
  if (!modal || !listEl) return;
  const isEn = _appIsEn();

  const rawType = String(type || '');
  const isPerAccTraffic = rawType.startsWith('per_traffic:');
  const isPerAccExpire = rawType.startsWith('per_expire:');
  const accId = (isPerAccTraffic || isPerAccExpire) ? rawType.split(':').slice(1).join(':') : '';

  if (type === 'traffic' || isPerAccTraffic) {
    if (titleEl) {
      titleEl.innerText = isPerAccTraffic
        ? _appTr('درصد هشدار ترافیک این اشتراک', 'Subscription Data Alert Threshold')
        : _appTr('تنظیم درصد هشدار مصرف ترافیک', 'Data Usage Alert Threshold');
    }
    if (subEl) subEl.innerText = _appTr('هنگامی که مصرف بسته به این درصد برسد، ربات پیام هشدار ارسال می‌کند.', 'Receive a bot alert when your data usage reaches this percentage.');
    if (iconBox) {
      iconBox.className = 'w-10 h-10 rounded-xl bg-cyan-500/20 t-accent border border-cyan-500/30 flex items-center justify-center text-lg flex-shrink-0';
      iconBox.innerHTML = '<img src="/static/img/icons/warning.svg?v=fl2" class="ui-icon-img w-5 h-5 shrink-0" width="20" height="20" alt="" />';
    }
    const perAccOv = accId ? (window.lastUserData?.settings?.account_alerts?.[accId] || {}) : {};
    const currentVal = isPerAccTraffic
      ? (perAccOv.traffic_percent !== undefined ? Number(perAccOv.traffic_percent) : -1)
      : parseInt($('settingTrafficPercentSelect')?.value || '80', 10);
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
    if (isPerAccTraffic) {
      const globTp = window.lastUserData?.settings?.traffic_percent || 80;
      options.unshift({
        val: -1,
        label: _appTr(`پیش‌فرض سراسری (${globTp}%)`, `Use Global Default (${globTp}%)`),
        desc: _appTr('پیروی از تنظیم کلی هشدار حجم', 'Follow global traffic warning setting'),
      });
    }
    listEl.innerHTML = options.map(opt => `
      <div data-act="selectAlertSetting" data-args='${escapeHtml(JSON.stringify([rawType, Number(opt.val)]))}' class="alert-picker-option cursor-pointer p-2.5 rounded-xl border transition flex items-center justify-between ${opt.val === currentVal ? 'active-alert-opt s-accent-soft' : 'card-inset t-main hover:border-slate-500'}">
        <div>
          <b class="text-xs block">${escapeHtml(opt.label)}</b>
          <span class="text-[11px] t-muted block mt-0.5">${escapeHtml(opt.desc)}</span>
        </div>
        <div class="w-6 h-6 rounded-full flex items-center justify-center border transition-all ${opt.val === currentVal ? 'bg-cyan-500 border-cyan-500 text-white shadow-xs' : 'border-card-border bg-slate-500/5'}">
          ${opt.val === currentVal ? '<svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" stroke-width="3" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>' : ''}
        </div>
      </div>
    `).join('');
  } else if (type === 'expire' || isPerAccExpire) {
    if (titleEl) {
      titleEl.innerText = isPerAccExpire
        ? _appTr('مهلت هشدار انقضای این اشتراک', 'Subscription Expiry Reminder Timing')
        : _appTr('تنظیم زمان هشدار پایان اعتبار سرویس', 'Expiry Reminder Timing');
    }
    if (subEl) subEl.innerText = _appTr('چند روز مانده به پایان مدت اشتراک پیام یادآوری تمدید ارسال شود؟', 'How many days before expiration should the bot remind you?');
    if (iconBox) {
      iconBox.className = 'w-10 h-10 rounded-xl s-warn-soft border flex items-center justify-center text-lg flex-shrink-0';
      iconBox.innerHTML = '<img src="/static/img/icons/clock.svg?v=fl2" class="ui-icon-img w-5 h-5 shrink-0" width="20" height="20" alt="" />';
    }
    const perAccOv = accId ? (window.lastUserData?.settings?.account_alerts?.[accId] || {}) : {};
    const currentVal = isPerAccExpire
      ? (perAccOv.expire_days !== undefined ? Number(perAccOv.expire_days) : -1)
      : parseInt($('settingExpireDaysSelect')?.value || '3', 10);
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
    if (isPerAccExpire) {
      const globEd = window.lastUserData?.settings?.expire_days || 3;
      options.unshift({
        val: -1,
        label: _appTr(`پیش‌فرض سراسری (${globEd} روز)`, `Use Global Default (${globEd}d)`),
        desc: _appTr('پیروی از تنظیم کلی هشدار انقضا', 'Follow global expiry reminder setting'),
      });
    }
    listEl.innerHTML = options.map(opt => `
      <div data-act="selectAlertSetting" data-args='${escapeHtml(JSON.stringify([rawType, Number(opt.val)]))}' class="alert-picker-option cursor-pointer p-2.5 rounded-xl border transition flex items-center justify-between ${opt.val === currentVal ? 'active-alert-opt s-warn-soft' : 'card-inset t-main hover:border-slate-500'}">
        <div>
          <b class="text-xs block">${escapeHtml(opt.label)}</b>
          <span class="text-[11px] t-muted block mt-0.5">${escapeHtml(opt.desc)}</span>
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
  const rawType = String(type || '');
  if (rawType.startsWith('per_traffic:') || rawType.startsWith('per_expire:')) {
    const isTp = rawType.startsWith('per_traffic:');
    const accId = rawType.split(':').slice(1).join(':');
    const curMap = { ...(window.lastUserData?.settings?.account_alerts || {}) };
    const nextOv = { ...(curMap[accId] || {}) };
    const fieldKey = isTp ? 'traffic_percent' : 'expire_days';
    if (Number(val) < 0) {
      delete nextOv[fieldKey];
    } else {
      nextOv[fieldKey] = Number(val);
    }
    const payloadVal = Object.keys(nextOv).length ? nextOv : null;
    try {
      const res = await window.api?.saveSetting?.('account_alerts', { [accId]: payloadVal });
      if (res && res.ok) {
        if (window.lastUserData) window.lastUserData.settings = res.settings || window.lastUserData.settings;
        hapticFeedback('success');
        showToast(
          Number(val) < 0
            ? _appTr('🔄 آستانه این اشتراک به پیش‌فرض سراسری برگشت.', '🔄 Subscription alert reset to global default.')
            : _appTr('✅ آستانه هشدار اختصاصی اشتراک ذخیره شد.', '✅ Per-account alert threshold saved.'),
          'success'
        );
        if (window.lastUserData && typeof window.hydrateUserInterface === 'function') {
          window.hydrateUserInterface(window.lastUserData);
        }
      } else {
        showToast(_appTr('❌ خطا در ذخیره آستانه اشتراک.', '❌ Failed to save threshold.'), 'error');
      }
    } catch (_) {
      showToast(_appTr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'));
    }
    return;
  }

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
  const isEn = _appIsEn();
  let day = parseInt($('birthdayDaySelect')?.value || '1', 10);
  let month = parseInt($('birthdayMonthSelect')?.value || '1', 10);
  let year = parseInt($('birthdayYearSelect')?.value || (isEn ? '1996' : '1375'), 10);

  if (year >= 1700 && typeof window.gregorianToJalali === 'function') {
    const j = window.gregorianToJalali(year, month, day);
    year = j.jy;
    month = j.jm;
    day = j.jd;
  }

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
      if (saveBtn && typeof window.flashSaveFeedback === 'function') {
        setTimeout(() => window.flashSaveFeedback(saveBtn, 1400), 10);
      } else {
        hapticFeedback('success');
      }
      closeBirthdayModal();

      // Immediately reflect in UI without delay
      const profBirth = $('profileBirthDate');
      if (profBirth) {
        profBirth.innerText = typeof window.formatBirthDateForDisplay === 'function'
          ? window.formatBirthDateForDisplay(formattedDate, isEn)
          : toEnglishDigits(formattedDate);
      }
      const bdayBtn = $('openBirthdayModalBtn');
      if (bdayBtn) bdayBtn.classList.add('hidden');

      if (window.lastUserData?.user) {
        window.lastUserData.user.birth_date = formattedDate;
        window.renderDashboardBirthdayCountdown?.(window.lastUserData.user);
        window.renderProfileCompletion?.(window.lastUserData);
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

async function openBirthdayCountdownModal() {
  const user = window.lastUserData?.user;
  if (!user || !user.birth_date) {
    openBirthdayModal();
    return;
  }
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }

  const isEn = _appIsEn();
  const parts = user.birth_date.replace(/-/g, '/').split('/').map(Number);
  const jYear = parts.length >= 3 && parts[0] > 0 ? parts[0] : 1375;
  const monthNum = parts.length >= 2 && parts[1] > 0 ? parts[1] : 1;
  const jDay = parts.length >= 3 && parts[2] > 0 ? parts[2] : 1;

  let trait = PERSIAN_MONTH_TRAITS[monthNum] || PERSIAN_MONTH_TRAITS[1];
  let monthDisplayText = `${trait.name} (${trait.symbol})`;
  if (isEn) {
    const gDate = (jYear >= 1700)
      ? { gy: jYear, gm: monthNum, gd: jDay }
      : (typeof window.jalaliToGregorian === 'function' ? window.jalaliToGregorian(jYear, monthNum, jDay) : { gy: 1996, gm: monthNum, gd: jDay });
    const gMonthName = GREGORIAN_MONTHS_EN[Math.max(0, Math.min(11, (gDate.gm || 1) - 1))];
    const zodiacIdx = typeof window.getWesternZodiacFromGregorian === 'function'
      ? window.getWesternZodiacFromGregorian(gDate.gm, gDate.gd)
      : monthNum;
    trait = PERSIAN_MONTH_TRAITS[zodiacIdx] || trait;
    monthDisplayText = `${gMonthName} (${trait.symbolEn})`;
  }

  const monthEl = $('bdayTraitMonthName');
  if (monthEl) {
    monthEl.innerText = monthDisplayText;
  }
  const descEl = $('bdayTraitDescription');
  if (descEl) {
    descEl.innerText = isEn ? trait.descriptionEn : trait.description;
    descEl.classList.toggle('text-start', true);
  }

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

async function openMembershipModal() {
  const user = window.lastUserData?.user;
  const sub = window.lastUserData?.active_sub || window.lastUserData?.active_subscription || window.lastUserData?.subscription || {};
  if (!user) return;
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }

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

let expiryCountdownInterval = null;

async function openExpiryCountdownModal() {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }
  window.syncModalExpiryAutoRenewState?.();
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

// VIP Loyalty Modal Handler
async function openLoyaltyModal() {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'commerce_modals');
  }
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
    const _loyFmtParts = (amt) => (typeof window.formatDisplayMoneyParts === 'function'
      ? window.formatDisplayMoneyParts(amt)
      : { valueText: Number(amt || 0).toLocaleString('en-US'), unit: _appTr('تومان', 'Toman'), fullText: `${Number(amt || 0).toLocaleString('en-US')} ${_appTr('تومان', 'Toman')}` });
    const _loyFmtMoney = (amt) => _loyFmtParts(amt).fullText;
    const _loyFmtHtml = (amt) => {
      const p = _loyFmtParts(amt);
      return `<span class="inline-flex items-center gap-1" dir="${isEn ? 'ltr' : 'rtl'}"><span dir="ltr" class="num-bidi">${escapeHtml(p.valueText)}</span><span>${escapeHtml(p.unit)}</span></span>`;
    };
    if ($('loyaltyModalCurrentName')) $('loyaltyModalCurrentName').innerText = loyalty.name || _appTr('برنزی', 'Bronze');
    const spentParts = _loyFmtParts(loyalty.total_spent || 0);
    if ($('loyaltyModalTotalSpent')) $('loyaltyModalTotalSpent').innerText = spentParts.valueText;
    if ($('loyaltyModalTotalSpentUnit')) $('loyaltyModalTotalSpentUnit').innerText = spentParts.unit;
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
      bronzeSpentEl.innerHTML = _appIsEn() ? `From ${_loyFmtHtml(0)}` : `از ${_loyFmtHtml(0)}`;
    }
    if (Array.isArray(loyalty.all_tiers)) {
      loyalty.all_tiers.forEach(t => {
        const spentEl = $(`loyaltyTierCard_${t.id}_spent`);
        const pctEl = $(`loyaltyTierCard_${t.id}_pct`);
        if (spentEl && t.min_spent !== undefined) {
          spentEl.innerHTML = _loyFmtHtml(t.min_spent);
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

async function openKillAllSessionsModal() {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }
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

async function openKillSingleDeviceModal(hwid, model, ip) {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'account_modals');
  }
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

let _killDeviceInFlight = false;

async function confirmKillSingleDevice(retryHwid = null) {
  const hwid = retryHwid || pendingKillSingleHwid;
  if (!hwid || _killDeviceInFlight) return;
  _killDeviceInFlight = true;
  closeKillSingleDeviceModal();
  try {
    const res = await window.api.killDevice(hwid, window.currentAccountId);
    if (res && res.ok) {
      showToast(_appTr('✅ دستگاه با موفقیت قطع شد.', '✅ Device disconnected successfully.'));
      syncUserDataWithApi();
    } else {
      showToast(
        `❌ ${res?.error || _appTr('خطا در قطع دستگاه', 'Failed to disconnect device')}`,
        'error',
        5500,
        { actionLabel: _appTr('تلاش مجدد', 'Retry'), onRetry: () => confirmKillSingleDevice(hwid) }
      );
    }
  } catch (e) {
    showToast(
      _appTr('❌ اینترنت ناپایدار است؛ قطع دستگاه انجام نشد.', '❌ Unstable connection; could not disconnect device.'),
      'error',
      6000,
      { actionLabel: _appTr('تلاش مجدد', 'Retry'), onRetry: () => confirmKillSingleDevice(hwid) }
    );
  } finally {
    _killDeviceInFlight = false;
  }
}

window.openKillSingleDeviceModal = openKillSingleDeviceModal;
window.closeKillSingleDeviceModal = closeKillSingleDeviceModal;
window.confirmKillSingleDevice = confirmKillSingleDevice;
window.saveBirthday = saveBirthday;
})();
