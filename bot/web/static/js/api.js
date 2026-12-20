/**
 * RemnaStore Pro - Centralized API Client
 * Eliminates repetitive fetch headers, initData injection, and error handling.
 */

const api = {
  _lastSessionExpiredAt: 0,
  _sessionToken: '',
  _sessionPromise: null,

  notifySessionExpired() {
    const now = Date.now();
    if (now - this._lastSessionExpiredAt < 15000) return;
    this._lastSessionExpiredAt = now;

    if (typeof document !== 'undefined' && document.body && !document.getElementById('tmaSessionExpiredBanner')) {
      const tr = (fa, en) => (typeof window !== 'undefined' && typeof window.trText === 'function')
        ? window.trText(fa, en)
        : (typeof window !== 'undefined' && window.getAppLanguage?.() === 'en' ? en : fa);
      const banner = document.createElement('div');
      banner.id = 'tmaSessionExpiredBanner';
      banner.dir = (typeof window !== 'undefined' && window.getAppLanguage?.() === 'en') ? 'ltr' : 'rtl';
      banner.className = 'fixed top-4 left-4 right-4 z-[100] modal-card t-main border border-rose-500/30 rounded-xl p-3.5 shadow-2xl flex items-center justify-between gap-3 max-w-lg mx-auto';

      const textWrap = document.createElement('div');
      textWrap.className = 'text-xs leading-relaxed font-semibold';
      textWrap.textContent = tr('نشست کاربری تلگرام منقضی شده است. لطفاً صفحه را بارگذاری مجدد کنید.', 'Telegram session expired. Please reload the page.');

      const actions = document.createElement('div');
      actions.className = 'flex items-center gap-2 shrink-0';

      const reloadBtn = document.createElement('button');
      reloadBtn.type = 'button';
      reloadBtn.className = 'btn btn-primary text-xs px-3 py-1.5 rounded-xl';
      reloadBtn.textContent = tr('بارگذاری مجدد', 'Reload');
      reloadBtn.addEventListener('click', () => {
        window.location.reload();
      });

      if (window.Telegram?.WebApp?.close) {
        const tgCloseBtn = document.createElement('button');
        tgCloseBtn.type = 'button';
        tgCloseBtn.className = 'btn btn-secondary text-xs px-2.5 py-1.5 rounded-xl';
        tgCloseBtn.textContent = tr('خروج', 'Close');
        tgCloseBtn.addEventListener('click', () => {
          try { window.Telegram.WebApp.close(); } catch (e) { window.location.reload(); }
        });
        actions.appendChild(tgCloseBtn);
      }

      const closeBtn = document.createElement('button');
      closeBtn.type = 'button';
      closeBtn.className = 'btn btn-secondary text-xs px-2.5 py-1.5 rounded-xl';
      closeBtn.textContent = tr('بستن', 'Dismiss');
      closeBtn.addEventListener('click', () => {
        banner.remove();
      });

      actions.appendChild(reloadBtn);
      actions.appendChild(closeBtn);
      banner.appendChild(textWrap);
      banner.appendChild(actions);
      document.body.appendChild(banner);
    }

    if (typeof window !== 'undefined' && typeof window.showToast === 'function') {
      const expiredToast = (typeof window.trText === 'function')
        ? window.trText('نشست کاربری تلگرام منقضی شد. لطفاً صفحه را مجدداً باز کنید.', 'Telegram session expired. Please reopen the app.')
        : 'نشست کاربری تلگرام منقضی شد. لطفاً صفحه را مجدداً باز کنید.';
      window.showToast(expiredToast, 'warning', 5000);
    }
  },

  getInitData() {
    if (window.Telegram?.WebApp?.initData) {
      return window.Telegram.WebApp.initData;
    }
    if (window.location.hash) {
      try {
        const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ''));
        const hashInit = hashParams.get('tgWebAppData');
        if (hashInit) return hashInit;
      } catch (e) {}
    }
    return '';
  },

  async ensureSessionToken() {
    if (this._sessionToken) return this._sessionToken;
    const initData = this.getInitData();
    if (!initData || typeof fetch !== 'function') return '';
    if (!this._sessionPromise) {
      this._sessionPromise = (async () => {
        try {
          const res = await fetch('/api/auth/session', {
            method: 'POST',
            headers: {
              'X-Telegram-Init-Data': initData,
              'Content-Type': 'application/json',
            },
            body: '{}',
          });
          if (res.ok) {
            const payload = await res.json();
            if (payload?.ok && payload.session_token) {
              this._sessionToken = String(payload.session_token);
            }
          }
        } catch (_) {
          // Graceful fallback to X-Telegram-Init-Data when session endpoint unavailable
        } finally {
          this._sessionPromise = null;
        }
        return this._sessionToken;
      })();
    }
    return this._sessionPromise;
  },

  async request(url, options = {}) {
    const appLang = (typeof window !== 'undefined' && typeof window.getAppLanguage === 'function')
      ? window.getAppLanguage()
      : 'fa';
    const isAuthSessionReq = String(url || '').startsWith('/api/auth/session');
    if (!isAuthSessionReq && String(url || '').startsWith('/api/')) {
      await this.ensureSessionToken();
    }
    const headers = {
      'X-App-Language': appLang,
      ...(options.headers || {}),
    };
    if (this._sessionToken && !isAuthSessionReq) {
      headers['X-Session-Token'] = this._sessionToken;
    } else {
      headers['X-Telegram-Init-Data'] = this.getInitData();
    }

    if (options.body && typeof options.body === 'object' && !(options.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(options.body);
    }

    let timeoutId = null;
    let signal = options.signal;
    const timeoutMs = options.timeout || 15000;

    if (!signal && typeof AbortController !== 'undefined') {
      const controller = new AbortController();
      timeoutId = setTimeout(() => {
        try {
          controller.abort(new Error('Request timeout'));
        } catch (e) {
          controller.abort();
        }
      }, timeoutMs);
      signal = controller.signal;
    }

    try {
      const response = await fetch(url, {
        ...options,
        headers,
        signal,
      });

      let data = null;
      try {
        data = await response.json();
      } catch (e) {
        data = null;
      }

      if (data && typeof data === 'object') {
        data._status = response.status;
        data._httpOk = response.ok;
      }

      if (response.status === 401 && String(url || '').startsWith('/api/')) {
        this._sessionToken = '';
        this.notifySessionExpired();
      }
      if (!response.ok && response.status >= 400) {
        console.error('[api error]', options.method || 'GET', url, response.status, data);
      }
      return { ok: response.ok, status: response.status, data };
    } catch (netErr) {
      const isTimeout = netErr?.name === 'AbortError' || String(netErr).toLowerCase().includes('timeout');
      console.warn(`API ${isTimeout ? 'timeout' : 'network error'} for ${url}:`, netErr);
      const tr = (fa, en) => (typeof window !== 'undefined' && typeof window.trText === 'function')
        ? window.trText(fa, en)
        : (typeof window !== 'undefined' && window.getAppLanguage?.() === 'en' ? en : fa);
      const errMsg = isTimeout
        ? tr('مهلت زمانی ارتباط با سرور به پایان رسید (Timeout)', 'Server request timed out (Timeout)')
        : tr('خطای شبکه در ارتباط با سرور', 'Network error while connecting to server');
      const fallbackData = {
        ok: false,
        status: isTimeout ? 408 : 0,
        _status: isTimeout ? 408 : 0,
        _httpOk: false,
        error: errMsg,
        is_timeout: isTimeout,
      };
      return { ok: false, status: fallbackData.status, data: fallbackData };
    } finally {
      if (timeoutId) {
        clearTimeout(timeoutId);
      }
    }
  },

  async getBlob(url, options = {}) {
    const appLang = (typeof window !== 'undefined' && typeof window.getAppLanguage === 'function')
      ? window.getAppLanguage()
      : 'fa';
    if (String(url || '').startsWith('/api/')) {
      await this.ensureSessionToken();
    }
    const headers = {
      'X-App-Language': appLang,
      ...(options.headers || {}),
    };
    if (this._sessionToken) {
      headers['X-Session-Token'] = this._sessionToken;
    } else {
      headers['X-Telegram-Init-Data'] = this.getInitData();
    }
    const timeoutMs = Number(options.timeoutMs || 18000);
    const controller = (!options.signal && typeof AbortController === 'function' && timeoutMs > 0)
      ? new AbortController()
      : null;
    const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
    let response;
    try {
      response = await fetch(url, {
        ...options,
        headers,
        signal: options.signal || controller?.signal,
      });
    } catch (fetchErr) {
      if (fetchErr && fetchErr.name === 'AbortError') {
        const timeoutErr = new Error('Timeout');
        timeoutErr.status = 504;
        timeoutErr.isTimeout = true;
        throw timeoutErr;
      }
      throw fetchErr;
    } finally {
      if (timer) clearTimeout(timer);
    }
    if (!response.ok) {
      if (response.status === 401 && String(url || '').startsWith('/api/')) {
        this._sessionToken = '';
        this.notifySessionExpired();
      }
      const err = new Error(`HTTP error ${response.status}`);
      err.status = response.status;
      throw err;
    }
    return response.blob();
  },

  async get(url, queryParams = {}, options = {}) {
    const searchParams = new URLSearchParams(queryParams);
    const locParams = new URLSearchParams(window.location.search);
    for (const key of ['dev_id', 'user_id']) {
      if (locParams.has(key) && !searchParams.has(key)) {
        searchParams.set(key, locParams.get(key));
      }
    }
    const qs = searchParams.toString();
    const fullUrl = qs ? `${url}?${qs}` : url;
    const res = await this.request(fullUrl, { method: 'GET', ...options });
    const data = res.data || {};
    data._status = res.status;
    data._httpOk = res.ok;
    return data;
  },

  async post(url, body = {}, options = {}) {
    let fullUrl = url;
    const locParams = new URLSearchParams(window.location.search);
    const forwardParams = new URLSearchParams();
    for (const key of ['dev_id', 'user_id']) {
      if (locParams.has(key)) {
        forwardParams.set(key, locParams.get(key));
      }
    }
    const qs = forwardParams.toString();
    if (qs && !fullUrl.includes('?')) {
      fullUrl = `${fullUrl}?${qs}`;
    }
    const res = await this.request(fullUrl, { method: 'POST', body, ...options });
    const data = res.data || {};
    data._status = res.status;
    data._httpOk = res.ok;
    return data;
  },

  // Specific Domain Endpoints
  async getMe(accountId = null, options = {}) {
    let url = '/api/user/me' + (window.location.search || '');
    if (accountId) {
      url += (url.includes('?') ? '&' : '?') + `account_id=${accountId}`;
    }
    if (options.refresh) {
      url += (url.includes('?') ? '&' : '?') + 'refresh=1';
    }
    if (options.fast) {
      url += (url.includes('?') ? '&' : '?') + 'mode=fast';
    }
    const res = await this.request(url, { method: 'GET', ...options });
    const data = res.data || {};
    data._status = res.status;
    data._httpOk = res.ok;
    return data;
  },

  async getUserTransactions(forceRefresh = false) {
    return this.get('/api/user/transactions', forceRefresh ? { refresh: '1' } : {});
  },

  async getUserLeaderboard(accountId = null, forceRefresh = false) {
    const q = {};
    if (accountId) q.account_id = accountId;
    if (forceRefresh) q.refresh = '1';
    return this.get('/api/user/leaderboard', q);
  },

  async revokeSub(accountId = null) {
    const acc = accountId || window.currentAccountId;
    const payload = acc ? { account_id: acc } : {};
    return this.post('/api/user/revoke_sub', payload);
  },

  async killDevice(hwid, accountId = null) {
    const acc = accountId || window.currentAccountId;
    const payload = acc ? { hwid, account_id: acc } : { hwid };
    return this.post('/api/user/kill_device', payload);
  },

  async validateCoupon(code) {
    return this.post('/api/user/validate_coupon', { code });
  },

  async redeemVoucher(code) {
    return this.post('/api/user/wallet/redeem-voucher', { code });
  },

  async setAutoRenew(auto_renew, account_id = null) {
    const payload = { auto_renew: Boolean(auto_renew) };
    if (account_id !== null && account_id !== undefined && String(account_id).trim() !== '') {
      payload.account_id = String(account_id).trim();
    }
    return this.post('/api/user/auto-renew', payload);
  },

  async purchase(service_id, coupon_code = null, account_id = null, create_new = false, custom_username = null) {
    const payload = {
      service_id,
      coupon_code,
      account_id,
      create_new,
    };
    if (custom_username) payload.custom_username = custom_username;
    return this.post('/api/user/purchase', payload, { timeout: 45000 });
  },

  async createGift(data) {
    return this.post('/api/user/gift/create', data);
  },

  async claimGift(code) {
    return this.post('/api/user/gift/claim', { code });
  },

  async getGiftsHistory() {
    return this.get('/api/user/gifts');
  },

  async getInvoice(orderId, type = '') {
    const q = type ? `?type=${encodeURIComponent(type)}` : '';
    return this.get(`/api/user/invoice/${orderId}${q}`);
  },

  async sendInvoiceToTelegram(orderId, type = '', imageBase64 = null) {
    const q = type ? `?type=${encodeURIComponent(type)}` : '';
    const body = imageBase64 ? { image_base64: imageBase64 } : {};
    return this.post(`/api/user/invoice/${orderId}/send-telegram${q}`, body);
  },

  async calculateCustomPlan(traffic_gb, duration_days, hwid_limit = 2) {
    return this.post('/api/user/custom-plan/calculate', { traffic_gb, duration_days, hwid_limit });
  },

  async purchaseCustomPlan(traffic_gb, duration_days, account_id = null, hwid_limit = 2, create_new = false, custom_username = null, squad_uuid = null) {
    const payload = {
      traffic_gb,
      duration_days,
      account_id,
      hwid_limit,
      create_new,
    };
    if (custom_username) payload.custom_username = custom_username;
    if (squad_uuid) payload.squad_uuid = squad_uuid;
    return this.post('/api/user/custom-plan/purchase', payload, { timeout: 45000 });
  },

  async getTopupInfo(options = {}) {
    const qs = options?.refresh ? '?refresh=1' : '';
    return this.get(`/api/user/topup_info${qs}`);
  },

  async submitCardTopup(amount, receipt_text, receipt_image = null) {
    return this.post('/api/user/topup/card', { amount, receipt_text, receipt_image });
  },

  async createCardAutoInvoice(amount) {
    return this.post('/api/user/topup/card-auto/create', { amount });
  },

  async getCardAutoStatus(uuid = null) {
    return this.get('/api/user/topup/card-auto/status' + (uuid ? `?uuid=${encodeURIComponent(uuid)}` : ''));
  },

  async cancelCardAutoInvoice(uuid) {
    return this.post('/api/user/topup/card-auto/cancel', { uuid });
  },

  async createCryptoInvoice(amount) {
    return this.post('/api/user/topup/crypto', { amount });
  },

  async checkCryptoInvoice(invoice_id) {
    return this.post('/api/user/topup/crypto/check', { invoice_id });
  },

  async createStarsInvoice(amount) {
    return this.post('/api/user/topup/stars', { amount });
  },

  async createTrxInvoice(amount) {
    return this.post('/api/user/topup/trx', { amount });
  },

  async verifyTrxInvoice(invoice_id, tx_hash) {
    return this.post('/api/user/topup/trx/verify', { invoice_id, tx_hash });
  },

  async createPolInvoice(amount) {
    return this.post('/api/user/topup/pol', { amount });
  },

  async verifyPolInvoice(invoice_id, tx_hash) {
    return this.post('/api/user/topup/pol/verify', { invoice_id, tx_hash });
  },

  async createBnbInvoice(amount) {
    return this.post('/api/user/topup/bnb', { amount });
  },

  async verifyBnbInvoice(invoice_id, tx_hash) {
    return this.post('/api/user/topup/bnb/verify', { invoice_id, tx_hash });
  },

  async createDogeInvoice(amount) {
    return this.post('/api/user/topup/doge', { amount });
  },

  async verifyDogeInvoice(invoice_id, tx_hash) {
    return this.post('/api/user/topup/doge/verify', { invoice_id, tx_hash });
  },

  async createSolInvoice(amount) {
    return this.post('/api/user/topup/sol', { amount });
  },

  async verifySolInvoice(invoice_id, tx_hash) {
    return this.post('/api/user/topup/sol/verify', { invoice_id, tx_hash });
  },

  async createXrpInvoice(amount) {
    return this.post('/api/user/topup/xrp', { amount });
  },

  async verifyXrpInvoice(invoice_id, tx_hash) {
    return this.post('/api/user/topup/xrp/verify', { invoice_id, tx_hash });
  },

  async createXlmInvoice(amount) {
    return this.post('/api/user/topup/xlm', { amount });
  },

  async verifyXlmInvoice(invoice_id, tx_hash) {
    return this.post('/api/user/topup/xlm/verify', { invoice_id, tx_hash });
  },

  async submitTonConnectInvoice(invoice_id, tx_hash) {
    return this.post('/api/user/topup/crypto/tonconnect_submit', { invoice_id, tx_hash });
  },

  async getActiveCryptoInvoice() {
    return this.get('/api/user/topup/crypto/active');
  },

  async cancelCryptoInvoice(invoice_id) {
    return this.post('/api/user/topup/crypto/cancel', { invoice_id });
  },


  async saveSetting(key, value) {
    return this.post('/api/user/settings', { key, value });
  },

  async saveSettings(payload) {
    return this.post('/api/user/settings', payload);
  },

  async setBirthday(birth_date) {
    return this.post('/api/user/set_birthday', { birth_date });
  },

  async setEmail(email) {
    return this.post('/api/user/set_email', { email });
  },

  async changeLanguage(language) {
    return this.post('/api/user/settings', { language });
  },

  async spinWheel(payload = {}) {
    return this.post('/api/user/spin', payload);
  },

  async claimEasterEgg() {
    return this.post('/api/user/easter-egg', {});
  },

  async claimProfileCompletionReward() {
    return this.post('/api/user/profile-completion/claim', {});
  },

  async claimWeeklyQuest(questId) {
    return this.post('/api/user/quests/claim', { quest_id: questId });
  },

  async trackQuestEvent(eventName) {
    return this.post('/api/user/quests/event', { event: eventName });
  },

  async setCardTheme(themeId) {
    return this.post('/api/user/theme', { theme_id: themeId });
  },

  async transferWalletBalance(payload) {
    return this.post('/api/user/wallet/transfer', payload);
  },

  async createRedPacket(payload) {
    return this.post('/api/user/red-packet/create', payload);
  },

  async claimRedPacket(code) {
    return this.post('/api/user/red-packet/claim', { code });
  },

  async refundRedPacket(packetId) {
    return this.post('/api/user/red-packet/refund', { packet_id: packetId });
  },

  async getRedPacketsHistory() {
    return this.get('/api/user/red-packets');
  },

  async getGiveaways() {
    return this.get('/api/user/giveaways');
  },

  async joinGiveaway(giveawayId) {
    return this.post('/api/user/giveaways/join', { giveaway_id: giveawayId });
  },

  async transferTraffic(payload) {
    return this.post('/api/user/traffic/transfer', payload, { timeout: 30000 });
  },

  async createPayLink(payload) {
    return this.post('/api/user/pay-link/create', payload);
  },

  async getPayLinks() {
    return this.get('/api/user/pay-links');
  },

  async getPayLinkInfo(code) {
    return this.get(`/api/user/pay-link/${encodeURIComponent(code)}`);
  },

  async paySharedLink(code) {
    return this.post('/api/user/pay-link/pay', { code }, { timeout: 45000 });
  },

  async cancelPayLink(code) {
    return this.post('/api/user/pay-link/cancel', { code });
  },

  async setResellerBrand(brandName) {
    return this.post('/api/user/reseller/brand', { brand_name: brandName });
  },

  async getNodes() {
    return this.get(`/api/user/nodes?t=${Date.now()}`);
  },

  async getIpInfo() {
    return this.get('/api/user/ip_info');
  },

  async getSupportMessages() {
    return this.get('/api/user/support/messages');
  },

  async sendSupportMessage(text) {
    return this.post('/api/user/support/messages', { text });
  },

  async getSubscriptionConfigs(accountId = null) {
    const params = {};
    if (accountId) {
      params.account_id = accountId;
    }
    return this.get('/api/user/subscription/configs', params);
  },

  // Admin Suite Endpoints
  async getAdminOverview(params = {}) {
    return this.get('/api/admin/overview', params);
  },

  async getAdminUsers(params = {}) {
    return this.get('/api/admin/users', params);
  },

  async createAdminUser(payload) {
    return this.post('/api/admin/users/create', payload);
  },

  async checkAdminUsername(username) {
    return this.get('/api/admin/user/check_username', { username });
  },

  async getAdminInternalSquads() {
    return this.get('/api/admin/internal-squads');
  },

  async modifyUser(telegram_id, actionOrPayload, amount) {
    if (typeof actionOrPayload === 'object' && actionOrPayload !== null) {
      return this.post('/api/admin/user/modify', { telegram_id, ...actionOrPayload });
    }
    return this.post('/api/admin/user/modify', { telegram_id, action: actionOrPayload, amount });
  },

  async killUserSessions(telegram_id, panel_user_id = null) {
    const payload = { telegram_id };
    if (panel_user_id) payload.panel_user_id = panel_user_id;
    return this.post('/api/admin/user/kill_sessions', payload);
  },

  async toggleUserBan(telegram_id, ban) {
    return this.post('/api/admin/user/toggle_ban', { telegram_id, ban });
  },

  async deleteAdminUser(telegram_id, delete_panel = false) {
    return this.post('/api/admin/user/delete', { telegram_id, delete_panel: Boolean(delete_panel) });
  },

  async updateAdminUserProfile(payload) {
    return this.post('/api/admin/user/profile', payload);
  },

  async getAdminTopups() {
    return this.get('/api/admin/topups');
  },

  async handleTopupAction(topup_id, approved) {
    return this.post('/api/admin/topup/action', { topup_id, approved });
  },

  async replyDirectTicket(telegram_id, reply_text) {
    return this.post('/api/admin/ticket/reply', { telegram_id, reply_text });
  },

  async getAdminTicketThreads() {
    return this.get('/api/admin/tickets/threads');
  },

  async getAdminTicketMessages(telegram_id) {
    return this.get('/api/admin/tickets/messages', { telegram_id });
  },

  async getAdminSettings() {
    return this.get('/api/admin/settings');
  },

  async saveAdminSettings(data) {
    return this.post('/api/admin/settings', data);
  },

  async testAdminTopic(kind, topic_id = null) {
    return this.post('/api/admin/settings/test-topic', { kind, topic_id });
  },

  async uploadStoreLogo(logo_image) {
    return this.post('/api/admin/settings/upload-logo', { logo_image });
  },

  async uploadAdminMedia(imageOrBlob, scope = 'general') {
    if (typeof FormData !== 'undefined' && typeof Blob !== 'undefined' && imageOrBlob instanceof Blob) {
      const fd = new FormData();
      fd.append('scope', scope);
      fd.append('file', imageOrBlob, imageOrBlob.name || 'image.webp');
      return this.post('/api/admin/media/upload', fd, { timeout: 35000 });
    }
    return this.post('/api/admin/media/upload', { image: imageOrBlob, scope }, { timeout: 35000 });
  },

  async reportAdminClientError(scope, detail) {
    try {
      return await this.post('/api/admin/client-error', { scope, detail }, { timeout: 8000 });
    } catch (_) {
      return { ok: false };
    }
  },

  async deleteAdminMedia(url) {
    return this.post('/api/admin/media/delete', { url });
  },

  async verifyAdminCryptoTx(tx_id, network = 'auto') {
    return this.post('/api/admin/crypto/verify-tx', { tx_id, network });
  },

  async broadcastMessage(message, target = 'all', photo = '') {
    return this.post('/api/admin/broadcast', { message, target, photo });
  },

  async getBroadcastStatus(broadcastId) {
    return this.get('/api/admin/broadcast/status', { id: broadcastId });
  },

  async resetUserTrial(telegram_id) {
    return this.post('/api/admin/user/reset_trial', { telegram_id });
  },

  async modifyUserWallet(telegram_id, amount, reason) {
    return this.post('/api/admin/user/wallet', { telegram_id, amount, reason });
  },

  async revokeUserSub(telegram_id, panel_user_id = null) {
    const payload = { telegram_id };
    if (panel_user_id) payload.panel_user_id = panel_user_id;
    return this.post('/api/admin/user/revoke_sub', payload);
  },

  async getUserHwidDevices(telegram_id, user_id = null) {
    const params = { telegram_id };
    if (user_id) params.panel_user_id = user_id;
    return this.get('/api/admin/user/hwid_devices', params);
  },

  async deleteUserHwid(telegram_id, hwid, panel_user_id = null) {
    const payload = { telegram_id, hwid };
    if (panel_user_id) payload.panel_user_id = panel_user_id;
    return this.post('/api/admin/user/delete_hwid', payload);
  },

  async getAdminPlans() {
    return this.get('/api/admin/plans');
  },

  async getAdminRemnawaveSquads() {
    return this.get('/api/admin/remnawave/squads');
  },

  async saveAdminPlan(data) {
    return this.post('/api/admin/plan/save', data);
  },

  async reorderAdminPlans(plan_ids) {
    return this.post('/api/admin/plan/reorder', { plan_ids });
  },

  async toggleAdminPlan(id, is_active) {
    return this.post('/api/admin/plan/toggle', { id, is_active });
  },

  async bulkToggleAdminPlans(category, is_active) {
    return this.post('/api/admin/plan/bulk-toggle', { category, is_active });
  },

  async deleteAdminPlan(id) {
    return this.post('/api/admin/plan/delete', { id });
  },

  async getAdminCoupons() {
    return this.get('/api/admin/coupons');
  },

  async getAdminCouponUsages(id) {
    return this.get(`/api/admin/coupons/${id}/usages`);
  },

  async saveAdminCoupon(data) {
    return this.post('/api/admin/coupon/save', data);
  },

  async toggleAdminCoupon(id, is_active) {
    return this.post('/api/admin/coupon/toggle', { id, is_active });
  },

  async deleteAdminCoupon(id) {
    return this.post('/api/admin/coupon/delete', { id });
  },

  async batchGenerateVouchers(data) {
    return this.post('/api/admin/coupons/batch-generate', data);
  },

  async getAdminCryptoRates(force = false) {
    return this.get('/api/admin/crypto/rates' + (force ? '?force=1' : ''));
  },

  async getSessionsExplorer() {
    return this.get('/api/admin/sessions-explorer');
  },

  async getUserLiveSessions(telegram_id, panel_user_id = null) {
    const params = { telegram_id };
    if (panel_user_id) params.panel_user_id = panel_user_id;
    return this.get('/api/admin/user/sessions', params);
  },

  async getUserSrh(params) {
    return this.get('/api/admin/user/srh', params);
  },

  async bulkUsersAction(data) {
    return this.post('/api/admin/users/bulk-action', data);
  },

  async getInfraBilling() {
    return this.get('/api/admin/infra/billing');
  },

  async getInfraProviders() {
    return this.get('/api/admin/infra/providers');
  },

  async saveNodeCost(data) {
    return this.post('/api/admin/infra/node-cost', data);
  },

  async restartNode(node_uuid, force_restart = false) {
    return this.post('/api/admin/infra/node/restart', { node_uuid, force_restart: Boolean(force_restart) });
  },

  async runNodeAction(action, node_uuid = '', node_name = '', force_restart = false) {
    return this.post('/api/admin/infra/node/action', {
      action,
      node_uuid,
      node_name,
      force_restart: Boolean(force_restart),
    });
  },

  async saveInfraProvider(data) {
    return this.post('/api/admin/infra/providers/save', data);
  },

  async deleteInfraProvider(uuid) {
    return this.post('/api/admin/infra/providers/delete', { uuid });
  },

  async syncInfraNodeBilling(node_uuid, provider_uuid, due_date = '') {
    return this.post('/api/admin/infra/node/sync', { node_uuid, provider_uuid, due_date });
  },

  async createInfraBill(data) {
    return this.post('/api/admin/infra/bills/create', data);
  },

  async deleteInfraBill(uuid) {
    return this.post('/api/admin/infra/bills/delete', { uuid });
  },

  async getPanelControlOverview() {
    return this.get('/api/admin/panel/control');
  },

  async savePanelHost(data) {
    return this.post('/api/admin/panel/hosts/save', data);
  },

  async bulkPanelHosts(action, uuids) {
    return this.post('/api/admin/panel/hosts/bulk', { action, uuids });
  },

  async savePanelSnippet(name, snippet, is_edit = false) {
    return this.post('/api/admin/panel/snippets/save', { name, snippet, is_edit: Boolean(is_edit) });
  },

  async deletePanelSnippet(name) {
    return this.post('/api/admin/panel/snippets/delete', { name });
  },

  async savePanelSubSettings(data) {
    return this.post('/api/admin/panel/subscription-settings', data);
  },

  async updateExternalSquadUsers(squad_uuid, user_uuids, action = 'add', user_refs = null) {
    return this.post('/api/admin/panel/external-squads/users', { squad_uuid, user_uuids, user_refs, action });
  },

  async updateInternalSquadUsers(squad_uuid, user_uuids, action = 'add', user_refs = null) {
    return this.post('/api/admin/panel/internal-squads/users', { squad_uuid, user_uuids, user_refs, action });
  },

  async searchPanelUsers(params = {}) {
    return this.get('/api/admin/panel/users', params);
  },

  async saveConfigProfile(data) {
    return this.post('/api/admin/panel/config-profiles/save', data);
  },

  async deleteConfigProfile(uuid) {
    return this.post('/api/admin/panel/config-profiles/delete', { uuid });
  },

  async saveExternalSquad(data) {
    return this.post('/api/admin/panel/external-squads/save', data);
  },

  async deleteExternalSquad(uuid) {
    return this.post('/api/admin/panel/external-squads/delete', { uuid });
  },

  async getNodeKeygen() {
    return this.get('/api/admin/infra/node/keygen');
  },

  async createPanelNode(data) {
    return this.post('/api/admin/infra/node/create', data);
  },

  async deletePanelNode(node_uuid, node_name = '') {
    return this.post('/api/admin/infra/node/delete', { node_uuid, node_name });
  },

  async saveInternalSquad(data) {
    return this.post('/api/admin/panel/internal-squads/save', data);
  },

  async deleteInternalSquad(uuid) {
    return this.post('/api/admin/panel/internal-squads/delete', { uuid });
  },

  async createPanelApiToken(token_name) {
    return this.post('/api/admin/panel/tokens/create', { token_name });
  },

  async deletePanelApiToken(uuid) {
    return this.post('/api/admin/panel/tokens/delete', { uuid });
  },

  async getSslHealth() {
    return this.get('/api/admin/infra/ssl-health');
  },

  async checkDomainSsl(domain) {
    return this.post('/api/admin/infra/ssl-check', { domain });
  },

  async addCustomSslDomain(domain) {
    return this.post('/api/admin/infra/ssl-domains/add', { domain });
  },

  async deleteCustomSslDomain(domain) {
    return this.post('/api/admin/infra/ssl-domains/delete', { domain });
  },

  async getGithubReleases(appId = '') {
    const query = appId ? `?app_id=${encodeURIComponent(appId)}` : '';
    return this.get(`/api/admin/infra/github-releases${query}`);
  },

  async getAdminCampaigns() {
    return this.get('/api/admin/campaigns');
  },

  async createAdminCampaign(data) {
    return this.post('/api/admin/campaign/create', data);
  },

  async deleteAdminCampaign(id) {
    return this.post('/api/admin/campaign/delete', { id });
  },

  async getAdminGiveaways() {
    return this.get('/api/admin/campaigns/giveaways');
  },

  async createAdminGiveaway(data) {
    return this.post('/api/admin/campaigns/giveaways/create', data);
  },

  async drawAdminGiveaway(id) {
    return this.post('/api/admin/campaigns/giveaways/draw', { id });
  },

  async cancelAdminGiveaway(id) {
    return this.post('/api/admin/campaigns/giveaways/cancel', { id });
  },

  async deleteAdminGiveaway(id) {
    return this.post('/api/admin/campaigns/giveaways/delete', { id });
  },

  async downloadAccountingCsv(kind = 'all', days = 30) {
    await this.ensureSessionToken();
    const params = new URLSearchParams({ kind: String(kind || 'all'), days: String(days ?? 30) });
    const headers = this._sessionToken
      ? { 'X-Session-Token': this._sessionToken }
      : (this.getInitData() ? { 'X-Telegram-Init-Data': this.getInitData() } : {});
    const resp = await fetch(`/api/admin/accounting/export.csv?${params.toString()}`, {
      method: 'GET',
      headers,
    });
    if (!resp.ok) return { ok: false, status: resp.status };
    const blob = await resp.blob();
    return { ok: true, blob };
  },

  async runCheckHost(data) {
    return this.post('/api/admin/tools/check-host', data);
  },

  async getAsnPrefixes(asn) {
    return this.get(`/api/admin/tools/asn-prefixes?asn=${encodeURIComponent(asn)}`);
  },

  async getAdminUserReferrals(telegramId) {
    return this.get('/api/admin/user/referrals', { telegram_id: telegramId });
  },

  async getAdminUserWalletHistory(telegramId) {
    return this.get('/api/admin/user/wallet-history', { telegram_id: telegramId });
  },

  async getSystemHealth(forceRefresh = false) {
    return this.get('/api/admin/system-health' + (forceRefresh ? '?refresh=1' : ''));
  },

  async runAdminReconcile() {
    return this.post('/api/admin/reconcile/run', {});
  },

  async getAdminLogs(params = {}) {
    return this.get('/api/admin/logs', params);
  },

  async previewAdminBackup(formData) {
    return this.request('/api/admin/backup/preview', {
      method: 'POST',
      body: formData,
      timeout: 45000,
    });
  },

  async restoreAdminBackup(formData) {
    return this.request('/api/admin/backup/restore', {
      method: 'POST',
      body: formData,
      timeout: 60000,
    });
  },

  haptic(type = 'success') {
    window.hapticFeedback?.(type);
  },
};

window.api = api;
window.api.admin = api;

