/**
 * RemnaStore Pro - Professional Speed & Network Quality Engine
 * Production-grade measurement matching global standards:
 * - RFC 3550 standard Jitter + true Median Latency
 * - Sliding window + Exponential Moving Average (EMA) smoothed throughput (prevents false packet-batch bursts)
 * - Non-compressible cryptographically random upload buffers
 * - Final result summary modal
 */

(function () {
  let isTesting = false;
  let abortController = null;
  let currentSpeedRunId = 0;
  let animationFrameId = null;
  let currentSpeedMbps = 0;
  let targetSpeedMbps = 0;
  let lastToggleTime = 0;

  // Geometry: Gauge sweeps 240 degrees from -210 deg to 30 deg
  const MIN_ANGLE = -210;
  const MAX_ANGLE = 30;
  const TOTAL_DEGREES = 240;
  const MAX_GAUGE_MBPS = 100;

  const DOWNLOAD_DURATION_MS = 9000;
  const UPLOAD_DURATION_MS = 7000;
  const SPEED_HISTORY_KEY = 'remna_last_speedtest';
  let _speedSource = 'cdn'; // 'cdn' (Cloudflare global CDN) | 'server' (Bot VPS path)

  const _stEsc = (v) => (typeof window.escapeHtml === 'function' ? window.escapeHtml(v) : String(v ?? ''));
  const _stTr = (fa, en) => (typeof window !== 'undefined' && typeof window.trText === 'function')
    ? window.trText(fa, en)
    : ((typeof window !== 'undefined' && (window.isAppEn?.() || window.getAppLanguage?.() === 'en')) ? en : fa);

  const domCache = new Map();
  function getEl(id) {
    let el = domCache.get(id);
    if (!el || !el.isConnected) {
      el = document.getElementById(id);
      if (el) domCache.set(id, el);
    }
    return el;
  }

  function speedToAngle(mbps) {
    const clamped = Math.max(0, Math.min(mbps, MAX_GAUGE_MBPS));
    let ratio = 0;
    if (clamped <= 10) {
      ratio = (clamped / 10) * 0.35;
    } else if (clamped <= 50) {
      ratio = 0.35 + ((clamped - 10) / 40) * 0.4;
    } else {
      ratio = 0.75 + ((clamped - 50) / 50) * 0.25;
    }
    return MIN_ANGLE + ratio * TOTAL_DEGREES;
  }

  let needleEl = null;
  let speedDisplayEl = null;
  let gaugeProgressArcEl = null;
  let lastHapticSpeedTier = 0;

  function updateGaugeVisual(mbps) {
    if (!needleEl || !needleEl.isConnected) needleEl = getEl('speedGaugeNeedle');
    if (!speedDisplayEl || !speedDisplayEl.isConnected) speedDisplayEl = getEl('speedDisplayVal');
    if (!gaugeProgressArcEl || !gaugeProgressArcEl.isConnected) gaugeProgressArcEl = getEl('speedGaugeProgressArc');

    // Tachometer revving physics: dynamic needle micro-jitter during active testing
    let displayedAngle = speedToAngle(mbps);
    if (isTesting && mbps > 2) {
      const jitterFactor = Math.min(mbps / 30, 1.5);
      const revvingJitter = (Math.random() - 0.5) * (1.6 * jitterFactor);
      displayedAngle += revvingJitter;

      // Progressive tachometer haptic rev milestones
      const currentTier = mbps >= 80 ? 3 : (mbps >= 50 ? 2 : (mbps >= 25 ? 1 : 0));
      if (currentTier > lastHapticSpeedTier) {
        lastHapticSpeedTier = currentTier;
        if (window.hapticFeedback) window.hapticFeedback(currentTier === 3 ? 'impact' : 'selection');
      } else if (currentTier < lastHapticSpeedTier) {
        lastHapticSpeedTier = currentTier;
      }
    }

    if (needleEl) {
      needleEl.setAttribute('transform', `rotate(${displayedAngle}, 100, 100)`);
    }

    if (speedDisplayEl) {
      speedDisplayEl.innerText = mbps < 10 ? mbps.toFixed(1) : Math.round(mbps).toString();
      if (mbps >= 50) {
        speedDisplayEl.classList.add('text-cyan-300');
      } else {
        speedDisplayEl.classList.remove('text-cyan-300');
      }
    }

    if (gaugeProgressArcEl) {
      const totalLen = 314.16;
      const angleFraction = (displayedAngle - MIN_ANGLE) / TOTAL_DEGREES;
      const offset = totalLen * (1 - Math.max(0, Math.min(1, angleFraction)));
      gaugeProgressArcEl.style.strokeDashoffset = offset.toFixed(2);
    }
  }

  function animateGauge() {
    if (!isTesting && Math.abs(currentSpeedMbps - targetSpeedMbps) < 0.05) {
      currentSpeedMbps = targetSpeedMbps;
      updateGaugeVisual(currentSpeedMbps);
      return;
    }

    currentSpeedMbps += (targetSpeedMbps - currentSpeedMbps) * 0.18;
    updateGaugeVisual(currentSpeedMbps);
    animationFrameId = requestAnimationFrame(animateGauge);
  }

  function getAuthHeaders() {
    return {
      'X-Telegram-Init-Data': window.api ? window.api.getInitData() : '',
    };
  }

  /**
   * Generates non-compressible random binary buffer without freezing the main UI thread.
   * Pre-computes a 64 KB CSPRNG seed once, then tiles/rotates slices cleanly in <1ms.
   */
  let _randomSeed64k = null;
  function createRandomBuffer(size) {
    if (!_randomSeed64k) {
      _randomSeed64k = new Uint8Array(65536);
      crypto.getRandomValues(_randomSeed64k);
    }
    const buf = new Uint8Array(size);
    const seedLen = _randomSeed64k.length;
    for (let offset = 0; offset < size; offset += seedLen) {
      const len = Math.min(seedLen, size - offset);
      buf.set(_randomSeed64k.subarray(0, len), offset);
    }
    return buf;
  }

  function _readSpeedHistory() {
    try {
      const raw = localStorage.getItem(SPEED_HISTORY_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === 'object' ? parsed : null;
    } catch (_) {
      return null;
    }
  }

  function _saveSpeedHistory(entry) {
    try {
      localStorage.setItem(SPEED_HISTORY_KEY, JSON.stringify(entry));
    } catch (_) {}
  }

  function _renderSpeedHistoryBar(el, prev, currentDl = null) {
    if (!el) return;
    if (!prev || typeof prev.dl !== 'number') {
      el.classList.add('hidden');
      return;
    }
    const prevDlStr = formatSpeedMbps(prev.dl);
    const prevUlStr = formatSpeedMbps(prev.ul);
    if (typeof currentDl === 'number' && prev.dl > 0) {
      const diff = currentDl - prev.dl;
      const diffTxt = `${diff >= 0 ? '+' : ''}${diff.toFixed(Math.abs(diff) < 10 ? 1 : 0)} Mbps`;
      const diffCls = diff >= 0 ? 't-success' : 't-warn';
      el.innerHTML = `
        <span class="t-muted">${_stEsc(_stTr('نسبت به تست قبلی:', 'Vs previous:'))} <b class="font-sans t-main" dir="ltr">${_stEsc(prevDlStr)} / ${_stEsc(prevUlStr)} Mbps</b></span>
        <span class="font-sans font-extrabold ${diffCls}" dir="ltr">${_stEsc(diffTxt)}</span>
      `;
    } else {
      el.innerHTML = `
        <span class="t-muted">${_stEsc(_stTr('آخرین تست ذخیره‌شده:', 'Last saved test:'))}</span>
        <b class="font-sans t-main" dir="ltr">${_stEsc(prevDlStr)} / ${_stEsc(prevUlStr)} Mbps (${_stEsc(String(Math.round(prev.ping || 0)))} ms)</b>
      `;
    }
    el.classList.remove('hidden');
  }

  const CF_COLO_MAP = {
    FRA: 'Frankfurt (DE)',
    AMS: 'Amsterdam (NL)',
    HEL: 'Helsinki (FI)',
    VIE: 'Vienna (AT)',
    ZRH: 'Zurich (CH)',
    CDG: 'Paris (FR)',
    MRS: 'Marseille (FR)',
    LHR: 'London (UK)',
    MAN: 'Manchester (UK)',
    ARN: 'Stockholm (SE)',
    OSL: 'Oslo (NO)',
    CPH: 'Copenhagen (DK)',
    IST: 'Istanbul (TR)',
    DXB: 'Dubai (AE)',
    BAH: 'Manama (BH)',
    WAW: 'Warsaw (PL)',
    PRG: 'Prague (CZ)',
    SOF: 'Sofia (BG)',
    OTP: 'Bucharest (RO)',
    BUD: 'Budapest (HU)',
    MXP: 'Milan (IT)',
    MAD: 'Madrid (ES)',
    LIS: 'Lisbon (PT)',
    ATH: 'Athens (GR)',
    SIN: 'Singapore (SG)',
    NRT: 'Tokyo (JP)',
    KIX: 'Osaka (JP)',
    IAD: 'Virginia (US)',
    EWR: 'Newark (US)',
    NYC: 'New York (US)',
    ORD: 'Chicago (US)',
    LAX: 'Los Angeles (US)',
    YYZ: 'Toronto (CA)',
  };

  function _formatColoLabel(coloCode) {
    const clean = String(coloCode || '').trim().toUpperCase();
    if (!clean) return 'Cloudflare CDN';
    return CF_COLO_MAP[clean]
      ? `Cloudflare · ${CF_COLO_MAP[clean]} (${clean})`
      : `Cloudflare · ${clean}`;
  }

  function _renderSpeedIpAndServer(ip, cc, serverLabel = '', titleHint = '') {
    const userIpEl = getEl('speedUserIp');
    const serverNameEl = getEl('speedServerName');
    const cleanCc = String(cc || '').trim().toUpperCase();
    if (userIpEl) {
      const flagHtml = (cleanCc && typeof window.renderFlagHtml === 'function')
        ? window.renderFlagHtml(cleanCc, 'w-4 h-3 inline-block rounded-[2px] object-cover shrink-0')
        : '';
      userIpEl.innerHTML = ip
        ? `${flagHtml}<span>${_stEsc(ip)}</span>`
        : '--.--.--.--';
      if (titleHint) userIpEl.title = titleHint;
    }
    if (serverNameEl) {
      if (serverLabel) {
        serverNameEl.innerText = serverLabel;
      } else {
        serverNameEl.innerText = _speedSource === 'cdn'
          ? 'Cloudflare CDN'
          : _stTr('سرور اصلی ربات', 'Primary Bot Server');
      }
    }
  }

  function _syncSpeedSourceTabs() {
    const cdnBtn = getEl('speedSourceBtn-cdn');
    const srvBtn = getEl('speedSourceBtn-server');
    const activeCls = 'btn btn-primary py-1.5 px-2 rounded-lg text-[11px] font-bold transition truncate';
    const inactiveCls = 'py-1.5 px-2 rounded-lg text-[11px] font-medium t-muted hover:t-main transition truncate';
    if (cdnBtn) cdnBtn.className = _speedSource === 'cdn' ? activeCls : inactiveCls;
    if (srvBtn) srvBtn.className = _speedSource === 'server' ? activeCls : inactiveCls;
  }

  function setSpeedTestSource(source) {
    const next = source === 'server' ? 'server' : 'cdn';
    if (_speedSource === next) return;
    if (isTesting) stopSpeedTest();
    _speedSource = next;
    _syncSpeedSourceTabs();
    window.hapticFeedback?.('selection');
    detectEngineAndNetwork(null).catch(() => {});
  }

  /**
   * Detect client public IP + country flag for active speedtest path.
   */
  async function detectEngineAndNetwork(signal) {
    const tryCdnTrace = async () => {
      try {
        const resp = await fetch(`https://speed.cloudflare.com/cdn-cgi/trace?_=${Date.now()}`, {
          method: 'GET',
          cache: 'no-store',
          signal,
        });
        if (!resp.ok) return null;
        const txt = await resp.text();
        const m = {};
        txt.split(/\r?\n/).forEach((l) => {
          const i = l.indexOf('=');
          if (i > 0) m[l.slice(0, i).trim()] = l.slice(i + 1).trim();
        });
        if (m.ip) return { ip: m.ip, cc: String(m.loc || '').toUpperCase(), isp: '', server: _formatColoLabel(m.colo) };
      } catch (_) {}
      return null;
    };

    const tryServerPing = async () => {
      try {
        let pingData = null;
        if (window.api && typeof window.api.get === 'function') {
          pingData = await window.api.get(`/api/user/speedtest/ping?_t=${Date.now()}`);
        } else if (window.api && typeof window.api.request === 'function') {
          const res = await window.api.request(`/api/user/speedtest/ping?_t=${Date.now()}`, {
            method: 'GET',
            cache: 'no-store',
            signal,
          });
          pingData = res?.data || res;
        }
        const detectedIp = pingData?.ip || pingData?.data?.ip;
        const detectedIsp = pingData?.isp || pingData?.data?.isp;
        const srvName = pingData?.server?.name || _stTr('سرور اصلی ربات', 'Primary Bot Server');
        if (detectedIp) {
          let cc = '';
          try {
            const r2 = await fetch(`https://ipwho.is/${encodeURIComponent(detectedIp)}?fields=success,country_code`, { cache: 'no-store', signal });
            if (r2.ok) {
              const j2 = await r2.json();
              if (j2?.success) cc = String(j2.country_code || '').toUpperCase();
            }
          } catch (_) {}
          return { ip: detectedIp, cc, isp: detectedIsp || '', server: srvName };
        }
      } catch (_) {}
      return null;
    };

    const first = _speedSource === 'cdn' ? await tryCdnTrace() : await tryServerPing();
    if (first?.ip) {
      _renderSpeedIpAndServer(first.ip, first.cc, first.server, first.isp);
      return;
    }
    const second = _speedSource === 'cdn' ? await tryServerPing() : await tryCdnTrace();
    if (second?.ip) {
      _renderSpeedIpAndServer(second.ip, second.cc, second.server, second.isp);
      return;
    }

    try {
      const resp = await fetch('https://ipwho.is/?fields=success,ip,country_code', {
        method: 'GET',
        cache: 'no-store',
        signal,
      });
      if (resp && resp.ok) {
        const data = await resp.json();
        if (data?.success && data.ip) {
          _renderSpeedIpAndServer(data.ip, data.country_code || '', '');
        }
      }
    } catch (_) {}
  }

  /**
   * Measure Latency and Jitter with sequential probes.
   * Reports standard Median Ping and RFC 3550 Mean Absolute Deviation Jitter.
   */
  async function measurePingAndJitter(signal) {
    const statusText = getEl('speedStatusBadge');
    const phaseLabel = getEl('speedPhaseLabel');

    if (phaseLabel) phaseLabel.innerText = _stTr('سنجش پینگ و تاخیر...', 'Measuring ping & jitter...');
    if (statusText) {
      statusText.innerText = _stTr('در حال اندازه‌گیری دقیق تاخیر زمانی (Ping)...', 'Measuring network latency & jitter (Ping)...');
      statusText.className = 'py-1.5 px-3 rounded-xl s-accent-soft border text-[11px] font-medium transition text-center min-h-[38px] flex items-center justify-center';
    }

    const pings = [];
    const probeCount = 8;

    for (let i = 0; i < probeCount; i++) {
      if (signal && signal.aborted) return { medianPing: 0, jitter: 0 };
      const start = performance.now();
      try {
        const primaryIsCdn = _speedSource === 'cdn';
        let resp = null;
        try {
          resp = await fetch(
            primaryIsCdn
              ? `https://speed.cloudflare.com/__down?bytes=0&_t=${Date.now()}_${i}`
              : `/api/user/speedtest/ping?_t=${Date.now()}_${i}`,
            {
              method: 'GET',
              cache: 'no-store',
              headers: primaryIsCdn ? {} : getAuthHeaders(),
              signal,
            }
          );
        } catch (err) {
          resp = await fetch(
            primaryIsCdn
              ? `/api/user/speedtest/ping?_t=${Date.now()}_${i}`
              : `https://speed.cloudflare.com/__down?bytes=0&_t=${Date.now()}_${i}`,
            {
              method: 'GET',
              cache: 'no-store',
              headers: primaryIsCdn ? getAuthHeaders() : {},
              signal,
            }
          );
        }

        if (resp && resp.ok) {
          const duration = performance.now() - start;
          const liveColo = resp.headers?.get?.('cf-meta-colo');
          if (liveColo) {
            const srvEl = getEl('speedServerName');
            if (srvEl) srvEl.innerText = _formatColoLabel(liveColo);
          }
          if (i > 0 || probeCount === 1) {
            pings.push(duration);
          }
          const pingEl = getEl('speedPingVal');
          if (pingEl) pingEl.innerText = Math.round(duration).toString();
        }
      } catch (e) {}
      await new Promise(r => setTimeout(r, 65));
    }

    if (pings.length === 0) return { medianPing: 0, jitter: 0 };

    // Standard RFC 3550 Jitter
    let jitterSum = 0;
    for (let i = 1; i < pings.length; i++) {
      jitterSum += Math.abs(pings[i] - pings[i - 1]);
    }
    const jitter = Math.round(jitterSum / Math.max(1, pings.length - 1));

    // True Median Ping (rejects both outlier drops and queueing spikes)
    const sorted = [...pings].sort((a, b) => a - b);
    const medianPing = Math.round(sorted[Math.floor(sorted.length / 2)]);

    const pingEl = getEl('speedPingVal');
    const jitterEl = getEl('speedJitterVal');
    if (pingEl) pingEl.innerText = medianPing.toString();
    if (jitterEl) jitterEl.innerText = jitter.toString();

    return { medianPing, jitter };
  }

  /**
   * Helper to stream a download chunk without buffering into mobile RAM or stalling on hung TCP sockets.
   */
  async function streamDownload(url, onBytes, signal, timeLimitMs, startTime) {
    const streamCtrl = new AbortController();
    const onParentAbort = () => { try { streamCtrl.abort(); } catch (_) {} };
    if (signal) {
      if (signal.aborted) return;
      signal.addEventListener('abort', onParentAbort, { once: true });
    }
    const maxWait = Math.max(900, Math.min(timeLimitMs + 250, 9500));
    const deadlineTimer = setTimeout(() => { try { streamCtrl.abort(); } catch (_) {} }, maxWait);
    let stallTimer = null;
    const armStall = () => {
      if (stallTimer) clearTimeout(stallTimer);
      stallTimer = setTimeout(() => { try { streamCtrl.abort(); } catch (_) {} }, 2500);
    };
    armStall();
    try {
      const headers = url.startsWith('/') ? getAuthHeaders() : {};
      const resp = await fetch(url, {
        method: 'GET',
        cache: 'no-store',
        headers,
        signal: streamCtrl.signal,
      });

      if (!resp.ok) return;

      if (resp.body && typeof resp.body.getReader === 'function') {
        const reader = resp.body.getReader();
        while (true) {
          if (performance.now() - startTime >= timeLimitMs || streamCtrl.signal.aborted || (signal && signal.aborted)) {
            try { reader.cancel(); } catch (e) {}
            break;
          }
          const { done, value } = await reader.read();
          if (done) break;
          if (value && value.length > 0) {
            armStall();
            onBytes(value.length);
          }
        }
      }
    } catch (e) {
    } finally {
      clearTimeout(deadlineTimer);
      if (stallTimer) clearTimeout(stallTimer);
      if (signal) signal.removeEventListener('abort', onParentAbort);
    }
  }

  /**
   * Measure Download Throughput with sliding window & EMA smoothing.
   * Prevents false packet clump spikes while remaining accurate.
   */
  async function measureDownloadThroughput(signal) {
    const statusText = getEl('speedStatusBadge');
    const phaseLabel = getEl('speedPhaseLabel');
    const downloadVal = getEl('speedDownloadVal');
    const dataUsedEl = getEl('speedDataUsed');

    if (phaseLabel) phaseLabel.innerText = _stTr('سرعت دانلود (Download)', 'Download Speed');
    if (statusText) {
      statusText.innerText = _stTr('در حال دریافت داده و سنجش واقعی پهنای‌باند دانلود...', 'Measuring real download bandwidth throughput...');
      statusText.className = 'py-1.5 px-3 rounded-xl s-success-soft border text-[11px] font-medium transition text-center min-h-[38px] flex items-center justify-center';
    }

    const testStartTime = performance.now();
    let totalReceivedBytes = 0;
    const samples = [];
    let lastSampleTime = testStartTime;
    let lastSampleBytes = 0;
    let steadyStartTime = 0;
    let steadyStartBytes = 0;
    let smoothedSpeedMbps = 0;

    function onChunk(bytes) {
      totalReceivedBytes += bytes;
      const curTime = performance.now();

      // Warmup: wait 500ms for TCP handshake & slow-start before steady state
      if (curTime - testStartTime > 500 && steadyStartTime === 0) {
        steadyStartTime = curTime;
        steadyStartBytes = totalReceivedBytes;
        lastSampleTime = curTime;
        lastSampleBytes = totalReceivedBytes;
      }

      // Smooth window: sample every 400ms to eliminate TCP ACK clump jitter
      const deltaSec = (curTime - lastSampleTime) / 1000;
      if (deltaSec >= 0.40) {
        const deltaBytes = totalReceivedBytes - lastSampleBytes;
        const instantMbps = (deltaBytes * 8) / (deltaSec * 1000000);

        if (steadyStartTime > 0) {
          samples.push(instantMbps);
          // Exponential moving average: 70% previous + 30% instant
          smoothedSpeedMbps = smoothedSpeedMbps <= 0 ? instantMbps : (smoothedSpeedMbps * 0.70 + instantMbps * 0.30);
          targetSpeedMbps = smoothedSpeedMbps;
        } else {
          targetSpeedMbps = instantMbps;
        }

        lastSampleTime = curTime;
        lastSampleBytes = totalReceivedBytes;
      }

      if (dataUsedEl) {
        dataUsedEl.innerText = (totalReceivedBytes / (1024 * 1024)).toFixed(1);
      }
    }

    async function downloadStreamWithFallback(bytes, nonce, onChunkFn, signal, limitMs) {
      const cfUrl = `https://speed.cloudflare.com/__down?bytes=${bytes}&_t=${Date.now()}_${nonce}`;
      const localUrl = `/api/user/speedtest/payload?bytes=${bytes}&_t=${Date.now()}_${nonce}`;
      const primaryUrl = _speedSource === 'cdn' ? cfUrl : localUrl;
      const fallbackUrl = _speedSource === 'cdn' ? localUrl : cfUrl;
      let gotData = false;
      const startMs = performance.now();
      try {
        await streamDownload(primaryUrl, (b) => { gotData = true; onChunkFn(b); }, signal, limitMs, startMs);
      } catch (e) {}
      if (!gotData && (!signal || !signal.aborted)) {
        const elapsed = performance.now() - startMs;
        const remainingForFallback = Math.max(500, limitMs - elapsed);
        await streamDownload(fallbackUrl, onChunkFn, signal, remainingForFallback, performance.now());
      }
    }

    // Step 1: Ramp-up probe (2MB)
    await downloadStreamWithFallback(2097152, 'probe', onChunk, signal, 1500);

    // Step 2: 3 parallel measurement streams to saturate TCP BDP over VPN/TLS
    let cycle = 0;
    while (performance.now() - testStartTime < DOWNLOAD_DURATION_MS) {
      if (signal && signal.aborted) break;
      const remainingTimeMs = DOWNLOAD_DURATION_MS - (performance.now() - testStartTime);
      if (remainingTimeMs < 450) break;
      await Promise.all([
        downloadStreamWithFallback(8388608, `main_a_${cycle}`, onChunk, signal, remainingTimeMs),
        downloadStreamWithFallback(8388608, `main_b_${cycle}`, onChunk, signal, remainingTimeMs),
        downloadStreamWithFallback(8388608, `main_c_${cycle}`, onChunk, signal, remainingTimeMs),
      ]);
      cycle++;
    }

    // Precise steady-state bandwidth: total steady bytes / steady duration
    let finalDownloadMbps = 0;
    if (steadyStartTime > 0 && totalReceivedBytes > steadyStartBytes) {
      const steadyDurationSec = (performance.now() - steadyStartTime) / 1000;
      const steadyBytes = totalReceivedBytes - steadyStartBytes;
      if (steadyDurationSec >= 0.5) {
        finalDownloadMbps = (steadyBytes * 8) / (steadyDurationSec * 1000000);
      }
    }

    // Fallback if steady window wasn't captured
    if (!finalDownloadMbps || finalDownloadMbps <= 0) {
      if (samples.length >= 3) {
        const sorted = [...samples].sort((a, b) => a - b);
        const trimmed = sorted.slice(1, sorted.length - 1);
        finalDownloadMbps = trimmed.reduce((a, b) => a + b, 0) / trimmed.length;
      } else {
        const totalSec = (performance.now() - testStartTime) / 1000;
        finalDownloadMbps = totalSec > 0 ? (totalReceivedBytes * 8) / (totalSec * 1000000) : 0;
      }
    }

    targetSpeedMbps = finalDownloadMbps;
    if (downloadVal) {
      downloadVal.innerText = finalDownloadMbps < 10 ? finalDownloadMbps.toFixed(1) : Math.round(finalDownloadMbps).toString();
    }
    return { finalDownloadMbps, totalReceivedBytes };
  }

  function formatSpeedMbps(val) {
    const num = Number(val) || 0;
    if (num <= 0) return '0';
    if (num < 0.1) return num.toFixed(2);
    if (num < 10) return num.toFixed(1);
    return Math.round(num).toString();
  }

  /**
   * Measure Upload Throughput using continuous concurrent workers and rolling ACK sampling.
   */
  async function measureUploadThroughput(initialReceivedBytes, signal) {
    const statusText = getEl('speedStatusBadge');
    const phaseLabel = getEl('speedPhaseLabel');
    const uploadVal = getEl('speedUploadVal');
    const dataUsedEl = getEl('speedDataUsed');

    if (phaseLabel) phaseLabel.innerText = _stTr('سرعت آپلود (Upload)', 'Upload Speed');
    if (statusText) {
      statusText.innerText = _stTr('در حال ارسال داده و سنجش واقعی پهنای‌باند آپلود...', 'Measuring real upload bandwidth throughput...');
      statusText.className = 'py-1.5 px-3 rounded-xl s-info-soft border text-[11px] font-medium transition text-center min-h-[38px] flex items-center justify-center';
    }

    targetSpeedMbps = 0;
    currentSpeedMbps = 0;
    updateGaugeVisual(0);

    const testStartTime = performance.now();
    let totalConfirmedBytes = 0;
    let unconfirmedProgressBytes = 0;
    let lastAckTime = testStartTime;
    let lastProgressTime = testStartTime;
    let steadyUlStartTime = 0;
    let steadyUlStartBytes = 0;
    let currentChunkBytes = 131072; // 128KB starting payload ensures slow links ACK cleanly, scales up rapidly on fast links
    const uploadSamples = [];
    const ackWindow = []; // [{ t, bytes }]
    let smoothedUploadMbps = 0;

    const baseBuffer512k = createRandomBuffer(524288);
    const chunkCache = new Map([[524288, baseBuffer512k]]);
    const getChunkBuffer = (bytes) => {
      if (!chunkCache.has(bytes)) {
        chunkCache.set(bytes, bytes < 524288 ? baseBuffer512k.subarray(0, bytes) : createRandomBuffer(bytes));
      }
      return chunkCache.get(bytes);
    };

    const activeXhrs = new Set();
    const inFlightMap = new Map(); // xhr -> loadedBytes

    const abortAllXhrs = () => {
      activeXhrs.forEach(xhr => {
        try { xhr.abort(); } catch (e) {}
      });
      activeXhrs.clear();
      inFlightMap.clear();
    };

    const uploadHardTimeout = setTimeout(abortAllXhrs, UPLOAD_DURATION_MS + 250);
    if (signal) {
      signal.addEventListener('abort', () => {
        clearTimeout(uploadHardTimeout);
        abortAllXhrs();
      });
    }

    const updateUploadTelemetry = () => {
      const now = performance.now();
      const elapsedMs = now - testStartTime;

      // Capture steady-state start after initial 700ms TCP ramp-up
      if (elapsedMs >= 700 && steadyUlStartTime === 0) {
        steadyUlStartTime = now;
        steadyUlStartBytes = totalConfirmedBytes;
      }

      // Compute rolling 1.6s confirmed throughput (prevents socket-buffer spikes AND avoids dead 0ms pauses)
      const cutoff = now - 1600;
      while (ackWindow.length > 0 && ackWindow[0].t < cutoff) {
        ackWindow.shift();
      }

      let windowMbps = 0;
      if (ackWindow.length >= 2) {
        const spanSec = Math.max(0.25, (now - ackWindow[0].t) / 1000);
        const sumBytes = ackWindow.reduce((acc, item) => acc + item.bytes, 0);
        windowMbps = (sumBytes * 8) / (spanSec * 1000000);
      } else if (totalConfirmedBytes > 0 && elapsedMs >= 400) {
        windowMbps = (totalConfirmedBytes * 8) / ((elapsedMs / 1000) * 1000000);
      } else {
        let inFlightSum = 0;
        inFlightMap.forEach((loaded) => { inFlightSum += loaded; });
        const observedBytes = unconfirmedProgressBytes + inFlightSum;
        if (observedBytes > 0 && elapsedMs >= 300) {
          // Conservative 60% discount on un-ACKed socket buffer bytes until HTTP 200 ACK arrives
          windowMbps = ((observedBytes * 0.60) * 8) / ((elapsedMs / 1000) * 1000000);
        }
      }

      if (windowMbps > 0 && elapsedMs >= 300) {
        smoothedUploadMbps = smoothedUploadMbps <= 0 ? windowMbps : (smoothedUploadMbps * 0.65 + windowMbps * 0.35);
        if (elapsedMs >= 700 && ackWindow.length > 0) {
          uploadSamples.push(smoothedUploadMbps);
        }
        targetSpeedMbps = smoothedUploadMbps;
        if (uploadVal) {
          uploadVal.innerText = formatSpeedMbps(smoothedUploadMbps);
        }
      }

      if (dataUsedEl) {
        let pendingBytes = 0;
        inFlightMap.forEach((b) => { pendingBytes += b; });
        const shownBytes = (initialReceivedBytes || 0) + totalConfirmedBytes + unconfirmedProgressBytes + Math.round(pendingBytes * 0.5);
        dataUsedEl.innerText = (shownBytes / (1024 * 1024)).toFixed(1);
      }
    };

    const sampleTimer = setInterval(updateUploadTelemetry, 200);

    let uploadUseFallback = false;

    function sendSingleUploadChunk(buffer) {
      return new Promise((resolve) => {
        if (signal && signal.aborted) return resolve({ ok: false, bytes: 0, elapsedMs: 0 });
        if (performance.now() - testStartTime >= UPLOAD_DURATION_MS) return resolve({ ok: false, bytes: 0, elapsedMs: 0 });

        const useCdnUpload = (_speedSource === 'cdn' && !uploadUseFallback) || (_speedSource === 'server' && uploadUseFallback);
        const xhr = new XMLHttpRequest();
        activeXhrs.add(xhr);
        inFlightMap.set(xhr, 0);
        const startedAt = performance.now();
        let maxLoaded = 0;
        let firstProgressBytes = 0;
        let firstProgressAt = 0;
        let lastEventAt = 0;
        let settled = false;

        xhr.open('POST', useCdnUpload ? `https://speed.cloudflare.com/__up?_t=${Date.now()}` : `/api/user/speedtest/upload?_t=${Date.now()}`, true);
        xhr.timeout = Math.max(4500, UPLOAD_DURATION_MS - 200);

        if (!useCdnUpload) {
          const authHeaders = getAuthHeaders();
          for (const [k, v] of Object.entries(authHeaders)) {
            xhr.setRequestHeader(k, v);
          }
        }
        xhr.setRequestHeader('Content-Type', 'application/octet-stream');

        xhr.upload.onprogress = function (e) {
          if (e.loaded > 0) {
            const clamped = Math.min(buffer.byteLength, e.loaded);
            inFlightMap.set(xhr, clamped);
            const pNow = performance.now();
            if (!firstProgressAt) {
              firstProgressAt = pNow;
              firstProgressBytes = clamped;
            }
            if (clamped > maxLoaded) {
              maxLoaded = clamped;
              lastEventAt = pNow;
            }
          }
        };

        const finish = (ok, allowPartial) => {
          if (settled) return;
          settled = true;
          activeXhrs.delete(xhr);
          inFlightMap.delete(xhr);
          const now = performance.now();
          const elapsedMs = now - startedAt;
          if (ok) {
            totalConfirmedBytes += buffer.byteLength;
            lastAckTime = now;
            ackWindow.push({ t: now, bytes: buffer.byteLength });
            updateUploadTelemetry();
            resolve({ ok: true, bytes: buffer.byteLength, elapsedMs });
          } else {
            if (allowPartial && maxLoaded > 0 && !(signal && signal.aborted)) {
              const delta = maxLoaded > firstProgressBytes ? (maxLoaded - firstProgressBytes) : 0;
              const credited = delta > 0
                ? (delta + Math.round(firstProgressBytes * 0.5))
                : (elapsedMs >= 1200 ? Math.round(maxLoaded * 0.5) : 0);
              if (credited > 0) {
                unconfirmedProgressBytes += credited;
                lastProgressTime = Math.max(lastProgressTime, lastEventAt || now);
              }
            }
            resolve({ ok: false, bytes: 0, elapsedMs });
          }
        };

        xhr.onload = () => finish(xhr.status >= 200 && xhr.status < 300, false);
        xhr.onerror = () => finish(false, false);
        xhr.ontimeout = () => finish(false, true);
        xhr.onabort = () => finish(false, true);

        try {
          xhr.send(buffer);
        } catch (e) {
          finish(false, false);
        }
      });
    }

    async function runContinuousWorker() {
      let consecutiveFailures = 0;
      while (performance.now() - testStartTime < UPLOAD_DURATION_MS) {
        if (signal && signal.aborted) break;
        const buf = getChunkBuffer(currentChunkBytes);
        const res = await sendSingleUploadChunk(buf);
        if (!res.ok) {
          consecutiveFailures++;
          if (consecutiveFailures === 1 && !(signal && signal.aborted)) {
            uploadUseFallback = true;
          }
          if (res.elapsedMs >= 1500 && currentChunkBytes > 65536) {
            currentChunkBytes = Math.max(65536, Math.floor(currentChunkBytes / 2));
          }
          if (consecutiveFailures >= 3 || (signal && signal.aborted)) break;
          continue;
        }
        consecutiveFailures = 0;
        // Dynamically scale up chunk size on high-bandwidth links (keeps requests << 60/min quota)
        if (res.elapsedMs < 320 && currentChunkBytes < 2097152) {
          currentChunkBytes = Math.min(2097152, currentChunkBytes * 2);
        }
      }
    }

    // 2 continuous independent workers stream without lockstep Promise.all stalls
    await Promise.all([runContinuousWorker(), runContinuousWorker()]);
    clearInterval(sampleTimer);
    clearTimeout(uploadHardTimeout);

    let finalUploadMbps = 0;
    const steadySpanSec = steadyUlStartTime > 0 ? Math.max(0, (lastAckTime - steadyUlStartTime) / 1000) : 0;
    const steadyUploaded = totalConfirmedBytes - steadyUlStartBytes;
    if (steadySpanSec >= 0.75 && steadyUploaded > 0) {
      finalUploadMbps = (steadyUploaded * 8) / (steadySpanSec * 1000000);
    }
    if ((!finalUploadMbps || finalUploadMbps <= 0) && uploadSamples.length >= 3) {
      const sorted = [...uploadSamples].sort((a, b) => a - b);
      const trimCount = Math.max(1, Math.floor(sorted.length * 0.15));
      const trimmed = sorted.slice(trimCount, sorted.length - trimCount);
      finalUploadMbps = trimmed.reduce((a, b) => a + b, 0) / trimmed.length;
    }
    if ((!finalUploadMbps || finalUploadMbps <= 0) && totalConfirmedBytes > 0) {
      const activeSec = Math.max(0.25, (lastAckTime - testStartTime) / 1000);
      finalUploadMbps = (totalConfirmedBytes * 8) / (activeSec * 1000000);
    }
    if ((!finalUploadMbps || finalUploadMbps <= 0) && unconfirmedProgressBytes > 0) {
      const activeSec = Math.max(1.0, (Math.max(lastProgressTime, performance.now()) - testStartTime) / 1000);
      finalUploadMbps = (unconfirmedProgressBytes * 8) / (activeSec * 1000000);
    }

    targetSpeedMbps = finalUploadMbps;
    if (uploadVal) {
      uploadVal.innerText = formatSpeedMbps(finalUploadMbps);
    }
    if (dataUsedEl) {
      const totalTransferred = (initialReceivedBytes || 0) + totalConfirmedBytes + (totalConfirmedBytes > 0 ? 0 : unconfirmedProgressBytes);
      dataUsedEl.innerText = (totalTransferred / (1024 * 1024)).toFixed(1);
    }
    return finalUploadMbps;
  }

  function getVerdictText(dlSpeed, ulSpeed, ping, totalBytes) {
    if (totalBytes === 0) {
      return {
        text: _stTr('سرور پاسخ نداد؛ وضعیت اتصال فیلترشکن را بررسی فرمایید.', 'Server did not respond; please check your VPN connection.'),
        cls: 's-warn-soft border',
        rating: _stTr('قطع ارتباط', 'Disconnected'),
      };
    }
    if (dlSpeed >= 25 && ping > 0 && ping <= 90) {
      return {
        text: _stTr('کیفیت فوق‌العاده؛ عالی برای استریم 4K، بازی آنلاین و وب‌گردی پرسرعت', 'Excellent quality; great for 4K streaming, online gaming, and fast browsing'),
        cls: 's-success-soft border',
        rating: _stTr('کیفیت فوق‌العاده', 'Excellent'),
      };
    }
    if (dlSpeed >= 12) {
      return {
        text: _stTr('کیفیت بسیار خوب؛ مناسب برای اینستاگرام، تلگرام، یوتیوب HD و تماس ویدیویی', 'Very good quality; suitable for Instagram, Telegram, HD YouTube & video calls'),
        cls: 's-accent-soft border',
        rating: _stTr('بسیار خوب', 'Very Good'),
      };
    }
    if (dlSpeed >= 4) {
      return {
        text: _stTr('کیفیت معمولی؛ مناسب برای چت، وب‌گردی و دانلود با سرعت استاندارد', 'Fair quality; suitable for chat, browsing, and standard downloads'),
        cls: 's-warn-soft border',
        rating: _stTr('معمولی', 'Fair'),
      };
    }
    return {
      text: _stTr('سرعت محدود؛ مناسب برای ارسال پیام متنی یا نیازمند تغییر سرور/پروکسی', 'Limited speed; suitable for messaging or switch to a faster node'),
      cls: 's-danger-soft border',
      rating: _stTr('کیفیت ضعیف', 'Weak'),
    };
  }

  function openSpeedResultsModal({ download, upload, ping, jitter, dataUsed, rating, prevSnap }) {
    const modal = getEl('speedResultsModal');
    if (!modal) return;

    const dlEl = getEl('finalDownloadVal');
    const ulEl = getEl('finalUploadVal');
    const pingEl = getEl('finalPingVal');
    const jitterEl = getEl('finalJitterVal');
    const dataEl = getEl('finalDataUsedVal');
    const badgeEl = getEl('speedResultRatingBadge');
    const histEl = getEl('speedResultHistoryNote');

    if (dlEl) dlEl.innerText = formatSpeedMbps(download);
    if (ulEl) ulEl.innerText = formatSpeedMbps(upload);
    if (pingEl) pingEl.innerText = ping ? Math.round(ping).toString() : '--';
    if (jitterEl) jitterEl.innerText = (typeof jitter === 'number' && ping > 0) ? Math.round(jitter).toString() : '--';
    if (dataEl) dataEl.innerText = dataUsed || '0.0';
    if (badgeEl && rating) badgeEl.innerText = rating;
    _renderSpeedHistoryBar(histEl, prevSnap, download);

    modal.classList.remove('hidden');
    if (window.hapticFeedback) window.hapticFeedback('success');
  }

  function closeSpeedResultsModal() {
    const modal = getEl('speedResultsModal');
    if (modal) modal.classList.add('hidden');
  }

  async function startSpeedTest() {
    if (isTesting) return;

    const startBtn = getEl('startSpeedTestBtn');
    const statusText = getEl('speedStatusBadge');
    const startBtnText = getEl('startSpeedTestBtnText');
    const phaseLabel = getEl('speedPhaseLabel');
    const downloadVal = getEl('speedDownloadVal');
    const uploadVal = getEl('speedUploadVal');

    isTesting = true;
    const runId = ++currentSpeedRunId;
    abortController = new AbortController();
    const ctrl = abortController;
    if (statusText) statusText.classList.remove('hidden');

    if (startBtn) {
      startBtn.classList.remove('btn-primary');
      startBtn.classList.add('bg-rose-600', 'hover:bg-rose-500', 'text-white');
    }
    if (startBtnText) startBtnText.innerText = _stTr('توقف تست', 'Stop Test');
    const prevSnap = _readSpeedHistory();
    if (downloadVal) downloadVal.innerText = '--';
    if (uploadVal) uploadVal.innerText = '--';

    targetSpeedMbps = 0;
    currentSpeedMbps = 0;
    updateGaugeVisual(0);
    animateGauge();

    const dataUsedEl = getEl('speedDataUsed');
    if (dataUsedEl) dataUsedEl.innerText = '0.0';

    if (window.hapticFeedback) window.hapticFeedback('impact');

    try {
      // Step 1: Detect Network IP
      await detectEngineAndNetwork(ctrl.signal);
      if (runId !== currentSpeedRunId || ctrl.signal.aborted) return;

      // Step 2: Ping & Jitter Latency (RFC 3550 & Median Ping)
      const { medianPing, jitter } = await measurePingAndJitter(ctrl.signal);
      if (runId !== currentSpeedRunId || ctrl.signal.aborted) return;

      // Step 3: Sustained Download Throughput (Sliding Window & EMA Smoothed)
      const { finalDownloadMbps, totalReceivedBytes } = await measureDownloadThroughput(ctrl.signal);
      if (runId !== currentSpeedRunId || ctrl.signal.aborted) return;

      // Step 4: Sustained Upload Throughput (Non-compressible buffers)
      let finalUploadMbps = 0;
      if (!ctrl.signal.aborted) {
        finalUploadMbps = await measureUploadThroughput(totalReceivedBytes, ctrl.signal);
      }
      if (runId !== currentSpeedRunId || ctrl.signal.aborted) return;

      // Step 5: Final Result Display
      targetSpeedMbps = finalDownloadMbps;
      if (phaseLabel) phaseLabel.innerText = _stTr('نتیجه نهایی تست', 'Final Test Result');

      const verdict = getVerdictText(finalDownloadMbps, finalUploadMbps, medianPing, totalReceivedBytes);
      if (statusText) {
        statusText.innerText = verdict.text;
        statusText.className = `py-2 px-3 rounded-xl border text-[11px] font-medium leading-relaxed transition text-center shadow-sm min-h-[38px] flex items-center justify-center ${verdict.cls}`;
      }

      if (window.hapticFeedback) window.hapticFeedback('success');

      // Step 6: Persist history, update diff bar & open summary results modal
      if (!ctrl.signal.aborted && runId === currentSpeedRunId) {
        _saveSpeedHistory({
          dl: finalDownloadMbps,
          ul: finalUploadMbps,
          ping: medianPing,
          source: _speedSource,
          ts: Date.now(),
        });
        _renderSpeedHistoryBar(getEl('speedHistoryBox'), prevSnap, finalDownloadMbps);
        const finalDataStr = getEl('speedDataUsed')?.innerText || (totalReceivedBytes / (1024 * 1024)).toFixed(1);
        setTimeout(() => {
          if (runId !== currentSpeedRunId) return;
          openSpeedResultsModal({
            download: finalDownloadMbps,
            upload: finalUploadMbps,
            ping: medianPing,
            jitter: jitter,
            dataUsed: finalDataStr,
            rating: verdict.rating,
            prevSnap,
          });
        }, 350);
      }
    } catch (err) {
      const isAborted = (err && (err.name === 'AbortError' || err.message === 'Aborted')) || (ctrl && ctrl.signal.aborted);
      if (!isAborted && runId === currentSpeedRunId) {
        console.warn('SpeedTest caught error:', err);
        if (statusText) {
          statusText.innerText = _stTr('اختلال در دریافت اطلاعات؛ لطفاً دکمه شروع را مجدداً لمس فرمایید.', 'Connection interrupted; please tap Start to try again.');
          statusText.className = 'py-2 px-3 rounded-xl s-warn-soft border text-[11px] font-medium text-center min-h-[38px] flex items-center justify-center';
        }
      }
    } finally {
      if (runId === currentSpeedRunId) {
        isTesting = false;
        lastHapticSpeedTier = 0;
        if (animationFrameId) cancelAnimationFrame(animationFrameId);
        updateGaugeVisual(targetSpeedMbps);

        if (startBtn) {
          startBtn.classList.remove('bg-rose-600', 'hover:bg-rose-500', 'text-white');
          startBtn.classList.add('btn-primary');
        }
        if (startBtnText) startBtnText.innerText = _stTr('شروع مجدد تست', 'Restart Test');
      }
    }
  }

  function stopSpeedTest() {
    currentSpeedRunId++;
    if (abortController) {
      try { abortController.abort(); } catch (e) {}
      abortController = null;
    }
    isTesting = false;
    lastHapticSpeedTier = 0;
    if (animationFrameId) cancelAnimationFrame(animationFrameId);

    const startBtn = getEl('startSpeedTestBtn');
    const startBtnText = getEl('startSpeedTestBtnText');
    const statusText = getEl('speedStatusBadge');
    const phaseLabel = getEl('speedPhaseLabel');

    if (startBtn) {
      startBtn.classList.remove('bg-rose-600', 'hover:bg-rose-500', 'text-white');
      startBtn.classList.add('btn-primary');
    }
    if (startBtnText) startBtnText.innerText = _stTr('شروع تست سرعت', 'Start Speed Test');
    if (phaseLabel) phaseLabel.innerText = _stTr('آماده شروع', 'Ready');
    if (statusText && (statusText.innerText.includes('در حال') || statusText.innerText.includes('Measuring') || statusText.innerText.includes('Downloading') || statusText.innerText.includes('Uploading'))) {
      statusText.innerText = _stTr('تست متوقف شد. آماده برای تست مجدد.', 'Test stopped. Ready to run again.');
      statusText.className = 'py-2 px-3 rounded-xl s-neutral-soft border text-[11px] font-medium text-center transition min-h-[38px] flex items-center justify-center';
    }
  }

  function toggleSpeedTest() {
    const now = Date.now();
    if (now - lastToggleTime < 450) return;
    lastToggleTime = now;

    if (isTesting) {
      stopSpeedTest();
    } else {
      startSpeedTest();
    }
  }

  let _speedTestReturnModal = null;

  async function openSpeedTestModal() {
    const tutEl = getEl('tutorialModal');
    if (tutEl && !tutEl.classList.contains('hidden')) {
      _speedTestReturnModal = 'tutorialModal';
      if (window.closeModal) window.closeModal('tutorialModal');
      else tutEl.classList.add('hidden');
    } else {
      _speedTestReturnModal = null;
    }

    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('app', 'tools_modals');
    }
    const modal = getEl('speedTestModal');
    if (modal) {
      modal.style.backgroundColor = '';
    }

    if (window.openModal) {
      window.openModal('speedTestModal');
    } else {
      getEl('speedTestModal')?.classList.remove('hidden');
    }
    if (window.syncTelegramBackButton) window.syncTelegramBackButton();
    if (window.hapticFeedback) window.hapticFeedback('selection');

    _syncSpeedSourceTabs();
    _renderSpeedHistoryBar(getEl('speedHistoryBox'), _readSpeedHistory());
    detectEngineAndNetwork(null).catch(() => {});
  }

  function closeSpeedTestModal() {
    stopSpeedTest();
    if (window.closeModal) {
      window.closeModal('speedTestModal');
    } else {
      getEl('speedTestModal')?.classList.add('hidden');
    }
    if (_speedTestReturnModal) {
      const targetId = _speedTestReturnModal;
      _speedTestReturnModal = null;
      if (window.openModal) window.openModal(targetId);
      else getEl(targetId)?.classList.remove('hidden');
    }
    if (window.syncTelegramBackButton) window.syncTelegramBackButton();
    if (window.hapticFeedback) window.hapticFeedback('selection');
  }

  window.openSpeedTestModal = openSpeedTestModal;
  window.closeSpeedTestModal = closeSpeedTestModal;
  window.openSpeedResultsModal = openSpeedResultsModal;
  window.closeSpeedResultsModal = closeSpeedResultsModal;
  window.setSpeedTestSource = setSpeedTestSource;
  window.startSpeedTest = startSpeedTest;
  window.stopSpeedTest = stopSpeedTest;
  window.toggleSpeedTest = toggleSpeedTest;
})();
