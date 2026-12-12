/**
 * RemnaStore Pro - Built-in Privacy, Leak & Connection Health Checker (Whoer/IPLeak Style)
 * Lazy-loaded on demand via ensureFeatureScript('privacy_check').
 */
(function () {
  'use strict';

  const getEl = (id) => document.getElementById(id);
  const _pcIsEn = () => Boolean(window.isAppEn?.() || window.getAppLanguage?.() === 'en');
  const _pcTr = (fa, en) => (typeof window.trText === 'function' ? window.trText(fa, en) : (_pcIsEn() ? en : fa));
  const _pcEsc = (v) => (typeof window.escapeHtml === 'function' ? window.escapeHtml(v) : String(v ?? ''));
  const _pcIcon = (name, cls = 'w-4 h-4 shrink-0') => (typeof window.uiIcon === 'function' ? window.uiIcon(name, cls) : '');

  const SCORE_CIRCUMFERENCE = 226.19; // 2 * pi * 36
  let _privacyReturnModal = null;
  let _isChecking = false;

  function _probeWebRtcIps(timeoutMs = 1700) {
    return new Promise((resolve) => {
      const RTCPeer = window.RTCPeerConnection || window.webkitRTCPeerConnection || window.mozRTCPeerConnection;
      if (!RTCPeer) {
        resolve({ supported: false, publicIps: [], localIps: [], hasMdns: false, blocked: true });
        return;
      }

      const publicIps = new Set();
      const localIps = new Set();
      let hasMdns = false;
      let done = false;
      let pc = null;
      let timer = null;

      const finish = () => {
        if (done) return;
        done = true;
        if (timer) clearTimeout(timer);
        try { pc?.close(); } catch (_) {}
        resolve({
          supported: true,
          publicIps: Array.from(publicIps),
          localIps: Array.from(localIps),
          hasMdns,
          blocked: publicIps.size === 0 && localIps.size === 0 && !hasMdns,
        });
      };

      const isPrivateOrLocal = (ip) => {
        if (!ip) return true;
        if (ip.includes(':')) {
          const low = ip.toLowerCase();
          return low.startsWith('fe80:') || low.startsWith('fc') || low.startsWith('fd') || low === '::1';
        }
        const parts = ip.split('.').map(Number);
        if (parts.length !== 4 || parts.some(n => Number.isNaN(n))) return true;
        const [a, b] = parts;
        return a === 10 || a === 127 || a === 0 || (a === 169 && b === 254) || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 100 && b >= 64 && b <= 127);
      };

      try {
        pc = new RTCPeer({
          iceServers: [
            { urls: 'stun:stun.l.google.com:19302' },
            { urls: 'stun:stun.cloudflare.com:3478' },
          ],
        });
        pc.createDataChannel('remna-leak-probe');
        pc.onicecandidate = (evt) => {
          if (!evt || !evt.candidate) {
            finish();
            return;
          }
          const cand = String(evt.candidate.candidate || '');
          if (cand.includes('.local')) {
            hasMdns = true;
            return;
          }
          const ipMatch = cand.match(/\b((?:\d{1,3}\.){3}\d{1,3}|(?:[a-f0-9]{1,4}:){2,7}[a-f0-9]{0,4})\b/i);
          if (!ipMatch) return;
          const ip = ipMatch[1];
          if (isPrivateOrLocal(ip)) localIps.add(ip);
          else publicIps.add(ip);
        };
        pc.createOffer()
          .then((offer) => pc.setLocalDescription(offer))
          .catch(() => finish());
        timer = setTimeout(finish, timeoutMs);
      } catch (_) {
        finish();
      }
    });
  }

  async function _runDnsLeakProbe(dnsCfg) {
    if (!dnsCfg?.enabled || !dnsCfg?.domain || !dnsCfg?.token) {
      return { enabled: false, resolvers: [], hasIranLeak: false, unavailable: false };
    }
    const probes = [1, 2, 3].map((i) => {
      const nonce = `p${i}-${Math.random().toString(36).slice(2, 6)}`;
      const url = `https://${nonce}.${dnsCfg.token}.${dnsCfg.domain}/ping`;
      return fetch(url, { mode: 'no-cors', cache: 'no-store' }).catch(() => null);
    });
    await Promise.race([
      Promise.allSettled(probes),
      new Promise((r) => setTimeout(r, 1200)),
    ]);
    await new Promise((r) => setTimeout(r, 450));
    try {
      const res = await window.api?.request?.(`/api/user/privacy-check/dns/${encodeURIComponent(dnsCfg.token)}`);
      if (res?.ok && res.data?.ok) {
        return {
          enabled: true,
          unavailable: Boolean(res.data.unavailable),
          resolvers: Array.isArray(res.data.resolvers) ? res.data.resolvers : [],
          hasIranLeak: Boolean(res.data.has_iran_leak),
        };
      }
    } catch (_) {}
    return { enabled: true, unavailable: true, resolvers: [], hasIranLeak: false };
  }

  function _setScoreRing(score) {
    const clamped = Math.max(0, Math.min(100, Math.round(Number(score) || 0)));
    const arc = getEl('privacyScoreArc');
    const valEl = getEl('privacyScoreValue');
    const badgeEl = getEl('privacyScoreStatusBadge');
    if (arc) {
      const offset = SCORE_CIRCUMFERENCE * (1 - clamped / 100);
      arc.setAttribute('stroke-dashoffset', offset.toFixed(2));
      const strokeColor = clamped >= 80
        ? 'var(--c-success)'
        : (clamped >= 50 ? 'var(--c-warn)' : 'var(--c-danger)');
      arc.setAttribute('stroke', strokeColor);
    }
    if (valEl) {
      valEl.innerText = `${clamped}%`;
    }
    if (badgeEl) {
      if (clamped >= 80) {
        badgeEl.className = 'inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold s-success-soft border border-emerald-500/35';
        badgeEl.innerText = _pcTr('اتصال ایمن و ناشناس', 'Protected & Anonymous');
      } else if (clamped >= 50) {
        badgeEl.className = 'inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold s-warn-soft border border-amber-500/35';
        badgeEl.innerText = _pcTr('نیاز به تنظیم جزئی', 'Partial Protection');
      } else {
        badgeEl.className = 'inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold s-danger-soft border border-rose-500/35';
        badgeEl.innerText = _pcTr('هویت یا اتصال در معرض خطر', 'Exposed / VPN Inactive');
      }
    }
  }

  function _renderCheckRow({ icon, title, value, detail = '', tone = 'success' }) {
    const toneMap = {
      success: { cls: 's-success-soft border-emerald-500/30', badge: _pcTr('سالم', 'Pass') },
      warn: { cls: 's-warn-soft border-amber-500/30', badge: _pcTr('توجه', 'Notice') },
      danger: { cls: 's-danger-soft border-rose-500/30', badge: _pcTr('نشت / خطر', 'Leak') },
      neutral: { cls: 'card-inset border-card-border t-muted', badge: _pcTr('اطلاعات', 'Info') },
    };
    const t = toneMap[tone] || toneMap.neutral;
    const isEn = _pcIsEn();
    return `
      <div class="card-inset rounded-xl p-2.5 border border-card-border space-y-1">
        <div class="flex items-center justify-between gap-2">
          <span class="flex items-center gap-1.5 text-[11.5px] font-bold t-main min-w-0">
            ${_pcIcon(icon, 'w-3.5 h-3.5 shrink-0')}
            <span class="truncate">${_pcEsc(title)}</span>
          </span>
          <span class="px-2 py-0.5 rounded-full text-[10px] font-bold border shrink-0 ${t.cls}">${_pcEsc(t.badge)}</span>
        </div>
        <div class="flex items-center justify-between gap-2 text-[11px]">
          <span class="font-semibold t-main break-all" dir="${isEn ? 'ltr' : 'auto'}">${_pcEsc(value)}</span>
        </div>
        ${detail ? `<p class="text-[10.5px] t-muted leading-snug">${_pcEsc(detail)}</p>` : ''}
      </div>
    `;
  }

  async function runPrivacyCheck() {
    if (_isChecking) return;
    _isChecking = true;

    const recheckBtn = getEl('recheckPrivacyBtn');
    const listEl = getEl('privacyChecksList');
    const adviceEl = getEl('privacyAdviceBox');
    const nodeBadgeEl = getEl('privacyNodeBadge');
    const ipEl = getEl('privacyIpVal');
    const locEl = getEl('privacyLocationVal');
    const ispEl = getEl('privacyIspVal');
    const tzEl = getEl('privacyTimezoneVal');

    if (recheckBtn) recheckBtn.disabled = true;
    [ipEl, locEl, ispEl, tzEl].forEach((el) => el?.classList.add('skeleton-val'));
    if (listEl) {
      listEl.innerHTML = `
        <div class="skeleton-card space-y-2"><div class="skeleton-line h-3.5 w-2/3"></div><div class="skeleton-line h-2.5 w-1/2"></div></div>
        <div class="skeleton-card space-y-2"><div class="skeleton-line h-3.5 w-3/4"></div><div class="skeleton-line h-2.5 w-2/5"></div></div>
      `;
    }
    if (adviceEl) adviceEl.classList.add('hidden');

    try {
      const [apiRes, webrtc] = await Promise.all([
        window.api?.request?.('/api/user/privacy-check'),
        _probeWebRtcIps(),
      ]);

      const d = apiRes?.ok && apiRes.data?.ok ? apiRes.data : {};
      const dnsResult = await _runDnsLeakProbe(d.dns_leak);

      const browserTz = (() => {
        try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (_) { return ''; }
      })();
      const browserLang = String(navigator.language || d.headers?.accept_language || '').trim();

      const flagHtml = (d.country_code && typeof window.renderFlagHtml === 'function')
        ? window.renderFlagHtml(d.country_code, 'w-4 h-3 inline-block rounded-[2px] object-cover shrink-0')
        : '';

      if (ipEl) ipEl.innerText = d.ip || '--';
      if (locEl) {
        const locParts = [d.country, d.city].filter(Boolean).join('، ') || '--';
        locEl.innerHTML = `<span class="inline-flex items-center gap-1.5">${flagHtml}<span>${_pcEsc(locParts)}</span></span>`;
      }
      if (ispEl) ispEl.innerText = [d.isp, d.asn].filter(Boolean).join(' · ') || '--';
      if (tzEl) tzEl.innerText = d.timezone || '--';
      window.clearSkeletonValues?.('#privacyCheckModal');

      if (nodeBadgeEl) {
        if (d.is_our_node) {
          nodeBadgeEl.className = 'inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10.5px] font-bold s-success-soft border border-emerald-500/35';
          nodeBadgeEl.innerText = _pcTr(
            `متصل به سرور اختصاصی شما${d.matched_node_name ? ` (${d.matched_node_name})` : ''} ✅`,
            `Connected to our server${d.matched_node_name ? ` (${d.matched_node_name})` : ''} ✅`
          );
          nodeBadgeEl.classList.remove('hidden');
        } else if (d.is_iran) {
          nodeBadgeEl.className = 'inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10.5px] font-bold s-danger-soft border border-rose-500/35';
          nodeBadgeEl.innerText = _pcTr('آی‌پی ایران (VPN خاموش یا خارج از تونل)', 'Iran IP (VPN inactive or bypassed)');
          nodeBadgeEl.classList.remove('hidden');
        } else if (d.ip) {
          nodeBadgeEl.className = 'inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10.5px] font-bold s-info-soft border border-blue-500/35';
          nodeBadgeEl.innerText = _pcTr('متصل با آی‌پی غیرایرانی', 'Non-Iranian IP Active');
          nodeBadgeEl.classList.remove('hidden');
        }
      }

      // Compute Anonymity / Connection Health Score (0..100)
      let score = 0;
      const tips = [];
      const rows = [];

      // 1. Tunnel / IP Origin (40 pts)
      if (!d.ip || d.is_private) {
        rows.push({
          icon: 'globe',
          title: _pcTr('موقعیت و تونل IP', 'IP & Tunnel Location'),
          value: d.ip || _pcTr('نامشخص', 'Unknown'),
          detail: _pcTr('آی‌پی عمومی قابل تشخیص نیست (شبکه محلی یا پشت پروکسی داخلی).', 'Public IP unavailable (local or internal network).'),
          tone: 'neutral',
        });
        score += 20;
      } else if (d.is_iran) {
        rows.push({
          icon: 'globe',
          title: _pcTr('موقعیت و تونل IP', 'IP & Tunnel Location'),
          value: `${d.ip} (${d.country || 'Iran'})`,
          detail: _pcTr('اتصال مستقیم با آی‌پی ایران است؛ VPN هنوز فعال نیست یا تلگرام از تونل رد نمی‌شود.', 'Direct Iran IP detected; VPN is off or Telegram is bypassed.'),
          tone: 'danger',
        });
        tips.push(_pcTr('اگر VPN روشن است، در تنظیمات Happ / v2rayNG / Hiddify مطمئن شوید تلگرام داخل تونل قرار دارد (Split Tunneling خاموش باشد).', 'If VPN is enabled, make sure Telegram is routed through the VPN tunnel (check Split Tunneling).'));
      } else {
        score += 40;
        rows.push({
          icon: 'globe',
          title: _pcTr('موقعیت و تونل IP', 'IP & Tunnel Location'),
          value: `${d.ip} — ${d.country || d.country_code}`,
          detail: d.is_our_node
            ? _pcTr('آی‌پی متعلق به نودهای اختصاصی شما تایید شد.', 'Verified as one of our dedicated VPN nodes.')
            : _pcTr('اتصال شما از طریق آی‌پی خارجی برقرار است.', 'Traffic is routed through an external IP.'),
          tone: 'success',
        });
      }

      // 2. Timezone Sync (20 pts)
      const tzMatch = Boolean(browserTz && d.timezone && browserTz.toLowerCase() === d.timezone.toLowerCase());
      if (!d.timezone || !browserTz) {
        score += 10;
        rows.push({
          icon: 'clock',
          title: _pcTr('تطابق منطقه زمانی (Timezone)', 'Timezone Consistency'),
          value: browserTz || '--',
          detail: _pcTr('امکان مقایسه خودکار منطقه زمانی سرور و دستگاه وجود نداشت.', 'Could not compare device and IP timezones.'),
          tone: 'neutral',
        });
      } else if (tzMatch) {
        score += 20;
        rows.push({
          icon: 'clock',
          title: _pcTr('تطابق منطقه زمانی (Timezone)', 'Timezone Consistency'),
          value: `${browserTz}`,
          detail: _pcTr('ساعت دستگاه با کشور آی‌پی شما کاملاً هم‌خوان است.', 'Device timezone matches the exit IP timezone.'),
          tone: 'success',
        });
      } else {
        score += 5;
        rows.push({
          icon: 'clock',
          title: _pcTr('تطابق منطقه زمانی (Timezone)', 'Timezone Consistency'),
          value: _pcTr(`دستگاه: ${browserTz} ≠ آی‌پی: ${d.timezone}`, `Device: ${browserTz} ≠ IP: ${d.timezone}`),
          detail: _pcTr('ناهمگونی ساعت دستگاه و کشور سرور باعث کاهش امتیاز ناشناس‌بودن در سایت‌هایی مثل Whoer می‌شود.', 'Timezone mismatch lowers anonymity score on checkers like Whoer.'),
          tone: 'warn',
        });
        if (!d.is_iran) {
          tips.push(_pcTr('برای سایت‌های حساس به لوکیشن، ساعت/Timezone گوشی یا مرورگر را با کشور سرور هماهنگ کنید.', 'For geo-sensitive sites, align your device/browser timezone with the VPN server country.'));
        }
      }

      // 3. WebRTC Leak Check (20 pts)
      const leakedOtherIp = webrtc.publicIps.filter((ip) => ip && ip !== d.ip);
      if (leakedOtherIp.length > 0) {
        rows.push({
          icon: 'warning',
          title: _pcTr('تست نشت WebRTC', 'WebRTC Leak Test'),
          value: leakedOtherIp.join(', '),
          detail: _pcTr('آی‌پی واقعی دیگری از طریق WebRTC دیده شد! ممکن است هویت اصلی شما لو برود.', 'Another public IP leaked via WebRTC!'),
          tone: 'danger',
        });
        tips.push(_pcTr('در مرورگر/کلاینت VPN گزینه Prevent WebRTC Leak یا حالت TUN Mode را فعال کنید.', 'Enable WebRTC leak protection or full TUN mode in your VPN client.'));
      } else if (webrtc.blocked || webrtc.hasMdns) {
        score += 20;
        rows.push({
          icon: 'shield',
          title: _pcTr('تست نشت WebRTC', 'WebRTC Leak Test'),
          value: webrtc.hasMdns ? _pcTr('محافظت‌شده (mDNS .local)', 'Protected (mDNS .local)') : _pcTr('مسدود / بدون نشت عمومی', 'Blocked / No public leak'),
          detail: _pcTr('هیچ آی‌پی واقعی غیر از تونل از طریق WebRTC افشا نشد.', 'No non-tunnel public IP exposed via WebRTC.'),
          tone: 'success',
        });
      } else {
        score += 20;
        rows.push({
          icon: 'shield',
          title: _pcTr('تست نشت WebRTC', 'WebRTC Leak Test'),
          value: webrtc.publicIps[0] || _pcTr('بدون نشت', 'No leak'),
          detail: _pcTr('آی‌پی دیده‌شده در WebRTC با آی‌پی تونل یکسان است.', 'WebRTC IP matches your tunnel IP.'),
          tone: 'success',
        });
      }

      // 4. DNS Leak Check (20 pts when self-hosted DNS responder enabled; else neutral info + 10 pts)
      if (dnsResult.enabled && !dnsResult.unavailable) {
        if (dnsResult.resolvers.length === 0) {
          score += 10;
          rows.push({
            icon: 'globe',
            title: _pcTr('تست نشت DNS', 'DNS Leak Test'),
            value: _pcTr('پاسخ Resolver دریافت نشد', 'No resolver observed'),
            detail: _pcTr('درخواست تست DNS به سرور نرسید؛ می‌توانید از ابزارهای ثالث در تب آموزش هم تست بگیرید.', 'DNS probe did not reach the responder; you can also verify using external tools.'),
            tone: 'neutral',
          });
        } else if (dnsResult.hasIranLeak) {
          rows.push({
            icon: 'warning',
            title: _pcTr('تست نشت DNS', 'DNS Leak Test'),
            value: dnsResult.resolvers.map((r) => `${r.ip}${r.country_code ? ` (${r.country_code})` : ''}`).join(' , '),
            detail: _pcTr('DNS مخابرات/اپراتور ایران درخواست‌ها را پردازش کرده است (نشت DNS)!', 'Iranian ISP DNS resolver detected (DNS Leak)!'),
            tone: 'danger',
          });
          tips.push(_pcTr('در تنظیمات کلاینت VPN خود گزینه FakeDNS / Route DNS را فعال و DNS ایران را از حالت مستقیم خارج کنید.', 'Enable FakeDNS / DNS routing inside your VPN client to prevent DNS leaks.'));
        } else {
          score += 20;
          rows.push({
            icon: 'shield',
            title: _pcTr('تست نشت DNS', 'DNS Leak Test'),
            value: dnsResult.resolvers.map((r) => `${r.isp || r.ip}${r.country_code ? ` (${r.country_code})` : ''}`).join(' , '),
            detail: _pcTr('تمام درخواست‌های DNS از Resolverهای امن غیرایرانی عبور کرد.', 'All DNS queries resolved through safe non-Iranian resolvers.'),
            tone: 'success',
          });
        }
      } else {
        score += 15;
        rows.push({
          icon: 'globe',
          title: _pcTr('نوع شبکه و زبان مرورگر', 'Network Type & Locale'),
          value: `${d.is_proxy_or_hosting ? _pcTr('دیتاسنتر / VPN', 'Datacenter / VPN') : _pcTr('شبکه خانگی / اپراتور', 'Residential / ISP')} · ${browserLang || '--'}`,
          detail: _pcTr('برای بررسی عمیق‌تر DNS Leak می‌توانید از لینک سایت‌های بررسی در تب آموزش استفاده کنید.', 'For full DNS resolver inspection, you can also open external leak-checkers from the Setup Guide tab.'),
          tone: d.is_iran ? 'warn' : 'success',
        });
      }

      _setScoreRing(score);
      if (listEl) listEl.innerHTML = rows.map(_renderCheckRow).join('');

      if (adviceEl) {
        if (tips.length > 0) {
          adviceEl.innerHTML = `
            <div class="flex items-start gap-2">
              ${_pcIcon('lightbulb', 'w-4 h-4 shrink-0 mt-0.5 text-amber-500')}
              <div class="space-y-1 text-[11px] leading-relaxed t-main">
                <b class="block t-warn">${_pcTr('توصیه بهبود امنیت اتصال:', 'Recommendations:')}</b>
                ${tips.map((t) => `<span class="block">• ${_pcEsc(t)}</span>`).join('')}
              </div>
            </div>
          `;
          adviceEl.classList.remove('hidden');
        } else {
          adviceEl.classList.add('hidden');
        }
      }
    } catch (_) {
      window.clearSkeletonValues?.('#privacyCheckModal');
      _setScoreRing(0);
      if (listEl) {
        listEl.innerHTML = `<div class="card-inset rounded-xl p-4 text-center text-xs t-danger">${_pcTr('خطا در دریافت اطلاعات شبکه. لطفاً مجدداً تلاش کنید.', 'Failed to fetch network diagnostics. Please try again.')}</div>`;
      }
    } finally {
      _isChecking = false;
      if (recheckBtn) recheckBtn.disabled = false;
    }
  }

  async function openPrivacyCheckModal() {
    let returnTarget = null;
    for (const candidate of ['speedTestModal', 'tutorialModal']) {
      const el = getEl(candidate);
      if (el && !el.classList.contains('hidden')) {
        returnTarget = candidate;
        if (window.closeModal) window.closeModal(candidate);
        else el.classList.add('hidden');
        break;
      }
    }
    _privacyReturnModal = returnTarget;

    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('app', 'tools_modals');
    }
    if (window.openModal) {
      await window.openModal('privacyCheckModal');
    } else {
      getEl('privacyCheckModal')?.classList.remove('hidden');
    }
    window.syncTelegramBackButton?.();
    window.hapticFeedback?.('selection');
    runPrivacyCheck();
  }

  function closePrivacyCheckModal() {
    if (window.closeModal) {
      window.closeModal('privacyCheckModal');
    } else {
      getEl('privacyCheckModal')?.classList.add('hidden');
    }
    if (_privacyReturnModal) {
      const target = _privacyReturnModal;
      _privacyReturnModal = null;
      if (window.openModal) window.openModal(target);
      else getEl(target)?.classList.remove('hidden');
    }
    window.syncTelegramBackButton?.();
    window.hapticFeedback?.('selection');
  }

  async function openSpeedTestFromPrivacy() {
    _privacyReturnModal = null;
    if (window.closeModal) window.closeModal('privacyCheckModal');
    else getEl('privacyCheckModal')?.classList.add('hidden');
    if (typeof window.ensureFeatureScript === 'function') {
      await window.ensureFeatureScript('speedtest');
    }
    window.openSpeedTestModal?.();
  }

  window.openPrivacyCheckModal = openPrivacyCheckModal;
  window.closePrivacyCheckModal = closePrivacyCheckModal;
  window.runPrivacyCheck = runPrivacyCheck;
  window.openSpeedTestFromPrivacy = openSpeedTestFromPrivacy;
})();
