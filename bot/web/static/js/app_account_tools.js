/**
 * RemnaStore Pro - Lazy Account Tools Module (app_account_tools.js)
 * Subscription Configs Modal + Protocol Filter, Revoke Sub Modal,
 * Support Chat Widget, and Profile Achievement Badges.
 */
(function (window) {
  'use strict';

  const $ = id => document.getElementById(id);
  const _tr = (fa, en) => (typeof window._appTr === 'function' ? window._appTr(fa, en) : fa);
  const _isEn = () => Boolean(typeof window._appIsEn === 'function' ? window._appIsEn() : false);
  const _haptic = (type) => { if (typeof window.hapticFeedback === 'function') window.hapticFeedback(type); };
  const _toast = (msg, type, ms) => { if (typeof window.showToast === 'function') window.showToast(msg, type, ms); };
  const _escape = (s) => (typeof window.escapeHtml === 'function' ? window.escapeHtml(s) : String(s ?? ''));
  const _openModal = (id) => { if (typeof window.openModal === 'function') window.openModal(id); };
  const _closeModal = (id) => { if (typeof window.closeModal === 'function') window.closeModal(id); };
  const _syncBackBtn = () => { if (typeof window.syncTelegramBackButton === 'function') window.syncTelegramBackButton(); };

  // 1. Subscription Configs Modal + Protocol Filter
  let _currentConfigsList = [];
  let _activeCfgFilter = 'all';

  function _isIpv6Config(c) {
    if (!c) return false;
    if (typeof c.is_ipv6 === 'boolean') return c.is_ipv6;
    const haystack = `${c.name || ''} ${c.uri || ''}`;
    return /(?:^|[^a-z0-9])(ipv6|v6)(?:$|[^a-z0-9])/i.test(haystack) || /\[[0-9a-fA-F:]+:[0-9a-fA-F:]+\]/.test(haystack);
  }

  function renderConfigsCards(configs) {
    const configsModalList = $('configsModalList');
    const configsModalCount = $('configsModalCount');
    const filterBar = $('configsProtoFilterBar');
    _currentConfigsList = Array.isArray(configs) ? configs : [];
    const isEn = _isEn();

    if (filterBar) {
      const catCounts = new Map([['all', _currentConfigsList.length]]);
      let ipv6Count = 0;
      _currentConfigsList.forEach(c => {
        const cat = String(c.category || c.protocol || 'other').toLowerCase();
        catCounts.set(cat, (catCounts.get(cat) || 0) + 1);
        if (_isIpv6Config(c)) ipv6Count += 1;
      });
      if (ipv6Count > 0) {
        catCounts.set('ipv6', ipv6Count);
      }
      if (!catCounts.has(_activeCfgFilter)) {
        _activeCfgFilter = 'all';
      }
      if (_currentConfigsList.length > 0 && catCounts.size > 2) {
        const labelMap = {
          all: isEn ? 'All' : 'همه',
          reality: 'Reality',
          vless: 'WS',
          hysteria2: 'Hysteria2',
          vmess: 'VMess',
          tuic: 'TUIC',
          trojan: 'Trojan',
          wg: 'WireGuard',
          ipv6: 'IPv6',
          other: isEn ? 'Other' : 'سایر',
        };
        filterBar.innerHTML = Array.from(catCounts.entries()).map(([cat, cnt]) => {
          const isAct = _activeCfgFilter === cat;
          const lbl = labelMap[cat] || cat.toUpperCase();
          return `<button type="button" data-cfg-cat="${_escape(cat)}" class="cfg-filter-pill px-2.5 py-1 rounded-xl text-[10px] font-bold whitespace-nowrap shrink-0 border transition ${isAct ? 'bg-cyan-600 text-white border-cyan-500 shadow-sm' : 'card-inset border-card-border t-muted hover:border-cyan-500/40'}">${_escape(lbl)} (${cnt})</button>`;
        }).join('');
        filterBar.classList.remove('hidden');
        filterBar.querySelectorAll('.cfg-filter-pill').forEach(pill => {
          pill.addEventListener('click', () => {
            _activeCfgFilter = pill.getAttribute('data-cfg-cat') || 'all';
            renderConfigsCards(_currentConfigsList);
            _haptic('selection');
          });
        });
      } else {
        filterBar.classList.add('hidden');
      }
    }

    const filteredConfigs = _activeCfgFilter === 'all'
      ? _currentConfigsList
      : (_activeCfgFilter === 'ipv6'
          ? _currentConfigsList.filter(_isIpv6Config)
          : _currentConfigsList.filter(c => String(c.category || c.protocol || 'other').toLowerCase() === _activeCfgFilter));

    if (configsModalCount) {
      configsModalCount.innerText = isEn ? `${filteredConfigs.length} configs` : `${filteredConfigs.length} کانفیگ`;
    }
    if (!configsModalList) return;

    configsModalList.removeAttribute?.('aria-busy');
    configsModalList.innerHTML = filteredConfigs.map(c => {
      const safeName = _escape(c.name || _tr('کانفیگ سرور', 'Server Config'));
      const protoBadge = _escape(c.badge || (c.protocol || 'vpn').toUpperCase());
      const opHint = c.operator_hint ? `<span class="text-[9.5px] t-accent bg-cyan-500/10 border border-cyan-500/20 px-1.5 py-0.5 rounded-md truncate max-w-[140px]">${_escape(c.operator_hint)}</span>` : '';

      return `
        <div class="config-row-item card-inset p-2.5 rounded-xl flex items-center justify-between gap-2.5 transition hover:border-slate-500 border border-card-border" dir="ltr">
          <div class="flex items-center gap-2 overflow-hidden flex-1 min-w-0">
            <span class="w-7 h-7 rounded-xl bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center shrink-0">
              <img src="/static/img/icons/zap.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" width="14" height="14" alt="" />
            </span>
            <div class="min-w-0 flex-1 text-left" dir="ltr">
              <span class="text-xs font-bold t-main truncate block config-name-label" dir="ltr" title="${safeName}">${safeName}</span>
              <div class="flex items-center gap-1.5 mt-0.5 flex-wrap">
                <span class="text-[10px] t-muted font-sans font-semibold">${protoBadge}</span>
                ${opHint}
              </div>
            </div>
          </div>
          <div class="flex items-center gap-1.5 shrink-0">
            <button type="button" class="copy-single-cfg-btn w-8 h-8 rounded-xl card-inset border border-card-border flex items-center justify-center transition active:scale-90 hover:border-cyan-500/40 t-muted hover:t-accent" data-uri="${encodeURIComponent(c.uri)}" title="${_tr('کپی کانفیگ', 'Copy config')}">
              <img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="${_tr('کپی', 'Copy')}" />
            </button>
            <button type="button" class="qr-single-cfg-btn w-8 h-8 rounded-xl card-inset border border-card-border flex items-center justify-center transition active:scale-90 hover:border-cyan-500/40 t-muted hover:t-accent" data-uri="${encodeURIComponent(c.uri)}" data-name="${encodeURIComponent(c.name)}" title="${_tr('نمایش کیوآرکد', 'Show QR Code')}">
              <img src="/static/img/icons/qr.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="QR" />
            </button>
          </div>
        </div>
      `;
    }).join('');
    window.applyStaggerReveal?.(configsModalList, '.config-row-item', 10);

    configsModalList.querySelectorAll('.copy-single-cfg-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const uri = decodeURIComponent(btn.getAttribute('data-uri') || '');
        if (uri) {
          copyToClipboard(uri, _tr('کانفیگ اختصاصی با موفقیت در کلیپ‌بورد کپی شد.', 'Config copied to clipboard.'));
          _haptic('success');
          btn.innerHTML = `<img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="${_tr('کپی شد', 'Copied')}" />`;
          setTimeout(() => {
            btn.innerHTML = `<img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="${_tr('کپی', 'Copy')}" />`;
          }, 1800);
        }
      });
    });

    configsModalList.querySelectorAll('.qr-single-cfg-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const uri = decodeURIComponent(btn.getAttribute('data-uri') || '');
        if (uri) {
          window.currentModalQrUri = uri;
          const modalQrImg = $('modalQrImage');
          if (modalQrImg) {
            if (typeof window.setAuthQrImage === 'function') {
              window.setAuthQrImage(modalQrImg, uri);
            } else {
              modalQrImg.src = `/api/user/qr?text=${encodeURIComponent(uri)}`;
            }
          }
          _openModal('qrModal');
          _syncBackBtn();
        }
      });
    });
  }

  function bindConfigsModalInner() {
    const configsModal = $('configsModal');
    if (!configsModal || configsModal.dataset.cfgBound === '1') return;
    configsModal.dataset.cfgBound = '1';

    $('closeConfigsModalBtn')?.addEventListener('click', () => {
      _closeModal('configsModal');
      _syncBackBtn();
    });

    configsModal.addEventListener('click', (e) => {
      if (e.target === configsModal) {
        _closeModal('configsModal');
        _syncBackBtn();
      }
    });

    $('copyAllConfigsBtn')?.addEventListener('click', () => {
      if (!_currentConfigsList || _currentConfigsList.length === 0) {
        _toast(_tr('⚠️ کانفیگی برای کپی یافت نشد.', '⚠️ No configs available to copy.'));
        return;
      }
      const allUris = _currentConfigsList.map(c => c.uri).filter(Boolean).join('\n');
      if (allUris) {
        copyToClipboard(
          allUris,
          _tr(
            `📋 مجموع ${_currentConfigsList.length} کانفیگ با موفقیت در کلیپ‌بورد کپی شد.`,
            `📋 All ${_currentConfigsList.length} configs copied to clipboard.`
          )
        );
        _haptic('success');
      }
    });
  }

  async function loadAndRenderConfigs() {
    const configsModalList = $('configsModalList');
    const configsModalCount = $('configsModalCount');
    if (!configsModalList) return;
    if (!window.lastUserData?.active_sub) {
      configsModalList.innerHTML = `
        <div class="text-center py-6 text-slate-400 text-xs space-y-2">
          <img src="/static/img/icons/phone.svg?v=fl2" class="ui-icon-img w-8 h-8 mx-auto" width="32" height="32" alt="" />
          <div class="leading-relaxed">${_tr('اشتراک فعالی برای نمایش کانفیگ‌ها وجود ندارد.', 'No active subscription to show configs.')}</div>
        </div>
      `;
      if (configsModalCount) configsModalCount.innerText = _tr('0 کانفیگ', '0 configs');
      return;
    }
    configsModalList.innerHTML = typeof window.renderSkeletonCards === 'function'
      ? window.renderSkeletonCards(4)
      : `<div class="skeleton-card space-y-2"><div class="skeleton-line h-3.5 w-3/4"></div><div class="skeleton-line h-2.5 w-1/2"></div></div>`;

    try {
      const targetAccId = window.currentAccountId || window.lastUserData?.active_sub?.account_id || window.lastUserData?.active_sub?.id;
      const res = await window.api.getSubscriptionConfigs(targetAccId);
      const resData = res?.data || res;
      const configs = resData?.configs || res?.configs || [];

      if (configs && configs.length > 0) {
        renderConfigsCards(configs);
      } else {
        _currentConfigsList = [];
        if (configsModalCount) configsModalCount.innerText = _tr('0 کانفیگ', '0 configs');
        const msg = resData?.message || res?.message || resData?.error || res?.error || _tr('کانفیگی در پنل رمنانو یافت نشد.', 'No configs found in panel.');
        configsModalList.innerHTML = `
          <div class="text-center py-6 t-muted text-xs space-y-2">
            <img src="/static/img/icons/warning.svg?v=fl2" class="ui-icon-img w-8 h-8 mx-auto" width="32" height="32" alt="" />
            <div class="leading-relaxed font-medium">${_escape(msg)}</div>
            <div class="pt-2 flex items-center justify-center gap-2">
              <button type="button" id="retryConfigsBtn" class="px-3 py-1.5 rounded-xl s-accent-soft border text-[11px] font-bold transition active:scale-95 inline-flex items-center gap-1.5">
                <img src="/static/img/icons/sync.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" width="14" height="14" alt="" />
                <span>${_tr('تلاش مجدد', 'Retry')}</span>
              </button>
            </div>
          </div>
        `;
        $('retryConfigsBtn')?.addEventListener('click', loadAndRenderConfigs);
      }
    } catch (e) {
      configsModalList.innerHTML = `
        <div class="text-center py-6 t-danger text-xs space-y-2">
          <img src="/static/img/icons/cross.svg?v=fl2" class="ui-icon-img w-8 h-8 mx-auto" width="32" height="32" alt="" />
          <div class="leading-relaxed">${_tr('خطا در دریافت کانفیگ‌ها:', 'Error loading configs:')} ${_escape(e?.message || _tr('ارتباط با سرور برقرار نشد', 'Could not reach server'))}</div>
          <div class="pt-2 flex items-center justify-center gap-2">
            <button type="button" id="retryConfigsBtnErr" class="px-3 py-1.5 rounded-xl s-accent-soft border text-[11px] font-bold transition active:scale-95 inline-flex items-center gap-1.5">
              <img src="/static/img/icons/sync.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" width="14" height="14" alt="" />
              <span>${_tr('تلاش مجدد', 'Retry')}</span>
            </button>
          </div>
        </div>
      `;
      $('retryConfigsBtnErr')?.addEventListener('click', loadAndRenderConfigs);
    }
  }

  async function openConfigsModalTool() {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('app', 'account_modals');
    }
    bindConfigsModalInner();
    _openModal('configsModal');
    _syncBackBtn();
    loadAndRenderConfigs();
  }

  // 2. Revoke Modal
  function bindRevokeModalInner() {
    const revokeModal = $('revokeModal');
    if (!revokeModal || revokeModal.dataset.revokeBound === '1') return;
    revokeModal.dataset.revokeBound = '1';

    const cancelRevokeBtn = $('cancelRevokeBtn');
    const confirmRevokeBtn = $('confirmRevokeBtn');

    cancelRevokeBtn?.addEventListener('click', () => _closeModal('revokeModal'));

    confirmRevokeBtn?.addEventListener('click', async () => {
      const subInput = $('subInput');
      confirmRevokeBtn.disabled = true;
      confirmRevokeBtn.innerText = _tr('در حال صدور لینک جدید...', 'Issuing new link...');
      try {
        const res = await window.api.revokeSub(window.currentAccountId);
        if (res.ok && res.subscription_url) {
          if (subInput) subInput.value = res.subscription_url;
          _closeModal('revokeModal');
          _toast(_tr('🎉 لینک اشتراک قبلی ابطال و لینک جدید با موفقیت صادر شد.', '🎉 Previous link revoked and a new link has been issued.'));
          window.syncUserDataWithApi?.();
        } else {
          _toast(res.error || _tr('خطا در تغییر لینک اشتراک.', 'Error changing subscription link.'), 'error');
        }
      } catch (err) {
        _toast(_tr('خطا در برقراری ارتباط با سرور.', 'Server connection error.'), 'error');
      } finally {
        confirmRevokeBtn.disabled = false;
        confirmRevokeBtn.innerText = _tr('✅ بله، لینک جدید صادر کن', '✅ Yes, Issue New Link');
        _closeModal('revokeModal');
      }
    });
  }

  async function openRevokeModalTool() {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('app', 'account_modals');
    }
    bindRevokeModalInner();
    const targetEl = $('revokeTargetAccountName');
    const curAcc = window.currentAccountId;
    const accounts = window.lastUserData?.accounts || [];
    let accObj = accounts.find(a => String(a.id) === String(curAcc) || String(a.uuid) === String(curAcc));
    if (!accObj && accounts.length > 0) accObj = accounts[0];
    if (targetEl) {
      if (accObj) {
        targetEl.innerText = _isEn()
          ? `Target Account: ${accObj.username || accObj.id}`
          : `اکانت هدف: ${accObj.username || accObj.id}`;
        targetEl.classList.remove('hidden');
      } else {
        targetEl.classList.add('hidden');
      }
    }
    _openModal('revokeModal');
  }

  // 3. Support Chat Widget
  let _chatPollInterval = null;
  let _lastChatMsgCount = 0;

  function renderSupportMessageItem(msg) {
    const isUser = msg.sender === 'user';
    const timeStr = msg.created_at ? toEnglishDigits(msg.created_at) : '';
    const safeText = _escape(msg.text || '').replace(/\n/g, '<br/>');

    const bubble = document.createElement('div');
    if (isUser) {
      bubble.className = 'self-start ml-auto mr-0 max-w-[85%] animate-fadeIn';
      bubble.innerHTML = `
        <div class="chat-user-bubble chat-bubble-user rounded-xl rounded-tr-none p-2.5 leading-relaxed shadow-sm text-right">
          ${safeText}
          <span class="text-[11px] text-blue-500 dark:text-blue-300 block text-left mt-1 font-sans" dir="ltr">${_escape(timeStr)}</span>
        </div>
      `;
    } else {
      bubble.className = 'self-end mr-auto ml-0 max-w-[85%] flex items-start gap-2 animate-fadeIn';
      bubble.innerHTML = `
        <div class="w-6 h-6 rounded-full bg-emerald-600 flex items-center justify-center shrink-0 text-white mt-0.5 shadow-sm">${window.uiIcon('support', 'w-3.5 h-3.5 icon-white')}</div>
        <div class="chat-admin-bubble chat-bubble-admin rounded-xl rounded-tl-none p-2.5 leading-relaxed shadow-md text-right">
          ${safeText}
          <span class="text-[11px] t-muted block text-left mt-1 font-sans" dir="ltr">${_escape(timeStr)}</span>
        </div>
      `;
    }
    return bubble;
  }

  async function loadSupportChatMessages(isSilent = false) {
    const chatLoadingState = $('chatLoadingState');
    const chatEmptyState = $('chatEmptyState');
    const dynamicChatContainer = $('dynamicChatContainer');
    const chatMessages = $('chatMessages');
    try {
      if (!isSilent && chatLoadingState) chatLoadingState.classList.remove('hidden');
      const res = await window.api.getSupportMessages();
      if (chatLoadingState) chatLoadingState.classList.add('hidden');
      if (res.ok) {
        const messages = res.messages || [];
        if (messages.length === 0) {
          if (chatEmptyState) chatEmptyState.classList.remove('hidden');
          if (dynamicChatContainer) dynamicChatContainer.innerHTML = '';
          _lastChatMsgCount = 0;
        } else {
          if (chatEmptyState) chatEmptyState.classList.add('hidden');
          if (messages.length !== _lastChatMsgCount || !isSilent) {
            if (dynamicChatContainer) {
              dynamicChatContainer.innerHTML = '';
              messages.forEach(m => dynamicChatContainer.appendChild(renderSupportMessageItem(m)));
            }
            _lastChatMsgCount = messages.length;
            if (chatMessages) chatMessages.scrollTop = chatMessages.scrollHeight;
          }
        }
      }
    } catch (err) {
      if (chatLoadingState) chatLoadingState.classList.add('hidden');
    }
  }

  function stopSupportChatPolling() {
    if (_chatPollInterval) {
      clearInterval(_chatPollInterval);
      _chatPollInterval = null;
    }
  }

  function startSupportChatPolling() {
    loadSupportChatMessages(false);
    stopSupportChatPolling();
    _chatPollInterval = setInterval(() => {
      const modal = $('supportChatModal');
      if (modal && !modal.classList.contains('hidden')) {
        loadSupportChatMessages(true);
      } else {
        stopSupportChatPolling();
      }
    }, 4000);
  }

  async function handleSendSupportMessage(text) {
    if (!text || !text.trim()) return;
    const chatInput = $('chatInput');
    const chatEmptyState = $('chatEmptyState');
    const dynamicChatContainer = $('dynamicChatContainer');
    const chatMessages = $('chatMessages');
    const cleanText = text.trim();
    if (chatInput) chatInput.value = '';

    if (chatEmptyState) chatEmptyState.classList.add('hidden');
    const tempMsg = {
      sender: 'user',
      text: cleanText,
      created_at: new Date().toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit' }),
    };
    dynamicChatContainer?.appendChild(renderSupportMessageItem(tempMsg));
    _lastChatMsgCount += 1;
    if (chatMessages) chatMessages.scrollTop = chatMessages.scrollHeight;

    try {
      const res = await window.api.sendSupportMessage(cleanText);
      if (!res.ok) {
        _toast(`❌ ${res.error || _tr('خطا در ارسال پیام', 'Failed to send message')}`);
      } else {
        _haptic('success');
      }
    } catch (e) {
      _toast(_tr('خطا در ارسال پیام به سرور.', 'Failed to send message to server.'));
    }
  }

  function bindSupportModalInner() {
    const modal = $('supportChatModal');
    if (!modal || modal.dataset.supportBound === '1') return;
    modal.dataset.supportBound = '1';
    const closeSupportChatBtn = $('closeSupportChatBtn');
    const chatInput = $('chatInput');
    const sendMessageBtn = $('sendMessageBtn');

    closeSupportChatBtn?.addEventListener('click', () => {
      stopSupportChatPolling();
      _closeModal('supportChatModal');
    });

    sendMessageBtn?.addEventListener('click', () => handleSendSupportMessage($('chatInput')?.value));
    chatInput?.addEventListener('keypress', (e) => {
      if (e.key === 'Enter') handleSendSupportMessage($('chatInput')?.value);
    });

    document.querySelectorAll('.quick-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        handleSendSupportMessage(chip.innerText.replace(/^[^\w\s\u0600-\u06FF]+/, '').trim());
      });
    });
  }

  async function openSupportChatTool() {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('app', 'account_modals');
    }
    bindSupportModalInner();
    _openModal('supportChatModal');
    startSupportChatPolling();
  }

  // 4. Profile Badges
  let _renderedBadgesList = [];
  let _selectedBadgeId = null;

  function renderProfileBadges(data) {
    const grid = $('profileBadgesGrid');
    const countEl = $('profileBadgesCount');
    if (!grid || !data) return;

    const user = data.user || {};
    const ach = data.achievements || {};
    const loyalty = data.loyalty || {};
    const wheelStatus = data.wheel_status || {};

    let membershipDays = Number(ach.membership_days || 0);
    if (!membershipDays && user.created_at) {
      const parsed = new Date(user.created_at).getTime();
      if (!isNaN(parsed)) {
        membershipDays = Math.max(0, Math.floor((Date.now() - parsed) / 86400000));
      }
    }
    const wheelStreak = Number(ach.wheel_streak ?? wheelStatus.streak ?? 0);
    const refCount = Number(user.referrals_count || 0);
    const totalSpent = Number(loyalty.total_spent || 0);
    const easterClaimed = Boolean(ach.easter_egg_claimed);
    if (easterClaimed) {
      localStorage.setItem('remna_vip_easter_claimed', '1');
    } else if (ach.easter_egg_claimed === false) {
      localStorage.removeItem('remna_vip_easter_claimed');
    }

    _renderedBadgesList = [
      {
        id: 'veteran',
        title: _tr('همراه باسابقه', 'Loyal Veteran'),
        icon: 'clock',
        unlocked: membershipDays >= 30,
        desc: _tr('بیش از 30 روز از عضویت شما در سرویس می‌گذرد.', 'Member for 30+ days.'),
        activeClass: 'border-cyan-500/50 bg-cyan-500/15 text-cyan-500 dark:text-cyan-300 shadow-[0_0_12px_rgba(6,182,212,0.18)]',
      },
      {
        id: 'vip_easter',
        title: _tr('کاشف بخش ویژه', 'VIP Explorer'),
        icon: 'sparkles',
        unlocked: easterClaimed,
        desc: _tr('پاداش مخفی باشگاه مشتریان توسط شما کشف شد.', 'Discovered the hidden Loyalty Club bonus.'),
        activeClass: 'border-amber-500/50 bg-amber-500/15 text-amber-500 dark:text-amber-300 shadow-[0_0_12px_rgba(245,158,11,0.22)]',
      },
      {
        id: 'wheel_streak',
        title: _tr('7 روز گردونه پیاپی', '7-Day Spin Streak'),
        icon: 'wheel',
        unlocked: wheelStreak >= 7,
        desc: _tr('7 روز متوالی بدون وقفه گردونه شانس را چرخاندید.', 'Spun the Lucky Wheel 7 days in a row.'),
        activeClass: 'border-purple-500/50 bg-purple-500/15 text-purple-500 dark:text-purple-300 shadow-[0_0_12px_rgba(168,85,247,0.2)]',
      },
      {
        id: 'ambassador',
        title: _tr('سفیر معرفی', 'Referral Ambassador'),
        icon: 'users',
        unlocked: refCount >= 3,
        desc: _tr('حداقل 3 دوست را با لینک اختصاصی خود دعوت کرده‌اید.', 'Successfully invited at least 3 friends.'),
        activeClass: 'border-emerald-500/50 bg-emerald-500/15 text-emerald-500 dark:text-emerald-300 shadow-[0_0_12px_rgba(16,185,129,0.2)]',
      },
      {
        id: 'verified_phone',
        title: _tr('حساب تاییدشده', 'Verified Account'),
        icon: 'shield',
        unlocked: Boolean(user.is_phone_verified || user.phone_number),
        desc: _tr('شماره همراه حساب شما جهت امنیت بیشتر تایید شده است.', 'Phone number verified for account security.'),
        activeClass: 'border-blue-500/50 bg-blue-500/15 text-blue-500 dark:text-blue-300 shadow-[0_0_12px_rgba(59,130,246,0.2)]',
      },
      {
        id: 'first_purchase',
        title: _tr('حامی سرویس', 'First Subscription'),
        icon: 'trophy',
        unlocked: totalSpent > 0,
        desc: _tr('حداقل یک اشتراک از فروشگاه تهیه کرده‌اید.', 'Completed at least one plan purchase.'),
        activeClass: 'border-rose-500/50 bg-rose-500/15 text-rose-500 dark:text-rose-300 shadow-[0_0_12px_rgba(244,63,94,0.2)]',
      },
    ];

    const unlockedCount = _renderedBadgesList.filter(b => b.unlocked).length;
    if (countEl) {
      countEl.innerText = `${toEnglishDigits(unlockedCount)} / ${toEnglishDigits(_renderedBadgesList.length)}`;
    }

    grid.innerHTML = _renderedBadgesList.map(b => {
      const stateCls = b.unlocked
        ? `${b.activeClass} opacity-100 scale-100`
        : 'border-card-border card-inset t-muted opacity-40 grayscale';
      const selectedRing = _selectedBadgeId === b.id ? 'ring-2 ring-cyan-400/70' : '';
      return `
        <button type="button" data-act="showProfileBadgeDetail" data-arg="${_escape(b.id)}" class="aspect-square rounded-xl border flex flex-col items-center justify-center p-1 transition-all duration-200 cursor-pointer active:scale-90 ${stateCls} ${selectedRing}" title="${_escape(b.title)}" aria-label="${_escape(b.title)}">
          ${window.uiIcon(b.icon, 'w-5 h-5 shrink-0')}
        </button>
      `;
    }).join('');

    if (_selectedBadgeId) {
      showProfileBadgeDetail(_selectedBadgeId, true);
    }
  }

  function showProfileBadgeDetail(badgeId, silent = false) {
    const badge = _renderedBadgesList.find(b => b.id === badgeId);
    const box = $('profileBadgeDetailBox');
    if (!badge || !box) return;

    if (!silent && _selectedBadgeId === badgeId && !box.classList.contains('hidden')) {
      _selectedBadgeId = null;
      box.classList.add('hidden');
      renderProfileBadges(window.lastUserData);
      return;
    }

    _selectedBadgeId = badgeId;
    if (!silent) {
      _haptic('selection');
      if (typeof window.playSubtleSound === 'function') window.playSubtleSound(badge.unlocked ? 'success' : 'tap');
    }

    const iconEl = $('profileBadgeDetailIcon');
    const titleEl = $('profileBadgeDetailTitle');
    const statusEl = $('profileBadgeDetailStatus');
    const descEl = $('profileBadgeDetailDesc');

    if (iconEl) iconEl.innerHTML = window.uiIcon(badge.icon, 'w-4 h-4 shrink-0');
    if (titleEl) titleEl.innerText = badge.title;
    if (descEl) {
      descEl.innerText = badge.desc || '';
      descEl.classList.toggle('hidden', !badge.desc);
    }
    if (statusEl) {
      if (badge.unlocked) {
        statusEl.innerText = _tr('کسب‌شده', 'Unlocked');
        statusEl.className = 'text-[10px] font-bold px-2 py-0.5 rounded-full shrink-0 bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30';
      } else {
        statusEl.innerText = _tr('قفل', 'Locked');
        statusEl.className = 'text-[10px] font-bold px-2 py-0.5 rounded-full shrink-0 card-inset t-muted border border-card-border';
      }
    }
    box.classList.remove('hidden');

    if (!silent && window.lastUserData) {
      const grid = $('profileBadgesGrid');
      if (grid) {
        grid.querySelectorAll('button').forEach((btn, idx) => {
          const b = _renderedBadgesList[idx];
          btn.classList.toggle('ring-2', b && b.id === _selectedBadgeId);
          btn.classList.toggle('ring-cyan-400/70', b && b.id === _selectedBadgeId);
        });
      }
    }
  }

  function bindAccountToolsModalInner() {
    bindConfigsModalInner();
    bindRevokeModalInner();
    bindSupportModalInner();
  }

  window.openConfigsModalTool = openConfigsModalTool;
  window.openRevokeModalTool = openRevokeModalTool;
  window.openSupportChatTool = openSupportChatTool;
  window.renderProfileBadges = renderProfileBadges;
  window.showProfileBadgeDetail = showProfileBadgeDetail;
  window.bindAccountToolsModalInner = bindAccountToolsModalInner;
})(window);
