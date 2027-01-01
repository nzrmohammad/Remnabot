/**
 * RemnaAdmin Pro - Settings, Support & Campaigns Module (admin_settings.js)
 * Global configs, maintenance toggle, database backup, broadcast messages, support tickets and app versions.
 */
(function (window) {
  'use strict';

  const $ = id => document.getElementById(id);
  const api = window.api;
  const tg = window.Telegram?.WebApp;
  const esc = s => (
    typeof window.escapeHtml === 'function'
      ? window.escapeHtml(s)
      : String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
  );
  const _safeFormatNumber = window.formatNumber || (n => String(n));
  void _safeFormatNumber;
  window.adminActions = window.adminActions || {};

  let currentBroadcastTarget = 'all';
  let _pendingDeleteGiveawayId = null;
  let _cachedGiveawaysById = new Map();

  const DEFAULT_BIRTHDAY_TEMPLATE = `🎂 <b>زادروزتان فرخنده و همایون باد!</b> 🎉\n\nکاربر گرامی {first_name}، فرا رسیدن سالروز تولدتان را صمیمانه تبریک عرض می‌کنیم! 🌸\n\nبه مناسبت روز زادروز شما، پکیج هدیه اختصاصی VIP تقدیم حضورتان می‌گردد:\n{traffic_msg}\n🎟 <b>کد تخفیف اختصاصی \u200e{discount_pct}% برای سفارش یا تمدید بعدی:</b>\n<code>{coupon_code}</code>\n⏱ (مهلت استفاده: 7 روز در مینی‌اپ و ربات)\n\nبا آرزوی بهترین‌ها و لحظاتی سرشار از سلامتی و شادی برای شما! 💫`;

  const BLUBANK_COLOR_OPTIONS = [
    { id: 'blue', name: 'آبی کلاسیک', icon: '🔵', desc: 'Blue' },
    { id: 'green', name: 'سبز چمنی', icon: '🟢', desc: 'Green' },
    { id: 'red', name: 'قرمز گیلاسی', icon: '🔴', desc: 'Red' },
    { id: 'yellow', name: 'زرد لیمویی', icon: '🟡', desc: 'Yellow' },
    { id: 'purple', name: 'بنفش شاه‌توتی', icon: '🟣', desc: 'Purple' },
    { id: 'rose', name: 'رز صورتی', icon: '🌸', desc: 'Rose' },
    { id: 'magenta', name: 'سرخابی متالیک', icon: '🌺', desc: 'Magenta / Berry' },
    { id: 'black', name: 'مشکی مات', icon: '⚫️', desc: 'Black Matte' },
  ];

  const OS_APPS_MAP = {
    ios: ['shadowrocket', 'streisand', 'v2box', 'incy', 'happ', 'onexray', 'hiddify', 'karing', 'v2raytun', 'dodo', 'ghostlane', 'anywhere', 'rabbithole', 'stash', 'nimb'],
    android: ['v2rayng', 'pattng', 'happ', 'hiddify', 'karing', 'zedsecure', 'incy', 'v2raytun', 'blackwall', 'flclash', 'dodo', 'rawline', 'ghostlane'],
    windows: ['v2rayn', 'pattn', 'hiddify', 'happ', 'karing', 'zedsecure', 'incy', 'v2raytun', 'blackwall', 'byp', 'flclash', 'dodo', 'tunray', 'ghostlane'],
    macos: ['hiddify', 'karing', 'pattn', 'zedsecure', 'happ', 'incy', 'v2box', 'v2raytun', 'blackwall', 'flclash', 'ghostlane', 'rabbithole'],
    linux: ['hiddify', 'karing', 'pattn', 'zedsecure', 'incy', 'nekoray', 'v2raya', 'blackwall', 'flclash', 'ghostlane', 'flowvy'],
    openwrt: ['gatygo'],
  };

  const CLIENT_APP_META = {
    shadowrocket: { name: 'Shadowrocket' },
    streisand: { name: 'Streisand' },
    v2box: { name: 'V2Box' },
    incy: { name: 'Incy' },
    happ: { name: 'Happ' },
    onexray: { name: 'OneXray' },
    v2rayng: { name: 'v2rayNG' },
    v2rayn: { name: 'v2rayN' },
    hiddify: { name: 'Hiddify' },
    nekoray: { name: 'NekoRay' },
    v2raya: { name: 'v2rayA' },
    byp: { name: 'Byp', icon: '⚡', version: '1.1.0', hasGithub: true, hasPortable: true },
    flclash: { name: 'FlClash', icon: '⚡', version: '0.8.72', hasGithub: true, hasPortable: true },
    karing: { name: 'Karing', icon: '🚗', version: '1.2.26', hasGithub: true, hasPortable: true, hasStoreOnMac: true },
    pattn: { name: 'PattN', icon: '⚡️', version: '7.25.6', hasGithub: true, hasPortable: true },
    pattng: { name: 'PattNG', icon: '⚡️', version: '2.3.15', hasGithub: true },
    zedsecure: { name: 'Zedsecure', icon: '🛡️', version: '3.1.8', hasGithub: true, hasPortable: true },
    v2raytun: { name: 'v2RayTun', icon: '🛡️', version: '2.4.0', hasPortable: true, hasStoreOnMac: true },
    blackwall: { name: 'Blackwall', icon: '🛡️', version: '0.2.5', hasGithub: true, hasPortable: true },
    dodo: { name: 'DoDo APP', icon: '🐦', version: '2.2.0-2107', hasGithub: true },
    tunray: { name: 'TunRay', icon: '🛡️', version: '0.2.6', hasGithub: true, hasPortable: true },
    rawline: { name: 'Rawline', icon: '⚡️', version: '1.1.8', hasGithub: true },
    ghostlane: { name: 'Ghostlane', icon: '👻', version: '1.0.514', hasGithub: true, hasPortable: true, hasStoreOnMac: true },
    gatygo: { name: 'gatygo', icon: '📡', iconImg: '/static/img/apps/gatygo.svg?v=fl2', version: '20261125.1231', hasGithub: true },
    anywhere: { name: 'Anywhere', icon: '⚡', version: '2.7', hasGithub: true },
    rabbithole: { name: 'RabbitHole', icon: '🐇', version: '1.7.2', hasGithub: true, hasStoreOnMac: true },
    stash: { name: 'Stash', icon: '🧰', version: '5.0.0', hasGithub: true },
    nimb: { name: 'Nimb', icon: '🛡️', version: '1.1.1' },
    flowvy: { name: 'Flowvy', icon: '🌊', version: '0.3.6', hasGithub: true },
  };

  function renderAdminExtraAppCards() {
    const extraByOs = {
      ios: ['karing', 'v2raytun', 'dodo', 'ghostlane', 'anywhere', 'rabbithole', 'stash', 'nimb'],
      android: ['pattng', 'karing', 'zedsecure', 'v2raytun', 'blackwall', 'flclash', 'dodo', 'rawline', 'ghostlane'],
      windows: ['pattn', 'karing', 'zedsecure', 'v2raytun', 'blackwall', 'byp', 'flclash', 'dodo', 'tunray', 'ghostlane'],
      macos: ['karing', 'pattn', 'zedsecure', 'v2raytun', 'blackwall', 'flclash', 'ghostlane', 'rabbithole'],
      linux: ['karing', 'pattn', 'zedsecure', 'blackwall', 'flclash', 'ghostlane', 'flowvy'],
      openwrt: ['gatygo'],
    };
    for (const [os, appIds] of Object.entries(extraByOs)) {
      const container = $(`adminExtraAppsContainer_${os}`);
      if (!container || container.dataset.rendered === '1') continue;
      container.innerHTML = appIds.map(appId => {
        const meta = CLIENT_APP_META[appId] || { name: appId, icon: '📱', version: '1.0.0' };
        const hasStoreBox = os === 'ios' || os === 'android' || (os === 'macos' && Boolean(meta.hasStoreOnMac));
        const hasDirectExtraBox = os === 'android' || os === 'openwrt' || (os === 'macos' && Boolean(meta.hasStoreOnMac));
        const downloadLabel = os === 'windows'
          ? 'لینک دانلود نسخه نصبی (Setup):'
          : (os === 'openwrt'
            ? 'لینک پکیج اصلی (gatygo .apk / .ipk):'
            : (os === 'android'
              ? 'لینک Play Store:'
              : (os === 'ios'
                ? 'لینک App Store:'
                : (hasDirectExtraBox || hasStoreBox ? 'لینک دانلود نرم‌افزار:' : 'لینک دانلود مستقیم:'))));
        const downloadPlaceholder = os === 'openwrt'
          ? 'مثلاً لینک فایل gatygo-*-r1.apk از گیت‌هاب'
          : ((!hasStoreBox && os !== 'windows')
            ? 'مثلاً لینک مستقیم یا گیت‌هاب'
            : 'پیش‌فرض خالی (عدم نمایش)');
        const extraLabel = os === 'openwrt' ? 'لینک رابط وب LuCI (luci-app-gatygo):' : 'لینک دانلود مستقیم:';
        const extraPlaceholder = os === 'openwrt'
          ? 'مثلاً لینک فایل luci-app-gatygo-*.apk (اختیاری)'
          : (os === 'android' ? 'مثلاً لینک فایل apk از گیت‌هاب' : 'مثلاً لینک گیت‌هاب یا فایل dmg');
        const extraRow = hasDirectExtraBox ? `
          <div>
            <label class="text-[11px] t-muted block mb-1">${extraLabel}</label>
            <input type="text" id="appDownloadExtra_${os}_${appId}" dir="ltr" placeholder="${extraPlaceholder}" class="input-base input-compact font-sans num-bidi text-purple-700 dark:text-purple-300" />
          </div>` : '';
        const portableRow = (os === 'windows' && meta.hasPortable) ? `
          <div>
            <label class="text-[11px] t-muted block mb-1">لینک دانلود نسخه Portable:</label>
            <input type="text" id="appDownloadPortable_${os}_${appId}" dir="ltr" placeholder="لینک نسخه پرتابل (اختیاری)" class="input-base input-compact font-sans num-bidi text-amber-700 dark:text-amber-300" />
          </div>` : '';
        const ghBtn = meta.hasGithub ? `
          <button type="button" data-act="fetchGithubAppVersion" data-args="${escapeHtml(JSON.stringify([appId, os]))}" class="hit-area-expand text-[11px] t-accent hover:t-main flex items-center justify-center p-1 rounded-lg card-inset border border-card-border active:scale-95 transition" title="استعلام آخرین نسخه از گیت‌هاب" aria-label="استعلام از گیت‌هاب">
            <img src="/static/img/icons/github.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="GitHub" />
          </button>` : '';
        return `
          <div class="admin-app-card p-3 rounded-2xl border border-[var(--card-border)] bg-transparent">
            <button type="button" dir="ltr" data-act="adminActions.toggleAppCard" data-arg="$this" class="w-full flex items-center justify-between text-left p-0 bg-transparent border-0 cursor-pointer">
              <div class="flex items-center gap-2">
                <img src="${escapeHtml(meta.iconImg || `/static/img/apps/${appId}.webp?v=fl4`)}" data-img-fallback="src" data-fallback-src="${escapeHtml(meta.iconImg || `/static/img/apps/${appId}.png?v=fl4`)}" data-fallback-next="inline" class="w-5 h-5 rounded-md object-contain shrink-0" width="20" height="20" alt="${meta.name}" loading="lazy" />
                <span class="text-sm leading-none hidden">${meta.icon || '📱'}</span>
                <b class="t-main text-xs font-bold font-sans">${meta.name}</b>
              </div>
              <div class="flex items-center gap-2">
                <span id="appCardVer_${os}_${appId}" class="font-sans text-[11px] t-accent font-bold px-2 py-0.5 rounded-lg card-inset border border-card-border num-bidi" dir="ltr">—</span>
                <svg class="admin-app-card-chevron w-4 h-4 t-muted transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/></svg>
              </div>
            </button>
            <div class="admin-app-card-body space-y-2 pt-2.5 hidden">
              <div>
                <label class="text-[11px] t-muted block mb-1">${downloadLabel}</label>
                <input type="text" id="appDownload_${os}_${appId}"${hasStoreBox ? ' data-store-only="1"' : ''} dir="ltr" placeholder="${downloadPlaceholder}" class="input-base input-compact font-sans num-bidi text-cyan-700 dark:text-cyan-300" />
              </div>
              ${extraRow}
              ${portableRow}
              <div>
                <div class="flex items-center justify-between mb-1">
                  <label class="text-[11px] t-muted">نسخه نرم‌افزار (Version):</label>
                  ${ghBtn}
                </div>
                <input type="text" id="appVersion_${os}_${appId}" dir="ltr" placeholder="پیش‌فرض: ${meta.version || '1.0.0'}" class="input-base input-compact font-sans num-bidi text-amber-700 dark:text-amber-300" />
              </div>
            </div>
          </div>`;
      }).join('');
      container.dataset.rendered = '1';
    }
  }
  renderAdminExtraAppCards();

  const DEFAULT_TV_DNS_LIST = [
    // 1. Anti-Sanction / Gaming DNS (Iran)
    { name: 'Electro', primary: '78.157.42.101', secondary: '78.157.42.100', doh: 'https://elc.elcdn.ir/dns-query', dot: 'elc.elcdn.ir' },
    { name: 'Shecan', primary: '178.22.122.100', secondary: '185.51.200.2', doh: 'https://free.shecan.ir/dns-query', dot: 'free.shecan.ir' },
    { name: 'Radar Plus', primary: '10.202.10.10', secondary: '10.202.10.11', doh: 'https://dns.radar.game/dns-query', dot: 'dns.radar.game' },
    { name: 'Begzar', primary: '185.55.226.26', secondary: '185.55.225.25', doh: 'https://dns.begzar.ir/dns-query', dot: '' },
    { name: 'Shelter', primary: '87.107.206.15', secondary: '87.107.206.16', doh: '', dot: '' },
    { name: 'XoDNS', primary: '85.208.255.71', secondary: '85.208.255.182', doh: '', dot: '' },
    { name: 'TIC DNS', primary: '217.218.127.127', secondary: '217.218.155.155', doh: '', dot: '' },
    { name: 'ZoneGate', primary: '92.114.24.24', secondary: '87.107.94.94', doh: '', dot: '' },

    // 2. Cloudflare
    { name: 'Cloudflare', primary: '1.1.1.1', secondary: '1.0.0.1', doh: 'https://1.1.1.1/dns-query', dot: 'one.one.one.one' },
    { name: 'Cloudflare Security', primary: '1.1.1.2', secondary: '1.0.0.2', doh: 'https://security.cloudflare-dns.com/dns-query', dot: '' },
    { name: 'Cloudflare (Family)', primary: '1.1.1.3', secondary: '1.0.0.3', doh: 'https://family.cloudflare-dns.com/dns-query', dot: 'family.cloudflare-dns.com' },
    { name: 'Cloudflare (IPv6)', primary: '2606:4700:4700::1111', secondary: '2606:4700:4700::1001', doh: '', dot: '' },
    { name: 'Cloudflare (Family IPv6)', primary: '2606:4700:4700::1113', secondary: '2606:4700:4700::1003', doh: '', dot: '' },

    // 3. Google
    { name: 'Google', primary: '8.8.8.8', secondary: '8.8.4.4', doh: 'https://dns.google/dns-query', dot: 'dns.google' },
    { name: 'Google (IPv6)', primary: '2001:4860:4860::8888', secondary: '2001:4860:4860::8844', doh: '', dot: '' },

    // 4. Quad9
    { name: 'Quad9', primary: '9.9.9.9', secondary: '149.112.112.112', doh: 'https://9.9.9.9/dns-query', dot: 'dns.quad9.net' },
    { name: 'Quad9 (Uncensored)', primary: '9.9.9.10', secondary: '149.112.112.10', doh: 'https://dns10.quad9.net/dns-query', dot: 'dns10.quad9.net' },
    { name: 'Quad9 (IPv6)', primary: '2620:fe::fe', secondary: '2620:fe::9', doh: '', dot: '' },

    // 5. AdGuard
    { name: 'AdGuard', primary: '94.140.14.14', secondary: '94.140.15.15', doh: 'https://dns.adguard-dns.com/dns-query', dot: 'dns.adguard-dns.com' },
    { name: 'AdGuard (Family)', primary: '94.140.14.15', secondary: '94.140.15.16', doh: 'https://family.adguard-dns.com/dns-query', dot: 'family.adguard-dns.com' },
    { name: 'AdGuard (IPv6)', primary: '2a10:50c0::ad1:ff', secondary: '2a10:50c0::ad2:ff', doh: '', dot: '' },
    { name: 'AdGuard (Family IPv6)', primary: '2a10:50c0::bad1:ff', secondary: '2a10:50c0::bad2:ff', doh: '', dot: '' },

    // 6. CleanBrowsing
    { name: 'CleanBrowsing (Family)', primary: '185.228.168.168', secondary: '185.228.169.168', doh: 'https://doh.cleanbrowsing.org/doh/family-filter/', dot: 'family-filter-dns.cleanbrowsing.org' },

    // 7. OpenDNS
    { name: 'OpenDNS', primary: '208.67.222.222', secondary: '208.67.220.220', doh: 'https://doh.opendns.com/dns-query', dot: 'dns.opendns.com' },
    { name: 'OpenDNS (Family)', primary: '208.67.222.123', secondary: '208.67.220.123', doh: 'https://doh.familyshield.opendns.com/dns-query', dot: 'dns.opendns.com' },
    { name: 'OpenDNS (IPv6)', primary: '2620:119:35::35', secondary: '2620:119:53::53', doh: '', dot: '' },

    // 8. Yandex
    { name: 'Yandex', primary: '77.88.8.8', secondary: '77.88.8.1', doh: 'https://common.dot.dns.yandex.net/dns-query', dot: 'common.dot.dns.yandex.net' },
    { name: 'Yandex (IPv6)', primary: '2a02:6b8::feed:0ff', secondary: '2a02:6b8:0:1::feed:0ff', doh: '', dot: '' }
  ];
  let currentAdminTvDnsList = DEFAULT_TV_DNS_LIST.map(x => ({ ...x }));

  const DEFAULT_DNS_CHANGER_TOOLS = [
    {
      id: 'dnsjumper',
      name: 'DNS Jumper',
      version: '2.3',
      platform: 'ویندوز (پرتابل)',
      desc: 'محبوب‌ترین و سبک‌ترین ابزار تغییر سریع DNS در ویندوز بدون نیاز به نصب و کاملاً رایگان',
      url: 'https://www.sordum.org/files/download/dns-jumper/dnsjumper.zip'
    },
    {
      id: 'yogadns',
      name: 'YogaDNS',
      version: '1.43',
      platform: 'ویندوز (DoH/DoT)',
      desc: 'کلاینت پیشرفته DNS برای ویندوز با پشتیبانی از پروتکل‌های امن DoH، DoT و قوانین ترافیک',
      url: 'https://yogadns.com/download/'
    },
    {
      id: 'intra',
      name: 'Intra',
      version: 'Google Jigsaw',
      platform: 'اندروید',
      desc: 'برنامه رسمی شرکت گوگل/Jigsaw جهت اتصال مستقیم به DNSهای رمزنگاری‌شده (DNS over HTTPS)',
      url: 'https://play.google.com/store/apps/details?id=app.intra'
    },
    {
      id: 'dnschanger',
      name: 'DNS Changer (Lilly)',
      version: 'Android',
      platform: 'اندروید (بدون روت)',
      desc: 'نرم‌افزار سبک و بسیار محبوب تغییر و تنظیم انواع سرورهای DNS در اندروید بدون نیاز به روت',
      url: 'https://play.google.com/store/apps/details?id=com.frostnerd.dnschanger'
    }
  ];

  const PREREQUISITES_DATA = [
    {
      titleFa: 'بسته‌های ضروری و پایه‌ای سیستم',
      titleEn: 'Visual C++',
      items: [
        {
          id: 'vcredist_all',
          name: 'Visual C++ All-in-One Package',
          version: '2026-10-14',
          arch: 'x86 / x64',
          desc: 'مجموعه جامع تمامی ران‌تایم‌های ویژوال سی‌پلاس‌پلاس (2005 تا 2026) جهت اجرای بدون خطای تمامی کلاینت‌ها و رفع ارورهای DLL',
          url: 'https://dl2.soft98.ir/soft/m/Microsoft.Visual.C.All.Package.2026-10-14.rar'
        }
      ]
    },
    {
      titleFa: 'مایکروسافت دات‌نت',
      titleEn: '.NET Desktop Runtime',
      items: [
        {
          id: 'dotnet10',
          name: '.NET Desktop Runtime 10',
          version: '10.0.14',
          arch: 'x64',
          desc: 'جدیدترین نسخه ران‌تایم دسکتاپ دات‌نت 10 مایکروسافت ویژه کلاینت‌ها و هسته‌های نسل جدید',
          url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.10.0.14.x64.rar'
        },
        {
          id: 'dotnet9',
          name: '.NET Desktop Runtime 9',
          version: '9.0.22',
          arch: 'x64',
          desc: 'نسخه مدرن ران‌تایم دسکتاپ دات‌نت 9 مایکروسافت جهت پایداری ابزارهای شبکه',
          url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.9.0.22.x64.rar'
        },
        {
          id: 'dotnet8',
          name: '.NET Desktop Runtime 8',
          version: '8.0.33',
          arch: 'x64',
          desc: 'حیاتی‌ترین پیش‌نیاز موردنیاز برای v2rayN نسخه 7، کلاینت‌های sing-box و هسته‌های اصلی ویندوز',
          url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.8.0.33.x64.rar'
        },
        {
          id: 'dotnet6',
          name: '.NET Desktop Runtime 6',
          version: '6.0.10',
          arch: 'x64',
          desc: 'ران‌تایم پایدار (LTS) مایکروسافت جهت اجرای بدون خطای نرم‌افزارهای شبکه و کلاینت‌های دسکتاپ ویندوز',
          url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.6.0.10.rar'
        },
        {
          id: 'dotnet5',
          name: '.NET Desktop Runtime 5',
          version: '5.0.11',
          arch: 'x64',
          desc: 'نسخه ران‌تایم دات‌نت 5 دسکتاپ برای ابزارها و کلاینت‌های کلاسیک',
          url: 'https://dl2.soft98.ir/soft/n/NET.Desktop.Runtime.5.0.11.rar?1777793025'
        }
      ]
    },
    {
      titleFa: 'رابط کاربری و موتور وب',
      titleEn: 'Web & UI Runtimes',
      items: [
        {
          id: 'webview2',
          name: 'Microsoft Edge WebView2 Evergreen',
          version: 'Evergreen',
          arch: 'x86 / x64',
          desc: 'پیش‌نیاز حیاتی باز شدن رابط گرافیکی کلاینت‌های مدرن ویندوز (مانند Hiddify، Karing و FlClash)',
          url: 'https://go.microsoft.com/fwlink/p/?LinkId=2124703'
        },
        {
          id: 'directx',
          name: 'DirectX End-User Runtimes',
          version: 'June 2010',
          arch: 'All Windows',
          desc: 'بسته‌های گرافیکی و سیستمی DirectX جهت رفع کامل ارورهای راه‌اندازی در انواع ویندوز',
          url: 'https://download.microsoft.com/download/1/7/1/1718CCC4-6316-4480-95AA-914D0E342C3D/directx_Jun2010_redist.exe'
        }
      ]
    }
  ];

  function syncAdminTvDnsFromDom() {
    const container = $('adminTvDnsList');
    if (!container) return;
    const rows = container.querySelectorAll('.admin-tv-dns-row');
    if (!rows.length) return;
    const newList = [];
    rows.forEach(row => {
      const name = row.querySelector('.dns-name-inp')?.value?.trim() || '';
      const primary = row.querySelector('.dns-primary-inp')?.value?.trim() || '';
      const secondary = row.querySelector('.dns-secondary-inp')?.value?.trim() || '';
      const doh = row.querySelector('.dns-doh-inp')?.value?.trim() || '';
      const dot = row.querySelector('.dns-dot-inp')?.value?.trim() || '';
      if (name || primary || secondary || doh || dot) {
        newList.push({ name, primary, secondary, doh, dot });
      }
    });
    currentAdminTvDnsList = newList;
  }

  function renderAdminTvDnsList(savedDnsList) {
    const container = $('adminTvDnsList');
    if (!container) return;
    if (Array.isArray(savedDnsList)) {
      if (savedDnsList.length > 0) {
        currentAdminTvDnsList = savedDnsList.map(x => ({ ...x }));
        // Auto-enrich existing list with defaults (fill missing doh/dot and missing presets like Quad9)
        const defMap = new Map();
        DEFAULT_TV_DNS_LIST.forEach(d => {
          defMap.set(String(d.name || '').toLowerCase(), d);
          if (d.primary) defMap.set(String(d.primary).toLowerCase(), d);
        });
        currentAdminTvDnsList.forEach(item => {
          const match = defMap.get(String(item.name || '').toLowerCase()) || defMap.get(String(item.primary || '').toLowerCase());
          if (match) {
            if (!item.doh && match.doh) item.doh = match.doh;
            if (!item.dot && match.dot) item.dot = match.dot;
            if (!item.secondary && match.secondary) item.secondary = match.secondary;
          }
        });
        const existingNames = new Set(currentAdminTvDnsList.map(x => String(x.name || '').trim().toLowerCase()));
        DEFAULT_TV_DNS_LIST.forEach(defDns => {
          const defKey = String(defDns.name || '').trim().toLowerCase();
          if (!existingNames.has(defKey)) {
            currentAdminTvDnsList.push({ ...defDns });
            existingNames.add(defKey);
          }
        });
      } else {
        currentAdminTvDnsList = DEFAULT_TV_DNS_LIST.map(x => ({ ...x }));
      }
    }
    const list = currentAdminTvDnsList;
    if (!list.length) {
      container.innerHTML = '<div class="p-4 rounded-xl card-inset text-center text-xs t-muted font-medium">هیچ سرور DNS ثبت نشده است. با زدن دکمه زیر یک سرور جدید اضافه کنید.</div>';
      return;
    }
    const rows = list.map((item, i) => {
      const isNew = !item.name && !item.primary && !item.secondary && !item.doh && !item.dot;
      const lowerName = String(item.name || '').toLowerCase();
      const hasDoh = !!(item.doh && item.doh.trim());
      const hasDot = !!(item.dot && item.dot.trim());
      const isIpv6 = (item.primary && item.primary.includes(':')) || (item.name && item.name.includes('IPv6'));

      let protoBadge = '';
      if (hasDoh && hasDot) {
        protoBadge = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">DoH+DoT</span>';
      } else if (hasDoh) {
        protoBadge = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">DoH</span>';
      } else if (hasDot) {
        protoBadge = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30">DoT</span>';
      } else if (isIpv6) {
        protoBadge = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-purple-500/15 text-purple-700 dark:text-purple-300 border border-purple-500/30">IPv6</span>';
      } else {
        protoBadge = '<span class="text-[9px] px-1.5 py-0.5 rounded-md font-mono font-bold bg-slate-500/15 text-slate-600 dark:text-slate-400 border border-slate-500/30">UDP/IPv4</span>';
      }

      return `
      <div class="admin-tv-dns-row admin-app-card p-3 rounded-2xl border border-[var(--card-border)] bg-transparent space-y-2 transition">
        <div class="flex items-center justify-between gap-2" dir="ltr">
          <button type="button" data-act="adminActions.toggleAppCard" data-arg="$this" class="flex items-center gap-2 flex-1 min-w-0 text-left bg-transparent border-0 cursor-pointer p-0">
            <div class="w-7 h-7 rounded-xl bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center shrink-0 text-cyan-600 dark:text-cyan-400">
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/></svg>
            </div>
            <div class="flex items-center gap-1.5 min-w-0">
              <b class="t-main text-xs font-bold font-sans truncate">${escapeHtml(item.name || 'DNS Server')}</b>
              ${protoBadge}
            </div>
            <svg class="admin-app-card-chevron w-4 h-4 t-muted transition-transform duration-200 shrink-0 ml-auto${isNew ? ' rotate-180' : ''}" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/></svg>
          </button>
          <button type="button" data-act="adminActions.deleteAdminTvDnsRow" data-args="[${Number(i)}]" class="w-7 h-7 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 text-rose-500 flex items-center justify-center shrink-0 transition active:scale-95 border border-rose-500/20" title="حذف این DNS">
            <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
          </button>
        </div>
        <div class="admin-app-card-body space-y-2.5 pt-1.5 ${isNew ? '' : 'hidden'}" dir="rtl">
          <div>
            <label class="text-[11px] t-muted block mb-1 text-right">نام سرور DNS:</label>
            <input type="text" value="${escapeHtml(item.name || '')}" dir="ltr" placeholder="مثال: Shecan یا Quad9" class="dns-name-inp input-base text-xs font-bold font-sans py-1.5 px-2.5 w-full text-left" />
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <div>
              <label class="text-[11px] t-muted block mb-1 text-right">آدرس اصلی (Primary IP):</label>
              <input type="text" value="${escapeHtml(item.primary || '')}" dir="ltr" placeholder="مثال: 9.9.9.9" class="dns-primary-inp input-base text-xs font-mono font-bold text-cyan-600 dark:text-cyan-300 py-1.5 px-2.5 w-full text-center" />
            </div>
            <div>
              <label class="text-[11px] t-muted block mb-1 text-right">آدرس ثانویه (Secondary IP):</label>
              <input type="text" value="${escapeHtml(item.secondary || '')}" dir="ltr" placeholder="مثال: 149.112.112.112" class="dns-secondary-inp input-base text-xs font-mono font-bold text-cyan-600 dark:text-cyan-300 py-1.5 px-2.5 w-full text-center" />
            </div>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <div>
              <div class="flex items-center justify-between mb-1">
                <label class="text-[11px] t-muted font-medium">آدرس DoH (HTTPS URL):</label>
                <span class="badge-optional">اختیاری</span>
              </div>
              <input type="text" value="${escapeHtml(item.doh || '')}" dir="ltr" placeholder="مثال: https://9.9.9.9/dns-query" class="dns-doh-inp input-base text-xs font-mono font-bold text-cyan-600 dark:text-cyan-300 py-1.5 px-2.5 w-full text-center" />
            </div>
            <div>
              <div class="flex items-center justify-between mb-1">
                <label class="text-[11px] t-muted font-medium">آدرس DoT (TLS Hostname):</label>
                <span class="badge-optional">اختیاری</span>
              </div>
              <input type="text" value="${escapeHtml(item.dot || '')}" dir="ltr" placeholder="مثال: dns.quad9.net" class="dns-dot-inp input-base text-xs font-mono font-bold text-indigo-600 dark:text-indigo-300 py-1.5 px-2.5 w-full text-center" />
            </div>
          </div>
        </div>
      </div>
      `;
    });
    container.innerHTML = rows.join('');
  }

  function renderAdminDnsToolsList(dnsToolsOverrides) {
    const container = $('adminDnsToolsList');
    if (!container) return;
    const overrides = dnsToolsOverrides || {};
    const html = DEFAULT_DNS_CHANGER_TOOLS.map(tool => {
      const cfg = overrides[tool.id] || {};
      const url = cfg.url !== undefined ? cfg.url : tool.url;
      const ver = cfg.version !== undefined ? cfg.version : tool.version;
      const isDesktop = tool.icon === 'desktop';
      const iconSvg = isDesktop
        ? `<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2" ry="2"></rect><line x1="8" y1="21" x2="16" y2="21"></line><line x1="12" y1="17" x2="12" y2="21"></line></svg>`
        : `<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="2" width="14" height="20" rx="2" ry="2"></rect><line x1="12" y1="18" x2="12.01" y2="18"></line></svg>`;
      const iconBoxColor = isDesktop
        ? 'bg-cyan-500/15 border-cyan-500/30 text-cyan-600 dark:text-cyan-400'
        : 'bg-emerald-500/15 border-emerald-500/30 text-emerald-600 dark:text-emerald-400';
      return `
        <div class="admin-app-card p-3 rounded-2xl border border-[var(--card-border)] bg-transparent space-y-2 transition">
          <button type="button" dir="ltr" data-act="adminActions.toggleAppCard" data-arg="$this" class="w-full flex items-center justify-between text-left p-0 bg-transparent border-0 cursor-pointer">
            <div class="flex items-center gap-2">
              <div class="w-7 h-7 rounded-xl ${iconBoxColor} border flex items-center justify-center shrink-0">
                ${iconSvg}
              </div>
              <div>
                <b class="t-main text-xs font-bold font-sans block">${escapeHtml(tool.name)}</b>
                <span class="text-[10px] t-muted font-sans font-medium">${escapeHtml(tool.platform)}</span>
              </div>
            </div>
            <div class="flex items-center gap-2">
              <span class="font-sans text-[11px] t-accent font-bold px-2 py-0.5 rounded-lg card-inset border border-card-border num-bidi admin-app-card-ver-badge" dir="ltr">${escapeHtml(ver)}</span>
              <svg class="admin-app-card-chevron w-4 h-4 t-muted transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/></svg>
            </div>
          </button>
          <div class="admin-app-card-body space-y-2 pt-2.5 hidden" dir="rtl">
            <div>
              <label class="text-[11px] t-muted block mb-1 text-right">لینک دانلود مستقیم:</label>
              <input type="text" id="appDnsToolUrl_${tool.id}" value="${escapeHtml(url)}" dir="ltr" placeholder="${escapeHtml(tool.url)}" class="input-base text-xs font-mono py-1.5 px-2.5 w-full text-cyan-600 dark:text-cyan-300 font-medium" />
            </div>
            <div>
              <label class="text-[11px] t-muted block mb-1 text-right">نسخه نرم‌افزار (Version):</label>
              <input type="text" id="appDnsToolVersion_${tool.id}" value="${escapeHtml(ver)}" dir="ltr" data-input="_syncClosestVerBadge" data-arg="$this" placeholder="${escapeHtml(tool.version)}" class="input-base text-xs font-mono py-1.5 px-2.5 w-full text-amber-600 dark:text-amber-300 font-bold" />
            </div>
          </div>
        </div>
      `;
    }).join('');
    container.innerHTML = html;
  }

  function renderAdminPrerequisitesList(prereqOverrides) {
    const container = $('adminPrerequisitesList');
    if (!container) return;
    const overrides = prereqOverrides || {};
    const html = PREREQUISITES_DATA.map(group => `
      <div class="space-y-2">
        <div class="text-[11px] font-bold text-cyan-500 flex items-center gap-1.5 pt-1">
          <span class="w-1.5 h-1.5 rounded-full bg-cyan-400"></span>
          <span>${escapeHtml(group.titleFa)} (${escapeHtml(group.titleEn)})</span>
        </div>
        ${group.items.map(item => {
          const cfg = overrides[item.id] || {};
          const url = cfg.url !== undefined ? cfg.url : item.url;
          const ver = cfg.version !== undefined ? cfg.version : item.version;
          return `
            <div class="admin-app-card p-3 rounded-2xl border border-[var(--card-border)] bg-transparent space-y-2 transition">
              <button type="button" dir="ltr" data-act="adminActions.toggleAppCard" data-arg="$this" class="w-full flex items-center justify-between text-left p-0 bg-transparent border-0 cursor-pointer">
                <div class="flex items-center gap-2 min-w-0">
                  <div class="w-7 h-7 rounded-xl bg-purple-500/15 border border-purple-500/30 flex items-center justify-center shrink-0 text-purple-600 dark:text-purple-400">
                    <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                      <line x1="16.5" y1="9.4" x2="7.5" y2="4.21"></line>
                      <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"></path>
                      <polyline points="3.27 6.96 12 12.01 20.73 6.96"></polyline>
                      <line x1="12" y1="22.08" x2="12" y2="12"></line>
                    </svg>
                  </div>
                  <div class="min-w-0">
                    <b class="t-main text-xs font-bold font-sans block truncate">${escapeHtml(item.name)}</b>
                    <span class="text-[10px] t-muted font-sans font-medium">${escapeHtml(item.arch)}</span>
                  </div>
                </div>
                <div class="flex items-center gap-2 shrink-0">
                  <span class="font-sans text-[11px] t-accent font-bold px-2 py-0.5 rounded-lg card-inset border border-card-border num-bidi admin-app-card-ver-badge" dir="ltr">${escapeHtml(ver)}</span>
                  <svg class="admin-app-card-chevron w-4 h-4 t-muted transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/></svg>
                </div>
              </button>
              <div class="admin-app-card-body space-y-2 pt-2.5 hidden" dir="rtl">
                <div>
                  <label class="text-[11px] t-muted block mb-1 text-right">لینک دانلود مستقیم:</label>
                  <input type="text" id="appPrereqUrl_${item.id}" value="${escapeHtml(url)}" dir="ltr" placeholder="${escapeHtml(item.url)}" class="input-base text-xs font-mono py-1.5 px-2.5 w-full text-cyan-600 dark:text-cyan-300 font-medium" />
                </div>
                <div>
                  <label class="text-[11px] t-muted block mb-1 text-right">نسخه نرم‌افزار (Version):</label>
                  <input type="text" id="appPrereqVersion_${item.id}" value="${escapeHtml(ver)}" dir="ltr" data-input="_syncClosestVerBadge" data-arg="$this" placeholder="${escapeHtml(item.version)}" class="input-base text-xs font-mono py-1.5 px-2.5 w-full text-amber-600 dark:text-amber-300 font-bold" />
                </div>
              </div>
            </div>
          `;
        }).join('')}
      </div>
    `).join('');
    container.innerHTML = html;
  }

  renderAdminTvDnsList(DEFAULT_TV_DNS_LIST);
  renderAdminDnsToolsList();
  renderAdminPrerequisitesList();

  // --- Visual Tutorials CMS & Client App Media State (Phase 4) ---
  let adminVisualTutorials = [];
  let adminAppMediaMap = {};
  let currentMediaAppId = null;
  let _draftAppMediaScreenshots = [];

  const VISUAL_TUTORIAL_OS_OPTIONS = [
    { id: 'all', label: 'همه دستگاه‌ها', desc: 'نمایش برای تمام پلتفرم‌ها و سیستم‌عامل‌ها', icon: '/static/img/icons/globe.svg?v=fl2' },
    { id: 'android', label: 'اندروید (Android)', desc: 'مخصوص گوشی و تبلت‌های اندروید', icon: '/static/img/icons/android.svg?v=fl2' },
    { id: 'ios', label: 'آیفون / آیپد (iOS)', desc: 'مخصوص iPhone و iPad', icon: '/static/img/icons/phone.svg?v=fl2' },
    { id: 'windows', label: 'ویندوز (Windows)', desc: 'مخصوص دسکتاپ و لپ‌تاپ ویندوز', icon: '/static/img/icons/windows.svg?v=fl2' },
    { id: 'macos', label: 'مک (macOS)', desc: 'مخصوص MacBook و iMac', icon: '/static/img/icons/desktop.svg?v=fl2' },
    { id: 'linux', label: 'لینوکس (Linux)', desc: 'مخصوص توزیع‌های لینوکس و سرور', icon: '/static/img/icons/desktop.svg?v=fl2' },
    { id: 'openwrt', label: 'روتر (OpenWrt)', desc: 'مخصوص روترهای OpenWrt (کلاینت gatygo)', icon: '/static/img/icons/router.svg?v=fl2' },
  ];

  const VISUAL_TUTORIAL_TAG_PRESETS = ['عمومی', 'IPv6', 'DNS', 'iOS', 'اندروید', 'ویندوز', 'مک', 'کلاینت‌ها', 'رفع مشکل'];
  let _activeTutorialOsTargetIdx = null;

  function _normalizeStepImages(st) {
    const imgs = Array.isArray(st?.images)
      ? st.images.map(u => String(u || '').trim()).filter(Boolean)
      : [];
    const primary = String(st?.image || '').trim();
    if (primary && !imgs.includes(primary)) imgs.unshift(primary);
    return imgs;
  }

  function _normalizeVisualTutorials(raw) {
    let arr = raw;
    if (typeof raw === 'string') {
      try {
        arr = JSON.parse(raw);
      } catch (e) {
        arr = [];
      }
    }
    if (!Array.isArray(arr)) return [];
    return arr.map((t, idx) => ({
      id: String(t?.id || `tut_${idx + 1}`),
      title: String(t?.title || '').trim(),
      os: VISUAL_TUTORIAL_OS_OPTIONS.some(o => o.id === t?.os) ? t.os : 'all',
      category: String(t?.category || 'عمومی').trim(),
      active: t?.active !== false,
      collapsed: true,
      steps: Array.isArray(t?.steps)
        ? t.steps.map(st => {
            const imgs = _normalizeStepImages(st);
            return {
              title: String(st?.title || '').trim(),
              desc: String(st?.desc || '').trim(),
              code: String(st?.code || ''),
              link: String(st?.link || '').trim(),
              link_label: String(st?.link_label || '').trim(),
              image: imgs[0] || '',
              images: imgs,
              _collapsed: true,
            };
          })
        : [],
    }));
  }

  function _syncAdminVisualTutorialsFromDom() {
    const container = $('adminVisualTutorialsList');
    if (!container) return;
    const cards = container.querySelectorAll('.visual-tut-card');
    if (!cards.length && adminVisualTutorials.length > 0 && !container.dataset.renderedEmpty) {
      return;
    }
    const nextList = [];
    cards.forEach((card, tIdx) => {
      const steps = [];
      card.querySelectorAll('.visual-tut-step-row').forEach(row => {
        let imgs = [];
        const rawImgs = row.querySelector('.tut-step-images')?.value || '';
        if (rawImgs) {
          try {
            const parsed = JSON.parse(rawImgs);
            if (Array.isArray(parsed)) imgs = parsed.map(u => String(u || '').trim()).filter(Boolean);
          } catch (e) {}
        }
        const legacyImg = row.querySelector('.tut-step-img')?.value?.trim() || '';
        if (legacyImg && !imgs.includes(legacyImg)) imgs.unshift(legacyImg);
        steps.push({
          title: row.querySelector('.tut-step-title')?.value?.trim() || '',
          desc: row.querySelector('.tut-step-desc')?.value?.trim() || '',
          code: row.querySelector('.tut-step-code')?.value || '',
          link: row.querySelector('.tut-step-link')?.value?.trim() || '',
          link_label: row.querySelector('.tut-step-link-label')?.value?.trim() || '',
          image: imgs[0] || '',
          images: imgs,
          _collapsed: row.querySelector('.visual-tut-step-body')?.classList.contains('hidden') ?? true,
        });
      });
      nextList.push({
        id: card.dataset.tutId || `tut_${tIdx + 1}`,
        title: card.querySelector('.tut-title-inp')?.value?.trim() || '',
        os: card.querySelector('.tut-os-inp')?.value || 'all',
        category: card.querySelector('.tut-cat-inp')?.value?.trim() || 'عمومی',
        active: Boolean(card.querySelector('.tut-active-chk')?.checked),
        collapsed: card.querySelector('.visual-tut-body')?.classList.contains('hidden') ?? true,
        steps,
      });
    });
    adminVisualTutorials = nextList;
  }

  function _serializeVisualTutorials() {
    return adminVisualTutorials.map(t => ({
      id: t.id,
      title: t.title,
      os: t.os,
      category: t.category,
      active: t.active !== false,
      steps: (t.steps || []).map(st => {
        const imgs = _normalizeStepImages(st);
        return {
          title: st.title || '',
          desc: st.desc || '',
          code: st.code || '',
          link: st.link || '',
          link_label: st.link_label || '',
          image: imgs[0] || '',
          images: imgs,
        };
      }),
    }));
  }

  function renderAdminVisualTutorials() {
    const container = $('adminVisualTutorialsList');
    if (!container) return;
    if (!adminVisualTutorials.length) {
      container.dataset.renderedEmpty = '1';
      container.innerHTML = '<div class="p-4 rounded-xl card-inset border border-card-border text-center text-[11px] t-muted">هنوز آموزش تصویری ثبت نشده است. با دکمه «آموزش جدید» شروع کنید.</div>';
      return;
    }
    delete container.dataset.renderedEmpty;

    container.innerHTML = adminVisualTutorials.map((tut, tIdx) => {
      const curOsObj = VISUAL_TUTORIAL_OS_OPTIONS.find(o => o.id === tut.os) || VISUAL_TUTORIAL_OS_OPTIONS[0];
      const curTag = String(tut.category || 'عمومی').trim();
      const presetTagsHtml = VISUAL_TUTORIAL_TAG_PRESETS.map(tag => {
        const isTagActive = curTag === tag;
        return `<button type="button" data-act="adminActions.selectVisualTutorialCategory" data-args="${escapeHtml(JSON.stringify([tIdx, tag]))}" class="px-2 py-0.5 rounded-lg text-[10px] font-bold border transition cursor-pointer whitespace-nowrap ${isTagActive ? 'bg-amber-500/20 border-amber-500/60 t-warn shadow-xs' : 'card border-[var(--card-border)] t-muted hover:t-main'}">${escapeHtml(tag)}</button>`;
      }).join('');

      const stepsHtml = (tut.steps || []).map((st, sIdx) => {
        const stepImgs = _normalizeStepImages(st);
        const hasImg = stepImgs.length > 0;
        const isStepCollapsed = st._collapsed !== false;
        const stepSummary = st.title ? escapeHtml(st.title) : `مرحله ${sIdx + 1}`;
        const existingImgsHtml = stepImgs.map((imgUrl, imgIdx) => `
          <div class="flex items-center gap-2.5 p-2 rounded-xl card-inset border border-card-border overflow-hidden max-w-full">
            <img src="${escapeHtml(imgUrl)}" alt="step" class="w-14 h-14 rounded-xl object-cover shrink-0 border border-card-border" />
            <div class="flex-1 min-w-0 flex items-center justify-between gap-2">
              <span class="text-[10px] t-success font-bold truncate num-bidi" dir="rtl">تصویر #${imgIdx + 1}</span>
              <button type="button" data-act="adminActions.removeVisualTutorialStepImage" data-args="${escapeHtml(JSON.stringify([tIdx, sIdx, imgIdx]))}" class="hit-area-expand w-7 h-7 rounded-lg card border border-rose-500/35 hover:border-rose-500/60 hover:bg-rose-500/10 t-danger transition flex items-center justify-center active:scale-95 shrink-0" title="حذف تصویر" aria-label="حذف تصویر">
                <img src="/static/img/icons/trash.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
              </button>
            </div>
          </div>`).join('');
        const stepImgBlock = `
          <div class="space-y-1.5">
            ${existingImgsHtml}
            <label class="w-full py-2 px-3 rounded-xl border border-dashed border-[var(--card-border)] hover:border-cyan-500/50 flex items-center justify-center gap-1.5 text-[11px] t-muted hover:t-accent cursor-pointer transition">
              <img src="/static/img/icons/photo.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
              <span>${hasImg ? 'افزودن تصویر بیشتر برای این مرحله' : 'آپلود تصویر برای این مرحله (چندتایی یا تکی)'}</span>
              <input type="file" accept="image/*" multiple class="hidden" data-change="adminActions.uploadVisualTutorialStepImage" data-args="${escapeHtml(JSON.stringify(['$event', tIdx, sIdx]))}" />
            </label>
          </div>`;

        return `
          <div class="visual-tut-step-row p-2.5 rounded-xl card border border-card-border space-y-2 overflow-hidden">
            <div class="flex items-center justify-between gap-2">
              <button type="button" data-act="adminActions.toggleVisualTutorialStep" data-arg="$this" class="flex-1 flex items-center gap-1.5 text-right min-w-0 p-0 bg-transparent border-0 cursor-pointer">
                <span class="step-num-badge bg-cyan-500/20 border border-cyan-500/40 t-accent text-[10px] font-bold shrink-0">${sIdx + 1}</span>
                <span class="text-[11px] t-main font-bold truncate">${stepSummary}</span>
                ${hasImg ? `<span class="px-1.5 py-0.5 rounded-md bg-emerald-500/15 border border-emerald-500/30 t-success text-[10px] font-bold inline-flex items-center gap-0.5 shrink-0" title="تعداد تصاویر"><img src="/static/img/icons/photo.svg?v=fl2" class="ui-icon-img w-2.5 h-2.5" width="10" height="10" alt="" /><span class="num-bidi">${stepImgs.length}</span></span>` : ''}
                <svg class="visual-tut-step-chevron w-3.5 h-3.5 t-muted shrink-0 mr-auto transition-transform duration-200${isStepCollapsed ? '' : ' rotate-180'}" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/></svg>
              </button>
              <button type="button" data-act="adminActions.removeVisualTutorialStep" data-args="${escapeHtml(JSON.stringify([tIdx, sIdx]))}" class="hit-area-expand w-7 h-7 rounded-lg card-inset border border-rose-500/35 hover:border-rose-500/60 hover:bg-rose-500/10 t-danger transition flex items-center justify-center active:scale-95 shrink-0" title="حذف مرحله" aria-label="حذف مرحله">
                <img src="/static/img/icons/trash.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
              </button>
            </div>
            <div class="visual-tut-step-body space-y-2 pt-2 border-t border-[var(--card-border)]${isStepCollapsed ? ' hidden' : ''}">
              <input type="text" value="${escapeHtml(st.title || '')}" placeholder="عنوان مرحله (مثال: باز کردن تنظیمات شبکه)" class="tut-step-title input-base input-compact text-xs font-bold" />
              <textarea rows="2" placeholder="توضیحات گام‌به‌گام (پشتیبانی از \`\`\`json ... \`\`\` و لینک https://)" class="tut-step-desc input-base text-xs leading-relaxed">${escapeHtml(st.desc || '')}</textarea>
              <textarea rows="3" dir="ltr" placeholder="کد JSON یا دستور اختیاری برای کپی سریع کاربر..." class="tut-step-code input-base text-[11px] font-mono leading-relaxed text-left">${escapeHtml(st.code || '')}</textarea>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                <input type="url" dir="ltr" value="${escapeHtml(st.link || '')}" placeholder="لینک اختیاری (https://...)" class="tut-step-link input-base input-compact text-[11px] font-sans text-left" />
                <input type="text" value="${escapeHtml(st.link_label || '')}" placeholder="عنوان دکمه لینک (اختیاری)" class="tut-step-link-label input-base input-compact text-[11px]" />
              </div>
              <input type="hidden" value="${escapeHtml(stepImgs[0] || '')}" class="tut-step-img" />
              <input type="hidden" value="${escapeHtml(JSON.stringify(stepImgs))}" class="tut-step-images" />
              ${stepImgBlock}
            </div>
          </div>`;
      }).join('');

      const isCollapsed = tut.collapsed !== false;
      const isFirst = tIdx === 0;
      const isLast = tIdx === adminVisualTutorials.length - 1;
      return `
        <div class="visual-tut-card rounded-2xl border border-[var(--card-border)] card-inset p-3 space-y-2.5 overflow-hidden shadow-xs" data-tut-id="${escapeHtml(tut.id)}">
          <div class="flex items-center justify-between gap-2">
            <button type="button" data-act="adminActions.toggleVisualTutorialCard" data-arg="$this" class="flex-1 flex items-center gap-2 text-right min-w-0 p-0 bg-transparent border-0 cursor-pointer">
              <span class="tut-card-cat-badge px-2 py-0.5 rounded-lg bg-amber-500/15 t-warn border border-amber-500/30 text-[10px] font-bold shrink-0">${escapeHtml(curTag)}</span>
              <b class="text-xs t-main font-bold truncate">${escapeHtml(tut.title || 'آموزش بدون عنوان')}</b>
              <svg class="visual-tut-chevron w-3.5 h-3.5 t-muted shrink-0 mr-auto transition-transform duration-200${isCollapsed ? '' : ' rotate-180'}" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/></svg>
            </button>
            <div class="flex items-center gap-1 shrink-0">
              <button type="button" data-act="adminActions.moveVisualTutorial" data-args="${escapeHtml(JSON.stringify([tIdx, -1]))}" class="hit-area-expand w-7 h-7 rounded-lg card border border-card-border hover:border-cyan-500/50 t-main hover:t-accent transition flex items-center justify-center active:scale-95 shrink-0${isFirst ? ' opacity-40 pointer-events-none' : ''}" title="انتقال به بالا" aria-label="انتقال به بالا"${isFirst ? ' disabled' : ''}>
                <svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M5 15l7-7 7 7"/></svg>
              </button>
              <button type="button" data-act="adminActions.moveVisualTutorial" data-args="${escapeHtml(JSON.stringify([tIdx, 1]))}" class="hit-area-expand w-7 h-7 rounded-lg card border border-card-border hover:border-cyan-500/50 t-main hover:t-accent transition flex items-center justify-center active:scale-95 shrink-0${isLast ? ' opacity-40 pointer-events-none' : ''}" title="انتقال به پایین" aria-label="انتقال به پایین"${isLast ? ' disabled' : ''}>
                <svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19 9l-7 7-7-7"/></svg>
              </button>
              <button type="button" data-act="adminActions.removeVisualTutorial" data-args="${escapeHtml(JSON.stringify([tIdx]))}" class="hit-area-expand w-7 h-7 rounded-lg card border border-rose-500/35 hover:border-rose-500/60 hover:bg-rose-500/10 t-danger transition flex items-center justify-center active:scale-95 shrink-0" title="حذف آموزش" aria-label="حذف آموزش">
                <img src="/static/img/icons/trash.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
              </button>
            </div>
          </div>

          <div class="visual-tut-body space-y-2.5 pt-2 border-t border-[var(--card-border)]${isCollapsed ? ' hidden' : ''}">
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <div>
                <label class="text-[11px] t-muted block mb-1">عنوان آموزش:</label>
                <input type="text" value="${escapeHtml(tut.title || '')}" placeholder="مثال: آموزش فعال‌سازی IPv6" class="tut-title-inp input-base input-compact text-xs font-bold" />
              </div>
              <div class="grid grid-cols-1 xs:grid-cols-2 sm:grid-cols-2 gap-2">
                <div>
                  <label class="text-[11px] t-muted block mb-1">پلتفرم هدف:</label>
                  <input type="hidden" class="tut-os-inp" value="${escapeHtml(curOsObj.id)}" />
                  <button type="button" data-act="adminActions.openVisualTutorialOsModal" data-args="${escapeHtml(JSON.stringify([tIdx]))}" class="w-full input-base input-compact text-xs font-bold flex items-center justify-between gap-1.5 cursor-pointer hover:border-cyan-500/50 transition">
                    <span class="truncate">${escapeHtml(curOsObj.label)}</span>
                    <img src="/static/img/icons/chevron-down.svg?v=fl2" class="ui-icon-img w-3 h-3 t-muted shrink-0" width="12" height="12" alt="" />
                  </button>
                </div>
                <div>
                  <label class="text-[11px] t-muted block mb-1">دسته‌بندی (تگ):</label>
                  <input type="text" value="${escapeHtml(curTag)}" placeholder="IPv6 / اتصال" class="tut-cat-inp input-base input-compact text-xs" />
                </div>
              </div>
            </div>

            <div class="flex items-center gap-1 flex-wrap">
              <span class="text-[10px] t-muted ml-1">تگ‌های آماده:</span>
              ${presetTagsHtml}
            </div>

            <label class="flex items-center gap-2 cursor-pointer text-[11px] t-main">
              <input type="checkbox" class="tut-active-chk rounded border-[var(--card-border)]"${tut.active !== false ? ' checked' : ''} />
              <span>نمایش این آموزش برای کاربران مینی‌اپ فعال باشد</span>
            </label>

            <div class="space-y-2">${stepsHtml}</div>

            <button type="button" data-act="adminActions.addVisualTutorialStep" data-args="${escapeHtml(JSON.stringify([tIdx]))}" class="w-full py-2 rounded-xl border border-[var(--card-border)] hover:border-cyan-500/40 text-xs font-bold t-accent flex items-center justify-center gap-1.5 transition active:scale-95">
              <img src="/static/img/icons/plus.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
              <span>افزودن مرحله جدید</span>
            </button>
          </div>
        </div>`;
    }).join('');
  }

  function _normalizeAppMediaEntry(raw) {
    const obj = raw && typeof raw === 'object' ? raw : {};
    const screenshots = Array.isArray(obj.screenshots)
      ? obj.screenshots.map(s => ({
          url: String(s?.url || '').trim(),
          caption: String(s?.caption || '').trim(),
        })).filter(s => s.url)
      : [];
    const guide_steps = Array.isArray(obj.guide_steps)
      ? obj.guide_steps.map(x => String(x || '').trim()).filter(Boolean)
      : [];
    return { screenshots, guide_steps };
  }

  function _readFileAsDataUrlSafe(file) {
    return new Promise((resolve, reject) => {
      if (typeof FileReader === 'undefined') {
        reject(new Error('FileReader unavailable'));
        return;
      }
      const reader = new FileReader();
      reader.onload = (e) => resolve(e.target?.result || '');
      reader.onerror = () => reject(new Error(reader.error?.message || 'read_failed'));
      reader.readAsDataURL(file);
    });
  }

  function _canvasToBlobPromise(canvas, mime, quality) {
    return new Promise((resolve) => {
      if (!canvas || typeof canvas.toBlob !== 'function') {
        resolve(null);
        return;
      }
      try {
        canvas.toBlob((blob) => resolve(blob || null), mime, quality);
      } catch (_) {
        resolve(null);
      }
    });
  }

  async function _prepareUploadPayload(file) {
    const isStdType = /^image\/(png|jpeg|webp)$/i.test(file.type || '');
    const needsResize = file.size > 350 * 1024 || !isStdType;
    const canCanvas = typeof Image !== 'undefined' && typeof document !== 'undefined';

    let objectUrl = '';
    if (canCanvas && needsResize && typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function') {
      try {
        objectUrl = URL.createObjectURL(file);
      } catch (_) {
        objectUrl = '';
      }
    }

    let srcUrl = objectUrl;
    if (!srcUrl) {
      try {
        srcUrl = await _readFileAsDataUrlSafe(file);
      } catch (readErr) {
        if (typeof Blob !== 'undefined' && file instanceof Blob && isStdType) {
          return { blob: file, dataUrl: '' };
        }
        throw readErr;
      }
    }

    if (!canCanvas || !needsResize) {
      if (typeof Blob !== 'undefined' && file instanceof Blob && isStdType) {
        if (objectUrl) URL.revokeObjectURL(objectUrl);
        return { blob: file, dataUrl: '' };
      }
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      const dataUrl = await _readFileAsDataUrlSafe(file);
      return { blob: null, dataUrl };
    }

    try {
      const img = await new Promise((resolve, reject) => {
        const imageEl = new Image();
        imageEl.onload = () => resolve(imageEl);
        imageEl.onerror = (ev) => reject(new Error(ev?.message || 'image_decode_failed'));
        imageEl.src = srcUrl;
      });
      const maxDim = 1400;
      let width = img.naturalWidth || img.width || 1;
      let height = img.naturalHeight || img.height || 1;
      if (width > maxDim || height > maxDim) {
        const scale = Math.min(maxDim / width, maxDim / height);
        width = Math.max(1, Math.round(width * scale));
        height = Math.max(1, Math.round(height * scale));
      }
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.drawImage(img, 0, 0, width, height);
        let outBlob = await _canvasToBlobPromise(canvas, 'image/webp', 0.86);
        if (!outBlob || (outBlob.type !== 'image/webp' && outBlob.type !== 'image/jpeg')) {
          outBlob = await _canvasToBlobPromise(canvas, 'image/jpeg', 0.88);
        }
        if (outBlob && outBlob.size > 0) {
          return { blob: outBlob, dataUrl: '' };
        }
        const outUrl = canvas.toDataURL('image/jpeg', 0.88);
        if (outUrl) return { blob: null, dataUrl: outUrl };
      }
    } catch (canvasErr) {
      console.warn('[admin-media-upload] canvas optimize skipped, using original file:', canvasErr);
    } finally {
      if (objectUrl) {
        try { URL.revokeObjectURL(objectUrl); } catch (_) {}
      }
    }

    if (typeof Blob !== 'undefined' && file instanceof Blob) {
      return { blob: file, dataUrl: '' };
    }
    const dataUrl = await _readFileAsDataUrlSafe(file);
    return { blob: null, dataUrl };
  }

  function _reportMediaUploadClientIssue(scope, detail) {
    console.error(`[admin-media-upload:${scope}]`, detail);
    try {
      if (typeof window.api?.reportAdminClientError === 'function') {
        window.api.reportAdminClientError(`media_upload:${scope}`, String(detail || 'unknown')).catch(() => {});
      }
    } catch (_) {}
  }

  async function _readAndUploadAdminWebp(file, scope) {
    if (!file) return null;
    if (file.size > 10 * 1024 * 1024) {
      if (window.showToast) window.showToast('⚠️ حداکثر حجم فایل تصویر 10 مگابایت است.');
      return null;
    }
    const payload = await _prepareUploadPayload(file);
    let res = null;
    if (typeof window.api?.uploadAdminMedia === 'function') {
      res = await window.api.uploadAdminMedia(payload.blob || payload.dataUrl, scope);
    } else if (typeof fetch === 'function') {
      const headers = { 'X-Telegram-Init-Data': window.Telegram?.WebApp?.initData || '' };
      let body;
      if (payload.blob && typeof FormData !== 'undefined') {
        body = new FormData();
        body.append('scope', scope);
        body.append('file', payload.blob, file.name || 'image.webp');
      } else {
        headers['Content-Type'] = 'application/json';
        body = JSON.stringify({ image: payload.dataUrl, scope });
      }
      const resp = await fetch('/api/admin/media/upload', { method: 'POST', headers, body });
      res = await resp.json().catch(() => ({ ok: false, error: `HTTP ${resp.status}`, _status: resp.status }));
      if (res && !res._status) res._status = resp.status;
    } else {
      throw new Error('upload_api_unavailable');
    }
    if (!res || !res.ok || !res.url) {
      const statusSuffix = res?._status ? ` (کد ${res._status})` : '';
      const errDetail = res?.error || `خطا در آپلود تصویر${statusSuffix}`;
      _reportMediaUploadClientIssue(scope, `status=${res?._status || '?'} file=${file.name || '?'} size=${file.size} type=${file.type || '?'} err=${errDetail}`);
      if (window.showToast) window.showToast(`❌ ${errDetail}`);
      return null;
    }
    return res.url;
  }

  function _emptyAppMediaBadgeHtml() {
    return '<span class="w-5 h-5 rounded-md card border border-card-border inline-flex items-center justify-center opacity-80" title="افزودن تصویر یا آموزش"><img src="/static/img/icons/plus.svg?v=fl2" class="ui-icon-img w-3 h-3 shrink-0" width="12" height="12" alt="افزودن" /></span>';
  }

  function _syncAppMediaCountBadges() {
    document.querySelectorAll('.app-media-admin-badge[data-app-media-badge]').forEach(badge => {
      const appId = badge.getAttribute('data-app-media-badge');
      const entry = adminAppMediaMap[appId];
      const shots = entry?.screenshots?.length || 0;
      const steps = entry?.guide_steps?.length || 0;
      if (shots > 0 || steps > 0) {
        const parts = [];
        if (shots > 0) {
          parts.push(`<span class="inline-flex items-center gap-0.5"><span class="num-bidi font-bold" dir="ltr">${shots}</span><span>تصویر</span></span>`);
        }
        if (steps > 0) {
          parts.push(`<span class="inline-flex items-center gap-0.5"><span class="num-bidi font-bold" dir="ltr">${steps}</span><span>مرحله</span></span>`);
        }
        badge.innerHTML = parts.join('<span class="opacity-60 mx-0.5">•</span>');
        badge.classList.remove('t-muted');
        badge.classList.add('t-success', 'font-bold');
      } else {
        badge.innerHTML = _emptyAppMediaBadgeHtml();
        badge.classList.remove('t-success', 'font-bold');
        badge.classList.add('t-muted');
      }
    });
  }

  function _injectAdminAppMediaButtons() {
    const root = $('settingsBoxApps');
    if (!root) return;
    root.querySelectorAll('input[id^="appDownload_"]').forEach(inp => {
      const m = inp.id.match(/^appDownload_(?:ios|android|windows|macos|linux|openwrt)_([a-z0-9_]+)$/);
      if (!m) return;
      const appId = m[1];
      const body = inp.closest('.admin-app-card-body');
      if (!body || body.querySelector('.app-media-admin-row')) return;
      const row = document.createElement('div');
      row.className = 'pt-2 mt-1 border-t border-[var(--card-border)] flex items-center justify-between gap-2 app-media-admin-row';
      row.dataset.appId = appId;
      row.innerHTML = `
        <button type="button" data-act="adminActions.openAppMediaModal" data-arg="${escapeHtml(appId)}" class="flex-1 btn btn-secondary text-[11px] py-1.5 px-2.5 rounded-xl font-bold flex items-center justify-between gap-2 transition active:scale-95">
          <span class="inline-flex items-center gap-1.5">
            <img src="/static/img/icons/photo.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
            <span>تصاویر و آموزش برنامه</span>
          </span>
          <span dir="rtl" class="text-[10px] t-muted inline-flex items-center gap-1 app-media-admin-badge" data-app-media-badge="${escapeHtml(appId)}">${_emptyAppMediaBadgeHtml()}</span>
        </button>`;
      body.appendChild(row);
    });
    _syncAppMediaCountBadges();
  }

  function _syncDraftAppMediaCaptionsFromDom() {
    const listEl = $('adminAppMediaScreenshotsList');
    if (!listEl) return;
    listEl.querySelectorAll('.app-media-caption-inp').forEach((inp, idx) => {
      if (_draftAppMediaScreenshots[idx]) {
        _draftAppMediaScreenshots[idx].caption = inp.value.trim();
      }
    });
  }

  function _renderAppMediaScreenshotsList() {
    const listEl = $('adminAppMediaScreenshotsList');
    if (!listEl) return;
    if (!_draftAppMediaScreenshots.length) {
      listEl.innerHTML = '<div class="p-4 rounded-xl card-inset border border-card-border text-center t-muted text-[11px]">هنوز اسکرین‌شاتی ثبت نشده است.</div>';
      return;
    }
    listEl.innerHTML = _draftAppMediaScreenshots.map((shot, idx) => `
      <div class="p-2 rounded-xl card-inset border border-card-border flex items-center gap-2.5 overflow-hidden max-w-full">
        <img src="${escapeHtml(shot.url)}" alt="screenshot" class="w-14 h-14 rounded-xl object-cover shrink-0 border border-card-border" />
        <div class="flex-1 min-w-0 space-y-1">
          <input type="text" value="${escapeHtml(shot.caption || '')}" placeholder="توضیح کوتاه زیر عکس (اختیاری)..." class="app-media-caption-inp input-base input-compact text-xs" />
          <div class="flex items-center justify-between gap-2 text-[10px] t-muted">
            <span class="num-bidi">تصویر #${idx + 1}</span>
            <button type="button" data-act="adminActions.removeAppMediaScreenshot" data-args="${escapeHtml(JSON.stringify([idx]))}" class="t-danger hover:underline font-bold whitespace-nowrap">حذف عکس</button>
          </div>
        </div>
      </div>`).join('');
  }

  _injectAdminAppMediaButtons();
  renderAdminVisualTutorials();

  // Support Chat, Campaigns, App Recommendations & Settings Actions
  Object.assign(window.adminActions, {
    async openVisualTutorialOsModal(tIdx) {
      _syncAdminVisualTutorialsFromDom();
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('adminTutorialOsModal');
      const list = $('adminTutorialOsList');
      if (!modal || !list) return;
      _activeTutorialOsTargetIdx = Number(tIdx);
      const curOs = adminVisualTutorials[_activeTutorialOsTargetIdx]?.os || 'all';
      list.innerHTML = VISUAL_TUTORIAL_OS_OPTIONS.map(o => {
        const isSel = o.id === curOs;
        return `
          <button type="button" data-act="adminActions.selectVisualTutorialOs" data-arg="${escapeHtml(o.id)}" class="w-full p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-2.5 text-right ${isSel ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset border-card-border hover:border-cyan-500/40'}">
            <div class="flex items-center gap-2.5 min-w-0">
              <div class="w-8 h-8 rounded-xl card-inset border border-card-border flex items-center justify-center shrink-0">
                <img src="${escapeHtml(o.icon)}" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" />
              </div>
              <div class="min-w-0">
                <b class="text-xs ${isSel ? 't-accent' : 't-main'} block truncate">${escapeHtml(o.label)}</b>
                <span class="text-[10px] t-muted block truncate mt-0.5">${escapeHtml(o.desc)}</span>
              </div>
            </div>
            ${isSel ? '<span class="w-5 h-5 rounded-full bg-cyan-500/20 t-accent border border-cyan-500/40 flex items-center justify-center shrink-0"><img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3 h-3" width="12" height="12" alt="✓" /></span>' : ''}
          </button>`;
      }).join('');
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    closeVisualTutorialOsModal() {
      $('adminTutorialOsModal')?.classList.add('hidden');
    },
    selectVisualTutorialOs(osId) {
      const tIdx = _activeTutorialOsTargetIdx;
      this.closeVisualTutorialOsModal();
      if (tIdx === null || !adminVisualTutorials[tIdx]) return;
      adminVisualTutorials[tIdx].os = VISUAL_TUTORIAL_OS_OPTIONS.some(o => o.id === osId) ? osId : 'all';
      adminVisualTutorials[tIdx].collapsed = false;
      renderAdminVisualTutorials();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    selectVisualTutorialCategory(tIdx, tag) {
      _syncAdminVisualTutorialsFromDom();
      const tut = adminVisualTutorials[tIdx];
      if (!tut) return;
      tut.category = String(tag || 'عمومی').trim() || 'عمومی';
      tut.collapsed = false;
      renderAdminVisualTutorials();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    toggleVisualTutorialCard(btn) {
      const card = btn?.closest?.('.visual-tut-card');
      const body = card?.querySelector?.('.visual-tut-body');
      const chev = card?.querySelector?.('.visual-tut-chevron');
      if (body) {
        const nowHidden = body.classList.toggle('hidden');
        chev?.classList.toggle('rotate-180', !nowHidden);
      }
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    toggleVisualTutorialStep(btn) {
      const row = btn?.closest?.('.visual-tut-step-row');
      const body = row?.querySelector?.('.visual-tut-step-body');
      const chev = row?.querySelector?.('.visual-tut-step-chevron');
      if (body) {
        const nowHidden = body.classList.toggle('hidden');
        chev?.classList.toggle('rotate-180', !nowHidden);
      }
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    addVisualTutorial() {
      _syncAdminVisualTutorialsFromDom();
      const boxBody = $('settingsBoxVisualTutorials');
      if (boxBody && boxBody.classList.contains('hidden')) {
        this.toggleSettingsBox('settingsBoxVisualTutorials');
      }
      adminVisualTutorials.unshift({
        id: `tut_${Date.now().toString(36)}`,
        title: '',
        os: 'all',
        category: 'عمومی',
        active: true,
        collapsed: false,
        steps: [{ title: '', desc: '', image: '', images: [], _collapsed: false }],
      });
      renderAdminVisualTutorials();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    removeVisualTutorial(idx) {
      _syncAdminVisualTutorialsFromDom();
      if (idx >= 0 && idx < adminVisualTutorials.length) {
        adminVisualTutorials.splice(idx, 1);
        renderAdminVisualTutorials();
        _markSettingsDirty();
        if (window.hapticFeedback) window.hapticFeedback('selection');
      }
    },
    moveVisualTutorial(idx, delta) {
      _syncAdminVisualTutorialsFromDom();
      const targetIdx = idx + delta;
      if (idx < 0 || targetIdx < 0 || targetIdx >= adminVisualTutorials.length) return;
      const [item] = adminVisualTutorials.splice(idx, 1);
      adminVisualTutorials.splice(targetIdx, 0, item);
      renderAdminVisualTutorials();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    addVisualTutorialStep(tIdx) {
      _syncAdminVisualTutorialsFromDom();
      const tut = adminVisualTutorials[tIdx];
      if (!tut) return;
      tut.collapsed = false;
      tut.steps = tut.steps || [];
      tut.steps.push({ title: '', desc: '', image: '', images: [], _collapsed: false });
      renderAdminVisualTutorials();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    removeVisualTutorialStep(tIdx, sIdx) {
      _syncAdminVisualTutorialsFromDom();
      const tut = adminVisualTutorials[tIdx];
      if (!tut || !Array.isArray(tut.steps) || sIdx < 0 || sIdx >= tut.steps.length) return;
      tut.collapsed = false;
      tut.steps.splice(sIdx, 1);
      renderAdminVisualTutorials();
      _markSettingsDirty();
    },
    async uploadVisualTutorialStepImage(ev, tIdx, sIdx) {
      const files = Array.from(ev?.target?.files || []);
      if (!files.length) return;
      _syncAdminVisualTutorialsFromDom();
      let uploaded = 0;
      try {
        if (window.showToast) window.showToast(`در حال تبدیل و آپلود ${files.length} تصویر...`);
        const step = adminVisualTutorials[tIdx]?.steps?.[sIdx];
        if (step) {
          const imgs = _normalizeStepImages(step);
          for (const file of files.slice(0, 10)) {
            const url = await _readAndUploadAdminWebp(file, 'tutorials');
            if (url) {
              imgs.push(url);
              uploaded += 1;
            }
          }
          step.images = imgs;
          step.image = imgs[0] || '';
          step._collapsed = false;
          adminVisualTutorials[tIdx].collapsed = false;
          renderAdminVisualTutorials();
          if (uploaded > 0) _markSettingsDirty();
          if (uploaded > 0 && window.showToast) window.showToast(`✅ ${uploaded} تصویر با فرمت WebP ذخیره شد.`);
          if (uploaded > 0 && window.hapticFeedback) window.hapticFeedback('success');
        }
      } catch (e) {
        const msg = e?.message ? ` (${e.message})` : '';
        _reportMediaUploadClientIssue('tutorials', e?.stack || e?.message || String(e));
        if (window.showToast) window.showToast(`❌ خطا در آپلود تصویر${msg}`);
      } finally {
        if (ev?.target) ev.target.value = '';
      }
    },
    removeVisualTutorialStepImage(tIdx, sIdx, imgIdx = 0) {
      _syncAdminVisualTutorialsFromDom();
      const step = adminVisualTutorials[tIdx]?.steps?.[sIdx];
      if (!step) return;
      const imgs = _normalizeStepImages(step);
      const delIdx = (typeof imgIdx === 'number' && imgIdx >= 0 && imgIdx < imgs.length) ? imgIdx : 0;
      const [oldUrl] = imgs.splice(delIdx, 1);
      step.images = imgs;
      step.image = imgs[0] || '';
      step._collapsed = false;
      adminVisualTutorials[tIdx].collapsed = false;
      renderAdminVisualTutorials();
      _markSettingsDirty();
      if (oldUrl && window.api?.deleteAdminMedia) {
        window.api.deleteAdminMedia(oldUrl).catch(() => {});
      }
    },
    async openAppMediaModal(appId) {
      if (!appId) return;
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('adminAppMediaModal');
      if (!modal) return;
      currentMediaAppId = appId;
      const meta = CLIENT_APP_META[appId] || { name: appId };
      const titleEl = $('adminAppMediaModalTitle');
      if (titleEl) titleEl.textContent = `رسانه و آموزش ${meta.name}`;
      const iconEl = $('adminAppMediaModalIcon');
      if (iconEl) {
        const customIcon = meta.iconImg;
        iconEl.src = customIcon || `/static/img/apps/${appId}.webp?v=fl4`;
        iconEl.onerror = () => { iconEl.src = '/static/img/icons/photo.svg?v=fl2'; };
      }
      const entry = _normalizeAppMediaEntry(adminAppMediaMap[appId]);
      _draftAppMediaScreenshots = entry.screenshots.map(s => ({ ...s }));
      const guideInp = $('adminAppMediaGuideInput');
      if (guideInp) guideInp.value = entry.guide_steps.join('\n');
      _renderAppMediaScreenshotsList();
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('impact');
    },
    closeAppMediaModal() {
      $('adminAppMediaModal')?.classList.add('hidden');
      currentMediaAppId = null;
    },
    async uploadAppMediaFiles(ev) {
      const files = Array.from(ev?.target?.files || []);
      if (!files.length) return;
      _syncDraftAppMediaCaptionsFromDom();
      let uploaded = 0;
      try {
        if (window.showToast) window.showToast(`در حال آپلود ${files.length} تصویر...`);
        for (const file of files.slice(0, 10)) {
          const url = await _readAndUploadAdminWebp(file, 'apps');
          if (url) {
            _draftAppMediaScreenshots.push({ url, caption: '' });
            uploaded += 1;
          }
        }
        _renderAppMediaScreenshotsList();
        if (uploaded > 0) {
          if (window.showToast) window.showToast(`✅ ${uploaded} اسکرین‌شات آماده ثبت شد.`);
          if (window.hapticFeedback) window.hapticFeedback('success');
        }
      } catch (e) {
        const msg = e?.message ? ` (${e.message})` : '';
        _reportMediaUploadClientIssue('apps', e?.stack || e?.message || String(e));
        if (window.showToast) window.showToast(`❌ خطا در آپلود اسکرین‌شات${msg}`);
      } finally {
        if (ev?.target) ev.target.value = '';
      }
    },
    removeAppMediaScreenshot(idx) {
      _syncDraftAppMediaCaptionsFromDom();
      if (idx >= 0 && idx < _draftAppMediaScreenshots.length) {
        _draftAppMediaScreenshots.splice(idx, 1);
        _renderAppMediaScreenshotsList();
      }
    },
    applyAppMediaModal() {
      if (!currentMediaAppId) return;
      _syncDraftAppMediaCaptionsFromDom();
      const guideRaw = $('adminAppMediaGuideInput')?.value || '';
      const guide_steps = guideRaw.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
      const screenshots = _draftAppMediaScreenshots.filter(s => s.url).map(s => ({ url: s.url, caption: s.caption || '' }));
      if (!screenshots.length && !guide_steps.length) {
        delete adminAppMediaMap[currentMediaAppId];
      } else {
        adminAppMediaMap[currentMediaAppId] = { screenshots, guide_steps };
      }
      _syncAppMediaCountBadges();
      _markSettingsDirty();
      this.closeAppMediaModal();
      if (window.showToast) window.showToast('✅ ثبت شد؛ برای اعمال نهایی «ذخیره تنظیمات» را بزنید.');
      if (window.hapticFeedback) window.hapticFeedback('success');
    },
    addAdminTvDnsRow() {
      syncAdminTvDnsFromDom();
      currentAdminTvDnsList.push({ name: '', primary: '', secondary: '', doh: '', dot: '' });
      renderAdminTvDnsList();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    async resetAdminTvDnsToDefaults() {
      const ok = window.showConfirmModal
        ? await window.showConfirmModal({
            title: 'بازگردانی سرورهای DNS',
            message: 'آیا از بازگردانی لیست سرورهای DNS به لیست کامل پیش‌فرض (شامل Quad9، DoH، DoT و تمام ارائه‌دهندگان) اطمینان دارید؟',
            confirmText: 'بله، بازگردانی کن',
            isDanger: false,
          })
        : false;
      if (ok) {
        currentAdminTvDnsList = DEFAULT_TV_DNS_LIST.map(x => ({ ...x }));
        renderAdminTvDnsList();
        _markSettingsDirty();
        if (typeof showToast === 'function') {
          showToast('✅ لیست کامل سرورهای DNS پیش‌فرض (شامل Quad9 و DoH/DoT) بارگذاری شد.', 'success');
        }
        if (window.hapticFeedback) window.hapticFeedback('success');
      }
    },
    deleteAdminTvDnsRow(idx) {
      syncAdminTvDnsFromDom();
      if (idx >= 0 && idx < currentAdminTvDnsList.length) {
        currentAdminTvDnsList.splice(idx, 1);
        renderAdminTvDnsList();
        _markSettingsDirty();
        if (window.hapticFeedback) window.hapticFeedback('selection');
      }
    },
    toggleAppCard(btn) {
      const card = btn.closest('.admin-app-card') || btn.parentElement;
      const body = card?.querySelector('.admin-app-card-body');
      const chevron = btn.querySelector('.admin-app-card-chevron');
      if (body) {
        const isHidden = body.classList.contains('hidden');
        body.classList.toggle('hidden', !isHidden);
        if (chevron) {
          chevron.classList.toggle('rotate-180', isHidden);
        }
      }
    },
    updateAppCardVersionBadge(os, appId, ver) {
      const badge = $(`appCardVer_${os}_${appId}`);
      if (badge) {
        const clean = (ver || '').trim().replace(/^v/i, '');
        badge.textContent = clean ? `v${clean}` : '—';
      }
    },
    async openCardTemplateModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('cardTemplateModal');
      if (!modal) return;
      const curVal = $('settingCardTemplate')?.value || 'blubank';
      const isMin = curVal === 'minimal';
      const optBlu = $('cardTplOpt_blubank');
      const optMin = $('cardTplOpt_minimal');
      const chkBlu = $('cardTplCheck_blubank');
      const chkMin = $('cardTplCheck_minimal');
      if (optBlu && optMin) {
        optBlu.className = isMin ? 'p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 card-inset border-card-border hover:border-slate-500' : 'p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 bg-blue-600/15 border-blue-500 shadow-sm';
        optMin.className = isMin ? 'p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 bg-blue-600/15 border-blue-500 shadow-sm' : 'p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 card-inset border-card-border hover:border-slate-500';
        chkBlu?.classList.toggle('hidden', isMin);
        chkMin?.classList.toggle('hidden', !isMin);
      }
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    closeCardTemplateModal() {
      $('cardTemplateModal')?.classList.add('hidden');
    },
    selectCardTemplate(val, name) {
      const input = $('settingCardTemplate');
      if (input) input.value = val;
      if ($('settingCardTemplateLabel')) $('settingCardTemplateLabel').innerText = name;
      if ($('settingCardTemplateIcon')) {
        const isMin = val === 'minimal';
        $('settingCardTemplateIcon').innerHTML = isMin
          ? '<img src="/static/img/icons/receipt.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block align-middle" width="16" height="16" alt="" />'
          : '<img src="/static/img/icons/credit-card.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block align-middle" width="16" height="16" alt="" />';
      }
      this.closeCardTemplateModal();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    async openCardColorModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('cardColorModal');
      const list = $('cardColorList');
      if (!modal || !list) return;
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');

      const currentVal = $('settingBluBankColor')?.value || 'red';
      list.innerHTML = BLUBANK_COLOR_OPTIONS.map(c => `
        <div data-act="adminActions.selectCardColor" data-args="${escapeHtml(JSON.stringify([c.id, c.name, c.icon]))}" dir="rtl" class="p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 ${currentVal === c.id ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset hover:border-slate-500/50'}">
          <div class="flex items-center gap-2.5">
            <span class="text-base">${c.icon}</span>
            <div>
              <span class="text-xs font-bold ${currentVal === c.id ? 't-info' : 't-main'} block">${c.name}</span>
              <span class="text-[10px] t-muted block">${c.desc}</span>
            </div>
          </div>
          ${currentVal === c.id ? '<span class="w-5 h-5 rounded-full bg-cyan-500/20 text-cyan-400 border border-cyan-500/30 flex items-center justify-center shrink-0 shadow-sm"><img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3 h-3" width="12" height="12" alt="" /></span>' : ''}
        </div>
      `).join('');
    },
    closeCardColorModal() {
      $('cardColorModal')?.classList.add('hidden');
    },
    selectCardColor(val, name, icon) {
      const input = $('settingBluBankColor');
      if (input) input.value = val;
      if ($('settingBluBankColorLabel')) $('settingBluBankColorLabel').innerText = name;
      if ($('settingBluBankColorIcon')) $('settingBluBankColorIcon').innerText = icon;
      this.closeCardColorModal();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    async openTimezoneModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('timezoneModal');
      const list = $('timezoneList');
      if (!modal || !list) return;
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');

      const currentVal = $('settingAppTimezone')?.value || 'Asia/Tehran';
      const zones = [
        { id: 'Asia/Tehran', name: 'Asia/Tehran', flag: '🇮🇷' },
        { id: 'UTC', name: 'UTC', flag: '🌐' },
        { id: 'Europe/Berlin', name: 'Europe/Berlin', flag: '🇩🇪' },
        { id: 'Europe/London', name: 'Europe/London', flag: '🇬🇧' },
        { id: 'Europe/Paris', name: 'Europe/Paris', flag: '🇫🇷' },
        { id: 'Europe/Istanbul', name: 'Europe/Istanbul', flag: '🇹🇷' },
        { id: 'Asia/Dubai', name: 'Asia/Dubai', flag: '🇦🇪' },
        { id: 'Asia/Baku', name: 'Asia/Baku', flag: '🇦🇿' },
        { id: 'America/New_York', name: 'America/New_York', flag: '🇺🇸' },
        { id: 'America/Los_Angeles', name: 'America/Los_Angeles', flag: '🇺🇸' },
      ];

      list.innerHTML = zones.map(z => {
        const isSelected = currentVal === z.id;
        return `
          <div data-act="adminActions.selectTimezone" data-arg="${escapeHtml(z.id)}" dir="ltr" class="p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 mx-0.5 ${isSelected ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset border-card-border hover:border-slate-500/50'}">
            <div class="flex items-center gap-2.5">
              <span class="text-base">${typeof renderFlagHtml === 'function' ? renderFlagHtml(z.flag, 'w-5 h-3.5 inline-block rounded-xs shadow-xs object-cover align-middle') : z.flag}</span>
              <span class="text-xs font-sans num-bidi font-bold ${isSelected ? 'text-blue-600 dark:text-blue-400 font-black' : 't-main'}">${z.name}</span>
            </div>
            ${isSelected ? '<span class="w-5 h-5 rounded-full bg-blue-500/20 text-blue-400 border border-blue-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
          </div>
        `;
      }).join('');
    },
    closeTimezoneModal() {
      $('timezoneModal')?.classList.add('hidden');
    },
    selectTimezone(val) {
      const input = $('settingAppTimezone');
      if (input) input.value = val;
      const display = $('settingAppTimezoneDisplay');
      if (display) display.innerText = val;
      this.closeTimezoneModal();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    async _ensureAdminInternalSquads() {
      const existing = window._adminInternalSquads || [];
      if (existing.length) return existing;
      if (window._adminInternalSquadsPromise) {
        return window._adminInternalSquadsPromise;
      }
      if (window.api && window.api.getAdminRemnawaveSquads) {
        window._adminInternalSquadsPromise = window.api.getAdminRemnawaveSquads()
          .then(res => {
            if (res && res.ok && Array.isArray(res.squads)) {
              window._adminInternalSquads = res.squads;
              return res.squads;
            }
            return [];
          })
          .catch(e => {
            console.error('Failed to load squads', e);
            return [];
          })
          .finally(() => {
            window._adminInternalSquadsPromise = null;
          });
        return window._adminInternalSquadsPromise;
      }
      return [];
    },
    _parseAllowedSquadList(rawVal) {
      return String(rawVal || '')
        .split(/[\s,;]+/)
        .map(s => s.trim())
        .filter((v, i, a) => Boolean(v) && a.indexOf(v) === i);
    },
    async openDefaultSquadPickerModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('defaultSquadPickerModal');
      const list = $('defaultSquadPickerList');
      const title = $('defaultSquadPickerTitle');
      if (!modal || !list) return;
      if (title) title.innerText = 'اسکواد پیش‌فرض فروشگاه و تست';
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');

      const currentVal = $('settingDefaultSquadUuid')?.value || '';
      list.innerHTML = '<div class="p-4 text-center t-muted text-xs">در حال بارگذاری اسکوادها...</div>';

      const squads = await this._ensureAdminInternalSquads();

      let html = `
        <div data-act="adminActions.selectDefaultSquad" data-args='["", "انتخاب کنید"]' dir="ltr" class="p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 ${currentVal === '' ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset border-card-border hover:border-slate-500/50'}">
          <div class="flex items-center gap-2.5 min-w-0">
            <img src="/static/img/icons/nodes.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 opacity-60" width="16" height="16" alt="" />
            <div>
              <span class="text-xs font-bold ${currentVal === '' ? 't-info' : 't-main'} block">None / انتخاب کنید</span>
              <span class="text-[10px] t-muted block">بدون تعیین اسکواد اختصاصی پیش‌فرض</span>
            </div>
          </div>
          ${currentVal === '' ? '<span class="w-5 h-5 rounded-full bg-blue-500/20 text-blue-400 border border-blue-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
        </div>
      `;

      squads.forEach(sq => {
        const uuid = sq.uuid || sq.id;
        const name = sq.name || uuid;
        const isSelected = currentVal === uuid;
        html += `
          <div data-squad-uuid="${escapeHtml(uuid)}" data-squad-name="${escapeHtml(name)}" dir="ltr" class="btn-pick-default-squad p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 ${isSelected ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset border-card-border hover:border-slate-500/50'}">
            <div class="flex items-center gap-2.5 min-w-0">
              <img src="/static/img/icons/nodes.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 text-cyan-400" width="16" height="16" alt="" />
              <span class="text-xs font-sans font-bold ${isSelected ? 't-info' : 't-main'} truncate block">${escapeHtml(name)}</span>
            </div>
            ${isSelected ? '<span class="w-5 h-5 rounded-full bg-blue-500/20 text-blue-400 border border-blue-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
          </div>
        `;
      });

      list.innerHTML = html;
      if (typeof window.delegateClick === 'function') {
        window.delegateClick(list, '.btn-pick-default-squad', el => {
          window.adminActions.selectDefaultSquad(el.dataset.squadUuid || '', el.dataset.squadName || '');
        });
      }
    },
    async openCustomPlanSquadsPickerModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('defaultSquadPickerModal');
      const list = $('defaultSquadPickerList');
      const title = $('defaultSquadPickerTitle');
      if (!modal || !list) return;
      if (title) title.innerText = 'اسکواد مجاز بسته اختصاصی';
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');

      const selectedList = this._parseAllowedSquadList($('settingCustomPlanAllowedSquads')?.value || '');
      const currentVal = selectedList[0] || '';
      list.innerHTML = '<div class="p-4 text-center t-muted text-xs">در حال بارگذاری اسکوادها...</div>';

      const squads = await this._ensureAdminInternalSquads();
      let html = `
        <div data-squad-uuid="" data-squad-name="همه کاربران (بدون محدودیت اسکواد)" dir="ltr" class="btn-pick-custom-squad p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 ${currentVal === '' ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset border-card-border hover:border-slate-500/50'}">
          <div class="flex items-center gap-2.5 min-w-0">
            <img src="/static/img/icons/nodes.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 opacity-60" width="16" height="16" alt="" />
            <div>
              <span class="text-xs font-bold ${currentVal === '' ? 't-info' : 't-main'} block">همه کاربران (بدون محدودیت اسکواد)</span>
              <span class="text-[10px] t-muted block">نمایش بخش بسته اختصاصی برای همه کاربران</span>
            </div>
          </div>
          ${currentVal === '' ? '<span class="w-5 h-5 rounded-full bg-blue-500/20 text-blue-400 border border-blue-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
        </div>
      `;

      if (!squads.length) {
        html += '<div class="p-4 text-center t-muted text-xs">اسکوادی در پنل یافت نشد.</div>';
      }
      squads.forEach(sq => {
        const uuid = String(sq.uuid || sq.id || '').trim();
        const name = sq.name || uuid;
        const isSelected = selectedList.some(item => item.toLowerCase() === uuid.toLowerCase());
        html += `
          <div data-squad-uuid="${escapeHtml(uuid)}" data-squad-name="${escapeHtml(name)}" dir="ltr" class="btn-pick-custom-squad p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-3 ${isSelected ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset border-card-border hover:border-slate-500/50'}">
            <div class="flex items-center gap-2.5 min-w-0">
              <img src="/static/img/icons/nodes.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 text-cyan-400" width="16" height="16" alt="" />
              <span class="text-xs font-sans font-bold ${isSelected ? 't-info' : 't-main'} truncate block">${escapeHtml(name)}</span>
            </div>
            ${isSelected ? '<span class="w-5 h-5 rounded-full bg-blue-500/20 text-blue-400 border border-blue-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
          </div>
        `;
      });

      list.innerHTML = html;
      if (typeof window.delegateClick === 'function') {
        window.delegateClick(list, '.btn-pick-custom-squad', el => {
          this.selectCustomPlanAllowedSquad(el.dataset.squadUuid || '', el.dataset.squadName || '');
        });
      }
    },
    selectCustomPlanAllowedSquad(uuid, name) {
      const input = $('settingCustomPlanAllowedSquads');
      if (input) input.value = uuid;
      const lbl = $('settingCustomPlanAllowedSquadsLabel');
      if (lbl) lbl.innerText = uuid ? (name || uuid) : 'همه کاربران (بدون محدودیت اسکواد)';
      this.closeDefaultSquadPickerModal();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    async updateCustomPlanSquadsDisplay(rawVal) {
      const lbl = $('settingCustomPlanAllowedSquadsLabel');
      if (!lbl) return;
      const items = this._parseAllowedSquadList(rawVal);
      if (!items.length) {
        lbl.innerText = 'همه کاربران (بدون محدودیت اسکواد)';
        return;
      }
      const squads = await this._ensureAdminInternalSquads();
      const names = items.map(uid => {
        const match = squads.find(s => String(s.uuid || s.id || '').trim().toLowerCase() === uid.toLowerCase());
        return match ? (match.name || uid) : 'اسکواد انتخاب‌شده';
      });
      lbl.innerText = names.join('، ');
    },
    closeDefaultSquadPickerModal() {
      $('defaultSquadPickerModal')?.classList.add('hidden');
    },
    selectDefaultSquad(uuid, name) {
      const input = $('settingDefaultSquadUuid');
      if (input) input.value = uuid;
      if ($('settingDefaultSquadLabel')) $('settingDefaultSquadLabel').innerText = uuid ? name : 'انتخاب کنید';
      this.closeDefaultSquadPickerModal();
      _markSettingsDirty();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },
    async updateDefaultSquadDisplay(uuid) {
      if (!uuid) {
        if ($('settingDefaultSquadLabel')) $('settingDefaultSquadLabel').innerText = 'انتخاب کنید';
        return;
      }
      const squads = await this._ensureAdminInternalSquads();
      const match = squads.find(s => (s.uuid || s.id) === uuid);
      if ($('settingDefaultSquadLabel')) {
        $('settingDefaultSquadLabel').innerText = match ? (match.name || match.uuid) : 'انتخاب کنید';
      }
    },
    resetBirthdayTemplate() {
      const el = $('settingBirthdayMessage');
      if (el) el.value = DEFAULT_BIRTHDAY_TEMPLATE;
      if (window.showToast) window.showToast('متن پیش‌فرض بارگذاری شد.', 'info');
    },
    insertBirthdayTag(tag) {
      const el = $('settingBirthdayMessage');
      if (!el) return;
      const start = el.selectionStart ?? el.value.length;
      const end = el.selectionEnd ?? el.value.length;
      el.value = el.value.substring(0, start) + tag + el.value.substring(end);
      el.focus();
      el.selectionStart = el.selectionEnd = start + tag.length;
    },

    toggleSettingsBox(targetId) {
      if (!targetId) return;
      const targetBody = $(targetId);
      if (!targetBody) return;
      const isHidden = targetBody.classList.contains('hidden');
      const box = targetBody.closest('.settings-box, .node-card');
      const chevron = box ? box.querySelector('.settings-box-chevron, .node-chevron') : null;
      if (isHidden) {
        targetBody.classList.remove('hidden');
        chevron?.classList.add('rotate-180');
      } else {
        targetBody.classList.add('hidden');
        chevron?.classList.remove('rotate-180');
      }
      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    toggleNodeBox(targetId) {
      this.toggleSettingsBox(targetId);
    },

    switchSettingsSubtab(group) {
      _activeSettingsSubtab = group || 'general';
      const searchEl = $('adminSettingsSearchInput');
      if (searchEl && searchEl.value) {
        searchEl.value = '';
      }
      _syncSettingsSubtabButtons();
      _applyAdminSettingsVisibility();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    filterAdminSettings() {
      _applyAdminSettingsVisibility();
    },

    clearAdminSettingsSearch() {
      const searchEl = $('adminSettingsSearchInput');
      if (searchEl) {
        searchEl.value = '';
        searchEl.focus();
      }
      _applyAdminSettingsVisibility();
      if (window.hapticFeedback) window.hapticFeedback('light');
    },

    async testAdminTopic(kind, inputId) {
      const rawVal = $(inputId)?.value || '';
      const numMatch = String(rawVal).match(/\d+/);
      const parsedId = numMatch ? numMatch[0] : null;
      const btn = $(inputId)?.parentElement?.querySelector?.('[data-act="adminActions.testAdminTopic"]');
      if (btn) btn.disabled = true;
      try {
        const res = await window.api.testAdminTopic(kind, parsedId);
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ ${res.message || 'پیام تست ارسال شد.'}`, 'success');
          if (window.hapticFeedback) window.hapticFeedback('success');
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ارسال پیام تست'}`, 'warning');
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('❌ خطای شبکه در تست ارسال به تاپیک');
      } finally {
        if (btn) btn.disabled = false;
      }
    },

    updateLogoPreview(url) {
      const img = $('adminStoreLogoImg');
      const empty = $('adminStoreLogoEmpty');
      const delBtn = $('adminDeleteLogoBtn');
      let cleanUrl = (url || '').trim();
      if (cleanUrl) {
        if (!cleanUrl.startsWith('http://') && !cleanUrl.startsWith('https://') && !cleanUrl.startsWith('/')) {
          cleanUrl = '/' + cleanUrl;
        }
        if (img) {
          img.onerror = () => {
            img.classList.add('hidden');
            if (empty) empty.classList.remove('hidden');
          };
          img.onload = () => {
            img.classList.remove('hidden');
            if (empty) empty.classList.add('hidden');
          };
          img.src = cleanUrl;
        }
        if (delBtn) delBtn.classList.remove('hidden');
      } else {
        if (img) {
          img.src = '';
          img.classList.add('hidden');
        }
        if (empty) empty.classList.remove('hidden');
        if (delBtn) delBtn.classList.add('hidden');
      }
    },

    async uploadStoreLogoFile(event) {
      const file = event.target.files?.[0];
      if (!file) return;
      if (file.size > 5 * 1024 * 1024) {
        showToast('⚠️ حداکثر حجم فایل لوگو 5 مگابایت است.');
        return;
      }
      const reader = new FileReader();
      reader.onload = async (e) => {
        const base64Data = e.target.result;
        try {
          if (window.showToast) window.showToast('در حال آپلود لوگوی فروشگاه...');
          const res = await window.api.uploadStoreLogo(base64Data);
          if (res && res.ok && res.logo_url) {
            const urlInp = $('settingStoreLogoUrl');
            if (urlInp) urlInp.value = res.logo_url;
            window.adminActions.updateLogoPreview(res.logo_url);
            if (window.showToast) window.showToast('✅ لوگوی فروشگاه با موفقیت بارگذاری و ذخیره شد.');
            if (window.hapticFeedback) window.hapticFeedback('success');
          } else {
            showToast(`❌ ${res?.error || 'خطا در بارگذاری لوگو'}`);
          }
        } catch (err) {
          showToast('❌ خطا در ارتباط با سرور هنگام آپلود لوگو.');
        }
      };
      reader.readAsDataURL(file);
    },

    clearStoreLogo() {
      const urlInp = $('settingStoreLogoUrl');
      if (urlInp) urlInp.value = '';
      window.adminActions.updateLogoPreview('');
      const fileInp = $('settingLogoFileInput');
      if (fileInp) fileInp.value = '';
      if (window.showToast) window.showToast('لوگو پاک شد. جهت اعمال دکمه ذخیره تنظیمات را بزنید.');
    },

// --- Campaign Detail & Financial Analysis Modal ---
    async openCampaignDetailModal(id) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const campaigns = window._adminCampaignsData || [];
      const c = campaigns.find(item => item.id === id);
      if (!c) return;

      const modal = $('campaignDetailModal');
      const titleEl = $('campaignDetailTitle');
      const linkEl = $('campaignDetailLink');
      const copyBtn = $('campaignDetailCopyBtn');
      const costEl = $('campaignDetailCost');
      const revEl = $('campaignDetailRevenue');
      const profEl = $('campaignDetailProfit');
      const roiEl = $('campaignDetailRoi');
      const usersEl = $('campaignDetailUsers');
      const buyersEl = $('campaignDetailBuyers');

      if (titleEl) titleEl.innerText = `تحلیل کمپین: ${c.name}`;
      const link = c._resolvedLink || c.deep_link || '';
      if (linkEl) linkEl.innerText = link;

      if (copyBtn) {
        copyBtn.onclick = () => window.adminActions.copyCampaignLink(link);
      }

      const cost = Number(c.cost || 0);
      const rev = Number(c.total_revenue || 0);
      const profit = rev - cost;
      const convRate = c.users_count > 0 ? ((c.buyers_count / c.users_count) * 100).toFixed(1) : '0';

      if (costEl) costEl.innerText = cost > 0 ? `${formatNumber(cost)} تومان` : '0 تومان (بدون هزینه)';
      if (revEl) revEl.innerText = `${formatNumber(rev)} تومان`;
      if (profEl) {
        const sign = profit > 0 ? '+' : (profit < 0 ? '-' : '');
        const absFmt = formatNumber(Math.abs(profit));
        profEl.innerHTML = `<span dir="ltr">${sign}${absFmt}</span> <span class="text-[11px] font-sans">تومان</span>`;
        profEl.className = profit > 0 ? 't-success font-sans num-bidi text-sm block' : (profit < 0 ? 't-danger font-sans num-bidi text-sm block' : 't-main font-sans num-bidi text-sm block');
      }
      if (roiEl) {
        const roiText = c.roi !== null && c.roi !== undefined ? `${c.roi > 0 ? '+' : ''}${toEnglishDigits(c.roi)}%` : '—';
        roiEl.innerText = roiText;
        roiEl.className = c.roi !== null && c.roi > 0 ? 't-success font-sans num-bidi text-sm block' : (c.roi !== null && c.roi < 0 ? 't-danger font-sans num-bidi text-sm block' : 't-muted font-sans num-bidi text-sm block');
      }
      if (usersEl) usersEl.innerHTML = `${formatNumber(c.users_count)} <span class="font-sans text-[11px]">نفر</span>`;
      if (buyersEl) {
        const enRate = toEnglishDigits(convRate);
        buyersEl.innerHTML = `${formatNumber(c.buyers_count)} <span class="font-sans text-[11px]">نفر</span> <span dir="ltr" class="font-sans num-bidi text-xs">(${enRate}%)</span>`;
      }

      if (modal) modal.classList.remove('hidden');
    },

    closeCampaignDetailModal() {
      const modal = $('campaignDetailModal');
      if (modal) modal.classList.add('hidden');
    },

    // --- Ad Campaigns & Deep-link Tracking Actions ---
    async openCreateCampaignModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const modal = $('createCampaignModal');
      if (!modal) return;
      const n = $('campaignNameInput');
      const c = $('campaignCodeInput');
      const co = $('campaignCostInput');
      if (n) n.value = '';
      if (c) c.value = '';
      if (co) co.value = '';
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    closeCreateCampaignModal() {
      const modal = $('createCampaignModal');
      if (modal) modal.classList.add('hidden');
    },

    async submitCreateCampaign(e) {
      if (e) e.preventDefault();
      const name = $('campaignNameInput')?.value?.trim();
      const code = $('campaignCodeInput')?.value?.trim().toLowerCase();
      const cost = parseInt($('campaignCostInput')?.value || '0', 10);

      if (!name || !code) {
        if (window.showToast) window.showToast('⚠️ نام و شناسه کمپین الزامی است.');
        return;
      }

      const submitBtn = $('createCampaignSubmitBtn');
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerText = 'در حال ساخت...';
      }

      try {
        const res = await window.api.createAdminCampaign({ name, code, cost });
        if (res && res.ok) {
          if (window.showToast) window.showToast('✅ کمپین و لینک با موفقیت ایجاد شد.');
          if (window.hapticFeedback) window.hapticFeedback('success');
          this.closeCreateCampaignModal();
          this.fetchAdminCampaigns();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ساخت کمپین'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (err) {
        if (window.showToast) window.showToast('خطای شبکه در ارتباط با سرور.');
      } finally {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.innerText = 'ساخت لینک';
        }
      }
    },

    async openDeleteCampaignModal(id, name = '', code = '') {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const campaigns = window._adminCampaignsData || [];
      const found = campaigns.find(item => item.id === id);
      const resolvedName = name || found?.name || 'کمپین انتخابی';
      const resolvedCode = code || found?.code || '';

      this._pendingDeleteCampaignId = id;
      const nameEl = $('deleteCampaignModalName');
      const codeEl = $('deleteCampaignModalCode');
      if (nameEl) nameEl.innerText = resolvedName;
      if (codeEl) {
        if (resolvedCode) {
          codeEl.innerText = `ad_${resolvedCode}`;
          codeEl.classList.remove('hidden');
        } else {
          codeEl.innerText = '';
          codeEl.classList.add('hidden');
        }
      }
      const modal = $('deleteCampaignModal');
      if (modal) modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    closeDeleteCampaignModal() {
      const modal = $('deleteCampaignModal');
      if (modal) modal.classList.add('hidden');
      this._pendingDeleteCampaignId = null;
    },

    async executeDeleteCampaign() {
      const id = this._pendingDeleteCampaignId;
      if (!id) return;
      const btn = $('confirmDeleteCampaignBtn');
      const prevHtml = btn ? btn.innerHTML : '';
      if (btn) {
        btn.disabled = true;
        btn.innerText = 'در حال حذف...';
      }
      try {
        const res = await window.api.deleteAdminCampaign(id);
        if (res && res.ok) {
          if (window.showToast) window.showToast('🗑 کمپین با موفقیت حذف شد.');
          if (window.hapticFeedback) window.hapticFeedback('success');
          this.closeDeleteCampaignModal();
          this.fetchAdminCampaigns();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در حذف کمپین'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (err) {
        if (window.showToast) window.showToast('خطای شبکه در حذف کمپین.');
      } finally {
        if (btn) {
          btn.disabled = false;
          btn.innerHTML = prevHtml;
        }
      }
    },

    deleteCampaign(id, name, code = '') {
      this.openDeleteCampaignModal(id, name, code);
    },

    async copyCampaignLink(deepLink) {
      if (!deepLink) return;
      let finalLink = deepLink;
      const botUser = window.botUsername || window.Telegram?.WebApp?.initDataUnsafe?.bot?.username || '';
      if (botUser && finalLink.includes('t.me/?start=')) {
        finalLink = finalLink.replace('t.me/?start=', `t.me/${botUser}?start=`);
      }
      if (!finalLink.startsWith('https://') && !finalLink.startsWith('http://')) {
        finalLink = 'https://' + finalLink;
      }
      const copyFn = typeof copyToClipboard === 'function' ? copyToClipboard : window.copyToClipboard;
      const ok = copyFn ? await copyFn(finalLink, '📋 لینک تبلیغاتی کپی شد: ' + finalLink) : false;
      if (!ok && typeof showToast === 'function') {
        showToast('🔗 لینک تبلیغاتی: ' + finalLink, 'info', 5000);
      }
    },

    async fetchAdminCampaigns() {
      const container = $('adminCampaignsList');
      if (!container) return;

      container.innerHTML = `
        <div class="p-6 rounded-2xl bg-transparent border border-card-border text-center text-xs t-muted">
          در حال بارگذاری لیست کمپین‌ها...
        </div>
      `;

      try {
        const res = await window.api.getAdminCampaigns();
        if (!res || !res.ok) {
          container.innerHTML = '<div class="p-6 text-center text-xs t-danger">خطا در بارگذاری لیست کمپین‌ها</div>';
          return;
        }

        if (res.bot_username) window.botUsername = res.bot_username;
        const botUser = window.botUsername || window.Telegram?.WebApp?.initDataUnsafe?.bot?.username || '';
        const campaigns = res.campaigns || [];
        if (campaigns.length === 0) {
          container.innerHTML = `
            <div class="p-8 rounded-2xl card-inset border border-card-border text-center space-y-2">
              <div class="w-12 h-12 mx-auto rounded-2xl bg-amber-500/10 border border-amber-500/20 t-warn flex items-center justify-center">
                <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5.882V19.24a1.76 1.76 0 01-3.417.592l-2.147-6.15M18 13a3 3 0 100-6M5.436 13.683A4.001 4.001 0 017 6h1.832c4.1 0 7.625-1.234 9.168-3v14c-1.543-1.766-5.067-3-9.168-3H7a3.988 3.988 0 01-1.564-.317z"/></svg>
              </div>
              <p class="text-xs t-main font-bold">هنوز هیچ کمپین یا لینکی ساخته نشده است</p>
              <p class="text-[11px] t-muted">با ساخت اولین لینک تبلیغاتی، می‌توانید ورودی‌ها و خرید کاربران از کانال‌ها و افراد مختلف را ردیابی کنید.</p>
            </div>
          `;
          return;
        }

        window._adminCampaignsData = campaigns;
        container.innerHTML = campaigns.map(c => {
          let link = c.deep_link || '';
          if (botUser && link.includes('t.me/?start=')) {
            link = link.replace('t.me/?start=', `t.me/${botUser}?start=`);
          }
          if (!link.startsWith('https://') && !link.startsWith('http://')) {
            link = 'https://' + link;
          }
          c._resolvedLink = link;
          const roiText = c.roi !== null && c.roi !== undefined ? `${c.roi > 0 ? '+' : ''}${c.roi}%` : null;
          const roiColor = c.roi !== null && c.roi > 0 ? 't-success' : (c.roi !== null && c.roi < 0 ? 't-danger' : 't-muted');

          return `
            <div class="card p-3.5 rounded-2xl border border-card-border space-y-3 transition hover:border-cyan-500/40">
              <!-- Top Row: Name & Action Icons -->
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-2 min-w-0">
                  <div class="w-8 h-8 rounded-xl bg-amber-500/15 border border-amber-500/30 t-warn flex items-center justify-center flex-shrink-0">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5.882V19.24a1.76 1.76 0 01-3.417.592l-2.147-6.15M18 13a3 3 0 100-6M5.436 13.683A4.001 4.001 0 017 6h1.832c4.1 0 7.625-1.234 9.168-3v14c-1.543-1.766-5.067-3-9.168-3H7a3.988 3.988 0 01-1.564-.317z"/></svg>
                  </div>
                  <div class="min-w-0">
                    <div class="flex items-center gap-1.5">
                      <b class="text-xs t-main truncate">${escapeHtml(c.name)}</b>
                      ${roiText ? `<span class="px-1.5 py-0.5 rounded text-[9px] font-sans num-bidi ${roiColor} card-inset border border-card-border" dir="ltr">${roiText}</span>` : ''}
                    </div>
                    <span class="text-[10px] font-sans num-bidi t-accent dir-ltr block mt-0.5">ad_${escapeHtml(c.code)}</span>
                  </div>
                </div>
                <div class="flex items-center gap-2 flex-shrink-0">
                  <!-- Copy Link Icon Button -->
                  <button type="button" data-link="${escapeHtml(link)}" class="btn-copy-campaign-link hit-area-expand w-8 h-8 min-w-[32px] min-h-[32px] bg-transparent hover:bg-cyan-500/10 t-accent border border-cyan-500/40 rounded-xl flex items-center justify-center transition active:scale-95 shadow-sm" title="کپی لینک اختصاصی" aria-label="کپی لینک اختصاصی">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"/></svg>
                  </button>
                  <!-- Details / Modal Icon Button -->
                  <button type="button" data-act="adminActions.openCampaignDetailModal" data-args="[${Number(c.id)}]" class="hit-area-expand w-8 h-8 min-w-[32px] min-h-[32px] bg-transparent hover:bg-blue-500/10 t-info border border-blue-500/40 rounded-xl flex items-center justify-center transition active:scale-95 shadow-sm" title="جزئیات و تحلیل مالی" aria-label="جزئیات و تحلیل مالی">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/></svg>
                  </button>
                  <!-- Delete Campaign Button -->
                  <button type="button" data-id="${c.id}" data-name="${escapeHtml(c.name)}" data-code="${escapeHtml(c.code || '')}" class="btn-delete-campaign hit-area-expand w-8 h-8 min-w-[32px] min-h-[32px] bg-transparent hover:bg-rose-500/10 t-danger border border-rose-500/40 rounded-xl flex items-center justify-center transition active:scale-95 shadow-sm" title="حذف کمپین" aria-label="حذف کمپین">
                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/></svg>
                  </button>
                </div>
              </div>

              <!-- Stats Grid: 4 symmetric boxes including Cost -->
              <div class="grid grid-cols-4 gap-1.5 sm:gap-2 pt-1 border-t border-card-border text-center">
                <div class="p-1.5 sm:p-2 rounded-xl card-inset">
                  <span class="text-[10px] t-muted block mb-0.5 whitespace-nowrap">ورودی</span>
                  <b class="text-xs font-sans num-bidi t-main">${formatNumber(c.users_count)}</b>
                </div>
                <div class="p-1.5 sm:p-2 rounded-xl card-inset">
                  <span class="text-[10px] t-muted block mb-0.5 whitespace-nowrap">خریداران</span>
                  <b class="text-xs font-sans num-bidi text-cyan-600 dark:text-cyan-300">${formatNumber(c.buyers_count)}</b>
                </div>
                <div class="p-1.5 sm:p-2 rounded-xl card-inset">
                  <span class="text-[10px] t-muted block mb-0.5 whitespace-nowrap">درآمد فروش</span>
                  <b class="text-xs font-sans num-bidi t-success">${formatNumber(c.total_revenue)}</b>
                </div>
                <div class="p-1.5 sm:p-2 rounded-xl card-inset">
                  <span class="text-[10px] t-muted block mb-0.5 whitespace-nowrap">هزینه تبلیغ</span>
                  <b class="text-xs font-sans num-bidi text-amber-600 dark:text-amber-300">${c.cost ? formatNumber(c.cost) : '0'}</b>
                </div>
              </div>
            </div>
          `;
        }).join('');
      } catch (e) {
        container.innerHTML = '<div class="p-6 text-center text-xs t-danger">خطای شبکه در بارگذاری کمپین‌ها</div>';
      }
    },

    async openCreateGiveawayModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const curType = $('gwModalPrizeType')?.value || 'spin_ticket';
      const labels = {
        spin_ticket: 'بلیت گردونه شانس',
        wallet_credit: 'شارژ کیف پول (تومان)',
      };
      if ($('gwModalPrizeTypeDisplay')) {
        $('gwModalPrizeTypeDisplay').textContent = labels[curType] || labels.spin_ticket;
      }
      $('createGiveawayModal')?.classList.remove('hidden');
      $('gwModalTitle')?.focus();
      window.hapticFeedback?.('selection');
    },

    closeCreateGiveawayModal() {
      $('createGiveawayModal')?.classList.add('hidden');
    },

    async openGiveawayPrizeTypeModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const cur = $('gwModalPrizeType')?.value || 'spin_ticket';
      document.querySelectorAll('#giveawayPrizeTypeList [data-gw-prize-opt]').forEach(btn => {
        const active = btn.getAttribute('data-gw-prize-opt') === cur;
        btn.classList.toggle('border-cyan-500', active);
        btn.classList.toggle('border-card-border', !active);
        btn.querySelector('.gw-prize-check')?.classList.toggle('hidden', !active);
      });
      $('giveawayPrizeTypeModal')?.classList.remove('hidden');
      window.hapticFeedback?.('selection');
    },

    closeGiveawayPrizeTypeModal() {
      $('giveawayPrizeTypeModal')?.classList.add('hidden');
    },

    selectGiveawayPrizeType(val) {
      const labels = {
        spin_ticket: 'بلیت گردونه شانس',
        wallet_credit: 'شارژ کیف پول (تومان)',
      };
      const norm = Object.prototype.hasOwnProperty.call(labels, val) ? val : 'spin_ticket';
      if ($('gwModalPrizeType')) $('gwModalPrizeType').value = norm;
      if ($('gwModalPrizeTypeDisplay')) $('gwModalPrizeTypeDisplay').textContent = labels[norm];
      this.closeGiveawayPrizeTypeModal();
      window.hapticFeedback?.('selection');
    },

    async submitCreateGiveaway() {
      const title = ($('gwModalTitle')?.value || '').trim();
      const prize_type = $('gwModalPrizeType')?.value || 'spin_ticket';
      const prize_value = parseInt($('gwModalPrizeValue')?.value || '1', 10) || 1;
      const max_winners = parseInt($('gwModalWinners')?.value || '1', 10) || 1;
      const duration_hours = parseFloat($('gwModalHours')?.value || '24') || 24;
      const btn = $('gwModalSubmitBtn');
      if (title.length < 2) {
        window.showToast?.('⚠️ لطفاً عنوان قرعه‌کشی را وارد کنید.');
        return;
      }
      if (btn) btn.disabled = true;
      try {
        const res = await window.api.createAdminGiveaway({
          title, prize_type, prize_value, max_winners, duration_hours,
        });
        if (res && res.ok) {
          this.closeCreateGiveawayModal();
          if ($('gwModalTitle')) $('gwModalTitle').value = '';
          window.showToast?.('🎁 قرعه‌کشی زمان‌دار ایجاد شد.', 'success');
          window.hapticFeedback?.('success');
          await this.fetchAdminGiveaways();
        } else {
          window.showToast?.(`⚠️ ${res?.message || res?.error || 'خطا در ایجاد قرعه‌کشی'}`);
        }
      } catch (_) {
        window.showToast?.('❌ خطای شبکه در ساخت قرعه‌کشی');
      } finally {
        if (btn) btn.disabled = false;
      }
    },

    async drawGiveawayNow(id) {
      const res = await window.api.drawAdminGiveaway(id);
      if (res && res.ok) {
        const winCnt = Array.isArray(res.winners) ? res.winners.length : 0;
        window.showToast?.(`🎉 قرعه‌کشی انجام شد (${winCnt} برنده).`, 'success');
        await this.fetchAdminGiveaways();
      } else {
        window.showToast?.(`⚠️ ${res?.message || 'خطا در قرعه‌کشی'}`);
      }
    },

    async cancelGiveaway(id) {
      const res = await window.api.cancelAdminGiveaway(id);
      if (res && res.ok) {
        window.showToast?.('قرعه‌کشی لغو شد.');
        await this.fetchAdminGiveaways();
      } else {
        window.showToast?.(`⚠️ ${res?.message || 'خطا در لغو'}`);
      }
    },

    async deleteGiveaway(id) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const numId = Number(id);
      if (!numId) return;
      _pendingDeleteGiveawayId = numId;
      const item = _cachedGiveawaysById.get(numId);
      const titleEl = $('deleteGiveawayModalTitle');
      const metaEl = $('deleteGiveawayModalMeta');
      if (titleEl) titleEl.textContent = item?.title || `قرعه‌کشی #${numId}`;
      if (metaEl) {
        if (item) {
          const prizeTxt = item.prize_type === 'wallet_credit'
            ? `${formatNumber(item.prize_value)} تومان`
            : `${item.prize_value} بلیت گردونه`;
          metaEl.textContent = `${prizeTxt} · ${Number(item.entries_count || 0)} شرکت‌کننده`;
        } else {
          metaEl.textContent = 'حذف دائمی اطلاعات و لیست برندگان';
        }
      }
      $('deleteGiveawayModal')?.classList.remove('hidden');
      window.hapticFeedback?.('selection');
    },

    closeDeleteGiveawayModal() {
      _pendingDeleteGiveawayId = null;
      $('deleteGiveawayModal')?.classList.add('hidden');
    },

    async executeDeleteGiveaway() {
      const gid = Number(_pendingDeleteGiveawayId);
      if (!gid) return;
      const btn = $('confirmDeleteGiveawayBtn');
      const prevHtml = btn ? btn.innerHTML : '';
      if (btn) {
        btn.disabled = true;
        btn.textContent = 'در حال حذف...';
      }
      try {
        const res = await window.api.deleteAdminGiveaway(gid);
        if (res && res.ok) {
          this.closeDeleteGiveawayModal();
          window.showToast?.('🗑 قرعه‌کشی با موفقیت حذف شد.', 'success');
          window.hapticFeedback?.('success');
          await this.fetchAdminGiveaways();
        } else {
          window.showToast?.(`⚠️ ${res?.message || 'خطا در حذف قرعه‌کشی'}`);
          window.hapticFeedback?.('error');
        }
      } catch (_) {
        window.showToast?.('❌ خطای شبکه در حذف قرعه‌کشی');
      } finally {
        if (btn) {
          btn.disabled = false;
          btn.innerHTML = prevHtml;
        }
      }
    },

    async fetchAdminGiveaways() {
      const listEl = $('adminGiveawaysList');
      if (!listEl) return;
      try {
        const res = await window.api.getAdminGiveaways();
        if (!res || !res.ok) {
          listEl.innerHTML = '<div class="p-4 text-center text-xs t-danger">خطا در بارگذاری قرعه‌کشی‌ها</div>';
          return;
        }
        const items = res.giveaways || [];
        _cachedGiveawaysById = new Map(items.map(item => [Number(item.id), item]));
        if (!items.length) {
          listEl.innerHTML = '<div class="p-4 rounded-xl card-inset border border-card-border text-center text-xs t-muted">هنوز قرعه‌کشی زمان‌داری تعریف نشده است.</div>';
          return;
        }
        const statusBadge = (st) => {
          if (st === 'completed') return '<span class="badge badge-success">پایان‌یافته</span>';
          if (st === 'cancelled') return '<span class="badge badge-danger">لغو شده</span>';
          return '<span class="badge badge-warn">در حال ثبت‌نام</span>';
        };
        listEl.innerHTML = items.map((g) => {
          const prizeTxt = g.prize_type === 'wallet_credit'
            ? `${formatNumber(g.prize_value)} تومان`
            : `${g.prize_value} بلیت گردونه`;
          const winnersHtml = Array.isArray(g.winners) && g.winners.length
            ? `<div class="pt-2 border-t border-card-border space-y-1.5">
                <div class="text-[11px] font-bold t-success flex items-center gap-1.5">${typeof window.uiIcon === 'function' ? window.uiIcon('trophy', 'w-4 h-4 shrink-0') : '🏆'}<span>لیست برندگان قرعه‌کشی:</span></div>
                <div class="space-y-1">${g.winners.map((w, idx) => {
                  const medalKeys = ['medal_gold', 'medal_silver', 'medal_bronze'];
                  const badge = idx < 3 && typeof window.uiIcon === 'function'
                    ? window.uiIcon(medalKeys[idx], 'w-4 h-4 shrink-0')
                    : `#${idx + 1}`;
                  const wName = escapeHtml(String(w.name || `User ${w.telegram_id || ''}`));
                  const rawUname = String(w.username || '').replace(/^@+/, '').trim();
                  const unameHtml = rawUname
                    ? `<span dir="ltr" class="inline-block bidi-isolate text-[10.5px] t-accent font-sans">@${escapeHtml(rawUname)}</span>`
                    : '<span class="text-[10.5px] t-muted">بدون یوزرنیم</span>';
                  const tidStr = escapeHtml(String(w.telegram_id || '—'));
                  return `<div class="card-inset px-2.5 py-1.5 rounded-xl border border-card-border flex flex-wrap items-center justify-start gap-1 text-[11px] text-left" dir="ltr">
                    <b class="t-main shrink-0 inline-flex items-center gap-1" dir="ltr">${badge}<span dir="auto">${wName}</span></b>
                    <span class="t-muted shrink-0">-</span>
                    <span dir="ltr" class="inline-block bidi-isolate font-sans num-bidi t-muted text-[10.5px] shrink-0">${tidStr}</span>
                    <span class="t-muted shrink-0">-</span>
                    ${unameHtml}
                  </div>`;
                }).join('')}</div>
              </div>`
            : '';
          const actionsHtml = g.status === 'active'
            ? `
              <div class="flex items-center gap-1.5">
                ${g.share_url ? `<button type="button" data-act="adminActions.copyCampaignLink" data-arg="${escapeHtml(g.share_url)}" class="btn btn-secondary px-2 py-1 rounded-lg text-[10.5px]">کپی لینک</button>` : ''}
                <button type="button" data-act="adminActions.drawGiveawayNow" data-arg="${Number(g.id)}" class="btn btn-primary px-2.5 py-1 rounded-lg text-[10.5px] font-bold">قرعه‌کشی فوری</button>
                <button type="button" data-act="adminActions.cancelGiveaway" data-arg="${Number(g.id)}" class="btn btn-secondary px-2 py-1 rounded-lg text-[10.5px] t-danger">لغو</button>
              </div>`
            : '';
          const _pillIco = (k, fb) => (typeof window.uiIcon === 'function' ? window.uiIcon(k, 'w-3.5 h-3.5 shrink-0') : fb);
          return `
            <div class="card p-3 rounded-2xl border border-card-border space-y-2.5 text-xs">
              <div class="flex items-center justify-between gap-2">
                <b class="t-main text-xs font-bold truncate min-w-0">${escapeHtml(g.title)}</b>
                <div class="flex items-center gap-1.5 shrink-0">
                  ${statusBadge(g.status)}
                  <button type="button" data-act="adminActions.deleteGiveaway" data-arg="${Number(g.id)}" class="p-1.5 rounded-lg s-danger-soft t-danger border hover:opacity-85 transition active:scale-95" title="حذف قرعه‌کشی" aria-label="حذف قرعه‌کشی">${typeof window.uiIcon === 'function' ? window.uiIcon('trash', 'w-3.5 h-3.5') : '🗑'}</button>
                </div>
              </div>
              <div class="flex flex-wrap items-center gap-1.5 text-[10.5px] t-muted">
                <span class="px-2 py-0.5 rounded-lg card-inset border border-card-border inline-flex items-center gap-1">${_pillIco('gift', '🎁')} ${escapeHtml(prizeTxt)}</span>
                <span class="px-2 py-0.5 rounded-lg card-inset border border-card-border inline-flex items-center gap-1">${_pillIco('trophy', '🏆')} ${Number(g.max_winners)} برنده</span>
                <span class="px-2 py-0.5 rounded-lg card-inset border border-card-border inline-flex items-center gap-1">${_pillIco('users', '👥')} ${Number(g.entries_count)} شرکت‌کننده</span>
                <span class="px-2 py-0.5 rounded-lg card-inset border border-card-border inline-flex items-center gap-1 whitespace-nowrap">${_pillIco('clock', '⏳')} <span dir="ltr" class="font-sans num-bidi">${escapeHtml(g.ends_at_display || '')}</span></span>
              </div>
              ${actionsHtml}
              ${winnersHtml}
            </div>
          `;
        }).join('');
      } catch (_) {
        listEl.innerHTML = '<div class="p-4 text-center text-xs t-danger">خطای شبکه در دریافت قرعه‌کشی‌ها</div>';
      }
    },

    calcStarsRate(mode = 'lossless') {
      const usdtInp = $('settingUsdtRate');
      const usdtVal = parseInt(usdtInp?.value || '0', 10) || window.currentUsdRate || 95000;
      const multiplier = mode === 'fragment' ? 0.015 : 0.013;
      const calculated = Math.round(usdtVal * multiplier);
      const starsInp = $('settingStarsRate');
      if (starsInp) {
        starsInp.value = calculated;
        if (window.hapticFeedback) window.hapticFeedback('success');
        const modeLabel = mode === 'fragment' ? 'فرگمنت (0.015$)' : 'بدون ضرر (0.013$)';
        if (window.showToast) window.showToast(`✅ نرخ استارز بر اساس دلار ${formatNumber(usdtVal)} تومان روی ${formatNumber(calculated)} ت (${modeLabel}) تنظیم شد`);
      }
      this.updateStarsHint();
    },

    updateStarsHint() {},

    // --- Access Mode Modal (حالت دسترسی ربات) ---
    async openAccessModeModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('accessModeModal');
      if (modal) modal.classList.remove('hidden');
      const curMode = $('settingAccessMode')?.value || 'open';
      this.highlightAccessModeOption(curMode);
      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    closeAccessModeModal() {
      $('accessModeModal')?.classList.add('hidden');
    },

    highlightAccessModeOption(mode) {
      document.querySelectorAll('.access-mode-opt').forEach(el => {
        el.classList.remove('border-emerald-500', 'border-cyan-500', 'border-rose-500', 'bg-emerald-500/10', 'bg-cyan-500/10', 'bg-rose-500/10');
        const dot = el.querySelector('.radio-dot');
        if (dot) dot.classList.add('hidden');
        const radio = el.querySelector('.radio-check');
        if (radio) radio.classList.remove('border-emerald-400', 'border-cyan-400', 'border-rose-400');
      });

      const activeEl = $(`accessOpt-${mode}`);
      if (activeEl) {
        const modeClasses = {
          open: { border: 'border-emerald-500', bg: 'bg-emerald-500/10', radio: 'border-emerald-400' },
          invite_only: { border: 'border-cyan-500', bg: 'bg-cyan-500/10', radio: 'border-cyan-400' },
          closed: { border: 'border-rose-500', bg: 'bg-rose-500/10', radio: 'border-rose-400' },
        };
        const cls = modeClasses[mode] || modeClasses.closed;
        activeEl.classList.add(cls.border, cls.bg);
        const dot = activeEl.querySelector('.radio-dot');
        if (dot) dot.classList.remove('hidden');
        const radio = activeEl.querySelector('.radio-check');
        if (radio) radio.classList.add(cls.radio);
      }
    },

    async selectAccessMode(mode) {
      const inp = $('settingAccessMode');
      if (inp) inp.value = mode;
      this.renderAccessModeUI(mode);
      this.closeAccessModeModal();
      if (window.hapticFeedback) window.hapticFeedback('success');

      const isMaint = (mode === 'closed');
      const maintSwitch = $('settingMaintSwitch');
      if (maintSwitch) maintSwitch.checked = isMaint;

      try {
        const res = await window.api.saveAdminSettings({ access_mode: mode, maintenance: isMaint });
        if (res && res.ok) {
          const names = { open: 'عمومی (آزاد)', invite_only: 'فقط با دعوت', closed: 'بسته / تعمیرات' };
          if (window.showToast) window.showToast(`✓ حالت دسترسی به «${names[mode] || mode}» تغییر یافت`);
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ذخیره حالت دسترسی'}`);
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در ذخیره حالت دسترسی');
      }
    },

    renderAccessModeUI(mode) {
      const badge = $('accessModeBadge');
      const sub = $('accessModeSubtext');
      const icon = $('accessModeIconBox');
      const inp = $('settingAccessMode');
      if (inp) inp.value = mode;

      if (mode === 'invite_only') {
        if (badge) {
          badge.textContent = 'فقط با دعوت';
          badge.className = 't-accent font-bold text-[11px] whitespace-nowrap';
        }
        if (sub) sub.textContent = 'کاربران جدید نیازمند لینک دعوت/رفرال هستند';
        if (icon) {
          icon.innerHTML = '<img src="/static/img/icons/ticket.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" />';
          icon.className = 'w-8 h-8 rounded-xl s-accent-soft border flex items-center justify-center text-sm flex-shrink-0';
        }
      } else if (mode === 'closed') {
        if (badge) {
          badge.textContent = 'بسته (تعمیرات)';
          badge.className = 't-danger font-bold text-[11px] whitespace-nowrap';
        }
        if (sub) sub.textContent = 'ثبت‌نام متوقف شده است؛ سرویس‌های فعلی فعالند';
        if (icon) {
          icon.innerHTML = '<img src="/static/img/icons/lock-shield.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" />';
          icon.className = 'w-8 h-8 rounded-xl s-danger-soft border flex items-center justify-center text-sm flex-shrink-0';
        }
      } else {
        if (badge) {
          badge.textContent = 'عمومی (آزاد)';
          badge.className = 't-success font-bold text-[11px] whitespace-nowrap';
        }
        if (sub) sub.textContent = 'ورود و ثبت‌نام برای تمامی کاربران آزاد است';
        if (icon) {
          icon.innerHTML = '<img src="/static/img/icons/globe.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" />';
          icon.className = 'w-8 h-8 rounded-xl s-success-soft border flex items-center justify-center text-sm flex-shrink-0';
        }
      }
    },

    async openRecommendedAppModal(os, role = 'recommended') {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('recommendedAppPickerModal');
      const list = $('recommendedAppPickerList');
      const title = $('recommendedAppPickerTitle');
      if (!modal || !list) return;

      const pickerRole = (role === 'alternative' || role === 'third') ? role : 'recommended';
      const osNames = { ios: 'iOS', android: 'اندروید', windows: 'ویندوز', macos: 'مک', linux: 'لینوکس', openwrt: 'روتر OpenWrt' };
      const emptyLabel = 'حذف انتخاب (بدون برنامه)';
      const roleIcon = pickerRole === 'third'
        ? '<img src="/static/img/icons/medal-bronze.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 text-emerald-400 inline-block align-middle" width="16" height="16" alt="" />'
        : (pickerRole === 'alternative'
          ? '<img src="/static/img/icons/medal-silver.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 text-sky-400 inline-block align-middle" width="16" height="16" alt="" />'
          : '<img src="/static/img/icons/medal-gold.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 text-amber-400 inline-block align-middle" width="16" height="16" alt="" />');
      const roleTitle = pickerRole === 'third' ? 'انتخاب برنامه رتبه سوم' : (pickerRole === 'alternative' ? 'انتخاب برنامه جایگزین' : 'انتخاب برنامه پیشنهادی');
      if (title) title.innerHTML = `<span class="inline-flex items-center gap-1.5">${roleIcon}<span>${roleTitle} (${osNames[os] || os})</span></span>`;

      const inputId = pickerRole === 'third' ? `appThird_${os}` : (pickerRole === 'alternative' ? `appAlternative_${os}` : `appRecommended_${os}`);
      const currentVal = $(inputId)?.value || '';
      const appIds = OS_APPS_MAP[os] || [];
      let html = `
        <button type="button" data-act="adminActions.selectRecommendedApp" data-args="${escapeHtml(JSON.stringify([os, '', emptyLabel, pickerRole]))}" dir="rtl" class="w-full p-3 rounded-2xl border transition flex items-center justify-between ${!currentVal ? 'bg-cyan-500/15 border-cyan-500/40 text-cyan-700 dark:text-cyan-300 font-bold' : 'card-inset border-card-border t-muted hover:t-main'} active:scale-95">
          <div class="flex items-center gap-2.5">
            <img src="/static/img/icons/close.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 opacity-60" width="16" height="16" alt="" />
            <span class="text-xs font-sans font-medium">${emptyLabel}</span>
          </div>
          ${!currentVal ? '<span class="w-5 h-5 rounded-full bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
        </button>
      `;

      appIds.forEach(appId => {
        const meta = CLIENT_APP_META[appId] || {};
        const appName = meta.name || appId;
        const iconSrc = meta.iconImg || `/static/img/apps/${appId}.webp?v=fl4`;
        const iconFallback = meta.iconImg || `/static/img/apps/${appId}.png?v=fl4`;
        const isSelected = currentVal === appId;
        html += `
          <button type="button" data-os="${escapeHtml(os)}" data-app-id="${escapeHtml(appId)}" data-app-name="${escapeHtml(appName)}" data-role="${escapeHtml(pickerRole)}" dir="ltr" class="btn-pick-rec-app w-full p-3 rounded-2xl border transition flex items-center justify-between ${isSelected ? 'bg-cyan-500/15 border-cyan-500/40 text-cyan-700 dark:text-cyan-300 font-bold' : 'card-inset border-card-border t-muted hover:t-main'} active:scale-95">
            <div class="flex items-center gap-2.5">
              <img src="${escapeHtml(iconSrc)}" data-img-fallback="src" data-fallback-src="${escapeHtml(iconFallback)}" class="w-6 h-6 rounded-lg object-contain shrink-0" alt="${escapeHtml(appName)}" loading="lazy" />
              <span class="font-sans font-bold text-xs">${escapeHtml(appName)}</span>
            </div>
            ${isSelected ? '<span class="w-5 h-5 rounded-full bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 flex items-center justify-center shrink-0"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg></span>' : ''}
          </button>
        `;
      });

      list.innerHTML = html;
      if (typeof window.delegateClick === 'function') {
        window.delegateClick(list, '.btn-pick-rec-app', el => {
          window.adminActions.selectRecommendedApp(el.dataset.os || '', el.dataset.appId || '', el.dataset.appName || '', el.dataset.role || 'recommended');
        });
      }
      list.scrollTop = 0;
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    selectRecommendedApp(os, appId, appName, role = 'recommended') {
      const pickerRole = (role === 'alternative' || role === 'third') ? role : 'recommended';
      const inp = $(pickerRole === 'third' ? `appThird_${os}` : (pickerRole === 'alternative' ? `appAlternative_${os}` : `appRecommended_${os}`));
      if (inp) inp.value = appId;
      this.updateRecommendedAppButton(os, appId, pickerRole);
      this.closeRecommendedAppModal();
      if (window.hapticFeedback) window.hapticFeedback('selection');
    },

    closeRecommendedAppModal() {
      $('recommendedAppPickerModal')?.classList.add('hidden');
    },

    updateRecommendedAppButton(os, appId, role = 'recommended') {
      const pickerRole = (role === 'alternative' || role === 'third') ? role : 'recommended';
      const lbl = $(pickerRole === 'third' ? `appThirdLabel_${os}` : (pickerRole === 'alternative' ? `appAlternativeLabel_${os}` : `appRecommendedLabel_${os}`));
      const btn = $(pickerRole === 'third' ? `appThirdBtn_${os}` : (pickerRole === 'alternative' ? `appAlternativeBtn_${os}` : `appRecommendedBtn_${os}`));
      const iconImg = btn?.querySelector('img');
      if (lbl) {
        if (appId) {
          lbl.innerText = CLIENT_APP_META[appId]?.name || appId;
          lbl.className = 'text-[11px] font-sans font-bold truncate ' + (
            pickerRole === 'recommended' ? 't-warn' : (pickerRole === 'alternative' ? 't-accent' : 't-success')
          );
          btn?.classList.remove('border-amber-500/50', 'border-sky-500/50', 'border-emerald-500/50');
          btn?.classList.add(
            pickerRole === 'recommended' ? 'border-amber-500/50' : (pickerRole === 'alternative' ? 'border-sky-500/50' : 'border-emerald-500/50')
          );
          if (iconImg) {
            const customIcon = CLIENT_APP_META[appId]?.iconImg;
            iconImg.dataset.triedPng = '';
            iconImg.className = 'w-4 h-4 rounded object-contain shrink-0';
            iconImg.onerror = function() {
              if (!customIcon && !this.dataset.triedPng) {
                this.dataset.triedPng = '1';
                this.src = `/static/img/apps/${appId}.png?v=fl4`;
              } else {
                this.src = pickerRole === 'recommended' ? '/static/img/icons/medal-gold.svg?v=fl2' : (pickerRole === 'third' ? '/static/img/icons/medal-bronze.svg?v=fl2' : '/static/img/icons/medal-silver.svg?v=fl2');
              }
            };
            iconImg.src = customIcon || `/static/img/apps/${appId}.webp?v=fl4`;
          }
        } else {
          lbl.innerText = 'انتخاب کنید';
          lbl.className = 'text-xs font-sans font-medium truncate text-slate-400';
          btn?.classList.remove('border-amber-500/50', 'border-sky-500/50', 'border-emerald-500/50');
          if (iconImg) {
            iconImg.src = pickerRole === 'recommended' ? '/static/img/icons/medal-gold.svg?v=fl2' : (pickerRole === 'third' ? '/static/img/icons/medal-bronze.svg?v=fl2' : '/static/img/icons/medal-silver.svg?v=fl2');
            iconImg.className = 'ui-icon-img w-4 h-4 shrink-0 ' + (pickerRole === 'recommended' ? 'text-amber-400' : (pickerRole === 'alternative' ? 'text-sky-400' : 'text-emerald-400'));
          }
        }
      }
    }
  });


  // --- 8. System Settings ---
  function formatTopicVal(inputEl, val) {
    if (!inputEl) return;
    const num = String(val ?? '').match(/\d+/)?.[0];
    if (num) {
      const label = inputEl.getAttribute('data-topic-label') || '';
      inputEl.value = label ? `${num} (${label})` : num;
    } else {
      inputEl.value = '';
    }
  }

  function parseTopicVal(val) {
    const num = String(val ?? '').match(/\d+/)?.[0];
    return num ? parseInt(num, 10) : null;
  }

  const topicInputIds = [
    'settingTopicTopups',
    'settingTopicOrders',
    'settingTopicSupport',
    'settingTopicAlerts',
    'settingTopicBackups',
    'settingTopicNodes',
    'settingTopicReports',
    'settingTopicCrypto',
    'settingTopicErrors',
    'settingTopicSmsManual',
    'settingTopicSmsLogs'
  ];

  function updateSmsWebhookUrlDisplay() {
    const el = $('settingSmsWebhookUrlDisplay');
    if (!el) return;
    const origin = window.location.origin || '';
    el.value = `${origin}/api/webhooks/sms`;
  }

  window.selectSmsApp = function (appName) {
    const hiddenInput = $('settingSmsForwarderApp');
    if (hiddenInput) hiddenInput.value = appName;

    const tabForapp = $('smsAppTabForapp');
    const tabForwarder = $('smsAppTabForwarder');
    const guideForapp = $('smsGuideForapp');
    const guideForwarder = $('smsGuideForwarder');

    if (appName === 'sms_forwarder') {
      if (tabForwarder) {
        tabForwarder.className = 'p-2.5 rounded-xl border border-indigo-500 bg-indigo-500/10 text-right transition flex flex-col justify-between';
      }
      if (tabForapp) {
        tabForapp.className = 'p-2.5 rounded-xl border border-[var(--card-border)] card-inset text-right transition flex flex-col justify-between';
      }
      if (guideForapp) guideForapp.classList.add('hidden');
      if (guideForwarder) guideForwarder.classList.remove('hidden');
    } else {
      if (tabForapp) {
        tabForapp.className = 'p-2.5 rounded-xl border border-indigo-500 bg-indigo-500/10 text-right transition flex flex-col justify-between';
      }
      if (tabForwarder) {
        tabForwarder.className = 'p-2.5 rounded-xl border border-[var(--card-border)] card-inset text-right transition flex flex-col justify-between';
      }
      if (guideForapp) guideForapp.classList.remove('hidden');
      if (guideForwarder) guideForwarder.classList.add('hidden');
    }
    if (window.hapticFeedback) window.hapticFeedback('selection');
  };

  window.copySmsSecret = function () {
    const el = $('settingSmsWebhookSecret');
    const val = el?.value?.trim() || '';
    if (!val) {
      if (typeof showToast === 'function') showToast('⚠️ ابتدا کلید امنیتی وب‌هوک را وارد یا تولید کنید.');
      return;
    }
    if (val.startsWith('••••')) {
      if (typeof showToast === 'function') showToast('🔒 کلید فعلی برای امنیت مخفی شده است؛ برای کپی، کلید جدید تولید کنید.');
      return;
    }
    const copyFn = typeof copyToClipboard === 'function' ? copyToClipboard : window.copyToClipboard;
    if (copyFn) {
      copyFn(val, '📋 کلید امنیتی در کلیپ‌بورد کپی شد.');
    } else if (typeof showToast === 'function') {
      showToast('🔑 کلید امنیتی وب‌هوک: ' + val, 'info', 5000);
    }
  };

  window._generateRandomTokenValue = function (len = 24) {
    const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_';
    let res = '';
    const array = new Uint8Array(len);
    if (window.crypto && window.crypto.getRandomValues) {
      window.crypto.getRandomValues(array);
      for (let i = 0; i < array.length; i++) {
        res += chars[array[i] % chars.length];
      }
    } else {
      for (let i = 0; i < len; i++) {
        res += chars.charAt(Math.floor(Math.random() * chars.length));
      }
    }
    return res;
  };

  window.generateRandomSmsSecret = function () {
    const el = $('settingSmsWebhookSecret');
    if (el) {
      el.value = window._generateRandomTokenValue(24);
      _markSettingsDirty();
      if (typeof showToast === 'function') showToast('🎲 کلید امنیتی تصادفی جدید تولید شد.');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    }
  };

  window.generateRandomMetricsToken = function () {
    const el = $('settingMetricsToken');
    if (el) {
      el.value = window._generateRandomTokenValue(32);
      _markSettingsDirty();
      if (typeof showToast === 'function') showToast('🎲 توکن تصادفی Prometheus تولید شد.');
      if (window.hapticFeedback) window.hapticFeedback('selection');
    }
  };

  window.copyMetricsToken = function () {
    const val = $('settingMetricsToken')?.value?.trim() || '';
    if (!val) return;
    if (val.startsWith('••••')) {
      if (typeof showToast === 'function') showToast('🔒 توکن فعلی برای امنیت مخفی شده است؛ برای کپی، توکن جدید تولید کنید.');
      return;
    }
    const copyFn = typeof copyToClipboard === 'function' ? copyToClipboard : window.copyToClipboard;
    if (copyFn) {
      copyFn(val, '📋 توکن Prometheus در کلیپ‌بورد کپی شد.');
    } else if (typeof showToast === 'function') {
      showToast('🔑 توکن Prometheus: ' + val, 'info', 5000);
    }
  };

  window.copySmsWebhookUrl = function () {
    const el = $('settingSmsWebhookUrlDisplay');
    const val = el?.value?.trim() || '';
    if (!val) return;
    const copyFn = typeof copyToClipboard === 'function' ? copyToClipboard : window.copyToClipboard;
    if (copyFn) {
      copyFn(val, '📋 آدرس وب‌هوک در کلیپ‌بورد کپی شد.');
    } else if (typeof showToast === 'function') {
      showToast('🔗 آدرس وب‌هوک SMS: ' + val, 'info', 5000);
    }
  };

  async function fetchAdminSettings() {
    try {
      const res = await window.api.getAdminSettings();
      if (!res || !res.ok || !res.settings) return;
      window._adminSettingsLoaded = true;
      const s = res.settings;

      // Access Mode & Maintenance Sync
      const isMaint = !!s.maintenance;
      const curMode = s.access_mode || (isMaint ? 'closed' : 'open');
      const finalMode = isMaint ? 'closed' : curMode;

      const maintSwitch = $('settingMaintSwitch');
      if (maintSwitch) maintSwitch.checked = (finalMode === 'closed');

      const accessMode = $('settingAccessMode');
      if (accessMode) accessMode.value = finalMode;
      window.adminActions.renderAccessModeUI(finalMode);
      if (s.bot_username) window.botUsername = s.bot_username;

      // Other Switches
      const cardSwitch = $('settingCardSwitch');
      if (cardSwitch) cardSwitch.checked = !!s.card_enabled;

      const cryptoSwitch = $('settingCryptoSwitch');
      if (cryptoSwitch) cryptoSwitch.checked = !!s.crypto_enabled;

      const trxSwitch = $('settingTrxSwitch');
      if (trxSwitch) trxSwitch.checked = s.trx_enabled !== false;

      const polSwitch = $('settingPolSwitch');
      if (polSwitch) polSwitch.checked = s.pol_enabled !== false;

      const bnbSwitch = $('settingBnbSwitch');
      if (bnbSwitch) bnbSwitch.checked = !!s.bnb_enabled;

      const dogeSwitch = $('settingDogeSwitch');
      if (dogeSwitch) dogeSwitch.checked = !!s.doge_enabled;

      const solSwitch = $('settingSolSwitch');
      if (solSwitch) solSwitch.checked = !!s.sol_enabled;

      const xrpSwitch = $('settingXrpSwitch');
      if (xrpSwitch) xrpSwitch.checked = !!s.xrp_enabled;

      const xlmSwitch = $('settingXlmSwitch');
      if (xlmSwitch) xlmSwitch.checked = !!s.xlm_enabled;

      const autoRateSyncSwitch = $('settingCryptoAutoRateSyncSwitch');
      if (autoRateSyncSwitch) autoRateSyncSwitch.checked = !!s.crypto_auto_rate_sync_enabled;
      const autoRateMaxDelta = $('settingCryptoAutoRateMaxDeltaPct');
      if (autoRateMaxDelta) autoRateMaxDelta.value = s.crypto_auto_rate_max_delta_pct ?? 15;
      const pubStatusCh = $('settingPublicStatusChannel');
      if (pubStatusCh) pubStatusCh.value = s.public_status_channel || '';
      const secBackupCh = $('settingSecondaryBackupChannel');
      if (secBackupCh) secBackupCh.value = s.secondary_backup_channel || '';
      const backupKeepCnt = $('settingBackupKeepCount');
      if (backupKeepCnt) backupKeepCnt.value = s.backup_telegram_keep_count ?? 5;

      const trialSwitch = $('settingTrialSwitch');
      if (trialSwitch) trialSwitch.checked = !!s.trial_enabled;

      const refSwitch = $('settingRefSwitch');
      if (refSwitch) refSwitch.checked = !!s.referral_enabled;

      const refRenewCommission = $('settingRefRenewCommission');
      if (refRenewCommission) refRenewCommission.checked = !!s.referral_renew_commission_enabled;

      const supDirectSwitch = $('settingSupportDirectSwitch');
      if (supDirectSwitch) supDirectSwitch.checked = !!s.support_direct_enabled;

      // Telegram Stars Gateway
      const starsSwitch = $('settingStarsSwitch');
      if (starsSwitch) starsSwitch.checked = !!s.stars_enabled;

      const starsRate = $('settingStarsRate');
      if (starsRate) starsRate.value = s.stars_rate_toman ?? 1500;

      // Auto Clean Previous Reports
      const autoCleanSwitch = $('settingAutoCleanReportsSwitch');
      if (autoCleanSwitch) autoCleanSwitch.checked = (s.auto_clean_reports !== false);

      const userHourlyCountrySwitch = $('settingUserHourlyCountrySwitch');
      if (userHourlyCountrySwitch) userHourlyCountrySwitch.checked = (s.user_hourly_country_tracking !== false);

      // Bank & Topup
      const cardNum = $('settingCardNumber');
      if (cardNum) cardNum.value = s.card_number || '';
      if (typeof _updateAdminCardBankBadge === 'function') _updateAdminCardBankBadge(s.card_number || '');

      const flashSw = $('settingFlashSaleEnabled');
      if (flashSw) flashSw.checked = !!s.flash_sale_enabled;
      const flashPct = $('settingFlashSaleDiscountPct');
      if (flashPct) flashPct.value = s.flash_sale_discount_pct ?? 0;
      const flashMinGb = $('settingFlashSaleMinGb');
      if (flashMinGb) flashMinGb.value = s.flash_sale_min_gb ?? 0;
      const flashTitle = $('settingFlashSaleTitle');
      if (flashTitle) flashTitle.value = s.flash_sale_title || '';
      const flashEnds = $('settingFlashSaleEndsAt');
      if (flashEnds) flashEnds.value = s.flash_sale_ends_at || '';
      if (typeof _syncFlashSaleEndsAtDisplay === 'function') _syncFlashSaleEndsAtDisplay();

      // Wallet Happy Hour Bonus
      const wbSw = $('settingWalletBonusEnabled');
      if (wbSw) wbSw.checked = !!s.wallet_bonus_enabled;
      const wbPct = $('settingWalletBonusPercent');
      if (wbPct) wbPct.value = s.wallet_bonus_percent ?? 0;
      const wbMin = $('settingWalletBonusMinAmount');
      if (wbMin) wbMin.value = s.wallet_bonus_min_amount ?? 0;
      const wbEnds = $('settingWalletBonusEndsAt');
      if (wbEnds) wbEnds.value = s.wallet_bonus_ends_at || '';
      if (typeof window._syncWalletBonusEndsLabel === 'function') window._syncWalletBonusEndsLabel();

      // Squad Maintenance Banner
      try {
        const smObj = JSON.parse(s.squad_maintenance_json || '{}');
        const smSw = $('settingSquadMaintEnabled');
        if (smSw) smSw.checked = !!smObj.enabled;
        const smMsg = $('settingSquadMaintMessage');
        if (smMsg) smMsg.value = smObj.message || '';
        const smUuids = $('settingSquadMaintUuids');
        if (smUuids) smUuids.value = JSON.stringify(Array.isArray(smObj.squad_uuids) ? smObj.squad_uuids : []);
      } catch (_) {}
      if (typeof window._syncSquadMaintSummary === 'function') window._syncSquadMaintSummary();
      if (typeof window._loadSquadMaintPicker === 'function') window._loadSquadMaintPicker();

      const metricsTok = $('settingMetricsToken');
      if (metricsTok) {
        metricsTok.value = s.metrics_token || '';
        metricsTok.dataset.secretConfigured = s.has_metrics_token ? '1' : '0';
      }
      const rolesInput = $('settingAdminRolesJson');
      if (rolesInput) {
        rolesInput.value = s.admin_roles_json || '{}';
        if (typeof _renderAdminRbacList === 'function') _renderAdminRbacList();
      }

      const cardHolder = $('settingCardHolder');
      if (cardHolder) cardHolder.value = s.card_holder || '';

      const minTopup = $('settingMinTopup');
      if (minTopup) minTopup.value = s.topup_min_amount ?? 10000;

      const cardPhoneSwitch = $('settingCardRequirePhoneSwitch');
      if (cardPhoneSwitch) cardPhoneSwitch.checked = s.card_require_phone_verification ?? true;

      const cardIranSwitch = $('settingCardPhoneIranSwitch');
      if (cardIranSwitch) cardIranSwitch.checked = s.card_phone_iran_only ?? true;

      const cardAutoSwitch = $('settingCardAutoSwitch');
      if (cardAutoSwitch) cardAutoSwitch.checked = !!s.card_auto_enabled;

      const cardManualSwitch = $('settingCardManualReceiptSwitch');
      if (cardManualSwitch) cardManualSwitch.checked = s.card_manual_receipt_enabled !== false;

      const smsSecretInput = $('settingSmsWebhookSecret');
      if (smsSecretInput) {
        smsSecretInput.value = s.sms_webhook_secret || '';
        smsSecretInput.dataset.secretConfigured = s.has_sms_webhook_secret ? '1' : '0';
      }
      updateSmsWebhookUrlDisplay();
      if (typeof window.selectSmsApp === 'function') {
        window.selectSmsApp(s.sms_forwarder_app === 'sms_forwarder' ? 'sms_forwarder' : 'forapp');
      }

      // Birthday Rewards
      const bdaySwitch = $('settingBirthdayRewardSwitch');
      if (bdaySwitch) bdaySwitch.checked = s.birthday_reward_enabled ?? true;

      const bdayTraffic = $('settingBirthdayRewardTraffic');
      if (bdayTraffic) bdayTraffic.value = s.birthday_reward_traffic_gb ?? 2;

      const bdayDiscount = $('settingBirthdayRewardDiscount');
      if (bdayDiscount) bdayDiscount.value = s.birthday_reward_discount_percent ?? 20;

      const bdayMsg = $('settingBirthdayMessage');
      if (bdayMsg) bdayMsg.value = s.birthday_custom_message || DEFAULT_BIRTHDAY_TEMPLATE;

      const bluColor = $('settingBluBankColor');
      if (bluColor) {
        const cVal = s.card_blubank_color || 'red';
        bluColor.value = cVal;
        const cMeta = BLUBANK_COLOR_OPTIONS.find(c => c.id === cVal) || BLUBANK_COLOR_OPTIONS.find(c => c.id === 'red');
        if (cMeta && $('settingBluBankColorLabel')) $('settingBluBankColorLabel').innerText = cMeta.name;
        if (cMeta && $('settingBluBankColorIcon')) $('settingBluBankColorIcon').innerText = cMeta.icon;
      }

      const cardGraphicalSwitch = $('settingCardGraphicalSwitch');
      if (cardGraphicalSwitch) cardGraphicalSwitch.checked = s.card_graphical_view_enabled !== false;

      const cardTemplate = $('settingCardTemplate');
      if (cardTemplate) {
        cardTemplate.value = s.card_template || 'blubank';
        const isMin = s.card_template === 'minimal';
        if ($('settingCardTemplateLabel')) $('settingCardTemplateLabel').innerText = isMin ? 'ساده' : 'بلوبانک';
        if ($('settingCardTemplateIcon')) {
          $('settingCardTemplateIcon').innerHTML = isMin
            ? '<img src="/static/img/icons/receipt.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block align-middle" width="16" height="16" alt="" />'
            : '<img src="/static/img/icons/credit-card.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block align-middle" width="16" height="16" alt="" />';
        }
      }

      const defSquadEl = $('settingDefaultSquadUuid');
      if (defSquadEl) {
        const sqUuid = s.default_squad_uuid || '';
        defSquadEl.value = sqUuid;
        window.adminActions.updateDefaultSquadDisplay(sqUuid);
      }

      // Join Gate
      const jgSwitch = $('settingJoinGateSwitch');
      if (jgSwitch) jgSwitch.checked = s.join_gate_enabled ?? false;

      const jgChannel = $('settingJoinGateChannel');
      if (jgChannel) jgChannel.value = s.join_gate_channel || '';

      // Custom Plan Builder Settings
      const cpSwitch = $('settingCustomPlanSwitch');
      if (cpSwitch) cpSwitch.checked = s.custom_plan_enabled !== false;

      const cpPerGb = $('settingCustomPlanPricePerGb');
      if (cpPerGb) cpPerGb.value = s.custom_plan_price_per_gb ?? 4500;

      const cpPerDay = $('settingCustomPlanPricePerDay');
      if (cpPerDay) cpPerDay.value = s.custom_plan_price_per_day ?? 1000;

      const cpBase = $('settingCustomPlanBasePrice');
      if (cpBase) cpBase.value = s.custom_plan_base_price ?? 100000;

      const cpExtraDev = $('settingCustomPlanExtraDevicePercent');
      if (cpExtraDev) cpExtraDev.value = s.custom_plan_extra_device_percent ?? 15;

      const cpMinGb = $('settingCustomPlanMinGb');
      if (cpMinGb) cpMinGb.value = s.custom_plan_min_gb ?? 5;

      const cpMaxGb = $('settingCustomPlanMaxGb');
      if (cpMaxGb) cpMaxGb.value = s.custom_plan_max_gb ?? 300;

      const cpMinDays = $('settingCustomPlanMinDays');
      if (cpMinDays) cpMinDays.value = s.custom_plan_min_days ?? 10;

      const cpMaxDays = $('settingCustomPlanMaxDays');
      if (cpMaxDays) cpMaxDays.value = s.custom_plan_max_days ?? 180;

      const cpAllowedSquads = $('settingCustomPlanAllowedSquads');
      if (cpAllowedSquads) {
        cpAllowedSquads.value = s.custom_plan_allowed_squads || '';
        window.adminActions?.updateCustomPlanSquadsDisplay?.(cpAllowedSquads.value);
      }

      // App Timezone
      if ($('settingAppTimezone') && s.timezone) {
        $('settingAppTimezone').value = s.timezone;
        if ($('settingAppTimezoneDisplay')) $('settingAppTimezoneDisplay').innerText = s.timezone;
      }

      // Custom Plan Volume Discount Tiers
      let vTiers = [];
      try {
        if (s.custom_plan_volume_tiers_json) vTiers = JSON.parse(s.custom_plan_volume_tiers_json);
      } catch (e) {}
      if (Array.isArray(vTiers) && vTiers.length >= 3) {
        if ($('settingCustomPlanTier1MinGb')) $('settingCustomPlanTier1MinGb').value = vTiers[0].min_gb ?? 51;
        if ($('settingCustomPlanTier1Discount')) $('settingCustomPlanTier1Discount').value = vTiers[0].discount_percent ?? 10;
        if ($('settingCustomPlanTier2MinGb')) $('settingCustomPlanTier2MinGb').value = vTiers[1].min_gb ?? 101;
        if ($('settingCustomPlanTier2Discount')) $('settingCustomPlanTier2Discount').value = vTiers[1].discount_percent ?? 20;
        if ($('settingCustomPlanTier3MinGb')) $('settingCustomPlanTier3MinGb').value = vTiers[2].min_gb ?? 201;
        if ($('settingCustomPlanTier3Discount')) $('settingCustomPlanTier3Discount').value = vTiers[2].discount_percent ?? 30;
      } else {
        if ($('settingCustomPlanTier1MinGb')) $('settingCustomPlanTier1MinGb').value = 51;
        if ($('settingCustomPlanTier1Discount')) $('settingCustomPlanTier1Discount').value = 10;
        if ($('settingCustomPlanTier2MinGb')) $('settingCustomPlanTier2MinGb').value = 101;
        if ($('settingCustomPlanTier2Discount')) $('settingCustomPlanTier2Discount').value = 20;
        if ($('settingCustomPlanTier3MinGb')) $('settingCustomPlanTier3MinGb').value = 201;
        if ($('settingCustomPlanTier3Discount')) $('settingCustomPlanTier3Discount').value = 30;
      }

      // VIP Loyalty Tiers
      const loyaltyToggle = $('settingLoyaltyEnabled');
      if (loyaltyToggle) loyaltyToggle.checked = s.loyalty_enabled !== false;
      let loyaltyCfg = {};
      try {
        if (s.loyalty_tiers_json) loyaltyCfg = JSON.parse(s.loyalty_tiers_json);
      } catch (e) {}
      const tierDefaults = {
        silver: { min_spent: 1000000, discount_percent: 3 },
        gold: { min_spent: 2500000, discount_percent: 5 },
        platinum: { min_spent: 5000000, discount_percent: 8 },
        ruby: { min_spent: 8000000, discount_percent: 10 },
        emerald: { min_spent: 12000000, discount_percent: 12 },
        diamond: { min_spent: 20000000, discount_percent: 15 },
      };
      ['silver', 'gold', 'platinum', 'ruby', 'emerald', 'diamond'].forEach(t => {
        const spentInp = $(`loyalty_${t}_spent`);
        const pctInp = $(`loyalty_${t}_pct`);
        const val = loyaltyCfg[t] || tierDefaults[t];
        if (spentInp) spentInp.value = val.min_spent ?? tierDefaults[t].min_spent;
        if (pctInp) pctInp.value = val.discount_percent ?? tierDefaults[t].discount_percent;
      });

      // Store Logo & Branding
      const logoInp = $('settingStoreLogoUrl');
      if (logoInp) {
        logoInp.value = s.store_logo_url || '';
        window.adminActions.updateLogoPreview(s.store_logo_url || '');
      }
      const invCompInp = $('settingInvoiceCompanyName');
      if (invCompInp) {
        invCompInp.value = s.invoice_company_name || '';
      }
      const histSizeInp = $('settingHistoryPageSize');
      if (histSizeInp) {
        histSizeInp.value = s.history_page_size ?? 15;
      }
      const promoDnsChk = $('settingPromoDnsEnabled');
      if (promoDnsChk) promoDnsChk.checked = Boolean(s.promo_dns_enabled);
      const promoDnsTitle = $('settingPromoDnsTitle');
      if (promoDnsTitle) promoDnsTitle.value = s.promo_dns_title || '';
      const promoDnsDesc = $('settingPromoDnsDesc');
      if (promoDnsDesc) promoDnsDesc.value = s.promo_dns_desc || '';
      const promoDnsUrl = $('settingPromoDnsUrl');
      if (promoDnsUrl) promoDnsUrl.value = s.promo_dns_url || '';

      // Crypto & Rates
      const usdtRate = $('settingUsdtRate');
      if (usdtRate) {
        usdtRate.value = s.usdt_rate_toman ?? 95000;
        if (!usdtRate._hasStarsListener) {
          usdtRate.addEventListener('input', () => window.adminActions.updateStarsHint());
          usdtRate._hasStarsListener = true;
        }
      }
      if (s.usdt_rate_toman) window.currentUsdRate = s.usdt_rate_toman;
      window.adminActions.updateStarsHint();

      const eurRate = $('settingEurRate');
      if (eurRate) eurRate.value = s.eur_rate_toman ?? 105000;
      if (s.eur_rate_toman) window.currentEurRate = s.eur_rate_toman;

      const tonRate = $('settingTonRate');
      if (tonRate) tonRate.value = s.ton_rate_toman ?? 0;

      const tonWallet = $('settingTonWallet');
      if (tonWallet) tonWallet.value = s.ton_wallet_address || '';

      const trxRate = $('settingTrxRate');
      if (trxRate) trxRate.value = s.trx_rate_toman ?? 0;

      const trxWallet = $('settingTrxWallet');
      if (trxWallet) trxWallet.value = s.trx_wallet_address || '';

      const polRate = $('settingPolRate');
      if (polRate) polRate.value = s.pol_rate_toman ?? 0;

      const polWallet = $('settingPolWallet');
      if (polWallet) polWallet.value = s.pol_wallet_address || '';

      const bnbRate = $('settingBnbRate');
      if (bnbRate) bnbRate.value = s.bnb_rate_toman ?? 0;

      const bnbWallet = $('settingBnbWallet');
      if (bnbWallet) bnbWallet.value = s.bnb_wallet_address || '';

      const dogeRate = $('settingDogeRate');
      if (dogeRate) dogeRate.value = s.doge_rate_toman ?? 0;

      const dogeWallet = $('settingDogeWallet');
      if (dogeWallet) dogeWallet.value = s.doge_wallet_address || '';

      const solRate = $('settingSolRate');
      if (solRate) solRate.value = s.sol_rate_toman ?? 0;

      const solWallet = $('settingSolWallet');
      if (solWallet) solWallet.value = s.sol_wallet_address || '';

      const xrpRate = $('settingXrpRate');
      if (xrpRate) xrpRate.value = s.xrp_rate_toman ?? 0;

      const xrpWallet = $('settingXrpWallet');
      if (xrpWallet) xrpWallet.value = s.xrp_wallet_address || '';

      const xlmRate = $('settingXlmRate');
      if (xlmRate) xlmRate.value = s.xlm_rate_toman ?? 0;

      const xlmWallet = $('settingXlmWallet');
      if (xlmWallet) xlmWallet.value = s.xlm_wallet_address || '';

      // Trial & Referral
      const trialTraffic = $('settingTrialTraffic');
      if (trialTraffic) trialTraffic.value = s.trial_traffic_gb ?? 1;

      const trialDays = $('settingTrialDays');
      if (trialDays) trialDays.value = s.trial_duration_days ?? 1;

      const refReward = $('settingRefReward');
      if (refReward) refReward.value = s.referral_reward_gb ?? 5;

      const refCommissionPct = $('settingRefCommissionPct');
      if (refCommissionPct) refCommissionPct.value = s.referral_commission_percent ?? 0;

      const partnerTiersSwitch = $('settingRefPartnerTiersEnabled');
      const partnerOnlyPayingSwitch = $('settingRefPartnerOnlyPaying');
      const partnerWrap = $('partnerTiersConfigWrap');
      if (partnerTiersSwitch) {
        partnerTiersSwitch.checked = s.referral_partner_tiers_enabled ?? false;
        if (partnerWrap) partnerWrap.classList.toggle('hidden', !partnerTiersSwitch.checked);
        partnerTiersSwitch.onchange = () => {
          if (partnerWrap) partnerWrap.classList.toggle('hidden', !partnerTiersSwitch.checked);
        };
      }
      if (partnerOnlyPayingSwitch) {
        partnerOnlyPayingSwitch.checked = s.referral_partner_only_paying ?? true;
      }
      const defaultPartnerTiers = [
        { min_invites: 10, commission_pct: 10 },
        { min_invites: 25, commission_pct: 20 },
        { min_invites: 50, commission_pct: 35 },
        { min_invites: 100, commission_pct: 50 },
      ];
      let parsedPartnerTiers = defaultPartnerTiers;
      if (s.referral_partner_tiers_json) {
        try {
          const decoded = typeof s.referral_partner_tiers_json === 'string'
            ? JSON.parse(s.referral_partner_tiers_json)
            : s.referral_partner_tiers_json;
          if (Array.isArray(decoded) && decoded.length >= 4) parsedPartnerTiers = decoded;
          else if (Array.isArray(decoded) && decoded.length > 0) {
            parsedPartnerTiers = defaultPartnerTiers.map((def, idx) => decoded[idx] || def);
          }
        } catch (e) {}
      }
      [1, 2, 3, 4].forEach((lvl, idx) => {
        const tierObj = parsedPartnerTiers[idx] || defaultPartnerTiers[idx];
        const minInp = $(`settingPartnerTier${lvl}Min`);
        const pctInp = $(`settingPartnerTier${lvl}Pct`);
        if (minInp) minInp.value = tierObj.min_invites ?? defaultPartnerTiers[idx].min_invites;
        if (pctInp) pctInp.value = Math.min(50, tierObj.commission_pct ?? defaultPartnerTiers[idx].commission_pct);
      });

      const supContact = $('settingSupportContact');
      if (supContact) supContact.value = s.support_contact || '';

      // Tutorial Channel URL, Routing Tutorial URL & Client App Overrides
      const tutChannelInp = $('settingTutorialChannelUrl');
      if (tutChannelInp) tutChannelInp.value = s.tutorial_channel_url || '';

      const routingTutInp = $('settingRoutingTutorialUrl');
      if (routingTutInp) routingTutInp.value = s.routing_tutorial_url || '';

      renderAdminExtraAppCards();

      let appOverrides = null;
      if (s.client_apps_json) {
        try {
          appOverrides = typeof s.client_apps_json === 'string' ? JSON.parse(s.client_apps_json) : s.client_apps_json;
        } catch (e) {}
      }

      for (const [os, appIds] of Object.entries(OS_APPS_MAP)) {
        const recSelect = $(`appRecommended_${os}`);
        if (recSelect) {
          const recVal = appOverrides?.recommended?.[os] || (os === 'windows' ? appOverrides?.recommended?.desktop : '') || '';
          recSelect.value = recVal;
          window.adminActions.updateRecommendedAppButton(os, recVal, 'recommended');
        }
        const altSelect = $(`appAlternative_${os}`);
        if (altSelect) {
          const altVal = appOverrides?.alternative?.[os] || (os === 'windows' ? appOverrides?.alternative?.desktop : '') || '';
          altSelect.value = altVal;
          window.adminActions.updateRecommendedAppButton(os, altVal, 'alternative');
        }
        const thirdSelect = $(`appThird_${os}`);
        if (thirdSelect) {
          const thirdVal = appOverrides?.third?.[os] || (os === 'windows' ? appOverrides?.third?.desktop : '') || '';
          thirdSelect.value = thirdVal;
          window.adminActions.updateRecommendedAppButton(os, thirdVal, 'third');
        }
        const osSource = appOverrides ? (appOverrides[os] || (os === 'windows' ? appOverrides.desktop : null)) : null;
        for (const appId of appIds) {
          const item = osSource?.[appId] || (appOverrides?.[appId] ? { enabled: true, download_url: appOverrides[appId], tutorial_url: '' } : null);
          const downloadEl = $(`appDownload_${os}_${appId}`);
          const downloadPortableEl = $(`appDownloadPortable_${os}_${appId}`);
          const downloadExtraEl = $(`appDownloadExtra_${os}_${appId}`);
          const versionEl = $(`appVersion_${os}_${appId}`);
          if (item) {
            if (downloadEl) downloadEl.value = item.download_url || '';
            if (downloadPortableEl) downloadPortableEl.value = item.download_portable_url || '';
            if (downloadExtraEl) downloadExtraEl.value = item.download_extra_url || '';
            if (versionEl && item.version) versionEl.value = item.version;
          }
          if (versionEl) {
            window.adminActions.updateAppCardVersionBadge(os, appId, versionEl.value);
            if (!versionEl._hasBadgeSync) {
              versionEl.addEventListener('input', (e) => {
                window.adminActions.updateAppCardVersionBadge(os, appId, e.target.value);
              });
              versionEl._hasBadgeSync = true;
            }
          }
        }
      }

      renderAdminTvDnsList(appOverrides?.tv_dns_list);
      renderAdminDnsToolsList(appOverrides?.dns_tools);
      renderAdminPrerequisitesList(appOverrides?.prerequisites);

      adminAppMediaMap = {};
      if (appOverrides?.app_media && typeof appOverrides.app_media === 'object') {
        for (const [aid, entry] of Object.entries(appOverrides.app_media)) {
          const norm = _normalizeAppMediaEntry(entry);
          if (norm.screenshots.length || norm.guide_steps.length) {
            adminAppMediaMap[aid] = norm;
          }
        }
      }
      _injectAdminAppMediaButtons();
      _syncAppMediaCountBadges();

      adminVisualTutorials = _normalizeVisualTutorials(s.visual_tutorials_json);
      renderAdminVisualTutorials();

      _loadAdminTelegramProxies(s.telegram_proxies_json || '[]');

      // Telegram Supergroup Forum Topics
      const topicSettings = {
        settingTopicTopups: s.topic_topups,
        settingTopicOrders: s.topic_orders,
        settingTopicSupport: s.topic_support,
        settingTopicAlerts: s.topic_alerts,
        settingTopicBackups: s.topic_backups,
        settingTopicNodes: s.topic_nodes,
        settingTopicReports: s.topic_reports,
        settingTopicCrypto: s.topic_crypto,
        settingTopicErrors: s.topic_errors,
        settingTopicSmsManual: s.topic_sms_manual,
        settingTopicSmsLogs: s.topic_sms_logs,
      };
      topicInputIds.forEach(id => {
        const inp = $(id);
        if (inp) {
          formatTopicVal(inp, topicSettings[id]);
          if (!inp._hasTopicListeners) {
            inp.addEventListener('focus', () => {
              const num = String(inp.value).match(/\d+/)?.[0] || '';
              inp.value = num;
            });
            inp.addEventListener('blur', () => {
              formatTopicVal(inp, inp.value);
            });
            inp._hasTopicListeners = true;
          }
        }
      });
      _validateAllWalletInputs();
      _setSettingsDirty(false);
    } catch (e) {}
  }

  async function updateSettingToggle(key, val) {
    try {
      const res = await window.api.saveAdminSettings({ [key]: val });
      if (res && res.ok) {
        if (window.showToast) window.showToast('✓ تنظیم ذخیره شد');
        if (window.hapticFeedback) window.hapticFeedback('success');
      } else {
        if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ذخیره تنظیم'}`);
      }
    } catch (e) {
      if (window.showToast) window.showToast('خطا در ذخیره تنظیم');
    }
  }

  $('settingMaintSwitch')?.addEventListener('change', async (e) => {
    const isMaint = e.target.checked;
    const newMode = isMaint ? 'closed' : 'open';
    const accInp = $('settingAccessMode');
    if (accInp) accInp.value = newMode;
    window.adminActions.renderAccessModeUI(newMode);
    try {
      const res = await window.api.saveAdminSettings({ maintenance: isMaint, access_mode: newMode });
      if (res && res.ok) {
        if (window.showToast) window.showToast(isMaint ? '🔒 حالت تعمیرات فعال شد (دسترسی ربات بسته شد)' : '✅ حالت تعمیرات غیرفعال شد (دسترسی عمومی)');
        if (window.hapticFeedback) window.hapticFeedback('success');
      }
    } catch (err) {
      if (window.showToast) window.showToast('خطا در ذخیره وضعیت تعمیرات');
    }
  });
  $('settingCardSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('card_enabled', e.target.checked);
  });
  $('settingCryptoSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('crypto_enabled', e.target.checked);
  });
  $('settingTrialSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('trial_enabled', e.target.checked);
  });
  $('settingRefSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('referral_enabled', e.target.checked);
  });
  $('settingRefRenewCommission')?.addEventListener('change', (e) => {
    updateSettingToggle('referral_renew_commission_enabled', e.target.checked);
  });
  $('settingSupportDirectSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('support_direct_enabled', e.target.checked);
  });
  $('settingStarsSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('stars_enabled', e.target.checked);
  });
  $('settingCardAutoSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('card_auto_enabled', e.target.checked);
  });
  $('settingCardManualReceiptSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('card_manual_receipt_enabled', e.target.checked);
  });
  $('settingCardRequirePhoneSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('card_require_phone_verification', e.target.checked);
  });
  $('settingCardPhoneIranSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('card_phone_iran_only', e.target.checked);
  });
  $('settingBirthdayRewardSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('birthday_reward_enabled', e.target.checked);
  });
  $('settingJoinGateSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('join_gate_enabled', e.target.checked);
  });
  $('settingCustomPlanSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('custom_plan_enabled', e.target.checked);
  });
  $('settingLoyaltyEnabled')?.addEventListener('change', (e) => {
    updateSettingToggle('loyalty_enabled', e.target.checked);
  });
  $('settingAccessMode')?.addEventListener('change', (e) => {
    updateSettingToggle('access_mode', e.target.value);
  });
  $('settingAutoCleanReportsSwitch')?.addEventListener('change', (e) => {
    updateSettingToggle('auto_clean_reports', e.target.checked);
  });

  function _serializeSquadMaintenanceJson() {
    let uuids = [];
    try {
      const parsed = JSON.parse($('settingSquadMaintUuids')?.value || '[]');
      if (Array.isArray(parsed)) uuids = parsed;
    } catch (_) {}
    return JSON.stringify({
      enabled: $('settingSquadMaintEnabled')?.checked ?? false,
      squad_uuids: uuids,
      message: $('settingSquadMaintMessage')?.value?.trim() || '',
    });
  }

  async function handleSaveAllSettings() {
    const isMaint = $('settingMaintSwitch')?.checked ?? false;
    let accessModeVal = $('settingAccessMode')?.value || 'open';
    if (isMaint) {
      accessModeVal = 'closed';
    } else if (accessModeVal === 'closed') {
      accessModeVal = 'open';
    }

    const payload = {
      maintenance: isMaint,
      access_mode: accessModeVal,
      card_enabled: $('settingCardSwitch')?.checked ?? true,
      card_auto_enabled: $('settingCardAutoSwitch')?.checked ?? false,
      card_manual_receipt_enabled: $('settingCardManualReceiptSwitch')?.checked ?? true,
      sms_webhook_secret: (() => {
        const inp = $('settingSmsWebhookSecret');
        const v = inp?.value?.trim() || '';
        if (v.startsWith('••••')) return undefined;
        if (!v && inp?.dataset?.secretConfigured === '1') return undefined;
        return v;
      })(),
      sms_forwarder_app: $('settingSmsForwarderApp')?.value || 'forapp',
      card_require_phone_verification: $('settingCardRequirePhoneSwitch')?.checked ?? true,
      card_phone_iran_only: $('settingCardPhoneIranSwitch')?.checked ?? true,
      auto_clean_reports: $('settingAutoCleanReportsSwitch')?.checked ?? true,
      birthday_reward_enabled: $('settingBirthdayRewardSwitch')?.checked ?? true,
      birthday_reward_traffic_gb: parseInt($('settingBirthdayRewardTraffic')?.value || '2', 10),
      birthday_reward_discount_percent: parseInt($('settingBirthdayRewardDiscount')?.value || '20', 10),
      birthday_custom_message: $('settingBirthdayMessage')?.value?.trim() || '',
      card_blubank_color: $('settingBluBankColor')?.value || 'blue',
      card_graphical_view_enabled: $('settingCardGraphicalSwitch')?.checked ?? true,
      card_template: $('settingCardTemplate')?.value || 'blubank',
      default_squad_uuid: $('settingDefaultSquadUuid')?.value || '',
      join_gate_enabled: $('settingJoinGateSwitch')?.checked ?? false,
      join_gate_channel: $('settingJoinGateChannel')?.value?.trim() || '',
      custom_plan_enabled: $('settingCustomPlanSwitch')?.checked ?? true,
      custom_plan_price_per_gb: parseInt($('settingCustomPlanPricePerGb')?.value || '4500', 10),
      custom_plan_price_per_day: parseInt($('settingCustomPlanPricePerDay')?.value || '1000', 10),
      custom_plan_base_price: parseInt($('settingCustomPlanBasePrice')?.value || '100000', 10),
      custom_plan_extra_device_percent: parseInt($('settingCustomPlanExtraDevicePercent')?.value || '15', 10),
      custom_plan_min_gb: parseInt($('settingCustomPlanMinGb')?.value || '5', 10),
      custom_plan_max_gb: parseInt($('settingCustomPlanMaxGb')?.value || '300', 10),
      custom_plan_min_days: parseInt($('settingCustomPlanMinDays')?.value || '10', 10),
      custom_plan_max_days: parseInt($('settingCustomPlanMaxDays')?.value || '180', 10),
      custom_plan_allowed_squads: $('settingCustomPlanAllowedSquads')?.value?.trim() || '',
      timezone: $('settingAppTimezone')?.value || 'Asia/Tehran',
      custom_plan_volume_tiers_json: JSON.stringify([
        {
          min_gb: parseInt($('settingCustomPlanTier1MinGb')?.value || '51', 10),
          max_gb: Math.max(1, parseInt($('settingCustomPlanTier2MinGb')?.value || '101', 10) - 1),
          discount_percent: parseInt($('settingCustomPlanTier1Discount')?.value || '10', 10),
        },
        {
          min_gb: parseInt($('settingCustomPlanTier2MinGb')?.value || '101', 10),
          max_gb: Math.max(1, parseInt($('settingCustomPlanTier3MinGb')?.value || '201', 10) - 1),
          discount_percent: parseInt($('settingCustomPlanTier2Discount')?.value || '20', 10),
        },
        {
          min_gb: parseInt($('settingCustomPlanTier3MinGb')?.value || '201', 10),
          max_gb: 999999,
          discount_percent: parseInt($('settingCustomPlanTier3Discount')?.value || '30', 10),
        },
      ]),
      loyalty_enabled: $('settingLoyaltyEnabled')?.checked ?? true,
      loyalty_tiers_json: JSON.stringify({
        bronze: {
          min_spent: 0,
          discount_percent: 0,
        },
        silver: {
          min_spent: parseInt($('loyalty_silver_spent')?.value || '300000', 10),
          discount_percent: parseInt($('loyalty_silver_pct')?.value || '3', 10),
        },
        gold: {
          min_spent: parseInt($('loyalty_gold_spent')?.value || '700000', 10),
          discount_percent: parseInt($('loyalty_gold_pct')?.value || '5', 10),
        },
        platinum: {
          min_spent: parseInt($('loyalty_platinum_spent')?.value || '1500000', 10),
          discount_percent: parseInt($('loyalty_platinum_pct')?.value || '8', 10),
        },
        ruby: {
          min_spent: parseInt($('loyalty_ruby_spent')?.value || '3000000', 10),
          discount_percent: parseInt($('loyalty_ruby_pct')?.value || '10', 10),
        },
        emerald: {
          min_spent: parseInt($('loyalty_emerald_spent')?.value || '6000000', 10),
          discount_percent: parseInt($('loyalty_emerald_pct')?.value || '12', 10),
        },
        diamond: {
          min_spent: parseInt($('loyalty_diamond_spent')?.value || '10000000', 10),
          discount_percent: parseInt($('loyalty_diamond_pct')?.value || '15', 10),
        },
      }),
      store_logo_url: $('settingStoreLogoUrl')?.value?.trim() || '',
      invoice_company_name: $('settingInvoiceCompanyName')?.value?.trim() || '',
      history_page_size: parseInt($('settingHistoryPageSize')?.value || '15', 10),
      promo_dns_enabled: $('settingPromoDnsEnabled')?.checked ?? false,
      promo_dns_title: $('settingPromoDnsTitle')?.value?.trim() || '',
      promo_dns_desc: $('settingPromoDnsDesc')?.value?.trim() || '',
      promo_dns_url: $('settingPromoDnsUrl')?.value?.trim() || '',
      crypto_enabled: $('settingCryptoSwitch')?.checked ?? false,
      stars_enabled: $('settingStarsSwitch')?.checked ?? false,
      stars_rate_toman: parseInt($('settingStarsRate')?.value || '1500', 10),
      trial_enabled: $('settingTrialSwitch')?.checked ?? true,
      referral_enabled: $('settingRefSwitch')?.checked ?? true,
      referral_renew_commission_enabled: $('settingRefRenewCommission')?.checked ?? false,
      support_direct_enabled: $('settingSupportDirectSwitch')?.checked ?? true,
      user_hourly_country_tracking: $('settingUserHourlyCountrySwitch')?.checked ?? true,
      card_number: $('settingCardNumber')?.value?.trim() || '',
      card_holder: $('settingCardHolder')?.value?.trim() || '',
      topup_min_amount: parseInt($('settingMinTopup')?.value || '20000', 10),
      usdt_rate_toman: parseInt($('settingUsdtRate')?.value || '95000', 10),
      eur_rate_toman: parseInt($('settingEurRate')?.value || '105000', 10),
      ton_rate_toman: parseInt($('settingTonRate')?.value || '0', 10),
      ton_wallet_address: $('settingTonWallet')?.value?.trim() || '',
      trx_enabled: $('settingTrxSwitch')?.checked ?? true,
      trx_rate_toman: parseInt($('settingTrxRate')?.value || '0', 10),
      trx_wallet_address: $('settingTrxWallet')?.value?.trim() || '',
      pol_enabled: $('settingPolSwitch')?.checked ?? true,
      pol_rate_toman: parseInt($('settingPolRate')?.value || '0', 10),
      pol_wallet_address: $('settingPolWallet')?.value?.trim() || '',
      bnb_enabled: $('settingBnbSwitch')?.checked ?? false,
      bnb_rate_toman: parseInt($('settingBnbRate')?.value || '0', 10),
      bnb_wallet_address: $('settingBnbWallet')?.value?.trim() || '',
      doge_enabled: $('settingDogeSwitch')?.checked ?? false,
      doge_rate_toman: parseInt($('settingDogeRate')?.value || '0', 10),
      doge_wallet_address: $('settingDogeWallet')?.value?.trim() || '',
      sol_enabled: $('settingSolSwitch')?.checked ?? false,
      sol_rate_toman: parseInt($('settingSolRate')?.value || '0', 10),
      sol_wallet_address: $('settingSolWallet')?.value?.trim() || '',
      xrp_enabled: $('settingXrpSwitch')?.checked ?? false,
      xrp_rate_toman: parseInt($('settingXrpRate')?.value || '0', 10),
      xrp_wallet_address: $('settingXrpWallet')?.value?.trim() || '',
      xlm_enabled: $('settingXlmSwitch')?.checked ?? false,
      xlm_rate_toman: parseInt($('settingXlmRate')?.value || '0', 10),
      xlm_wallet_address: $('settingXlmWallet')?.value?.trim() || '',
      crypto_auto_rate_sync_enabled: $('settingCryptoAutoRateSyncSwitch')?.checked ?? false,
      crypto_auto_rate_max_delta_pct: Math.min(50, Math.max(3, parseInt($('settingCryptoAutoRateMaxDeltaPct')?.value || '15', 10) || 15)),
      public_status_channel: $('settingPublicStatusChannel')?.value?.trim() || '',
      secondary_backup_channel: $('settingSecondaryBackupChannel')?.value?.trim() || '',
      backup_telegram_keep_count: Math.min(20, Math.max(1, parseInt($('settingBackupKeepCount')?.value || '5', 10) || 5)),
      flash_sale_enabled: $('settingFlashSaleEnabled')?.checked ?? false,
      flash_sale_discount_pct: Math.min(80, Math.max(0, parseInt($('settingFlashSaleDiscountPct')?.value || '0', 10) || 0)),
      flash_sale_min_gb: Math.min(5000, Math.max(0, parseInt($('settingFlashSaleMinGb')?.value || '0', 10) || 0)),
      flash_sale_title: $('settingFlashSaleTitle')?.value?.trim() || '',
      flash_sale_ends_at: $('settingFlashSaleEndsAt')?.value?.trim() || '',
      wallet_bonus_enabled: $('settingWalletBonusEnabled')?.checked ?? false,
      wallet_bonus_percent: Math.min(100, Math.max(0, parseInt($('settingWalletBonusPercent')?.value || '0', 10) || 0)),
      wallet_bonus_min_amount: Math.max(0, parseInt($('settingWalletBonusMinAmount')?.value || '0', 10) || 0),
      wallet_bonus_ends_at: $('settingWalletBonusEndsAt')?.value?.trim() || '',
      squad_maintenance_json: _serializeSquadMaintenanceJson(),
      metrics_token: (() => {
        const inp = $('settingMetricsToken');
        const v = inp?.value?.trim() || '';
        if (v.startsWith('••••')) return undefined;
        if (!v && inp?.dataset?.secretConfigured === '1') return undefined;
        return v;
      })(),
      admin_roles_json: $('settingAdminRolesJson')?.value?.trim() || '{}',
      trial_traffic_gb: parseInt($('settingTrialTraffic')?.value || '1', 10),
      trial_duration_days: parseInt($('settingTrialDays')?.value || '1', 10),
      referral_reward_gb: parseInt($('settingRefReward')?.value || '5', 10),
      referral_commission_percent: Math.min(50, Math.max(0, parseInt($('settingRefCommissionPct')?.value || '0', 10) || 0)),
      referral_partner_tiers_enabled: $('settingRefPartnerTiersEnabled')?.checked ?? false,
      referral_partner_only_paying: $('settingRefPartnerOnlyPaying')?.checked ?? true,
      referral_partner_tiers_json: JSON.stringify([
        {
          id: 'bronze',
          name_fa: 'همکار برنزی',
          name_en: 'Bronze Partner',
          min_invites: Math.max(1, parseInt($('settingPartnerTier1Min')?.value || '10', 10) || 10),
          commission_pct: Math.min(50, Math.max(0, parseInt($('settingPartnerTier1Pct')?.value || '10', 10) || 0)),
        },
        {
          id: 'silver',
          name_fa: 'همکار نقره‌ای',
          name_en: 'Silver Partner',
          min_invites: Math.max(1, parseInt($('settingPartnerTier2Min')?.value || '25', 10) || 25),
          commission_pct: Math.min(50, Math.max(0, parseInt($('settingPartnerTier2Pct')?.value || '20', 10) || 0)),
        },
        {
          id: 'gold',
          name_fa: 'همکار طلایی',
          name_en: 'Gold Partner',
          min_invites: Math.max(1, parseInt($('settingPartnerTier3Min')?.value || '50', 10) || 50),
          commission_pct: Math.min(50, Math.max(0, parseInt($('settingPartnerTier3Pct')?.value || '35', 10) || 0)),
        },
        {
          id: 'diamond',
          name_fa: 'همکار الماس',
          name_en: 'Diamond Partner',
          min_invites: Math.max(1, parseInt($('settingPartnerTier4Min')?.value || '100', 10) || 100),
          commission_pct: Math.min(50, Math.max(0, parseInt($('settingPartnerTier4Pct')?.value || '50', 10) || 0)),
        },
      ]),
      support_contact: $('settingSupportContact')?.value?.trim() || '',
      topic_topups: parseTopicVal($('settingTopicTopups')?.value),
      topic_orders: parseTopicVal($('settingTopicOrders')?.value),
      topic_support: parseTopicVal($('settingTopicSupport')?.value),
      topic_alerts: parseTopicVal($('settingTopicAlerts')?.value),
      topic_backups: parseTopicVal($('settingTopicBackups')?.value),
      topic_nodes: parseTopicVal($('settingTopicNodes')?.value),
      topic_reports: parseTopicVal($('settingTopicReports')?.value),
      topic_crypto: parseTopicVal($('settingTopicCrypto')?.value),
      topic_errors: parseTopicVal($('settingTopicErrors')?.value),
      topic_sms_manual: parseTopicVal($('settingTopicSmsManual')?.value),
      topic_sms_logs: parseTopicVal($('settingTopicSmsLogs')?.value),
      client_apps_json: (() => {
        const clientAppsObj = {
          recommended: {
            ios: $('appRecommended_ios')?.value || '',
            android: $('appRecommended_android')?.value || '',
            windows: $('appRecommended_windows')?.value || '',
            desktop: $('appRecommended_windows')?.value || '',
            macos: $('appRecommended_macos')?.value || '',
            linux: $('appRecommended_linux')?.value || '',
            openwrt: $('appRecommended_openwrt')?.value || ''
          },
          alternative: {
            ios: $('appAlternative_ios')?.value || '',
            android: $('appAlternative_android')?.value || '',
            windows: $('appAlternative_windows')?.value || '',
            desktop: $('appAlternative_windows')?.value || '',
            macos: $('appAlternative_macos')?.value || '',
            linux: $('appAlternative_linux')?.value || '',
            openwrt: $('appAlternative_openwrt')?.value || ''
          },
          third: {
            ios: $('appThird_ios')?.value || '',
            android: $('appThird_android')?.value || '',
            windows: $('appThird_windows')?.value || '',
            desktop: $('appThird_windows')?.value || '',
            macos: $('appThird_macos')?.value || '',
            linux: $('appThird_linux')?.value || '',
            openwrt: $('appThird_openwrt')?.value || ''
          }
        };
        for (const [os, appIds] of Object.entries(OS_APPS_MAP)) {
          clientAppsObj[os] = {};
          for (const appId of appIds) {
            const downloadEl = $(`appDownload_${os}_${appId}`);
            const downloadPortableEl = $(`appDownloadPortable_${os}_${appId}`);
            const downloadExtraEl = $(`appDownloadExtra_${os}_${appId}`);
            const versionEl = $(`appVersion_${os}_${appId}`);
            const downloadUrl = downloadEl?.value?.trim() || '';
            const downloadPortableUrl = downloadPortableEl?.value?.trim() || '';
            const downloadExtraUrl = downloadExtraEl?.value?.trim() || '';
            clientAppsObj[os][appId] = {
              enabled: Boolean(downloadUrl || downloadPortableUrl || downloadExtraUrl),
              download_url: downloadUrl,
              download_portable_url: downloadPortableUrl,
              download_extra_url: downloadExtraUrl,
              tutorial_url: '',
              version: versionEl?.value?.trim() || ''
            };
          }
        }
        clientAppsObj.desktop = clientAppsObj.windows;

        syncAdminTvDnsFromDom();
        const tvDnsList = currentAdminTvDnsList.filter(d => (d.name || d.primary || d.secondary));
        clientAppsObj.tv_dns_list = tvDnsList;

        const dnsToolsObj = {};
        DEFAULT_DNS_CHANGER_TOOLS.forEach(tool => {
          const urlEl = $(`appDnsToolUrl_${tool.id}`);
          const verEl = $(`appDnsToolVersion_${tool.id}`);
          const url = urlEl?.value?.trim() || '';
          const version = verEl?.value?.trim() || '';
          if (url || version) {
            dnsToolsObj[tool.id] = { url, version };
          }
        });
        clientAppsObj.dns_tools = dnsToolsObj;

        const prereqObj = {};
        PREREQUISITES_DATA.forEach(group => {
          group.items.forEach(item => {
            const urlEl = $(`appPrereqUrl_${item.id}`);
            const verEl = $(`appPrereqVersion_${item.id}`);
            const url = urlEl?.value?.trim() || '';
            const version = verEl?.value?.trim() || '';
            if (url || version) {
              prereqObj[item.id] = { url, version };
            }
          });
        });
        clientAppsObj.prerequisites = prereqObj;

        const cleanAppMedia = {};
        for (const [aid, entry] of Object.entries(adminAppMediaMap || {})) {
          const norm = _normalizeAppMediaEntry(entry);
          if (norm.screenshots.length || norm.guide_steps.length) {
            cleanAppMedia[aid] = norm;
          }
        }
        clientAppsObj.app_media = cleanAppMedia;

        return JSON.stringify(clientAppsObj);
      })(),
    };

    _syncAdminVisualTutorialsFromDom();
    payload.visual_tutorials_json = JSON.stringify(_serializeVisualTutorials());

    if ($('settingTutorialChannelUrl')) {
      payload.tutorial_channel_url = $('settingTutorialChannelUrl').value.trim();
    }
    if ($('settingRoutingTutorialUrl')) {
      payload.routing_tutorial_url = $('settingRoutingTutorialUrl').value.trim();
    }
    if ($('settingTelegramProxiesJson')) {
      payload.telegram_proxies_json = $('settingTelegramProxiesJson').value.trim() || '[]';
    }

    const saveBtns = [$('saveAllSettingsBtn'), $('saveAllSettingsTopBtn')];
    saveBtns.forEach(b => { if (b) { b.disabled = true; b.innerText = 'در حال ذخیره...'; } });

    try {
      const res = await window.api.saveAdminSettings(payload);
      if (res && res.ok) {
        topicInputIds.forEach(id => {
          const inp = $(id);
          if (inp) formatTopicVal(inp, inp.value);
        });
        _setSettingsDirty(false);
        const expiredStale = Number(res.expired_stale_invoices || 0);
        const warnList = Array.isArray(res.warnings) ? res.warnings.filter(Boolean) : [];
        if (window.showToast) {
          if (warnList.length > 0) {
            window.showToast(warnList[0]);
          } else if (expiredStale > 0) {
            window.showToast(`✅ تنظیمات ذخیره شد و ${expiredStale} فاکتور معلق قدیمی منقضی گردید.`);
          } else {
            window.showToast('✅ تمامی تنظیمات با موفقیت ذخیره شدند.');
          }
        }
        if (window.hapticFeedback) window.hapticFeedback('success');
      } else {
        if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ثبت تنظیمات'}`);
        if (window.hapticFeedback) window.hapticFeedback('error');
      }
    } catch (e) {
      if (window.showToast) window.showToast('خطای شبکه در ذخیره تنظیمات');
    } finally {
      const mainBtn = $('saveAllSettingsBtn');
      const topBtn = $('saveAllSettingsTopBtn');
      if (mainBtn) {
        mainBtn.disabled = false;
        mainBtn.innerHTML = '<svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg><span>ذخیره تنظیمات</span>';
      }
      if (topBtn) {
        topBtn.disabled = false;
        topBtn.innerHTML = '<svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg><span>ذخیره فوری</span>';
      }
    }
  }

  $('saveAllSettingsBtn')?.addEventListener('click', handleSaveAllSettings);
  $('saveAllSettingsTopBtn')?.addEventListener('click', handleSaveAllSettings);

  // Settings Accordion Boxes toggle handled by window.adminActions.toggleSettingsBox

  // Crypto rates modal trigger in settings handled declaratively via data-act="adminActions.openCryptoRatesModal"


  // --- 9. Broadcast Modal & Live Report Modal ---
  const openBroadcastModalBtn = $('openBroadcastModalBtn');

  let broadcastPollTimer = null;
  function clearBroadcastPoll() {
    if (broadcastPollTimer) {
      clearInterval(broadcastPollTimer);
      broadcastPollTimer = null;
    }
  }

  openBroadcastModalBtn?.addEventListener('click', async () => {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('admin', 'settings_ops_modals');
    }
    const broadcastModal = $('broadcastModal');
    if (broadcastModal) broadcastModal.classList.remove('hidden');
    if (window.hapticFeedback) window.hapticFeedback('impact');
  });

  window.updateBroadcastPhotoPreview = function(url) {
    const box = $('broadcastPhotoPreviewBox');
    const img = $('broadcastPhotoPreviewImg');
    if (!box || !img) return;
    const cleanUrl = (url || '').trim();
    if (cleanUrl) {
      img.src = cleanUrl;
      box.classList.remove('hidden');
    } else {
      box.classList.add('hidden');
      img.src = '';
    }
  };

  window.handleBroadcastPhotoUpload = function(event) {
    const file = event.target?.files?.[0];
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      if (window.showToast) window.showToast('حجم تصویر نباید بیشتر از 5 مگابایت باشد.');
      return;
    }
    const reader = new FileReader();
    reader.onload = function(e) {
      const base64 = e.target?.result;
      if (base64) {
        const inp = $('broadcastPhotoInput');
        if (inp) inp.value = base64;
        window.updateBroadcastPhotoPreview(base64);
      }
    };
    reader.readAsDataURL(file);
  };

  window.clearBroadcastPhoto = function() {
    const inp = $('broadcastPhotoInput');
    const fileInp = $('broadcastPhotoFileInput');
    if (inp) inp.value = '';
    if (fileInp) fileInp.value = '';
    window.updateBroadcastPhotoPreview('');
  };

  function _bindBroadcastModalInner() {
    const broadcastModal = $('broadcastModal');
    if (!broadcastModal || broadcastModal.dataset.broadcastBound === '1') return;
    broadcastModal.dataset.broadcastBound = '1';
    const broadcastReportModal = $('broadcastReportModal');
    const closeBroadcastBtn = $('closeBroadcastBtn');
    const sendBroadcastBtn = $('sendBroadcastBtn');
    const closeBroadcastReportBtn = $('closeBroadcastReportBtn');
    const dismissReportModalBtn = $('dismissReportModalBtn');

    closeBroadcastBtn?.addEventListener('click', () => {
      broadcastModal.classList.add('hidden');
    });

    closeBroadcastReportBtn?.addEventListener('click', () => {
      clearBroadcastPoll();
      broadcastReportModal?.classList.add('hidden');
    });
    dismissReportModalBtn?.addEventListener('click', () => {
      clearBroadcastPoll();
      broadcastReportModal?.classList.add('hidden');
    });

    document.querySelectorAll('.broadcast-audience-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.broadcast-audience-btn').forEach(b => {
          b.className = 'broadcast-audience-btn px-2.5 py-1 rounded-xl card-inset t-muted hover:t-main text-[10.5px] font-medium transition border border-card-border';
        });
        btn.className = 'broadcast-audience-btn px-2.5 py-1 rounded-xl bg-blue-600 text-white font-bold text-[10.5px] transition border border-blue-500 shadow-sm';
        currentBroadcastTarget = btn.getAttribute('data-target') || 'all';

        const labelMap = {
          all: 'کل کاربران ربات',
          active: 'کاربران با سرویس فعال',
          expired: 'کاربران منقضی شده',
          buyers: 'خریداران قبلی',
          balance: 'کاربران دارای موجودی کیف پول',
        };
        const targetLabel = $('broadcastTargetLabel');
        if (targetLabel) targetLabel.innerText = labelMap[currentBroadcastTarget] || 'کاربران';

        if (window.hapticFeedback) window.hapticFeedback('impact');
      });
    });

    sendBroadcastBtn?.addEventListener('click', async () => {
      const txt = $('broadcastTextArea')?.value?.trim();
      const photo = $('broadcastPhotoInput')?.value?.trim() || '';
      if (!txt && !photo) {
        if (window.showToast) window.showToast('لطفاً متن یا تصویر پیام را وارد کنید.');
        return;
      }
      sendBroadcastBtn.disabled = true;
      sendBroadcastBtn.innerText = 'در حال آماده‌سازی و ارسال...';

      try {
        const res = await window.api.broadcastMessage(txt, currentBroadcastTarget, photo);
        if (res && res.ok && res.broadcast_id) {
          broadcastModal.classList.add('hidden');
          const txtEl = $('broadcastTextArea');
          if (txtEl) txtEl.value = '';
          window.clearBroadcastPhoto();

          if (broadcastReportModal) {
            broadcastReportModal.classList.remove('hidden');
            const targetEl = $('reportTargetLabel');
            if (targetEl) targetEl.innerText = res.stats?.target_label || 'همه کاربران';
            const totalEl = $('reportTotalCount');
            if (totalEl) totalEl.innerText = `${formatNumber(res.stats?.total || 0)} نفر`;
            const sentEl = $('reportSentCount');
            if (sentEl) sentEl.innerText = '0 پیام';
            const failEl = $('reportFailedCount');
            if (failEl) failEl.innerText = '0';
            const statusEl = $('reportStatusText');
            if (statusEl) statusEl.innerText = 'در حال ارسال پیام‌ها...';
            const pBar = $('reportProgressBar');
            if (pBar) pBar.style.width = '10%';
            const pText = $('reportPercentText');
            if (pText) pText.innerText = '0%';

            const bId = res.broadcast_id;
            clearBroadcastPoll();
            broadcastPollTimer = setInterval(async () => {
              try {
                const statusRes = await window.api.getBroadcastStatus(bId);
                if (statusRes && statusRes.ok && statusRes.stats) {
                  const s = statusRes.stats;
                  if (sentEl) sentEl.innerText = `${formatNumber(s.sent || 0)} پیام`;
                  if (failEl) failEl.innerText = formatNumber(s.failed || 0);

                  const total = s.total || 1;
                  const processed = (s.sent || 0) + (s.failed || 0);
                  const pct = Math.min(100, Math.round((processed / total) * 100));

                  if (pBar) pBar.style.width = `${pct}%`;
                  if (pText) pText.innerText = `${pct}%`;

                  if (s.is_completed) {
                    clearBroadcastPoll();
                    if (statusEl) statusEl.innerText = '✅ ارسال پیام همگانی پایان یافت';
                    if (window.hapticFeedback) window.hapticFeedback('success');
                  }
                }
              } catch (err) {
                clearBroadcastPoll();
              }
            }, 600);
          }
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ارسال پیام'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (err) {
        if (window.showToast) window.showToast('خطای شبکه در ارسال پیام همگانی');
      } finally {
        sendBroadcastBtn.disabled = false;
        sendBroadcastBtn.innerHTML = '<span>🚀</span><span>شروع ارسال همگانی</span>';
      }
    });
  }

  _bindBroadcastModalInner();
  if (typeof window.registerPartialOnLoad === 'function') {
    window.registerPartialOnLoad('admin/settings_ops_modals', _bindBroadcastModalInner);
  }

  // Explicit event listeners for Admin App Tabs and Due Date buttons
  document.querySelectorAll('.admin-app-os-tab').forEach(btn => {
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      const id = btn.id || '';
      const os = id.replace('adminAppTab_', '');
      if (os) window.switchAdminAppsTab(os);
    });
  });

  // --- System Settings Enhancements: Subtabs, Live Search, Sticky Save & Wallet Validation ---
  let _activeSettingsSubtab = 'general';
  let _settingsDirty = false;

  const _SETTINGS_SUBTAB_BTNS = {
    general: 'subtabBtnSettingsGeneral',
    finance: 'subtabBtnSettingsFinance',
    growth: 'subtabBtnSettingsGrowth',
    apps: 'subtabBtnSettingsApps',
  };

  const _AUTO_SAVED_SETTING_IDS = new Set([
    'settingMaintSwitch', 'settingCardSwitch', 'settingCryptoSwitch', 'settingTrialSwitch',
    'settingRefSwitch', 'settingRefRenewCommission', 'settingSupportDirectSwitch',
    'settingStarsSwitch', 'settingCardAutoSwitch', 'settingCardManualReceiptSwitch',
    'settingCardRequirePhoneSwitch', 'settingCardPhoneIranSwitch', 'settingBirthdayRewardSwitch',
    'settingJoinGateSwitch', 'settingCustomPlanSwitch', 'settingLoyaltyEnabled',
    'settingAccessMode', 'settingAutoCleanReportsSwitch', 'adminSettingsSearchInput',
  ]);

  const _WALLET_RULES = {
    settingTonWallet: {
      re: /^(?:[EUk0]Q[A-Za-z0-9_-]{46}|-?\d+:[a-fA-F0-9]{64})$/,
      ok: '✓ فرمت آدرس TON معتبر است',
      bad: 'فرمت معتبر TON باید UQ.../EQ... (48 کاراکتر) یا 0:... باشد.',
    },
    settingTrxWallet: {
      re: /^T[1-9A-HJ-NP-Za-km-z]{33}$/,
      ok: '✓ فرمت آدرس ترون (TRC20) معتبر است',
      bad: 'آدرس ترون باید با T شروع شود و 34 کاراکتر Base58 باشد.',
    },
    settingPolWallet: {
      re: /^0x[a-fA-F0-9]{40}$/,
      ok: '✓ فرمت آدرس پالیگان (EVM) معتبر است',
      bad: 'آدرس پالیگان باید با 0x و 42 کاراکتر هگز باشد.',
    },
    settingBnbWallet: {
      re: /^0x[a-fA-F0-9]{40}$/,
      ok: '✓ فرمت آدرس BSC (BEP-20) معتبر است',
      hint: val => (/^bnb1/i.test(val)
        ? 'آدرس bnb1 متعلق به Beacon Chain قدیمی است؛ آدرس 0x شبکه BEP-20 را وارد کنید.'
        : 'آدرس BNB (BEP-20) باید با 0x و 42 کاراکتر هگز باشد.'),
    },
    settingDogeWallet: {
      re: /^[D9A][1-9A-HJ-NP-Za-km-z]{33}$/,
      ok: '✓ فرمت آدرس شبکه اصلی دوج‌کوین معتبر است',
      hint: val => (/^0x/i.test(val)
        ? 'آدرس 0x متعلق به توکن BEP-20 است؛ حتماً آدرس اصلی Dogecoin (شروع با D) را وارد کنید.'
        : 'آدرس دوج‌کوین باید 34 کاراکتر Base58 (معمولاً با D) باشد.'),
    },
    settingSolWallet: {
      re: /^[1-9A-HJ-NP-Za-km-z]{32,44}$/,
      ok: '✓ فرمت آدرس سولانا معتبر است',
      hint: val => (/^0x/i.test(val)
        ? 'آدرس 0x مربوط به شبکه‌های EVM است؛ آدرس Base58 سولانا را وارد کنید.'
        : 'آدرس سولانا باید 32 تا 44 کاراکتر Base58 باشد.'),
    },
    settingXrpWallet: {
      re: /^r[1-9A-HJ-NP-Za-km-z]{24,34}$/,
      ok: '✓ فرمت آدرس ریپل (XRPL) معتبر است',
      hint: val => (/^0x/i.test(val)
        ? 'آدرس 0x مربوط به شبکه‌های EVM است؛ آدرس اصلی XRPL (شروع با r) را وارد کنید.'
        : 'آدرس ریپل باید با r شروع شود و 25 تا 35 کاراکتر Base58 باشد.'),
    },
    settingXlmWallet: {
      re: /^G[A-Z2-7]{55}$/,
      ok: '✓ فرمت آدرس استلار (Stellar) معتبر است',
      hint: val => (/^0x/i.test(val)
        ? 'آدرس 0x مربوط به شبکه‌های EVM است؛ کلید عمومی استلار (56 کاراکتر شروع با G) را وارد کنید.'
        : 'آدرس استلار باید با حرف بزرگ G شروع شود و دقیقاً 56 کاراکتر Base32 باشد.'),
    },
  };

  function _validateWalletInput(inp) {
    if (!inp?.id) return;
    const rule = _WALLET_RULES[inp.id];
    const badge = $(`walletStatus_${inp.id}`);
    if (!rule || !badge) return;
    const val = (inp.value || '').trim();
    if (!val) {
      badge.className = 'text-[10px] mt-1 block hidden';
      badge.textContent = '';
      return;
    }
    const isValid = rule.re.test(val);
    if (isValid) {
      badge.className = 'text-[10px] mt-1 block t-success font-medium';
      badge.textContent = rule.ok;
    } else {
      badge.className = 'text-[10px] mt-1 block t-danger font-medium';
      badge.textContent = `⚠️ ${typeof rule.hint === 'function' ? rule.hint(val) : rule.bad}`;
    }
  }

  function _validateAllWalletInputs() {
    Object.keys(_WALLET_RULES).forEach(id => _validateWalletInput($(id)));
  }

  function _normFaSearch(s) {
    return String(s || '')
      .toLowerCase()
      .replace(/ي/g, 'ی')
      .replace(/ك/g, 'ک')
      .replace(/‌/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function _syncSettingsSubtabButtons() {
    Object.entries(_SETTINGS_SUBTAB_BTNS).forEach(([key, btnId]) => {
      const btn = $(btnId);
      if (!btn) return;
      const isAct = key === _activeSettingsSubtab;
      btn.classList.toggle('is-active', isAct);
      btn.setAttribute('aria-selected', isAct ? 'true' : 'false');
    });
  }

  function _applyAdminSettingsVisibility() {
    const tabPane = $('tab-admin-settings');
    if (!tabPane) return;
    const rawQuery = $('adminSettingsSearchInput')?.value || '';
    const query = _normFaSearch(rawQuery);
    const clearBtn = $('adminSettingsSearchClearBtn');
    const emptyEl = $('adminSettingsSearchEmpty');
    if (clearBtn) clearBtn.classList.toggle('hidden', !query);

    const boxes = tabPane.querySelectorAll('.settings-box[data-settings-group]');
    let matchCount = 0;
    boxes.forEach(box => {
      const body = box.querySelector('.settings-box-body');
      const chevron = box.querySelector('.settings-box-chevron');
      if (query) {
        const haystack = _normFaSearch(`${box.dataset.settingsKeywords || ''} ${box.textContent || ''}`);
        const hit = query.split(' ').every(tok => haystack.includes(tok));
        box.classList.toggle('hidden', !hit);
        if (hit) {
          matchCount += 1;
          if (body && body.classList.contains('hidden')) {
            body.classList.remove('hidden');
            chevron?.classList.add('rotate-180');
            box.dataset.searchOpened = '1';
          }
        } else if (box.dataset.searchOpened === '1') {
          body?.classList.add('hidden');
          chevron?.classList.remove('rotate-180');
          delete box.dataset.searchOpened;
        }
      } else {
        if (box.dataset.searchOpened === '1') {
          body?.classList.add('hidden');
          chevron?.classList.remove('rotate-180');
          delete box.dataset.searchOpened;
        }
        const inGroup = box.dataset.settingsGroup === _activeSettingsSubtab;
        box.classList.toggle('hidden', !inGroup);
      }
    });
    if (emptyEl) emptyEl.classList.toggle('hidden', !query || matchCount > 0);
  }

  function _syncSettingsStickySaveBar() {
    const tabPane = $('tab-admin-settings');
    const stickyBar = $('settingsStickySaveBar');
    const headerPill = $('settingsHeaderDirtyPill');
    const isTabOpen = Boolean(tabPane && !tabPane.classList.contains('hidden'));
    if (headerPill) headerPill.classList.toggle('hidden', !_settingsDirty);
    if (stickyBar) stickyBar.classList.toggle('hidden', !(_settingsDirty && isTabOpen));
  }

  function _setSettingsDirty(dirty) {
    _settingsDirty = Boolean(dirty);
    _syncSettingsStickySaveBar();
  }

  function _markSettingsDirty() {
    if (!window._adminSettingsLoaded) return;
    _setSettingsDirty(true);
  }

  const _settingsPaneEl = $('tab-admin-settings');
  if (_settingsPaneEl) {
    const _onSettingsFieldMutated = (e) => {
      const target = e.target;
      if (!target) return;
      if (target.id && _WALLET_RULES[target.id]) {
        _validateWalletInput(target);
      }
      if (target.id && _AUTO_SAVED_SETTING_IDS.has(target.id)) return;
      _markSettingsDirty();
    };
    _settingsPaneEl.addEventListener('input', _onSettingsFieldMutated);
    _settingsPaneEl.addEventListener('change', _onSettingsFieldMutated);
    new MutationObserver(_syncSettingsStickySaveBar).observe(_settingsPaneEl, {
      attributes: true,
      attributeFilter: ['class'],
    });
  }
  _syncSettingsSubtabButtons();
  _applyAdminSettingsVisibility();


  function _updateAdminCardBankBadge(rawCard) {
    const badge = $('settingCardBankBadge');
    if (!badge) return;
    const bank = typeof window.resolveIranianBankFromCard === 'function'
      ? window.resolveIranianBankFromCard(rawCard, 'fa')
      : null;
    if (!bank) {
      badge.classList.add('hidden');
      badge.textContent = '';
      return;
    }
    badge.className = `badge ${bank.badgeClass} text-[10.5px] font-bold`;
    badge.textContent = `🏦 ${bank.name_fa}`;
    badge.classList.remove('hidden');
  }

  const _SUBADMIN_ROLE_CATALOG = {
    support: {
      title: 'نقش پشتیبان',
      shortLabel: 'پشتیبان',
      badge: 'Support',
      badgeCls: 's-info-soft border',
      icon: '/static/img/icons/support.svg?v=fl2',
      subtitle: 'مدیریت کاربران، نشست‌ها، اشتراک و پاسخگویی تیکت‌ها',
      allowed: [
        'مشاهده داشبورد و آمار کلی فروش/مصرف',
        'جستجو، مشاهده و ویرایش پروفایل کاربران',
        'تغییر حجم و زمان اشتراک، لینک ساب و قطع نشست‌ها',
        'حذف یا مسدودسازی کاربر و مدیریت اکانت تست',
        'مشاهده و بررسی لاگ عملیات ادمین',
      ],
      restricted: [
        'تغییر موجودی کیف پول و تایید/رد فیش‌های واریزی',
        'ساخت یا ویرایش بسته‌ها، کد تخفیف و کمپین‌ها',
        'تنظیمات سیستم، نودها، متریک و بازیابی بکاپ',
      ],
    },
    finance: {
      title: 'نقش مدیر مالی',
      shortLabel: 'مالی',
      badge: 'Finance',
      badgeCls: 's-success-soft border',
      icon: '/static/img/icons/finance.svg?v=fl2',
      subtitle: 'تایید واریزی‌ها، کیف پول، تعرفه‌ها، کوپن و کمپین',
      allowed: [
        'مشاهده داشبورد، نمودارهای درآمد و گزارش مالی',
        'تایید/رد فیش‌های واریزی و استعلام تراکنش‌های کریپتو',
        'شارژ یا کسر موجودی کیف پول کاربران',
        'مدیریت کامل سرویس‌ها/تعرفه‌ها، کدهای تخفیف و کمپین‌ها',
        'مشاهده و بررسی لاگ عملیات ادمین',
      ],
      restricted: [
        'ویرایش مستقیم حجم/مدت اشتراک، لینک ساب یا حذف کاربر',
        'تنظیمات سیستم، نودها، مدیریت تیم ادمین‌ها و بازیابی بکاپ',
      ],
    },
    superadmin: {
      title: 'نقش مدیرکل',
      shortLabel: 'مدیرکل',
      badge: 'Superadmin',
      badgeCls: 's-warn-soft border',
      icon: '/static/img/icons/crown.svg?v=fl2',
      subtitle: 'دسترسی کامل به تمام بخش‌ها، زیرساخت و تنظیمات امنیتی',
      allowed: [
        'دسترسی نامحدود به تمام ماژول‌های مدیریت کاربران و مالی',
        'تغییر تنظیمات کلی ربات، درگاه‌ها، اسکوادها و ظاهر مینی‌اپ',
        'مدیریت نودها، سرورها، توکن‌ها و سلامت سیستم',
        'افزودن/حذف ادمین‌های فرعی و بازیابی بکاپ دیتابیس',
      ],
      restricted: [],
    },
  };

  let _activeRoleModalKey = 'support';

  function _readAdminRolesObj() {
    const raw = $('settingAdminRolesJson')?.value?.trim() || '{}';
    try {
      const parsed = JSON.parse(raw);
      return (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) ? parsed : {};
    } catch (_) {
      return {};
    }
  }

  function _syncAdminRbacSelectedRoleUI(role) {
    const cleanRole = _SUBADMIN_ROLE_CATALOG[role] ? role : 'support';
    const inp = $('adminRbacAddRole');
    const lbl = $('adminRbacAddRoleLabel');
    if (inp) inp.value = cleanRole;
    if (lbl) lbl.textContent = _SUBADMIN_ROLE_CATALOG[cleanRole].shortLabel;
  }

  function _renderAdminRbacList() {
    const box = $('adminRbacList');
    if (!box) return;
    const roles = _readAdminRolesObj();
    const entries = Object.entries(roles);
    if (!entries.length) {
      box.innerHTML = '<div class="text-[11px] t-muted card-inset border border-dashed border-[var(--card-border)] rounded-xl p-2.5 text-center">ادمین فرعی تعریف نشده است</div>';
      return;
    }
    box.innerHTML = entries.map(([tid, role]) => {
      const cleanRole = _SUBADMIN_ROLE_CATALOG[role] ? role : 'support';
      const m = _SUBADMIN_ROLE_CATALOG[cleanRole];
      return `
        <div class="card-inset rounded-xl px-2.5 py-2 border border-[var(--card-border)] flex items-center justify-between gap-2 text-[11px]">
          <button type="button" data-act="adminActions.removeAdminRbacEntry" data-arg="${esc(tid)}" class="s-danger-soft border p-1.5 rounded-lg transition active:scale-95 shrink-0 flex items-center justify-center" title="حذف ادمین فرعی" aria-label="حذف ادمین فرعی">
            <img src="/static/img/icons/trash.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
          </button>
          <div class="flex items-center gap-2 min-w-0">
            <button type="button" data-act="adminActions.openSubAdminRoleModal" data-arg="${esc(cleanRole)}" class="badge ${m.badgeCls} text-[10px] font-bold hover:opacity-85 transition shrink-0" title="مشاهده مجوزهای نقش">
              ${esc(m.shortLabel)}
            </button>
            <code class="font-sans num-bidi t-main font-bold" dir="ltr">${esc(tid)}</code>
            <img src="${m.icon}" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="${esc(m.shortLabel)}" />
          </div>
        </div>
      `;
    }).join('');
  }

  const _AUDIT_ACTION_LABELS = {
    modify_user: 'ویرایش اشتراک کاربر',
    modify_user_subscription: 'تغییر حجم/زمان اشتراک',
    create_user: 'ایجاد کاربر جدید',
    delete_user: 'حذف کامل کاربر',
    edit_user_profile: 'ویرایش پروفایل کاربر',
    wallet_charge: 'شارژ کیف پول',
    wallet_deduct: 'کسر از کیف پول',
    reset_trial: 'ریست اشتراک تست',
    topup_approve: 'تایید فیش واریزی',
    topup_reject: 'رد فیش واریزی',
    plan_save: 'ذخیره سرویس/تعرفه',
    plan_delete: 'حذف سرویس/تعرفه',
    coupon_save: 'ذخیره کد تخفیف',
    settings_save: 'ذخیره تنظیمات سیستم',
    backup_restore: 'بازیابی فایل بکاپ',
  };

  function _formatAuditActionName(action) {
    const raw = String(action || '').trim();
    return _AUDIT_ACTION_LABELS[raw] || raw || 'سایر عملیات';
  }

  function _buildTehranIsoFromParts(dateStr, timeStr) {
    const cleanDate = String(dateStr || '').trim();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(cleanDate)) return '';
    const cleanTime = /^\d{2}:\d{2}$/.test(String(timeStr || '').trim()) ? String(timeStr).trim() : '23:59';
    return `${cleanDate}T${cleanTime}:00+03:30`;
  }

  function _extractTehranPartsFromIso(isoStr) {
    const raw = String(isoStr || '').trim();
    if (!raw) return null;
    const direct = raw.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/);
    if (direct && (raw.includes('+03:30') || raw.includes('+0330'))) {
      return { date: direct[1], time: direct[2], iso: raw };
    }
    const dt = new Date(raw);
    if (Number.isNaN(dt.getTime())) return null;
    const tehranDt = new Date(dt.getTime() + 210 * 60 * 1000);
    const yyyy = tehranDt.getUTCFullYear();
    const mm = String(tehranDt.getUTCMonth() + 1).padStart(2, '0');
    const dd = String(tehranDt.getUTCDate()).padStart(2, '0');
    const hh = String(tehranDt.getUTCHours()).padStart(2, '0');
    const mi = String(tehranDt.getUTCMinutes()).padStart(2, '0');
    return { date: `${yyyy}-${mm}-${dd}`, time: `${hh}:${mi}`, iso: `${yyyy}-${mm}-${dd}T${hh}:${mi}:00+03:30` };
  }

  function _formatTehranIsoDisplay(isoStr) {
    const raw = String(isoStr || '').trim();
    if (!raw) return 'انتخاب تاریخ و ساعت پایان...';
    if (typeof window.formatLocalizedDate === 'function') {
      const formatted = window.formatLocalizedDate(raw, { withTime: true });
      if (formatted) return formatted;
    }
    return raw;
  }

  function _syncFlashSaleEndsAtDisplay() {
    const val = $('settingFlashSaleEndsAt')?.value?.trim() || '';
    const lbl = $('flashSaleEndsAtDisplayLabel');
    if (!lbl) return;
    if (!val) {
      lbl.textContent = 'انتخاب تاریخ و ساعت پایان...';
      lbl.classList.remove('t-accent', 'font-bold');
      lbl.classList.add('t-muted');
    } else {
      lbl.textContent = _formatTehranIsoDisplay(val);
      lbl.classList.remove('t-muted');
      lbl.classList.add('t-accent', 'font-bold');
    }
  }

  let _auditState = { offset: 0, limit: 25, total: 0, actions: [], logs: [] };

  async function _fetchAuditLogs(offset = 0) {
    const listEl = $('auditLogsListContainer');
    const totalEl = $('auditLogsTotalBadge');
    const pageEl = $('auditLogPageInfo');
    const prevBtn = $('auditLogPrevBtn');
    const nextBtn = $('auditLogNextBtn');
    const actionInp = $('auditLogActionFilter');
    const queryInp = $('auditLogQueryInput');
    if (!listEl) return;

    _auditState.offset = Math.max(0, Number(offset || 0));
    const params = {
      limit: _auditState.limit,
      offset: _auditState.offset,
    };
    if (actionInp?.value?.trim()) params.action = actionInp.value.trim();
    if (queryInp?.value?.trim()) params.q = queryInp.value.trim();

    if (totalEl) totalEl.textContent = 'در حال دریافت...';
    listEl.innerHTML = '<div class="p-6 text-center t-muted text-[11px]">در حال دریافت لاگ‌ها...</div>';

    let res;
    try {
      res = await api?.getAdminLogs?.(params);
    } catch (err) {
      res = { ok: false, error: err?.message || 'خطا در دریافت لاگ‌ها' };
    }
    const d = (res && res.data && typeof res.data === 'object') ? res.data : res;
    if (!res || !res.ok || d?.ok === false) {
      const errMsg = d?.error || res?.error || 'خطا در دریافت لاگ‌ها';
      if (totalEl) totalEl.textContent = 'خطا در دریافت اطلاعات';
      listEl.innerHTML = `<div class="p-6 text-center t-danger text-[11px]">${window.escapeHtml?.(errMsg)}</div>`;
      return;
    }

    _auditState.total = Number(d?.total || 0);
    _auditState.actions = Array.isArray(d?.actions) ? d.actions : [];
    _auditState.logs = Array.isArray(d?.logs) ? d.logs : [];

    const fmt = window.formatNumber || (n => String(n));
    const curPage = Math.floor(_auditState.offset / _auditState.limit) + 1;
    const maxPage = Math.max(1, Math.ceil(_auditState.total / _auditState.limit));
    if (totalEl) {
      totalEl.textContent = _auditState.total > 0
        ? `${fmt(_auditState.total)} رویداد ثبت‌شده`
        : 'هیچ رویدادی یافت نشد';
    }
    if (pageEl) pageEl.textContent = `${fmt(curPage)} / ${fmt(maxPage)}`;
    if (prevBtn) prevBtn.disabled = _auditState.offset <= 0;
    if (nextBtn) nextBtn.disabled = (_auditState.offset + _auditState.limit) >= _auditState.total;

    const logs = _auditState.logs;
    if (!logs.length) {
      listEl.innerHTML = '<div class="p-6 text-center t-muted text-[11px]">موردی مطابق فیلتر یافت نشد.</div>';
      return;
    }

    listEl.innerHTML = logs.map((log, idx) => {
      const dt = log.created_at_jalali || (log.created_at ? (window.formatLocalizedDate?.(log.created_at, { withTime: true }) || String(log.created_at).slice(0, 16).replace('T', ' ')) : '—');
      const actionLabel = _formatAuditActionName(log.action);
      return `
        <div role="button" tabindex="0" data-act="adminActions.openAuditLogDetail" data-arg="${idx}" data-keys="enter-space" data-keydown="adminActions.openAuditLogDetail" data-keydown-arg="${idx}" class="w-full text-right card-inset hover:border-cyan-500/40 rounded-2xl p-2.5 border border-[var(--card-border)] space-y-1.5 transition cursor-pointer active:scale-[0.99]">
          <div class="w-full flex items-center justify-between gap-2 text-[10.5px]">
            <span class="t-muted font-sans num-bidi" dir="ltr">${esc(dt)}</span>
            <span class="badge s-info-soft border font-sans font-bold text-[10px]" dir="ltr">${esc(actionLabel)}</span>
          </div>
          <div class="text-[11px] t-main leading-relaxed line-clamp-2 break-words">${esc(log.detail || '—')}</div>
          <div class="w-full flex items-center justify-between gap-3 text-[10px] t-muted font-sans num-bidi text-left" dir="ltr">
            <span dir="ltr">Admin: <b>${esc(log.admin_id)}</b></span>
            ${log.target_user_id ? `<span dir="ltr">Target: <b>${esc(log.target_user_id)}</b></span>` : '<span></span>'}
          </div>
        </div>
      `;
    }).join('');
  }

  Object.assign(window.adminActions, {
    async openSubAdminRoleModal(roleArg = 'support') {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const chosen = roleArg === 'current' ? ($('adminRbacAddRole')?.value || 'support') : String(roleArg || 'support');
      const roleKey = _SUBADMIN_ROLE_CATALOG[chosen] ? chosen : 'support';
      _activeRoleModalKey = roleKey;
      const meta = _SUBADMIN_ROLE_CATALOG[roleKey];

      ['support', 'finance', 'superadmin'].forEach(k => {
        const tabBtn = $(`subAdminRoleTab_${k}`);
        if (!tabBtn) return;
        const active = k === roleKey;
        tabBtn.className = active
          ? 'py-1.5 rounded-xl font-bold bg-blue-600 text-white shadow-sm transition flex items-center justify-center gap-1'
          : 'py-1.5 rounded-xl font-bold t-muted hover:t-main transition flex items-center justify-center gap-1';
      });

      const iconBox = $('subAdminRoleModalIconBox');
      const iconImg = $('subAdminRoleModalIcon');
      const titleEl = $('subAdminRoleModalTitle');
      const badgeEl = $('subAdminRoleModalBadge');
      const subEl = $('subAdminRoleModalSubtitle');
      const allowedList = $('subAdminRoleAllowedList');
      const restrictedCard = $('subAdminRoleRestrictedCard');
      const restrictedList = $('subAdminRoleRestrictedList');
      const selectBtnLbl = $('subAdminRoleSelectBtnLabel');
      const directTidInp = $('subAdminRoleDirectTidInput');

      if (iconBox) iconBox.className = `w-8 h-8 rounded-xl ${meta.badgeCls} flex items-center justify-center shrink-0`;
      if (iconImg) iconImg.src = meta.icon;
      if (titleEl) titleEl.textContent = meta.title;
      if (badgeEl) {
        badgeEl.className = `badge ${meta.badgeCls} text-[10px]`;
        badgeEl.textContent = meta.badge;
      }
      if (subEl) subEl.textContent = meta.subtitle;
      if (allowedList) {
        allowedList.innerHTML = meta.allowed.map(item => `
          <li class="flex items-start gap-1.5">
            <span class="t-success font-bold shrink-0">✓</span>
            <span>${esc(item)}</span>
          </li>
        `).join('');
      }
      if (restrictedCard && restrictedList) {
        if (meta.restricted.length) {
          restrictedCard.classList.remove('hidden');
          restrictedList.innerHTML = meta.restricted.map(item => `
            <li class="flex items-start gap-1.5">
              <span class="t-danger font-bold shrink-0">✕</span>
              <span>${esc(item)}</span>
            </li>
          `).join('');
        } else {
          restrictedCard.classList.add('hidden');
          restrictedList.innerHTML = '';
        }
      }
      if (directTidInp) {
        const mainTid = $('adminRbacAddTid')?.value?.trim();
        if (mainTid && !directTidInp.value.trim()) directTidInp.value = mainTid;
      }

      $('adminSubAdminRoleModal')?.classList.remove('hidden');
      window.hapticFeedback?.('selection');
    },

    closeSubAdminRoleModal() {
      $('adminSubAdminRoleModal')?.classList.add('hidden');
    },

    confirmSubAdminRoleSelection() {
      _syncAdminRbacSelectedRoleUI(_activeRoleModalKey);
      this.closeSubAdminRoleModal();
      window.showToast?.(`نقش ${_SUBADMIN_ROLE_CATALOG[_activeRoleModalKey]?.shortLabel || ''} انتخاب شد.`);
      window.hapticFeedback?.('success');
    },

    assignDirectSubAdminFromModal() {
      const tid = String($('subAdminRoleDirectTidInput')?.value || '').trim();
      const hiddenInp = $('settingAdminRolesJson');
      if (!/^-?\d+$/.test(tid)) {
        window.showToast?.('شناسه تلگرام باید فقط عدد باشد', 'warning');
        return;
      }
      const roles = _readAdminRolesObj();
      roles[tid] = _activeRoleModalKey;
      if (hiddenInp) hiddenInp.value = JSON.stringify(roles);
      _syncAdminRbacSelectedRoleUI(_activeRoleModalKey);
      if ($('subAdminRoleDirectTidInput')) $('subAdminRoleDirectTidInput').value = '';
      if ($('adminRbacAddTid')) $('adminRbacAddTid').value = '';
      _renderAdminRbacList();
      _markSettingsDirty();
      this.closeSubAdminRoleModal();
      window.hapticFeedback?.('success');
    },

    addAdminRbacEntry() {
      const tidInp = $('adminRbacAddTid');
      const roleInp = $('adminRbacAddRole');
      const hiddenInp = $('settingAdminRolesJson');
      const tid = String(tidInp?.value || '').trim();
      const role = String(roleInp?.value || 'support').trim().toLowerCase();
      if (!/^-?\d+$/.test(tid)) {
        window.showToast?.('شناسه تلگرام باید فقط عدد باشد', 'warning');
        return;
      }
      const roles = _readAdminRolesObj();
      roles[tid] = role;
      if (hiddenInp) hiddenInp.value = JSON.stringify(roles);
      if (tidInp) tidInp.value = '';
      _renderAdminRbacList();
      _markSettingsDirty();
    },

    removeAdminRbacEntry(tid) {
      const hiddenInp = $('settingAdminRolesJson');
      const roles = _readAdminRolesObj();
      delete roles[String(tid)];
      if (hiddenInp) hiddenInp.value = JSON.stringify(roles);
      _renderAdminRbacList();
      _markSettingsDirty();
    },

    async openFlashSaleExpiryModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const dateInp = $('flashSaleModalDateInp');
      const timeInp = $('flashSaleModalTimeInp');
      const curIso = $('settingFlashSaleEndsAt')?.value?.trim() || '';
      const parsed = _extractTehranPartsFromIso(curIso) || _extractTehranPartsFromIso(new Date(Date.now() + 24 * 3600 * 1000).toISOString());
      if (dateInp && parsed) dateInp.value = parsed.date;
      if (timeInp && parsed) timeInp.value = parsed.time;
      this.syncFlashSaleModalPreview();
      $('flashSaleExpiryModal')?.classList.remove('hidden');
      window.hapticFeedback?.('selection');
    },

    closeFlashSaleExpiryModal() {
      $('flashSaleExpiryModal')?.classList.add('hidden');
    },

    applyFlashSalePresetHours(hours) {
      const h = Number(hours || 24);
      const targetIso = new Date(Date.now() + h * 3600 * 1000).toISOString();
      const parts = _extractTehranPartsFromIso(targetIso);
      if (!parts) return;
      if ($('flashSaleModalDateInp')) $('flashSaleModalDateInp').value = parts.date;
      if ($('flashSaleModalTimeInp')) $('flashSaleModalTimeInp').value = parts.time;
      this.syncFlashSaleModalPreview();
      window.hapticFeedback?.('selection');
    },

    stepFlashSaleField(field, delta) {
      const dateInp = $('flashSaleModalDateInp');
      const timeInp = $('flashSaleModalTimeInp');
      const dStr = dateInp?.value || _extractTehranPartsFromIso(new Date().toISOString())?.date;
      const tStr = timeInp?.value || '23:59';
      if (!dStr) return;
      const [y, m, d] = dStr.split('-').map(Number);
      const [hh, mi] = tStr.split(':').map(Number);
      const dt = new Date(Date.UTC(y, (m || 1) - 1, d || 1, Number.isFinite(hh) ? hh : 23, Number.isFinite(mi) ? mi : 59));
      const step = Number(delta || 0);
      if (field === 'day') dt.setUTCDate(dt.getUTCDate() + step);
      else if (field === 'month') dt.setUTCMonth(dt.getUTCMonth() + step);
      else if (field === 'hour') dt.setUTCHours(dt.getUTCHours() + step);
      const nextDate = `${dt.getUTCFullYear()}-${String(dt.getUTCMonth() + 1).padStart(2, '0')}-${String(dt.getUTCDate()).padStart(2, '0')}`;
      const nextTime = `${String(dt.getUTCHours()).padStart(2, '0')}:${String(dt.getUTCMinutes()).padStart(2, '0')}`;
      if (dateInp) dateInp.value = nextDate;
      if (timeInp) timeInp.value = nextTime;
      this.syncFlashSaleModalPreview();
      window.hapticFeedback?.('selection');
    },

    setFlashSaleTimePreset(timeStr = '23:59') {
      const clean = /^\d{2}:\d{2}$/.test(String(timeStr || '')) ? String(timeStr) : '23:59';
      if ($('flashSaleModalTimeInp')) $('flashSaleModalTimeInp').value = clean;
      this.syncFlashSaleModalPreview();
      window.hapticFeedback?.('selection');
    },

    syncFlashSaleModalPreview() {
      const dateVal = $('flashSaleModalDateInp')?.value || '';
      const timeVal = $('flashSaleModalTimeInp')?.value || '23:59';
      const iso = _buildTehranIsoFromParts(dateVal, timeVal);
      const dayEl = $('flashSaleModalDayDisp');
      const monthEl = $('flashSaleModalMonthDisp');
      const hourEl = $('flashSaleModalHourDisp');
      if (iso) {
        try {
          const dt = new Date(iso);
          const faDay = new Intl.DateTimeFormat('fa-IR-u-ca-persian', { timeZone: 'Asia/Tehran', day: 'numeric' }).format(dt);
          const faMonth = new Intl.DateTimeFormat('fa-IR-u-ca-persian', { timeZone: 'Asia/Tehran', month: 'long' }).format(dt);
          if (dayEl) dayEl.textContent = faDay;
          if (monthEl) monthEl.textContent = faMonth;
        } catch (_) {
          if (dayEl) dayEl.textContent = dateVal.slice(8, 10) || '--';
          if (monthEl) monthEl.textContent = dateVal.slice(5, 7) || '--';
        }
      }
      if (hourEl) hourEl.textContent = timeVal;
      const previewEl = $('flashSaleModalPreviewText');
      if (previewEl) {
        previewEl.textContent = iso ? _formatTehranIsoDisplay(iso) : 'تاریخ انتخاب نشده است';
      }
    },

    async confirmFlashSaleExpiryModal() {
      const dateVal = $('flashSaleModalDateInp')?.value || '';
      const timeVal = $('flashSaleModalTimeInp')?.value || '23:59';
      const iso = _buildTehranIsoFromParts(dateVal, timeVal);
      if (!iso) {
        window.showToast?.('لطفاً تاریخ و ساعت معتبر انتخاب کنید.', 'warning');
        return;
      }
      const hiddenInp = $('settingFlashSaleEndsAt');
      if (hiddenInp) hiddenInp.value = iso;
      _syncFlashSaleEndsAtDisplay();
      this.closeFlashSaleExpiryModal();
      try {
        if (window.api?.saveAdminSettings) {
          const res = await window.api.saveAdminSettings({
            flash_sale_enabled: $('settingFlashSaleEnabled')?.checked ?? false,
            flash_sale_discount_pct: Math.min(80, Math.max(0, parseInt($('settingFlashSaleDiscountPct')?.value || '0', 10) || 0)),
            flash_sale_min_gb: Math.min(5000, Math.max(0, parseInt($('settingFlashSaleMinGb')?.value || '0', 10) || 0)),
            flash_sale_title: $('settingFlashSaleTitle')?.value?.trim() || '',
            flash_sale_ends_at: iso,
          });
          if (res?.ok) {
            window.showToast?.('✅ زمان پایان فروش ویژه ذخیره و اعمال شد.');
            window.hapticFeedback?.('success');
            if (window.refreshAdminPlans) window.refreshAdminPlans();
            return;
          }
        }
      } catch (_) {}
      _markSettingsDirty();
      window.hapticFeedback?.('success');
    },

    async clearFlashSaleExpiryModal() {
      const hiddenInp = $('settingFlashSaleEndsAt');
      if (hiddenInp) hiddenInp.value = '';
      _syncFlashSaleEndsAtDisplay();
      this.closeFlashSaleExpiryModal();
      try {
        if (window.api?.saveAdminSettings) {
          const res = await window.api.saveAdminSettings({ flash_sale_ends_at: '' });
          if (res?.ok) {
            window.showToast?.('✅ زمان پایان فروش ویژه پاک و ذخیره شد.');
            window.hapticFeedback?.('success');
            if (window.refreshAdminPlans) window.refreshAdminPlans();
            return;
          }
        }
      } catch (_) {}
      _markSettingsDirty();
    },

    async openAuditLogsModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('adminAuditLogsModal');
      if (!modal) return;
      modal.classList.remove('hidden');
      const qInp = $('auditLogQueryInput');
      if (qInp && !qInp.dataset.boundAudit) {
        qInp.dataset.boundAudit = '1';
        let timer = null;
        qInp.addEventListener('input', () => {
          if (timer) clearTimeout(timer);
          timer = setTimeout(() => _fetchAuditLogs(0), 250);
        });
      }
      await _fetchAuditLogs(0);
    },

    closeAuditLogsModal() {
      $('adminAuditLogsModal')?.classList.add('hidden');
    },

    async openAuditLogActionPicker() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const listEl = $('auditLogActionPickerList');
      if (!listEl) return;
      const curAction = $('auditLogActionFilter')?.value?.trim() || '';
      const rawActions = Array.isArray(_auditState.actions) ? _auditState.actions : [];
      const rowRenderer = window.renderModalPickerRow;

      const renderOption = (value, title, sub) => {
        const selected = curAction === value;
        if (typeof rowRenderer === 'function') {
          return rowRenderer({
            data: { act: 'adminActions.selectAuditLogActionFilter', arg: value },
            title,
            sub,
            selected,
            isEnglish: false,
            rowDir: 'rtl',
            subDir: 'ltr',
          });
        }
        return `<button type="button" data-act="adminActions.selectAuditLogActionFilter" data-arg="${esc(value)}" class="w-full p-2.5 rounded-xl border border-card-border card-inset text-right text-xs font-bold t-main">${esc(title)}</button>`;
      };

      const rows = [renderOption('', 'همه عملیات‌ها', 'نمایش کامل تمام رویدادها')];
      rawActions.forEach(act => {
        rows.push(renderOption(act, _formatAuditActionName(act), act));
      });
      listEl.innerHTML = rows.join('');
      $('auditLogActionPickerModal')?.classList.remove('hidden');
      window.hapticFeedback?.('selection');
    },

    closeAuditLogActionPicker() {
      $('auditLogActionPickerModal')?.classList.add('hidden');
    },

    selectAuditLogActionFilter(actionVal = '') {
      const cleanVal = String(actionVal || '').trim();
      const hiddenInp = $('auditLogActionFilter');
      const lbl = $('auditLogActionFilterLabel');
      if (hiddenInp) hiddenInp.value = cleanVal;
      if (lbl) lbl.textContent = cleanVal ? _formatAuditActionName(cleanVal) : 'همه عملیات‌ها';
      this.closeAuditLogActionPicker();
      _fetchAuditLogs(0);
    },

    openAuditLogDetail(idx) {
      const row = _auditState.logs[Number(idx)];
      if (!row) return;
      const titleEl = $('auditLogDetailTitle');
      const bodyEl = $('auditLogDetailBody');
      const when = row.created_at_jalali || (row.created_at ? (window.formatLocalizedDate?.(row.created_at, { withTime: true }) || String(row.created_at).slice(0, 16).replace('T', ' ')) : '—');
      const actionTitle = _formatAuditActionName(row.action);
      if (titleEl) titleEl.textContent = actionTitle;
      if (bodyEl) {
        bodyEl.innerHTML = `
          <div class="card-inset p-3 rounded-2xl border border-[var(--card-border)] space-y-2 text-[11px]">
            <div class="flex items-center justify-between gap-2">
              <span class="t-muted">نوع عملیات:</span>
              <span class="badge s-info-soft border font-bold" dir="ltr">${esc(row.action || '—')}</span>
            </div>
            <div class="flex items-center justify-between gap-2">
              <span class="t-muted">زمان ثبت:</span>
              <span class="t-main font-sans num-bidi font-bold" dir="ltr">${esc(when)}</span>
            </div>
            <div class="flex items-center justify-between gap-2">
              <span class="t-muted">شناسه ادمین عامل:</span>
              <button type="button" data-act="adminActions.quickCopy" data-args="${esc(JSON.stringify([String(row.admin_id || ''), 'شناسه ادمین']))}" class="t-accent font-sans num-bidi font-bold hover:underline" dir="ltr">${esc(String(row.admin_id || '—'))}</button>
            </div>
            ${row.target_user_id ? `
            <div class="flex items-center justify-between gap-2">
              <span class="t-muted">کاربر هدف:</span>
              <button type="button" data-act="adminActions.quickCopy" data-args="${esc(JSON.stringify([String(row.target_user_id), 'شناسه کاربر']))}" class="t-accent font-sans num-bidi font-bold hover:underline" dir="ltr">${esc(String(row.target_user_id))}</button>
            </div>` : ''}
          </div>
          <div class="card-inset p-3 rounded-2xl border border-[var(--card-border)] space-y-1">
            <span class="text-[11px] t-muted font-bold block">شرح کامل عملیات:</span>
            <p class="text-xs t-main leading-relaxed whitespace-pre-wrap break-words">${esc(row.detail || 'بدون توضیح')}</p>
          </div>
        `;
      }
      $('auditLogDetailModal')?.classList.remove('hidden');
      window.hapticFeedback?.('light');
    },

    closeAuditLogDetail() {
      $('auditLogDetailModal')?.classList.add('hidden');
    },

    auditLogsPrevPage() {
      _fetchAuditLogs(Math.max(0, _auditState.offset - _auditState.limit));
    },

    auditLogsNextPage() {
      if (_auditState.offset + _auditState.limit < _auditState.total) {
        _fetchAuditLogs(_auditState.offset + _auditState.limit);
      }
    },

    async openBackupRestoreModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'settings_ops_modals');
      }
      const modal = $('adminBackupRestoreModal');
      if (!modal) return;
      $('backupPreviewResultBox')?.classList.add('hidden');
      $('backupExecuteRestoreBtn')?.classList.add('hidden');
      modal.classList.remove('hidden');
    },

    closeBackupRestoreModal() {
      $('adminBackupRestoreModal')?.classList.add('hidden');
    },

    async onBackupRestoreFileSelected(ev) {
      const inp = ev?.target || $('backupRestoreFileInput');
      const file = inp?.files?.[0];
      const statusEl = $('backupRestoreFileStatus');
      $('backupPreviewResultBox')?.classList.add('hidden');
      $('backupExecuteRestoreBtn')?.classList.add('hidden');
      _cachedBackupUpload = null;
      if (!file) {
        statusEl?.classList.add('hidden');
        return;
      }
      try {
        const loaded = await _readBackupFileSafe(file);
        _cachedBackupUpload = loaded;
        if (statusEl) {
          const kb = Math.max(1, Math.round(loaded.size / 1024));
          statusEl.className = 'text-[10.5px] font-medium pt-1 t-success';
          statusEl.textContent = `✅ فایل آماده بررسی است (${loaded.name} — ${kb} KB)`;
          statusEl.classList.remove('hidden');
        }
      } catch (err) {
        if (statusEl) {
          statusEl.className = 'text-[10.5px] font-medium pt-1 t-danger';
          statusEl.textContent = `⚠️ ${err?.message || 'خطا در خواندن فایل انتخاب‌شده'}`;
          statusEl.classList.remove('hidden');
        }
        window.showToast?.(err?.message || 'خطا در خواندن فایل بکاپ', 'error');
      }
    },

    async runBackupDryRunPreview(ev) {
      ev?.preventDefault?.();
      ev?.stopPropagation?.();
      const resBox = $('backupPreviewResultBox');
      const execBtn = $('backupExecuteRestoreBtn');
      const btn = $('backupPreviewBtn');

      if (btn) btn.disabled = true;
      try {
        const built = await _buildBackupPayload();
        if (built.error) {
          window.showToast?.(built.error, 'warning');
          return;
        }
        const res = await api?.previewAdminBackup?.(built.payload);
        if (!res || !res.ok || !res.data?.ok) {
          window.showToast?.(res?.data?.error || 'خطا در پیش‌نمایش بکاپ', 'error');
          if (resBox) resBox.classList.add('hidden');
          if (execBtn) execBtn.classList.add('hidden');
          return;
        }
        const p = res.data.preview || {};
        const c = p.counts || {};
        if (resBox) {
          resBox.innerHTML = `
            <div class="font-bold t-success mb-1">✅ فایل بکاپ معتبر و قابل بازیابی است (حالت Dry-Run)</div>
            <div class="grid grid-cols-2 gap-1.5">
              <div>کاربران: <b class="t-main font-sans num-bidi">${c.users || 0}</b></div>
              <div>سفارشات: <b class="t-main font-sans num-bidi">${c.orders || 0}</b></div>
              <div>پلن‌ها: <b class="t-main font-sans num-bidi">${c.services || 0}</b></div>
              <div>تنظیمات: <b class="t-main font-sans num-bidi">${c.settings || 0}</b></div>
              <div>کل موجودی کیف‌پول‌ها: <b class="t-success font-sans num-bidi">${window.formatNumber?.(p.total_wallet_toman || 0) || p.total_wallet_toman || 0}</b> تومان</div>
              <div>حالت: <b class="t-warn">${p.replace_existing ? 'جایگزینی کامل + اسنپ‌شات' : 'ادغام رکوردهای جدید'}</b></div>
            </div>
          `;
          resBox.classList.remove('hidden');
        }
        if (execBtn) execBtn.classList.remove('hidden');
      } catch (err) {
        window.showToast?.(err?.message || 'خطا در پیش‌نمایش بکاپ', 'error');
      } finally {
        if (btn) btn.disabled = false;
      }
    },

    async executeBackupRestoreConfirm(ev) {
      ev?.preventDefault?.();
      ev?.stopPropagation?.();
      const execBtn = $('backupExecuteRestoreBtn');
      if (execBtn) execBtn.disabled = true;
      try {
        const built = await _buildBackupPayload();
        if (built.error) {
          window.showToast?.(built.error, 'warning');
          return;
        }
        const res = await api?.restoreAdminBackup?.(built.payload);
        if (!res || !res.ok || !res.data?.ok) {
          window.showToast?.(res?.data?.error || 'خطا در بازیابی بکاپ', 'error');
          return;
        }
        _cachedBackupUpload = null;
        window.showToast?.(res.data.message || 'بکاپ با موفقیت بازگردانی شد', 'success');
        $('adminBackupRestoreModal')?.classList.add('hidden');
        window.syncAdminOverview?.(true);
        fetchAdminSettings?.();
      } catch (err) {
        window.showToast?.(err?.message || 'خطا در بازیابی بکاپ', 'error');
      } finally {
        if (execBtn) execBtn.disabled = false;
      }
    },
  });

  // In-memory backup buffer avoids Chromium Android WebView content:// descriptor crashes during fetch()
  let _cachedBackupUpload = null;
  const _MAX_BACKUP_MB = 40;
  const _JSON_B64_THRESHOLD_BYTES = 15 * 1024 * 1024;

  async function _readBackupFileSafe(file) {
    const name = String(file?.name || 'backup.json').trim() || 'backup.json';
    if (!/\.(json|dump|zip)$/i.test(name)) {
      throw new Error('فرمت فایل بکاپ باید .json، .dump یا .zip باشد.');
    }
    if (file.size && file.size > _MAX_BACKUP_MB * 1024 * 1024) {
      throw new Error(`حجم فایل نباید بیشتر از ${_MAX_BACKUP_MB} مگابایت باشد.`);
    }
    let buf;
    if (typeof file.arrayBuffer === 'function') {
      buf = await file.arrayBuffer();
    } else {
      buf = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(new Error('مرورگر امکان خواندن این فایل را نداشت.'));
        reader.readAsArrayBuffer(file);
      });
    }
    if (!buf || !buf.byteLength) {
      throw new Error('فایل انتخاب‌شده خالی یا غیرقابل خواندن است.');
    }
    if (buf.byteLength > _MAX_BACKUP_MB * 1024 * 1024) {
      throw new Error(`حجم فایل نباید بیشتر از ${_MAX_BACKUP_MB} مگابایت باشد.`);
    }
    return { name, bytes: new Uint8Array(buf), size: buf.byteLength };
  }

  function _uint8ToBase64(bytes) {
    const chunkSize = 0x8000;
    const parts = [];
    for (let i = 0; i < bytes.length; i += chunkSize) {
      parts.push(String.fromCharCode.apply(null, bytes.subarray(i, i + chunkSize)));
    }
    return btoa(parts.join(''));
  }

  async function _buildBackupPayload() {
    const fileInp = $('backupRestoreFileInput');
    const pwdInp = $('backupRestorePasswordInput');
    const repChk = $('backupRestoreReplaceChk');
    let entry = _cachedBackupUpload;
    if (!entry) {
      const file = fileInp?.files?.[0];
      if (!file) {
        return { error: 'ابتدا فایل بکاپ (.json یا .zip) را انتخاب کنید' };
      }
      entry = await _readBackupFileSafe(file);
      _cachedBackupUpload = entry;
    }
    const password = pwdInp?.value?.trim() || '';
    const replaceExisting = repChk?.checked !== false;
    if (entry.size <= _JSON_B64_THRESHOLD_BYTES) {
      return {
        payload: {
          filename: entry.name,
          file_b64: _uint8ToBase64(entry.bytes),
          password,
          replace_existing: replaceExisting,
        },
      };
    }
    const fd = new FormData();
    fd.append('file', new Blob([entry.bytes], { type: 'application/octet-stream' }), entry.name);
    if (password) fd.append('password', password);
    fd.append('replace_existing', replaceExisting ? '1' : '0');
    return { payload: fd };
  }

  $('settingCardNumber')?.addEventListener('input', (e) => {
    _updateAdminCardBankBadge(e.target.value);
  });

  function _syncWalletBonusEndsLabel() {
    const inp = $('settingWalletBonusEndsAt');
    const lbl = $('walletBonusEndsLabel');
    if (!lbl) return;
    const val = inp?.value?.trim() || '';
    if (!val) {
      lbl.innerText = 'بدون محدودیت زمانی';
      return;
    }
    const ms = Date.parse(val);
    if (!Number.isFinite(ms) || ms <= Date.now()) {
      lbl.innerText = 'منقضی شده';
      return;
    }
    const hrsLeft = ((ms - Date.now()) / 3600000).toFixed(1);
    lbl.innerText = `فعال تا ${hrsLeft} ساعت دیگر`;
  }
  window._syncWalletBonusEndsLabel = _syncWalletBonusEndsLabel;

  window.setWalletBonusDurationHours = function (hoursVal) {
    const h = Number(hoursVal || 0);
    const inp = $('settingWalletBonusEndsAt');
    if (!inp) return;
    inp.value = h > 0 ? new Date(Date.now() + h * 3600000).toISOString() : '';
    _syncWalletBonusEndsLabel();
    _markSettingsDirty();
    window.hapticFeedback?.('selection');
  };

  function _getSelectedSquadMaintUuids(sourceList = null) {
    if (Array.isArray(sourceList)) return sourceList.map(String);
    try {
      const parsed = JSON.parse($('settingSquadMaintUuids')?.value || '[]');
      return Array.isArray(parsed) ? parsed.map(String) : [];
    } catch (_) {
      return [];
    }
  }

  let _cachedMaintSquads = null;
  let _draftSquadMaintUuids = null;

  function _resolveSquadTargetLabel(selectedUuids) {
    const arr = Array.isArray(selectedUuids) ? selectedUuids : [];
    if (!arr.length) return 'انتخاب نشده';
    if (arr.includes('*')) return 'همه کاربران';
    if (Array.isArray(_cachedMaintSquads) && _cachedMaintSquads.length) {
      const nameById = new Map(_cachedMaintSquads.map(s => [String(s.uuid || ''), String(s.name || '')]));
      const names = arr.map(u => nameById.get(String(u)) || String(u).slice(0, 8)).filter(Boolean);
      if (names.length) return names.join('، ');
    }
    return `${arr.length} دسته`;
  }

  function _syncSquadMaintSummary() {
    const enabled = Boolean($('settingSquadMaintEnabled')?.checked);
    const uuids = _getSelectedSquadMaintUuids();
    const msg = ($('settingSquadMaintMessage')?.value || '').trim();
    const badgeEl = $('squadMaintSummaryBadge');
    const targetsEl = $('squadMaintSummaryTargets');
    const msgEl = $('squadMaintSummaryMessage');
    if (badgeEl) {
      badgeEl.textContent = enabled ? 'فعال' : 'غیرفعال';
      badgeEl.className = enabled
        ? 'px-2 py-0.5 rounded-lg text-[10.5px] font-bold s-danger-soft t-danger border'
        : 'px-2 py-0.5 rounded-lg text-[10.5px] font-bold badge-muted';
    }
    if (targetsEl) targetsEl.textContent = _resolveSquadTargetLabel(uuids);
    if (msgEl) {
      msgEl.textContent = msg || 'متن اطلاعیه‌ای تنظیم نشده است.';
      msgEl.classList.toggle('t-main', Boolean(msg));
      msgEl.classList.toggle('t-muted', !msg);
    }
  }
  window._syncSquadMaintSummary = _syncSquadMaintSummary;

  function _renderSquadMaintModalPreview() {
    const enabled = Boolean($('squadMaintModalEnabled')?.checked);
    const uuids = _draftSquadMaintUuids !== null ? _draftSquadMaintUuids : _getSelectedSquadMaintUuids();
    const msg = ($('squadMaintModalMessage')?.value || '').trim();
    const previewBox = $('squadMaintLivePreview');
    const badgeEl = $('squadMaintPreviewBadge');
    const textEl = $('squadMaintPreviewText');
    if (previewBox) previewBox.classList.toggle('opacity-50', !enabled);
    if (badgeEl) badgeEl.textContent = _resolveSquadTargetLabel(uuids);
    if (textEl) {
      textEl.textContent = msg || 'متن اطلاعیه در اینجا نمایش داده می‌شود...';
      textEl.classList.toggle('opacity-70', !msg);
    }
  }

  function _renderSquadMaintPickerState(squads) {
    const picker = $('squadMaintSquadsPicker');
    const globalBtn = $('squadMaintGlobalBtn');
    const selected = new Set(_draftSquadMaintUuids !== null ? _draftSquadMaintUuids : _getSelectedSquadMaintUuids());
    if (globalBtn) {
      const isGlobal = selected.has('*');
      globalBtn.className = isGlobal
        ? 'px-2.5 py-1 rounded-lg bg-rose-600 text-white border border-rose-500 text-[11px] font-bold shadow-sm transition active:scale-95'
        : 'px-2.5 py-1 rounded-lg card-inset border border-[var(--card-border)] text-[11px] font-bold t-muted hover:t-main transition active:scale-95';
    }
    if (!picker) return;
    if (!Array.isArray(squads) || !squads.length) {
      picker.innerHTML = '<span dir="rtl" class="t-muted">دسته‌ای یافت نشد (می‌توانید اعلان همگانی را انتخاب کنید)</span>';
      _renderSquadMaintModalPreview();
      return;
    }
    picker.innerHTML = squads.map((sq) => {
      const uid = String(sq.uuid || '');
      const name = String(sq.name || uid.slice(0, 8));
      const active = selected.has(uid);
      const cls = active
        ? 's-danger-soft t-danger border-rose-500 font-bold shadow-sm'
        : 'card-inset border-[var(--card-border)] t-muted hover:t-main';
      return `<button type="button" dir="ltr" data-act="toggleSquadMaintUuid" data-arg="${escapeHtml(uid)}" class="px-2.5 py-1 rounded-lg border transition active:scale-95 ${cls}">${escapeHtml(name)}</button>`;
    }).join('');
    _renderSquadMaintModalPreview();
  }

  window._loadSquadMaintPicker = async function () {
    if (_cachedMaintSquads) {
      _renderSquadMaintPickerState(_cachedMaintSquads);
      _syncSquadMaintSummary();
      return;
    }
    try {
      const res = await window.api?.getAdminInternalSquads?.();
      if (res?.ok && Array.isArray(res.data?.squads)) {
        _cachedMaintSquads = res.data.squads;
      } else if (res?.ok && Array.isArray(res.squads)) {
        _cachedMaintSquads = res.squads;
      } else {
        _cachedMaintSquads = [];
      }
    } catch (_) {
      _cachedMaintSquads = [];
    }
    _renderSquadMaintPickerState(_cachedMaintSquads);
    _syncSquadMaintSummary();
  };

  window.toggleSquadMaintGlobal = function () {
    const cur = new Set(_draftSquadMaintUuids !== null ? _draftSquadMaintUuids : _getSelectedSquadMaintUuids());
    if (cur.has('*')) cur.delete('*');
    else { cur.clear(); cur.add('*'); }
    _draftSquadMaintUuids = Array.from(cur);
    if (!$('squadMaintenanceModal') || $('squadMaintenanceModal').classList.contains('hidden')) {
      const inp = $('settingSquadMaintUuids');
      if (inp) inp.value = JSON.stringify(_draftSquadMaintUuids);
      _markSettingsDirty();
    }
    _renderSquadMaintPickerState(_cachedMaintSquads || []);
  };

  window.toggleSquadMaintUuid = function (uuid) {
    if (!uuid) return;
    const cur = new Set(_draftSquadMaintUuids !== null ? _draftSquadMaintUuids : _getSelectedSquadMaintUuids());
    cur.delete('*');
    if (cur.has(uuid)) cur.delete(uuid);
    else cur.add(uuid);
    _draftSquadMaintUuids = Array.from(cur);
    if (!$('squadMaintenanceModal') || $('squadMaintenanceModal').classList.contains('hidden')) {
      const inp = $('settingSquadMaintUuids');
      if (inp) inp.value = JSON.stringify(_draftSquadMaintUuids);
      _markSettingsDirty();
    }
    _renderSquadMaintPickerState(_cachedMaintSquads || []);
  };

  window.adminActions.openSquadMaintModal = async function () {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('admin', 'settings_ops_modals');
    }
    _draftSquadMaintUuids = _getSelectedSquadMaintUuids();
    const modalSw = $('squadMaintModalEnabled');
    const modalMsg = $('squadMaintModalMessage');
    if (modalSw) modalSw.checked = Boolean($('settingSquadMaintEnabled')?.checked);
    if (modalMsg) modalMsg.value = $('settingSquadMaintMessage')?.value || '';
    if (modalSw && !modalSw._previewBound) {
      modalSw._previewBound = true;
      modalSw.addEventListener('change', _renderSquadMaintModalPreview);
    }
    if (modalMsg && !modalMsg._previewBound) {
      modalMsg._previewBound = true;
      modalMsg.addEventListener('input', _renderSquadMaintModalPreview);
    }
    await window._loadSquadMaintPicker();
    _renderSquadMaintPickerState(_cachedMaintSquads || []);
    $('squadMaintenanceModal')?.classList.remove('hidden');
    window.hapticFeedback?.('selection');
  };

  window.adminActions.closeSquadMaintModal = function () {
    _draftSquadMaintUuids = null;
    $('squadMaintenanceModal')?.classList.add('hidden');
  };

  window.adminActions.applySquadMaintModal = function () {
    const sw = $('settingSquadMaintEnabled');
    const msgEl = $('settingSquadMaintMessage');
    const uuidsEl = $('settingSquadMaintUuids');
    if (sw) sw.checked = Boolean($('squadMaintModalEnabled')?.checked);
    if (msgEl) msgEl.value = ($('squadMaintModalMessage')?.value || '').trim();
    if (uuidsEl && Array.isArray(_draftSquadMaintUuids)) {
      uuidsEl.value = JSON.stringify(_draftSquadMaintUuids);
    }
    _draftSquadMaintUuids = null;
    _syncSquadMaintSummary();
    _markSettingsDirty();
    $('squadMaintenanceModal')?.classList.add('hidden');
    window.showToast?.('✅ تنظیمات بنر نگهداری اعمال شد (برای ذخیره نهایی دکمه ذخیره را بزنید)', 'success');
    window.hapticFeedback?.('success');
  };

  let _adminTelegramProxies = [];

  function _normalizeAdminTelegramProxyUrl(rawUrl) {
    const text = String(rawUrl || '').trim();
    if (!text) return null;
    try {
      const normalized = text.replace(/^tg:\/\/proxy\b/i, 'https://t.me/proxy');
      const u = new URL(normalized);
      const host = (u.hostname || '').toLowerCase();
      if (!['t.me', 'telegram.me', 'www.t.me', 'www.telegram.me'].includes(host)) return null;
      if (u.pathname.replace(/\/+$/, '').toLowerCase() !== '/proxy') return null;
      const server = (u.searchParams.get('server') || '').trim();
      const port = parseInt(u.searchParams.get('port') || '', 10);
      const secret = (u.searchParams.get('secret') || '').trim();
      if (!server || !secret || !Number.isInteger(port) || port < 1 || port > 65535) return null;
      const qs = new URLSearchParams({ server, port: String(port), secret }).toString();
      return {
        url: `https://t.me/proxy?${qs}`,
        server,
        port,
      };
    } catch (_) {
      return null;
    }
  }

  function _syncAdminTelegramProxiesInput() {
    const inp = $('settingTelegramProxiesJson');
    if (inp) {
      inp.value = JSON.stringify(_adminTelegramProxies.map(p => ({
        title: p.title,
        url: p.url,
        enabled: p.enabled !== false,
      })));
    }
  }

  function _renderAdminTelegramProxies() {
    const container = $('adminTelegramProxyList');
    _syncAdminTelegramProxiesInput();
    if (!container) return;
    if (!_adminTelegramProxies.length) {
      container.innerHTML = '<div class="text-center py-2.5 text-[11px] t-muted card-inset rounded-xl border border-dashed border-[var(--card-border)]">هنوز پروکسی تلگرامی ثبت نشده است.</div>';
      return;
    }
    container.innerHTML = _adminTelegramProxies.map((item, idx) => {
      const parsed = _normalizeAdminTelegramProxyUrl(item.url);
      const meta = parsed ? `${parsed.server}:${parsed.port}` : item.url;
      return `
        <div class="card-inset rounded-xl p-2.5 border border-[var(--card-border)] flex items-center justify-between gap-2.5">
          <button type="button" data-proxy-del="${idx}" class="p-1.5 rounded-lg s-danger-soft t-danger border hover:opacity-85 transition shrink-0" title="حذف پروکسی" aria-label="حذف پروکسی">${typeof window.uiIcon === 'function' ? window.uiIcon('trash', 'w-3.5 h-3.5') : '🗑'}</button>
          <div class="min-w-0 flex-1 text-left">
            <div class="flex items-center justify-end gap-1.5">
              <span class="px-1.5 py-0.5 rounded-md text-[10px] font-bold s-success-soft t-success shrink-0">فعال</span>
              <span class="font-bold text-xs t-main truncate">${esc(item.title || meta)}</span>
            </div>
            <div dir="ltr" class="text-[10.5px] t-muted font-sans num-bidi truncate mt-0.5">${esc(meta)}</div>
          </div>
        </div>
      `;
    }).join('');
    if (!container._proxyDelegated) {
      container._proxyDelegated = true;
      container.addEventListener('click', (e) => {
        const dBtn = e.target.closest('[data-proxy-del]');
        if (dBtn) {
          const i = parseInt(dBtn.getAttribute('data-proxy-del'), 10);
          if (!Number.isNaN(i)) {
            _adminTelegramProxies.splice(i, 1);
            _renderAdminTelegramProxies();
            _markSettingsDirty();
          }
        }
      });
    }
  }

  function _loadAdminTelegramProxies(raw) {
    _adminTelegramProxies = [];
    try {
      const arr = typeof raw === 'string' ? JSON.parse(raw || '[]') : raw;
      if (Array.isArray(arr)) {
        arr.forEach((p) => {
          const norm = _normalizeAdminTelegramProxyUrl(p?.url || p?.tg_url || (typeof p === 'string' ? p : ''));
          if (norm) {
            _adminTelegramProxies.push({
              title: String(p?.title || '').trim().slice(0, 64) || `${norm.server}:${norm.port}`,
              url: norm.url,
              enabled: p?.enabled !== false,
            });
          }
        });
      }
    } catch (_) {}
    _renderAdminTelegramProxies();
  }

  window.adminActions.addTelegramProxyItem = function () {
    const titleEl = $('adminTelegramProxyTitleInput');
    const urlEl = $('adminTelegramProxyUrlInput');
    const titleVal = (titleEl?.value || '').trim().slice(0, 64);
    const norm = _normalizeAdminTelegramProxyUrl(urlEl?.value || '');
    if (!norm) {
      window.showToast?.('❌ لینک پروکسی نامعتبر است. فرمت مجاز: tg://proxy?... یا https://t.me/proxy?...', 'error');
      return;
    }
    if (_adminTelegramProxies.some(p => p.url === norm.url)) {
      window.showToast?.('⚠️ این پروکسی قبلاً اضافه شده است.', 'warning');
      return;
    }
    _adminTelegramProxies.push({
      title: titleVal || `${norm.server}:${norm.port}`,
      url: norm.url,
      enabled: true,
    });
    if (titleEl) titleEl.value = '';
    if (urlEl) urlEl.value = '';
    _renderAdminTelegramProxies();
    _markSettingsDirty();
    tg?.HapticFeedback?.notificationOccurred?.('success');
  };

  // Global exports
  window.OS_APPS_MAP = OS_APPS_MAP;
  window.CLIENT_APP_META = CLIENT_APP_META;
  window.markAdminSettingsDirty = _markSettingsDirty;
  window.fetchAdminSettings = fetchAdminSettings;
})(window);
