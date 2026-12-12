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
  const LAST_CHECK_STORAGE_KEY = 'remna_last_privacy_check';
  let _privacyReturnModal = null;
  let _isChecking = false;
  let _latestReportText = '';

  function _readLastPrivacySnapshot() {
    try {
      const raw = localStorage.getItem(LAST_CHECK_STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === 'object' ? parsed : null;
    } catch (_) {
      return null;
    }
  }

  function _saveLastPrivacySnapshot(snap) {
    try {
      localStorage.setItem(LAST_CHECK_STORAGE_KEY, JSON.stringify(snap));
    } catch (_) {}
  }

  async function _probeExternalTrace(timeoutMs = 2400) {
    const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    try {
      const res = await fetch(`https://speed.cloudflare.com/cdn-cgi/trace?_=${Date.now()}`, {
        cache: 'no-store',
        signal: ctrl?.signal,
      });
      if (!res.ok) return { ok: false };
      const text = await res.text();
      const map = {};
      text.split(/\r?\n/).forEach((line) => {
        const idx = line.indexOf('=');
        if (idx > 0) map[line.slice(0, idx).trim()] = line.slice(idx + 1).trim();
      });
      if (!map.ip) return { ok: false };
      return {
        ok: true,
        ip: map.ip,
        country_code: String(map.loc || '').toUpperCase(),
        tls: map.tls || '',
        http: map.http || '',
      };
    } catch (_) {
      return { ok: false };
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  async function _probeLatency(samples = 4) {
    const validTimes = [];
    let unstableOrFailed = 0;
    for (let i = 0; i < samples; i += 1) {
      const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
      const timer = ctrl ? setTimeout(() => ctrl.abort(), 1800) : null;
      const t0 = performance.now();
      let measured = null;
      try {
        const res = await fetch(`/health?_=${Date.now()}_${i}`, {
          cache: 'no-store',
          signal: ctrl?.signal,
        });
        if (res.ok || res.status < 500) {
          measured = Math.max(1, Math.round(performance.now() - t0));
        }
      } catch (_) {} finally {
        if (timer) clearTimeout(timer);
      }
      if (measured === null) {
        unstableOrFailed += 1;
      } else {
        if (measured > 1000) unstableOrFailed += 1;
        // Skip sample 0 cold TLS handshake only if we still have later probes
        if (i > 0 || samples === 1) validTimes.push(measured);
      }
    }
    if (!validTimes.length) {
      return { avgMs: 0, jitterMs: 0, stabilityPct: 0 };
    }
    const avgMs = Math.round(validTimes.reduce((a, b) => a + b, 0) / validTimes.length);
    let jitterSum = 0;
    for (let i = 1; i < validTimes.length; i += 1) {
      jitterSum += Math.abs(validTimes[i] - validTimes[i - 1]);
    }
    const jitterMs = validTimes.length > 1 ? Math.round(jitterSum / (validTimes.length - 1)) : 0;
    const stabilityPct = Math.max(0, Math.round(((samples - unstableOrFailed) / samples) * 100));
    return { avgMs, jitterMs, stabilityPct };
  }

  function _isDatacenterIsp(ispText) {
    return /\b(?:hetzner|ovh|digitalocean|vultr|linode|akamai|amazon|aws|google\s*cloud|azure|microsoft|cloudflare|m247|datacamp|contabo|leaseweb|scaleway|aeza|oracle|alibaba|hostinger|choopa|quadranet|tzulo|gcore|frantech|buyvm|stark\s*industries|proton|mullvad|server|hosting|cloud|datacenter|data\s*center|vps)\b/i.test(String(ispText || ''));
  }

  async function _lookupExternalIpIntel(ip, timeoutMs = 1900) {
    if (!ip) return null;
    const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    try {
      const url = `https://ipwho.is/${encodeURIComponent(ip)}?fields=success,country,country_code,city,connection,timezone`;
      const res = await fetch(url, { cache: 'no-store', signal: ctrl?.signal });
      if (!res.ok) return null;
      const json = await res.json();
      if (!json?.success) return null;
      return {
        country: String(json.country || ''),
        country_code: String(json.country_code || '').toUpperCase(),
        city: String(json.city || ''),
        isp: String(json.connection?.isp || json.connection?.org || ''),
        asn: json.connection?.asn ? `AS${json.connection.asn}` : '',
        timezone: String(json.timezone?.id || ''),
      };
    } catch (_) {
      return null;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  function _probeWebRtcIps(timeoutMs = 1700) {
    return new Promise((resolve) => {
      const RTCPeer = window.RTCPeerConnection || window.webkitRTCPeerConnection || window.mozRTCPeerConnection;
      if (!RTCPeer) {
        resolve({ supported: false, publicIps: [], publicIpv6s: [], virtualIps: [], localIps: [], hasMdns: false, blocked: true });
        return;
      }

      const publicIps = new Set();
      const publicIpv6s = new Set();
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
          publicIpv6s: Array.from(publicIpv6s),
          virtualIps: Array.from(virtualIps),
          localIps: Array.from(localIps),
          hasMdns,
          blocked: publicIps.size === 0 && publicIpv6s.size === 0 && virtualIps.size === 0 && localIps.size === 0 && !hasMdns,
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
          else if (ip.includes(':')) publicIpv6s.add(ip);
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
      return `<span class="inline-flex items-center gap-1" dir="ltr">${flag}<span>${_pcEsc(item.label)}</span>${countBadge}</span>`;
    }).join('<span class="opacity-45 mx-1">·</span>');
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

  function _ipWithFlagHtml(ip, cc) {
    if (!ip) return _pcEsc('--');
    const flag = (cc && typeof window.renderFlagHtml === 'function')
      ? window.renderFlagHtml(cc, 'w-4 h-3 inline-block rounded-[2px] object-cover shrink-0')
      : '';
    return `<span class="inline-flex items-center gap-1.5" dir="ltr">${flag}<span>${_pcEsc(ip)}</span></span>`;
  }

  function _renderCheckRow({ icon, title, value = '', valueHtml = '', rowsList = null, detail = '', detailHtml = '', tone = 'success' }) {
    const toneMap = {
      success: { cls: 's-success-soft border-emerald-500/30', badge: _pcTr('سالم', 'Pass') },
      warn: { cls: 's-warn-soft border-amber-500/30', badge: _pcTr('توجه', 'Notice') },
      danger: { cls: 's-danger-soft border-rose-500/30', badge: _pcTr('نشت / خطر', 'Leak') },
      neutral: { cls: 'card-inset border-card-border t-muted', badge: _pcTr('اطلاعات', 'Info') },
    };
    const t = toneMap[tone] || toneMap.neutral;

    const bodyHtml = Array.isArray(rowsList) && rowsList.length > 0
      ? `<div class="card rounded-lg border border-card-border py-1 text-[11px] space-y-0.5">
          ${rowsList.map((r) => `
            <div class="flex items-center justify-between gap-2 px-2.5 py-1">
              <span class="t-muted text-[10px] shrink-0">${r.labelHtml ?? _pcEsc(r.label)}</span>
              <span class="font-semibold font-sans t-main text-left break-words" dir="${r.dir || 'auto'}">${r.html ?? _pcEsc(r.value ?? '--')}</span>
            </div>
          `).join('')}
        </div>`
      : `<div class="flex items-center justify-between gap-2 text-[11px] card px-2.5 py-1.5 rounded-lg border border-card-border">
          <span class="t-muted text-[10px] shrink-0">${_pcEsc(_pcTr('وضعیت:', 'Status:'))}</span>
          <span class="font-semibold font-sans t-main text-left break-all flex flex-wrap justify-end gap-1" dir="auto">${valueHtml || _pcEsc(value)}</span>
        </div>`;

    const renderedDetail = detailHtml
      ? `<p class="text-[10.5px] t-muted leading-snug">${detailHtml}</p>`
      : (detail ? `<p class="text-[10.5px] t-muted leading-snug">${_pcEsc(detail)}</p>` : '');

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
        ${renderedDetail}
      </div>
    `;
  }

  async function runPrivacyCheck() {
    if (_isChecking) return;
    _isChecking = true;

    const recheckBtn = getEl('recheckPrivacyBtn');
    const copyBtn = getEl('copyPrivacyReportBtn');
    const loadingEl = getEl('privacyLoadingState');
    const resultsEl = getEl('privacyResultsBody');
    const historyEl = getEl('privacyHistoryBanner');
    const listEl = getEl('privacyChecksList');
    const adviceEl = getEl('privacyAdviceBox');
    const ipEl = getEl('privacyIpVal');
    const locEl = getEl('privacyLocationVal');
    const ispEl = getEl('privacyIspVal');
    const tzEl = getEl('privacyTimezoneVal');

    if (recheckBtn) recheckBtn.disabled = true;
    if (copyBtn) copyBtn.disabled = true;
    loadingEl?.classList.remove('hidden');
    resultsEl?.classList.add('hidden');
    historyEl?.classList.add('hidden');
    if (adviceEl) adviceEl.classList.add('hidden');

    const prevSnap = _readLastPrivacySnapshot();
    const startedAt = Date.now();
    try {
      const scanPromise = (async () => {
        const [apiRes, webrtc, trace, latency] = await Promise.all([
          window.api?.request?.('/api/user/privacy-check'),
          _probeWebRtcIps(),
          _probeExternalTrace(),
          _probeLatency(),
        ]);
        const d = apiRes?.ok && apiRes.data?.ok ? apiRes.data : {};
        const dnsResult = await _runDnsLeakProbe(d.dns_leak);
        return { d, webrtc, trace, latency, dnsResult };
      })();

      const { d, webrtc, trace, latency, dnsResult } = await Promise.race([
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

      const isSplitIrBypass = Boolean(d.is_iran && trace.ok && trace.country_code && trace.country_code !== 'IR');
      const extIntel = isSplitIrBypass ? await _lookupExternalIpIntel(trace.ip) : null;
      const heroCc = isSplitIrBypass ? (extIntel?.country_code || trace.country_code) : d.country_code;
      const heroIp = isSplitIrBypass ? trace.ip : d.ip;
      const heroCountry = isSplitIrBypass ? (extIntel?.country || trace.country_code) : d.country;
      const heroCity = isSplitIrBypass ? (extIntel?.city || '') : d.city;
      const heroIsp = isSplitIrBypass ? (extIntel?.isp || d.isp) : d.isp;
      const heroAsn = isSplitIrBypass ? (extIntel?.asn || '') : d.asn;
      const heroTz = isSplitIrBypass ? (extIntel?.timezone || '') : d.timezone;

      const flagHtml = (heroCc && typeof window.renderFlagHtml === 'function')
        ? window.renderFlagHtml(heroCc, 'w-4 h-3 inline-block rounded-[2px] object-cover shrink-0')
        : '';

      if (ipEl) {
        ipEl.innerHTML = heroIp
          ? `<span class="inline-flex items-center gap-1.5" dir="ltr">${flagHtml}<span>${_pcEsc(heroIp)}</span></span>`
          : '--';
      }
      if (locEl) {
        const locParts = [heroCountry, heroCity].filter(Boolean).join(', ') || '--';
        locEl.innerHTML = locParts !== '--'
          ? `<span class="inline-flex items-center gap-1.5" dir="ltr">${flagHtml}<span>${_pcEsc(locParts)}</span></span>`
          : '--';
      }
      if (ispEl) ispEl.innerText = [heroIsp, heroAsn].filter(Boolean).join(' · ') || '--';
      if (tzEl) tzEl.innerText = heroTz || '--';

      // Compute Anonymity / Connection Health Score (0..100)
      let score = 0;
      const tips = [];
      const rows = [];

      // 1. Dual Path / Split-Tunneling & Routing Check (40 pts)
      if (isSplitIrBypass) {
        score += 32;
        rows.push({
          icon: 'route',
          title: _pcTr('مسیر اتصال و قوانین مسیریابی', 'Routing & Split-Tunneling'),
          rowsList: [
            {
              labelHtml: _pcIsEn() ? 'Bot Route (<span dir="ltr">.ir</span>):' : 'مسیر ربات (<span dir="ltr" class="inline-block font-sans">.ir</span>):',
              html: _ipWithFlagHtml(d.ip, d.country_code || 'IR'),
            },
            {
              label: _pcTr('اینترنت آزاد:', 'Global Exit:'),
              html: _ipWithFlagHtml(trace.ip, trace.country_code),
            },
          ],
          detailHtml: _pcIsEn()
            ? 'Even with TUN active, client routing rules send <span dir="ltr">.ir</span> domains direct while global internet routes through the VPN.'
            : 'حتی با روشن بودن TUN، قانون مسیریابی کلاینت باعث می‌شود سایت‌های ایرانی (<span dir="ltr" class="inline-block font-sans">.ir</span>) و ربات با IP ایران باز شوند تا سرویس‌های داخلی بدون اختلال کار کنند؛ اینترنت آزاد از سرور خارجی عبور می‌کند.',
          tone: 'warn',
        });
        tips.push(
          _pcIsEn()
            ? 'Disable direct <span dir="ltr">.ir</span> routing rules in your VPN client if you also want <span dir="ltr">.ir</span> domains routed through the tunnel.'
            : 'اگر می‌خواهید تمام سایت‌های <span dir="ltr" class="inline-block font-sans">.ir</span> هم از تونل رد شوند، در کلاینت VPN قانون عبور مستقیم دامنه‌های ایران (<span dir="ltr" class="inline-block font-sans">Bypass .ir</span>) را موقتاً غیرفعال کنید.'
        );
      } else if (!d.ip || d.is_private) {
        score += 20;
        rows.push({
          icon: 'route',
          title: _pcTr('موقعیت و تونل IP', 'IP & Tunnel Location'),
          value: d.ip || _pcTr('نامشخص', 'Unknown'),
          detail: _pcTr('آی‌پی عمومی قابل تشخیص نیست (شبکه محلی یا پشت پروکسی داخلی).', 'Public IP unavailable (local or internal network).'),
          tone: 'neutral',
        });
      } else if (d.is_iran) {
        rows.push({
          icon: 'route',
          title: _pcTr('موقعیت و تونل IP', 'IP & Tunnel Location'),
          value: `${d.ip} (${d.country || 'Iran'})`,
          detail: _pcTr('اتصال مستقیم با آی‌پی ایران است؛ VPN هنوز فعال نیست یا کل ترافیک بدون تونل عبور می‌کند.', 'Direct Iran IP detected; VPN is inactive or bypassed.'),
          tone: 'danger',
        });
        tips.push(_pcEsc(_pcTr('اگر VPN روشن است، در تنظیمات Happ / v2rayNG / Hiddify مطمئن شوید حالت TUN و مسیریابی کامل فعال است.', 'Ensure TUN mode or full app routing is enabled inside your VPN client.')));
      } else {
        score += 40;
        if (trace.ok && trace.ip) {
          const sameExit = trace.ip === d.ip;
          rows.push({
            icon: 'route',
            title: _pcTr('مسیر اتصال و تفکیک ترافیک', 'Routing & Split-Tunneling'),
            rowsList: sameExit
              ? [{ label: _pcTr('حالت تونل:', 'Tunnel Mode:'), value: _pcTr('یکپارچه (Full Tunnel)', 'Unified (Full Tunnel)') }]
              : [
                  {
                    labelHtml: _pcIsEn() ? 'Bot Route (<span dir="ltr">.ir</span>):' : 'مسیر ربات (<span dir="ltr" class="inline-block font-sans">.ir</span>):',
                    html: _ipWithFlagHtml(d.ip, d.country_code),
                  },
                  {
                    label: _pcTr('اینترنت آزاد:', 'Global Exit:'),
                    html: _ipWithFlagHtml(trace.ip, trace.country_code),
                  },
                ],
            detail: sameExit
              ? _pcTr('تمام ترافیک وب و ربات از یک مسیر امن غیرایرانی عبور می‌کند.', 'All web and bot traffic passes through a single non-Iranian tunnel.')
              : _pcTr('هر دو مسیر از IP غیرایرانی عبور می‌کنند (تفکیک لوکیشن یا بالانس سرور).', 'Both paths resolve via non-Iranian exit nodes.'),
            tone: 'success',
          });
        }
      }

      // 2. Timezone Sync (20 pts — compares against active exit timezone)
      const tzMatch = Boolean(browserTz && heroTz && browserTz.toLowerCase() === heroTz.toLowerCase());
      const tzRows = [
        { label: _pcTr('ساعت دستگاه:', 'Device TZ:'), value: browserTz || '--', dir: 'ltr' },
        { label: _pcTr('منطقه زمانی IP:', 'IP Timezone:'), value: heroTz || '--', dir: 'ltr' },
      ];
      if (!heroTz || !browserTz) {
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
        if (!d.is_iran || isSplitIrBypass) {
          tips.push(_pcEsc(_pcTr('برای سایت‌های حساس به لوکیشن، ساعت/Timezone گوشی یا مرورگر را با کشور سرور هماهنگ کنید.', 'For geo-sensitive sites, align your device/browser timezone with the VPN server country.')));
        }
      }

      // 3. WebRTC Leak Check (20 pts)
      const leakedOtherIp = webrtc.publicIps.filter((ip) => ip && ip !== d.ip && ip !== trace.ip);
      if (leakedOtherIp.length > 0) {
        rows.push({
          icon: 'warning',
          title: _pcTr('تست نشت WebRTC', 'WebRTC Leak Test'),
          value: leakedOtherIp.join(', '),
          detail: _pcTr('آی‌پی واقعی دیگری از طریق WebRTC دیده شد! ممکن است هویت اصلی شما لو برود.', 'Another public IP leaked via WebRTC!'),
          tone: 'danger',
        });
        tips.push(_pcEsc(_pcTr('در مرورگر/کلاینت VPN گزینه Prevent WebRTC Leak یا حالت TUN Mode را فعال کنید.', 'Enable WebRTC leak protection or full TUN mode in your VPN client.')));
      } else if (webrtc.virtualIps?.length > 0) {
        score += 20;
        rows.push({
          icon: 'shield',
          title: _pcTr('تست نشت WebRTC', 'WebRTC Leak Test'),
          value: webrtc.virtualIps.join(', '),
          detail: _pcTr('آی‌پی دیده‌شده مربوط به آداپتور مجازی/VPN سیستم است و آی‌پی واقعی شما لو نرفته است (تنظیمات روتینگ می‌تواند آن را به‌شکل داخلی نمایش دهد).', 'Detected virtual/VPN TUN adapter address only; real ISP IP is not exposed.'),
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

      // 4. IPv6 Dual-Stack Leak Check
      const tunnelIpv6 = [d.ip, trace.ip].find((x) => x && x.includes(':')) || '';
      const leakedIpv6 = (webrtc.publicIpv6s || []).filter((ip) => ip && ip !== tunnelIpv6);
      if (leakedIpv6.length > 0) {
        rows.push({
          icon: 'warning',
          title: _pcTr('تست نشت IPv6', 'IPv6 Leak Test'),
          value: leakedIpv6[0],
          detail: _pcTr('آی‌پی IPv6 خارج از تونل دیده شد؛ در اینترنت سیم‌کارت ممکن است هویت اصلی از مسیر IPv6 افشا شود.', 'Public IPv6 exposed outside tunnel.'),
          tone: 'warn',
        });
      } else {
        rows.push({
          icon: 'globe',
          title: _pcTr('تست نشت IPv6', 'IPv6 Leak Test'),
          value: tunnelIpv6 || _pcTr('غیرفعال / بدون نشت', 'Disabled / No leak'),
          detail: tunnelIpv6
            ? _pcTr('IPv6 از داخل تونل عبور می‌کند.', 'IPv6 routed safely through the tunnel.')
            : _pcTr('هیچ نشت IPv6 عمومی روی شبکه مشاهده نشد.', 'No public IPv6 leak observed.'),
          tone: 'success',
        });
      }

      // 5. DNS Leak Check (20 pts — single inline container without nested boxes)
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
          tips.push(_pcEsc(_pcTr('در تنظیمات کلاینت VPN خود گزینه FakeDNS / Route DNS را فعال و DNS ایران را از حالت مستقیم خارج کنید.', 'Enable FakeDNS / DNS routing inside your VPN client to prevent DNS leaks.')));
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

      // 6. Latency, Jitter, Stability & Protocol
      if (latency && latency.avgMs > 0) {
        const protoLabel = [trace.tls || 'TLS', trace.http || 'HTTP/2'].filter(Boolean).join(' · ');
        const stabText = latency.stabilityPct >= 100
          ? _pcTr('100% پایدار', '100% Stable')
          : _pcTr(`${latency.stabilityPct}% دارای نوسان/افت بسته`, `${latency.stabilityPct}% Unstable / Loss`);
        rows.push({
          icon: 'zap',
          title: _pcTr('پینگ، ثبات و پروتکل', 'Latency, Stability & Protocol'),
          rowsList: [
            { label: _pcTr('تاخیر تا سرور:', 'Server Ping:'), value: `${latency.avgMs} ms`, dir: 'ltr' },
            { label: _pcTr('نوسان (Jitter):', 'Jitter:'), value: `${latency.jitterMs} ms`, dir: 'ltr' },
            { label: _pcTr('ثبات اتصال:', 'Packet Stability:'), value: stabText },
            { label: _pcTr('پروتکل اتصال:', 'Protocol:'), value: protoLabel, dir: 'ltr' },
          ],
          tone: latency.stabilityPct < 100 || latency.avgMs > 600 ? 'warn' : 'success',
        });
      }

      // 7. IP Quality & Network Type (cleaned labels, valid icon 'nodes')
      const isDcByIsp = _isDatacenterIsp(`${heroIsp} ${isSplitIrBypass ? '' : (d.org || '')}`);
      const isProxyIp = isSplitIrBypass ? false : Boolean(d.is_proxy);
      const isHostingServer = isSplitIrBypass
        ? isDcByIsp
        : Boolean(d.is_hosting || d.is_our_node || d.is_proxy_or_hosting || isDcByIsp);
      const isMobileIp = isSplitIrBypass ? false : Boolean(d.is_mobile);
      const ipTypeText = isProxyIp
        ? _pcTr('پروکسی / VPN عمومی', 'Known Proxy / VPN')
        : (isHostingServer
          ? _pcTr('دیتاسنتر / سرور', 'Datacenter / Server')
          : (isMobileIp
            ? _pcTr('اینترنت همراه', 'Mobile Carrier')
            : _pcTr('شبکه خانگی / اپراتور', 'Residential / ISP')));
      const qualityRows = [{ label: _pcTr('نوع شبکه:', 'Network Type:'), value: ipTypeText }];
      if (d.abuse_confidence_score !== null && d.abuse_confidence_score !== undefined) {
        qualityRows.push({
          label: _pcTr('ریسک Blacklist:', 'Blacklist Risk:'),
          value: `${d.abuse_confidence_score}%`,
          dir: 'ltr',
        });
      }
      rows.push({
        icon: 'nodes',
        title: _pcTr('کیفیت و نوع IP', 'IP Quality & Type'),
        rowsList: qualityRows,
        detail: isHostingServer && !isProxyIp
          ? _pcTr('آی‌پی دیتاسنتر برای سرورهای VPN طبیعی است.', 'Standard datacenter VPN server IP.')
          : '',
        tone: isProxyIp || Number(d.abuse_confidence_score || 0) >= 25 ? 'warn' : (d.is_iran && !isSplitIrBypass ? 'danger' : 'success'),
      });

      // 8. OS, Browser & Language Environment (valid icon 'phone')
      rows.push({
        icon: 'phone',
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

      // Save snapshot & render Before/After diff when changed
      const curSnap = { ip: heroIp || '--', cc: heroCc || '', score, ts: Date.now() };
      _saveLastPrivacySnapshot(curSnap);
      if (historyEl) {
        if (prevSnap && (prevSnap.ip !== curSnap.ip || prevSnap.score !== curSnap.score)) {
          const delta = curSnap.score - Number(prevSnap.score || 0);
          const deltaTxt = delta > 0 ? `+${delta}%` : `${delta}%`;
          const deltaCls = delta >= 0 ? 't-success' : 't-warn';
          historyEl.innerHTML = `
            <span class="t-muted">${_pcEsc(_pcTr('نسبت به بررسی قبل:', 'Vs previous scan:'))} <b class="font-sans t-main" dir="ltr">${_pcEsc(prevSnap.ip || '--')} (${_pcEsc(String(prevSnap.score ?? 0))}%)</b></span>
            <span class="font-sans font-extrabold ${deltaCls}" dir="ltr">${_pcEsc(deltaTxt)}</span>
          `;
          historyEl.classList.remove('hidden');
        } else {
          historyEl.classList.add('hidden');
        }
      }

      // Build clean support diagnostic report
      _latestReportText = [
        `RemnaBot Connection Check`,
        `Score: ${score}%`,
        `Exit IP: ${heroIp || '--'} (${heroCc || '--'})`,
        isSplitIrBypass ? `Panel IP (.ir): ${d.ip || '--'} (IR) [Split/Routing Active]` : `ISP: ${d.isp || '--'} ${d.asn || ''}`.trim(),
        latency?.avgMs ? `Latency: ${latency.avgMs}ms | Jitter: ${latency.jitterMs}ms | Stability: ${latency.stabilityPct}%` : '',
        `Timezone: Device=${browserTz || '--'} | IP=${heroTz || '--'}`,
        `WebRTC: ${leakedOtherIp.length ? `Leak(${leakedOtherIp.join(',')})` : (webrtc.virtualIps?.length ? webrtc.virtualIps.join(',') : (webrtc.hasMdns ? 'mDNS' : 'Clean'))}`,
        `IPv6: ${leakedIpv6.length ? leakedIpv6[0] : (tunnelIpv6 || 'Disabled/Clean')}`,
        `DNS: ${dnsResult.enabled ? (dnsResult.resolvers.map(r => `${r.isp || r.ip}(${r.country_code || '?'})`).join(', ') || 'No probe') : 'Disabled'}`,
        `Client: ${clientEnv.os} | ${clientEnv.browser} | ${browserLang || '--'}`,
      ].filter(Boolean).join('\n');

      if (adviceEl) {
        if (tips.length > 0) {
          adviceEl.innerHTML = `
            <div class="flex items-start gap-2">
              ${_pcIcon('lightbulb', 'w-4 h-4 shrink-0 mt-0.5 text-amber-500')}
              <div class="space-y-1 text-[11px] leading-relaxed t-main">
                <b class="block t-warn">${_pcTr('توصیه بهبود امنیت اتصال:', 'Recommendations:')}</b>
                ${tips.map((t) => `<span class="block">• ${t}</span>`).join('')}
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
      if (copyBtn) copyBtn.disabled = !_latestReportText;
    }
  }

  function copyPrivacyReport() {
    if (!_latestReportText) return;
    if (typeof window.copyToClipboard === 'function') {
      window.copyToClipboard(_latestReportText, _pcTr('گزارش تشخیص اتصال کپی شد.', 'Diagnostic report copied.'), 'success');
    } else if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(_latestReportText).catch(() => {});
    }
    window.hapticFeedback?.('success');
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
  window.copyPrivacyReport = copyPrivacyReport;
})();
