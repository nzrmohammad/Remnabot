/**
 * RemnaStore Pro - Modular Domain Chunk (lazy-loaded)
 */
(function () {
const $ = id => (window.$app ? window.$app(id) : document.getElementById(id));
const _appIsEn = () => Boolean(window._appIsEn?.());
const _appTr = (fa, en) => (window._appTr ? window._appTr(fa, en) : (_appIsEn() ? en : fa));
const _appFmtMoney = (amt, opts = {}) => (window._appFmtMoney ? window._appFmtMoney(amt, opts) : { fullText: String(amt || 0), valueText: String(amt || 0), unit: "" });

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
  if (_giftSelectedService) selectGiftService(_giftSelectedService.id);
  updateGiftCostDisplay();
}
window.syncGiftModalCurrencyUI = syncGiftModalCurrencyUI;

async function openGiftModal() {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'commerce_modals');
  }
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

async function openGiftServiceSelectModal() {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'commerce_modals');
  }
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

function _formatGiftPlanSpecsHtml(plan) {
  const isEn = _appIsEn();
  const isTimeOnly = plan.plan_type === 'time' || (plan.duration_days > 0 && (!plan.traffic_gb || plan.traffic_gb <= 0));
  const isTrafficOnly = plan.plan_type === 'traffic' || (plan.traffic_gb > 0 && (!plan.duration_days || plan.duration_days <= 0));
  const daysWord = _appTr('روز', plan.duration_days === 1 ? 'day' : 'days');
  const unlimLabel = _appTr('نامحدود', 'Unlimited');
  const durHtml = plan.duration_days > 0
    ? `<span class="inline-flex items-center gap-1 font-sans" dir="${isEn ? 'ltr' : 'rtl'}"><img src="/static/img/icons/clock.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" alt="" /><b class="t-main"><bdi class="num-bidi" dir="ltr">${plan.duration_days}</bdi> ${daysWord}</b></span>`
    : `<span class="inline-flex items-center gap-1 font-sans"><img src="/static/img/icons/clock.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" alt="" /><b class="t-main">${unlimLabel}</b></span>`;
  const trafLabel = plan.traffic_gb > 0 ? fmtTraffic(plan.traffic_gb, { html: false }) : unlimLabel;
  const trafHtml = plan.traffic_gb > 0
    ? `<span class="inline-flex items-center gap-1 font-sans" dir="ltr"><img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" alt="" /><b class="font-sans num-bidi t-main" dir="ltr">${escapeHtml(trafLabel)}</b></span>`
    : `<span class="inline-flex items-center gap-1 font-sans"><img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" alt="" /><b class="t-main">${unlimLabel}</b></span>`;
  if (isTimeOnly) return durHtml;
  if (isTrafficOnly) return trafHtml;
  return isEn ? `${trafHtml}${durHtml}` : `${durHtml}${trafHtml}`;
}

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
    const specsHtml = _formatGiftPlanSpecsHtml(p);

    const priceHtml = `
      <div class="flex items-center gap-1 shrink-0" dir="${isEn ? 'ltr' : 'rtl'}">
        <span class="text-xs font-bold t-pink font-sans num-bidi">${priceStr}</span>
        <span class="text-[11px] t-muted">${giftUnit}</span>
      </div>
    `;
    const infoHtml = `
      <div class="space-y-1 min-w-0 ${isEn ? 'text-left' : 'text-left pl-1'} flex-1">
        <b class="text-xs t-main block truncate" dir="ltr">${formatPlanTitle(p.name, { iconPosition: 'left' })}</b>
        <div class="flex items-center ${isEn ? 'justify-start' : 'justify-end'} gap-2.5 text-[11px] t-muted flex-wrap" dir="${isEn ? 'ltr' : 'rtl'}">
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
  window._giftSelectedService = chosen;

  const titleEl = $('giftSelectedServiceTitle');
  const specsEl = $('giftSelectedServiceSpecs');
  const priceWrap = $('giftSelectedServicePriceWrap');
  const priceEl = $('giftSelectedServicePrice');
  const priceUnitEl = $('giftSelectedServicePriceUnit');
  const hiddenInp = $('giftServiceSelect');

  const iconEl = $('giftSelectedServiceIcon');
  const isEn = _appIsEn();

  if (titleEl) {
    titleEl.removeAttribute('data-i18n');
    titleEl.innerHTML = formatPlanTitle(chosen.name, { iconPosition: 'left' });
  }
  if (iconEl) iconEl.classList.add('hidden');
  if (specsEl) {
    specsEl.removeAttribute('data-i18n');
    specsEl.dir = isEn ? 'ltr' : 'rtl';
    specsEl.className = `text-[11px] t-muted flex items-center ${isEn ? 'justify-start' : 'justify-end'} gap-2.5 flex-wrap leading-snug`;
    specsEl.innerHTML = _formatGiftPlanSpecsHtml(chosen);
    specsEl.classList.remove('hidden');
  }
  const priceDisp = _appFmtMoney(chosen.original_price ?? chosen.price ?? 0);
  if (priceWrap) priceWrap.dir = isEn ? 'ltr' : 'rtl';
  if (priceEl) priceEl.innerText = priceDisp.valueText;
  if (priceUnitEl) priceUnitEl.innerText = priceDisp.unit;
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
      const boxTitle = $('giftCreatedBoxTitle');
      if (boxTitle) boxTitle.innerText = _appTr('هدیه شما با موفقیت ایجاد شد!', 'Gift created successfully!');
      $('giftCreatedCodeRow')?.classList.remove('hidden');
      const linkLbl = $('giftCreatedLinkLabel');
      if (linkLbl) linkLbl.innerText = _appTr('لینک دریافت هدیه برای ارسال به دوستتان:', 'Gift claim link to send to your friend:');
      $('giftCreatedShareTgBtn')?.classList.add('hidden');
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
      requestAnimationFrame(() => {
        try {
          successBox.scrollIntoView({ behavior: 'smooth', block: 'center' });
        } catch (e) {}
      });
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
      const dateStr = isEn
        ? (g.created_at_gregorian || (g.created_at ? window.formatLocalizedDate?.(g.created_at) : '') || '')
        : (g.created_at_jalali || (g.created_at && window.formatDateToJalali ? window.formatDateToJalali(g.created_at) : ''));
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

function _resolveInvoiceLogoUrl(inv) {
  const raw = String(
    inv?.seller?.logo_url
    || window.lastUserData?.store_logo_url
    || window.storeSettings?.store_logo_url
    || ''
  ).trim();
  if (!raw) return '';
  if (raw.startsWith('/')) return raw;
  return typeof window.safeHttpUrl === 'function' ? window.safeHttpUrl(raw) : '';
}

function _loadCanvasLogoImage(url) {
  if (!url) return Promise.resolve(null);
  return new Promise((resolve) => {
    let settled = false;
    const done = (val) => {
      if (settled) return;
      settled = true;
      resolve(val);
    };
    const timer = setTimeout(() => done(null), 2500);
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      clearTimeout(timer);
      done(img.naturalWidth > 0 ? img : null);
    };
    img.onerror = () => {
      clearTimeout(timer);
      done(null);
    };
    img.src = url;
  });
}

function _pickInvoiceDateText(inv) {
  if (!inv) return '—';
  const datePart = _appIsEn()
    ? (inv.date_gregorian || (inv.created_at_iso ? window.formatLocalizedDate?.(inv.created_at_iso) : '') || inv.date_jalali || '—')
    : (inv.date_jalali || inv.date_gregorian || '—');
  const timePart = inv.time_jalali || '';
  return timePart && timePart !== '—' ? `${datePart} - ${timePart}` : String(datePart || '—');
}

function renderInvoiceModalFields(inv, orderId) {
  currentInvoiceData = inv;
  $('invNumberDisplay').innerText = inv.invoice_number || `INV-${orderId}`;
  $('invDateDisplay').innerText = _pickInvoiceDateText(inv);
  $('invSellerName').innerText = inv.seller?.name || window.lastUserData?.store_name || _appTr('سرویس ابری رمنا', 'Remna Cloud Service');
  const logoUrl = _resolveInvoiceLogoUrl(inv);
  const wmLogo = $('invWatermarkLogo');
  const hdrLogo = $('invSellerLogoImg');
  const defIcon = $('invSellerDefaultIcon');
  if (wmLogo) {
    if (logoUrl) {
      wmLogo.src = logoUrl;
      wmLogo.classList.remove('hidden');
    } else {
      wmLogo.removeAttribute('src');
      wmLogo.classList.add('hidden');
    }
  }
  if (hdrLogo && defIcon) {
    if (logoUrl) {
      hdrLogo.src = logoUrl;
      hdrLogo.classList.remove('hidden');
      defIcon.classList.add('hidden');
    } else {
      hdrLogo.removeAttribute('src');
      hdrLogo.classList.add('hidden');
      defIcon.classList.remove('hidden');
    }
  } else if (defIcon) {
    defIcon.classList.remove('hidden');
  }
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
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'commerce_modals');
  }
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
    const rawTxDate = _appIsEn() ? (tx.date_formatted || tx.date_jalali || '') : (tx.date_jalali || '');
    const splitParts = String(rawTxDate).includes(' - ') ? String(rawTxDate).split(' - ') : [String(rawTxDate || '—'), ''];
    const fallbackInv = {
      order_id: tx.id,
      invoice_number: `INV-${String(tx.id).padStart(5, '0')}`,
      date_jalali: tx.date_jalali ? String(tx.date_jalali).split(' ')[0] : '—',
      date_gregorian: _appIsEn() ? (splitParts[0] || '—') : undefined,
      time_jalali: splitParts[1] ? splitParts[1].trim() : '—',
      created_at_iso: tx.created_at || '',
      seller: {
        name: window.lastUserData?.store_name || _appTr('سرویس ابری رمنا', 'Remna Cloud Service'),
        logo_url: _resolveInvoiceLogoUrl(null),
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

function _canvasRoundRectPath(ctx, x, y, w, h, r) {
  ctx.beginPath();
  if (typeof ctx.roundRect === 'function') {
    ctx.roundRect(x, y, w, h, r);
  } else {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.moveTo(x + rad, y);
    ctx.lineTo(x + w - rad, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + rad);
    ctx.lineTo(x + w, y + h - rad);
    ctx.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
    ctx.lineTo(x + rad, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - rad);
    ctx.lineTo(x, y + rad);
    ctx.quadraticCurveTo(x, y, x + rad, y);
    ctx.closePath();
  }
}

function _drawReceiptCardBox(ctx, x, y, w, h, r, { fill, stroke, lineWidth = 1.25 } = {}) {
  ctx.save();
  _canvasRoundRectPath(ctx, x, y, w, h, r);
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lineWidth;
    ctx.stroke();
  }
  ctx.restore();
}

function _drawReceiptIcon(ctx, kind, cx, cy, size, color) {
  const s = size / 24;
  ctx.save();
  ctx.translate(cx - 12 * s, cy - 12 * s);
  ctx.scale(s, s);
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  ctx.lineWidth = 2;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  if (kind === 'bolt') {
    ctx.beginPath();
    ctx.moveTo(13, 2);
    ctx.lineTo(4, 14);
    ctx.lineTo(12, 14);
    ctx.lineTo(11, 22);
    ctx.lineTo(20, 10);
    ctx.lineTo(12, 10);
    ctx.closePath();
    ctx.fill();
  } else if (kind === 'user') {
    ctx.beginPath();
    ctx.arc(12, 7.5, 4, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(4.5, 20);
    ctx.arc(12, 20, 7.5, Math.PI, 0, false);
    ctx.stroke();
  } else if (kind === 'id-badge') {
    _canvasRoundRectPath(ctx, 2.5, 4.5, 19, 15, 3);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(15.5, 10.5, 2.1, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(12.2, 16);
    ctx.quadraticCurveTo(15.5, 13.5, 18.8, 16);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(6, 9.5);
    ctx.lineTo(10, 9.5);
    ctx.moveTo(6, 13.5);
    ctx.lineTo(10, 13.5);
    ctx.stroke();
  } else if (kind === 'package') {
    ctx.beginPath();
    ctx.moveTo(12, 2.5);
    ctx.lineTo(20.5, 7);
    ctx.lineTo(20.5, 17);
    ctx.lineTo(12, 21.5);
    ctx.lineTo(3.5, 17);
    ctx.lineTo(3.5, 7);
    ctx.closePath();
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(3.5, 7);
    ctx.lineTo(12, 11.5);
    ctx.lineTo(20.5, 7);
    ctx.moveTo(12, 11.5);
    ctx.lineTo(12, 21.5);
    ctx.stroke();
  } else if (kind === 'clock') {
    ctx.beginPath();
    ctx.arc(12, 12, 9, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(12, 7);
    ctx.lineTo(12, 12.2);
    ctx.lineTo(15.5, 14.5);
    ctx.stroke();
  } else if (kind === 'wallet') {
    _canvasRoundRectPath(ctx, 2.5, 5.5, 19, 13.5, 3);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(2.5, 9.5);
    ctx.lineTo(21.5, 9.5);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(16.5, 14.2, 1.3, 0, Math.PI * 2);
    ctx.fill();
  } else if (kind === 'check') {
    ctx.beginPath();
    ctx.arc(12, 12, 9.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    ctx.moveTo(7.8, 12.3);
    ctx.lineTo(10.8, 15.2);
    ctx.lineTo(16.4, 9.2);
    ctx.stroke();
  } else if (kind === 'close') {
    ctx.beginPath();
    ctx.arc(12, 12, 9.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 2.3;
    ctx.beginPath();
    ctx.moveTo(8.5, 8.5);
    ctx.lineTo(15.5, 15.5);
    ctx.moveTo(15.5, 8.5);
    ctx.lineTo(8.5, 15.5);
    ctx.stroke();
  } else if (kind === 'sync') {
    ctx.beginPath();
    ctx.arc(12, 12, 8.5, 0.3, Math.PI * 1.85);
    ctx.stroke();
  }
  ctx.restore();
}

function _drawDirectionalLabelWithIcon(ctx, { label, icon, iconColor, textColor, font, edgeX, y, isEn, iconSize = 16, gap = 8 }) {
  ctx.save();
  ctx.font = font;
  const iconRadius = iconSize / 2;
  const iconCx = isEn ? (edgeX + iconRadius) : (edgeX - iconRadius);
  const textX = isEn ? (edgeX + iconSize + gap) : (edgeX - iconSize - gap);
  _drawReceiptIcon(ctx, icon, iconCx, y - 4, iconSize, iconColor);
  ctx.direction = isEn ? 'ltr' : 'rtl';
  ctx.textAlign = isEn ? 'left' : 'right';
  ctx.fillStyle = textColor;
  ctx.fillText(label, textX, y);
  ctx.restore();
}

function _drawSpecChip(ctx, text, { leftX, rightX, cy, canvasFont, isEn }) {
  const clean = String(text || '').trim();
  if (!clean || clean === '—') return 0;
  const fontSpec = `bold 12.5px ${canvasFont}`;
  ctx.save();
  const partsMatch = !isEn && clean.match(/^([\d,.]+)\s+([^\d].*)$/);
  let innerW;
  let unitW = 0;
  if (partsMatch) {
    ctx.font = fontSpec;
    unitW = ctx.measureText(partsMatch[2]).width;
    ctx.font = 'bold 13px sans-serif';
    const numW = ctx.measureText(partsMatch[1]).width;
    innerW = unitW + 5 + numW;
  } else {
    ctx.font = fontSpec;
    innerW = ctx.measureText(clean).width;
  }
  const chipW = Math.ceil(innerW + 20);
  const chipH = 26;
  const chipX = leftX !== undefined ? leftX : (rightX - chipW);
  const chipY = cy - chipH / 2;

  _drawReceiptCardBox(ctx, chipX, chipY, chipW, chipH, 8, {
    fill: '#ffffff',
    stroke: '#bae6fd',
    lineWidth: 1,
  });

  const baselineY = cy + 4.5;
  ctx.fillStyle = '#0369a1';
  if (partsMatch) {
    const textStart = chipX + 10;
    ctx.font = fontSpec;
    ctx.direction = 'rtl';
    ctx.textAlign = 'left';
    ctx.fillText(partsMatch[2], textStart, baselineY);
    ctx.direction = 'ltr';
    ctx.font = 'bold 13px sans-serif';
    ctx.fillText(partsMatch[1], textStart + unitW + 5, baselineY);
  } else {
    ctx.font = fontSpec;
    ctx.direction = isEn ? 'ltr' : 'rtl';
    ctx.textAlign = 'center';
    ctx.fillText(clean, chipX + chipW / 2, baselineY);
  }
  ctx.restore();
  return chipW;
}

async function generateInvoiceShareCard(invData) {
  const inv = invData || currentInvoiceData;
  if (!inv) return null;

  const canvas = document.createElement('canvas');
  canvas.width = 640;
  canvas.height = 700;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;

  // 1. Clean Light Pearl Backdrop
  const bgGrad = ctx.createLinearGradient(0, 0, 640, 700);
  bgGrad.addColorStop(0, '#f1f5f9');
  bgGrad.addColorStop(0.5, '#f8fafc');
  bgGrad.addColorStop(1, '#eef2ff');
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, 640, 700);

  // Subtle pastel ambient highlights
  const glow1 = ctx.createRadialGradient(540, 90, 10, 540, 90, 260);
  glow1.addColorStop(0, 'rgba(14, 165, 233, 0.10)');
  glow1.addColorStop(1, 'transparent');
  ctx.fillStyle = glow1;
  ctx.fillRect(0, 0, 640, 700);

  const glow2 = ctx.createRadialGradient(90, 610, 10, 90, 610, 260);
  glow2.addColorStop(0, 'rgba(16, 185, 129, 0.08)');
  glow2.addColorStop(1, 'transparent');
  ctx.fillStyle = glow2;
  ctx.fillRect(0, 0, 640, 700);

  // 2. Elevated Pure White Receipt Card
  ctx.save();
  ctx.shadowColor = 'rgba(15, 23, 42, 0.07)';
  ctx.shadowBlur = 22;
  ctx.shadowOffsetY = 8;
  _drawReceiptCardBox(ctx, 24, 24, 592, 652, 24, { fill: '#ffffff' });
  ctx.restore();
  _drawReceiptCardBox(ctx, 24, 24, 592, 652, 24, { stroke: '#e2e8f0', lineWidth: 1.5 });

  // 2.5 Store Logo Watermark (centered subtle background imprint)
  const logoImg = await _loadCanvasLogoImage(_resolveInvoiceLogoUrl(inv));
  if (logoImg && logoImg.naturalWidth > 0 && logoImg.naturalHeight > 0) {
    const maxWm = 240;
    const wmScale = Math.min(maxWm / logoImg.naturalWidth, maxWm / logoImg.naturalHeight);
    const wmW = logoImg.naturalWidth * wmScale;
    const wmH = logoImg.naturalHeight * wmScale;
    ctx.save();
    _canvasRoundRectPath(ctx, 26, 26, 588, 648, 22);
    ctx.clip();
    ctx.globalAlpha = 0.085;
    ctx.drawImage(logoImg, (640 - wmW) / 2, (700 - wmH) / 2, wmW, wmH);
    ctx.restore();
  }

  // 3. Header Section
  const isEn = _appIsEn();
  const canvasFont = isEn ? 'Inter, sans-serif' : 'Vazirmatn, sans-serif';
  const primaryAlign = isEn ? 'left' : 'right';
  const oppAlign = isEn ? 'right' : 'left';
  const cardRightEdge = 588;
  const cardLeftEdge = 52;
  const innerRightEdge = 568;
  const innerLeftEdge = 72;

  let headerEdgeX = isEn ? cardLeftEdge : cardRightEdge;
  if (logoImg && logoImg.naturalWidth > 0 && logoImg.naturalHeight > 0) {
    const logoBoxSize = 42;
    const logoX = isEn ? cardLeftEdge : (cardRightEdge - logoBoxSize);
    const logoY = 48;
    _drawReceiptCardBox(ctx, logoX, logoY, logoBoxSize, logoBoxSize, 11, {
      fill: '#f8fafc',
      stroke: '#e2e8f0',
      lineWidth: 1.2,
    });
    ctx.save();
    _canvasRoundRectPath(ctx, logoX, logoY, logoBoxSize, logoBoxSize, 11);
    ctx.clip();
    const hPad = 4;
    const hMax = logoBoxSize - hPad * 2;
    const hScale = Math.min(hMax / logoImg.naturalWidth, hMax / logoImg.naturalHeight);
    const hW = logoImg.naturalWidth * hScale;
    const hH = logoImg.naturalHeight * hScale;
    ctx.drawImage(logoImg, logoX + (logoBoxSize - hW) / 2, logoY + (logoBoxSize - hH) / 2, hW, hH);
    ctx.restore();
    headerEdgeX = isEn ? (cardLeftEdge + logoBoxSize + 12) : (cardRightEdge - logoBoxSize - 12);
  }

  // Official Receipt Title + Lightning Icon strictly on the RIGHT of title in FA
  const iconBoxSize = 28;
  const badgeX = isEn ? headerEdgeX : (headerEdgeX - iconBoxSize);
  _drawReceiptCardBox(ctx, badgeX, 50, iconBoxSize, iconBoxSize, 9, {
    fill: '#fef3c7',
    stroke: '#fde68a',
    lineWidth: 1,
  });
  _drawReceiptIcon(ctx, 'bolt', badgeX + iconBoxSize / 2, 64, 17, '#d97706');

  const titleX = isEn ? (badgeX + iconBoxSize + 10) : (badgeX - 10);
  ctx.save();
  ctx.direction = isEn ? 'ltr' : 'rtl';
  ctx.textAlign = primaryAlign;
  ctx.fillStyle = '#0284c7';
  ctx.font = `bold 20px ${canvasFont}`;
  ctx.fillText(_appTr('رسید رسمی پرداخت', 'Official Payment Receipt'), titleX, 71);

  ctx.fillStyle = '#64748b';
  ctx.font = `12.5px ${canvasFont}`;
  ctx.fillText(_appTr('تاییدیه الکترونیک تراکنش معتبر', 'Verified Digital Transaction Receipt'), headerEdgeX, 97);
  ctx.restore();

  // Invoice Number & Date (Opposite corner)
  const oppHeaderX = isEn ? cardRightEdge : cardLeftEdge;
  ctx.save();
  ctx.direction = 'ltr';
  ctx.textAlign = oppAlign;
  ctx.fillStyle = '#0284c7';
  ctx.font = 'bold 15px sans-serif';
  const invNumber = inv.invoice_number || `INV-${inv.order_id || '00000'}`;
  ctx.fillText(invNumber, oppHeaderX, 68);

  ctx.fillStyle = '#64748b';
  ctx.font = '12.5px sans-serif';
  ctx.fillText(_pickInvoiceDateText(inv), oppHeaderX, 94);
  ctx.restore();

  // Header Divider
  ctx.save();
  ctx.strokeStyle = '#e2e8f0';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(52, 120);
  ctx.lineTo(588, 120);
  ctx.stroke();
  ctx.restore();

  // 4. Buyer Box: Stacked 2 rows (Subscriber + Icon, then next line User ID + Icon; values on opposite side)
  _drawReceiptCardBox(ctx, 52, 140, 536, 104, 16, {
    fill: '#f8fafc',
    stroke: '#e2e8f0',
    lineWidth: 1.25,
  });

  const buyerLabelEdge = isEn ? innerLeftEdge : innerRightEdge;
  const buyerValEdge = isEn ? innerRightEdge : innerLeftEdge;
  const buyerName = String(inv.buyer?.name || window.lastUserData?.user?.first_name || _appTr('کاربر گرامی', 'Valued User')).trim();
  const buyerId = String(inv.buyer?.telegram_id || window.lastUserData?.user?.id || '—');

  // Row 1: Subscriber
  _drawDirectionalLabelWithIcon(ctx, {
    label: _appTr('مشترک سرویس', 'Subscriber'),
    icon: 'user',
    iconColor: '#0284c7',
    textColor: '#475569',
    font: `bold 13.5px ${canvasFont}`,
    edgeX: buyerLabelEdge,
    y: 171,
    isEn,
    iconSize: 16,
  });
  ctx.save();
  ctx.direction = /[\u0600-\u06FF]/.test(buyerName) ? 'rtl' : 'ltr';
  ctx.textAlign = oppAlign;
  ctx.fillStyle = '#0f172a';
  ctx.font = `bold 15px ${canvasFont}`;
  ctx.fillText(buyerName, buyerValEdge, 171, 290);
  ctx.restore();

  // Divider between Subscriber & User ID rows
  ctx.save();
  ctx.strokeStyle = '#e2e8f0';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(72, 192);
  ctx.lineTo(568, 192);
  ctx.stroke();
  ctx.restore();

  // Row 2: User ID
  _drawDirectionalLabelWithIcon(ctx, {
    label: _appTr('شناسه کاربری', 'User ID'),
    icon: 'id-badge',
    iconColor: '#0284c7',
    textColor: '#475569',
    font: `bold 13.5px ${canvasFont}`,
    edgeX: buyerLabelEdge,
    y: 223,
    isEn,
    iconSize: 16,
  });
  ctx.save();
  ctx.direction = 'ltr';
  ctx.textAlign = oppAlign;
  ctx.fillStyle = '#0284c7';
  ctx.font = 'bold 15px sans-serif';
  ctx.fillText(buyerId, buyerValEdge, 223);
  ctx.restore();

  // 5. Plan Details Ticket Box (Light Sky Tint)
  _drawReceiptCardBox(ctx, 52, 262, 536, 238, 18, {
    fill: '#f0f9ff',
    stroke: '#bae6fd',
    lineWidth: 1.5,
  });

  // Row 1: Plan Name (نام بسته on right, Silver cleanly on left)
  const rawItemTitle = (inv.item?.title || _appTr('اشتراک ویژه', 'Premium Subscription'))
    .replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]|[\u2600-\u27BF]|\uFE0F/gu, '')
    .trim() || _appTr('اشتراک ویژه', 'Premium Subscription');

  _drawDirectionalLabelWithIcon(ctx, {
    label: _appTr('نام بسته', 'Plan Name'),
    icon: 'package',
    iconColor: '#0284c7',
    textColor: '#475569',
    font: `bold 13.5px ${canvasFont}`,
    edgeX: buyerLabelEdge,
    y: 298,
    isEn,
    iconSize: 16,
  });
  ctx.save();
  ctx.direction = /[\u0600-\u06FF]/.test(rawItemTitle) ? 'rtl' : 'ltr';
  ctx.textAlign = oppAlign;
  ctx.fillStyle = '#0369a1';
  ctx.font = `bold 17px ${canvasFont}`;
  ctx.fillText(rawItemTitle, buyerValEdge, 298, 290);
  ctx.restore();

  // Row 2: Separate Volume & Duration Chips (No BiDi scrambling)
  _drawDirectionalLabelWithIcon(ctx, {
    label: _appTr('حجم و اعتبار', 'Data & Duration'),
    icon: 'clock',
    iconColor: '#64748b',
    textColor: '#475569',
    font: `bold 13.5px ${canvasFont}`,
    edgeX: buyerLabelEdge,
    y: 344,
    isEn,
    iconSize: 15,
  });

  const durTxt = String(inv.item?.duration_text || '').trim();
  const trafTxt = String(inv.item?.traffic_text || '').trim();
  if (isEn) {
    let cursorX = innerRightEdge;
    if (durTxt && durTxt !== '—') {
      const w = _drawSpecChip(ctx, durTxt, { rightX: cursorX, cy: 340, canvasFont, isEn: true });
      if (w > 0) cursorX -= (w + 8);
    }
    if (trafTxt && trafTxt !== '—') {
      _drawSpecChip(ctx, trafTxt, { rightX: cursorX, cy: 340, canvasFont, isEn: true });
    }
  } else {
    let cursorX = innerLeftEdge;
    if (durTxt && durTxt !== '—') {
      const w = _drawSpecChip(ctx, durTxt, { leftX: cursorX, cy: 340, canvasFont, isEn: false });
      if (w > 0) cursorX += (w + 8);
    }
    if (trafTxt && trafTxt !== '—') {
      _drawSpecChip(ctx, trafTxt, { leftX: cursorX, cy: 340, canvasFont, isEn: false });
    }
  }

  // Perforated Ticket Line + Side Notches
  ctx.save();
  ctx.setLineDash([7, 5]);
  ctx.strokeStyle = '#bae6fd';
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(64, 384);
  ctx.lineTo(576, 384);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = '#ffffff';
  ctx.strokeStyle = '#bae6fd';
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.arc(52, 384, 9, -Math.PI / 2, Math.PI / 2);
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(588, 384, 9, Math.PI / 2, -Math.PI / 2);
  ctx.fill();
  ctx.stroke();
  ctx.restore();

  // Row 3: Amount Paid (تومان strictly on the LEFT of number in Persian!)
  _drawDirectionalLabelWithIcon(ctx, {
    label: _appTr('مبلغ پرداخت شده', 'Amount Paid'),
    icon: 'wallet',
    iconColor: '#059669',
    textColor: '#475569',
    font: `bold 14px ${canvasFont}`,
    edgeX: buyerLabelEdge,
    y: 446,
    isEn,
    iconSize: 16,
  });

  const canvasDisp = _appFmtMoney(inv.payment?.amount_toman || 0);
  const unitIsRtl = /[\u0600-\u06FF]/.test(canvasDisp.unit || '');
  ctx.save();
  if (unitIsRtl) {
    ctx.font = `bold 15px ${canvasFont}`;
    const unitWidth = ctx.measureText(canvasDisp.unit).width;
    ctx.direction = 'rtl';
    ctx.textAlign = 'left';
    ctx.fillStyle = '#047857';
    ctx.fillText(canvasDisp.unit, innerLeftEdge, 446);

    ctx.direction = 'ltr';
    ctx.textAlign = 'left';
    ctx.fillStyle = '#059669';
    ctx.font = 'bold 26px sans-serif';
    ctx.fillText(canvasDisp.valueText, innerLeftEdge + unitWidth + 8, 448);
  } else {
    ctx.direction = 'ltr';
    ctx.textAlign = oppAlign;
    ctx.fillStyle = '#059669';
    ctx.font = 'bold 24px sans-serif';
    ctx.fillText(canvasDisp.fullText, buyerValEdge, 448);
  }
  ctx.restore();

  // 6. Status & Tracking Box (Paid -> "وضعیت: پرداخت موفقیت‌آمیز" without "و فعال")
  const rawPaySt = String(inv.payment?.status || '').toLowerCase();
  const isRefunded = rawPaySt.includes('مسترد') || rawPaySt.includes('refund');
  const isPending = rawPaySt.includes('انتظار') || rawPaySt.includes('pending');
  const isFailed = rawPaySt.includes('ناموفق') || rawPaySt.includes('لغو') || rawPaySt.includes('fail') || rawPaySt.includes('cancel') || rawPaySt.includes('reject');

  let stFill = '#ecfdf5';
  let stStroke = '#a7f3d0';
  let stColor = '#059669';
  let stIcon = 'check';
  let stText = _appTr('وضعیت: پرداخت موفقیت‌آمیز', 'Status: Payment Successful');
  if (isFailed) {
    stFill = '#fff1f2';
    stStroke = '#fecdd3';
    stColor = '#e11d48';
    stIcon = 'close';
    stText = _appTr('وضعیت: پرداخت ناموفق', 'Status: Payment Failed');
  } else if (isPending) {
    stFill = '#fffbeb';
    stStroke = '#fde68a';
    stColor = '#d97706';
    stIcon = 'clock';
    stText = _appTr('وضعیت: در انتظار تایید', 'Status: Pending Payment');
  } else if (isRefunded) {
    stFill = '#faf5ff';
    stStroke = '#e9d5ff';
    stColor = '#9333ea';
    stIcon = 'sync';
    stText = _appTr('وضعیت: مسترد شده', 'Status: Refunded');
  }

  _drawReceiptCardBox(ctx, 52, 520, 536, 74, 16, {
    fill: stFill,
    stroke: stStroke,
    lineWidth: 1.5,
  });
  _drawDirectionalLabelWithIcon(ctx, {
    label: stText,
    icon: stIcon,
    iconColor: stColor,
    textColor: stColor,
    font: `bold 15px ${canvasFont}`,
    edgeX: buyerLabelEdge,
    y: 562,
    isEn,
    iconSize: 18,
  });

  ctx.save();
  ctx.direction = 'ltr';
  ctx.textAlign = oppAlign;
  ctx.fillStyle = '#64748b';
  ctx.font = 'bold 12.5px sans-serif';
  const trxCode = inv.payment?.tracking_code || `TRX-${inv.order_id || 'SUCCESS'}`;
  ctx.fillText(trxCode, buyerValEdge, 562);
  ctx.restore();

  // 7. Clean Footer Divider & Seal
  ctx.save();
  ctx.strokeStyle = '#e2e8f0';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(52, 622);
  ctx.lineTo(588, 622);
  ctx.stroke();

  ctx.direction = 'ltr';
  ctx.textAlign = 'center';
  ctx.fillStyle = '#94a3b8';
  ctx.font = 'bold 12px sans-serif';
  ctx.fillText('REMNAWAVE SECURE CLOUD NETWORK • 2026', 320, 650);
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
    const nowDate = new Date();
    const invMock = {
      order_id: realOrderId || Date.now().toString().slice(-6),
      invoice_number: `REC-${realOrderId || Date.now().toString().slice(-6)}`,
      date_jalali: nowDate.toLocaleDateString('fa-IR'),
      date_gregorian: nowDate.toISOString().slice(0, 10),
      time_jalali: '',
      created_at_iso: nowDate.toISOString(),
      item: { title: name, traffic_text: traffic, duration_text: days },
      seller: {
        name: window.lastUserData?.store_name || _appTr('سرویس ابری رمنا', 'Remna Cloud Service'),
        logo_url: _resolveInvoiceLogoUrl(null),
      },
      payment: { amount_toman: Number(String(price).replace(/[^0-9]/g, '')), status: _appTr('پرداخت موفقیت‌آمیز', 'Payment Successful'), is_paid: true },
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

window.renderGiftServiceSelectModalList = renderGiftServiceSelectModalList;
window.openGiftServiceSelectModal = openGiftServiceSelectModal;
window.closeGiftServiceSelectModal = closeGiftServiceSelectModal;
})();
