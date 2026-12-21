/**
 * RemnaAdmin Pro - Plans & Coupons Module (admin_plans.js)
 * Service packages, plan categories, squads, duration/traffic limits and discount coupons.
 */
(function (window) {
  'use strict';

  const $ = id => document.getElementById(id);
  const api = window.api;
  const tg = window.Telegram?.WebApp;
  const formatNumber = window.formatNumber || (n => String(n));
  const formatDateToJalali = window.formatDateToJalali || (d => d);
  const esc = s => (
    typeof window.escapeHtml === 'function'
      ? window.escapeHtml(s)
      : String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
  );
  window.adminActions = window.adminActions || {};

  window.adminPlansData = window.adminPlansData || [];
  window.adminCouponsData = window.adminCouponsData || [];
  let adminPlansData = window.adminPlansData;
  let adminCouponsData = window.adminCouponsData;
  let adminFlashSaleData = null;
  let adminRemnawaveSquads = [];

  function _syncPlansCategoryMetrics(cat = 'full') {
    const counts = { full: 0, time: 0, traffic: 0 };
    const visStats = { active: 0, inactive: 0 };
    (adminPlansData || []).forEach(p => {
      const pCat = getPlanCategory(p);
      if (counts[pCat] !== undefined) counts[pCat] += 1;
      if (cat === 'all' || pCat === cat) {
        if (p.is_active) visStats.active += 1;
        else visStats.inactive += 1;
      }
    });
    ['full', 'time', 'traffic'].forEach(k => {
      const badge = $(`planCountBadge_${k}`);
      if (badge) badge.textContent = counts[k] > 0 ? `(${formatNumber(counts[k])})` : '';
    });
    const bulkBar = $('adminPlansBulkBar');
    const summaryEl = $('adminPlansCategorySummary');
    const visTotal = visStats.active + visStats.inactive;
    if (bulkBar) bulkBar.classList.toggle('hidden', visTotal < 2);
    if (summaryEl) {
      summaryEl.textContent = `${formatNumber(visStats.active)} فعال • ${formatNumber(visStats.inactive)} غیرفعال`;
    }
  }

  function _renderPlansFlashSaleBanner() {
    const banner = $('plansFlashSaleBanner');
    if (!banner) return;
    if (!adminFlashSaleData || !adminFlashSaleData.active) {
      banner.classList.add('hidden');
      return;
    }
    const titleEl = $('plansFlashSaleTitle');
    const badgeEl = $('plansFlashSaleBadge');
    const metaEl = $('plansFlashSaleMeta');
    if (titleEl) titleEl.textContent = adminFlashSaleData.title || 'فروش ویژه فعال در فروشگاه';
    if (badgeEl) badgeEl.textContent = `${formatNumber(adminFlashSaleData.discount_percent || 0)}% تخفیف`;
    if (metaEl) {
      const parts = [];
      if (Number(adminFlashSaleData.min_gb || 0) > 0) {
        const minGbText = fmtTraffic(adminFlashSaleData.min_gb, { html: false });
        parts.push(`حداقل <span dir="ltr" class="inline-block bidi-isolate num-bidi">${esc(minGbText)}</span>`);
      }
      if (adminFlashSaleData.ends_at) {
        const expText = typeof window.formatLocalizedDate === 'function'
          ? window.formatLocalizedDate(adminFlashSaleData.ends_at, { withTime: true })
          : adminFlashSaleData.ends_at;
        parts.push(`تا ${esc(expText)}`);
      } else {
        parts.push('بدون محدودیت زمانی');
      }
      metaEl.innerHTML = parts.join(' • ');
    }
    banner.classList.remove('hidden');
  }

  async function loadRemnawaveSquads() {
    try {
      const res = await window.api.getAdminRemnawaveSquads();
      if (res && res.ok && Array.isArray(res.squads)) {
        adminRemnawaveSquads = res.squads;
        const curVal = String($('planModalSquadUuid')?.value || '').trim().toLowerCase();
        if (curVal) {
          const sq = adminRemnawaveSquads.find(s => String(s.uuid || s.id || '').trim().toLowerCase() === curVal);
          if (sq && $('planModalSquadLabel')) $('planModalSquadLabel').innerText = `🧩 ${sq.name}`;
        }
        if (adminPlansData && adminPlansData.length > 0 && window.adminActions?.renderAdminPlansList) {
          window.adminActions.renderAdminPlansList();
        }
      }
    } catch (e) {
      console.debug('Failed to load remnawave squads', e);
    }
  }

  const PLAN_BADGE_MAP = {
    '': 'انتخاب کنید',
    'bestseller': '🔥 پرفروش‌ترین',
    'popular': '⭐ محبوب‌ترین',
    'economic': '💰 اقتصادی‌ترین',
    'vip': '👑 پیشنهاد ویژه',
    'gaming': '🎮 ویژه گیمینگ',
    'stream': '🎬 ویژه استریم و یوتیوب',
    'family': '👨‍👩‍👧 چند کاربره (خانوادگی)',
    'tunnel': '🚇 تانل (اختصاصی)',
    'iran': '🇮🇷 سرور ایران',
    'traffic': '⚡️ بسته افزایش حجم',
    'time': '⏳ بسته افزایش زمان'
  };

  function getPlanCategory(p) {
    const bKey = (p?.badge || '').toLowerCase();
    const isTraffic = (bKey === 'traffic' || (Number(p?.duration_days) === 0 && Number(p?.traffic_gb) > 0)) && bKey !== 'time';
    const isTime = !isTraffic && (bKey === 'time' || (Number(p?.traffic_gb) === 0 && Number(p?.duration_days) > 0 && bKey !== 'traffic'));
    if (isTraffic) return 'traffic';
    if (isTime) return 'time';
    return 'full';
  }

  window.switchServicesSubtab = function(subtab) {
    const btnPlans = $('subtabBtnPlans');
    const btnCoupons = $('subtabBtnCoupons');
    const contentPlans = $('subtabContentPlans');
    const contentCoupons = $('subtabContentCoupons');

    if (window.hapticFeedback) window.hapticFeedback('selection');

    const isPlans = subtab === 'plans';
    btnPlans?.classList.toggle('is-active', isPlans);
    btnPlans?.setAttribute('aria-selected', isPlans ? 'true' : 'false');
    btnCoupons?.classList.toggle('is-active', !isPlans);
    btnCoupons?.setAttribute('aria-selected', !isPlans ? 'true' : 'false');

    contentPlans?.classList.toggle('hidden', !isPlans);
    contentCoupons?.classList.toggle('hidden', isPlans);

    if (isPlans) {
      if (window.adminActions?.fetchAdminPlans) window.adminActions.fetchAdminPlans();
    } else {
      if (window.adminActions?.fetchAdminCoupons) window.adminActions.fetchAdminCoupons();
    }
  };

  // Plans & Coupons Actions
  Object.assign(window.adminActions, {
// --- Plans Actions ---
    currentPlanFilter: 'full',
    filterPlans(cat = 'full') {
      this.currentPlanFilter = cat;
      const bar = $('adminPlanFilterBar');
      if (bar) {
        bar.querySelectorAll('.admin-plan-filter-btn').forEach(btn => {
          const match = btn.dataset.planFilter === cat;
          btn.className = match
            ? 'admin-plan-filter-btn flex-1 py-1 px-2.5 rounded-lg font-bold bg-blue-600 text-white shadow transition whitespace-nowrap text-center'
            : 'admin-plan-filter-btn flex-1 py-1 px-2.5 rounded-lg font-bold t-muted hover:t-main transition whitespace-nowrap text-center';
        });
      }
      const cards = Array.from(document.querySelectorAll('.admin-plan-card'));
      const visibleCards = [];
      cards.forEach(card => {
        const type = card.dataset.planType;
        const show = (cat === 'all' || type === cat);
        card.style.display = show ? '' : 'none';
        if (show) visibleCards.push(card);
      });
      _syncPlansCategoryMetrics(cat);
      visibleCards.forEach((card, idx) => {
        const upBtn = card.querySelector('[data-move-up]');
        const downBtn = card.querySelector('[data-move-down]');
        const isFirst = idx === 0;
        const isLast = idx === visibleCards.length - 1;
        if (upBtn) {
          upBtn.disabled = isFirst;
          upBtn.classList.toggle('opacity-35', isFirst);
          upBtn.classList.toggle('pointer-events-none', isFirst);
        }
        if (downBtn) {
          downBtn.disabled = isLast;
          downBtn.classList.toggle('opacity-35', isLast);
          downBtn.classList.toggle('pointer-events-none', isLast);
        }
      });
    },

    renderAdminPlansList() {
      const container = $('adminPlansList');
      if (!container) return;
      _syncPlansCategoryMetrics(this.currentPlanFilter || 'full');
      if (!adminPlansData || adminPlansData.length === 0) {
        container.innerHTML = `
          <div class="empty-state lg:col-span-2">
            <img src="/static/img/icons/package.svg?v=fl2" class="empty-state-icon ui-icon-img" width="40" height="40" alt="" />
            <span class="empty-state-title">هیچ سرویس یا تعرفه‌ای هنوز ثبت نشده است</span>
            <span class="empty-state-desc">برای شروع فروش، اولین بسته اشتراک را تعریف فرمایید.</span>
            <button type="button" data-act="adminActions.openPlanModal" class="btn btn-primary text-xs py-2 px-4 rounded-xl mt-2">
              + ایجاد اولین سرویس
            </button>
          </div>
        `;
        return;
      }

      container.innerHTML = adminPlansData.map(p => {
        const statusBadge = p.is_active
          ? ''
          : '<span class="text-[11px] bg-slate-500/10 t-muted border border-slate-400/30 px-2 py-0.5 rounded-lg font-medium">غیرفعال</span>';

        const trafficHtml = p.traffic_gb > 0
          ? fmtTraffic(p.traffic_gb, { html: true })
          : '<span class="t-main font-semibold">نامحدود</span>';
        const durationText = p.duration_days > 0 ? `${p.duration_days} روز` : 'نامحدود';
        const hwidText = p.hwid_limit > 0 ? `${p.hwid_limit} کاربر` : 'پیش‌فرض';

        const rawName = (p.name || '').trim();
        const emojiRegex = /(?:[\u{1F1E6}-\u{1F1FF}]{2}|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\u2600-\u27BF]|\p{Extended_Pictographic}|\p{Emoji_Presentation})/u;
        const emojiMatch = rawName.match(emojiRegex);
        const pkgIcon = emojiMatch ? emojiMatch[0] : '';
        const cleanName = pkgIcon ? rawName.replace(emojiRegex, '').trim() : rawName;
        const TIER_SVG_ICONS = {
          '🥇': 'medal_gold',
          '🏅': 'award',
          '🏆': 'trophy',
          '🥈': 'medal_silver',
          '🥉': 'medal_bronze',
          '👑': 'crown',
          '💎': 'diamond',
          '⚡': 'zap',
          '⚡️': 'zap',
          '🔥': 'flame',
          '⭐': 'star',
          '⭐️': 'star',
        };
        const tierKey = TIER_SVG_ICONS[pkgIcon];
        const pkgFlagCc = pkgIcon && typeof getCountryCodeFromEmoji === 'function' ? getCountryCodeFromEmoji(pkgIcon) : '';
        const pkgIconHtml = tierKey
          ? `<span class="inline-flex items-center justify-center shrink-0" title="نشان بسته">${uiIcon(tierKey, 'w-5 h-5 shrink-0')}</span>`
          : (pkgFlagCc && typeof renderFlagHtml === 'function'
            ? `<span class="inline-flex items-center justify-center shrink-0" title="پرچم بسته">${renderFlagHtml(pkgFlagCc, 'w-5 h-3.5 inline-block rounded-[3px] shadow-xs object-cover shrink-0')}</span>`
            : (pkgIcon ? `<span class="inline-flex items-center justify-center text-lg leading-none select-none shrink-0" title="آیکون بسته">${pkgIcon}</span>` : ''));

        const bKey = (p.badge || '').toLowerCase();
        const planCategory = getPlanCategory(p);
        const isExtraTraffic = planCategory === 'traffic';
        const isExtraTime = planCategory === 'time';
        let typeBadge = `<span class="badge badge-plan-type">${uiIcon('diamond', 'w-3.5 h-3.5')}<span>دوره کامل</span></span>`;
        if (isExtraTraffic) {
          typeBadge = `<span class="badge badge-plan-type">${uiIcon('zap', 'w-3.5 h-3.5')}<span>بسته حجمی</span></span>`;
        } else if (isExtraTime) {
          typeBadge = `<span class="badge badge-plan-type">${uiIcon('clock', 'w-3.5 h-3.5')}<span>بسته زمانی</span></span>`;
        }

        const iranFlagHtml = typeof renderFlagHtml === 'function'
          ? renderFlagHtml('IR', 'w-3.5 h-2.5 inline-block rounded-[2px] object-cover shrink-0')
          : '🇮🇷';
        const TAG_LABELS = {
          bestseller: `${uiIcon('flame', 'w-3.5 h-3.5')}<span>پرفروش‌ترین</span>`,
          popular: `${uiIcon('star', 'w-3.5 h-3.5')}<span>پرطرفدار</span>`,
          economic: `${uiIcon('coins', 'w-3.5 h-3.5')}<span>اقتصادی</span>`,
          vip: `${uiIcon('crown', 'w-3.5 h-3.5')}<span>پیشنهاد ویژه</span>`,
          gaming: `${uiIcon('gamepad', 'w-3.5 h-3.5')}<span>گیمینگ</span>`,
          antifilter: `${uiIcon('shield', 'w-3.5 h-3.5')}<span>ضد فیلتر</span>`,
          speed: `${uiIcon('zap', 'w-3.5 h-3.5')}<span>فوق سریع</span>`,
          stream: `${uiIcon('play', 'w-3.5 h-3.5')}<span>استریم</span>`,
          family: `${uiIcon('users', 'w-3.5 h-3.5')}<span>چند کاربره</span>`,
          tunnel: `${uiIcon('route', 'w-3.5 h-3.5')}<span>تانل اختصاصی</span>`,
          iran: `${iranFlagHtml}<span>سرور ایران</span>`,
        };
        let tagBadge = TAG_LABELS[bKey] ? `<span class="badge badge-plan-type">${TAG_LABELS[bKey]}</span>` : '';
        if (p.max_purchases) {
          const pCount = p.purchases_count || 0;
          tagBadge += ` <span class="badge badge-neutral font-semibold font-sans num-bidi">سقف: ${pCount}/${p.max_purchases}</span>`;
        }

        let specsHtml = '';
        if (isExtraTraffic) {
          specsHtml = `
            <div class="grid grid-cols-1 text-center text-[11px] card-inset p-2 rounded-xl font-sans">
              <div>
                <span class="t-muted block text-[11px] font-sans">حجم اضافه</span>
                ${trafficHtml}
              </div>
            </div>
          `;
        } else if (isExtraTime) {
          specsHtml = `
            <div class="grid grid-cols-1 text-center text-[11px] card-inset p-2 rounded-xl font-sans">
              <div>
                <span class="t-muted block text-[11px] font-sans">مدت زمان اضافه</span>
                <b class="t-main font-semibold">${durationText}</b>
              </div>
            </div>
          `;
        } else {
          specsHtml = `
            <div class="grid grid-cols-3 gap-1.5 text-center text-[11px] card-inset p-2 rounded-xl font-sans">
              <div>
                <span class="t-muted block text-[11px] font-sans">حجم ترافیک</span>
                ${trafficHtml}
              </div>
              <div>
                <span class="t-muted block text-[11px] font-sans">مدت زمان</span>
                <b class="t-main font-semibold">${durationText}</b>
              </div>
              <div>
                <span class="t-muted block text-[11px] font-sans">محدودیت HWID</span>
                <b class="t-main font-semibold">${hwidText}</b>
              </div>
            </div>
          `;
        }

        const normSquadUuid = String(p.squad_uuid || '').trim().toLowerCase();
        const squadObj = normSquadUuid
          ? adminRemnawaveSquads.find(s => String(s.uuid || s.id || '').trim().toLowerCase() === normSquadUuid)
          : null;
        const squadName = (squadObj && squadObj.name) || p.squad_name || (p.squad_uuid ? 'اسکواد اختصاصی' : '');
        const squadBadge = squadName ? `<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold card-inset t-muted border border-card-border truncate max-w-[160px]" title="اسکواد: ${escapeHtml(squadName)}">${uiIcon('layers', 'w-3.5 h-3.5')}<span>${escapeHtml(squadName)}</span></span>` : '';

        const descHtml = (!isExtraTraffic && !isExtraTime && p.description)
          ? `<p class="text-[11px] t-muted line-clamp-1">${escapeHtml(p.description)}</p>`
          : '';

        return `
          <div data-plan-type="${planCategory}" data-plan-id="${p.id}" class="plan-card admin-plan-card card rounded-2xl p-4 border border-card-border space-y-3 shadow transition">
            <div class="space-y-1.5">
              <!-- Top Row: Price and تومان on Right, Icons + Name + statusBadge flush Left (LTR) -->
              <div class="flex items-center justify-between gap-2" dir="ltr">
                <div class="flex items-center justify-start gap-2 min-w-0 flex-1">
                  ${pkgIconHtml}
                  <b dir="ltr" class="t-main text-sm font-bold truncate leading-tight">${escapeHtml(cleanName)}</b>
                  ${statusBadge ? `<div class="flex-shrink-0">${statusBadge}</div>` : ''}
                </div>
                <div class="flex items-center gap-2 shrink-0 px-1" dir="ltr">
                  <button type="button" data-move-up data-act="adminActions.movePlan" data-args='[${Number(p.id)}, "up"]' class="hit-area-expand w-7 h-7 rounded-lg card-inset border border-card-border hover:border-cyan-500/50 t-main hover:t-accent transition flex items-center justify-center active:scale-95" title="انتقال به بالا" aria-label="انتقال به بالا">
                    <svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M5 15l7-7 7 7"/></svg>
                  </button>
                  <button type="button" data-move-down data-act="adminActions.movePlan" data-args='[${Number(p.id)}, "down"]' class="hit-area-expand w-7 h-7 rounded-lg card-inset border border-card-border hover:border-cyan-500/50 t-main hover:t-accent transition flex items-center justify-center active:scale-95" title="انتقال به پایین" aria-label="انتقال به پایین">
                    <svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19 9l-7 7-7-7"/></svg>
                  </button>
                </div>
                <div class="flex items-baseline gap-1 shrink-0 text-right" dir="rtl">
                  <span class="text-sm font-black t-success font-sans num-bidi" dir="ltr">${formatNumber(p.price || 0)}</span>
                  <span class="text-[11px] font-sans font-medium t-muted">تومان</span>
                </div>
              </div>

              <!-- Bottom Row: Badges on Right, Reorder Arrows on Left -->
              <div class="flex items-center justify-between gap-2 pt-0.5">
                <div class="flex items-center gap-1.5 flex-wrap min-w-0">
                  ${typeBadge}
                  ${tagBadge}
                  ${squadBadge}
                </div>
              </div>
            </div>

            ${descHtml}
            ${specsHtml}

            <!-- 3 Action Buttons + Duplicate with Compact Elegant Spacing -->
            <div class="grid grid-cols-4 gap-1 pt-1">
              <button type="button" data-act="adminActions.openPlanModal" data-args="[${Number(p.id)}]" class="card-inset hover:border-cyan-500/40 t-main border border-card-border py-2 px-0.5 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 leading-none" title="ویرایش بسته" aria-label="ویرایش بسته">
                ${uiIcon('edit', 'w-3.5 h-3.5 t-accent shrink-0')}
                <span class="text-[11px] font-semibold leading-none truncate">ویرایش</span>
              </button>
              <button type="button" data-act="adminActions.duplicatePlan" data-args="[${Number(p.id)}]" class="card-inset hover:border-purple-500/40 t-main border border-card-border py-2 px-0.5 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 leading-none" title="تکثیر / کپی بسته" aria-label="تکثیر بسته">
                ${uiIcon('copy', 'w-3.5 h-3.5 t-purple shrink-0')}
                <span class="text-[11px] font-semibold leading-none truncate">تکثیر</span>
              </button>
              <button type="button" data-act="adminActions.togglePlan" data-args="[${Number(p.id)}, ${Boolean(p.is_active)}]" class="card-inset ${p.is_active ? 't-main hover:border-amber-500/40 hover:t-warn' : 't-success hover:border-emerald-500/50'} border border-card-border py-2 px-0.5 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 leading-none" title="${p.is_active ? 'غیرفعال‌سازی بسته' : 'فعال‌سازی بسته'}" aria-label="${p.is_active ? 'غیرفعال‌سازی بسته' : 'فعال‌سازی بسته'}">
                ${p.is_active
                  ? `${uiIcon('pause', 'w-3.5 h-3.5 t-warn shrink-0')}<span class="text-[11px] font-semibold leading-none truncate">غیرفعال</span>`
                  : `${uiIcon('play_btn', 'w-3.5 h-3.5 t-success shrink-0')}<span class="text-[11px] font-semibold leading-none truncate">فعال‌سازی</span>`}
              </button>
              <button type="button" data-id="${p.id}" data-name="${escapeHtml(p.name)}" class="btn-delete-plan card-inset hover:border-rose-500/50 hover:bg-rose-500/10 t-main hover:t-danger border border-card-border py-2 px-0.5 rounded-xl transition flex items-center justify-center gap-1 active:scale-95 leading-none" title="حذف بسته" aria-label="حذف بسته">
                ${uiIcon('trash', 'w-3.5 h-3.5 t-danger shrink-0')}
                <span class="text-[11px] font-semibold leading-none truncate">حذف</span>
              </button>
            </div>
          </div>
        `;
      }).join('');
      if (typeof this.filterPlans === 'function') {
        this.filterPlans(this.currentPlanFilter || 'full');
      }
    },

    async fetchAdminPlans() {
      const container = $('adminPlansList');
      if (!container) return;
      if (!adminPlansData || adminPlansData.length === 0) {
        container.innerHTML = '<div class="p-8 text-center text-xs text-slate-400 lg:col-span-2">در حال دریافت تعرفه‌ها...</div>';
      }
      try {
        const squadsPromise = (!adminRemnawaveSquads || adminRemnawaveSquads.length === 0)
          ? loadRemnawaveSquads()
          : Promise.resolve();
        const [res] = await Promise.all([window.api.getAdminPlans(), squadsPromise]);
        if (!res || !res.ok) {
          container.innerHTML = `<div class="p-6 text-center t-danger text-xs lg:col-span-2">${escapeHtml(res?.error || 'خطا در دریافت تعرفه‌ها')}</div>`;
          return;
        }
        adminPlansData = res.plans || [];
        adminFlashSaleData = res.flash_sale || null;
        window.adminPlansData = adminPlansData;
        _renderPlansFlashSaleBanner();
        this.renderAdminPlansList();
      } catch (e) {
        container.innerHTML = '<div class="p-6 text-center t-danger text-xs lg:col-span-2">خطای شبکه در دریافت تعرفه‌ها</div>';
      }
    },

    async bulkToggleCategoryPlans(mode = 'enable') {
      const targetActive = mode !== 'disable';
      const cat = this.currentPlanFilter || 'full';
      const catNames = { full: 'دوره کامل', time: 'افزایش زمان', traffic: 'افزایش حجم', all: 'همه سرویس‌ها' };
      const confirmMsg = targetActive
        ? `تمام سرویس‌های دسته «${catNames[cat] || cat}» در فروشگاه فعال شوند؟`
        : `تمام سرویس‌های دسته «${catNames[cat] || cat}» در فروشگاه موقتاً غیرفعال شوند؟`;
      const showConfirm = window.showConfirmModal || window.adminActions?.showConfirmModal;
      if (typeof showConfirm === 'function') {
        const ok = await showConfirm({
          title: targetActive ? 'فعال‌سازی گروهی سرویس‌ها' : 'غیرفعال‌سازی گروهی سرویس‌ها',
          message: confirmMsg,
          confirmText: targetActive ? 'فعال‌سازی همه' : 'غیرفعال‌سازی همه',
          isDanger: !targetActive,
        });
        if (!ok) return;
      }
      try {
        const res = await window.api.bulkToggleAdminPlans(cat, targetActive);
        if (res && res.ok) {
          window.showToast?.(`✅ ${res.message || 'وضعیت سرویس‌ها به‌روزرسانی شد.'}`);
          window.hapticFeedback?.('success');
          await this.fetchAdminPlans();
        } else {
          window.showToast?.(`⚠️ ${res?.error || 'خطا در تغییر گروهی وضعیت سرویس‌ها'}`);
        }
      } catch (e) {
        window.showToast?.('خطای شبکه در تغییر وضعیت سرویس‌ها');
      }
    },

    jumpToFlashSaleSettings() {
      document.querySelector('.admin-nav-btn[data-admin-tab="tab-admin-settings"]')?.click();
      setTimeout(() => {
        window.adminActions?.switchSettingsSubtab?.('growth');
        const body = $('settingsBoxFreezeFlash');
        if (body && body.classList.contains('hidden')) {
          window.adminActions?.toggleSettingsBox?.('settingsBoxFreezeFlash');
        }
        body?.closest('.settings-box')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }, 60);
    },

    async movePlan(planId, direction = 'up') {
      if (this._reorderingPlans || !Array.isArray(adminPlansData) || adminPlansData.length < 2) return;
      const cat = this.currentPlanFilter || 'full';
      const curIdx = adminPlansData.findIndex(p => Number(p.id) === Number(planId));
      if (curIdx === -1) return;

      const visibleIndices = adminPlansData
        .map((p, idx) => ((cat === 'all' || getPlanCategory(p) === cat) ? idx : -1))
        .filter(idx => idx !== -1);
      const visPos = visibleIndices.indexOf(curIdx);
      const targetVisPos = direction === 'up' ? visPos - 1 : visPos + 1;
      if (visPos === -1 || targetVisPos < 0 || targetVisPos >= visibleIndices.length) return;

      const targetIdx = visibleIndices[targetVisPos];
      const previousOrder = [...adminPlansData];
      const nextOrder = [...adminPlansData];
      [nextOrder[curIdx], nextOrder[targetIdx]] = [nextOrder[targetIdx], nextOrder[curIdx]];

      adminPlansData = nextOrder;
      window.adminPlansData = adminPlansData;
      this.renderAdminPlansList();
      if (window.hapticFeedback) window.hapticFeedback('selection');

      this._reorderingPlans = true;
      try {
        const res = await window.api.reorderAdminPlans(adminPlansData.map(p => p.id));
        if (res && res.ok) {
          adminPlansData.forEach((p, idx) => { p.sort_order = idx + 1; });
          if (window.showToast) window.showToast('✓ ترتیب نمایش پلن‌ها ذخیره شد');
        } else {
          adminPlansData = previousOrder;
          window.adminPlansData = adminPlansData;
          this.renderAdminPlansList();
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ذخیره ترتیب پلن‌ها'}`);
        }
      } catch (e) {
        adminPlansData = previousOrder;
        window.adminPlansData = adminPlansData;
        this.renderAdminPlansList();
        if (window.showToast) window.showToast('خطای شبکه در ذخیره ترتیب پلن‌ها');
      } finally {
        this._reorderingPlans = false;
      }
    },

    setPlanType(type = 'full') {
      window._currentAdminPlanType = type;
      const fullBtn = $('planTypeBtn-full');
      const trafBtn = $('planTypeBtn-traffic');
      const timeBtn = $('planTypeBtn-time');
      const notice = $('planTypeNotice');
      const trafInp = $('planModalTraffic');
      const durInp = $('planModalDuration');
      const badgeSel = $('planModalBadge');

      const activeClass = 'py-1.5 px-1 rounded-xl font-bold bg-blue-600 text-white transition flex items-center justify-center gap-1 shadow';
      const inactiveClass = 'py-1.5 px-1 rounded-xl font-medium t-muted hover:t-main transition flex items-center justify-center gap-1';

      if (fullBtn) fullBtn.className = (type === 'full') ? activeClass : inactiveClass;
      if (trafBtn) trafBtn.className = (type === 'traffic') ? activeClass : inactiveClass;
      if (timeBtn) timeBtn.className = (type === 'time') ? activeClass : inactiveClass;

      const hwidBox = $('planModalHwidContainer');
      const descBox = $('planModalDescContainer');
      const durBox = $('planModalDurationContainer');
      const trafBox = $('planModalTrafficContainer');
      const priceMetricRow = $('planModalPriceMetricRow');
      const durationHwidRow = $('planModalDurationHwidRow');

      if (type === 'traffic') {
        if (durationHwidRow && durBox && hwidBox) durationHwidRow.insertBefore(durBox, hwidBox);
        if (durInp) {
          durInp.value = '0';
          durInp.disabled = true;
        }
        if (durBox) durBox.classList.add('hidden');
        if (hwidBox) hwidBox.classList.add('hidden');
        if (descBox) descBox.classList.add('hidden');
        if (durationHwidRow) durationHwidRow.classList.add('hidden');
        if (trafBox) trafBox.classList.remove('hidden');
        if (trafInp) {
          trafInp.disabled = false;
          trafInp.classList.remove('opacity-50');
          if (trafInp.value === '0') trafInp.value = '';
        }
        if (badgeSel && (!badgeSel.value || badgeSel.value === 'time')) badgeSel.value = 'traffic';
        if (notice) {
          notice.className = 'text-[10.5px] text-cyan-700 dark:text-cyan-300 mt-1.5 p-2 rounded-xl bg-cyan-500/10 border border-cyan-500/30 leading-relaxed font-medium';
          notice.innerHTML = `${uiIcon('zap', 'w-3.5 h-3.5 shrink-0 inline-block align-text-bottom ml-1')}<b>بسته افزایش حجم:</b> تاریخ انقضای سرویس فعلی کاربر تغییر نمی‌کند و صرفاً به سقف ترافیک اکانت اضافه می‌شود.`;
          notice.classList.remove('hidden');
        }
      } else if (type === 'time') {
        if (priceMetricRow && durBox) priceMetricRow.appendChild(durBox);
        if (trafInp) {
          trafInp.value = '0';
          trafInp.disabled = true;
        }
        if (trafBox) trafBox.classList.add('hidden');
        if (hwidBox) hwidBox.classList.add('hidden');
        if (descBox) descBox.classList.add('hidden');
        if (durationHwidRow) durationHwidRow.classList.add('hidden');
        if (durBox) durBox.classList.remove('hidden');
        if (durInp) {
          durInp.disabled = false;
          durInp.classList.remove('opacity-50');
          if (durInp.value === '0') durInp.value = '';
        }
        if (badgeSel && (!badgeSel.value || badgeSel.value === 'traffic')) badgeSel.value = 'time';
        if (notice) {
          notice.className = 'text-[10.5px] text-amber-700 dark:text-amber-300 mt-1.5 p-2 rounded-xl bg-amber-500/10 border border-amber-500/30 leading-relaxed font-medium';
          notice.innerHTML = `${uiIcon('clock', 'w-3.5 h-3.5 shrink-0 inline-block align-text-bottom ml-1')}<b>بسته افزایش زمان:</b> ترافیک اکانت بدون تغییر مانده و صرفاً مدت زمان اعتبار سرویس افزایش می‌یابد.`;
          notice.classList.remove('hidden');
        }
      } else {
        if (durationHwidRow && durBox && hwidBox) durationHwidRow.insertBefore(durBox, hwidBox);
        if (durBox) durBox.classList.remove('hidden');
        if (trafBox) trafBox.classList.remove('hidden');
        if (hwidBox) hwidBox.classList.remove('hidden');
        if (descBox) descBox.classList.remove('hidden');
        if (durationHwidRow) durationHwidRow.classList.remove('hidden');
        if (durInp) {
          durInp.disabled = false;
          durInp.classList.remove('opacity-50');
        }
        if (trafInp) {
          trafInp.disabled = false;
          trafInp.classList.remove('opacity-50');
        }
        if (badgeSel && (badgeSel.value === 'traffic' || badgeSel.value === 'time')) badgeSel.value = '';
        if (notice) {
          notice.className = 'text-[10.5px] text-blue-700 dark:text-blue-300 mt-1.5 p-2 rounded-xl bg-blue-500/10 border border-blue-500/30 leading-relaxed font-medium';
          notice.innerHTML = '💎 <b>سرویس دوره کامل:</b> بسته دارای حجم مشخص و مدت زمان معین است.';
          notice.classList.remove('hidden');
        }
      }
    },

    duplicatePlan(planId) {
      this.openPlanModal(planId, { duplicate: true });
      if (window.hapticFeedback) window.hapticFeedback('light');
    },

    async openPlanModal(planOrId = null, options = {}) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const isDuplicate = Boolean(options && options.duplicate);
      let plan = planOrId;
      if (typeof planOrId === 'number') {
        plan = adminPlansData.find(p => p.id === planOrId) || null;
      }
      const modal = $('planModal');
      if (modal) modal.classList.remove('hidden');

      const baseName = plan ? String(plan.name || '').trim() : '';
      const duplicateName = baseName
        ? (baseName.endsWith('(کپی)') ? `${baseName} 2` : `${baseName} (کپی)`)
        : '';

      const titleStr = (plan && isDuplicate)
        ? `تکثیر تعرفه: ${plan.name}`
        : (plan ? `ویرایش تعرفه: ${plan.name}` : 'ایجاد تعرفه جدید');
      const titleEl = $('planModalTitleText') || $('planModalTitle');
      if (titleEl) titleEl.innerText = titleStr;
      $('planModalId').value = (plan && !isDuplicate) ? plan.id : '';
      $('planModalName').value = (plan && isDuplicate) ? duplicateName : (plan ? plan.name : '');
      $('planModalPrice').value = plan ? plan.price : '';
      $('planModalTraffic').value = plan ? plan.traffic_gb : '';
      $('planModalDuration').value = plan ? plan.duration_days : '';
      $('planModalHwid').value = plan ? (plan.hwid_limit || '') : '';
      $('planModalDesc').value = plan ? (plan.description || '') : '';
      const currentBadge = plan ? (plan.badge || '') : '';
      if ($('planModalBadge')) $('planModalBadge').value = currentBadge;
      if ($('planModalBadgeLabel')) $('planModalBadgeLabel').innerText = PLAN_BADGE_MAP[currentBadge] || PLAN_BADGE_MAP[''];
      if ($('planModalMaxPurchases')) $('planModalMaxPurchases').value = (plan && plan.max_purchases) ? plan.max_purchases : '';
      const normCurSq = String(plan ? (plan.squad_uuid || '') : '').trim().toLowerCase();
      if ($('planModalSquadUuid')) $('planModalSquadUuid').value = plan ? (plan.squad_uuid || '') : '';
      const curSquad = normCurSq
        ? adminRemnawaveSquads.find(s => String(s.uuid || s.id || '').trim().toLowerCase() === normCurSq)
        : null;
      const curSqName = (curSquad && curSquad.name) || (plan && plan.squad_name) || '';
      if ($('planModalSquadLabel')) $('planModalSquadLabel').innerText = curSqName ? `🧩 ${curSqName}` : 'انتخاب کنید';
      $('planModalActive').checked = plan ? !!plan.is_active : true;

      if (plan) {
        const planCat = getPlanCategory(plan);
        this.setPlanType(planCat);
      } else {
        this.setPlanType('full');
      }

      if (plan && isDuplicate) {
        setTimeout(() => {
          const nameInput = $('planModalName');
          if (nameInput) nameInput.focus();
        }, 50);
      }
    },

    closePlanModal() {
      $('planModal')?.classList.add('hidden');
    },

    async openPlanBadgePickerModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const modal = $('planBadgePickerModal');
      const list = $('planBadgePickerList');
      if (!modal || !list) return;

      const currentVal = $('planModalBadge')?.value || '';
      list.innerHTML = Object.entries(PLAN_BADGE_MAP).map(([key, label]) => {
        const isSelected = currentVal === key;
        return `
          <div data-act="adminActions.selectPlanBadge" data-arg="${escapeHtml(key)}" class="p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 ${isSelected ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset hover:border-slate-500/50'}">
            <span class="text-xs font-bold ${isSelected ? 't-info' : 't-main'}">${escapeHtml(label)}</span>
            ${isSelected ? '<span class="w-5 h-5 rounded-full bg-blue-500/20 text-blue-400 border border-blue-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
          </div>
        `;
      }).join('');

      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    closePlanBadgePickerModal() {
      $('planBadgePickerModal')?.classList.add('hidden');
    },

    selectPlanBadge(key) {
      if ($('planModalBadge')) $('planModalBadge').value = key;
      if ($('planModalBadgeLabel')) $('planModalBadgeLabel').innerText = PLAN_BADGE_MAP[key] || PLAN_BADGE_MAP[''];
      this.closePlanBadgePickerModal();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    async openPlanSquadPickerModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const modal = $('planSquadPickerModal');
      const list = $('planSquadPickerList');
      if (!modal || !list) return;

      const currentVal = $('planModalSquadUuid')?.value || '';

      let itemsHtml = '';

      if (adminRemnawaveSquads && adminRemnawaveSquads.length > 0) {
        itemsHtml += adminRemnawaveSquads.map(s => {
          const isSelected = currentVal === s.uuid;
          return `
            <div data-squad-uuid="${escapeHtml(s.uuid)}" data-squad-name="${escapeHtml(s.name)}" dir="ltr" class="p-3 rounded-2xl btn-pick-plan-squad border transition cursor-pointer flex items-center justify-between gap-3 ${isSelected ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset hover:border-slate-500/50'}">
              <div class="flex items-center gap-2 min-w-0 flex-1">
                <span class="text-sm shrink-0 leading-none">🧩</span>
                <span class="text-xs font-bold truncate ${isSelected ? 't-info' : 't-main'}">${escapeHtml(s.name)}</span>
              </div>
              ${isSelected ? '<span class="w-5 h-5 rounded-full bg-blue-500/20 text-blue-400 border border-blue-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
            </div>
          `;
        }).join('');
      } else {
        itemsHtml += '<div class="p-4 text-center text-xs t-muted">اسکوادی در سیستم یافت نشد.</div>';
      }

      list.innerHTML = itemsHtml;
      if (typeof window.delegateClick === 'function') {
        window.delegateClick(list, '.btn-pick-plan-squad', el => {
          window.adminActions.selectPlanSquad(el.dataset.squadUuid || '', el.dataset.squadName || '');
        });
      }
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    closePlanSquadPickerModal() {
      $('planSquadPickerModal')?.classList.add('hidden');
    },

    selectPlanSquad(uuid, name) {
      if ($('planModalSquadUuid')) $('planModalSquadUuid').value = uuid || '';
      if ($('planModalSquadLabel')) $('planModalSquadLabel').innerText = (uuid && name && name !== 'انتخاب کنید') ? `🧩 ${name}` : 'انتخاب کنید';
      this.closePlanSquadPickerModal();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    async savePlan() {
      const id = $('planModalId')?.value;
      const name = $('planModalName')?.value?.trim();
      const price = parseInt($('planModalPrice')?.value || '0', 10);
      let traffic_gb = parseInt($('planModalTraffic')?.value || '0', 10);
      let duration_days = parseInt($('planModalDuration')?.value || '0', 10);
      if (window._currentAdminPlanType === 'traffic') {
        duration_days = 0;
      } else if (window._currentAdminPlanType === 'time') {
        traffic_gb = 0;
      }
      const hwid_limit = parseInt($('planModalHwid')?.value || '0', 10) || null;
      const description = $('planModalDesc')?.value?.trim();
      const badge = $('planModalBadge')?.value || (window._currentAdminPlanType === 'traffic' ? 'traffic' : (window._currentAdminPlanType === 'time' ? 'time' : ''));
      const is_active = $('planModalActive')?.checked ?? true;
      const max_purchases = parseInt($('planModalMaxPurchases')?.value || '0', 10) || null;
      const squad_uuid = $('planModalSquadUuid')?.value || null;

      if (!name) {
        if (window.showToast) window.showToast('نام تعرفه الزامی است.');
        return;
      }
      if (!squad_uuid) {
        if (window.showToast) window.showToast('انتخاب دسته سرور (اسکواد) برای این بسته الزامی است.');
        return;
      }

      const saveBtn = $('planModalSaveBtn');
      if (saveBtn) { saveBtn.disabled = true; saveBtn.innerText = 'در حال ذخیره...'; }

      try {
        const payload = { id: id ? parseInt(id, 10) : undefined, name, price, traffic_gb, duration_days, hwid_limit, description, badge, is_active, max_purchases, squad_uuid };
        const res = await window.api.saveAdminPlan(payload);
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ ${res.message}`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          if (this.currentPlanFilter !== 'all' && window._currentAdminPlanType) {
            this.currentPlanFilter = window._currentAdminPlanType;
          }
          this.closePlanModal();
          this.fetchAdminPlans();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ذخیره تعرفه'}`);
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطای شبکه در ذخیره تعرفه');
      } finally {
        if (saveBtn) {
          saveBtn.disabled = false;
          saveBtn.innerHTML = '<img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" /><span>ذخیره تعرفه</span>';
        }
      }
    },

    async togglePlan(id, is_active) {
      try {
        const res = await window.api.toggleAdminPlan(id, !is_active);
        if (res && res.ok) {
          if (window.showToast) window.showToast('✓ وضعیت تعرفه تغییر یافت');
          this.fetchAdminPlans();
        }
      } catch (e) {}
    },

    async deletePlan(id, name) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      window._pendingDeletePlanId = id;
      if ($('deletePlanModalName')) $('deletePlanModalName').innerText = name || 'تعرفه انتخابی';
      if ($('deletePlanModalIcon')) {
        let icon = '📦';
        const lowerName = (name || '').toLowerCase();
        if (lowerName.includes('طلایی') || lowerName.includes('gold')) icon = '🥇';
        else if (lowerName.includes('نقره') || lowerName.includes('silver')) icon = '🥈';
        else if (lowerName.includes('برنز') || lowerName.includes('bronze')) icon = '🥉';
        else if (lowerName.includes('الماس') || lowerName.includes('diamond')) icon = '💎';
        else if (lowerName.includes('ویژه') || lowerName.includes('vip')) icon = '👑';
        $('deletePlanModalIcon').innerText = icon;
      }
      $('deletePlanModal')?.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('warning');
    },

    closeDeletePlanModal() {
      window._pendingDeletePlanId = null;
      $('deletePlanModal')?.classList.add('hidden');
    },

    async executeDeletePlan() {
      const id = window._pendingDeletePlanId;
      if (!id) return;
      const btn = $('confirmDeletePlanBtn');
      if (btn) { btn.disabled = true; btn.innerText = 'در حال حذف...'; }
      try {
        const res = await window.api.deleteAdminPlan(id);
        if (res && res.ok) {
          if (window.showToast) window.showToast('✅ تعرفه با موفقیت حذف شد.');
          this.closeDeletePlanModal();
          this.fetchAdminPlans();
        } else {
          if (window.showToast) window.showToast(res?.error || 'خطا در حذف تعرفه');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در ارتباط با سرور');
      } finally {
        if (btn) { btn.disabled = false; btn.innerHTML = '<span>حذف دائمی تعرفه</span>'; }
      }
    },

    // --- Coupons Actions ---
    async fetchAdminCoupons() {
      const container = $('adminCouponsList');
      if (!container) return;
      if (!adminCouponsData || adminCouponsData.length === 0) {
        container.innerHTML = '<div class="p-8 text-center text-xs text-slate-400">در حال دریافت کدهای تخفیف...</div>';
      }
      try {
        const res = await window.api.getAdminCoupons();
        if (!res || !res.ok) {
          container.innerHTML = `<div class="p-6 text-center t-danger text-xs">${escapeHtml(res?.error || 'خطا در دریافت کدهای تخفیف')}</div>`;
          return;
        }
        adminCouponsData = (res.coupons || []).filter(c => {
          if (!c.expires_at) return true;
          try {
            return new Date(c.expires_at).getTime() > Date.now();
          } catch(e) {
            return true;
          }
        });
        if (adminCouponsData.length === 0) {
          container.innerHTML = `
            <div class="empty-state">
              <img src="/static/img/icons/ticket.svg?v=fl2" class="empty-state-icon ui-icon-img" width="40" height="40" alt="" />
              <span class="empty-state-title">هیچ کد تخفیفی ایجاد نشده است</span>
              <span class="empty-state-desc">برای ارائه تخفیف به کاربران، یک کوپن جدید تعریف فرمایید.</span>
              <button type="button" data-act="adminActions.openCouponModal" class="btn btn-primary text-xs py-2 px-4 rounded-xl mt-2">
                + ایجاد اولین کد تخفیف
              </button>
            </div>
          `;
          return;
        }

        container.innerHTML = adminCouponsData.map(c => {
          const usedCount = c.used_count || 0;
          const statusBadge = c.is_active
            ? ''
            : (usedCount > 0
                ? '<span class="badge card-inset t-muted border border-card-border font-medium">مصرف‌شده</span>'
                : '<span class="badge badge-danger font-medium">غیرفعال</span>');

          const discountHtml = c.discount_percent > 0
            ? `<div class="flex flex-col items-center justify-center flex-shrink-0 text-center leading-tight min-w-[45px]"><span class="text-sm font-black t-accent font-sans num-bidi" dir="ltr">${toEnglishDigits(c.discount_percent)}%</span><span class="text-[11px] font-sans font-medium text-slate-400 -mt-0.5">تخفیف</span></div>`
            : `<div class="flex flex-col items-center justify-center flex-shrink-0 text-center leading-tight min-w-[45px]"><span class="text-sm font-black t-accent font-sans num-bidi" dir="ltr">${formatNumber(c.discount_amount || 0)}</span><span class="text-[11px] font-sans font-medium text-slate-400 -mt-0.5">تومان</span></div>`;

          const maxText = c.max_uses > 0 ? `${toEnglishDigits(usedCount)} / ${toEnglishDigits(c.max_uses)}` : `${toEnglishDigits(usedCount)} (نامحدود)`;
          const expiryText = c.expires_at_jalali || (c.expires_at ? (window.formatDateToJalali ? window.formatDateToJalali(c.expires_at) : c.expires_at) : 'نامحدود');

          let remainingDaysHtml = '<b class="t-muted font-sans font-medium">نامحدود</b>';
          if (c.expires_at) {
            const diffMs = new Date(c.expires_at).getTime() - Date.now();
            const daysLeft = Math.ceil(diffMs / (1000 * 60 * 60 * 24));
            if (daysLeft > 0) {
              remainingDaysHtml = `<b class="t-main font-bold">${toEnglishDigits(daysLeft)} روز</b>`;
            } else {
              remainingDaysHtml = '<b class="t-danger font-bold">منقضی</b>';
            }
          }

          const usagesBtnHtml = usedCount > 0
            ? `<button type="button" data-id="${c.id}" data-code="${escapeHtml(c.code)}" class="btn-coupon-usages btn-secondary flex-1 py-2 px-2 rounded-xl text-xs font-bold transition flex items-center justify-center gap-1 active:scale-95 shadow-sm" title="مصرف‌کنندگان (${formatNumber(usedCount)})" aria-label="مصرف‌کنندگان (${formatNumber(usedCount)})">
                <svg class="w-3.5 h-3.5 t-accent shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z"/></svg>
                <span class="text-[11px] font-bold whitespace-nowrap">مصرف‌کنندگان</span>
              </button>`
            : `<div class="flex-1 card-inset border border-card-border text-slate-400 py-2 px-2 rounded-xl flex items-center justify-center gap-1 cursor-not-allowed select-none shadow-xs" title="فاقد استفاده">
                <svg class="w-3.5 h-3.5 text-slate-500 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z"/></svg>
                <span class="text-[11px] font-bold t-muted whitespace-nowrap">بدون مصرف</span>
              </div>`;

          const toggleBtnHtml = `<button type="button" data-act="adminActions.toggleCoupon" data-args="[${Number(c.id)}, ${Boolean(c.is_active)}]" class="btn-secondary flex-1 py-2 px-2 rounded-xl text-xs font-bold transition flex items-center justify-center gap-1 active:scale-95 shadow-sm ${
            c.is_active ? 'hover:border-amber-500/50' : 'hover:border-emerald-500/50'
          }" title="${c.is_active ? 'غیرفعال‌سازی کد تخفیف' : 'فعال‌سازی کد تخفیف'}" aria-label="${c.is_active ? 'غیرفعال‌سازی کد تخفیف' : 'فعال‌سازی کد تخفیف'}">
            ${c.is_active
              ? '<svg class="w-3.5 h-3.5 t-warn shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 9v6m4-6v6m7-3a9 9 0 11-18 0 9 9 0 0118 0z"/></svg><span class="text-[11px] font-bold t-warn whitespace-nowrap">غیرفعال</span>'
              : '<svg class="w-3.5 h-3.5 t-success shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z"/><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg><span class="text-[11px] font-bold t-success whitespace-nowrap">فعال‌سازی</span>'}
          </button>`;

          const deleteBtnHtml = `<button type="button" data-id="${c.id}" data-code="${escapeHtml(c.code)}" class="btn-delete-coupon btn-secondary flex-1 py-2 px-2 rounded-xl text-xs font-bold transition flex items-center justify-center gap-1 active:scale-95 shadow-sm hover:border-rose-500/50" title="حذف کد تخفیف" aria-label="حذف کد تخفیف">
            <svg class="w-3.5 h-3.5 t-danger shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/></svg>
            <span class="text-[11px] font-bold t-danger whitespace-nowrap">حذف</span>
          </button>`;

          return `
            <div class="coupon-card card rounded-2xl p-4 border border-card-border space-y-3 shadow transition">
              <div class="flex items-center justify-between gap-2 flex-wrap">
                ${discountHtml}
                <div class="flex items-center gap-2" dir="ltr">
                  <button type="button" data-code="${escapeHtml(c.code)}" class="btn-quick-copy-coupon flex items-center cursor-pointer bg-transparent hover:t-accent t-main border-0 p-0 transition active:scale-95" title="کلیک جهت کپی کد تخفیف">
                    <span class="font-sans font-bold text-sm tracking-wider uppercase">${escapeHtml(c.code)}</span>
                  </button>
                  ${statusBadge}
                </div>
              </div>

              <div class="grid grid-cols-3 gap-1.5 text-center text-[10.5px] card-inset p-2.5 rounded-xl font-sans border border-card-border">
                <div>
                  <span class="t-muted block text-[11px] font-sans">دفعات استفاده:</span>
                  <b class="t-main block font-bold font-sans num-bidi" dir="ltr">${maxText}</b>
                </div>
                <div>
                  <span class="t-muted block text-[11px] font-sans">تاریخ انقضا:</span>
                  <b class="t-main truncate block font-bold">${escapeHtml(expiryText)}</b>
                </div>
                <div>
                  <span class="t-muted block text-[11px] font-sans">مهلت باقی‌مانده:</span>
                  ${remainingDaysHtml}
                </div>
              </div>

              <div class="flex gap-2 pt-1 text-[11px]">
                ${usagesBtnHtml}
                ${toggleBtnHtml}
                ${deleteBtnHtml}
              </div>
            </div>
          `;
        }).join('');
      } catch (e) {
        container.innerHTML = '<div class="p-6 text-center t-danger text-xs">خطای شبکه در دریافت کدهای تخفیف</div>';
      }
    },

    async openCouponModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      $('couponModal')?.classList.remove('hidden');
      $('couponModalCode').value = '';
      $('couponModalPercent').value = '20';
      $('couponModalAmount').value = '0';
      $('couponModalMaxUses').value = '0';
      $('couponModalDays').value = '30';
    },

    closeCouponModal() {
      $('couponModal')?.classList.add('hidden');
    },

    async openBatchVoucherModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      $('batchVoucherResultsBox')?.classList.add('hidden');
      $('batchVoucherModal')?.classList.remove('hidden');
    },

    closeBatchVoucherModal() {
      $('batchVoucherModal')?.classList.add('hidden');
    },

    async generateBatchVouchers() {
      const amount = parseInt($('batchVoucherAmount')?.value || '0', 10);
      const count = parseInt($('batchVoucherCount')?.value || '10', 10);
      const prefix = $('batchVoucherPrefix')?.value?.trim() || 'GIFT-';
      const max_uses = parseInt($('batchVoucherMaxUses')?.value || '1', 10);
      const expire_days = parseInt($('batchVoucherExpireDays')?.value || '0', 10);

      if (amount <= 0) {
        if (window.showToast) window.showToast('مبلغ هر کارت شارژ باید بیشتر از صفر باشد.');
        return;
      }

      const btn = $('batchVoucherGenerateBtn');
      if (btn) { btn.disabled = true; btn.innerText = 'در حال تولید...'; }

      try {
        const res = await window.api.batchGenerateVouchers({
          amount,
          count,
          prefix,
          max_uses,
          expire_days,
        });
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ ${res.message}`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          const resultsBox = $('batchVoucherResultsBox');
          const codeArea = $('batchVoucherGeneratedCodes');
          if (resultsBox && codeArea) {
            codeArea.value = (res.codes || []).join('\n');
            resultsBox.classList.remove('hidden');
          }
          this.fetchAdminCoupons();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در تولید کارت شارژ'}`);
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطای شبکه در تولید کارت‌های شارژ');
      } finally {
        if (btn) { btn.disabled = false; btn.innerText = 'تولید و ثبت'; }
      }
    },

    copyBatchCodes() {
      const codeArea = $('batchVoucherGeneratedCodes');
      if (codeArea && codeArea.value) {
        if (typeof copyToClipboard === 'function') {
          copyToClipboard(codeArea.value, '📋 تمام کدها در کلیپ‌بورد کپی شدند.');
        } else if (window.copyToClipboard) {
          window.copyToClipboard(codeArea.value, '📋 تمام کدها در کلیپ‌بورد کپی شدند.');
        }
      }
    },

    async saveCoupon() {
      const code = $('couponModalCode')?.value?.trim();
      const discount_percent = parseInt($('couponModalPercent')?.value || '0', 10);
      const discount_amount = parseInt($('couponModalAmount')?.value || '0', 10);
      const max_uses = parseInt($('couponModalMaxUses')?.value || '0', 10);
      const expires_days = parseInt($('couponModalDays')?.value || '0', 10);

      if (!code) {
        if (window.showToast) window.showToast('کد تخفیف الزامی است.');
        return;
      }

      const saveBtn = $('couponModalSaveBtn');
      if (saveBtn) { saveBtn.disabled = true; saveBtn.innerText = 'در حال ساخت...'; }

      try {
        const payload = { code, discount_percent, discount_amount, max_uses, expires_days, is_active: true };
        const res = await window.api.saveAdminCoupon(payload);
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ ${res.message}`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          this.closeCouponModal();
          this.fetchAdminCoupons();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ساخت کد تخفیف'}`);
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطای شبکه در ساخت کد تخفیف');
      } finally {
        if (saveBtn) { saveBtn.disabled = false; saveBtn.innerText = 'ایجاد کد تخفیف'; }
      }
    },

    async toggleCoupon(id, is_active) {
      try {
        const res = await window.api.toggleAdminCoupon(id, !is_active);
        if (res && res.ok) {
          if (window.showToast) window.showToast('✓ وضعیت کد تخفیف تغییر یافت');
          this.fetchAdminCoupons();
        }
      } catch (e) {}
    },

    async openDeleteCouponModal(id, code) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      this._pendingDeleteCouponId = id;
      const el = $('deleteCouponModalCode');
      if (el) el.innerText = code || '';
      const modal = $('deleteCouponModal');
      if (modal) modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    closeDeleteCouponModal() {
      const modal = $('deleteCouponModal');
      if (modal) modal.classList.add('hidden');
      this._pendingDeleteCouponId = null;
    },

    async executeDeleteCoupon() {
      const id = this._pendingDeleteCouponId;
      if (!id) return;
      const btn = $('confirmDeleteCouponBtn');
      if (btn) btn.disabled = true;
      try {
        const res = await window.api.deleteAdminCoupon(id);
        if (res && res.ok) {
          if (window.showToast) window.showToast('✅ کد تخفیف با موفقیت حذف شد.');
          this.closeDeleteCouponModal();
          this.fetchAdminCoupons();
          if (window.hapticFeedback) window.hapticFeedback('success');
        } else {
          if (window.showToast) window.showToast(res?.error || 'خطا در حذف کد تخفیف');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در برقراری ارتباط با سرور');
      } finally {
        if (btn) btn.disabled = false;
      }
    },

    deleteCoupon(id, code) {
      this.openDeleteCouponModal(id, code);
    },

    async openCouponUsages(coupon_id, code) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const modal = $('couponUsagesModal');
      const subtitle = $('couponUsagesModalSubtitle');
      const list = $('couponUsagesList');
      const countStat = $('couponUsagesCountStat');
      const totalDiscStat = $('couponUsagesTotalDiscountStat');

      if (modal) modal.classList.remove('hidden');
      if (subtitle) subtitle.innerText = `کد تخفیف: ${code}`;
      if (countStat) countStat.innerText = '0 بار';
      if (totalDiscStat) totalDiscStat.innerText = '0 تومان';
      if (list) list.innerHTML = '<div class="p-6 text-center text-xs text-slate-400">در حال دریافت لیست استفاده‌کنندگان...</div>';
      if (window.hapticFeedback) window.hapticFeedback('impact');

      try {
        const res = await window.api.getAdminCouponUsages(coupon_id);
        if (!res || !res.ok) {
          if (list) list.innerHTML = `<div class="p-6 text-center text-xs t-danger">${escapeHtml(res?.error || 'خطا در دریافت لیست')}</div>`;
          return;
        }

        const usages = res.usages || [];
        const totalDiscountGranted = usages.reduce((sum, u) => sum + (Number(u.discount_applied) || 0), 0);

        if (subtitle) {
          subtitle.innerText = `کد: ${res.coupon?.code || code} | تعداد کل استفاده: ${formatNumber(usages.length)} بار`;
        }
        if (countStat) countStat.innerText = `${formatNumber(usages.length)} بار`;
        if (totalDiscStat) totalDiscStat.innerText = `${formatNumber(totalDiscountGranted)} تومان`;

        if (usages.length === 0) {
          list.innerHTML = `
            <div class="bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 text-center t-muted space-y-2">
              <div class="w-12 h-12 rounded-2xl bg-pink-500/15 t-pink flex items-center justify-center mx-auto shadow-sm">
                <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 5v2m0 4v2m0 4v2M5 5a2 2 0 00-2 2v3a2 2 0 110 4v3a2 2 0 002 2h14a2 2 0 002-2v-3a2 2 0 110-4V7a2 2 0 00-2-2H5z"/></svg>
              </div>
              <b class="text-xs text-slate-800 dark:text-slate-300 block">بدون استفاده</b>
              <p class="text-[11px] t-muted">هیچ کاربری هنوز از این کد تخفیف استفاده نکرده است.</p>
            </div>
          `;
          return;
        }

        list.innerHTML = usages.map(u => {
          const hasUsername = Boolean(u.username);
          const displayName = u.full_name || (hasUsername ? `@${u.username}` : `کاربر ${u.telegram_id}`);
          const initial = (displayName.replace('@', '')[0] || 'U').toUpperCase();
          const avatarSrc = u.avatar_url || `/api/user/avatar?user_id=${u.telegram_id}`;
          const dateStr = u.created_at ? new Date(u.created_at).toLocaleDateString('fa-IR', { numberingSystem: 'latn', hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }) : '—';
          const discountStr = u.discount_applied > 0 ? `${formatNumber(u.discount_applied)} تومان` : 'اعمال‌شده';

          return `
            <div class="coupon-usage-card bg-white dark:bg-slate-900/60 rounded-2xl p-3 border border-slate-200 dark:border-slate-700/60 space-y-2.5 shadow-sm hover:border-pink-500/40 transition">
              <!-- Top Row: Order on right, Date on top-left -->
              <div class="flex items-center justify-between border-b border-slate-200 dark:border-slate-800/80 pb-2">
                <div class="flex items-center gap-1.5 min-w-0">
                  ${u.order_id ? `<span class="text-[11px] font-sans t-accent font-medium">سفارش ${u.order_id}</span>` : `<span class="text-[11px] t-muted">ثبت تخفیف</span>`}
                </div>
                <div class="text-[11px] t-muted font-sans flex items-center gap-1" dir="ltr">
                  <svg class="w-3 h-3 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
                  <span>${dateStr}</span>
                </div>
              </div>

              <!-- Main Content: Username & ID on right, Name, Discount & Avatar on left -->
              <div class="flex items-center justify-between gap-3">
                <!-- Right column: Username & Numeric ID -->
                <div class="flex flex-col items-start justify-center gap-0.5 font-sans text-[11px] t-muted flex-shrink-0">
                  ${hasUsername ? `
                    <div class="text-[11px] t-pink font-sans cursor-pointer hover:underline truncate max-w-[130px] leading-tight" dir="ltr" data-copy="@${escapeHtml(u.username)}" data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify(['@' + u.username, 'نام کاربری']))}" title="@${escapeHtml(u.username)}">
                      @${escapeHtml(u.username)}
                    </div>
                  ` : ''}
                  <div class="cursor-pointer hover:text-cyan-500 dark:hover:text-cyan-300 t-muted font-sans leading-tight" dir="ltr" data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify([String(u.telegram_id), 'شناسه عددی']))}" title="شناسه عددی">
                    ${u.telegram_id}
                  </div>
                </div>

                <!-- Left column: Name, Discount & Avatar -->
                <div class="flex items-center gap-2.5 min-w-0 justify-end">
                  <div class="min-w-0 space-y-0.5 text-left">
                    <b class="t-main text-xs font-bold block truncate max-w-[130px] sm:max-w-[160px] cursor-pointer hover:t-pink" data-copy="${escapeHtml(displayName)}" data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify([displayName, 'نام کاربر']))}" title="${escapeHtml(displayName)}">${escapeHtml(displayName)}</b>
                    <div class="flex items-baseline justify-end gap-1 t-success font-bold" dir="rtl">
                      <span class="text-xs font-black font-sans leading-none">${formatNumber(u.discount_applied || 0)}</span>
                      <span class="text-[11px] text-emerald-600/90 dark:text-emerald-500/90 font-sans">تومان</span>
                    </div>
                  </div>
                  <div class="w-10 h-10 rounded-full bg-gradient-to-tr from-pink-600 to-purple-600 text-white font-bold text-xs flex items-center justify-center flex-shrink-0 shadow-sm overflow-hidden relative">
                    <img data-auth-avatar="${escapeHtml(avatarSrc)}" alt="Avatar" class="w-full h-full object-cover hidden" />
                    <span class="font-bold">${escapeHtml(initial)}</span>
                  </div>
                </div>
              </div>
            </div>
          `;
        }).join('');
        if (typeof window.hydrateAuthAvatars === 'function') window.hydrateAuthAvatars(list);
      } catch (err) {
        if (list) list.innerHTML = '<div class="p-6 text-center text-xs t-danger">خطای شبکه در دریافت لیست استفاده‌کنندگان</div>';
      }
    },

    closeCouponUsagesModal() {
      $('couponUsagesModal')?.classList.add('hidden');
    }
  });


  const fetchAdminPlans = () => window.adminActions.fetchAdminPlans();
  const fetchAdminCoupons = () => window.adminActions.fetchAdminCoupons();

  $('openCreatePlanBtn')?.addEventListener('click', () => {
    window.adminActions.openPlanModal();
  });
  $('openCreateCouponBtn')?.addEventListener('click', () => {
    window.adminActions.openCouponModal();
  });


  // Global exports
  window.fetchAdminPlans = fetchAdminPlans;
  window.fetchAdminCoupons = fetchAdminCoupons;
})(window);
