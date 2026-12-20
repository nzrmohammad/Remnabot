/**
 * RemnaStore Pro - Engagement Features Engine
 * Covers:
 * 1. Smart Renewal Advisor -> Custom Plan Slider Sync
 * 2. Loyalty-Tiered Card & Story Themes
 * 3. Weekly Interactive Quests (Spin Tickets & Badges ONLY)
 * 4. Group Gift / Red Packet (Create, Share, History, Refund, Claim)
 * 5. Leaderboard Champion Badge
 * 6. Direct P2P Wallet Transfer
 */
(function (global) {
  'use strict';

  const THEME_STORAGE_KEY = 'remna_card_theme';

  const DEFAULT_THEMES = [
    {
      id: 'ocean',
      name: 'اقیانوس نئون',
      nameEn: 'Neon Ocean',
      min_tier: 'bronze',
      min_tier_label: 'برنزی',
      min_tier_label_en: 'Bronze',
      unlocked: true,
      selected: true,
      accent: '#38bdf8',
      secondary: '#6366f1',
      bg_from: '#0b0f19',
      bg_mid: '#131b2e',
      bg_to: '#1e1b4b',
      border_rgba: 'rgba(99, 102, 241, 0.45)',
    },
  ];

  function _esc(val) {
    if (typeof escapeHtml === 'function') return escapeHtml(String(val ?? ''));
    return String(val ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function _isEn() {
    return typeof getAppLanguage === 'function' && getAppLanguage() === 'en';
  }

  function _fmtNum(n) {
    const val = Number(n || 0);
    return Number.isFinite(val) ? val.toLocaleString('en-US') : '0';
  }

  function _haptic(type = 'selection') {
    const fn = window.api?.haptic || window.hapticFeedback || global.hapticFeedback;
    if (typeof fn === 'function') fn(type);
  }

  // ------------------------------------------------------------------
  // 1. Smart Renewal Advisor
  // ------------------------------------------------------------------
  async function applySmartRenewalAdvisor(recGb, recDays) {
    _haptic('selection');
    if (typeof window.switchTab === 'function') {
      await window.switchTab('tab-shop');
    }
    if (typeof window.ensureFeatureScript === 'function') {
      await window.ensureFeatureScript('shop');
    }
    if (typeof window.switchShopCategory === 'function') {
      window.switchShopCategory('custom');
    }
    if (typeof window.initCustomPlanBuilder === 'function') {
      window.initCustomPlanBuilder();
    }
    const gbSlider = document.getElementById('customPlanGbSlider');
    const daysSlider = document.getElementById('customPlanDaysSlider');
    if (gbSlider && Number.isFinite(Number(recGb))) {
      const minG = Number(gbSlider.min || 5);
      const maxG = Number(gbSlider.max || 300);
      gbSlider.value = String(Math.max(minG, Math.min(maxG, Math.round(Number(recGb)))));
    }
    if (daysSlider && Number.isFinite(Number(recDays))) {
      const minD = Number(daysSlider.min || 10);
      const maxD = Number(daysSlider.max || 180);
      daysSlider.value = String(Math.max(minD, Math.min(maxD, Math.round(Number(recDays)))));
    }
    if (typeof window.updateCustomPlanCalculation === 'function') {
      window.updateCustomPlanCalculation();
    }
    const builder = document.getElementById('customPlanBuilderContainer');
    if (builder && typeof builder.scrollIntoView === 'function') {
      setTimeout(() => builder.scrollIntoView({ behavior: 'smooth', block: 'center' }), 80);
    }
    if (typeof showToast === 'function') {
      const recGbText = typeof fmtTraffic === 'function' ? fmtTraffic(recGb, { html: false }) : `${recGb}`;
      showToast(
        _isEn()
          ? `Suggested custom plan (${recGbText} / ${recDays} days) applied.`
          : `پیشنهاد هوشمند (${recGbText} / ${recDays} روز) روی بسته دلخواه تنظیم شد.`,
        'success'
      );
    }
  }
  window.applySmartRenewalAdvisor = applySmartRenewalAdvisor;

  function renderSmartRenewalAdvisor(data) {
    const advisor = data?.active_sub?.burn_rate?.advisor;
    const analyticsBox = document.getElementById('smartRenewalAdvisorBox');

    if (!advisor || !data?.has_active_sub) {
      if (analyticsBox) analyticsBox.classList.add('hidden');
      return;
    }

    const recGb = Number(advisor.recommended_gb || 30);
    const recDays = Number(advisor.recommended_days || 30);
    const cps = data?.custom_plan_settings || window.lastUserData?.custom_plan_settings;
    const minGb = Number(cps?.min_gb ?? advisor.custom_min_gb ?? 1);
    const maxGb = Number(cps?.max_gb ?? advisor.custom_max_gb ?? 10000);
    const minDays = Number(cps?.min_days ?? 1);
    const maxDays = Number(cps?.max_days ?? 3650);
    const inCustomRange = recGb >= minGb && recGb <= maxGb && recDays >= minDays && recDays <= maxDays;
    const canCustom = advisor.custom_plan_enabled !== false
      && advisor.can_apply_custom !== false
      && (!cps || (cps.enabled !== false && cps.squad_authorized !== false))
      && inCustomRange;

    if (analyticsBox) {
      analyticsBox.classList.remove('hidden');
      analyticsBox.innerHTML = `
        <div class="space-y-1 min-w-0">
          <b class="text-xs t-main flex items-center gap-1.5">
            ${typeof uiIcon === 'function' ? uiIcon('sparkles', 'w-3.5 h-3.5 text-cyan-500 shrink-0') : ''}
            <span>${_esc(advisor.title)}</span>
          </b>
          <p class="text-[11px] t-muted leading-relaxed">${_esc(advisor.summary)}</p>
        </div>
        ${canCustom ? `
          <button type="button" data-act="applySmartRenewalAdvisor" data-args="[${Number(recGb)}, ${Number(recDays)}]" class="btn btn-primary w-full py-2 rounded-xl text-[11px] font-bold flex items-center justify-center gap-1.5 active:scale-[0.98] transition mt-2">
            ${typeof uiIcon === 'function' ? uiIcon('zap', 'w-3.5 h-3.5 shrink-0') : ''}
            <span>${_esc(advisor.cta_label)}</span>
          </button>
        ` : ''}
      `;
    }
  }

  // ------------------------------------------------------------------
  // 2. Loyalty-Tiered Card & Story Themes
  // ------------------------------------------------------------------
  function getActiveCardThemeObj(data = window.lastUserData) {
    const payload = data?.card_themes;
    const list = Array.isArray(payload?.themes) && payload.themes.length ? payload.themes : DEFAULT_THEMES;
    const savedId = payload?.selected || data?.user?.card_theme || localStorage.getItem(THEME_STORAGE_KEY) || 'ocean';
    return list.find(t => t.id === savedId && t.unlocked !== false) || list[0];
  }

  function applyCardThemeStyles(data = window.lastUserData) {
    const theme = getActiveCardThemeObj(data);
    if (!theme) return;
    try { localStorage.setItem(THEME_STORAGE_KEY, theme.id); } catch (e) {}

    const storyCard = document.getElementById('exportableStoryCard');
    if (storyCard) {
      storyCard.style.backgroundImage = `linear-gradient(160deg, ${theme.bg_from} 0%, ${theme.bg_mid} 50%, ${theme.bg_to} 100%)`;
      storyCard.style.borderColor = theme.border_rgba;
    }

    const storyAvatarRing = document.getElementById('storyAvatarBorder');
    if (storyAvatarRing) {
      storyAvatarRing.style.backgroundImage = `linear-gradient(135deg, ${theme.accent}, ${theme.secondary})`;
    }

    const storyGlow1 = document.getElementById('storyGlow1');
    if (storyGlow1) storyGlow1.style.backgroundColor = theme.accent;
    const storyGlow2 = document.getElementById('storyGlow2');
    if (storyGlow2) storyGlow2.style.backgroundColor = theme.secondary;

    const dashGauge = document.getElementById('dashboardSubGaugeCard');
    if (dashGauge) {
      dashGauge.style.borderColor = theme.id === 'ocean' ? '' : theme.border_rgba;
    }
  }

  window.getActiveStoryCanvasTheme = function () {
    return getActiveCardThemeObj(window.lastUserData);
  };

  function renderCardThemePicker(data) {
    const bar = document.getElementById('storyThemePickerBar');
    if (!bar) return;
    const payload = data?.card_themes;
    const themes = Array.isArray(payload?.themes) ? payload.themes : DEFAULT_THEMES;
    const selectedId = getActiveCardThemeObj(data)?.id || 'ocean';

    bar.innerHTML = themes.map(t => {
      const isSelected = t.id === selectedId;
      const isLocked = t.unlocked === false;
      const dispName = (_isEn() && t.nameEn) ? t.nameEn : t.name;
      const dispMinTier = (_isEn() && t.min_tier_label_en) ? t.min_tier_label_en : t.min_tier_label;
      const lockBadge = isLocked
        ? `<span class="inline-flex items-center justify-center leading-none">${typeof uiIcon === 'function' ? uiIcon('lock_shield', 'w-2.5 h-2.5 shrink-0') : '🔒'}</span>`
        : (isSelected ? `<span class="inline-flex items-center justify-center leading-none text-white">${typeof uiIcon === 'function' ? uiIcon('check', 'w-2.5 h-2.5 shrink-0') : '✓'}</span>` : '');
      const titleText = isLocked
        ? (_isEn() ? `${dispName} (Requires ${dispMinTier})` : `${dispName} (نیازمند سطح ${dispMinTier})`)
        : dispName;
      return `
        <button type="button" data-act="selectUserCardTheme" data-arg="${_esc(t.id)}" title="${_esc(titleText)}" class="flex flex-col items-center gap-1 p-1 rounded-xl border transition active:scale-95 ${isSelected ? 'border-cyan-400 s-accent-soft' : 'border-card-border card-inset'} ${isLocked ? 'opacity-65' : ''}">
          <span class="w-7 h-7 rounded-full border border-white/40 shadow-sm flex items-center justify-center" data-style-grad="${_esc(t.accent)}|${_esc(t.secondary)}">${lockBadge}</span>
          <span class="text-[10px] t-muted truncate max-w-[54px] font-medium">${_esc(dispName)}</span>
        </button>
      `;
    }).join('');

    applyCardThemeStyles(data);
  }

  async function selectUserCardTheme(themeId) {
    const themes = window.lastUserData?.card_themes?.themes || DEFAULT_THEMES;
    const chosen = themes.find(t => t.id === themeId);
    if (!chosen) return;
    if (chosen.unlocked === false) {
      _haptic('error');
      const dispName = (_isEn() && chosen.nameEn) ? chosen.nameEn : chosen.name;
      const dispMinTier = (_isEn() && chosen.min_tier_label_en) ? chosen.min_tier_label_en : chosen.min_tier_label;
      if (typeof showToast === 'function') {
        showToast(
          _isEn()
            ? `Unlock ${dispName} with ${dispMinTier} Loyalty tier!`
            : `برای استفاده از تم «${dispName}»، باید به سطح وفاداری ${dispMinTier} برسید.`,
          'warning'
        );
      }
      return;
    }

    _haptic('selection');
    if (window.lastUserData?.card_themes) {
      window.lastUserData.card_themes.selected = themeId;
      window.lastUserData.card_themes.themes.forEach(t => { t.selected = (t.id === themeId); });
    }
    if (window.lastUserData?.user) window.lastUserData.user.card_theme = themeId;
    renderCardThemePicker(window.lastUserData);

    try {
      const res = await window.api.setCardTheme(themeId);
      if (res && res.ok) {
        if (window.lastUserData && res.card_themes) {
          window.lastUserData.card_themes = res.card_themes;
        }
        renderCardThemePicker(window.lastUserData);
        reportPersonalizationQuestAction();
      } else if (res && res.message && typeof showToast === 'function') {
        showToast(res.message, 'warning');
      }
    } catch (err) {
      console.warn('Theme sync error:', err);
    }
  }
  window.selectUserCardTheme = selectUserCardTheme;

  // ------------------------------------------------------------------
  // 3. Weekly Interactive Quests (Strictly Spin Tickets + Badges ONLY)
  // ------------------------------------------------------------------
  const QUEST_I18N_MAP = {
    weekly_topup_300k: {
      fa: { title: 'شارژ 300 هزار تومانی کیف پول', desc: 'مجموعاً 300,000 تومان در این هفته کیف پول خود را شارژ کنید' },
      en: { title: 'Top Up 300,000 Toman', desc: 'Top up a total of 300,000 Toman into your wallet this week' },
    },
    weekly_spin_5: {
      fa: { title: '5 بار چرخش هفتگی گردونه', desc: '5 بار در این هفته گردونه شانس را بچرخانید' },
      en: { title: 'Spin the Wheel 5 Times', desc: 'Spin the Lucky Wheel 5 times this week' },
    },
    weekly_personalize_1: {
      fa: { title: 'شخصی‌سازی ظاهر و کارت', desc: 'فونت، تم یا سبک و رنگ کارت کیف پول را به سلیقه خود تغییر دهید' },
      en: { title: 'Personalize App & Card', desc: 'Customize app font, theme, or wallet/loyalty card style' },
    },
  };

  let _personalizeQuestInFlight = false;
  async function reportPersonalizationQuestAction() {
    const existing = window.lastUserData?.quests?.quests?.find(q => q.id === 'weekly_personalize_1');
    if (existing && (existing.is_claimed || Number(existing.progress || 0) >= Number(existing.target || 1))) {
      return;
    }
    if (_personalizeQuestInFlight || !window.api?.trackQuestEvent) return;
    _personalizeQuestInFlight = true;
    try {
      const res = await window.api.trackQuestEvent('personalize');
      if (res && res.ok && res.quests && window.lastUserData) {
        window.lastUserData.quests = res.quests;
        renderWeeklyQuests(window.lastUserData);
        window.saveUserCache?.(window.lastUserData);
        celebrateReadyQuestsIfAny(window.lastUserData);
      }
    } catch (_) {
    } finally {
      _personalizeQuestInFlight = false;
    }
  }
  window.reportPersonalizationQuestAction = reportPersonalizationQuestAction;

  async function navigateToQuest(eventType) {
    if (typeof window.closeModal === 'function') window.closeModal('weeklyQuestsModal');
    _haptic('selection');
    if (eventType === 'wallet_topup' || eventType === 'wallet_boost') {
      if (typeof window.switchTab === 'function') await window.switchTab('tab-wallet');
      if (typeof window.scrollTo === 'function') window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (eventType === 'spin') {
      if (typeof window.openLuckyWheel === 'function') window.openLuckyWheel();
    } else if (eventType === 'personalize') {
      if (typeof window.switchTab === 'function') await window.switchTab('tab-profile');
      const box = document.getElementById('userBoxWalletSettings');
      if (box && box.classList.contains('hidden')) {
        box.classList.remove('hidden');
        const chevron = box.previousElementSibling?.querySelector('.settings-box-chevron');
        if (chevron) chevron.classList.add('rotate-180');
      }
      const targetEl = box || document.getElementById('profileLoyaltyCard');
      if (targetEl && typeof targetEl.scrollIntoView === 'function') {
        setTimeout(() => targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' }), 80);
      }
    }
  }

  function _bindQuestNavigation(container) {
    if (!container) return;
    container.querySelectorAll('.quest-nav-card').forEach(card => {
      card.addEventListener('click', (e) => {
        if (e.target && e.target.closest && e.target.closest('button')) return;
        const ev = card.getAttribute('data-quest-event');
        if (ev) navigateToQuest(ev);
      });
    });
  }

  function buildQuestsListHtml(questsData) {
    const list = questsData?.quests;
    if (!Array.isArray(list) || !list.length) {
      return `<div class="p-3 card-inset rounded-xl text-center text-xs t-muted">${_isEn() ? 'No quests active this week.' : 'مأموریت فعالی برای این هفته ثبت نشده است.'}</div>`;
    }
    const langKey = _isEn() ? 'en' : 'fa';
    return list.map(q => {
      const prog = Number(q.progress || 0);
      const target = Math.max(1, Number(q.target || 1));
      const pct = Math.min(100, Math.round((prog / target) * 100));
      const localized = QUEST_I18N_MAP[q.id]?.[langKey];
      const titleText = localized?.title || q.title;
      const descText = localized?.desc || q.description;
      let actionHtml = '';
      if (q.is_claimed) {
        const claimedTitle = _isEn() ? 'Claimed' : 'دریافت شد';
        actionHtml = `<span class="w-7 h-7 rounded-lg s-success-soft border border-emerald-500/30 shrink-0 inline-flex items-center justify-center" title="${claimedTitle}" aria-label="${claimedTitle}">${typeof uiIcon === 'function' ? uiIcon('check', 'w-3.5 h-3.5 shrink-0') : '✓'}</span>`;
      } else if (q.can_claim) {
        actionHtml = `<button type="button" data-act="claimWeeklyQuest" data-arg="${_esc(q.id)}" class="px-2.5 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-black text-[11px] shadow-sm active:scale-95 transition shrink-0 inline-flex items-center gap-1"><span dir="ltr" class="inline-block font-sans num-bidi font-black">+${_esc(q.reward_tickets)}</span>${typeof uiIcon === 'function' ? uiIcon('ticket', 'w-3.5 h-3.5 shrink-0') : '<span>🎟</span>'}</button>`;
      } else {
        const progText = target >= 1000 ? _fmtNum(prog) : String(prog);
        const targetText = target >= 1000 ? _fmtNum(target) : String(target);
        actionHtml = `<span class="px-2 py-1 rounded-lg card-inset border border-card-border text-[10px] font-sans font-bold t-muted shrink-0 whitespace-nowrap num-bidi" dir="ltr">${progText}/${targetText}</span>`;
      }

      return `
        <div role="button" tabindex="0" data-quest-event="${_esc(q.event)}" class="quest-nav-card cursor-pointer hover:border-cyan-500/40 active:scale-[0.99] card-inset p-3 rounded-xl border border-card-border space-y-2 transition">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <span class="w-7 h-7 rounded-lg s-accent-soft border flex items-center justify-center shrink-0">
                ${typeof uiIcon === 'function' ? uiIcon(q.icon || 'sparkles', 'w-3.5 h-3.5') : ''}
              </span>
              <div class="min-w-0">
                <b class="text-xs t-main block leading-snug">${_esc(titleText)}</b>
                <span class="text-[11px] t-muted block leading-snug">${_esc(descText)}</span>
              </div>
            </div>
            ${actionHtml}
          </div>
          <div class="w-full h-1.5 rounded-full bg-slate-500/15 overflow-hidden">
            <div class="h-full rounded-full bg-gradient-to-r from-amber-400 to-cyan-400 transition-all duration-300" data-style-w="${pct}"></div>
          </div>
        </div>
      `;
    }).join('');
  }

  function renderWeeklyQuests(data) {
    const quests = data?.quests;
    const inlineContainer = document.getElementById('userWeeklyQuestsList');
    const modalContainer = document.getElementById('weeklyQuestsModalList');
    const countBadge = document.getElementById('userWeeklyQuestsCount');
    const wheelQuestsBadge = document.getElementById('wheelQuestsBadge');

    if (quests && countBadge) {
      countBadge.innerText = `${Number(quests.completed_count || 0)} / ${Number(quests.total_count ?? 3)}`;
    }
    if (wheelQuestsBadge) {
      wheelQuestsBadge.innerText = _isEn() ? 'Quests' : 'مأموریت‌ها';
    }
    const html = buildQuestsListHtml(quests);
    if (inlineContainer) {
      inlineContainer.innerHTML = html;
      _bindQuestNavigation(inlineContainer);
    }
    if (modalContainer) {
      modalContainer.innerHTML = html;
      _bindQuestNavigation(modalContainer);
    }
  }

  const _claimingQuestIds = new Set();
  async function claimWeeklyQuest(questId) {
    const qKey = String(questId || '').trim();
    if (!qKey || _claimingQuestIds.has(qKey)) return;
    _claimingQuestIds.add(qKey);
    _haptic('impact');
    try {
      const res = await window.api.claimWeeklyQuest(qKey);
      if (!res || !res.ok) {
        _haptic('error');
        if (res?.already_claimed) {
          if (window.lastUserData) {
            if (res.quests) {
              window.lastUserData.quests = res.quests;
            } else if (Array.isArray(window.lastUserData.quests?.quests)) {
              window.lastUserData.quests.quests = window.lastUserData.quests.quests.map((q) => (
                q.id === qKey ? { ...q, is_claimed: true, can_claim: false } : q
              ));
            }
            renderWeeklyQuests(window.lastUserData);
            window.saveUserCache?.(window.lastUserData);
          }
          if (!res.quests) {
            window.syncUserDataWithApi?.(window.currentAccountId, { refresh: true })?.catch?.(() => {});
          }
        }
        if (typeof showToast === 'function') {
          showToast(res?.message || (_isEn() ? 'Error claiming quest.' : 'خطا در دریافت پاداش مأموریت.'), 'warning');
        }
        return;
      }
      _haptic('success');
      if (typeof window.playSubtleSound === 'function') window.playSubtleSound('coin_success');
      if (typeof window.launchCelebrationConfetti === 'function') window.launchCelebrationConfetti();
      if (window.lastUserData) {
        if (res.quests) window.lastUserData.quests = res.quests;
        if (typeof res.spin_tickets === 'number') {
          window.lastUserData.achievements = window.lastUserData.achievements || {};
          window.lastUserData.achievements.spin_tickets = res.spin_tickets;
          window.lastUserData.wheel_status = window.lastUserData.wheel_status || {};
          window.lastUserData.wheel_status.spin_tickets = res.spin_tickets;
          if (typeof window.renderUserAchievements === 'function') window.renderUserAchievements(window.lastUserData);
          if (typeof window.updateWheelUIState === 'function' && window.lastUserData.wheel_status) {
            const ws = window.lastUserData.wheel_status;
            window.updateWheelUIState(ws.can_spin || res.spin_tickets > 0, ws.has_active_sub, ws.next_spin_seconds || 0, ws.streak || 0, ws.streak_multiplier || 1, res.spin_tickets);
          }
        }
        renderWeeklyQuests(window.lastUserData);
        window.saveUserCache?.(window.lastUserData);
      }
      if (typeof showToast === 'function') showToast(res.message, 'success');
    } catch (err) {
      if (typeof showToast === 'function') showToast(_isEn() ? 'Server error.' : 'خطا در ارتباط با سرور.', 'error');
    } finally {
      _claimingQuestIds.delete(qKey);
    }
  }
  window.claimWeeklyQuest = claimWeeklyQuest;

  const _celebratedQuestIds = new Set();
  function celebrateReadyQuestsIfAny(data = window.lastUserData) {
    const list = data?.quests?.quests;
    if (!Array.isArray(list) || !list.length) return;
    const freshReady = list.filter(q => q.can_claim && !_celebratedQuestIds.has(q.id));
    if (!freshReady.length) return;
    freshReady.forEach(q => _celebratedQuestIds.add(q.id));
    _haptic('success');
    if (typeof window.playSubtleSound === 'function') window.playSubtleSound('coin_success');
  }
  window.celebrateReadyQuestsIfAny = celebrateReadyQuestsIfAny;

  window.openWeeklyQuestsModal = async function () {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('app', 'commerce_modals');
    }
    renderWeeklyQuests(window.lastUserData);
    celebrateReadyQuestsIfAny(window.lastUserData);
    if (typeof openModal === 'function') openModal('weeklyQuestsModal');
    if (typeof syncTelegramBackButton === 'function') syncTelegramBackButton();
  };
  window.closeWeeklyQuestsModal = function () {
    if (typeof closeModal === 'function') closeModal('weeklyQuestsModal');
    if (typeof syncTelegramBackButton === 'function') syncTelegramBackButton();
  };

  // ------------------------------------------------------------------
  // 4. Leaderboard Champion Badge
  // ------------------------------------------------------------------
  function renderChampionBadges(data) {
    const badge = data?.leaderboard_badge || data?.user?.leaderboard_badge;
    const profEl = document.getElementById('profileChampionBadge');
    const storyEl = document.getElementById('storyChampionBadge');

    [profEl, storyEl].forEach(el => {
      if (!el) return;
      if (!badge || !badge.title) {
        el.classList.add('hidden');
        el.textContent = '';
        return;
      }
      el.classList.remove('hidden');
      el.textContent = badge.title;
    });
  }

  window.getActiveChampionBadge = function () {
    return window.lastUserData?.leaderboard_badge || window.lastUserData?.user?.leaderboard_badge || null;
  };

  // ------------------------------------------------------------------
  // 5. Group Gift Red Packet
  // ------------------------------------------------------------------
  let _redPacketSplitMode = 'RANDOM';
  function _fmtMoneyFull(tomanAmt) {
    if (typeof window.formatDisplayMoney === 'function') {
      return window.formatDisplayMoney(tomanAmt);
    }
    return `${_fmtNum(tomanAmt)} ${_isEn() ? 'Toman' : 'تومان'}`;
  }
  function _fmtMoneyParts(tomanAmt, opts = {}) {
    if (typeof window.formatDisplayMoneyParts === 'function') {
      return window.formatDisplayMoneyParts(tomanAmt, opts);
    }
    const unit = _isEn() ? 'Toman' : 'تومان';
    const val = _fmtNum(tomanAmt);
    return { currency: 'toman', valueText: val, unit, fullText: `${val} ${unit}` };
  }

  window.setRedPacketSplitMode = function (mode) {
    _redPacketSplitMode = mode === 'EQUAL' ? 'EQUAL' : 'RANDOM';
    const rBtn = document.getElementById('rpSplitBtn-random');
    const eBtn = document.getElementById('rpSplitBtn-equal');
    const act = 'h-[38px] py-0 px-2 rounded-xl bg-amber-500 text-slate-950 font-bold text-xs flex items-center justify-center transition shadow-sm';
    const inact = 'h-[38px] py-0 px-2 rounded-xl card-inset border border-card-border t-muted hover:t-main font-medium text-xs flex items-center justify-center transition';
    if (rBtn) rBtn.className = _redPacketSplitMode === 'RANDOM' ? act : inact;
    if (eBtn) eBtn.className = _redPacketSplitMode === 'EQUAL' ? act : inact;
  };

  window.setRedPacketAmountPreset = function (amt) {
    const inp = document.getElementById('redPacketAmountInput');
    if (inp) {
      const dispVal = typeof window.convertTomanToDisplayNumber === 'function'
        ? window.convertTomanToDisplayNumber(amt)
        : amt;
      inp.value = dispVal > 0 ? String(dispVal) : '';
      if (typeof window.updateGiftCostDisplay === 'function') window.updateGiftCostDisplay();
    }
  };

  window.submitCreateRedPacket = async function () {
    const btn = document.getElementById('submitCreateGiftBtn');
    const rawInpVal = document.getElementById('redPacketAmountInput')?.value || 0;
    const totalAmt = typeof window.convertDisplayNumberToToman === 'function'
      ? window.convertDisplayNumberToToman(rawInpVal)
      : Math.round(Number(rawInpVal || 0));
    const maxClaims = Number(document.getElementById('redPacketSlotsInput')?.value || 0);
    const message = document.getElementById('giftMessageInput')?.value.trim() || '';

    if (!Number.isInteger(maxClaims) || maxClaims < 2 || maxClaims > 50) {
      if (typeof showToast === 'function') showToast(_isEn() ? 'Participants must be 2 to 50.' : 'تعداد نفرات پاکت باید بین 2 تا 50 نفر باشد.', 'warning');
      return;
    }
    const minTotal = maxClaims * 5000;
    if (!Number.isInteger(totalAmt) || totalAmt < minTotal || totalAmt > 50000000) {
      const minTotalStr = _fmtMoneyFull(minTotal);
      if (typeof showToast === 'function') showToast(_isEn() ? `Minimum total is ${minTotalStr}.` : `حداقل مبلغ کل باید ${minTotalStr} باشد.`, 'warning');
      return;
    }

    if (btn) btn.disabled = true;
    try {
      const res = await window.api.createRedPacket({
        total_amount: totalAmt,
        max_claims: maxClaims,
        split_mode: _redPacketSplitMode,
        message,
      });
      if (!res || !res.ok) {
        _haptic('error');
        if (typeof showToast === 'function') {
          showToast(res?.message || (_isEn() ? 'Error creating Red Packet.' : 'خطا در ایجاد پاکت گروهی.'), 'error');
        }
        return;
      }
      _haptic('success');
      if (typeof showToast === 'function') {
        showToast(res.message || (_isEn() ? 'Group Red Packet created!' : 'پاکت گروهی ایجاد شد!'), 'success');
      }

      const box = document.getElementById('giftCreatedSuccessBox');
      const boxTitle = document.getElementById('giftCreatedBoxTitle');
      const codeRow = document.getElementById('giftCreatedCodeRow');
      const codeInp = document.getElementById('giftCreatedCodeInput');
      const linkLbl = document.getElementById('giftCreatedLinkLabel');
      const linkInp = document.getElementById('giftCreatedLinkInput');
      const shareBtn = document.getElementById('giftCreatedShareTgBtn');
      const shareLbl = document.getElementById('giftCreatedShareTgLabel');
      const notice = document.getElementById('giftCreatedNotice');
      const shareUrl = res.share_url || res.code || '';
      if (codeRow) codeRow.classList.add('hidden');
      if (boxTitle) {
        boxTitle.innerText = _isEn() ? 'Group Red Packet Created!' : 'پاکت شانس گروهی ساخته شد!';
      }
      if (linkLbl) {
        linkLbl.innerText = _isEn()
          ? 'Group Red Packet link (copy or send directly to your group):'
          : 'لینک اختصاصی پاکت گروهی (کپی کنید یا مستقیم در گروه بفرستید):';
      }
      if (codeInp) codeInp.value = res.code || '';
      if (linkInp) linkInp.value = shareUrl;
      const totalDispStr = _fmtMoneyFull(totalAmt);
      if (notice) {
        notice.innerText = _isEn()
          ? `Share this link in your group! ${maxClaims} people can claim from ${totalDispStr} (expires in 48h).`
          : `این لینک را در گروه دوستان ارسال کنید! حداکثر ${maxClaims} نفر می‌توانند از مبلغ ${totalDispStr} سهم خود را دریافت کنند (مهلت 48 ساعت).`;
      }
      if (shareBtn) {
        if (shareUrl && shareUrl.startsWith('http')) {
          shareBtn.classList.remove('hidden');
          if (shareLbl) {
            shareLbl.innerText = _isEn() ? 'Send Red Packet to Telegram Group' : 'ارسال پاکت به گروه/دوستان در تلگرام';
          }
          shareBtn.onclick = () => {
            const shareText = _isEn()
              ? `🧧 Tap the link below to claim your lucky share from my ${totalDispStr} Group Red Packet (${maxClaims} spots):`
              : `🧧 روی لینک زیر بزنید و سهم خودتان را از پاکت شانس ${totalDispStr} (${maxClaims} نفره) دریافت کنید:`;
            const tgShare = `https://t.me/share/url?url=${encodeURIComponent(shareUrl)}&text=${encodeURIComponent(shareText)}`;
            if (window.Telegram?.WebApp?.openTelegramLink) {
              window.Telegram.WebApp.openTelegramLink(tgShare);
            } else if (typeof window.openExternalUrl === 'function') {
              window.openExternalUrl(tgShare);
            } else {
              window.open(tgShare, '_blank', 'noopener,noreferrer');
            }
          };
        } else {
          shareBtn.classList.add('hidden');
        }
      }
      if (box) {
        box.classList.remove('hidden');
        requestAnimationFrame(() => {
          try {
            box.scrollIntoView({ behavior: 'smooth', block: 'center' });
          } catch (e) {}
        });
      }
      if (typeof res.new_balance === 'number') {
        const balDisp = document.getElementById('giftCurrentBalanceDisplay');
        const balUnit = document.getElementById('giftBalanceUnit');
        const updParts = _fmtMoneyParts(res.new_balance, { floorStars: true });
        if (balDisp) balDisp.innerText = updParts.valueText;
        if (balUnit) balUnit.innerText = updParts.unit;
      }
      if (typeof window.renderRedPacketsHistory === 'function') window.renderRedPacketsHistory();
      if (typeof window.syncUserDataWithApi === 'function') window.syncUserDataWithApi(window.currentAccountId);
    } catch (e) {
      if (typeof showToast === 'function') showToast(_isEn() ? 'Server error.' : 'خطا در ارتباط با سرور.', 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  };

  function _renderMoneyInlineParts(tomanAmt) {
    const p = _fmtMoneyParts(tomanAmt);
    return `<span class="num-bidi font-sans" dir="ltr">${_esc(p.valueText)}</span> <span>${_esc(p.unit)}</span>`;
  }

  function _formatClaimTime(isoStr) {
    if (!isoStr) return '';
    if (typeof window.formatLocalizedDate === 'function') {
      try {
        return _esc(window.formatLocalizedDate(isoStr, { withTime: true }));
      } catch (e) {}
    }
    try {
      const d = new Date(isoStr);
      if (!Number.isNaN(d.getTime())) {
        return _isEn()
          ? d.toISOString().slice(0, 16).replace('T', ' ')
          : d.toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' });
      }
    } catch (e) {}
    return '';
  }

  window.renderRedPacketsHistory = async function () {
    const box = document.getElementById('giftRedPacketsHistoryList');
    if (!box || !window.api?.getRedPacketsHistory) return;
    box.innerHTML = `<div class="p-2.5 rounded-xl card-inset text-center text-[11px] t-muted">${_isEn() ? 'Loading Red Packets...' : 'در حال دریافت پاکت‌های گروهی...'}</div>`;
    try {
      const res = await window.api.getRedPacketsHistory();
      const sent = res?.red_packets?.sent || [];
      if (!sent.length) {
        box.innerHTML = `<div class="p-2.5 rounded-xl card-inset text-center text-[11px] t-muted">${_isEn() ? 'No group Red Packets created yet.' : 'هنوز پاکت شانس گروهی نساخته‌اید.'}</div>`;
        return;
      }
      box.innerHTML = sent.map(rp => {
        const claims = Array.isArray(rp.claims) ? rp.claims : [];
        const claimedSum = claims.reduce((sum, cl) => sum + (Number(cl.amount) || 0), 0);
        const refundedVal = Number(rp.refunded_amount ?? Math.max(0, (Number(rp.total_amount) || 0) - claimedSum));
        let statusBadge = '';
        if (rp.can_refund) {
          statusBadge = `<button type="button" data-act="refundRedPacketItem" data-args="[${Number(rp.id)}]" class="px-2 py-0.5 rounded-lg s-warn-soft border border-amber-500/30 text-[10px] font-bold active:scale-95 transition">${_isEn() ? 'Refund' : 'استرداد'}</button>`;
        } else if (rp.is_refunded) {
          statusBadge = `<span class="px-2 py-0.5 rounded-lg bg-emerald-500/15 border border-emerald-500/35 text-emerald-600 dark:text-emerald-400 text-[10px] font-bold inline-flex items-center gap-1">↩️ ${_isEn() ? 'Returned' : 'بازگشت وجه'}</span>`;
        } else if (rp.is_expired && Number(rp.remaining_amount || 0) <= 0) {
          statusBadge = `<span class="px-2 py-0.5 rounded-lg card-inset border border-card-border text-[10px] t-muted font-medium">${_isEn() ? 'Completed' : 'تکمیل شده'}</span>`;
        } else if (rp.is_expired) {
          statusBadge = `<span class="px-2 py-0.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-500 text-[10px] font-bold">${_isEn() ? 'Expired' : 'منقضی'}</span>`;
        }
        const claimedRowsHtml = claims.length
          ? claims.map((cl, idx) => {
            const rawDisplayName = String(cl.claimer_name || '').trim();
            const hasDisplayName = Boolean(rawDisplayName);
            const cName = _esc(hasDisplayName ? rawDisplayName : (cl.username ? `@${cl.username}` : (_isEn() ? `User #${idx + 1}` : `کاربر #${idx + 1}`)));
            const cUsername = (hasDisplayName && cl.username) ? `@${_esc(String(cl.username).trim())}` : '';
            const cTime = _formatClaimTime(cl.claimed_at);
            return `
              <div class="rp-claimer-row py-1.5 border-b border-card-border last:border-b-0 text-[11px]">
                <div dir="ltr" class="flex items-center justify-between gap-2 min-w-0">
                  <div class="min-w-0 flex-1 flex items-center gap-1.5 text-left">
                    <span class="w-4 h-4 rounded-full bg-amber-500/15 t-warn text-[10px] font-bold inline-flex items-center justify-center shrink-0 leading-none">${idx + 1}</span>
                    <div class="min-w-0 flex-1 flex flex-col items-start text-left">
                      <span dir="auto" class="t-main font-medium truncate max-w-full text-left leading-tight">${cName}</span>
                      ${cUsername ? `<span dir="ltr" class="text-[10px] t-accent font-sans truncate max-w-full text-left leading-tight">${cUsername}</span>` : ''}
                    </div>
                  </div>
                  <div class="shrink-0 flex flex-col items-end text-right">
                    <span class="font-bold text-emerald-500 inline-flex items-center gap-1 leading-tight" dir="${_isEn() ? 'ltr' : 'rtl'}">${_renderMoneyInlineParts(cl.amount)}</span>
                    ${cTime ? `<span class="text-[9.5px] t-muted num-bidi leading-tight mt-0.5" dir="ltr">${cTime}</span>` : ''}
                  </div>
                </div>
              </div>
            `;
          }).join('')
          : `<div class="text-[11px] t-muted text-center py-1">${_isEn() ? 'No one has claimed from this link yet.' : 'هنوز کسی از این لینک سهم خود را دریافت نکرده است.'}</div>`;
        const remHtml = _renderMoneyInlineParts(rp.remaining_amount || 0);
        const drawerSummary = rp.is_refunded
          ? (_isEn()
              ? `Returned to wallet: <b class="text-emerald-500 inline-flex items-center gap-1">${_renderMoneyInlineParts(refundedVal)}</b>`
              : `بازگشت به کیف پول: <b class="text-emerald-500 inline-flex items-center gap-1">${_renderMoneyInlineParts(refundedVal)}</b>`)
          : (_isEn() ? `Remaining: <b>${remHtml}</b>` : `مبلغ باقیمانده: <b>${remHtml}</b>`);

        return `
          <div class="card-inset p-2.5 rounded-xl border border-card-border space-y-1.5 text-xs">
            <div class="flex items-center justify-between gap-2">
              <b class="text-[11px] t-main font-sans inline-flex items-center gap-1">${_renderMoneyInlineParts(rp.total_amount)}</b>
              <div class="flex items-center gap-1.5">
                ${statusBadge}
                <button type="button" data-rp-toggle="${Number(rp.id)}" class="rp-claims-toggle-btn text-[10px] font-sans font-bold px-2 py-0.5 rounded-full card-inset border border-card-border hover:border-amber-500/50 transition active:scale-95 inline-flex items-center gap-1 cursor-pointer" title="${_isEn() ? 'View claimers' : 'مشاهده دریافت‌کنندگان'}">
                  <span class="num-bidi" dir="ltr">${rp.claimed_count}/${rp.max_claims}</span>
                  <img src="/static/img/icons/chevron-down.svg?v=fl2" class="ui-icon-img w-3 h-3 shrink-0 transition-transform duration-150" width="12" height="12" alt="" />
                </button>
              </div>
            </div>
            <div id="rpClaimsDrawer_${Number(rp.id)}" class="hidden card-inset rounded-xl p-2 border border-amber-500/20 space-y-1">
              <div class="flex items-center justify-between text-[10px] t-muted pb-1 border-b border-card-border">
                <span>${_isEn() ? 'Claimers:' : 'دریافت‌کنندگان:'}</span>
                <span class="inline-flex items-center gap-1">${drawerSummary}</span>
              </div>
              <div class="max-h-48 overflow-y-auto custom-scroll scroll-right overscroll-contain pr-1.5 pl-0">${claimedRowsHtml}</div>
            </div>
            <div class="flex items-center justify-between text-[11px] pt-1 border-t border-card-border" dir="ltr">
              <code class="font-sans t-muted text-[10px] select-all">${_esc(rp.code)}</code>
              <button type="button" data-rp-link="${_esc(rp.share_url)}" dir="${_isEn() ? 'ltr' : 'rtl'}" class="rp-copy-link-btn t-accent font-bold hover:underline bg-transparent border-0 p-0 inline-flex items-center gap-1 cursor-pointer">
                <span>${_isEn() ? 'Copy Group Link' : 'کپی لینک گروهی'}</span>
                <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" width="14" height="14" alt="" />
              </button>
            </div>
          </div>
        `;
      }).join('');
      box.querySelectorAll('.rp-copy-link-btn').forEach(btn => {
        btn.onclick = () => {
          if (btn.dataset.rpLink && typeof copyToClipboard === 'function') {
            copyToClipboard(btn.dataset.rpLink);
            if (typeof showToast === 'function') showToast(_isEn() ? 'Copied!' : 'لینک کپی شد!');
          }
        };
      });
      box.querySelectorAll('.rp-claims-toggle-btn').forEach(btn => {
        btn.onclick = () => {
          const rpId = btn.dataset.rpToggle;
          const drawer = rpId ? document.getElementById(`rpClaimsDrawer_${rpId}`) : null;
          if (!drawer) return;
          const isOpening = drawer.classList.contains('hidden');
          drawer.classList.toggle('hidden', !isOpening);
          const chev = btn.querySelector('img');
          if (chev) chev.classList.toggle('rotate-180', isOpening);
          _haptic('selection');
        };
      });
    } catch (e) {
      box.innerHTML = '';
    }
  };

  window.refundRedPacketItem = async function (packetId) {
    try {
      const res = await window.api.refundRedPacket(packetId);
      if (res && res.ok) {
        _haptic('success');
        if (typeof showToast === 'function') showToast(res.message, 'success');
        window.renderRedPacketsHistory();
        if (typeof window.syncUserDataWithApi === 'function') window.syncUserDataWithApi(window.currentAccountId);
      } else if (typeof showToast === 'function') {
        showToast(res?.message || (_isEn() ? 'Error' : 'خطا'), 'warning');
      }
    } catch (e) {}
  };

  let _checkedDropStartParam = false;
  async function checkStartParamRedPacket() {
    if (_checkedDropStartParam) return;
    const rawStart =
      window.Telegram?.WebApp?.initDataUnsafe?.start_param
      || new URLSearchParams(window.location.search).get('startapp')
      || '';
    if (!rawStart || !rawStart.startsWith('drop_')) return;
    _checkedDropStartParam = true;
    const code = rawStart.replace(/^drop_/, '').trim().toUpperCase();
    if (!code || !window.api?.claimRedPacket) return;
    try {
      const res = await window.api.claimRedPacket(code);
      if (res && res.ok) {
        _haptic('success');
        if (typeof window.launchCelebrationConfetti === 'function') window.launchCelebrationConfetti();
        if (typeof showToast === 'function') showToast(res.message, 'success', 5000);
        if (typeof window.syncUserDataWithApi === 'function') window.syncUserDataWithApi(window.currentAccountId);
      } else if (res && res.message && typeof showToast === 'function') {
        showToast(res.message, 'warning', 4500);
      }
    } catch (e) {}
  }

  let _checkedPayLinkStartParam = false;
  let _activeSharedPayCode = '';
  let _sharedPayInFlight = false;

  async function checkStartParamPayLink() {
    if (_checkedPayLinkStartParam) return;
    const rawStart =
      window.Telegram?.WebApp?.initDataUnsafe?.start_param
      || new URLSearchParams(window.location.search).get('startapp')
      || '';
    if (!rawStart || !rawStart.startsWith('pay_')) return;
    _checkedPayLinkStartParam = true;
    const code = rawStart.replace(/^pay_/, '').trim().toUpperCase();
    if (!code || !window.api?.getPayLinkInfo) return;
    try {
      await window.ensureHtmlPartial?.('app', 'commerce_modals');
      const res = await window.api.getPayLinkInfo(code);
      const link = res?.data?.link || res?.link;
      if (!res?.ok || !link) {
        window.showToast?.(res?.message || res?.data?.message || (_isEn() ? 'Payment link expired or unavailable.' : 'لینک پرداخت یافت نشد یا منقضی شده است.'), 'warning', 4500);
        return;
      }
      _activeSharedPayCode = link.code || code;
      const crEl = document.getElementById('sharedPayLinkCreator');
      const plEl = document.getElementById('sharedPayLinkPlan');
      const tgRow = document.getElementById('sharedPayLinkTargetRow');
      const tgEl = document.getElementById('sharedPayLinkTarget');
      const amEl = document.getElementById('sharedPayLinkAmount');
      if (crEl) crEl.innerText = link.creator_name || String(link.creator_telegram_id || '--');
      if (plEl) plEl.innerText = link.service_name || '--';
      if (tgRow && tgEl) {
        if (link.target_username) {
          tgEl.innerText = link.target_username;
          tgRow.classList.remove('hidden');
        } else {
          tgRow.classList.add('hidden');
        }
      }
      if (amEl) {
        amEl.innerText = typeof window.formatMoneyText === 'function'
          ? window.formatMoneyText(link.amount || 0)
          : `${_fmtNum(link.amount || 0)} ${_isEn() ? 'Toman' : 'تومان'}`;
      }
      const btn = document.getElementById('confirmSharedPayLinkBtn');
      const linkStatus = String(link.status || '').toLowerCase();
      if (btn) {
        btn.disabled = linkStatus !== 'pending';
        btn.innerText = linkStatus === 'paid'
          ? (_isEn() ? 'Already Paid' : 'قبلاً پرداخت شده')
          : (linkStatus === 'expired'
            ? (_isEn() ? 'Expired' : 'منقضی شده')
            : (_isEn() ? 'Pay From My Wallet' : 'تایید و پرداخت از کیف پول من'));
      }
      window.openModal?.('sharedPayLinkModal');
    } catch (_) {}
  }

  window.confirmSharedPayLinkPayment = async function () {
    if (_sharedPayInFlight || !_activeSharedPayCode || !window.api?.paySharedLink) return;
    const btn = document.getElementById('confirmSharedPayLinkBtn');
    _sharedPayInFlight = true;
    if (btn) btn.disabled = true;
    try {
      const res = await window.api.paySharedLink(_activeSharedPayCode);
      if (res?.ok && res?.data?.ok !== false) {
        _haptic('success');
        window.closeModal?.('sharedPayLinkModal');
        window.launchCelebrationConfetti?.();
        window.showToast?.(res?.message || res?.data?.message || (_isEn() ? '✅ Payment completed.' : '✅ پرداخت اشتراکی انجام شد.'), 'success', 5000);
        window.syncUserDataWithApi?.(window.currentAccountId, { refresh: true });
      } else {
        _haptic('error');
        window.showToast?.(res?.message || res?.data?.message || (_isEn() ? 'Payment failed.' : 'پرداخت انجام نشد.'), 'warning', 4500);
      }
    } catch (_) {
      window.showToast?.(_isEn() ? 'Server error.' : 'خطا در ارتباط با سرور.', 'error');
    } finally {
      _sharedPayInFlight = false;
      if (btn) btn.disabled = false;
    }
  };

  // ------------------------------------------------------------------
  // 6. Direct P2P Wallet Transfer
  // ------------------------------------------------------------------
  window.syncTransferModalCurrencyUI = function () {
    const cfg = typeof window.buildCurrencyInputConfig === 'function'
      ? window.buildCurrencyInputConfig([20000, 50000, 100000, 200000], 5000, { tomanStep: 5000 })
      : { currency: 'toman', isToman: true, unit: _isEn() ? 'Toman' : 'تومان', minDisp: 5000, stepAttr: '5000', presets: [] };
    const curBal = Number(window.lastUserData?.user?.wallet_balance || 0);
    const balParts = _fmtMoneyParts(curBal, { floorStars: true });
    const balEl = document.getElementById('transferCurrentBalance');
    const balUnitEl = document.querySelector('#transferCurrentBalance + span');
    if (balEl) balEl.innerText = balParts.valueText;
    if (balUnitEl) balUnitEl.innerText = balParts.unit;
    if (balEl?.parentElement) balEl.parentElement.dir = _isEn() ? 'ltr' : 'rtl';

    const lblEl = document.getElementById('transferAmountLabel');
    if (lblEl) {
      const minFull = _fmtMoneyFull(5000);
      lblEl.innerText = _isEn()
        ? `Transfer Amount (Min ${minFull}):`
        : `مبلغ انتقال (حداقل ${minFull}):`;
    }
    const amtEl = document.getElementById('transferAmountInput');
    if (amtEl) {
      const prevCurr = amtEl.dataset.curCurrency;
      if (prevCurr && prevCurr !== cfg.currency && amtEl.value && typeof window.convertDisplayNumberToToman === 'function') {
        const prevToman = window.convertDisplayNumberToToman(amtEl.value, { currency: prevCurr });
        if (prevToman > 0) {
          const nextVal = window.convertTomanToDisplayNumber(prevToman, { currency: cfg.currency });
          amtEl.value = nextVal > 0 ? String(nextVal) : '';
        }
      }
      amtEl.dataset.curCurrency = cfg.currency;
      amtEl.min = String(cfg.minDisp);
      amtEl.step = cfg.stepAttr;
      amtEl.placeholder = cfg.isToman
        ? '50000'
        : String(window.convertTomanToDisplayNumber?.(50000, { currency: cfg.currency }) || cfg.minDisp);
    }
    const grid = document.getElementById('transferPresetsGrid');
    if (grid && Array.isArray(cfg.presets)) {
      grid.querySelectorAll('button[data-toman]').forEach((btn, idx) => {
        const item = cfg.presets[idx];
        if (!item) return;
        btn.dir = (cfg.isToman && !_isEn()) ? 'rtl' : 'ltr';
        btn.innerText = item.label;
      });
    }
  };

  window.openWalletTransferModal = async function () {
    _haptic('selection');
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('app', 'wallet_modals');
    }
    const recEl = document.getElementById('transferRecipientInput');
    const amtEl = document.getElementById('transferAmountInput');
    const noteEl = document.getElementById('transferNoteInput');
    if (recEl) recEl.value = '';
    if (amtEl) amtEl.value = '';
    if (noteEl) noteEl.value = '';
    window.syncTransferModalCurrencyUI();
    if (typeof openModal === 'function') openModal('walletTransferModal');
    if (typeof syncTelegramBackButton === 'function') syncTelegramBackButton();
  };

  window.closeWalletTransferModal = function () {
    if (typeof closeModal === 'function') closeModal('walletTransferModal');
    if (typeof syncTelegramBackButton === 'function') syncTelegramBackButton();
  };

  window.setTransferAmountPreset = function (amt) {
    const el = document.getElementById('transferAmountInput');
    if (el) {
      const dispVal = typeof window.convertTomanToDisplayNumber === 'function'
        ? window.convertTomanToDisplayNumber(amt)
        : amt;
      el.value = dispVal > 0 ? String(dispVal) : '';
    }
    _haptic('selection');
  };

  window.submitWalletTransfer = async function () {
    const rec = document.getElementById('transferRecipientInput')?.value.trim() || '';
    const rawAmt = document.getElementById('transferAmountInput')?.value || 0;
    const amt = typeof window.convertDisplayNumberToToman === 'function'
      ? window.convertDisplayNumberToToman(rawAmt)
      : Math.round(Number(rawAmt || 0));
    const note = document.getElementById('transferNoteInput')?.value.trim() || '';
    const btn = document.getElementById('submitWalletTransferBtn');

    if (!rec) {
      if (typeof showToast === 'function') showToast(_isEn() ? 'Enter @username or Telegram ID.' : 'لطفاً آیدی یا شناسه عددی گیرنده را وارد کنید.', 'warning');
      return;
    }
    if (!Number.isInteger(amt) || amt < 5000 || amt > 50000000) {
      const minStr = _fmtMoneyFull(5000);
      const maxStr = _fmtMoneyFull(50000000);
      if (typeof showToast === 'function') showToast(_isEn() ? `Amount must be between ${minStr} and ${maxStr}.` : `مبلغ انتقال باید بین ${minStr} تا ${maxStr} باشد.`, 'warning');
      return;
    }

    if (btn) btn.disabled = true;
    try {
      const res = await window.api.transferWalletBalance({ recipient: rec, amount: amt, note });
      if (!res || !res.ok) {
        _haptic('error');
        if (typeof showToast === 'function') {
          showToast(res?.message || (_isEn() ? 'Transfer failed.' : 'خطا در انتقال موجودی.'), 'error');
        }
        return;
      }
      _haptic('success');
      if (typeof showToast === 'function') showToast(res.message, 'success', 4500);
      window.closeWalletTransferModal();
      if (typeof window.syncUserDataWithApi === 'function') window.syncUserDataWithApi(window.currentAccountId);
    } catch (e) {
      if (typeof showToast === 'function') showToast(_isEn() ? 'Server error.' : 'خطا در ارتباط با سرور.', 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  };

  function _formatRemainingGiveaway(sec) {
    const s = Math.max(0, Number(sec || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    if (h >= 24) {
      const d = Math.floor(h / 24);
      return _isEn() ? `${d}d ${h % 24}h left` : `${d} روز و ${h % 24} ساعت`;
    }
    if (h > 0) return _isEn() ? `${h}h ${m}m left` : `${h} ساعت و ${m} دقیقه`;
    return _isEn() ? `${Math.max(1, m)}m left` : `${Math.max(1, m)} دقیقه`;
  }

  function renderActiveGiveaways(data) {
    const section = document.getElementById('userGiveawaysSection');
    const listEl = document.getElementById('userGiveawaysList');
    const countEl = document.getElementById('userGiveawaysCount');
    if (!section || !listEl) return;
    const list = Array.isArray(data?.active_giveaways) ? data.active_giveaways : [];
    if (!list.length) {
      section.classList.add('hidden');
      listEl.innerHTML = '';
      if (countEl) countEl.innerText = '0';
      return;
    }
    section.classList.remove('hidden');
    if (countEl) countEl.innerText = String(list.length);
    listEl.innerHTML = list.map((gw) => {
      const prizeTxt = gw.prize_type === 'wallet_credit'
        ? `${Number(gw.prize_value || 0).toLocaleString('en-US')} ${_isEn() ? 'Toman' : 'تومان'}`
        : `${Number(gw.prize_value || 1)} ${_isEn() ? 'Spin Tickets' : 'بلیت گردونه'}`;
      const btnHtml = gw.joined
        ? `<span class="px-2.5 py-1 rounded-lg s-success-soft border border-emerald-500/30 text-[11px] font-bold shrink-0 inline-flex items-center gap-1">${typeof uiIcon === 'function' ? uiIcon('check', 'w-3.5 h-3.5 shrink-0') : '✓'}<span>${_isEn() ? 'Joined' : 'ثبت‌نام شده'}</span></span>`
        : `<button type="button" data-act="joinScheduledGiveaway" data-arg="${Number(gw.id)}" class="btn btn-primary px-2.5 py-1 rounded-lg text-[11px] font-bold shrink-0 active:scale-95 transition">${_isEn() ? 'Join Now' : 'شرکت در قرعه‌کشی'}</button>`;
      return `
        <div class="card-inset p-2.5 rounded-xl border border-card-border flex items-center justify-between gap-2">
          <div class="min-w-0 space-y-0.5">
            <b class="text-xs t-main block truncate">${_esc(gw.title)}</b>
            <span class="text-[10.5px] t-muted inline-flex items-center gap-1 flex-wrap">
              ${typeof uiIcon === 'function' ? uiIcon('gift', 'w-3.5 h-3.5 inline-block') : '🎁'} <b class="t-warn">${_esc(prizeTxt)}</b> · ${Number(gw.max_winners || 1)} ${_isEn() ? 'winners' : 'برنده'} · ${typeof uiIcon === 'function' ? uiIcon('users', 'w-3.5 h-3.5 inline-block') : '👥'} <span class="num-bidi" dir="ltr">${Number(gw.entries_count || 0)}</span> · ${typeof uiIcon === 'function' ? uiIcon('clock', 'w-3.5 h-3.5 inline-block') : '⏳'} ${_esc(_formatRemainingGiveaway(gw.remaining_seconds))}
            </span>
          </div>
          ${btnHtml}
        </div>
      `;
    }).join('');
  }

  const _joiningGiveaways = new Set();
  window.joinScheduledGiveaway = async function (giveawayId) {
    const gid = Number(giveawayId || 0);
    if (!gid || _joiningGiveaways.has(gid)) return;
    _joiningGiveaways.add(gid);
    _haptic('impact');
    try {
      const res = await window.api.joinGiveaway(gid);
      if (res && res.ok) {
        _haptic('success');
        if (window.lastUserData && Array.isArray(window.lastUserData.active_giveaways)) {
          window.lastUserData.active_giveaways = window.lastUserData.active_giveaways.map((g) => (
            Number(g.id) === gid
              ? (res.giveaway || { ...g, joined: true, entries_count: Number(g.entries_count || 0) + (res.already_joined ? 0 : 1) })
              : g
          ));
          renderActiveGiveaways(window.lastUserData);
          window.saveUserCache?.(window.lastUserData);
        }
        window.showToast?.(res.message, 'success');
      } else {
        _haptic('error');
        window.showToast?.(res?.message || (_isEn() ? 'Could not join giveaway.' : 'خطا در عضویت قرعه‌کشی.'), 'warning');
      }
    } catch (_) {
      window.showToast?.(_isEn() ? 'Server error.' : 'خطا در ارتباط با سرور.', 'error');
    } finally {
      _joiningGiveaways.delete(gid);
    }
  };

  // Master entry point called by applySyncedUserData(data)
  window.renderEngagementFeatures = function (data) {
    renderSmartRenewalAdvisor(data);
    renderCardThemePicker(data);
    renderWeeklyQuests(data);
    renderActiveGiveaways(data);
    renderChampionBadges(data);
    checkStartParamRedPacket();
    checkStartParamPayLink();
  };
})(window);
