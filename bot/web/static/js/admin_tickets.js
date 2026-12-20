/**
 * RemnaAdmin Pro - Direct Support & User Chat Module (admin_tickets.js)
 */
(function (window) {
  'use strict';

  const $ = id => document.getElementById(id);
  const formatNumber = window.formatNumber || (n => String(n));
  const formatChatTimestamp = window.formatChatTimestamp || (() => '');
  const escapeHtml = s => (typeof window.escapeHtml === 'function' ? window.escapeHtml(s) : String(s ?? ''));
  window.adminActions = window.adminActions || {};

  let activeChatTelegramId = null;

  async function fetchTicketThreads() {
    if (activeChatTelegramId) {
      loadUserChatMessages(activeChatTelegramId);
    }
  }

  async function loadUserChatMessages(telegram_id) {
    const streamEl = $('ticketChatStream');
    if (!streamEl) return;
    streamEl.innerHTML = '<div class="p-6 text-center text-slate-400 text-[11px]">در حال بارگذاری پیام‌ها...</div>';
    try {
      const res = await window.api.getAdminTicketMessages(telegram_id);
      if (!res || !res.ok) {
        streamEl.innerHTML = `<div class="p-4 text-center t-danger text-[11px]">${escapeHtml(res?.error || 'خطا در دریافت پیام‌ها')}</div>`;
        return;
      }
      const messages = res.messages || [];
      const user = res.user || {};

      const nameEl = $('activeChatUserName');
      if (nameEl) nameEl.innerText = user.full_name || `کاربر ${telegram_id}`;
      const tagEl = $('activeChatUserTag');
      if (tagEl) {
        tagEl.innerText = user.username ? `@${user.username}` : '';
        tagEl.style.display = user.username ? 'block' : 'none';
      }
      const safeTid = escapeHtml(String(telegram_id ?? ''));
      const idEl = $('activeChatUserId');
      if (idEl) idEl.innerHTML = `<span data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify([String(telegram_id), 'شناسه عددی']))}" class="cursor-pointer hover:text-cyan-300 transition">${safeTid}</span>`;
      const avatarEl = $('activeChatUserAvatar');
      if (avatarEl) {
        const initial = escapeHtml(((user.full_name || user.username || String(telegram_id)).replace('@', '')[0] || 'U').toUpperCase());
        avatarEl.innerHTML = `<img data-auth-avatar="/api/user/avatar?user_id=${encodeURIComponent(String(telegram_id))}" alt="Avatar" class="w-full h-full object-cover hidden" /><span class="font-bold">${initial}</span>`;
        if (typeof window.hydrateAuthAvatars === 'function') window.hydrateAuthAvatars(avatarEl);
      }

      const badgeEl = $('activeChatStatusBadge');
      if (badgeEl) {
        const vipTag = user.is_vip_priority ? `<span class="inline-flex items-center gap-1">${typeof window.uiEmojiIcon === 'function' ? window.uiEmojiIcon(user.vip_icon || '💎', 'w-3.5 h-3.5 inline-block') : escapeHtml(user.vip_icon || '💎')} ${escapeHtml(user.vip_tier || 'VIP')}</span> ` : '';
        if (user.pending_topup_id) {
          badgeEl.className = 'text-[10px] s-warn-soft border px-2 py-0.5 rounded-lg font-bold flex items-center gap-1';
          badgeEl.innerHTML = `<span class="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse"></span>${vipTag}فیش ${escapeHtml(String(user.pending_topup_id))}`;
        } else if (user.is_vip_priority) {
          badgeEl.className = 'text-[10px] s-purple-soft border px-2 py-0.5 rounded-lg font-bold flex items-center gap-1';
          badgeEl.innerHTML = `${vipTag}<span>· ${formatNumber(user.wallet_balance || 0)} ت</span>`;
        } else {
          badgeEl.className = 'text-[10px] s-success-soft border px-2 py-0.5 rounded-lg font-bold';
          badgeEl.innerText = `${formatNumber(user.wallet_balance || 0)} ت`;
        }
      }

      if (messages.length === 0) {
        streamEl.innerHTML = `
          <div class="p-6 text-center t-muted text-[11px] space-y-1.5">
            <div class="flex justify-center">${typeof window.uiIcon === 'function' ? window.uiIcon('chat', 'w-7 h-7 opacity-60') : '💬'}</div>
            <p>پیامی برای این کاربر ثبت نشده است.</p>
            <p class="text-[10px] t-subtle">می‌توانید اولین پیام یا راهنمایی را ارسال کنید.</p>
          </div>
        `;
        return;
      }

      streamEl.innerHTML = messages.map(m => {
        if (m.sender === 'system') {
          return `
            <div class="flex justify-center my-1.5">
              <span class="s-warn-soft border text-[10px] px-3 py-1 rounded-xl text-center leading-relaxed inline-flex items-center gap-1">
                ${typeof window.uiIcon === 'function' ? window.uiIcon('bell', 'w-3.5 h-3.5 shrink-0') : '🔔'}
                <span>${escapeHtml(m.text)}</span>
              </span>
            </div>
          `;
        }

        const isAdmin = m.sender === 'admin';
        const timeDisplay = formatChatTimestamp(m);
        return `
          <div class="flex ${isAdmin ? 'justify-start' : 'justify-end'}">
            <div class="max-w-[85%] rounded-2xl p-2.5 space-y-1 shadow-sm ${isAdmin ? 'chat-bubble-admin rounded-tr-sm' : 'chat-bubble-user rounded-tl-sm'}">
              <div class="flex items-center justify-between gap-3 text-[10px] ${isAdmin ? 'text-blue-400 dark:text-blue-300 font-bold' : 't-muted font-bold'}">
                <span class="inline-flex items-center gap-1">${typeof window.uiIcon === 'function' ? window.uiIcon(isAdmin ? 'shield' : 'profile', 'w-3 h-3 shrink-0') : ''}<span>${isAdmin ? 'پشتیبانی' : 'کاربر'}</span></span>
                <span class="font-sans num-bidi ${isAdmin ? 't-info' : 't-muted'}" dir="ltr">${timeDisplay}</span>
              </div>
              <p class="text-xs leading-relaxed break-words whitespace-pre-wrap t-main font-medium">${escapeHtml(m.text)}</p>
            </div>
          </div>
        `;
      }).join('');

      streamEl.scrollTop = streamEl.scrollHeight;
    } catch (e) {
      streamEl.innerHTML = '<div class="p-4 text-center t-danger text-[11px]">خطای شبکه در دریافت پیام‌ها</div>';
    }
  }

  Object.assign(window.adminActions, {
    openUserChat(telegram_id, name, tag, topup_id) {
      activeChatTelegramId = telegram_id;
      const inputId = $('directTicketUserId');
      if (inputId) inputId.value = String(telegram_id);

      const chatContainer = $('adminChatContainer');
      if (chatContainer) chatContainer.classList.remove('hidden');

      const badgeEl = $('activeChatReceiptBadge');
      if (badgeEl) badgeEl.style.display = 'none';

      const statusBadgeEl = $('activeChatStatusBadge');
      if (statusBadgeEl) {
        if (topup_id) {
          statusBadgeEl.className = 'inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-bold bg-amber-500/15 t-warn border border-amber-500/30';
          statusBadgeEl.innerHTML = `<span class="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse"></span>فیش ${escapeHtml(String(topup_id))}`;
        } else {
          statusBadgeEl.className = 'inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-bold bg-blue-500/15 text-blue-400 border border-blue-500/30';
          statusBadgeEl.innerText = 'پشتیبانی کاربر';
        }
      }

      const nameEl = $('activeChatUserName');
      if (nameEl) nameEl.textContent = name || `کاربر ${telegram_id}`;

      const avatarEl = $('activeChatUserAvatar');
      if (avatarEl) {
        const initial = escapeHtml(((name || 'U').replace('@', '')[0] || 'U').toUpperCase());
        avatarEl.innerHTML = `<img data-auth-avatar="/api/user/avatar?user_id=${encodeURIComponent(String(telegram_id))}" alt="Avatar" class="w-full h-full object-cover hidden" /><span class="font-bold">${initial}</span>`;
        if (typeof window.hydrateAuthAvatars === 'function') window.hydrateAuthAvatars(avatarEl);
      }

      const tagEl = $('activeChatUserTag');
      if (tagEl) {
        const cleanTag = tag && tag.startsWith('@') ? tag : (name && name.startsWith('@') ? name : '');
        tagEl.textContent = cleanTag || '';
        tagEl.style.display = cleanTag ? 'block' : 'none';
      }

      const idEl = $('activeChatUserId');
      if (idEl) idEl.innerHTML = `<span data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify([String(telegram_id), 'شناسه عددی']))}" class="cursor-pointer hover:text-cyan-300 transition">${escapeHtml(String(telegram_id ?? ''))}</span>`;

      loadUserChatMessages(telegram_id);

      const msgInput = $('directTicketMsg');
      if (msgInput) {
        msgInput.placeholder = `ارسال پیام به ${name}...`;
        msgInput.focus();
      }

      if (chatContainer) {
        chatContainer.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }

      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    closeUserChat() {
      const chatContainer = $('adminChatContainer');
      if (chatContainer) chatContainer.classList.add('hidden');
      if (window.hapticFeedback) window.hapticFeedback('light');
    },
  });

  $('sendDirectTicketReplyBtn')?.addEventListener('click', async () => {
    const uid = $('directTicketUserId')?.value?.trim() || activeChatTelegramId;
    const txtEl = $('directTicketMsg');
    const txt = txtEl?.value?.trim();
    if (!uid) {
      if (window.showToast) window.showToast('لطفاً ابتدا یک کاربر را از لیست بالا انتخاب کنید.');
      return;
    }
    if (!txt) {
      if (window.showToast) window.showToast('لطفاً متن پیام را وارد کنید.');
      return;
    }
    const sendBtn = $('sendDirectTicketReplyBtn');
    if (sendBtn) {
      sendBtn.disabled = true;
      sendBtn.innerText = 'در حال ارسال...';
    }
    try {
      const res = await window.api.replyDirectTicket(parseInt(uid, 10), txt);
      if (res && res.ok) {
        if (window.showToast) window.showToast('✅ پیام برای کاربر ارسال شد.');
        if (window.hapticFeedback) window.hapticFeedback('success');
        if (txtEl) txtEl.value = '';
        loadUserChatMessages(parseInt(uid, 10));
        fetchTicketThreads();
      } else {
        if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ارسال پیام'}`);
        if (window.hapticFeedback) window.hapticFeedback('error');
      }
    } catch (e) {
      if (window.showToast) window.showToast('خطای شبکه در ارسال پیام');
    } finally {
      if (sendBtn) {
        sendBtn.disabled = false;
        sendBtn.innerHTML = '<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8"/></svg><span>ارسال</span>';
      }
    }
  });

  document.querySelectorAll('.chat-template-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      const msg = chip.getAttribute('data-msg');
      const input = $('directTicketMsg');
      if (input && msg) {
        input.value = msg;
        input.focus();
      }
      if (window.hapticFeedback) window.hapticFeedback('impact');
    });
  });

  $('refreshChatThreadsBtn')?.addEventListener('click', () => {
    fetchTicketThreads();
    if (activeChatTelegramId) loadUserChatMessages(activeChatTelegramId);
    if (window.showToast) window.showToast('🔄 گفتگوها به‌روزرسانی شد');
    if (window.hapticFeedback) window.hapticFeedback('impact');
  });

  $('directTicketMsg')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      $('sendDirectTicketReplyBtn')?.click();
    }
  });

  window.fetchTicketThreads = fetchTicketThreads;
  window.loadUserChatMessages = loadUserChatMessages;
})(window);
