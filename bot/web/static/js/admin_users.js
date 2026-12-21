/**
 * RemnaAdmin Pro - Users Management Module (admin_users.js)
 * User accounts, subscription URL regeneration, sessions, bans, bulk operations and user creation.
 */
(function (window) {
  'use strict';

  const $ = id => document.getElementById(id);
  const api = window.api;
  const tg = window.Telegram?.WebApp;
  const formatNumber = window.formatNumber || (n => String(n));
  const getFlagEmoji = window.getFlagEmoji || (() => '🌐');
  const renderFlagHtml = window.renderFlagHtml || ((c) => escapeHtml(getFlagEmoji(c)));
  const formatDateToJalali = window.formatDateToJalali || (d => d);

  function renderUserCountryFlagsHtml(user) {
    const items = Array.isArray(user?.connected_countries) ? user.connected_countries : [];
    if (!items.length) return '';
    return items.slice(0, 3).map((c) => {
      const code = String(c?.code || '').trim().toUpperCase();
      if (!code) return '';
      const nodeLabel = c?.node ? ` (${String(c.node)})` : '';
      const livePrefix = c?.is_live ? 'متصل به: ' : 'آخرین اتصال: ';
      const titleText = `${livePrefix}${code}${nodeLabel}`;
      const pillCls = c?.is_live
        ? 'bg-transparent border-emerald-500/45'
        : 'bg-transparent border-card-border opacity-85';
      return `<span class="inline-flex items-center justify-center h-[22px] px-1 rounded-md border shrink-0 ${pillCls}" title="${escapeHtml(titleText)}" aria-label="${escapeHtml(titleText)}">${renderFlagHtml(code, 'w-4 h-3 inline-block rounded-[2px] object-cover')}</span>`;
    }).join('');
  }

  function renderAdminUsersCountryChips(countries) {
    const box = $('adminUsersCountryChips');
    if (!box) return;
    const list = Array.isArray(countries) ? countries.filter(c => c && c.code) : [];
    if (!list.length && !currentCountry) {
      box.innerHTML = '';
      box.classList.add('hidden');
      return;
    }
    const items = [...list];
    if (currentCountry && !items.some(c => String(c.code || '').toUpperCase() === currentCountry)) {
      items.unshift({ code: currentCountry, count: 0 });
    }
    const allCls = !currentCountry
      ? 'bg-blue-600 text-white border-blue-500 shadow-sm'
      : 'card-inset t-main hover:t-accent border-[var(--card-border)]';
    const allBtn = `<button type="button" data-act="adminActions.setUsersCountry" data-arg="" class="px-2.5 py-1 rounded-xl font-bold transition flex items-center gap-1 border shrink-0 ${allCls}"><span>همه کشورها</span></button>`;
    const chipBtns = items.map(c => {
      const cc = String(c.code || '').toUpperCase();
      const active = currentCountry === cc;
      const cls = active
        ? 'bg-blue-600 text-white border-blue-500 shadow-sm'
        : 'card-inset t-main hover:t-accent border-[var(--card-border)]';
      const cnt = Number(c.count || 0);
      const cntBadge = cnt > 0 ? `<span class="font-sans num-bidi opacity-85">${formatNumber(cnt)}</span>` : '';
      return `<button type="button" data-act="adminActions.setUsersCountry" data-arg="${escapeHtml(cc)}" class="px-2 py-1 rounded-xl font-bold transition inline-flex items-center gap-1.5 border shrink-0 ${cls}" title="${escapeHtml(cc)}">${renderFlagHtml(cc, 'w-4 h-3 inline-block rounded-[2px] object-cover')}${cntBadge}</button>`;
    }).join('');
    box.innerHTML = allBtn + chipBtns;
    box.classList.remove('hidden');
  }
  const showConfirmModal = (opts) => (window.showConfirmModal || window.adminActions?.showConfirmModal || ((o) => Promise.resolve(window.confirm(o?.message || 'آیا مطمئن هستید؟'))))(opts);
  const showOperationReportModal = (opts) => (window.showOperationReportModal || window.adminActions?.showOperationReportModal || ((o) => { if (window.showToast) window.showToast(o?.title || 'عملیات ثبت شد'); }))(opts);
  window.adminActions = window.adminActions || {};

  let currentPage = 1;
  let currentFilter = 'all';
  let currentSearch = '';
  let currentSort = 'default';
  let currentCountry = '';
  let currentModifyTarget = null;
  let currentHwidTarget = null;
  window.selectedAdminUsers = window.selectedAdminUsers || new Set();
  window.adminUserSelectMode = false;
  let currentSubTarget = null;
  let currentTrialTarget = null;
  let currentProfileTarget = null;

  // --- 5. Users Management ---
  async function fetchAdminUsers(page = 1) {
    currentPage = page;
    const listContainer = $('adminUsersList');
    if (!listContainer) return;
    listContainer.innerHTML = '<div class="p-8 text-center text-xs text-slate-400 lg:col-span-2">در حال دریافت کاربران...</div>';

    try {
      const params = {
        page: page,
        limit: 15,
        filter: currentFilter,
      };
      if (currentSearch) params.q = currentSearch;
      if (currentSort && currentSort !== 'default') params.sort = currentSort;
      if (currentCountry) params.country = currentCountry;

      const res = await window.api.getAdminUsers(params);
      if (!res || !res.ok) {
        listContainer.innerHTML = `<div class="p-6 text-center text-rose-400 text-xs lg:col-span-2">${escapeHtml(res?.error || 'خطا در بارگذاری کاربران')}</div>`;
        return;
      }

      renderAdminUsersCountryChips(res.available_countries || []);
      renderUsersList(res.users || []);

      // Pagination Controls with Dynamic Visibility
      const total = res.total || 0;
      const totalPages = Math.max(1, Math.ceil(total / 15));
      const paginationEl = $('adminUsersPagination');
      const pageInfo = $('adminUsersPageInfo');
      const prevBtn = $('adminUsersPrevBtn');
      const nextBtn = $('adminUsersNextBtn');

      if (paginationEl) {
        if (totalPages > 1) {
          paginationEl.classList.remove('hidden');
        } else {
          paginationEl.classList.add('hidden');
        }
      }

      if (pageInfo) {
        pageInfo.innerText = `صفحه ${formatNumber(page)} از ${formatNumber(totalPages)} (${formatNumber(total)} کاربر)`;
      }
      if (prevBtn) prevBtn.disabled = page <= 1;
      if (nextBtn) nextBtn.disabled = page >= totalPages;
    } catch (err) {
      listContainer.innerHTML = '<div class="p-6 text-center text-rose-400 text-xs">خطای شبکه در دریافت کاربران</div>';
    }
  }

  function renderUsersList(users) {
    window.currentAdminUsersList = users;
    const listContainer = $('adminUsersList');
    if (!listContainer) return;
    if (users.length === 0) {
      listContainer.innerHTML = '<div class="p-8 text-center text-xs text-slate-400 lg:col-span-2">هیچ کاربری با این مشخصات یافت نشد.</div>';
      return;
    }

    listContainer.innerHTML = users.map(u => {
      // Prioritize real full_name; fallback to 'کاربر ID' if missing or starts with @
      const rawName = u.full_name || '';
      const displayName = (rawName && !rawName.startsWith('@')) ? rawName : `کاربر ${u.telegram_id}`;
      const initial = (displayName || String(u.telegram_id))[0].toUpperCase();
      const p = u.panel_account;

      const statusBadge = renderUserStatusBadge(u, { iconOnly: true, outlineOnly: true });

      const pStatusUpper = String(p?.status || '').toUpperCase();
      const isAlreadyAlertStatus = Boolean(u.is_disabled || u.is_expired || u.is_limited || (p && p.exists && pStatusUpper && pStatusUpper !== 'ACTIVE'));
      const isExpiring = !isAlreadyAlertStatus && (u.is_expiring || (p && p.exists && ((p.days_left !== null && p.days_left > 0 && p.days_left <= 3) || (p.remaining_traffic_gb >= 0 && p.remaining_traffic_gb <= 2.0 && p.limit_traffic_gb > 0))));
      const expiringBadgeHtml = isExpiring
        ? `<span class="inline-flex items-center justify-center h-[22px] px-1 rounded-md border border-amber-500/45 text-amber-500 bg-transparent animate-pulse shrink-0" title="هشدار: حجم یا زمان رو به اتمام است" aria-label="رو به اتمام">${uiIcon('warning', 'w-3 h-3 shrink-0')}</span>`
        : '';
      const isBotBlocked = Boolean(u.bot_blocked);
      const botBlockedBadgeHtml = isBotBlocked
        ? `<span class="inline-flex items-center justify-center gap-0.5 h-[22px] px-1.5 rounded-md border border-rose-500/50 text-rose-500 dark:text-rose-400 bg-rose-500/10 text-[10px] font-bold shrink-0" title="کاربر ربات را بلاک کرده است" aria-label="بلاک ربات"><svg class="w-3 h-3 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m5.6 5.6 12.8 12.8"/></svg><span>بلاک</span></span>`
        : '';

      let serviceLineHtml = `
        <div class="bg-transparent p-2.5 rounded-xl border border-dashed border-card-border flex items-center justify-center text-[11px] t-muted gap-1.5">
          <span class="w-1.5 h-1.5 rounded-full bg-slate-500"></span>
          <span>فاقد اشتراک فعال در پنل</span>
        </div>
      `;
      if (p && p.exists) {
        const isUnlimited = !(p.limit_traffic_gb > 0);
        const limitGb = p.limit_traffic_gb || 0;
        const usedGb = p.used_traffic_gb !== undefined && p.used_traffic_gb !== null ? p.used_traffic_gb : 0;
        const remGb = p.remaining_traffic_gb !== undefined && p.remaining_traffic_gb >= 0 
          ? p.remaining_traffic_gb 
          : (limitGb > 0 ? Math.max(0, limitGb - usedGb) : 0);

        let percentUsed = 0;
        if (!isUnlimited && limitGb > 0) {
          percentUsed = Math.min(100, Math.max(0, Math.round((usedGb / limitGb) * 100)));
        }

        let barGradient = 'from-emerald-500 via-teal-400 to-cyan-400';
        let barGlow = 'shadow-[0_0_10px_rgba(52,211,153,0.35)]';
        let badgeColor = 't-success bg-transparent border-emerald-500/30';
        let statusLabel = `${percentUsed}%`;

        if (isUnlimited) {
          barGradient = 'from-blue-500 to-indigo-500';
          barGlow = 'shadow-[0_0_10px_rgba(59,130,246,0.3)]';
          badgeColor = 't-info bg-transparent border-blue-500/30';
          statusLabel = 'ترافیک نامحدود';
          percentUsed = 100;
        } else if (percentUsed >= 90) {
          barGradient = 'from-rose-500 to-red-500';
          barGlow = 'shadow-[0_0_10px_rgba(244,63,94,0.4)]';
          badgeColor = 't-danger bg-transparent border-rose-500/30';
          statusLabel = `${percentUsed}%`;
        } else if (percentUsed >= 70) {
          barGradient = 'from-amber-500 to-orange-400';
          barGlow = 'shadow-[0_0_10px_rgba(245,158,11,0.35)]';
          badgeColor = 't-warn bg-transparent border-amber-500/30';
          statusLabel = `${percentUsed}%`;
        }

        const expireJalali = p.expire_jalali || (p.expire_at && typeof formatDateToJalali === 'function' ? formatDateToJalali(p.expire_at) : '');
        let timeText = 'نامحدود';
        let timeSub = 'بدون انقضا';
        let timeColor = 'text-indigo-600 dark:text-indigo-400';
        let timeBoxBorder = 'border-indigo-500/30';
        let timeBoxBg = 'bg-transparent';

        if (p.days_left !== undefined && p.days_left !== null) {
          if (p.days_left > 3) {
            timeText = `${formatNumber(p.days_left)} روز اعتبار`;
            timeSub = expireJalali ? `تا ${expireJalali}` : 'اعتبار فعال';
            timeColor = 't-success';
            timeBoxBorder = 'border-emerald-500/30';
            timeBoxBg = 'bg-transparent';
          } else if (p.days_left > 0) {
            timeText = `${formatNumber(p.days_left)} روز اعتبار`;
            timeSub = expireJalali ? `تا ${expireJalali}` : 'رو به اتمام';
            timeColor = 't-warn';
            timeBoxBorder = 'border-amber-500/30';
            timeBoxBg = 'bg-transparent';
          } else {
            timeText = 'منقضی شده';
            timeSub = expireJalali ? `تا ${expireJalali}` : 'پایان مهلت';
            timeColor = 't-danger';
            timeBoxBorder = 'border-rose-500/30';
            timeBoxBg = 'bg-transparent';
          }
        }

        const remDisplay = isUnlimited ? 'نامحدود' : fmtTraffic(remGb, { html: false });
        const totalDisplay = isUnlimited ? 'نامحدود' : fmtTraffic(limitGb, { html: false });
        const usedDisplay = fmtTraffic(usedGb, { html: false });

        serviceLineHtml = `
          <div class="bg-transparent rounded-xl p-2.5 border border-card-border space-y-2">
            <!-- Glass Progress Bar & Top Metrics -->
            <div class="space-y-1">
              <div class="flex items-center justify-between text-[11px]">
                <div class="flex items-center gap-1 font-sans t-muted">
                  <span class="t-muted text-[11px] font-sans">مصرف:</span>
                  <span dir="ltr" class="font-bold t-main num-bidi">${usedDisplay}</span>
                  <span class="t-muted font-sans">از</span>
                  <span dir="ltr" class="t-muted font-sans num-bidi">${totalDisplay}</span>
                </div>
                <span class="px-1.5 py-0.5 rounded-md text-[11px] font-sans font-bold border ${badgeColor}">
                  ${statusLabel}
                </span>
              </div>
              <!-- Vercel-Style Glass Track -->
              <div class="w-full h-1.5 rounded-full card-inset border border-card-border overflow-hidden relative" dir="ltr">
                <div class="h-full rounded-full bg-gradient-to-r ${barGradient} ${barGlow} transition-all duration-500" data-style-w="${percentUsed}"></div>
              </div>
            </div>

            <!-- Dual Metric Grid (گرید دوقلو بدون پس‌زمینه) -->
            <div class="grid grid-cols-2 gap-2 text-[11px]">
              <!-- Column 1: Remaining Volume -->
              <div class="bg-transparent rounded-lg p-1.5 border border-card-border flex items-center gap-2">
                <div class="w-7 h-7 rounded-md bg-transparent border border-cyan-500/30 flex items-center justify-center t-accent text-xs shrink-0">
                  ${uiIcon('zap', 'w-4 h-4 t-accent')}
                </div>
                <div class="min-w-0 flex-1 leading-tight">
                  <span class="t-muted text-[11px] block">حجم باقی‌مانده</span>
                  <span dir="ltr" class="font-sans font-bold t-accent truncate block text-[11px]">
                    ${remDisplay}
                  </span>
                </div>
              </div>

              <!-- Column 2: Time & Expiration -->
              <div class="bg-transparent rounded-lg p-1.5 border border-card-border flex items-center gap-2">
                <div class="w-7 h-7 rounded-md bg-transparent border ${timeBoxBorder} flex items-center justify-center ${timeColor} text-xs shrink-0">
                  ${uiIcon('clock', `w-4 h-4 ${timeColor}`)}
                </div>
                <div class="min-w-0 flex-1 leading-tight">
                  <span class="t-muted text-[11px] block truncate" title="${escapeHtml(timeSub)}">${escapeHtml(timeSub)}</span>
                  <span class="font-bold ${timeColor} truncate block text-[11px]">
                    ${escapeHtml(timeText)}
                  </span>
                </div>
              </div>
            </div>
          </div>
        `;
      }

      const avatarSrc = u.avatar_url || `/api/user/avatar?user_id=${u.telegram_id}`;

      const isSelected = window.selectedAdminUsers.has(u.telegram_id) || window.selectedAdminUsers.has(String(u.telegram_id));
      const checkboxHtml = `
        <div class="flex-shrink-0 ${window.adminUserSelectMode ? '' : 'hidden'} user-select-checkbox-wrap" data-stop="1">
          <input type="checkbox" ${isSelected ? 'checked' : ''} data-change="adminActions.toggleUserSelect" data-arg="${escapeHtml(String(u.telegram_id))}" class="w-4 h-4 rounded text-teal-600 bg-surface-inner border-card-border focus:ring-teal-500 cursor-pointer" />
        </div>
      `;

      const partnerSummary = u.partner_summary || null;
      const hasAffiliateStats = Boolean(
        partnerSummary && (Number(partnerSummary.invites_count || 0) > 0 || Number(partnerSummary.earned_commission || 0) > 0)
      );
      const resellerBadgeHtml = u.is_reseller
        ? `<span class="px-1.5 py-0.5 rounded-md text-[10px] font-bold bg-transparent text-purple-600 dark:text-purple-400 border border-purple-500/40 inline-flex items-center gap-1 shrink-0" dir="rtl" title="همکار فروش با تخفیف عمده"><span>🤝</span><span>همکار فروش</span>${Number(u.reseller_discount_pct || 0) > 0 ? `<span dir="ltr" class="font-sans num-bidi">%${Number(u.reseller_discount_pct || 0)}</span>` : ''}</span>`
        : '';
      const partnerBadgeHtml = hasAffiliateStats
        ? `<span class="px-1.5 py-0.5 rounded-md text-[10px] font-bold bg-transparent text-emerald-600 dark:text-emerald-400 border border-emerald-500/40 inline-flex items-center gap-1 shrink-0" dir="rtl" title="دعوت: ${formatNumber(partnerSummary.invites_count || 0)} | پورسانت کل: ${formatNumber(partnerSummary.earned_commission || 0)} تومان"><span>${escapeHtml(partnerSummary.tier_icon || '🤝')}</span><span>${escapeHtml(partnerSummary.tier_name || 'معرف')}</span><span dir="ltr" class="font-sans num-bidi">%${Number(partnerSummary.effective_commission_percent || 0)}</span></span>`
        : '';

      return `
        <div class="card rounded-2xl p-3.5 border ${isSelected ? 'border-teal-500/80 shadow-[0_0_12px_rgba(20,184,166,0.2)]' : 'border-card-border'} space-y-2.5 shadow transition relative">
          <div class="flex items-center justify-between gap-3">
            <!-- Right: Wallet Balance (Number on top, small تومان underneath) -->
            <div class="text-right flex-shrink-0">
              <div class="flex flex-col items-center justify-center text-center leading-tight min-w-[50px]" title="موجودی کیف پول کاربر">
                <span class="text-xs font-sans font-bold text-emerald-600 dark:text-emerald-400 num-bidi" dir="ltr">
                  ${formatNumber(u.wallet_balance || 0)}
                </span>
                <span class="text-[11px] font-sans text-emerald-600/80 dark:text-emerald-400/80 -mt-0.5">تومان</span>
              </div>
            </div>

            <!-- Left: Checkbox + Avatar + Profile Name + Status Badge -->
            <div class="flex items-center gap-2.5 min-w-0 cursor-pointer group select-none" dir="ltr" data-act="_openUserOrSelect" data-arg="${escapeHtml(String(u.telegram_id))}" title="مشاهده شناسنامه و پروفایل کاربر">
              ${checkboxHtml}
              <!-- User Profile Avatar with Online/Offline indicator badge (long-press for enlarged preview) -->
              <div class="admin-user-avatar-trigger relative flex-shrink-0 select-none active:scale-95 transition"
                   data-avatar-uid="${escapeHtml(String(u.telegram_id || ''))}"
                   data-avatar-url="${escapeHtml(avatarSrc)}"
                   data-avatar-name="${escapeHtml(displayName)}"
                   data-avatar-username="${escapeHtml(u.username ? `@${String(u.username).replace(/^@+/, '')}` : '')}"
                   data-avatar-initial="${escapeHtml(initial)}"
                   title="نگه‌داشتن برای بزرگنمایی عکس پروفایل">
                <div class="w-10 h-10 rounded-full bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center font-bold text-white text-xs shadow ring-2 ${isBotBlocked ? 'ring-rose-500/65' : 'ring-cyan-500/20'} overflow-hidden transition">
                  <img data-auth-avatar="${escapeHtml(avatarSrc)}" alt="Avatar" class="w-full h-full object-cover hidden pointer-events-none" />
                  <span class="font-bold pointer-events-none">${escapeHtml(initial)}</span>
                </div>
                <!-- Online / Offline / Bot-Blocked Indicator Badge -->
                ${u.is_online ? `
                  <span class="absolute bottom-0 right-0 w-3 h-3 flex items-center justify-center pointer-events-none" title="آنلاین (متصل به سرور)">
                    <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                    <span class="relative inline-flex rounded-full w-2.5 h-2.5 bg-emerald-500 border-2 border-[var(--card-bg)]"></span>
                  </span>
                ` : (isBotBlocked ? `
                  <span class="absolute bottom-0 right-0 w-3.5 h-3.5 rounded-full border-2 border-[var(--card-bg)] bg-rose-500 flex items-center justify-center text-white pointer-events-none" title="کاربر ربات را بلاک کرده است">
                    <svg class="w-2 h-2" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round"><line x1="6" y1="6" x2="18" y2="18"/></svg>
                  </span>
                ` : `
                  <span class="absolute bottom-0 right-0 w-3 h-3 rounded-full border-2 border-[var(--card-bg)] bg-slate-400 dark:bg-slate-500" title="آفلاین"></span>
                `)}
                ${(u.is_online && isBotBlocked) ? `
                  <span class="absolute bottom-0 left-0 w-3.5 h-3.5 rounded-full border-2 border-[var(--card-bg)] bg-rose-500 flex items-center justify-center text-white pointer-events-none" title="کاربر ربات را بلاک کرده است">
                    <svg class="w-2 h-2" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round"><line x1="6" y1="6" x2="18" y2="18"/></svg>
                  </span>
                ` : ''}
              </div>

              <!-- Name and Status Badge side-by-side -->
              <div class="min-w-0 flex-1 text-left">
                <div class="flex items-center gap-1.5 min-w-0 flex-wrap">
                  <span class="text-xs font-bold t-main truncate max-w-[120px] sm:max-w-[160px] group-hover:t-accent transition font-sans bidi-isolate" dir="ltr">
                    ${escapeHtml(displayName)}
                  </span>
                  <span class="flex items-center gap-1 shrink-0" dir="rtl">${statusBadge}${expiringBadgeHtml}${botBlockedBadgeHtml}</span>
                  <span class="flex items-center gap-1 shrink-0" dir="ltr">${renderUserCountryFlagsHtml(u)}</span>
                  ${resellerBadgeHtml}
                  ${partnerBadgeHtml}
                </div>
              </div>
            </div>
          </div>

          <!-- Structured Service Metrics -->
          ${serviceLineHtml}

          <!-- Quick Action Buttons: 3x2 Symmetric Grid -->
          <div class="space-y-1.5 pt-1">
            <div class="grid grid-cols-3 gap-1.5 text-center text-[11px]">
              <button type="button" class="bg-transparent hover:bg-cyan-500/10 t-accent border border-cyan-500/30 hover:border-cyan-400/60 py-1.5 px-1 rounded-xl transition active:scale-95 font-medium flex items-center justify-center gap-1 min-w-0" data-action="sub" data-tgid="${u.telegram_id}" data-name="${escapeHtml(displayName)}" data-suburl="${escapeHtml(p?.subscription_url || '')}" data-act="adminActions.openSubModal" data-args="${escapeHtml(JSON.stringify([String(u.telegram_id), displayName, String(p?.subscription_url || '')]))}" title="لینک سابسکریپشن">
                ${uiIcon('link', 'w-3.5 h-3.5 shrink-0')}
                <span class="truncate">لینک ساب</span>
              </button>
              <button type="button" class="bg-transparent hover:bg-blue-500/10 text-blue-500 dark:text-blue-400 border border-blue-500/30 hover:border-blue-400/60 py-1.5 px-1 rounded-xl transition active:scale-95 font-medium flex items-center justify-center gap-1 min-w-0" data-action="modify" data-tgid="${u.telegram_id}" data-username="${escapeHtml(u.username || '')}" data-name="${escapeHtml(displayName)}" data-act="adminActions.openModifyUser" data-args="${escapeHtml(JSON.stringify([String(u.telegram_id), String(u.username || ''), displayName]))}" title="افزایش حجم یا تمدید زمان">
                ${uiIcon('settings', 'w-3.5 h-3.5 shrink-0')}
                <span class="truncate">حجم و تمدید</span>
              </button>
              <button type="button" class="bg-transparent hover:bg-emerald-500/10 t-success border border-emerald-500/30 hover:border-emerald-400/60 py-1.5 px-1 rounded-xl transition active:scale-95 font-medium flex items-center justify-center gap-1 min-w-0" data-action="wallet" data-tgid="${u.telegram_id}" data-name="${escapeHtml(displayName)}" data-act="adminActions.openWalletModal" data-args="${escapeHtml(JSON.stringify([String(u.telegram_id), displayName]))}" title="شارژ یا کسر موجودی">
                ${uiIcon('wallet', 'w-3.5 h-3.5 shrink-0')}
                <span class="truncate">موجودی</span>
              </button>
            </div>
            <div class="grid grid-cols-3 gap-1.5 text-center text-[11px]">
              <button type="button" class="bg-transparent hover:bg-teal-500/10 text-teal-600 dark:text-teal-400 border border-teal-500/30 hover:border-teal-400/60 py-1.5 px-1 rounded-xl transition active:scale-95 font-medium flex items-center justify-center gap-1 min-w-0" data-action="hwid" data-tgid="${u.telegram_id}" data-name="${escapeHtml(displayName)}" data-act="adminActions.openHwidModal" data-args="${escapeHtml(JSON.stringify([String(u.telegram_id), displayName]))}" title="دستگاه‌های فعال و نشست‌ها">
                ${uiIcon('desktop', 'w-3.5 h-3.5 shrink-0')}
                <span class="truncate">دستگاه‌ها</span>
              </button>
              <button type="button" class="${u.is_banned ? 't-success border-emerald-500/30 hover:border-emerald-400/60 hover:bg-emerald-500/10' : 't-danger border-rose-500/30 hover:border-rose-400/60 hover:bg-rose-500/10'} bg-transparent border py-1.5 px-1 rounded-xl transition active:scale-95 font-medium flex items-center justify-center gap-1 min-w-0" data-act="adminActions.toggleBan" data-args="[${Number(u.telegram_id)}, ${Boolean(u.is_banned)}]">
                ${u.is_banned ? `${uiIcon('check', 'w-3.5 h-3.5 shrink-0')}<span class="truncate">آزاد</span>` : `${uiIcon('ban', 'w-3.5 h-3.5 shrink-0')}<span class="truncate">مسدود</span>`}
              </button>
              <button type="button" class="bg-transparent hover:bg-rose-500/15 t-danger border border-rose-500/35 hover:border-rose-400/70 py-1.5 px-1 rounded-xl transition active:scale-95 font-medium flex items-center justify-center gap-1 min-w-0" data-act="adminActions.deleteSingleUser" data-args="${escapeHtml(JSON.stringify([String(u.telegram_id), displayName]))}" title="حذف کامل کاربر">
                ${uiIcon('trash', 'w-3.5 h-3.5 shrink-0')}
                <span class="truncate">حذف</span>
              </button>
            </div>
          </div>
        </div>
      `;
    }).join('');
    if (typeof window.hydrateAuthAvatars === 'function') window.hydrateAuthAvatars(listContainer);
    _bindAdminAvatarLongPress(listContainer);
  }

  let _avatarLongPressTimer = null;
  let _avatarPressStartX = 0;
  let _avatarPressStartY = 0;
  let _suppressNextAvatarClick = false;

  function _clearAvatarLongPress() {
    if (_avatarLongPressTimer) {
      clearTimeout(_avatarLongPressTimer);
      _avatarLongPressTimer = null;
    }
  }

  function _bindAdminAvatarLongPress(listContainer) {
    if (!listContainer || listContainer.dataset.avatarLongPressBound === '1') return;
    listContainer.dataset.avatarLongPressBound = '1';

    listContainer.addEventListener('pointerdown', (e) => {
      const target = e.target.closest?.('.admin-user-avatar-trigger');
      if (!target) return;
      _avatarPressStartX = e.clientX || 0;
      _avatarPressStartY = e.clientY || 0;
      _clearAvatarLongPress();
      _avatarLongPressTimer = setTimeout(() => {
        _avatarLongPressTimer = null;
        _suppressNextAvatarClick = true;
        const loadedImg = target.querySelector('img[data-auth-avatar]');
        const cachedSrc = (loadedImg && !loadedImg.classList.contains('hidden') && loadedImg.src) ? loadedImg.src : '';
        window.adminActions?.openAdminAvatarPreview?.({
          uid: target.dataset.avatarUid || '',
          avatarUrl: target.dataset.avatarUrl || '',
          cachedSrc,
          name: target.dataset.avatarName || '',
          username: target.dataset.avatarUsername || '',
          initial: target.dataset.avatarInitial || 'U',
        });
        window.hapticFeedback?.('medium');
      }, 420);
    }, { passive: true });

    listContainer.addEventListener('pointermove', (e) => {
      if (!_avatarLongPressTimer) return;
      const dx = Math.abs((e.clientX || 0) - _avatarPressStartX);
      const dy = Math.abs((e.clientY || 0) - _avatarPressStartY);
      if (dx > 10 || dy > 10) _clearAvatarLongPress();
    }, { passive: true });

    ['pointerup', 'pointercancel', 'pointerleave'].forEach((evt) => {
      listContainer.addEventListener(evt, _clearAvatarLongPress, { passive: true });
    });

    listContainer.addEventListener('contextmenu', (e) => {
      if (e.target.closest?.('.admin-user-avatar-trigger')) {
        e.preventDefault();
      }
    });

    listContainer.addEventListener('click', (e) => {
      if (_suppressNextAvatarClick) {
        _suppressNextAvatarClick = false;
        e.preventDefault();
        e.stopPropagation();
      }
    }, true);

    const _closeAdminAvatarOnEsc = () => {
      const preview = $('adminAvatarPreviewModal');
      if (preview && !preview.classList.contains('hidden')) {
        window.adminActions?.closeAdminAvatarPreview?.();
        return true;
      }
      return false;
    };
    if (typeof window.registerEscapeHandler === 'function') {
      window.registerEscapeHandler('adminAvatarPreview', _closeAdminAvatarOnEsc, { priority: 100 });
    } else if (document.documentElement && document.documentElement.dataset.adminAvatarEscBound !== '1') {
      document.documentElement.dataset.adminAvatarEscBound = '1';
      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && _closeAdminAvatarOnEsc()) e.stopPropagation();
      }, true);
    }
  }

  // Search input debounce
  let searchDebounce = null;
  const userSearchInput = $('userSearchInput');
  const userSearchClear = $('userSearchClear');

  userSearchInput?.addEventListener('input', (e) => {
    const val = e.target.value.trim();
    if (userSearchClear) userSearchClear.classList.toggle('hidden', !val);
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      currentSearch = val;
      fetchAdminUsers(1);
    }, 320);
  });

  userSearchClear?.addEventListener('click', () => {
    if (userSearchInput) userSearchInput.value = '';
    userSearchClear.classList.add('hidden');
    currentSearch = '';
    fetchAdminUsers(1);
  });

  // User Filter buttons
  document.querySelectorAll('.user-filter-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.user-filter-btn').forEach(b => {
        b.className = 'user-filter-btn px-2.5 py-1 rounded-xl card-inset t-muted hover:t-main font-bold transition flex items-center gap-1 border border-[var(--card-border)]';
      });
      btn.className = 'user-filter-btn px-2.5 py-1 rounded-xl bg-blue-600 text-white font-bold transition flex items-center gap-1 border border-blue-500 shadow-sm';
      currentFilter = btn.getAttribute('data-filter') || 'all';
      fetchAdminUsers(1);
      if (window.hapticFeedback) window.hapticFeedback('impact');
    });
  });

  // Icon-only Pagination Handlers
  $('adminUsersPrevBtn')?.addEventListener('click', () => {
    if (currentPage > 1) {
      fetchAdminUsers(currentPage - 1);
      if (window.hapticFeedback) window.hapticFeedback('impact');
    }
  });

  $('adminUsersNextBtn')?.addEventListener('click', () => {
    fetchAdminUsers(currentPage + 1);
    if (window.hapticFeedback) window.hapticFeedback('impact');
  });


  // User Actions
  Object.assign(window.adminActions, {
    setUsersCountry(countryCode = '') {
      const next = String(countryCode || '').trim().toUpperCase();
      currentCountry = currentCountry === next ? '' : next;
      fetchAdminUsers(1);
      if (window.hapticFeedback) window.hapticFeedback('impact');
    },
// Unified Modify User (Volume & Duration)
    async openModifyUser(telegram_id, username = '', name = '') {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      currentModifyTarget = { telegram_id, username, name };
      const modal = $('modifyUserModal');
      const dispEl = $('modifyModalUserDisplay');
      const trInput = $('modifyModalTraffic');
      const daysInput = $('modifyModalDays');

      if (modal) modal.classList.remove('hidden');
      const handle = username ? `@${username}` : (name || `کاربر ${telegram_id}`);
      if (dispEl) dispEl.innerText = `${handle} - ${telegram_id}`;
      if (trInput) trInput.value = '';
      if (daysInput) daysInput.value = '';
      trInput?.focus();
      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    setModifyTraffic(gb) {
      const trInput = $('modifyModalTraffic');
      if (trInput) {
        const cur = parseFloat(trInput.value) || 0;
        trInput.value = (cur + gb);
      }
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    setModifyDays(days) {
      const daysInput = $('modifyModalDays');
      if (daysInput) {
        const cur = parseInt(daysInput.value, 10) || 0;
        daysInput.value = (cur + days);
      }
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    closeModifyModal() {
      const modal = $('modifyUserModal');
      if (modal) modal.classList.add('hidden');
      currentModifyTarget = null;
    },

async applyUserModification() {
      if (!currentModifyTarget) return;
      const trafficGb = parseFloat($('modifyModalTraffic')?.value || 0);
      const days = parseInt($('modifyModalDays')?.value || 0, 10);

      const validTraffic = !isNaN(trafficGb) && trafficGb > 0 ? trafficGb : 0;
      const validDays = !isNaN(days) && days > 0 ? days : 0;

      if (validTraffic <= 0 && validDays <= 0) {
        if (window.showToast) window.showToast('لطفاً حداقل یکی از مقادیر حجم یا روز را وارد کنید.');
        return;
      }

      const submitBtn = $('modifyModalSubmitBtn');
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerText = 'در حال ثبت...';
      }
      try {
        const res = await window.api.modifyUser(
          currentModifyTarget.telegram_id,
          { traffic_gb: validTraffic, days: validDays }
        );
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ ${res.message || 'عملیات با موفقیت اعمال شد'}`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          this.closeModifyModal();
          fetchAdminUsers(currentPage);
          if (window.syncAdminOverview) window.syncAdminOverview();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ثبت تغییرات'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطای شبکه در ارتباط با سرور.');
      } finally {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.innerHTML = '<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg><span>ثبت تغییرات سرویس</span>';
        }
      }
    },

    async openTrialModal(telegram_id, username = '', name = '') {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      currentTrialTarget = { telegram_id, username, name };
      const nameEl = $('trialModalUserName');
      if (nameEl) nameEl.innerText = name || (username ? `@${username}` : `کاربر ${telegram_id}`);
      const idEl = $('trialModalUserId');
      if (idEl) idEl.innerText = `#${telegram_id}`;
      $('trialModal')?.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    closeTrialModal() {
      $('trialModal')?.classList.add('hidden');
      currentTrialTarget = null;
    },

    async confirmResetTrial() {
      if (!currentTrialTarget) return;
      const { telegram_id, name } = currentTrialTarget;
      const btn = $('confirmTrialResetBtn');
      if (btn) {
        btn.disabled = true;
        btn.innerText = 'در حال فعال‌سازی...';
      }
      try {
        const res = await window.api.resetUserTrial(telegram_id);
        if (res && res.ok) {
          this.closeTrialModal();
          showOperationReportModal({
            title: 'گزارش فعال‌سازی مجدد تست',
            subtitle: 'محدودیت دریافت اکانت تست برای کاربر برداشته شد',
            iconType: 'purple',
            items: [
              { label: 'کاربر منتخب', value: name },
              { label: 'شناسه تلگرام', value: `#${telegram_id}`, dir: 'ltr' },
              { label: 'وضعیت جدید', value: 'مجاز به دریافت تست رایگان', color: 'text-purple-400' },
              { label: 'نتیجه عملیات', value: res.message || 'اکانت تست با موفقیت ریست شد و کاربر می‌تواند از ربات تست دریافت کند.' },
            ]
          });
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در فعال‌سازی تست'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در برقراری ارتباط');
      } finally {
        if (btn) {
          btn.disabled = false;
          btn.innerHTML = '<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg><span>تایید و فعال‌سازی مجدد تست</span>';
        }
      }
    },

    resetTrial(telegram_id, name) {
      this.openTrialModal(telegram_id, name);
    },

    async killSessions(telegram_id, name) {
      const ok = await showConfirmModal({
        title: 'قطع تمامی اتصالات',
        message: `آیا از قطع کامل تمامی نشست‌ها و اتصالات دستگاه‌های کاربر ${name} اطمینان دارید؟`,
        confirmText: 'قطع اتصالات کاربر',
        isDanger: true,
      });
      if (!ok) return;

      try {
        const res = await window.api.killUserSessions(telegram_id);
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ تعداد ${formatNumber(res.killed_devices || 0)} نشست فعال قطع شدند.`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          if (window.syncAdminOverview) window.syncAdminOverview();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در قطع نشست‌ها'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در ارتباط با سرور');
      }
    },

    async toggleBan(telegram_id, isBanned) {
      const actionText = isBanned ? 'رفع مسدودیت' : 'مسدود کردن';
      const ok = await showConfirmModal({
        title: `${actionText} کاربر`,
        message: `آیا از ${actionText} این کاربر اطمینان دارید؟`,
        confirmText: `بله، ${actionText}`,
        isDanger: !isBanned,
      });
      if (!ok) return;

      try {
        const res = await window.api.toggleUserBan(telegram_id, !isBanned);
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ کاربر با موفقیت ${res.banned ? 'مسدود' : 'آزاد'} شد.`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          fetchAdminUsers(currentPage);
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در تغییر وضعیت کاربر'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در برقراری ارتباط');
      }
    },

// --- User Profile Modal ---
    async openUserProfileModal(telegram_id) {
      const user = (window.currentAdminUsersList || []).find(x => String(x.telegram_id) === String(telegram_id));
      if (!user) {
        if (window.showToast) window.showToast('اطلاعات کاربر یافت نشد.');
        return;
      }
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      currentProfileTarget = user;

      const rawName = user.full_name || '';
      const displayName = (rawName && !rawName.startsWith('@')) ? rawName : (user.username ? ('@' + user.username) : `کاربر ${user.telegram_id}`);
      const initial = (displayName || String(user.telegram_id))[0].toUpperCase();

      // Avatar & Initial
      const avatarImg = $('userProfModalAvatar');
      const initialSpan = $('userProfModalInitial');
      if (avatarImg && initialSpan) {
        initialSpan.innerText = initial;
        if (typeof window.loadAvatarWithFallback === 'function') {
          window.loadAvatarWithFallback(avatarImg, initialSpan, null, user.telegram_id, user.avatar_url || '');
        } else {
          avatarImg.classList.add('hidden');
          initialSpan.classList.remove('hidden');
        }
      }

      // Name & Online Dot
      const nameElem = $('userProfModalFullName');
      if (nameElem) nameElem.innerText = displayName;

      const onlineDot = $('userProfModalOnlineDot');
      if (onlineDot) {
        if (user.is_online) onlineDot.classList.remove('hidden');
        else onlineDot.classList.add('hidden');
      }

      // Status Badge (Unified SSOT, icon-only)
      const statusBadge = renderUserStatusBadge(user, { iconOnly: true, outlineOnly: true });
      const modalBlockedPill = user.bot_blocked
        ? '<span class="inline-flex items-center gap-0.5 h-[22px] px-1.5 rounded-md border border-rose-500/50 text-rose-500 dark:text-rose-400 bg-rose-500/10 text-[10px] font-bold shrink-0" title="کاربر ربات را بلاک کرده است"><svg class="w-3 h-3 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m5.6 5.6 12.8 12.8"/></svg><span>بلاک ربات</span></span>'
        : '';
      const statusBadgeElem = $('userProfModalStatusBadge');
      if (statusBadgeElem) {
        const combinedStatus = `${statusBadge}${modalBlockedPill}`;
        statusBadgeElem.innerHTML = combinedStatus;
        statusBadgeElem.classList.toggle('hidden', !combinedStatus);
      }

      const expBadgeElem = $('userProfModalExpiringBadge');
      if (expBadgeElem) {
        const upStatus = String(user.panel_account?.status || '').toUpperCase();
        const alreadyAlertSt = Boolean(user.is_disabled || user.is_expired || user.is_limited || (upStatus && upStatus !== 'ACTIVE'));
        const showExp = Boolean(user.is_expiring && !alreadyAlertSt);
        expBadgeElem.innerHTML = showExp
          ? `<span class="badge badge-warn !px-1.5 !py-1 inline-flex items-center justify-center animate-pulse shrink-0" title="هشدار: حجم یا زمان رو به اتمام است" aria-label="رو به اتمام">${uiIcon('warning', 'w-3 h-3 shrink-0')}</span>`
          : '';
        expBadgeElem.classList.toggle('hidden', !showExp);
      }
      const countryFlagsElem = $('userProfModalCountryFlags');
      if (countryFlagsElem) {
        const flagsHtml = renderUserCountryFlagsHtml(user);
        countryFlagsElem.innerHTML = flagsHtml;
        countryFlagsElem.classList.toggle('hidden', !flagsHtml);
      }

      // Username
      const uNameElem = $('userProfModalUsername');
      const tgLinkBtn = $('userProfModalTgLinkBtn');
      const copyUNameBtn = $('userProfModalCopyUsernameBtn');
      if (user.username) {
        if (uNameElem) uNameElem.innerText = '@' + user.username;
        if (tgLinkBtn) {
          tgLinkBtn.classList.remove('hidden');
          tgLinkBtn.onclick = () => (window.openExternalUrl ? window.openExternalUrl(`https://t.me/${encodeURIComponent(user.username)}`) : window.open(`https://t.me/${encodeURIComponent(user.username)}`, '_blank', 'noopener,noreferrer'));
        }
        if (copyUNameBtn) {
          copyUNameBtn.classList.remove('hidden');
          copyUNameBtn.onclick = () => window.adminActions.quickCopy('@' + user.username, 'نام کاربری');
        }
      } else {
        if (uNameElem) uNameElem.innerText = 'ندارد';
        if (tgLinkBtn) tgLinkBtn.classList.add('hidden');
        if (copyUNameBtn) copyUNameBtn.classList.add('hidden');
      }

      // Telegram ID
      const idElem = $('userProfModalId');
      if (idElem) idElem.innerText = String(user.telegram_id);
      const tgIdLinkBtn = $('userProfModalTgIdLinkBtn');
      if (tgIdLinkBtn) tgIdLinkBtn.onclick = () => (window.openExternalUrl ? window.openExternalUrl(`tg://user?id=${encodeURIComponent(user.telegram_id)}`) : window.open(`tg://user?id=${encodeURIComponent(user.telegram_id)}`, '_blank', 'noopener,noreferrer'));
      const copyIdBtn = $('userProfModalCopyIdBtn');
      if (copyIdBtn) copyIdBtn.onclick = () => window.adminActions.quickCopy(String(user.telegram_id), 'شناسه عددی');

      // Phone
      const phoneElem = $('userProfModalPhone');
      const callBtn = $('userProfModalCallBtn');
      const copyPhoneBtn = $('userProfModalCopyPhoneBtn');
      if (user.phone_number) {
        if (phoneElem) phoneElem.innerText = user.phone_number;
        if (callBtn) {
          callBtn.href = `tel:${user.phone_number}`;
          callBtn.classList.remove('hidden');
        }
        if (copyPhoneBtn) {
          copyPhoneBtn.classList.remove('hidden');
          copyPhoneBtn.onclick = () => window.adminActions.quickCopy(user.phone_number, 'شماره تماس');
        }
      } else {
        if (phoneElem) phoneElem.innerText = 'ثبت نشده';
        if (callBtn) callBtn.classList.add('hidden');
        if (copyPhoneBtn) copyPhoneBtn.classList.add('hidden');
      }

      // Email
      const emailElem = $('userProfModalEmail');
      const copyEmailBtn = $('userProfModalCopyEmailBtn');
      const cleanEmail = String(user.email || '').trim();
      if (cleanEmail) {
        if (emailElem) {
          emailElem.innerText = cleanEmail;
          emailElem.classList.add('t-accent');
          emailElem.classList.remove('t-muted');
        }
        if (copyEmailBtn) {
          copyEmailBtn.classList.remove('hidden');
          copyEmailBtn.onclick = () => window.adminActions.quickCopy(cleanEmail, 'ایمیل');
        }
      } else {
        if (emailElem) {
          emailElem.innerText = 'ثبت نشده';
          emailElem.classList.remove('t-accent');
          emailElem.classList.add('t-muted');
        }
        if (copyEmailBtn) copyEmailBtn.classList.add('hidden');
      }

      // Birthday
      const bdayElem = $('userProfModalBirthday');
      if (bdayElem) bdayElem.innerText = user.birth_date ? toEnglishDigits(user.birth_date) : 'ثبت نشده';

      // Wallet
      const walletElem = $('userProfModalWallet');
      if (walletElem) walletElem.innerText = `${formatNumber(user.wallet_balance || 0)} تومان`;

      // Created At
      const createdElem = $('userProfModalCreatedAt');
      if (createdElem) createdElem.innerText = user.created_at_jalali ? user.created_at_jalali : (user.created_at ? user.created_at.slice(0, 10) : 'نامشخص');

      // Reseller & Partner tier badges
      const resBadge = $('userProfModalResellerBadge');
      if (resBadge) {
        if (user.is_reseller) {
          const pct = Number(user.reseller_discount_pct || 0);
          const rIc = typeof window.uiIcon === 'function' ? window.uiIcon('users', 'w-3 h-3 shrink-0') : '🤝';
          resBadge.innerHTML = `<span class="inline-flex items-center gap-1" dir="rtl">${rIc}<span>همکار فروش</span>${pct > 0 ? `<span dir="ltr" class="font-sans num-bidi">(%${pct})</span>` : ''}</span>`;
          resBadge.classList.remove('hidden');
        } else {
          resBadge.classList.add('hidden');
        }
      }
      const partnerBadge = $('userProfModalPartnerBadge');
      if (partnerBadge) {
        const ps = user.partner_summary;
        if (ps && (Number(ps.invites_count || 0) > 0 || Number(ps.earned_commission || 0) > 0)) {
          const tierTxt = ps.tier_name ? `${ps.tier_name}` : 'معرف';
          const invTxt = formatNumber(ps.invites_count || 0);
          const commTxt = formatNumber(ps.earned_commission || 0);
          partnerBadge.innerHTML = `<span>${escapeHtml(ps.tier_icon || '🤝')}</span><span>${escapeHtml(tierTxt)}</span><span dir="ltr" class="font-sans num-bidi">${Number(ps.effective_commission_percent || 0)}%</span><span dir="rtl">(<span dir="ltr" class="num-bidi">${invTxt}</span> دعوت · <span dir="ltr" class="num-bidi">${commTxt}</span> ت)</span>`;
          partnerBadge.classList.remove('hidden');
        } else {
          partnerBadge.classList.add('hidden');
        }
      }

      // Quick Chat Button
      const chatBtn = $('userProfModalQuickChatBtn');
      if (chatBtn) {
        if (user.username) {
          chatBtn.onclick = () => (window.openExternalUrl ? window.openExternalUrl(`https://t.me/${encodeURIComponent(user.username)}`) : window.open(`https://t.me/${encodeURIComponent(user.username)}`, '_blank', 'noopener,noreferrer'));
        } else {
          chatBtn.onclick = () => (window.openExternalUrl ? window.openExternalUrl(`tg://user?id=${encodeURIComponent(user.telegram_id)}`) : window.open(`tg://user?id=${encodeURIComponent(user.telegram_id)}`, '_blank', 'noopener,noreferrer'));
        }
      }

      // Panel Service Summary inside User Profile Modal
      const pAcc = user.panel_account;
      const pNameEl = $('userProfModalPanelUsername');
      const noSrvEl = $('userProfModalNoService');
      const srvDetEl = $('userProfModalServiceDetails');
      const srvUseEl = $('userProfModalServiceUsage');
      const srvExpEl = $('userProfModalServiceExpiry');
      const srvBarEl = $('userProfModalServiceBar');
      if (pAcc && pAcc.exists) {
        if (pNameEl) pNameEl.textContent = pAcc.username || pAcc.status || 'ACTIVE';
        noSrvEl?.classList.add('hidden');
        srvDetEl?.classList.remove('hidden');
        const limGb = Number(pAcc.limit_traffic_gb || 0);
        const usedGb = Number(pAcc.used_traffic_gb || 0);
        const isUnl = !(limGb > 0);
        const pct = isUnl ? 100 : Math.min(100, Math.max(0, Math.round((usedGb / limGb) * 100)));
        if (srvUseEl) {
          srvUseEl.textContent = isUnl
            ? `${fmtTraffic(usedGb, { html: false })} / نامحدود`
            : `${fmtTraffic(usedGb, { html: false })} / ${fmtTraffic(limGb, { html: false })}`;
        }
        if (srvExpEl) {
          if (pAcc.days_left === null || pAcc.days_left === undefined) srvExpEl.textContent = 'بدون انقضا';
          else if (pAcc.days_left > 0) srvExpEl.textContent = `${formatNumber(pAcc.days_left)} روز باقی‌مانده`;
          else srvExpEl.textContent = 'منقضی شده';
        }
        if (srvBarEl) srvBarEl.dataset.styleW = String(pct);
      } else {
        if (pNameEl) pNameEl.textContent = 'ندارد';
        noSrvEl?.classList.remove('hidden');
        srvDetEl?.classList.add('hidden');
      }

      // Always open in view mode
      this.toggleUserProfileEdit(false);

      // Load Recent Wallet & Invoice History into profile modal
      this._profWalletRows = [];
      this._profWalletFilter = 'all';
      this._syncProfileWalletFilterPills?.('all');
      const walletListEl = $('userProfModalWalletList');
      const walletBadgeEl = $('userProfModalWalletSummaryBadge');
      if (walletBadgeEl) walletBadgeEl.textContent = '...';
      if (walletListEl) walletListEl.innerHTML = '<span class="t-muted block text-center py-1">در حال دریافت...</span>';
      if (typeof window.api?.getAdminUserWalletHistory === 'function') {
        const targetTid = user.telegram_id;
        window.api.getAdminUserWalletHistory(targetTid).then((wRes) => {
          if (!currentProfileTarget || String(currentProfileTarget.telegram_id) !== String(targetTid)) return;
          if (!wRes || !wRes.ok) {
            if (walletBadgeEl) walletBadgeEl.textContent = 'خطا';
            if (walletListEl) walletListEl.innerHTML = '<span class="t-muted block text-center py-1">اطلاعات مالی در دسترس نیست.</span>';
            return;
          }
          this._profWalletRows = Array.isArray(wRes.items) ? wRes.items : [];
          this._renderProfileWalletList();
        }).catch(() => {
          if (walletBadgeEl) walletBadgeEl.textContent = 'خطا';
          if (walletListEl) walletListEl.innerHTML = '<span class="t-muted block text-center py-1">خطا در دریافت تراکنش‌ها</span>';
        });
      }

      // Load Referrer & Invited Users summary into profile modal
      const refTextEl = $('userProfModalReferrerText');
      const refStatsEl = $('userProfModalRefStatsRow');
      const refListEl = $('userProfModalRefList');
      if (refTextEl) refTextEl.innerHTML = '<span class="t-muted">—</span>';
      if (refStatsEl) refStatsEl.textContent = 'در حال دریافت...';
      if (refListEl) refListEl.innerHTML = '';
      if (typeof window.api?.getAdminUserReferrals === 'function') {
        const targetTid = user.telegram_id;
        window.api.getAdminUserReferrals(targetTid).then((refRes) => {
          if (!currentProfileTarget || String(currentProfileTarget.telegram_id) !== String(targetTid)) return;
          if (!refRes || !refRes.ok) {
            if (refStatsEl) refStatsEl.textContent = 'اطلاعات دعوت در دسترس نیست.';
            return;
          }
          if (refTextEl) {
            const rb = refRes.referred_by;
            if (rb) {
              const handleHtml = rb.username
                ? `<span class="font-sans font-bold t-accent" dir="ltr">@${escapeHtml(rb.username)}</span>`
                : `<span class="font-bold t-main">${escapeHtml(rb.full_name || 'کاربر')}</span>`;
              const idBadge = rb.telegram_id
                ? `<span class="text-[10px] t-muted font-mono card-inset px-1.5 py-0.5 rounded-md border border-[var(--card-border)]" dir="ltr">${escapeHtml(String(rb.telegram_id))}</span>`
                : '';
              refTextEl.innerHTML = `${handleHtml}${idBadge}`;
            } else {
              refTextEl.innerHTML = '<span class="t-muted">بدون معرف (مستقیم)</span>';
            }
          }
          if (refStatsEl) {
            const invC = formatNumber(refRes.total_invites || 0);
            const salesC = formatNumber(refRes.total_sales_toman || 0);
            const commC = formatNumber(refRes.total_commission_toman || 0);
            refStatsEl.innerHTML = `
              <div class="grid grid-cols-3 gap-1.5 text-center">
                <div class="card rounded-xl px-2 py-1.5 border border-[var(--card-border)]">
                  <span class="block text-[9.5px] t-muted">دعوت‌ها</span>
                  <b class="text-[11px] t-main font-sans num-bidi">${invC}</b>
                </div>
                <div class="card rounded-xl px-2 py-1.5 border border-[var(--card-border)]">
                  <span class="block text-[9.5px] t-muted">فروش کل</span>
                  <b class="text-[11px] t-accent font-sans inline-flex items-center justify-center gap-0.5" dir="rtl"><span dir="ltr" class="num-bidi">${salesC}</span><span>ت</span></b>
                </div>
                <div class="card rounded-xl px-2 py-1.5 border border-[var(--card-border)]">
                  <span class="block text-[9.5px] t-muted">پورسانت</span>
                  <b class="text-[11px] t-success font-sans inline-flex items-center justify-center gap-0.5" dir="rtl"><span dir="ltr" class="num-bidi">${commC}</span><span>ت</span></b>
                </div>
              </div>
            `;
          }
          if (refListEl) {
            const rows = Array.isArray(refRes.referrals) ? refRes.referrals : [];
            refListEl.innerHTML = rows.length
              ? rows.slice(0, 6).map((r) => {
                  const lbl = r.username ? `@${r.username}` : (r.full_name || String(r.telegram_id));
                  const st = r.is_paying
                    ? `<span dir="rtl" class="t-success inline-flex items-center gap-0.5 shrink-0 font-sans font-bold text-[10.5px]"><span dir="ltr" class="num-bidi">${formatNumber(r.paid_total || 0)}</span><span>ت</span></span>`
                    : '<span class="t-muted shrink-0 text-[10.5px]">بدون خرید</span>';
                  return `<div class="card px-2.5 py-1.5 rounded-lg border border-[var(--card-border)] flex items-center justify-between gap-2">${st}<span class="truncate t-main font-sans font-semibold num-bidi text-left" dir="ltr">${escapeHtml(lbl)}</span></div>`;
                }).join('')
              : '<span class="t-muted block text-center py-1">هنوز کاربری را دعوت نکرده است.</span>';
          }
        }).catch(() => {
          if (refStatsEl) refStatsEl.textContent = 'خطا در دریافت اطلاعات دعوت';
        });
      }

      // Open Modal
      const modal = $('userProfileModal');
      if (modal) {
        modal.classList.remove('hidden');
        if (typeof window.applyDataStyles === 'function') window.applyDataStyles(modal);
      }
      if (window.hapticFeedback) window.hapticFeedback('light');
    },

    _syncProfileWalletFilterPills(mode) {
      const modes = ['all', 'paid', 'pending'];
      const activeMode = modes.includes(mode) ? mode : 'all';
      modes.forEach((m) => {
        const btn = $(`profWalletFilter-${m}`);
        if (!btn) return;
        const isActive = m === activeMode;
        btn.classList.toggle('tab-pill-active', isActive);
        btn.classList.toggle('font-bold', isActive);
        btn.classList.toggle('font-medium', !isActive);
        btn.classList.toggle('t-muted', !isActive);
        btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
      });
    },

    setProfileWalletFilter(mode) {
      const next = ['all', 'paid', 'pending'].includes(mode) ? mode : 'all';
      this._profWalletFilter = next;
      this._syncProfileWalletFilterPills(next);
      this._renderProfileWalletList();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    _renderProfileWalletList() {
      const walletListEl = $('userProfModalWalletList');
      const walletBadgeEl = $('userProfModalWalletSummaryBadge');
      const allRows = Array.isArray(this._profWalletRows) ? this._profWalletRows : [];
      const mode = this._profWalletFilter || 'all';

      const filtered = allRows.filter((item) => {
        const st = String(item?.status || '');
        if (mode === 'paid') return st === 'paid';
        if (mode === 'pending') return st === 'pending';
        return true;
      });

      if (walletBadgeEl) {
        walletBadgeEl.textContent = allRows.length
          ? (mode === 'all' ? `${formatNumber(allRows.length)} مورد` : `${formatNumber(filtered.length)} از ${formatNumber(allRows.length)}`)
          : 'بدون تراکنش';
      }
      if (!walletListEl) return;

      if (!filtered.length) {
        const emptyMsg = mode === 'paid'
          ? 'تراکنش موفقی ثبت نشده است.'
          : (mode === 'pending' ? 'تراکنش یا فاکتور در انتظاری وجود ندارد.' : 'هیچ تراکنش یا فاکتوری ثبت نشده است.');
        walletListEl.innerHTML = `<span class="t-muted block text-center py-1.5">${emptyMsg}</span>`;
        return;
      }

      const statusClsMap = {
        paid: 's-success-soft',
        pending: 's-warn-soft',
        expired: 's-danger-soft',
        cancelled: 's-neutral-soft',
        debit: 's-info-soft',
      };
      walletListEl.innerHTML = filtered.map((item) => {
        const badgeCls = statusClsMap[item.status] || 's-neutral-soft';
        const sign = item.is_credit ? '+' : '-';
        const amtCls = item.status === 'paid'
          ? 't-success'
          : (item.status === 'debit' ? 't-danger' : 't-main');
        const refPart = item.ref
          ? `<span class="font-mono text-[10px] t-muted truncate max-w-[130px]" dir="ltr">${escapeHtml(String(item.ref))}</span>`
          : '';
        const timePart = item.time_str
          ? `<span class="text-[10px] t-muted font-sans num-bidi shrink-0" dir="ltr">${escapeHtml(String(item.time_str))}</span>`
          : '';
        const metaSep = (timePart && refPart) ? '<span class="t-muted text-[10px] select-none" aria-hidden="true">·</span>' : '';
        const rawLabel = String(item.label || 'تراکنش');
        const firstLetter = rawLabel.replace(/^[^\p{L}]+/u, '').charAt(0);
        const isFaLabel = /[\u0600-\u06FF]/.test(firstLetter);
        const amountHtml = `
          <span dir="rtl" class="font-sans font-extrabold text-[11px] shrink-0 inline-flex items-center gap-0.5 ${amtCls}">
            <span dir="ltr" class="num-bidi">${sign}${formatNumber(item.amount || 0)}</span>
            <span class="text-[9.5px] font-semibold opacity-80">ت</span>
          </span>`;
        if (isFaLabel) {
          return `
            <div class="card px-2.5 py-2 rounded-xl border border-[var(--card-border)] flex items-center justify-between gap-2">
              <div class="min-w-0 flex-1 space-y-0.5 text-right">
                <div class="flex items-center gap-1.5 min-w-0">
                  <span class="font-bold t-main truncate" dir="rtl">${escapeHtml(rawLabel)}</span>
                  <span class="badge ${badgeCls} border text-[9px] shrink-0">${escapeHtml(item.status_label || '—')}</span>
                </div>
                <div class="flex items-center gap-1.5 min-w-0">${timePart}${metaSep}${refPart}</div>
              </div>
              ${amountHtml}
            </div>
          `;
        }
        return `
          <div class="card px-2.5 py-2 rounded-xl border border-[var(--card-border)] flex items-center justify-between gap-2">
            ${amountHtml}
            <div class="min-w-0 flex-1 space-y-0.5 text-left">
              <div class="flex items-center justify-end gap-1.5 min-w-0">
                <span class="badge ${badgeCls} border text-[9px] shrink-0">${escapeHtml(item.status_label || '—')}</span>
                <span class="font-bold t-main truncate" dir="ltr">${escapeHtml(rawLabel)}</span>
              </div>
              <div class="flex items-center justify-end gap-1.5 min-w-0">${timePart}${metaSep}${refPart}</div>
            </div>
          </div>
        `;
      }).join('');
    },

    toggleUserProfileEdit(forceEdit) {
      const viewBody = $('userProfModalViewBody');
      const editBody = $('userProfModalEditBody');
      const toggleBtn = $('userProfModalEditToggleBtn');
      if (!viewBody || !editBody) return;

      const isCurrentlyEditing = !editBody.classList.contains('hidden');
      const shouldEdit = typeof forceEdit === 'boolean' ? forceEdit : !isCurrentlyEditing;

      if (shouldEdit && currentProfileTarget) {
        const bdayInput = $('userProfEditBirthday');
        if (bdayInput) bdayInput.value = currentProfileTarget.birth_date ? toEnglishDigits(currentProfileTarget.birth_date) : '';
        const resSwitch = $('userProfEditIsReseller');
        if (resSwitch) resSwitch.checked = Boolean(currentProfileTarget.is_reseller);
        const resDisc = $('userProfEditResellerDiscount');
        if (resDisc) resDisc.value = String(currentProfileTarget.reseller_discount_pct ?? 0);
        const resBrand = $('userProfEditResellerBrand');
        if (resBrand) resBrand.value = currentProfileTarget.reseller_brand_name || '';
      }

      viewBody.classList.toggle('hidden', shouldEdit);
      editBody.classList.toggle('hidden', !shouldEdit);
      if (toggleBtn) {
        toggleBtn.innerHTML = shouldEdit
          ? '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>'
          : '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 1 1 3 3L7 19l-4 1 1-4 12.5-12.5z"/></svg>';
        toggleBtn.title = shouldEdit ? 'بازگشت به حالت مشاهده' : 'ویرایش مشخصات و همکار';
        toggleBtn.setAttribute('aria-pressed', shouldEdit ? 'true' : 'false');
      }
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    async saveUserProfileEdit() {
      if (!currentProfileTarget) return;
      const saveBtn = $('userProfEditSaveBtn');
      const birth_date = ($('userProfEditBirthday')?.value || '').trim();
      const is_reseller = Boolean($('userProfEditIsReseller')?.checked);
      const reseller_discount_pct = Math.max(0, Math.min(50, parseInt($('userProfEditResellerDiscount')?.value || '0', 10) || 0));
      const reseller_brand_name = ($('userProfEditResellerBrand')?.value || '').trim();

      if (saveBtn) {
        saveBtn.disabled = true;
        saveBtn.classList.add('opacity-60');
      }

      try {
        const res = await window.api.updateAdminUserProfile({
          telegram_id: currentProfileTarget.telegram_id,
          birth_date,
          is_reseller,
          reseller_discount_pct,
          reseller_brand_name,
        });
        if (res && res.ok) {
          const updated = res.user || {};
          currentProfileTarget.birth_date = updated.birth_date || '';
          currentProfileTarget.is_reseller = Boolean(updated.is_reseller);
          currentProfileTarget.reseller_discount_pct = Number(updated.reseller_discount_pct || 0);
          currentProfileTarget.reseller_brand_name = updated.reseller_brand_name || '';
          if (Array.isArray(window.currentAdminUsersList)) {
            renderUsersList(window.currentAdminUsersList);
          }
          this.openUserProfileModal(currentProfileTarget.telegram_id);
          if (window.showToast) window.showToast(res.message || '✅ تاریخ تولد کاربر ذخیره شد.');
          if (window.hapticFeedback) window.hapticFeedback('success');
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ویرایش مشخصات کاربر'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (err) {
        if (window.showToast) window.showToast('خطا در برقراری ارتباط با سرور');
      } finally {
        if (saveBtn) {
          saveBtn.disabled = false;
          saveBtn.classList.remove('opacity-60');
        }
      }
    },

    closeUserProfileModal() {
      this.toggleUserProfileEdit(false);
      currentProfileTarget = null;
      const modal = $('userProfileModal');
      if (modal) modal.classList.add('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    async openAdminAvatarPreview(info = {}) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      const modal = $('adminAvatarPreviewModal');
      const imgEl = $('adminAvatarPreviewImg');
      const initEl = $('adminAvatarPreviewInitial');
      const nameEl = $('adminAvatarPreviewName');
      const metaEl = $('adminAvatarPreviewMeta');
      if (!modal || !imgEl || !initEl) return;

      const initChar = String(info.initial || info.name || 'U').trim().charAt(0).toUpperCase() || 'U';
      initEl.textContent = initChar;
      initEl.classList.remove('hidden');
      imgEl.classList.add('hidden');
      imgEl.removeAttribute('src');

      if (info.cachedSrc) {
        imgEl.src = info.cachedSrc;
        imgEl.classList.remove('hidden');
        initEl.classList.add('hidden');
      } else if (typeof window.loadAvatarWithFallback === 'function') {
        window.loadAvatarWithFallback(imgEl, initEl, null, info.uid || '', info.avatarUrl || '');
      }

      if (nameEl) nameEl.textContent = info.name || 'کاربر';
      const metaParts = [];
      if (info.username) metaParts.push(info.username);
      if (info.uid) metaParts.push(`ID #${info.uid}`);
      if (metaEl) metaEl.textContent = metaParts.join(' · ') || '—';

      modal.classList.remove('hidden');
    },

    openCurrentProfileAvatarPreview() {
      if (!currentProfileTarget) return;
      const loadedImg = $('userProfModalAvatar');
      const cachedSrc = (loadedImg && !loadedImg.classList.contains('hidden') && loadedImg.src) ? loadedImg.src : '';
      const dispName = currentProfileTarget.full_name || currentProfileTarget.first_name || currentProfileTarget.username || String(currentProfileTarget.telegram_id || '');
      this.openAdminAvatarPreview({
        uid: String(currentProfileTarget.telegram_id || ''),
        avatarUrl: currentProfileTarget.avatar_url || '',
        cachedSrc,
        name: dispName,
        username: currentProfileTarget.username ? `@${String(currentProfileTarget.username).replace(/^@+/, '')}` : '',
        initial: dispName.charAt(0).toUpperCase() || 'U',
      });
      window.hapticFeedback?.('light');
    },

    closeAdminAvatarPreview() {
      $('adminAvatarPreviewModal')?.classList.add('hidden');
      window.hapticFeedback?.('selection');
    },

// --- Subscription URL Inspector & Regenerator ---
    async openSubModal(telegram_id, name, subUrl) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      currentSubTarget = { telegram_id, name, subUrl };
      const modal = $('subModal');
      const title = $('subModalTitleText') || $('subModalTitle');
      const input = $('subModalInput');
      if (modal) modal.classList.remove('hidden');
      if (title) title.innerText = `لینک اشتراک: ${name}`;
      if (input) {
        input.value = subUrl || '';
        if (!subUrl) input.placeholder = 'اکانت پنل برای این کاربر یافت نشد یا لینکی صادر نشده است';
      }
      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    closeSubModal() {
      $('subModal')?.classList.add('hidden');
      currentSubTarget = null;
    },

    async copySubLink() {
      const input = $('subModalInput');
      if (!input || !input.value) {
        if (window.showToast) window.showToast('لینکی برای کپی کردن وجود ندارد.');
        return;
      }
      if (typeof copyToClipboard === 'function') {
        await copyToClipboard(input.value, '✅ لینک اشتراک با موفقیت کپی شد.');
      } else if (window.copyToClipboard) {
        await window.copyToClipboard(input.value, '✅ لینک اشتراک با موفقیت کپی شد.');
      }
    },

    async confirmRegenerateSub() {
      if (!currentSubTarget) return;
      const { telegram_id, name } = currentSubTarget;
      const ok = await showConfirmModal({
        title: 'ابطال و صدور لینک جدید',
        message: `آیا از باطل کردن لینک قبلی و صدور لینک جدید برای ${name} اطمینان دارید؟ با این کار کانفیگ‌های قبلی باطل می‌شوند.`,
        confirmText: 'صدور لینک جدید',
        isDanger: false,
      });
      if (!ok) return;

      const regenBtn = $('subModalRegenBtn');
      if (regenBtn) {
        regenBtn.disabled = true;
        regenBtn.innerText = 'در حال صدور لینک جدید...';
      }
      try {
        const res = await window.api.revokeUserSub(telegram_id);
        if (res && res.ok && res.subscription_url) {
          currentSubTarget.subUrl = res.subscription_url;
          const input = $('subModalInput');
          if (input) input.value = res.subscription_url;
          if (window.showToast) window.showToast('✅ لینک جدید سابسکریپشن صادر و جایگزین شد.');
          if (window.hapticFeedback) window.hapticFeedback('success');
          fetchAdminUsers(currentPage);
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ایجاد لینک جدید'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (err) {
        if (window.showToast) window.showToast('خطای شبکه در ارتباط با سرور.');
      } finally {
        if (regenBtn) {
          regenBtn.disabled = false;
          regenBtn.innerHTML = `${typeof window.uiIcon === 'function' ? window.uiIcon('sync', 'w-3.5 h-3.5 shrink-0') : ''}<span>باطل کردن و صدور لینک جدید</span>`;
        }
      }
    },

    // --- Revoke Subscription URL (Quick trigger backward-compat) ---
    async revokeSub(telegram_id, name) {
      const ok = await showConfirmModal({
        title: 'ابطال لینک سابسکریپشن',
        message: `آیا از ابطال لینک قبلی و ساخت لینک جدید برای کاربر ${name} اطمینان دارید؟`,
        confirmText: 'تایید و صدور مجدد',
        isDanger: false,
      });
      if (!ok) return;

      try {
        const res = await window.api.revokeUserSub(telegram_id);
        if (res && res.ok) {
          if (window.showToast) window.showToast('✅ لینک سابسکریپشن کاربر با موفقیت تغییر یافت.');
          if (window.hapticFeedback) window.hapticFeedback('success');
          fetchAdminUsers(currentPage);
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در تغییر لینک'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در ارتباط با سرور');
      }
    },

    // --- Unified Devices & Live Sessions Modal ---
    currentDeviceTab: 'hwid',

    async openHwidModal(telegram_id, name, initialTab = 'hwid', panel_user_id = null) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      currentHwidTarget = { telegram_id, name, panel_user_id };
      this.currentUserSessionsTarget = { telegram_id, name, panel_user_id };
      const modal = $('hwidModal');
      const title = $('hwidModalTitle');
      if (modal) modal.classList.remove('hidden');
      if (title) title.innerText = `دستگاه‌ها و نشست‌ها: ${name}`;
      if (window.hapticFeedback) window.hapticFeedback('impact');
      await this.switchDeviceModalTab(initialTab);
    },

    async switchDeviceModalTab(tab = 'hwid') {
      this.currentDeviceTab = tab;
      const hwidBtn = $('deviceTabBtn_hwid');
      const sessionsBtn = $('deviceTabBtn_sessions');
      const srhBtn = $('deviceTabBtn_srh');
      const hwidPane = $('hwidTabPane');
      const sessionsPane = $('sessionsTabPane');
      const srhPane = $('srhTabPane');

      const activeClass = 'py-1.5 px-1 rounded-xl font-bold bg-cyan-600 text-white shadow text-center flex items-center justify-center gap-1 transition min-w-0';
      const inactiveClass = 'py-1.5 px-1 rounded-xl t-muted hover:t-main font-medium text-center flex items-center justify-center gap-1 transition min-w-0';

      if (hwidBtn) hwidBtn.className = (tab === 'hwid') ? activeClass : inactiveClass;
      if (sessionsBtn) sessionsBtn.className = (tab === 'sessions') ? activeClass : inactiveClass;
      if (srhBtn) srhBtn.className = (tab === 'srh') ? activeClass : inactiveClass;

      if (hwidPane) hwidPane.classList.toggle('hidden', tab !== 'hwid');
      if (sessionsPane) sessionsPane.classList.toggle('hidden', tab !== 'sessions');
      if (srhPane) srhPane.classList.toggle('hidden', tab !== 'srh');

      if (currentHwidTarget) {
        if (tab === 'hwid') {
          await this.loadHwidDevices(currentHwidTarget.telegram_id);
        } else if (tab === 'sessions') {
          await this.loadUserSessions(currentHwidTarget.telegram_id);
        } else if (tab === 'srh') {
          await this.loadUserSrh(currentHwidTarget.telegram_id);
        }
      }
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    async refreshCurrentDeviceTab() {
      if (!currentHwidTarget) return;
      if (this.currentDeviceTab === 'sessions') {
        await this.loadUserSessions(currentHwidTarget.telegram_id);
      } else if (this.currentDeviceTab === 'srh') {
        await this.loadUserSrh(currentHwidTarget.telegram_id);
      } else {
        await this.loadHwidDevices(currentHwidTarget.telegram_id);
      }
    },

    async loadUserSrh(telegram_id) {
      const list = $('userSrhList');
      if (list) list.innerHTML = '<div class="p-6 text-center t-muted">در حال دریافت تاریخچه سابسکریپشن...</div>';

      try {
        const pUserId = currentHwidTarget?.panel_user_id || null;
        const srhParams = { telegram_id };
        if (pUserId) srhParams.user_id = pUserId;
        const res = await window.api.getUserSrh(srhParams);
        if (!res || !res.ok) {
          if (list) list.innerHTML = `<div class="p-4 text-center t-danger">${escapeHtml(res?.error || 'خطا در دریافت تاریخچه')}</div>`;
          return;
        }
        const records = res.data || [];
        if (records.length === 0) {
          if (list) {
            list.innerHTML = `
              <div class="empty-state">
                <img src="/static/img/icons/clock.svg?v=fl2" class="empty-state-icon ui-icon-img" width="40" height="40" alt="" />
                <span class="empty-state-title">تاریخچه سابسکریپشن خالی است</span>
                <span class="empty-state-desc">هنوز درخواستی برای دریافت لینک اشتراک این کاربر ثبت نشده است.</span>
              </div>
            `;
          }
          return;
        }

        if (list) {
          list.innerHTML = records.map(r => {
            const rawClientName = String(r.client_name || 'کلاینت').replace(/\s*\((?:ویندوز|اندروید|آیفون|مک|لینوکس|Windows|Android|iOS|macOS|Linux)\)\s*$/i, '').trim() || 'کلاینت';
            const errorBadgeHtml = !r.is_success ? `
              <span class="inline-flex items-center gap-1 text-[11px] font-bold s-danger-soft px-2 py-0.5 rounded-lg border flex-shrink-0">
                ${r.status_code ? 'خطا ' + escapeHtml(r.status_code) : 'خطا'}
              </span>
            ` : '';
            const tsText = escapeHtml(toEnglishDigits(r.date_str && r.date_str !== '—' ? r.date_str : (r.relative_time || 'ثبت‌شده')));
            const relHtml = (r.relative_time && r.relative_time !== '—' && r.relative_time !== r.date_str)
              ? `<span class="text-[10.5px] t-subtle font-sans shrink-0" dir="rtl">${escapeHtml(r.relative_time)}</span>`
              : '';
            const clientIconHtml = r.client_icon
              ? escapeHtml(r.client_icon)
              : '<img src="/static/img/icons/desktop.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" />';
            return `
              <div class="srh-card card-inset p-3 rounded-2xl border border-card-border space-y-2 text-xs overflow-hidden">
                <!-- Line 1: Client name & OS/platform tag -->
                <div class="flex items-center justify-between gap-2 min-w-0" dir="ltr">
                  <div class="flex items-center gap-2 min-w-0 flex-1">
                    <span class="text-base flex-shrink-0">${clientIconHtml}</span>
                    <b class="t-main text-xs truncate min-w-0 flex-1 font-sans font-bold" title="${escapeHtml(r.user_agent || rawClientName)}">${escapeHtml(rawClientName)}</b>
                  </div>
                  <div class="flex items-center gap-1.5 shrink-0" dir="rtl">
                    ${errorBadgeHtml}
                    <span class="text-[10.5px] px-2 py-0.5 rounded-lg card-inset border border-card-border t-muted font-sans font-medium flex-shrink-0 max-w-[100px] truncate">${escapeHtml(r.client_tag || 'App')}</span>
                  </div>
                </div>

                <!-- Stacked Meta Rows (LTR): IP row then Timestamp + relative time row -->
                <div class="pt-2 border-t border-card-border space-y-1.5 text-[11px] t-muted">
                  <div class="flex justify-start" dir="ltr">
                    <button type="button" dir="ltr" class="code-chip select-all btn-copy-ip-r max-w-full truncate" data-ip="${escapeHtml(r.ip || '')}" title="کلیک جهت کپی آی‌پی">
                      <img src="/static/img/icons/globe.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block" width="14" height="14" alt="" />
                      <span class="truncate">${escapeHtml(r.ip || '—')}</span>
                    </button>
                  </div>
                  <div class="flex items-center justify-between gap-2 font-sans min-w-0" dir="ltr">
                    <div class="flex items-center gap-1.5 font-bold t-main min-w-0 shrink-0 whitespace-nowrap" title="${escapeHtml(r.request_at || r.relative_time || '')}">
                      <img src="/static/img/icons/clock.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
                      <span class="num-bidi whitespace-nowrap">${tsText}</span>
                    </div>
                    ${relHtml}
                  </div>
                </div>
              </div>
            `;
          }).join('');

          list.querySelectorAll('.btn-copy-ip-r').forEach(btn => {
            btn.onclick = () => {
              const ip = btn.getAttribute('data-ip');
              if (ip && ip !== '—') window.copyToClipboard(ip, 'آدرس IP کپی شد');
            };
          });
        }
      } catch (e) {
        if (list) list.innerHTML = '<div class="p-4 text-center t-danger">خطای ارتباط با سرور</div>';
      }
    },

    async loadHwidDevices(telegram_id) {
      const list = $('hwidDevicesList');
      if (list) list.innerHTML = '<div class="p-6 text-center t-muted">در حال دریافت دستگاه‌ها...</div>';

      try {
        const pUserId = currentHwidTarget?.panel_user_id || null;
        const res = await window.api.getUserHwidDevices(telegram_id, pUserId);
        if (!res || !res.ok) {
          if (list) list.innerHTML = `<div class="p-4 text-center t-danger">${escapeHtml(res?.error || 'خطا در دریافت لیست')}</div>`;
          return;
        }
        const devices = res.devices || [];
        if (devices.length === 0) {
          if (list) {
            list.innerHTML = `
              <div class="empty-state">
                <img src="/static/img/icons/phone.svg?v=fl2" class="empty-state-icon ui-icon-img" width="40" height="40" alt="" />
                <span class="empty-state-title">دستگاه فعالی یافت نشد</span>
                <span class="empty-state-desc">در حال حاضر هیچ دستگاه فعالی روی اشتراک این کاربر ثبت نشده است.</span>
              </div>
            `;
          }
          return;
        }

        if (list) {
          list.innerHTML = devices.map(d => {
            const meta = window.parseDeviceMeta ? window.parseDeviceMeta(d) : {
              icon: '📱',
              model: d.deviceModel || d.model || d.platform || 'دستگاه متصل',
              ip: d.requestIp || d.ip || d.lastIp || d.clientIp || '—',
              hwid: d.hwid || d.id || '',
              ua: String(d.userAgent || d.user_agent || '').trim(),
              cleanUa: String(d.userAgent || d.user_agent || '').trim(),
              resolvedOs: String(d.platform || d.os || '').trim(),
              addedDate: '',
              updatedDate: '',
            };
            const { icon, model, ip, hwid, ua, cleanUa, resolvedOs, addedDate, updatedDate } = meta;

            const uaHtml = cleanUa ? `
              <div class="text-[10.5px] t-accent truncate mt-0.5 font-sans" title="${escapeHtml(ua)}">
                <span class="t-muted">کلاینت:</span> ${escapeHtml(cleanUa)}
              </div>
            ` : '';

            const addedHtml = addedDate ? `
              <div class="flex items-center justify-between gap-2 min-w-0 t-muted">
                <span class="flex items-center gap-1 shrink-0 whitespace-nowrap"><span>📅</span> زمان ثبت:</span>
                <span class="font-sans font-medium t-muted num-bidi truncate max-w-[180px]" dir="ltr">${addedDate}</span>
              </div>
            ` : '';

            const updatedHtml = updatedDate ? `
              <div class="flex items-center justify-between gap-2 min-w-0 t-muted">
                <span class="flex items-center gap-1 shrink-0 whitespace-nowrap"><span>🔄</span> آخرین فعالیت:</span>
                <span class="font-sans font-medium t-main num-bidi truncate max-w-[180px]" dir="ltr">${updatedDate}</span>
              </div>
            ` : '';

            return `
              <div class="card-inset rounded-2xl p-3 border border-card-border space-y-2 text-xs overflow-hidden">
                <div class="flex items-center justify-between gap-2 min-w-0">
                  <div class="flex items-center gap-2.5 min-w-0 flex-1">
                    <span class="text-xl shrink-0">${icon}</span>
                    <div class="min-w-0 flex-1">
                      <span class="text-xs font-bold t-main truncate block">${escapeHtml(model)}</span>
                      ${uaHtml}
                    </div>
                  </div>
                  <button type="button" class="btn-del-hwid s-danger-soft hover:opacity-85 w-8 h-8 rounded-xl border text-xs transition active:scale-95 flex items-center justify-center shrink-0 cursor-pointer" data-tid="${telegram_id}" data-hwid="${escapeHtml(hwid)}" title="قطع اتصال این دستگاه">
                    <svg class="w-4 h-4 t-danger" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>
                  </button>
                </div>

                <!-- Device Meta: OS, IP, Added, Updated -->
                <div class="pt-1.5 border-t border-card-border text-[11px] font-sans space-y-1.5">
                  ${resolvedOs ? `
                    <div class="flex items-center justify-between gap-2 min-w-0 t-muted">
                      <span class="flex items-center gap-1 shrink-0 whitespace-nowrap"><span>💻</span> سیستم‌عامل:</span>
                      <span class="font-sans font-bold t-main num-bidi truncate max-w-[180px]" dir="ltr" title="${escapeHtml(resolvedOs)}">${escapeHtml(resolvedOs)}</span>
                    </div>
                  ` : ''}
                  <div class="flex items-center justify-between gap-2 min-w-0 t-muted">
                    <span class="flex items-center gap-1 shrink-0 whitespace-nowrap"><span>🌐</span> آی‌پی:</span>
                    <button type="button" dir="ltr" class="font-sans font-bold t-accent num-bidi truncate max-w-[180px] hover:underline cursor-pointer btn-copy-hwid-ip" data-ip="${escapeHtml(ip)}" title="کلیک جهت کپی آی‌پی">${escapeHtml(ip)}</button>
                  </div>
                  ${addedHtml}
                  ${updatedHtml}
                </div>
              </div>
            `;
          }).join('');

          list.querySelectorAll('.btn-del-hwid').forEach(btn => {
            btn.onclick = () => {
              const tid = btn.getAttribute('data-tid');
              const hw = btn.getAttribute('data-hwid');
              if (tid && hw) window.adminActions.deleteHwid(tid, hw);
            };
          });
          list.querySelectorAll('.btn-copy-hwid-ip').forEach(btn => {
            btn.onclick = () => {
              const ip = btn.getAttribute('data-ip');
              if (ip && ip !== '—') window.copyToClipboard(ip, 'آدرس IP کپی شد');
            };
          });
        }
      } catch (e) {
        if (list) list.innerHTML = '<div class="p-4 text-center t-danger">خطای شبکه در دریافت اطلاعات دستگاه‌ها</div>';
      }
    },

    async loadUserSessions(telegram_id) {
      const list = $('userSessionsList');
      if (list) {
        list.innerHTML = `
          <div class="p-8 text-center text-xs t-muted flex flex-col items-center gap-2">
            <span class="w-6 h-6 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin"></span>
            <span>در حال بررسی نودها و دریافت اتصالات...</span>
          </div>
        `;
      }

      try {
        const pUserId = currentHwidTarget?.panel_user_id || null;
        const res = await window.api.getUserLiveSessions(telegram_id, pUserId);
        if (!res || !res.ok) {
          if (list) list.innerHTML = `<div class="p-4 text-center t-danger text-xs">${escapeHtml(res?.error || 'خطا در دریافت اطلاعات اتصالات')}</div>`;
          return;
        }

        const data = res.data || {};
        this.renderUserSessionsList(data);
      } catch (e) {
        if (list) list.innerHTML = '<div class="p-4 text-center t-danger text-xs">خطای شبکه در دریافت اتصالات</div>';
      }
    },

    renderUserSessionsList(data) {
      const list = $('userSessionsList');
      if (!list) return;

      const isOnline = !!data?.isOnline;
      const conns = data?.nodeConnections || [];

      if (!isOnline || conns.length === 0) {
        list.innerHTML = `
          <div class="p-8 text-center text-xs t-muted flex flex-col items-center gap-2">
            <span class="w-10 h-10 rounded-2xl card-inset flex items-center justify-center t-subtle text-lg">💤</span>
            <b class="t-main text-xs">هیچ نشست یا اتصال فعالی یافت نشد</b>
            <span class="text-[11px] t-muted">کاربر در حال حاضر به هیچ سروری متصل نیست.</span>
          </div>
        `;
        return;
      }

      list.innerHTML = conns.map(nc => {
        const flag = getFlagEmoji(nc.countryCode);
        const nodeName = nc.nodeName || 'سرور';
        const ips = nc.ips || [];
        const ipsHtml = ips.map(ip => `
          <div class="flex items-center justify-between gap-2 min-w-0 pt-1.5 border-t border-card-border text-[11px]">
            <span class="t-muted flex items-center gap-1 shrink-0 whitespace-nowrap"><span>🌐</span> آی‌پی کلاینت:</span>
            <button type="button" dir="ltr" class="btn-copy-ip-direct font-sans t-accent font-bold num-bidi truncate max-w-[180px] select-all hover:underline cursor-pointer" data-ip="${escapeHtml(ip)}" title="کلیک جهت کپی آی‌پی">${escapeHtml(ip)}</button>
          </div>
        `).join('');

        return `
          <div class="card-inset rounded-2xl p-3 border border-card-border space-y-2 text-xs overflow-hidden">
            <div class="flex items-center justify-between gap-2 min-w-0">
              <span dir="rtl" class="badge badge-accent text-[11px] font-sans font-bold shrink-0 inline-flex items-center gap-1">
                <span class="num-bidi" dir="ltr">${formatNumber(ips.length)}</span><span>اتصال</span>
              </span>
              <span dir="ltr" class="t-main font-bold text-xs flex items-center justify-end gap-1.5 min-w-0 flex-1">
                <span class="text-sm shrink-0">${typeof renderFlagHtml === 'function' ? renderFlagHtml(flag, 'w-4 h-3 inline-block rounded-xs shadow-xs object-cover align-middle') : flag}</span>
                <span class="truncate">${escapeHtml(nodeName)}</span>
              </span>
            </div>
            <div class="space-y-1.5">
              ${ipsHtml || '<div class="t-subtle text-[11px] text-center">آی‌پی ثبت‌نشده</div>'}
            </div>
          </div>
        `;
      }).join('');

      list.querySelectorAll('.btn-copy-ip-direct').forEach(btn => {
        btn.onclick = () => {
          const ip = btn.getAttribute('data-ip');
          if (ip) window.copyToClipboard(ip, 'آدرس IP کپی شد');
        };
      });
    },

    closeHwidModal() {
      $('hwidModal')?.classList.add('hidden');
      currentHwidTarget = null;
      this.currentUserSessionsTarget = null;
    },

    closeUserSessionsModal() {
      this.closeHwidModal();
    },

    async openUserSessionsModal(telegram_id, name, panel_user_id = null) {
      await this.openHwidModal(telegram_id, name, 'sessions', panel_user_id);
    },

    async refreshUserSessions() {
      if (currentHwidTarget) {
        await this.loadUserSessions(currentHwidTarget.telegram_id);
      }
    },

    async killSessionsFromModal() {
      if (!currentHwidTarget) return;
      const { telegram_id, name, panel_user_id } = currentHwidTarget;
      const ok = await showConfirmModal({
        title: 'قطع تمامی نشست‌های فعال',
        message: `آیا از قطع تمام نشست‌ها و اتصالات کاربر ${name} اطمینان دارید؟`,
        confirmText: 'قطع تمامی نشست‌ها',
        isDanger: true,
      });
      if (!ok) return;

      try {
        const res = await window.api.killUserSessions(telegram_id, panel_user_id || null);
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ تمامی نشست‌های فعال کاربر قطع شدند.`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          await this.refreshCurrentDeviceTab();
          if (window.syncAdminOverview) window.syncAdminOverview();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در قطع نشست‌ها'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در ارتباط با سرور');
      }
    },

    async killUserSessionsFromModal() {
      await this.killSessionsFromModal();
    },

    async deleteHwid(telegram_id, hwid) {
      const ok = await showConfirmModal({
        title: 'قطع اتصال دستگاه',
        message: 'آیا از قطع اتصال این دستگاه کاربر اطمینان دارید؟',
        confirmText: 'قطع اتصال',
        isDanger: true,
      });
      if (!ok) return;

      try {
        const pUserId = currentHwidTarget?.panel_user_id || null;
        const res = await window.api.deleteUserHwid(telegram_id, hwid, pUserId);
        if (res && res.ok) {
          if (window.showToast) window.showToast('✅ اتصال دستگاه با موفقیت قطع شد.');
          if (window.hapticFeedback) window.hapticFeedback('success');
          if (currentHwidTarget) await this.loadHwidDevices(currentHwidTarget.telegram_id);
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در قطع اتصال'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در برقراری ارتباط');
      }
    },

    async deleteSingleUser(telegram_id, name = '') {
      const targetTid = Number(telegram_id);
      if (!targetTid) return;
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      const displayLabel = name || `کاربر ${targetTid}`;
      this._pendingDeleteUser = { telegram_id: targetTid, name: displayLabel };
      const nameEl = $('deleteUserModalName');
      const idEl = $('deleteUserModalId');
      const chkEl = $('deleteUserAlsoPanelChk');
      if (nameEl) nameEl.textContent = displayLabel;
      if (idEl) idEl.textContent = `#${targetTid}`;
      if (chkEl) chkEl.checked = false;
      $('deleteUserModal')?.classList.remove('hidden');
      window.hapticFeedback?.('selection');
    },

    closeDeleteUserModal() {
      $('deleteUserModal')?.classList.add('hidden');
      this._pendingDeleteUser = null;
    },

    async confirmDeleteSingleUser() {
      const pending = this._pendingDeleteUser;
      if (!pending || !pending.telegram_id) return;
      const targetTid = Number(pending.telegram_id);
      const deletePanel = Boolean($('deleteUserAlsoPanelChk')?.checked);
      const btn = $('confirmDeleteUserBtn');
      if (btn) btn.disabled = true;

      try {
        const res = await window.api.deleteAdminUser(targetTid, deletePanel);
        if (res && res.ok) {
          this.closeDeleteUserModal();
          if (window.selectedAdminUsers) {
            window.selectedAdminUsers.delete(targetTid);
            window.selectedAdminUsers.delete(String(targetTid));
          }
          if (currentProfileTarget && String(currentProfileTarget.telegram_id) === String(targetTid)) {
            this.closeUserProfileModal();
          }
          if (window.showToast) window.showToast(`✅ ${res.message || 'سابقه کاربر با موفقیت از ربات حذف شد.'}`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          const nextPage = (Array.isArray(window.currentAdminUsersList) && window.currentAdminUsersList.length <= 1 && currentPage > 1)
            ? currentPage - 1
            : currentPage;
          fetchAdminUsers(nextPage);
          if (window.syncAdminOverview) window.syncAdminOverview();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در حذف کاربر'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در برقراری ارتباط با سرور');
      } finally {
        if (btn) btn.disabled = false;
      }
    },

    setUsersSort(sortKey = 'default') {
      const cleanSort = ['default', 'usage', 'expiry', 'balance'].includes(sortKey) ? sortKey : 'default';
      currentSort = cleanSort;
      document.querySelectorAll('.user-sort-btn').forEach(btn => {
        const isAct = btn.getAttribute('data-sort') === cleanSort;
        btn.className = isAct
          ? 'user-sort-btn px-2.5 py-1 rounded-xl bg-blue-600 text-white font-bold transition border border-blue-500 shadow-sm flex items-center gap-1'
          : 'user-sort-btn px-2.5 py-1 rounded-xl card-inset t-main hover:t-accent font-bold transition flex items-center gap-1 border border-[var(--card-border)]';
      });
      fetchAdminUsers(1);
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    deleteSingleUserFromProfile() {
      if (!currentProfileTarget) return;
      const rawName = currentProfileTarget.full_name || '';
      const displayName = (rawName && !rawName.startsWith('@'))
        ? rawName
        : (currentProfileTarget.username ? `@${currentProfileTarget.username}` : `کاربر ${currentProfileTarget.telegram_id}`);
      this.deleteSingleUser(currentProfileTarget.telegram_id, displayName);
    },

// --- Create User Modal ---
    _usernameCheckTimer: null,

    async openCreateUserModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      const modal = $('createUserModal');
      if (modal) modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('impact');

      // Reset form
      const telegramIdInput = $('createUserTelegramId');
      const usernameInput = $('createUserUsername');
      const usernameStatus = $('createUserUsernameStatus');
      const selectedIdEl = $('createUserSelectedPlanId');
      const iconEl = $('createUserPlanIcon');
      const labelEl = $('createUserPlanLabel');
      const trafficInput = $('createUserTraffic');
      const durationInput = $('createUserDuration');
      const hwidInput = $('createUserHwid');
      const squadSelect = $('createUserSquadSelect');

      if (telegramIdInput) telegramIdInput.value = '';
      if (usernameInput) usernameInput.value = '';
      if (usernameStatus) {
        usernameStatus.className = 'text-[11px] font-medium hidden';
        usernameStatus.innerText = '';
      }
      if (selectedIdEl) selectedIdEl.value = '';
      if (iconEl) iconEl.innerText = '📦';
      if (labelEl) labelEl.innerText = 'انتخاب کنید';
      if (trafficInput) trafficInput.value = '';
      if (durationInput) durationInput.value = '';
      if (hwidInput) hwidInput.value = '';

      // Pre-fetch plans so they are readily available in picker
      if (window.api && window.api.getAdminPlans) {
        try {
          const res = await window.api.getAdminPlans();
          if (res && res.ok && Array.isArray(res.plans)) {
            if (window.adminData) window.adminData.plans = res.plans;
          }
        } catch (e) {
          console.error('Failed to pre-fetch plans for create user modal', e);
        }
      }

      // Initialize internal squad selector
      if (squadSelect) squadSelect.value = '';
      if ($('createUserSquadLabel')) $('createUserSquadLabel').innerText = 'انتخاب کنید';
      if ($('createUserSquadIcon')) $('createUserSquadIcon').innerText = '🧩';

      // Pre-fetch internal squads
      if (window.api && window.api.getAdminInternalSquads) {
        try {
          const res = await window.api.getAdminInternalSquads();
          if (res && res.ok && Array.isArray(res.squads)) {
            window._adminInternalSquads = res.squads;
          }
        } catch (e) {
          console.error('Failed to load internal squads', e);
        }
      }
    },

    closeCreateUserModal() {
      const modal = $('createUserModal');
      if (modal) modal.classList.add('hidden');
    },

    onUsernameInput(val) {
      if (this._usernameCheckTimer) clearTimeout(this._usernameCheckTimer);
      const statusEl = $('createUserUsernameStatus');
      if (!statusEl) return;

      const trimmed = (val || '').trim();
      if (!trimmed) {
        statusEl.className = 'text-[11px] font-medium hidden';
        statusEl.innerText = '';
        return;
      }

      if (trimmed.length < 3) {
        statusEl.className = 'text-[11px] font-medium text-amber-400 block mt-1';
        statusEl.innerText = '⚠️ حداقل 3 کاراکتر انگلیسی وارد کنید';
        return;
      }

      if (!/^[a-zA-Z0-9_-]{3,32}$/.test(trimmed)) {
        statusEl.className = 'text-[11px] font-medium text-rose-400 block mt-1';
        statusEl.innerText = '✕ فقط حروف انگلیسی، اعداد، _ و - مجاز است';
        return;
      }

      statusEl.className = 'text-[11px] font-medium text-slate-400 block mt-1';
      statusEl.innerText = 'در حال بررسی نام کاربری در پنل...';

      this._usernameCheckTimer = setTimeout(async () => {
        try {
          const res = await window.api.checkAdminUsername(trimmed);
          if (res && res.ok) {
            if (res.available) {
              statusEl.className = 'text-[11px] font-medium text-emerald-400 block mt-1';
              statusEl.innerText = '✓ این نام کاربری آزاد است';
            } else {
              statusEl.className = 'text-[11px] font-medium text-rose-400 block mt-1';
              statusEl.innerText = res.error || '✕ این نام کاربری قبلاً در پنل ثبت شده است';
            }
          }
        } catch (e) {
          console.error('Check username error:', e);
        }
      }, 300);
    },

    async openPlanPickerModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      const modal = $('planPickerModal');
      const list = $('planPickerList');
      if (!modal || !list) return;

      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');

      // Ensure plans are loaded
      let plans = (window.adminPlansData && window.adminPlansData.length)
        ? window.adminPlansData
        : (window.adminData && window.adminData.plans ? window.adminData.plans : (window._lastPickerPlans || []));
      if (!plans.length && window.api && window.api.getAdminPlans) {
        try {
          const res = await window.api.getAdminPlans();
          if (res && res.ok && Array.isArray(res.plans)) {
            plans = res.plans;
            window.adminPlansData = plans;
            if (window.adminData) window.adminData.plans = plans;
          }
        } catch (e) {
          console.error('Failed to load plans for plan picker modal', e);
        }
      }
      window._lastPickerPlans = plans;

      // Filter ONLY complete packages (traffic_gb > 0 && duration_days > 0)
      const completePlans = plans.filter(p => p.is_active !== false && p.traffic_gb > 0 && p.duration_days > 0);
      const selectedId = $('createUserSelectedPlanId')?.value || '';

      const BADGE_MAP = {
        'bestseller': '🔥 پرفروش‌ترین',
        'best seller': '🔥 پرفروش‌ترین',
        'popular': '⭐ محبوب‌ترین',
        'economic': '🌱 اقتصادی',
        'vip': '👑 پیشنهاد ویژه',
        'gaming': '🎮 ویژه گیمینگ',
        'antifilter': '🛡 ضد فیلتر',
        'speed': '⚡️ فوق سریع',
        'stream': '🎬 ویژه استریم',
        'family': '👨‍👩‍👧 چند کاربره',
        'tunnel': '🚇 تانل (اختصاصی)',
        'iran': '🇮🇷 سرور ایران',
        'special': '✨ ویژه'
      };

      let html = `
        <div data-act="adminActions.selectCreateUserPlan" data-arg="custom" dir="rtl" class="p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 ${selectedId === 'custom' ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset hover:border-slate-500/50'}">
          <div class="min-w-0 flex-1 text-right">
            <span class="font-bold t-main text-xs block">تنظیمات سفارشی (دستی)</span>
            <span class="text-[11px] t-muted block mt-0.5">تعیین دستی حجم، روز و محدودیت دلخواه</span>
          </div>
          <div class="shrink-0 text-left">
            <span class="px-2 py-0.5 text-[10px] rounded-lg border border-blue-500/30 text-blue-400 bg-blue-500/10 font-bold font-sans">Manual</span>
          </div>
        </div>
      `;

      if (completePlans.length === 0) {
        html += `
          <div class="p-4 text-center text-slate-400 text-xs">
            بسته کاملی تعریف نشده است.
          </div>
        `;
      } else {
        html += completePlans.map(p => {
          const isSelected = String(selectedId) === String(p.id);
          const bKey = (p.badge || '').toLowerCase().trim();
          const badgeText = BADGE_MAP[bKey] || (p.badge ? escapeHtml(p.badge) : '');
          let badgeClass = 'border-blue-500/40 text-blue-500 dark:text-blue-400 bg-blue-500/10';
          if (bKey.includes('vip')) badgeClass = 'border-rose-500/40 text-rose-500 dark:text-rose-400 bg-rose-500/10';
          else if (bKey.includes('seller')) badgeClass = 'border-amber-500/40 text-amber-500 dark:text-amber-400 bg-amber-500/10';
          else if (bKey.includes('popular')) badgeClass = 'border-purple-500/40 text-purple-500 dark:text-purple-400 bg-purple-500/10';
          else if (bKey.includes('eco') || bKey.includes('iran')) badgeClass = 'border-emerald-500/40 text-emerald-500 dark:text-emerald-400 bg-emerald-500/10';
          const badgeHtml = badgeText ? `<span dir="rtl" class="px-1.5 py-0.5 text-[11px] rounded border font-semibold whitespace-nowrap ${badgeClass}">${badgeText}</span>` : '';
          const priceLabel = p.price ? (typeof fmtMoney === 'function' ? fmtMoney(p.price) : `${p.price} تومان`) : '';

          return `
            <div data-act="adminActions.selectCreateUserPlan" data-arg="${escapeHtml(String(p.id))}" dir="ltr" class="p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-2.5 ${isSelected ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset hover:border-slate-500/50'}">
              <div class="min-w-0 flex-1 text-left space-y-1">
                <div class="flex items-center gap-1.5 min-w-0">
                  <span class="font-bold t-main text-xs whitespace-nowrap">${escapeHtml(p.name)}</span>
                  ${badgeHtml ? `<span class="shrink-0 whitespace-nowrap inline-flex">${badgeHtml}</span>` : ''}
                </div>
                <div class="flex items-center gap-2 text-[11px] t-muted font-sans whitespace-nowrap">
                  <span class="text-cyan-600 dark:text-cyan-300 font-bold inline-flex items-center gap-0.5"><span class="font-sans font-bold">${toEnglishDigits(p.traffic_gb)}</span><span>GB</span></span>
                  <span>•</span>
                  <span class="text-amber-600 dark:text-amber-300 font-bold">${p.duration_days} روز</span>
                </div>
              </div>
              ${priceLabel ? `<div class="shrink-0 text-right font-sans whitespace-nowrap"><span class="font-bold text-xs t-main font-sans" dir="rtl">${escapeHtml(priceLabel)}</span></div>` : ''}
            </div>
          `;
        }).join('');
      }

      list.innerHTML = html;
    },

    closePlanPickerModal() {
      const modal = $('planPickerModal');
      if (modal) modal.classList.add('hidden');
    },

    async openSquadPickerModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      const modal = $('squadPickerModal');
      const list = $('squadPickerList');
      if (!modal || !list) return;

      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');

      const currentVal = $('createUserSquadSelect')?.value || '';

      list.innerHTML = '<div class="p-4 text-center t-muted text-xs">در حال بارگذاری اسکوادها...</div>';

      let squads = window._adminInternalSquads || [];
      if (!squads.length && window.api && window.api.getAdminInternalSquads) {
        try {
          const res = await window.api.getAdminInternalSquads();
          if (res && res.ok && Array.isArray(res.squads)) {
            squads = res.squads;
            window._adminInternalSquads = squads;
          }
        } catch (e) {
          console.error('Failed to load squads for picker', e);
        }
      }

      let html = '';
      if (squads.length === 0) {
        html = '<div class="p-4 text-center t-muted text-xs">هیچ اسکواد داخلی در پنل یافت نشد.</div>';
      }

      squads.forEach(sq => {
        const sqId = sq.uuid || sq.id;
        const sqName = sq.name || sq.uuid || 'Squad';
        const isSelected = String(currentVal) === String(sqId);
        html += `
          <div data-squad-uuid="${escapeHtml(sqId)}" data-squad-name="${escapeHtml(sqName)}" dir="ltr" class="p-3 rounded-2xl btn-pick-create-squad border transition cursor-pointer flex items-center justify-between gap-3 ${isSelected ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset hover:border-slate-500/50'}">
            <div class="flex items-center gap-2 min-w-0 flex-1">
              <span class="text-sm shrink-0 leading-none">🧩</span>
              <span class="text-xs font-bold truncate ${isSelected ? 't-info' : 't-main'}">${escapeHtml(sqName)}</span>
            </div>
            ${isSelected ? '<span class="w-5 h-5 rounded-full bg-blue-500/20 text-blue-400 border border-blue-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
          </div>
        `;
      });

      list.innerHTML = html;
      if (typeof window.delegateClick === 'function') {
        window.delegateClick(list, '.btn-pick-create-squad', el => {
          window.adminActions.selectCreateUserSquad(el.dataset.squadUuid || '', el.dataset.squadName || '', '🧩');
        });
      }
    },

    closeSquadPickerModal() {
      $('squadPickerModal')?.classList.add('hidden');
    },

    selectCreateUserSquad(uuid, name, icon = '🧩') {
      const input = $('createUserSquadSelect');
      const label = $('createUserSquadLabel');
      const iconEl = $('createUserSquadIcon');
      if (input) input.value = uuid;
      if (label) label.innerText = name;
      if (iconEl) iconEl.innerText = icon;
      this.closeSquadPickerModal();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    selectCreateUserPlan(planId) {
      this.closePlanPickerModal();
      if (window.hapticFeedback) window.hapticFeedback('selection');

      const selectedIdEl = $('createUserSelectedPlanId');
      const iconEl = $('createUserPlanIcon');
      const labelEl = $('createUserPlanLabel');
      const trafficInput = $('createUserTraffic');
      const durationInput = $('createUserDuration');
      const hwidInput = $('createUserHwid');
      const squadSelect = $('createUserSquadSelect');

      if (selectedIdEl) selectedIdEl.value = planId;

      if (planId === 'custom') {
        if (iconEl) iconEl.innerText = '⚙️';
        if (labelEl) labelEl.innerText = 'تنظیمات سفارشی (دستی)';
        return;
      }

      const plans = (window.adminPlansData && window.adminPlansData.length)
        ? window.adminPlansData
        : (window._lastPickerPlans || (window.adminData && window.adminData.plans) || []);
      const plan = plans.find(p => String(p.id) === String(planId));
      if (!plan) return;

      const trafficLabel = fmtTraffic(plan.traffic_gb, { html: false });
      const pEmojiMatches = (plan.name || '').match(/(?:[\u{1F1E6}-\u{1F1FF}]{2}|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\u2600-\u27BF]|\p{Extended_Pictographic}|\p{Emoji_Presentation})/gu);
      let pIcon = (pEmojiMatches && pEmojiMatches[0]) ? pEmojiMatches[0] : (Number(plan.traffic_gb) > 0 && Number(plan.duration_days) === 0 ? 'zap' : (Number(plan.traffic_gb) === 0 && Number(plan.duration_days) > 0 ? 'clock' : 'package'));
      if (iconEl) iconEl.innerHTML = typeof uiEmojiIcon === 'function' ? uiEmojiIcon(pIcon, 'w-4 h-4') : pIcon;
      if (labelEl) labelEl.innerText = `${plan.name} (${trafficLabel} - ${plan.duration_days} روز)`;
      if (trafficInput) {
        trafficInput.value = plan.traffic_gb != null ? plan.traffic_gb : 0;
        trafficInput.dispatchEvent(new Event('input', { bubbles: true }));
      }
      if (durationInput) {
        durationInput.value = plan.duration_days != null ? plan.duration_days : 30;
        durationInput.dispatchEvent(new Event('input', { bubbles: true }));
      }
      if (hwidInput) {
        hwidInput.value = plan.hwid_limit || '';
        hwidInput.dispatchEvent(new Event('input', { bubbles: true }));
      }

      if (plan.squad_uuid) {
        if (squadSelect) squadSelect.value = plan.squad_uuid;
        const squads = window._adminInternalSquads || [];
        const sq = squads.find(s => (s.uuid || s.id) === plan.squad_uuid);
        if ($('createUserSquadLabel')) $('createUserSquadLabel').innerText = sq ? (sq.name || sq.uuid) : 'اسکواد بسته انتخابی';
        if ($('createUserSquadIcon')) $('createUserSquadIcon').innerText = '🧩';
      }
    },

    onPlanSelectChange() {
      // Legacy fallback
    },

    async submitCreateUser() {
      const telegramIdInput = $('createUserTelegramId');
      const usernameInput = $('createUserUsername');
      const trafficInput = $('createUserTraffic');
      const durationInput = $('createUserDuration');
      const hwidInput = $('createUserHwid');
      const squadSelect = $('createUserSquadSelect');
      const submitBtn = $('createUserSubmitBtn');

      const telegram_id = (telegramIdInput ? telegramIdInput.value : '').trim();
      if (!telegram_id) {
        if (window.showToast) window.showToast('شناسه عددی تلگرام الزامی است.', 'error');
        if (telegramIdInput) telegramIdInput.focus();
        return;
      }

      const username = (usernameInput ? usernameInput.value : '').trim();
      const traffic_gb = trafficInput ? parseFloat(trafficInput.value) || 0 : 0;
      const duration_days = durationInput ? parseInt(durationInput.value, 10) || 30 : 30;
      const hwid_limit = hwidInput && hwidInput.value.trim() ? parseInt(hwidInput.value.trim(), 10) : null;
      const squad_uuid = squadSelect && squadSelect.value ? squadSelect.value.trim() : null;
      if (!squad_uuid) {
        if (window.showToast) window.showToast('انتخاب اسکواد داخلی الزامی است.', 'error');
        this.openSquadPickerModal();
        return;
      }

      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.classList.add('opacity-50', 'pointer-events-none');
      }

      try {
        const res = await window.api.createAdminUser({
          telegram_id: parseInt(telegram_id, 10),
          username: username || undefined,
          traffic_gb,
          duration_days,
          hwid_limit,
          squad_uuids: squad_uuid ? [squad_uuid] : undefined,
        });

        if (res && res.ok) {
          if (window.showToast) window.showToast(res.message || 'کاربر با موفقیت ایجاد شد.', 'success');
          this.closeCreateUserModal();
          // Reload users list
          if (typeof fetchAdminUsers === 'function') {
            fetchAdminUsers(1);
          } else if (typeof window.fetchAdminUsers === 'function') {
            window.fetchAdminUsers(1);
          }
        } else {
          if (window.showToast) window.showToast((res && res.error) || 'خطا در ایجاد کاربر', 'error');
        }
      } catch (err) {
        console.error('submitCreateUser error:', err);
        if (window.showToast) window.showToast('خطای ارتباط با سرور', 'error');
      } finally {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.classList.remove('opacity-50', 'pointer-events-none');
        }
      }
    },

// --- Users Multi-Select & Bulk Actions Modal ---
    toggleUserSelectMode() {
      window.adminUserSelectMode = !window.adminUserSelectMode;
      const btn = $('toggleSelectModeBtn');
      const txt = $('toggleSelectModeBtnText');
      if (window.adminUserSelectMode) {
        if (btn) btn.className = 'py-2 px-1.5 sm:px-2.5 bg-rose-600 hover:bg-rose-500 text-white font-bold text-xs rounded-xl shadow-md flex items-center justify-center gap-1.5 transition active:scale-95 whitespace-nowrap shrink-0';
        if (txt) txt.innerText = 'پایان انتخاب';
      } else {
        if (btn) btn.className = 'py-2 px-1.5 sm:px-2.5 s-success-soft hover:opacity-90 border font-bold text-xs rounded-xl flex items-center justify-center gap-1.5 transition active:scale-95 whitespace-nowrap shadow-xs shrink-0';
        if (txt) txt.innerText = 'انتخاب';
      }
      document.querySelectorAll('.user-select-checkbox-wrap').forEach(el => {
        el.classList.toggle('hidden', !window.adminUserSelectMode);
      });
      this.updateSelectionBar();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    toggleUserSelect(userId) {
      const idStr = String(userId);
      if (window.selectedAdminUsers.has(idStr) || window.selectedAdminUsers.has(Number(userId))) {
        window.selectedAdminUsers.delete(idStr);
        window.selectedAdminUsers.delete(Number(userId));
      } else {
        window.selectedAdminUsers.add(idStr);
      }
      this.updateSelectionBar();
      if (window.currentAdminUsersList) {
        renderUsersList(window.currentAdminUsersList);
      }
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    selectAllVisibleUsers() {
      if (!window.currentAdminUsersList) return;
      window.currentAdminUsersList.forEach(u => {
        if (u.telegram_id) window.selectedAdminUsers.add(String(u.telegram_id));
      });
      this.updateSelectionBar();
      renderUsersList(window.currentAdminUsersList);
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    clearSelectedUsers() {
      window.selectedAdminUsers.clear();
      this.updateSelectionBar();
      if (window.currentAdminUsersList) {
        renderUsersList(window.currentAdminUsersList);
      }
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    updateSelectionBar() {
      const count = window.selectedAdminUsers.size;
      const countEl = $('usersSelectedCount');
      if (countEl) countEl.innerText = String(count);
      const bar = $('usersBulkSelectionBar');
      if (bar) bar.classList.toggle('hidden', count === 0);

      const targetLabel = $('bulkSelectedTargetLabel');
      if (targetLabel) targetLabel.innerText = `${count} کاربر انتخاب‌شده`;
    },

    currentBulkActionType: 'add_traffic',

    async openBulkUsersModal(preferredTarget) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      const modal = $('bulkUsersModal');
      if (modal) modal.classList.remove('hidden');

      const count = window.selectedAdminUsers.size;
      const targetLabel = $('bulkSelectedTargetLabel');
      if (targetLabel) targetLabel.innerText = `${count} کاربر انتخاب‌شده`;

      this.setBulkActionType('add_traffic');
      this.selectBulkStatus($('bulkStatusSelect')?.value || 'EXPIRED', true);
      if (preferredTarget === 'selected' || (count > 0 && !preferredTarget)) {
        this.onBulkTargetChange('selected');
      } else {
        this.onBulkTargetChange('all_active');
      }

      const valInput = $('bulkAmountInput');
      if (valInput) valInput.value = '5';
      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    closeBulkUsersModal() {
      const modal = $('bulkUsersModal');
      if (modal) modal.classList.add('hidden');
      this.closeBulkStatusPickerModal();
    },

    async openBulkStatusPickerModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      const modal = $('bulkStatusPickerModal');
      const list = $('bulkStatusPickerList');
      if (!modal || !list) return;

      const currentStatus = $('bulkStatusSelect')?.value || 'EXPIRED';
      const options = [
        {
          value: 'EXPIRED',
          icon: '❌',
          label: 'منقضی‌شده (EXPIRED)',
          desc: 'کاربرانی که مهلت زمانی سرویس آن‌ها به پایان رسیده است',
          activeCls: 'bg-rose-500/15 border-rose-500 shadow-sm',
        },
        {
          value: 'LIMITED',
          icon: '⚠️',
          label: 'پایان ترافیک / محدودشده (LIMITED)',
          desc: 'کاربرانی که حجم اشتراک آن‌ها تمام شده یا محدود شده‌اند',
          activeCls: 'bg-amber-500/15 border-amber-500 shadow-sm',
        },
        {
          value: 'DISABLED',
          icon: '⛔',
          label: 'غیرفعال‌شده (DISABLED)',
          desc: 'کاربران غیرفعال‌شده به صورت دستی توسط مدیریت',
          activeCls: 'bg-slate-500/20 border-indigo-500 shadow-sm',
        },
      ];

      list.innerHTML = options.map(opt => {
        const isSelected = currentStatus === opt.value;
        return `
          <div data-act="adminActions.selectBulkStatus" data-arg="${escapeHtml(String(opt.value))}" class="p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 ${isSelected ? opt.activeCls : 'card-inset hover:border-slate-500/50'} active:scale-[0.98]">
            <div class="flex items-center gap-2.5 min-w-0">
              <span class="text-lg shrink-0">${opt.icon}</span>
              <div class="min-w-0">
                <b class="text-xs t-main block truncate">${opt.label}</b>
                <span class="text-[11px] t-muted block mt-0.5 leading-snug">${opt.desc}</span>
              </div>
            </div>
            ${isSelected ? '<span class="w-5 h-5 rounded-full bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
          </div>
        `;
      }).join('');

      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    closeBulkStatusPickerModal() {
      $('bulkStatusPickerModal')?.classList.add('hidden');
    },

    selectBulkStatus(status = 'EXPIRED', silent = false) {
      const META = {
        EXPIRED: { icon: uiIcon('cross', 'w-4 h-4 text-rose-500 inline-block'), label: 'منقضی‌شده (EXPIRED)' },
        LIMITED: { icon: uiIcon('warning', 'w-4 h-4 text-amber-500 inline-block'), label: 'پایان ترافیک / محدودشده (LIMITED)' },
        DISABLED: { icon: uiIcon('ban', 'w-4 h-4 text-slate-400 inline-block'), label: 'غیرفعال‌شده (DISABLED)' },
      };
      const chosen = META[status] ? status : 'EXPIRED';
      const input = $('bulkStatusSelect');
      const iconEl = $('bulkStatusPickerIcon');
      const labelEl = $('bulkStatusPickerLabel');
      if (input) input.value = chosen;
      if (iconEl) iconEl.innerHTML = META[chosen].icon;
      if (labelEl) labelEl.innerText = META[chosen].label;
      if (!silent) {
        this.closeBulkStatusPickerModal();
        if (window.hapticFeedback) window.hapticFeedback('selection');
      }
    },

    onBulkTargetChange(target = 'all_active') {
      const hiddenInput = $('bulkTargetSelect');
      if (hiddenInput) hiddenInput.value = target;

      const cards = {
        all_active: $('bulkTargetCard_active'),
        by_status: $('bulkTargetCard_status'),
        selected: $('bulkTargetCard_selected'),
        all_panel: $('bulkTargetCard_all'),
      };

      const activeClass = 'p-2 rounded-xl border border-blue-500 bg-blue-500/10 cursor-pointer flex flex-col items-center text-center gap-0.5 transition shadow-sm';
      const inactiveClass = 'p-2 rounded-xl border border-card-border card-inset cursor-pointer flex flex-col items-center text-center gap-0.5 transition hover:border-cyan-500/40';

      Object.entries(cards).forEach(([k, card]) => {
        if (!card) return;
        card.className = (k === target) ? activeClass : inactiveClass;
      });

      const statusDrop = $('bulkStatusDropdownContainer');
      if (statusDrop) statusDrop.classList.toggle('hidden', target !== 'by_status');

      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    setBulkActionType(type = 'add_traffic') {
      this.currentBulkActionType = type;
      const trafficBtn = $('bulkTypeBtn_traffic');
      const daysBtn = $('bulkTypeBtn_days');
      const delBtn = $('bulkTypeBtn_delete');
      const labelEl = $('bulkAmountLabel');
      const inputEl = $('bulkAmountInput');
      const amountContainer = $('bulkAmountContainer');
      const warningBox = $('bulkWarningBox');
      const warningText = $('bulkWarningText');
      const submitBtn = $('bulkSubmitBtn');
      const submitText = $('bulkSubmitText');

      const activeBlue = 'py-2 rounded-xl font-bold bg-blue-600 text-white shadow-md text-center flex items-center justify-center gap-1 transition active:scale-95';
      const activeRed = 'py-2 rounded-xl font-bold bg-rose-600 text-white shadow-md text-center flex items-center justify-center gap-1 transition active:scale-95';
      const inactive = 'py-2 rounded-xl font-semibold t-muted hover:t-main hover:bg-slate-500/10 text-center flex items-center justify-center gap-1 transition active:scale-95';

      if (trafficBtn) trafficBtn.className = (type === 'add_traffic') ? activeBlue : inactive;
      if (daysBtn) daysBtn.className = (type === 'add_days') ? activeBlue : inactive;
      if (delBtn) delBtn.className = (type === 'delete_users') ? activeRed : inactive;

      if (type === 'delete_users') {
        if (amountContainer) amountContainer.classList.add('hidden');
        if (warningBox) warningBox.className = 'p-2.5 bg-amber-500/10 border border-amber-500/30 rounded-xl text-[10.5px] text-amber-700 dark:text-amber-300 font-medium leading-relaxed flex items-start gap-1.5';
        if (warningText) warningText.innerText = 'هشدار حساس: کاربران انتخاب‌شده به طور کامل و غیرقابل بازگشت از پنل رمناویو حذف خواهند شد.';
        if (submitBtn) submitBtn.className = 'w-full bg-gradient-to-r from-rose-600 to-red-600 hover:from-rose-500 hover:to-red-500 text-white font-bold text-xs py-2.5 rounded-xl transition shadow active:scale-95 flex items-center justify-center gap-1.5';
        if (submitText) submitText.innerText = 'حذف دائم کاربران';
      } else {
        if (amountContainer) amountContainer.classList.remove('hidden');
        if (warningBox) warningBox.className = 'p-2.5 bg-amber-500/10 border border-amber-500/30 rounded-xl text-[10.5px] text-amber-700 dark:text-amber-300 font-medium leading-relaxed flex items-start gap-1.5';
        if (warningText) warningText.innerText = 'این عملیات به صورت مستقیم در پنل رمناویو اعمال می‌شود و حجم یا روز مشخص‌شده به تمام کاربران منتخب افزوده خواهد شد.';
        if (submitBtn) submitBtn.className = 'w-full bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white font-bold text-xs py-2.5 rounded-xl transition shadow active:scale-95 flex items-center justify-center gap-1.5';
        if (submitText) submitText.innerText = 'اعمال عملیات گروهی';

        if (type === 'add_traffic') {
          if (labelEl) labelEl.innerText = 'مقدار حجم هدیه (گیگابایت):';
          if (inputEl) inputEl.value = '5';
        } else {
          if (labelEl) labelEl.innerText = 'تعداد روز تمدید:';
          if (inputEl) inputEl.value = '7';
        }
      }

      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    async submitBulkUsersAction() {
      const type = this.currentBulkActionType;
      const target = $('bulkTargetSelect')?.value || 'all_active';
      const targetStatus = $('bulkStatusSelect')?.value || 'EXPIRED';

      let amount = 0;
      if (type !== 'delete_users') {
        amount = parseInt($('bulkAmountInput')?.value, 10);
        if (!amount || amount <= 0) {
          if (window.showToast) window.showToast('⚠️ لطفاً مقدار عددی معتبری وارد کنید.');
          return;
        }
      }

      if (target === 'selected' && window.selectedAdminUsers.size === 0) {
        if (window.showToast) window.showToast('⚠️ هیچ کاربری انتخاب نشده است. لطفاً ابتدا کاربران مورد نظر را تیک بزنید.');
        return;
      }

      if (type === 'delete_users' && (target === 'all_panel' || target === 'all')) {
        if (window.showToast) window.showToast('⚠️ حذف همگانی تمام کاربران پنل مجاز نیست.');
        return;
      }

      let confirmMsg = '';
      if (type === 'delete_users') {
        const targetDesc = target === 'selected' ? `${window.selectedAdminUsers.size} کاربر انتخاب‌شده` : (target === 'by_status' ? `کاربران وضعیت ${targetStatus}` : 'تمام کاربران فعال');
        confirmMsg = `🚨 آیا از حذف کامل و دائم ${targetDesc} از پنل اطمینان قطعی دارید؟ این عمل غیرقابل بازگشت است.`;
      } else {
        const typeText = type === 'add_traffic' ? `${amount} گیگابایت حجم` : `${amount} روز اعتبار`;
        const targetDesc = target === 'selected' ? `${window.selectedAdminUsers.size} کاربر انتخاب‌شده` : (target === 'by_status' ? `کاربران وضعیت ${targetStatus}` : (target === 'all_active' ? 'تمام کاربران فعال' : 'تمام کاربران پنل'));
        confirmMsg = `آیا از اعمال گروهی (${typeText}) برای ${targetDesc} اطمینان دارید؟`;
      }

      const confirmed = window.showConfirmModal
        ? await window.showConfirmModal({
            title: type === 'delete_users' ? 'حذف گروهی کاربران' : 'تایید عملیات گروهی',
            message: confirmMsg,
            confirmText: type === 'delete_users' ? 'بله، حذف کن' : 'تایید و اجرا',
            isDanger: type === 'delete_users',
          })
        : false;
      if (!confirmed) return;

      const btn = $('bulkSubmitBtn');
      const txt = $('bulkSubmitText');
      const spin = $('bulkSubmitSpinner');

      if (btn) btn.disabled = true;
      if (spin) spin.classList.remove('hidden');
      if (txt) txt.innerText = 'در حال انجام عملیات...';

      try {
        const payload = {
          action_type: type,
          amount: amount,
          value: amount,
          target: target,
          audience: target,
          target_status: targetStatus,
          user_ids: Array.from(window.selectedAdminUsers),
          confirm: type === 'delete_users' ? 'DELETE' : undefined,
        };

        const res = await window.api.bulkUsersAction(payload);
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ ${res.message || 'عملیات با موفقیت انجام شد'}`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          this.closeBulkUsersModal();
          if (target === 'selected') {
            this.clearSelectedUsers();
          }
          if (window.syncAdminOverview) window.syncAdminOverview(true);
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || res?.message || 'خطا در انجام عملیات'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (err) {
        if (window.showToast) window.showToast('خطای شبکه در ارتباط با سرور.');
      } finally {
        if (btn) btn.disabled = false;
        if (spin) spin.classList.add('hidden');
        if (txt) txt.innerText = (type === 'delete_users') ? 'حذف دائم کاربران' : 'اعمال عملیات گروهی';
      }
    }
  });

  // Global exports
  window.fetchAdminUsers = fetchAdminUsers;
})(window);
