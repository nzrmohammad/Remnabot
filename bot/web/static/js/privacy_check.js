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
      const virtualIps = new Set();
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
          virtualIps: Array.from(virtualIps),
          localIps: Array.from(localIps),
          hasMdns,
          blocked: publicIps.size === 0 && virtualIps.size === 0 && localIps.size === 0 && !hasMdns,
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
        return (
          a === 10
          || a === 127
          || a === 0
          || (a === 169 && b === 254)
          || (a === 172 && b >= 16 && b <= 31)
          || (a === 192 && b === 168)
          || (a === 100 && b >= 64 && b <= 127)
          || (a === 198 && (b === 18 || b === 19)) // FakeIP / benchmark TUN
        );
      };
      const isVirtualAdapter = (ip) => /^26\.26\.26\./.test(String(ip || ''));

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
          else if (isVirtualAdapter(ip)) virtualIps.add(ip);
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
  }

  function _dedupDnsResolvers(resolvers) {
    const grouped = new Map();
    for (const r of (resolvers || [])) {
      const cc = String(r?.country_code || '').trim().toUpperCase();
      const label = String(r?.isp || r?.ip || '').trim() || '--';
      const key = `${cc}|${label.toLowerCase()}`;
      const prev = grouped.get(key);
      if (prev) {
        prev.count += 1;
      } else {
        grouped.set(key, { label, country_code: cc, count: 1 });
      }
    }
    return Array.from(grouped.values());
  }

  function _formatResolverBadgesHtml(resolvers) {
    const items = _dedupDnsResolvers(resolvers);
    if (!items.length) return _pcEsc('--');
    return items.map((item) => {
      const flag = (item.country_code && typeof window.renderFlagHtml === 'function')
        ? window.renderFlagHtml(item.country_code, 'w-4 h-3 inline-block rounded-[2px] object-cover shrink-0')
        : '';
      const countBadge = item.count > 1 ? `<span class="opacity-70 text-[10px]">×${item.count}</span>` : '';
      return `<span class="inline-flex items-center gap-1.5 card-inset px-2 py-0.5 rounded-md border border-card-border" dir="ltr">${flag}<span>${_pcEsc(item.label)}</span>${countBadge}</span>`;
    }).join(' ');
  }

  function _parseClientEnv(uaInput) {
    const ua = String(uaInput || navigator.userAgent || '');
    let os = _pcTr('نامشخص', 'Unknown');
    const androidMatch = ua.match(/Android\s*([\d.]+)?/i);
    const iosMatch = ua.match(/(?:iPhone|iPad|iPod).*?OS\s*([\d_]+)/i);
    if (androidMatch) os = `Android${androidMatch[1] ? ` ${androidMatch[1]}` : ''}`;
    else if (iosMatch) os = `iOS ${iosMatch[1].replace(/_/g, '.')}`;
    else if (/Windows NT 10\.0/i.test(ua)) os = 'Windows 10/11';
    else if (/Windows/i.test(ua)) os = 'Windows';
    else if (/Mac OS X/i.test(ua)) os = 'macOS';
    else if (/Linux/i.test(ua)) os = 'Linux';

    let browser = 'Browser';
    if (/Telegram/i.test(ua) || (window.Telegram?.WebApp?.platform && window.Telegram.WebApp.platform !== 'unknown')) {
      const tgPlat = window.Telegram?.WebApp?.platform;
      browser = tgPlat ? `Telegram (${tgPlat})` : 'Telegram WebView';
    } else if (/EdgA?\/([\d.]+)/i.test(ua)) {
      browser = `Edge ${ua.match(/EdgA?\/([\d.]+)/i)[1].split('.')[0]}`;
    } else if (/Chrome\/([\d.]+)/i.test(ua)) {
      browser = `Chrome ${ua.match(/Chrome\/([\d.]+)/i)[1].split('.')[0]}`;
    } else if (/Firefox\/([\d.]+)/i.test(ua)) {
      browser = `Firefox ${ua.match(/Firefox\/([\d.]+)/i)[1].split('.')[0]}`;
    } else if (/Version\/([\d.]+).*Safari/i.test(ua)) {
      browser = `Safari ${ua.match(/Version\/([\d.]+)/i)[1].split('.')[0]}`;
    }
    return { os, browser };
  }

  function _renderCheckRow({ icon, title, value = '', valueHtml = '', rowsList = null, detail = '', tone = 'success' }) {
    const toneMap = {
      success: { cls: 's-success-soft border-emerald-500/30', badge: _pcTr('سالم', 'Pass') },
      warn: { cls: 's-warn-soft border-amber-500/30', badge: _pcTr('توجه', 'Notice') },
      danger: { cls: 's-danger-soft border-rose-500/30', badge: _pcTr('نشت / خطر', 'Leak') },
      neutral: { cls: 'card-inset border-card-border t-muted', badge: _pcTr('اطلاعات', 'Info') },
    };
    const t = toneMap[tone] || toneMap.neutral;

    const bodyHtml = Array.isArray(rowsList) && rowsList.length > 0
      ? `<div class="card rounded-lg border border-card-border divide-y divide-card-border/50 text-[11px]">
          ${rowsList.map((r) => `
            <div class="flex items-center justify-between gap-2 px-2.5 py-1.5">
              <span class="t-muted text-[10px] shrink-0">${_pcEsc(r.label)}</span>
              <span class="font-semibold font-sans t-main text-left break-words" dir="${r.dir || 'auto'}">${r.html ?? _pcEsc(r.value ?? '--')}</span>
            </div>
          `).join('')}
        </div>`
      : `<div class="flex items-center justify-between gap-2 text-[11px] card px-2.5 py-1.5 rounded-lg border border-card-border">
          <span class="t-muted text-[10px] shrink-0">${_pcEsc(_pcTr('وضعیت:', 'Status:'))}</span>
          <span class="font-semibold font-sans t-main text-left break-all flex flex-wrap justify-end gap-1" dir="auto">${valueHtml || _pcEsc(value)}</span>
        </div>`;

    return `
      <div class="card-inset rounded-xl p-2.5 border border-card-border space-y-1.5">
        <div class="flex items-center justify-between gap-2">
          <span class="flex items-center gap-1.5 text-[11.5px] font-bold t-main min-w-0">
            ${_pcIcon(icon, 'w-3.5 h-3.5 shrink-0')}
            <span class="truncate">${_pcEsc(title)}</span>
          </span>
          <span class="px-2 py-0.5 rounded-full text-[10px] font-bold border shrink-0 ${t.cls}">${_pcEsc(t.badge)}</span>
        </div>
        ${bodyHtml}
        ${detail ? `<p class="text-[10.5px] t-muted leading-snug">${_pcEsc(detail)}</p>` : ''}
      </div>
    `;
  }

  async function runPrivacyCheck() {
    if (_isChecking) return;
    _isChecking = true;

    const recheckBtn = getEl('recheckPrivacyBtn');
    const loadingEl = getEl('privacyLoadingState');
    const resultsEl = getEl('privacyResultsBody');
    const listEl = getEl('privacyChecksList');
    const adviceEl = getEl('privacyAdviceBox');
    const ipEl = getEl('privacyIpVal');
    const locEl = getEl('privacyLocationVal');
    const ispEl = getEl('privacyIspVal');
    const tzEl = getEl('privacyTimezoneVal');

    if (recheckBtn) recheckBtn.disabled = true;
    loadingEl?.classList.remove('hidden');
    resultsEl?.classList.add('hidden');
    if (adviceEl) adviceEl.classList.add('hidden');

    const startedAt = Date.now();
    try {
      const scanPromise = (async () => {
        const [apiRes, webrtc] = await Promise.all([
          window.api?.request?.('/api/user/privacy-check'),
          _probeWebRtcIps(),
        ]);
        const d = apiRes?.ok && apiRes.data?.ok ? apiRes.data : {};
        const dnsResult = await _runDnsLeakProbe(d.dns_leak);
        return { d, webrtc, dnsResult };
      })();

      const { d, webrtc, dnsResult } = await Promise.race([
        scanPromise,
        new Promise((_, reject) => setTimeout(() => reject(new Error('Scan timeout')), 9500)),
      ]);

      const elapsed = Date.now() - startedAt;
      if (elapsed < 350) {
        await new Promise((r) => setTimeout(r, 350 - elapsed));
      }

      const browserTz = (() => {
        try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (_) { return ''; }
      })();
      const browserLang = String(navigator.language || d.headers?.accept_language || '').trim();
      const clientEnv = _parseClientEnv(d.headers?.user_agent);

      const flagHtml = (d.country_code && typeof window.renderFlagHtml === 'function')
        ? window.renderFlagHtml(d.country_code, 'w-4 h-3 inline-block rounded-[2px] object-cover shrink-0')
        : '';

      if (ipEl) {
        ipEl.innerHTML = d.ip
          ? `<span class="inline-flex items-center gap-1.5" dir="ltr">${flagHtml}<span>${_pcEsc(d.ip)}</span></span>`
          : '--';
      }
      if (locEl) {
        const locParts = [d.country, d.city].filter(Boolean).join(', ') || '--';
        locEl.innerHTML = locParts !== '--'
          ? `<span class="inline-flex items-center gap-1.5" dir="ltr">${flagHtml}<span>${_pcEsc(locParts)}</span></span>`
          : '--';
      }
      if (ispEl) ispEl.innerText = [d.isp, d.asn].filter(Boolean).join(' · ') || '--';
      if (tzEl) tzEl.innerText = d.timezone || '--';

      // Compute Anonymity / Connection Health Score (0..100)
      let score = 0;
      const tips = [];
      const rows = [];

      // 1. Tunnel / IP Origin (40 pts — only show card on anomaly/leak to keep summary clean)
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
      }

      // 2. Timezone Sync (20 pts — separate lines for Device TZ vs IP TZ + clear verdict)
      const tzMatch = Boolean(browserTz && d.timezone && browserTz.toLowerCase() === d.timezone.toLowerCase());
      const tzRows = [
        { label: _pcTr('ساعت دستگاه:', 'Device TZ:'), value: browserTz || '--', dir: 'ltr' },
        { label: _pcTr('منطقه زمانی IP:', 'IP Timezone:'), value: d.timezone || '--', dir: 'ltr' },
      ];
      if (!d.timezone || !browserTz) {
        score += 10;
        rows.push({
          icon: 'clock',
          title: _pcTr('تطابق منطقه زمانی (Timezone)', 'Timezone Consistency'),
          rowsList: tzRows,
          detail: _pcTr('نتیجه: امکان مقایسه خودکار منطقه زمانی سرور و دستگاه وجود نداشت.', 'Result: Could not compare device and IP timezones.'),
          tone: 'neutral',
        });
      } else if (tzMatch) {
        score += 20;
        rows.push({
          icon: 'clock',
          title: _pcTr('تطابق منطقه زمانی (Timezone)', 'Timezone Consistency'),
          rowsList: tzRows,
          detail: _pcTr('نتیجه: ساعت دستگاه با کشور آی‌پی شما کاملاً هم‌خوان است.', 'Result: Device timezone matches the exit IP timezone.'),
          tone: 'success',
        });
      } else {
        score += 5;
        rows.push({
          icon: 'clock',
          title: _pcTr('تطابق منطقه زمانی (Timezone)', 'Timezone Consistency'),
          rowsList: tzRows,
          detail: _pcTr('نتیجه: ناهماهنگی ساعت دستگاه و کشور سرور باعث کاهش امتیاز ناشناس‌بودن در سایت‌هایی مثل Whoer می‌شود.', 'Result: Timezone mismatch lowers anonymity score on checkers like Whoer.'),
          tone: 'warn',
        });
        if (!d.is_iran) {
          tips.push(_pcTr('برای سایت‌های حساس به لوکیشن، ساعت/Timezone گوشی یا مرورگر را با کشور سرور هماهنگ کنید.', 'For geo-sensitive sites, align your device/browser timezone with the VPN server country.'));
        }
      }

      // 3. WebRTC Leak Check (20 pts — ignores virtual TUN/Radmin/FakeIP adapters)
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
      } else if (webrtc.virtualIps?.length > 0) {
        score += 20;
        rows.push({
          icon: 'shield',
          title: _pcTr('تست نشت WebRTC', 'WebRTC Leak Test'),
          value: `${webrtc.virtualIps.join(', ')} (${_pcTr('آداپتور مجازی', 'Virtual TUN')})`,
          detail: _pcTr('آی‌پی دیده‌شده مربوط به آداپتور مجازی/VPN سیستم است و آی‌پی واقعی شما لو نرفته است.', 'Detected virtual/VPN TUN adapter address only; real ISP IP is not exposed.'),
          tone: 'success',
        });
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

      // 4. DNS Leak Check (20 pts — deduplicated with SVG country flags)
      if (dnsResult.enabled && !dnsResult.unavailable) {
        if (dnsResult.resolvers.length === 0) {
          score += 10;
          rows.push({
            icon: 'globe',
            title: _pcTr('تست نشت DNS', 'DNS Leak Test'),
            value: _pcTr('پاسخ Resolver دریافت نشد', 'No resolver observed'),
            detail: _pcTr('درخواست تست DNS به سرور نرسید؛ می‌توانید از تب بررسی اتصال هم تست بگیرید.', 'DNS probe did not reach the responder; you can also verify using external tools.'),
            tone: 'neutral',
          });
        } else if (dnsResult.hasIranLeak) {
          rows.push({
            icon: 'warning',
            title: _pcTr('تست نشت DNS', 'DNS Leak Test'),
            valueHtml: _formatResolverBadgesHtml(dnsResult.resolvers),
            detail: _pcTr('DNS مخابرات/اپراتور ایران درخواست‌ها را پردازش کرده است (نشت DNS)!', 'Iranian ISP DNS resolver detected (DNS Leak)!'),
            tone: 'danger',
          });
          tips.push(_pcTr('در تنظیمات کلاینت VPN خود گزینه FakeDNS / Route DNS را فعال و DNS ایران را از حالت مستقیم خارج کنید.', 'Enable FakeDNS / DNS routing inside your VPN client to prevent DNS leaks.'));
        } else {
          score += 20;
          rows.push({
            icon: 'shield',
            title: _pcTr('تست نشت DNS', 'DNS Leak Test'),
            valueHtml: _formatResolverBadgesHtml(dnsResult.resolvers),
            detail: _pcTr('تمام درخواست‌های DNS از Resolverهای امن غیرایرانی عبور کرد.', 'All DNS queries resolved through safe non-Iranian resolvers.'),
            tone: 'success',
          });
        }
      } else {
        score += 15;
      }

      // 5. IP Quality, Proxy & Hosting Type
      const ipTypeText = d.is_proxy
        ? _pcTr('پروکسی / VPN عمومی', 'Known Proxy / VPN')
        : (d.is_hosting
          ? _pcTr('دیتاسنتر / سرور (Hosting)', 'Datacenter / Hosting')
          : (d.is_mobile
            ? _pcTr('اینترنت همراه (Mobile)', 'Mobile Carrier')
            : (d.is_proxy_or_hosting
              ? _pcTr('دیتاسنتر / VPN', 'Datacenter / VPN')
              : _pcTr('شبکه خانگی / اپراتور', 'Residential / ISP'))));
      rows.push({
        icon: 'server',
        title: _pcTr('کیفیت و نوع IP (IP Quality)', 'IP Quality & Network Type'),
        rowsList: [
          { label: _pcTr('نوع شبکه:', 'Network Type:'), value: ipTypeText },
          {
            label: _pcTr('سرور اختصاصی ما:', 'Dedicated Node:'),
            value: d.is_our_node
              ? _pcTr(`تاییدشده${d.matched_node_name ? ` (${d.matched_node_name})` : ''}`, `Verified${d.matched_node_name ? ` (${d.matched_node_name})` : ''}`)
              : _pcTr('آی‌پی عمومی / خارجی', 'External IP'),
          },
        ],
        detail: d.is_hosting && !d.is_proxy
          ? _pcTr('آی‌پی دیتاسنتر طبیعی برای سرورهای VPN است (پرچم Proxy خاموش است).', 'Standard datacenter VPN server IP (clean proxy status).')
          : '',
        tone: d.is_proxy ? 'warn' : (d.is_iran ? 'danger' : 'success'),
      });

      // 6. OS, Browser & Language Environment
      rows.push({
        icon: 'device',
        title: _pcTr('محیط دستگاه، مرورگر و زبان', 'OS, Browser & Language'),
        rowsList: [
          { label: _pcTr('سیستم‌عامل:', 'OS:'), value: clientEnv.os, dir: 'ltr' },
          { label: _pcTr('مرورگر / کلاینت:', 'Browser / Client:'), value: clientEnv.browser, dir: 'ltr' },
          { label: _pcTr('زبان مرورگر:', 'Language:'), value: browserLang || '--', dir: 'ltr' },
        ],
        tone: 'neutral',
      });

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
      loadingEl?.classList.add('hidden');
      resultsEl?.classList.remove('hidden');
    } catch (_) {
      _setScoreRing(0);
      loadingEl?.classList.add('hidden');
      resultsEl?.classList.remove('hidden');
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

  window.openPrivacyCheckModal = openPrivacyCheckModal;
  window.closePrivacyCheckModal = closePrivacyCheckModal;
  window.runPrivacyCheck = runPrivacyCheck;
})();
