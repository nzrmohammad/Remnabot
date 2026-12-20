/**
 * RemnaStore Pro - Lucky Wheel & 24h Cooldown
 */

let hasSpunFreeWheel = false;
let currentWheelRotation = 0;
let isSpinningWheel = false;
let wheelCooldownSeconds = 0;
let wheelCountdownInterval = null;

const prizeMap = {
  '1gb': 0,
  'blank_1': 1,
  'discount10': 2,
  '500mb': 3,
  '2gb': 4,
  'blank_2': 4,
  'blank': 1,
  'again': 5
};

function _wheelIsEn() {
  return typeof window !== 'undefined' && (Boolean(window.isAppEn?.()) || window.getAppLanguage?.() === 'en');
}
function _wheelTr(fa, en) {
  return (typeof window !== 'undefined' && typeof window.trText === 'function')
    ? window.trText(fa, en)
    : (_wheelIsEn() ? en : fa);
}

function getLocalizedWheelPrizes() {
  return [
    { id: '1gb', name: _wheelTr('1 GB ترافیک هدیه', '1 GB Gift Data'), icon: '🎁', isAgain: false, isZero: false },
    { id: 'blank_1', name: _wheelTr('پوچ (شانس بعدی فردا)', 'Empty (Try tomorrow)'), icon: '❌', isAgain: false, isZero: true },
    { id: 'discount10', name: _wheelTr('10% کد تخفیف ویژه (کد: OFF10)', '10% Special Discount (OFF10)'), icon: '🎟', isAgain: false, isZero: false },
    { id: '500mb', name: _wheelTr('500 MB ترافیک هدیه', '500 MB Gift Data'), icon: '⚡️', isAgain: false, isZero: false },
    { id: '2gb', name: _wheelTr('2 GB ترافیک هدیه (سوپر شانس)', '2 GB Gift Data (Super Luck)'), icon: '👑', isAgain: false, isZero: false },
    { id: 'again', name: _wheelTr('دوباره (شانس مجدد!)', 'Again (Free Re-Spin!)'), icon: '🔄', isAgain: true, isZero: false }
  ];
}

const localPrizes = getLocalizedWheelPrizes();

function showWheelResultModal({ icon = '🎉', title = _wheelTr('تبریک!', 'Congratulations!'), message = '', couponCode = null, isError = false, allowHtml = false, channelUrl = '' }) {
  const modal = document.getElementById('wheelResultModal');
  const iconEl = document.getElementById('wheelResultModalIcon');
  const iconBox = document.getElementById('wheelResultModalIconBox');
  const titleEl = document.getElementById('wheelResultModalTitle');
  const bodyEl = document.getElementById('wheelResultModalBody');
  const couponBox = document.getElementById('wheelResultModalCouponBox');
  const couponCodeEl = document.getElementById('wheelResultModalCouponCode');

  if (!modal) {
    if (window.showToast) window.showToast(message);
    return;
  }

  if (iconEl) {
    if (typeof window.uiEmojiIcon === 'function') {
      iconEl.innerHTML = window.uiEmojiIcon(icon, 'w-8 h-8');
    } else {
      iconEl.innerText = icon;
    }
  }
  if (titleEl) {
    titleEl.removeAttribute('data-i18n');
    titleEl.innerText = title;
  }
  if (bodyEl) {
    const safeUrl = channelUrl && typeof window.safeHttpUrl === 'function' ? window.safeHttpUrl(channelUrl) : '';
    if (safeUrl) {
      bodyEl.textContent = '';
      const msgNode = document.createTextNode(String(message || ''));
      const btnWrap = document.createElement('div');
      btnWrap.className = 'mt-3';
      const anchor = document.createElement('a');
      anchor.href = safeUrl;
      anchor.target = '_blank';
      anchor.rel = 'noopener noreferrer';
      anchor.className = 'btn btn-primary inline-flex items-center gap-1.5 px-4 py-2 rounded-xl font-bold text-xs shadow transition active:scale-95';
      const icSpan = document.createElement('span');
      icSpan.className = 'inline-flex items-center justify-center shrink-0';
      icSpan.innerHTML = '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>';
      const lblSpan = document.createElement('span');
      lblSpan.textContent = _wheelTr('عضویت در کانال رسمی', 'Join Official Channel');
      anchor.appendChild(icSpan);
      anchor.appendChild(lblSpan);
      btnWrap.appendChild(anchor);
      bodyEl.appendChild(msgNode);
      bodyEl.appendChild(btnWrap);
    } else if (allowHtml) {
      bodyEl.innerHTML = message;
    } else {
      bodyEl.textContent = String(message || '');
    }
  }

  if (iconBox) {
    if (isError) {
      iconBox.className = 'w-16 h-16 rounded-xl mx-auto flex items-center justify-center text-3xl shadow-lg border border-rose-500/30 bg-rose-500/10 mt-1';
    } else if (couponCode) {
      iconBox.className = 'w-16 h-16 rounded-xl mx-auto flex items-center justify-center text-3xl shadow-lg border border-amber-500/40 bg-amber-500/15 mt-1';
    } else {
      iconBox.className = 'w-16 h-16 rounded-xl mx-auto flex items-center justify-center text-3xl shadow-lg border border-emerald-500/30 bg-emerald-500/10 mt-1';
    }
  }

  if (couponBox && couponCodeEl) {
    if (couponCode) {
      couponCodeEl.innerText = couponCode;
      couponBox.classList.remove('hidden');

      const scratchCanvas = document.getElementById('wheelScratchCanvas');
      if (scratchCanvas) {
        scratchCanvas.style.display = '';
        scratchCanvas.style.opacity = '1';
        if (typeof window.initScratchCard === 'function') {
          setTimeout(() => {
            window.initScratchCard({
              canvas: scratchCanvas,
              coverText: _wheelTr('✨ برای مشاهده کد تخفیف بتراشید ✨', '✨ Scratch to Reveal Coupon ✨'),
              threshold: 0.38,
            });
          }, 80);
        }
      }

      const copyBtn = document.getElementById('copyWheelCouponBtn');
      if (copyBtn) {
        copyBtn.onclick = () => {
          const copyMsg = _wheelTr(`کد تخفیف کپی شد:\n${couponCode}`, `Coupon code copied:\n${couponCode}`);
          if (typeof copyToClipboard === 'function') {
            copyToClipboard(couponCode, copyMsg);
          } else if (window.copyToClipboard) {
            window.copyToClipboard(couponCode, copyMsg);
          }
        };
      }
    } else {
      couponBox.classList.add('hidden');
    }
  }

  modal.classList.remove('hidden');
  const hapticFn = window.api?.haptic || window.hapticFeedback || (typeof hapticFeedback === 'function' ? hapticFeedback : null);
  if (hapticFn) hapticFn(isError ? 'error' : 'success');
  if (!isError) launchCelebrationConfetti();
}

function launchCelebrationConfetti() {
  const modal = document.getElementById('wheelResultModal');
  if (!modal) return;
  if (typeof window.launchCelebrationConfetti === 'function') {
    window.launchCelebrationConfetti(modal);
    return;
  }
  const canvas = document.createElement('canvas');
  canvas.className = 'absolute inset-0 pointer-events-none z-50 w-full h-full';
  modal.appendChild(canvas);
  const ctx = canvas.getContext('2d');
  canvas.width = modal.clientWidth || 320;
  canvas.height = modal.clientHeight || 400;

  const particles = Array.from({ length: 45 }, () => ({
    x: canvas.width / 2,
    y: canvas.height * 0.35,
    vx: (Math.random() - 0.5) * 8.5,
    vy: (Math.random() - 0.75) * 9.5,
    size: Math.random() * 5 + 3,
    color: ['#f59e0b', '#3b82f6', '#10b981', '#ec4899', '#8b5cf6', '#06b6d4', '#fbbf24'][Math.floor(Math.random() * 7)],
    alpha: 1,
    rot: Math.random() * 360,
  }));

  let frame = 0;
  function step() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    particles.forEach(p => {
      p.x += p.vx;
      p.y += p.vy;
      p.vy += 0.24;
      p.alpha -= 0.016;
      p.rot += 6;
      if (p.alpha > 0) {
        ctx.save();
        ctx.globalAlpha = Math.max(0, p.alpha);
        ctx.fillStyle = p.color;
        ctx.translate(p.x, p.y);
        ctx.rotate((p.rot * Math.PI) / 180);
        ctx.fillRect(-p.size / 2, -p.size / 2, p.size, p.size * 1.4);
        ctx.restore();
      }
    });
    frame++;
    if (frame < 65) {
      requestAnimationFrame(step);
    } else {
      canvas.remove();
    }
  }
  requestAnimationFrame(step);
}

function closeWheelResultModal() {
  const modal = document.getElementById('wheelResultModal');
  if (modal) modal.classList.add('hidden');
  const scratchCanvas = document.getElementById('wheelScratchCanvas');
  if (scratchCanvas) {
    scratchCanvas.style.display = 'none';
  }
}
window.closeWheelResultModal = closeWheelResultModal;
window.showWheelResultModal = showWheelResultModal;

let currentWheelStreak = 0;
let currentWheelMultiplier = 1.0;
let currentWheelTickets = 0;
let wheelTargetEndTime = 0;

function checkAndUpdateWheelCooldown() {
  if (wheelTargetEndTime > 0) {
    const remaining = Math.max(0, Math.round((wheelTargetEndTime - Date.now()) / 1000));
    wheelCooldownSeconds = remaining;
    if (remaining <= 0) {
      wheelTargetEndTime = 0;
      wheelCooldownSeconds = 0;
      if (wheelCountdownInterval) clearInterval(wheelCountdownInterval);
      const timerBox = document.getElementById('wheelTimerContainer');
      if (timerBox) timerBox.classList.add('hidden');
      if (window.lastUserData?.wheel_status) {
        window.lastUserData.wheel_status.next_spin_seconds = 0;
        window.lastUserData.wheel_status.can_spin = true;
      }
      updateWheelUIState(true, true, 0, currentWheelStreak, currentWheelMultiplier, currentWheelTickets);
      return 0;
    }
    return remaining;
  }
  return wheelCooldownSeconds;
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
  const rem = typeof nextSeconds === 'number' ? nextSeconds : wheelCooldownSeconds;
  if (tickets > 0 && rem > 0) {
    badge.className = 'text-[9.5px] sm:text-[10px] font-sans font-bold px-1 sm:px-1.5 py-0.5 rounded-lg border border-cyan-500/30 bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 leading-tight whitespace-nowrap shrink-0 inline-flex items-center justify-center';
    badge.innerText = _wheelTr(`${tickets} تیکت`, `${tickets} ${tickets === 1 ? 'ticket' : 'tickets'}`);
  } else if (rem > 0) {
    badge.className = 'text-[9.5px] sm:text-[10px] font-sans font-bold px-1 sm:px-1.5 py-0.5 rounded-lg border border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400 leading-tight whitespace-nowrap shrink-0 inline-flex items-center justify-center';
    badge.innerText = formatCountdown(rem);
  } else {
    badge.className = 'w-2.5 h-2.5 rounded-full bg-emerald-500 relative inline-flex items-center justify-center';
    badge.innerHTML = '<span class="absolute inset-0 rounded-full bg-emerald-400 animate-ping opacity-75"></span>';
  }
}

function startWheelCountdown(sec) {
  const s = Math.max(0, Math.round(sec));
  wheelCooldownSeconds = s;
  wheelTargetEndTime = s > 0 ? (Date.now() + s * 1000) : 0;
  const timerBox = document.getElementById('wheelTimerContainer');
  const timerText = document.getElementById('wheelCountdownText');

  if (s <= 0) {
    if (wheelCountdownInterval) clearInterval(wheelCountdownInterval);
    if (timerBox) timerBox.classList.add('hidden');
    updateDashboardWheelBadge(true, 0, currentWheelTickets, true);
    return;
  }

  if (timerBox) timerBox.classList.remove('hidden');
  if (timerText) timerText.innerText = formatCountdown(wheelCooldownSeconds);
  updateDashboardWheelBadge(false, wheelCooldownSeconds, currentWheelTickets, true);

  if (wheelCountdownInterval) clearInterval(wheelCountdownInterval);
  wheelCountdownInterval = setInterval(() => {
    const rem = checkAndUpdateWheelCooldown();
    if (rem > 0 && timerText) {
      timerText.innerText = formatCountdown(rem);
    }
    const badge = document.getElementById('luckyWheelBadge');
    if (badge) {
      if (currentWheelTickets > 0 && rem > 0) {
        badge.className = 'text-[9.5px] sm:text-[10px] font-sans font-bold px-1 sm:px-1.5 py-0.5 rounded-lg border border-cyan-500/30 bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 leading-tight whitespace-nowrap shrink-0 inline-flex items-center justify-center';
        badge.innerText = _wheelTr(`${currentWheelTickets} تیکت`, `${currentWheelTickets} ${currentWheelTickets === 1 ? 'ticket' : 'tickets'}`);
      } else if (rem > 0) {
        badge.className = 'text-[9.5px] sm:text-[10px] font-sans font-bold px-1 sm:px-1.5 py-0.5 rounded-lg border border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400 leading-tight whitespace-nowrap shrink-0 inline-flex items-center justify-center';
        badge.innerText = formatCountdown(rem);
      } else {
        badge.className = 'w-2.5 h-2.5 rounded-full bg-emerald-500 relative inline-flex items-center justify-center';
        badge.innerHTML = '<span class="absolute inset-0 rounded-full bg-emerald-400 animate-ping opacity-75"></span>';
      }
    }
  }, 1000);
}

function updateWheelUIState(canSpin, hasActiveSub, nextSeconds, streak, multiplier, tickets) {
  if (streak !== undefined && streak !== null) currentWheelStreak = Number(streak) || 0;
  if (multiplier !== undefined && multiplier !== null) currentWheelMultiplier = Number(multiplier) || 1.0;
  if (tickets !== undefined && tickets !== null) currentWheelTickets = Number(tickets) || 0;

  const spinBtn = document.getElementById('spinWheelBtn');
  const timerBox = document.getElementById('wheelTimerContainer');
  const warningBox = document.getElementById('wheelSubWarning');
  const wheelSubEl = document.querySelector('.lucky-wheel-sub');
  const streakTextEl = document.getElementById('wheelStreakText');
  const streakBadgeEl = document.getElementById('wheelStreakBadge');
  const ticketsTextEl = document.getElementById('wheelTicketsText');
  const ticketsBadgeEl = document.getElementById('wheelTicketsBadge');

  const fNum = (n) => (typeof toEnglishDigits === 'function' ? toEnglishDigits(n) : String(n ?? ''));

  if (streakTextEl) {
    streakTextEl.textContent = _wheelIsEn()
      ? `Streak: ${currentWheelStreak}d`
      : `پیاپی: ${currentWheelStreak} روز`;
  }
  if (streakBadgeEl) {
    streakBadgeEl.className = currentWheelStreak >= 3 ? 'badge-streak streak-boost' : 'badge-streak';
  }

  if (ticketsTextEl) {
    ticketsTextEl.textContent = _wheelTr(`${currentWheelTickets} تیکت`, `${currentWheelTickets} ticket${currentWheelTickets === 1 ? '' : 's'}`);
  }
  if (ticketsBadgeEl) {
    ticketsBadgeEl.className = currentWheelTickets > 0 ? 'badge-ticket has-tickets' : 'badge-ticket';
  }

  const hasTicket = currentWheelTickets > 0;
  const isCooldown = nextSeconds > 0;

  if (wheelSubEl) {
    wheelSubEl.textContent = '';
    wheelSubEl.classList.add('hidden');
  }

  if (!spinBtn) return;
  const resultBox = document.getElementById('wheelResultBox');

  if (!hasActiveSub) {
    spinBtn.disabled = true;
    const lockIc = '<svg class="w-3.5 h-3.5 mx-auto mb-0.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>';
    spinBtn.innerHTML = `<span class="text-[9.5px] font-extrabold leading-[1.15] flex flex-col items-center justify-center text-center">${lockIc}<span>${_wheelTr('نیاز به<br/>اشتراک', 'Sub<br/>Required')}</span></span>`;
    if (warningBox) warningBox.classList.remove('hidden');
    if (timerBox) timerBox.classList.add('hidden');
    if (resultBox) resultBox.classList.add('hidden');
    updateDashboardWheelBadge(false, 0, currentWheelTickets, false);
    return;
  }
  if (warningBox) warningBox.classList.add('hidden');

  if (isCooldown) {
    startWheelCountdown(nextSeconds);
    if (hasTicket) {
      spinBtn.disabled = false;
      const tickIc = '<svg class="w-3 h-3 inline-block shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2m0 4v2m0 4v2"/></svg>';
      spinBtn.innerHTML = `<span class="text-[11px] font-extrabold tracking-tight leading-tight">${_wheelTr('بچرخون!', 'Spin!')}<br/><span class="text-[8.5px] opacity-90 inline-flex items-center gap-0.5">(1 ${tickIc})</span></span>`;
      if (timerBox) timerBox.classList.remove('hidden');
      if (resultBox) resultBox.classList.add('hidden');
    } else {
      spinBtn.disabled = true;
      const clockSm = '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>';
      spinBtn.innerHTML = `<span class="text-[10px] font-extrabold leading-tight flex flex-col items-center justify-center gap-0.5 text-center">${clockSm}<span class="whitespace-nowrap">${_wheelTr('24 ساعت', '24h')}</span></span>`;
      if (timerBox) timerBox.classList.remove('hidden');
      if (resultBox) resultBox.classList.add('hidden');
    }
  } else {
    if (wheelCountdownInterval) clearInterval(wheelCountdownInterval);
    if (timerBox) timerBox.classList.add('hidden');
    if (resultBox) resultBox.classList.remove('hidden');
    spinBtn.disabled = false;
    spinBtn.innerHTML = `<span class="text-[11px] font-extrabold tracking-tight">${_wheelTr('بچرخون!', 'Spin!')}</span>`;
    updateDashboardWheelBadge(true, 0, currentWheelTickets, true);
  }
}

function _syncWheelStateFromCache() {
  const ws = window.lastUserData?.wheel_status;
  if (!ws) {
    const spinBtn = document.getElementById('spinWheelBtn');
    if (spinBtn && !isSpinningWheel) spinBtnState(spinBtn, true, '...');
    return false;
  }
  let effectiveCooldown = 0;
  if (wheelTargetEndTime > 0) {
    effectiveCooldown = checkAndUpdateWheelCooldown();
  } else {
    const rawSec = Number(ws.next_spin_seconds || 0);
    const elapsedSec = ws._syncedAt ? Math.max(0, Math.round((Date.now() - ws._syncedAt) / 1000)) : 0;
    effectiveCooldown = Math.max(0, rawSec - elapsedSec);
  }
  const tickets = Number(ws.spin_tickets || 0);
  updateWheelUIState(
    effectiveCooldown <= 0 || tickets > 0,
    ws.has_active_sub,
    effectiveCooldown,
    ws.streak || 0,
    ws.streak_multiplier || 1.0,
    tickets
  );
  return true;
}

async function openLuckyWheel() {
  if (typeof window.ensureHtmlPartial === 'function') {
    await window.ensureHtmlPartial('app', 'wheel_modals');
  }
  setupLuckyWheel();
  window.api?.haptic?.('selection');
  if (!_syncWheelStateFromCache()) {
    window.syncUserDataWithApi?.(window.currentAccountId);
  }
  if (typeof window.openModal === 'function') {
    window.openModal('luckyWheelModal');
  } else {
    const m = document.getElementById('luckyWheelModal');
    if (m) m.classList.remove('hidden');
  }
  window.syncTelegramBackButton?.();
}

function setupLuckyWheel() {
  const luckyWheelModal = document.getElementById('luckyWheelModal');
  if (!luckyWheelModal) return;
  _syncWheelStateFromCache();
  if (luckyWheelModal.dataset.wheelBound === '1') return;
  luckyWheelModal.dataset.wheelBound = '1';
  window._luckyWheelSetupDone = true;
  const spinWheelBtn = document.getElementById('spinWheelBtn');
  const wheelContainer = document.getElementById('wheelContainer');
  const wheelResultText = document.getElementById('wheelResultText');

  bindModal('luckyWheelModal', 'closeLuckyWheelBtn');

  if (!window._wheelFocusListenersBound) {
    window._wheelFocusListenersBound = true;
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) checkAndUpdateWheelCooldown();
    });
    window.addEventListener('focus', () => {
      checkAndUpdateWheelCooldown();
    });
  }

  spinWheelBtn?.addEventListener('click', async () => {
    if (isSpinningWheel) return;
    const ws = window.lastUserData?.wheel_status;
    if (ws && !ws.has_active_sub) {
      showWheelResultModal({
        icon: 'lock_shield',
        title: _wheelTr('نیاز به اشتراک فعال', 'Active Subscription Required'),
        message: _wheelTr('برای استفاده از گردونه شانس، داشتن حداقل یک اشتراک فعال در پنل الزامی است.', 'You need at least one active subscription in the panel to spin the Lucky Wheel.'),
        isError: true,
      });
      return;
    }

    const remainingSec = checkAndUpdateWheelCooldown();
    const isCooldownNow = remainingSec > 0;
    const hasTickets = currentWheelTickets > 0;
    if (isCooldownNow && !hasTickets) {
      showWheelResultModal({
        icon: 'clock',
        title: _wheelTr('مهلت 24 ساعته', '24-Hour Cooldown'),
        message: _wheelIsEn()
          ? `The Lucky Wheel resets every 24 hours.<br/><span class="t-warn font-sans font-bold text-sm block mt-2" dir="ltr">${formatCountdown(remainingSec)}</span><span class="text-[11px] text-slate-400 block mt-0.5">Remaining until your daily free spin (invite friends to earn unlimited spin tickets!).</span>`
          : `گردونه شانس هر 24 ساعت یک‌بار فعال می‌شود.<br/><span class="t-warn font-sans font-bold text-sm block mt-2" dir="ltr">${formatCountdown(remainingSec)}</span><span class="text-[11px] text-slate-400 block mt-0.5">زمان باقیمانده تا شانس رایگان روزانه شما (با معرفی دوستان تیکت شانس بدون محدودیت دریافت کنید!)</span>`,
        isError: true,
      });
      return;
    }

    const useTicket = isCooldownNow && hasTickets;

    isSpinningWheel = true;
    spinBtnState(spinWheelBtn, true, '...');

    let chosenPrize = null;
    let targetIndex = 0;
    let spinResult = null;

    try {
      const res = await window.api.spinWheel(useTicket ? { use_ticket: true } : {});
      spinResult = res;
      if (res && res.ok && res.prize) {
        chosenPrize = res.prize;
        targetIndex = prizeMap[chosenPrize.id] ?? 0;
        if (res.streak !== undefined) currentWheelStreak = res.streak;
        if (res.streak_multiplier !== undefined) currentWheelMultiplier = res.streak_multiplier;
        if (res.spin_tickets !== undefined) currentWheelTickets = res.spin_tickets;
        if (window.lastUserData?.wheel_status) {
          window.lastUserData.wheel_status.streak = currentWheelStreak;
          window.lastUserData.wheel_status.streak_multiplier = currentWheelMultiplier;
          window.lastUserData.wheel_status.spin_tickets = currentWheelTickets;
        }
      } else if (res && !res.ok && res.error) {
        if (res.code === 'channel_required' && res.channel_url) {
          showWheelResultModal({
            icon: '📢',
            title: _wheelTr('عضویت در کانال الزامی است', 'Channel Membership Required'),
            message: String(res.error || ''),
            channelUrl: res.channel_url,
            isError: true,
          });
        } else {
          showWheelResultModal({
            icon: '⚠️',
            title: _wheelTr('خطا در گردونه', 'Wheel Error'),
            message: String(res.error || ''),
            isError: true,
          });
        }
        isSpinningWheel = false;
        if (res.next_spin_seconds) {
          updateWheelUIState(currentWheelTickets > 0, true, res.next_spin_seconds, currentWheelStreak, currentWheelMultiplier, currentWheelTickets);
        } else {
          spinBtnState(spinWheelBtn, false, _wheelTr('بچرخون!', 'Spin!'));
        }
        return;
      }
    } catch (err) {
      console.debug('Wheel spin API error', err);
    }

    if (!chosenPrize) {
      isSpinningWheel = false;
      spinBtnState(spinWheelBtn, false, _wheelTr('بچرخون!', 'Spin!'));
      showWheelResultModal({
        icon: '⚠️',
        title: _wheelTr('خطا در برقراری ارتباط', 'Connection Error'),
        message: _wheelTr('امکان دریافت پاسخ از سرور وجود ندارد. لطفاً اتصال اینترنت خود را بررسی نمایید.', 'Unable to reach the server. Please check your internet connection.'),
        isError: true,
      });
      return;
    }

    const targetDegree = (360 - (targetIndex * 60)) % 360;
    const prevMod = currentWheelRotation % 360;
    const diff = (targetDegree - prevMod + 360) % 360;
    const fullTurns = 5 * 360;
    currentWheelRotation += fullTurns + diff;

    if (wheelContainer) {
      wheelContainer.style.transform = `rotate(${currentWheelRotation}deg)`;
    }

    // Realistic decelerating tactile haptic clicks while wheel spins
    const hapticClick = window.api?.haptic || window.hapticFeedback || (typeof hapticFeedback === 'function' ? hapticFeedback : null);
    if (hapticClick) {
      [120, 260, 440, 680, 1000, 1420, 1950, 2580, 3250].forEach(delay => {
        setTimeout(() => {
          if (isSpinningWheel) hapticClick('selection');
        }, delay);
      });
    }

    setTimeout(() => {
      isSpinningWheel = false;
      const hapticFn = window.api?.haptic || window.hapticFeedback || (typeof hapticFeedback === 'function' ? hapticFeedback : null);
      if (hapticFn) hapticFn('success');

      const isAgain = chosenPrize.id === 'again';
      const isBlank = chosenPrize.id === 'blank' || chosenPrize.id === 'blank_1' || chosenPrize.id === 'blank_2' || chosenPrize.type === 'blank';
      const usedTicket = spinResult?.used_ticket;
      const fNum = (n) => {
        const s = typeof toEnglishDigits === 'function' ? toEnglishDigits(n) : String(n ?? '');
        return typeof escapeHtml === 'function' ? escapeHtml(s) : s;
      };

      const isEn = _wheelIsEn();
      let streakNote = '';
      if (currentWheelStreak > 1) {
        streakNote = isEn
          ? `<div class="wheel-streak-note mt-2.5 text-[11px] text-amber-500 dark:text-amber-300 font-semibold bg-amber-500/10 px-3 py-1.5 rounded-xl border border-amber-500/30 inline-flex items-center gap-1.5">${uiIcon('flame', 'w-3.5 h-3.5 shrink-0')}<span>Daily streak: <b>${fNum(currentWheelStreak)} days</b> in a row (bonus prize luck active)</span></div>`
          : `<div class="wheel-streak-note mt-2.5 text-[11px] text-amber-500 dark:text-amber-300 font-semibold bg-amber-500/10 px-3 py-1.5 rounded-xl border border-amber-500/30 inline-flex items-center gap-1.5">${uiIcon('flame', 'w-3.5 h-3.5 shrink-0')}<span>تداوم حضور شما: <b>${fNum(currentWheelStreak)} روز</b> پی‌درپی (شانس جوایز ویژه فعال است)</span></div>`;
      }
      let ticketNote = '';
      if (usedTicket) {
        ticketNote = isEn
          ? `<div class="mt-1 text-[11px] text-purple-600 dark:text-purple-300 font-medium inline-flex items-center gap-1.5">${uiIcon('ticket', 'w-3.5 h-3.5 shrink-0')}<span>1 ticket used (remaining: <b>${fNum(currentWheelTickets)}</b>)</span></div>`
          : `<div class="mt-1 text-[11px] text-purple-600 dark:text-purple-300 font-medium inline-flex items-center gap-1.5">${uiIcon('ticket', 'w-3.5 h-3.5 shrink-0')}<span>1 تیکت مصرف شد (باقیمانده: <b>${fNum(currentWheelTickets)}</b>)</span></div>`;
      }

      if (isAgain) {
        if (!usedTicket || wheelCooldownSeconds <= 0) {
          wheelCooldownSeconds = 0;
          wheelTargetEndTime = 0;
          if (wheelCountdownInterval) clearInterval(wheelCountdownInterval);
          const timerBox = document.getElementById('wheelTimerContainer');
          if (timerBox) timerBox.classList.add('hidden');
          if (window.lastUserData?.wheel_status) {
            window.lastUserData.wheel_status.next_spin_seconds = 0;
            window.lastUserData.wheel_status.can_spin = true;
            window.lastUserData.wheel_status.is_cooldown = false;
          }
          updateWheelUIState(true, true, 0, currentWheelStreak, currentWheelMultiplier, currentWheelTickets);
          spinBtnState(spinWheelBtn, false, _wheelTr('بچرخون!', 'Spin!'));
        } else {
          updateWheelUIState(currentWheelTickets > 0, true, wheelCooldownSeconds, currentWheelStreak, currentWheelMultiplier, currentWheelTickets);
        }
        if (wheelResultText) {
          wheelResultText.innerHTML = isEn
            ? `<span class="inline-flex items-center gap-1.5">${uiIcon('recycle', 'w-4 h-4 shrink-0 text-cyan-400')}<span><b>Free Re-Spin!</b> The wheel is recharged for you — spin right now!</span></span>`
            : `<span class="inline-flex items-center gap-1.5">${uiIcon('recycle', 'w-4 h-4 shrink-0 text-cyan-400')}<span><b>شانس مجدد!</b> گردونه دوباره برای شما شارژ شد، همین الان بچرخون!</span></span>`;
        }
        showWheelResultModal({
          icon: '🔄',
          title: _wheelTr('شانس مجدد برنده شدید!', 'You Won a Re-Spin!'),
          message: _wheelTr(
            `گردونه مجدداً برای شما شارژ شد! همین حالا دکمه وسط را لمس کنید و یک‌بار دیگر شانس خود را امتحان فرمایید.${ticketNote}`,
            `The wheel has been recharged for you! Tap the center button now to try your luck again.${ticketNote}`
          ),
          allowHtml: true,
        });
      } else {
        const nextSec = usedTicket ? wheelCooldownSeconds : 86400;
        updateWheelUIState(currentWheelTickets > 0, true, nextSec, currentWheelStreak, currentWheelMultiplier, currentWheelTickets);

        if (isBlank) {
          if (wheelResultText) {
            wheelResultText.innerHTML = isEn
              ? `<span class="inline-flex items-center gap-1.5">${uiIcon('cross', 'w-4 h-4 shrink-0 text-rose-500')}<span><b>No prize this time!</b> ${usedTicket ? 'You can try again with another ticket.' : 'Your next free spin unlocks in 24 hours.'}</span></span>`
              : `<span class="inline-flex items-center gap-1.5">${uiIcon('cross', 'w-4 h-4 shrink-0 text-rose-500')}<span><b>متاسفانه پوچ شد!</b> ${usedTicket ? 'می‌توانید با تیکت مجدد شانس خود را امتحان کنید.' : 'شانس بعدی شما 24 ساعت دیگر فعال می‌شود.'}</span></span>`;
          }
          showWheelResultModal({
            icon: '❌',
            title: _wheelTr('متاسفانه این بار پوچ شد!', 'Better Luck Next Time!'),
            message: isEn
              ? `No prize won on this spin.<br/><span class="text-slate-400 block mt-1">${usedTicket ? 'Your spin ticket was used, while your daily free cooldown remains unchanged.' : 'Your next free spin will unlock in exactly <b>24 hours</b>. Come back tomorrow!'}</span>${streakNote}${ticketNote}`
              : `در این چرخش جایزه‌ای به شما تعلق نگرفت.<br/><span class="text-slate-400 block mt-1">${usedTicket ? 'تیکت مصرف شد، اما مهلت روزانه شما محفوظ است.' : 'شانس بعدی شما دقیقاً <b>24 ساعت دیگر</b> فعال خواهد شد. فردا حتماً دوباره سر بزنید!'}</span>${streakNote}${ticketNote}`,
            isError: true,
            allowHtml: true,
          });
        } else if (chosenPrize.code || chosenPrize.type === 'coupon') {
          const couponCode = chosenPrize.code || 'OFF10';
          const prizeDisplayName = getLocalizedWheelPrizes().find(p => p.id === chosenPrize.id)?.name || chosenPrize.name || chosenPrize.text;
          if (chosenPrize.code) {
            try {
              const currentUserId = window.Telegram?.WebApp?.initDataUnsafe?.user?.id || window.lastUserData?.user?.id;
              const storageKey = currentUserId ? `user_won_coupons_${currentUserId}` : 'user_won_coupons';
              const localCoupons = JSON.parse(localStorage.getItem(storageKey) || '[]');
              localCoupons.unshift({
                code: chosenPrize.code,
                discount_percent: chosenPrize.percent || 10,
                expires_at: new Date(Date.now() + 7 * 86400000).toISOString(),
              });
              localStorage.setItem(storageKey, JSON.stringify(localCoupons.slice(0, 10)));
            } catch(e) {}
          }
          if (wheelResultText) {
            wheelResultText.innerHTML = isEn
              ? `<span class="inline-flex items-center gap-1.5">${uiIcon('trophy', 'w-4 h-4 shrink-0')}<span><b>Congratulations!</b> You won <b class="t-warn font-bold">${escapeHtml(prizeDisplayName)}</b>!</span></span><br/><span class="font-sans t-accent font-bold block mt-1 select-all" dir="ltr">Code: ${escapeHtml(couponCode)}</span><span class="text-[11px] text-amber-500/90 font-medium inline-flex items-center gap-1 mt-0.5">${uiIcon('clock', 'w-3 h-3 shrink-0')}<span>Valid for 7 days in the Shop tab</span></span>`
              : `<span class="inline-flex items-center gap-1.5">${uiIcon('trophy', 'w-4 h-4 shrink-0')}<span><b>تبریک!</b> شما برنده <b class="t-warn font-bold">${escapeHtml(chosenPrize.name || chosenPrize.text)}</b> شدید!</span></span><br/><span class="font-sans t-accent font-bold block mt-1 select-all" dir="ltr">کد: ${escapeHtml(couponCode)}</span><span class="text-[11px] text-amber-500/90 font-medium inline-flex items-center gap-1 mt-0.5">${uiIcon('clock', 'w-3 h-3 shrink-0')}<span>مهلت استفاده: 7 روز در تب فروشگاه</span></span>`;
          }
          window.triggerCelebrationBurst?.(document.getElementById('wheelResultModal'));
          showWheelResultModal({
            icon: '🎟',
            title: _wheelTr('تبریک! برنده کد تخفیف شدید', 'Congrats! You Won a Coupon'),
            message: isEn
              ? `An exclusive <span dir="ltr" class="font-sans font-bold">10%</span> discount code is now unlocked. Apply it on your next purchase in the Shop tab.${streakNote}${ticketNote}`
              : `کد تخفیف اختصاصی <span dir="ltr" class="font-sans font-bold">10%</span> برای شما فعال شد. می‌توانید در خرید بعدی از تب فروشگاه آن را اعمال کنید.${streakNote}${ticketNote}`,
            couponCode: couponCode,
            allowHtml: true,
          });
        } else {
          const rawPrize = chosenPrize.id === '500mb' ? '500 MB' : (chosenPrize.value || 1);
          const parsed = typeof fmtTrafficValue === 'function' ? fmtTrafficValue(rawPrize) : { num: 1, unit: 'GB' };
          const valNum = fNum(parsed.num);
          const unit = typeof escapeHtml === 'function' ? escapeHtml(parsed.unit) : parsed.unit;
          if (wheelResultText) {
            wheelResultText.innerHTML = isEn
              ? `<span class="inline-flex items-center gap-1.5">${uiIcon('sparkles', 'w-4 h-4 shrink-0')}<span><b>Amazing Win!</b> You won <b class="t-success font-bold" dir="ltr"><span class="font-sans">${valNum}</span> ${unit}</b> free data!</span></span>`
              : `<span class="inline-flex items-center gap-1.5">${uiIcon('sparkles', 'w-4 h-4 shrink-0')}<span><b>تبریک فوق‌العاده!</b> شما برنده <b class="t-success font-bold" dir="ltr"><span class="font-sans">${valNum}</span> ${unit}</b> ترافیک رایگان شدید!</span></span>`;
          }
          window.triggerCelebrationBurst?.(document.getElementById('wheelResultModal'));
          showWheelResultModal({
            icon: '🎁',
            title: _wheelTr('تبریک فوق‌العاده!', 'Amazing Win!'),
            message: isEn
              ? `You won free traffic:<br/><div class="my-2 inline-flex items-baseline gap-1" dir="ltr"><b class="text-2xl font-black font-sans t-success">${valNum}</b><span class="text-sm font-bold text-slate-600 dark:text-slate-300 font-sans">${unit}</span></div><br/><span class="text-slate-400 text-[11px]">This gift has been automatically added to your active subscription.</span>${streakNote}${ticketNote}`
              : `شما برنده ترافیک رایگان شدید:<br/><div class="my-2 inline-flex items-baseline gap-1" dir="ltr"><b class="text-2xl font-black font-sans t-success">${valNum}</b><span class="text-sm font-bold text-slate-600 dark:text-slate-300 font-sans">${unit}</span></div><br/><span class="text-slate-400 text-[11px]">این هدیه به صورت خودکار به اشتراک فعال شما اضافه شد.</span>${streakNote}${ticketNote}`,
            allowHtml: true,
          });
        }
        if (typeof syncUserDataWithApi === 'function') syncUserDataWithApi(window.currentAccountId);
      }
    }, 3650);
  });
}

function spinBtnState(btn, disabled, text) {
  if (!btn) return;
  btn.disabled = disabled;
  btn.innerHTML = `<span class="text-[11px] font-extrabold tracking-tight">${text}</span>`;
}

window.updateWheelUIState = updateWheelUIState;
window.setupLuckyWheel = setupLuckyWheel;
window.openLuckyWheel = openLuckyWheel;
if (typeof window.registerPartialOnLoad === 'function') {
  window.registerPartialOnLoad('app/wheel_modals', setupLuckyWheel);
}
