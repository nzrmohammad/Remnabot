/**
 * RemnaAdmin Pro - Client Apps GitHub Releases Sync Module (admin_github_sync.js)
 */
(function (window) {
  'use strict';

  const $ = id => document.getElementById(id);
  const escapeHtml = s => (typeof window.escapeHtml === 'function' ? window.escapeHtml(s) : String(s ?? ''));
  const getClientMeta = () => window.CLIENT_APP_META || {};
  const getOsAppsMap = () => window.OS_APPS_MAP || {};

  function _applyGithubDownloadsForOs(appId, os, dlByOs) {
    const dl = dlByOs?.[os];
    if (!dl || typeof dl !== 'object') return 0;
    let updated = 0;
    if (dl.version) {
      const verEl = $(`appVersion_${os}_${appId}`);
      if (verEl) {
        verEl.value = dl.version;
        window.adminActions?.updateAppCardVersionBadge?.(os, appId, dl.version);
        updated++;
      }
    }
    if (os === 'android' && dl.direct_url) {
      const extraEl = $(`appDownloadExtra_android_${appId}`);
      const mainEl = $(`appDownload_android_${appId}`);
      if (extraEl) {
        extraEl.value = dl.direct_url;
        updated++;
      } else if (mainEl && mainEl.dataset?.storeOnly !== '1') {
        mainEl.value = dl.direct_url;
        updated++;
      }
      return updated;
    }
    if (dl.url) {
      const mainEl = $(`appDownload_${os}_${appId}`);
      const extraEl = $(`appDownloadExtra_${os}_${appId}`);
      if (mainEl?.dataset?.storeOnly === '1') {
        if (extraEl) {
          extraEl.value = dl.url;
          updated++;
        }
      } else if (mainEl) {
        mainEl.value = dl.url;
        updated++;
      }
    }
    if (dl.portable_url) {
      const portEl = $(`appDownloadPortable_${os}_${appId}`);
      if (portEl) {
        portEl.value = dl.portable_url;
        updated++;
      }
    }
    if (dl.extra_url) {
      const extraEl = $(`appDownloadExtra_${os}_${appId}`);
      if (extraEl) {
        extraEl.value = dl.extra_url;
        updated++;
      }
    }
    return updated;
  }

  async function fetchGithubAppVersion(appId, os) {
    if (!appId) return;
    try {
      if (window.hapticFeedback) window.hapticFeedback('selection');
      const res = await window.api.getGithubReleases(appId);
      const dlByOs = res?.downloads?.[appId];
      const ver = (os && dlByOs?.[os]?.version) ? dlByOs[os].version : res?.versions?.[appId];
      const dlUpdated = _applyGithubDownloadsForOs(appId, os, dlByOs);
      if (res && res.ok && (ver || dlUpdated > 0)) {
        if (ver) {
          const versionEl = $(`appVersion_${os}_${appId}`);
          if (versionEl) {
            versionEl.value = ver;
            window.adminActions?.updateAppCardVersionBadge?.(os, appId, ver);
            versionEl.focus();
          }
        }
        const dlNote = dlUpdated > 0 ? ' و لینک دانلود' : '';
        if (window.showToast) window.showToast(`✅ نسخه ${ver || ''}${dlNote} از GitHub دریافت شد.`);
        if (window.hapticFeedback) window.hapticFeedback('success');
      } else {
        if (window.showToast) window.showToast('⚠️ نسخه‌ای در گیت‌هاب برای این برنامه یافت نشد.');
      }
    } catch (e) {
      if (window.showToast) window.showToast('❌ خطا در ارتباط با گیت‌هاب.');
    }
  }

  const APP_STORE_PRESETS = {
    v2rayng: { playStore: 'https://play.google.com/store/apps/details?id=com.v2ray.ang' },
    hiddify: { playStore: 'https://play.google.com/store/apps/details?id=app.hiddify.com', appStore: 'https://apps.apple.com/app/hiddify-proxy-vpn/id6596777532' },
    karing: { playStore: 'https://play.google.com/store/apps/details?id=com.nebula.karing', appStore: 'https://apps.apple.com/app/karing/id6472431552' },
    streisand: { appStore: 'https://apps.apple.com/app/streisand/id6450534064' },
    shadowrocket: { appStore: 'https://apps.apple.com/app/shadowrocket/id932747118' },
    v2box: { appStore: 'https://apps.apple.com/app/v2box-v2ray-client/id6446814043' },
    happ: { playStore: 'https://play.google.com/store/apps/details?id=com.happproxy', appStore: 'https://apps.apple.com/us/app/happ-proxy-utility/id6504287215' },
    v2raytun: { playStore: 'https://play.google.com/store/apps/details?id=com.v2raytun.android', appStore: 'https://apps.apple.com/app/v2raytun/id6476628114' },
    onexray: { appStore: 'https://apps.apple.com/app/onexray/id6745748773' },
    incy: { playStore: 'https://play.google.com/store/apps/details?id=com.incy.app', appStore: 'https://apps.apple.com/us/app/incy/id6756943388' },
    dodo: { appStore: 'https://apps.apple.com/us/app/dodo-app/id6759006686' },
    ghostlane: { playStore: 'https://play.google.com/store/apps/details?id=org.proofkit.app', appStore: 'https://apps.apple.com/app/id6795355210' },
    anywhere: { appStore: 'https://apps.apple.com/us/app/anywhere-proxy/id6758235178' },
    rabbithole: { appStore: 'https://apps.apple.com/us/app/rabbithole-vpn-client/id6683309629' },
    stash: { appStore: 'https://apps.apple.com/us/app/stash-rule-based-proxy/id1596063349' },
    nimb: { appStore: 'https://apps.apple.com/us/app/nimb-vless-xray-client/id6835415042' },
  };

  const OS_ICON_MAP = {
    windows: { icon: '/static/img/icons/windows.svg?v=fl2', title: 'Windows' },
    ios: { icon: '/static/img/icons/ios.svg?v=fl2', title: 'iOS' },
    android: { icon: '/static/img/icons/android.svg?v=fl2', title: 'Android' },
    macos: { icon: '/static/img/icons/macos.svg?v=fl2', title: 'macOS' },
    linux: { icon: '/static/img/icons/linux.svg?v=fl2', title: 'Linux' },
    openwrt: { icon: '/static/img/icons/router.svg?v=fl2', title: 'OpenWrt' },
  };

  const modalGithubData = {
    versions: {},
    downloads: {},
    searchQuery: '',
    isLoading: false,
    appEdits: {},
  };

  async function openGithubAppSyncModal() {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('admin', 'settings_ops_modals');
    }
    const modal = $('githubAppSyncModal');
    if (!modal) return;
    modal.classList.remove('hidden');
    if (window.hapticFeedback) window.hapticFeedback('impact');
    renderGithubAppSyncModalCards();
    if (Object.keys(modalGithubData.versions).length === 0) {
      fetchAllGithubReleasesInModal();
    }
  }

  function closeGithubAppSyncModal() {
    const modal = $('githubAppSyncModal');
    if (modal) modal.classList.add('hidden');
  }

  function filterGithubAppSyncList(q) {
    modalGithubData.searchQuery = (q || '').trim().toLowerCase();
    renderGithubAppSyncModalCards();
  }

  async function fetchAllGithubReleasesInModal() {
    const btn = $('githubAppModalFetchAllBtn');
    const origHtml = btn ? btn.innerHTML : '';
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = `<span class="inline-flex items-center gap-1.5"><img src="/static/img/icons/github.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0 inline-block animate-spin" width="14" height="14" alt="" /><span>در حال استعلام...</span></span>`;
    }
    try {
      modalGithubData.isLoading = true;
      const res = await window.api.getGithubReleases();
      if (res && res.ok) {
        if (res.versions) modalGithubData.versions = { ...modalGithubData.versions, ...res.versions };
        if (res.downloads) modalGithubData.downloads = { ...modalGithubData.downloads, ...res.downloads };
        if (window.showToast) window.showToast('✅ آخرین اطلاعات و نسخه‌ها از GitHub دریافت شد.');
        if (window.hapticFeedback) window.hapticFeedback('success');
      } else {
        if (window.showToast) window.showToast('⚠️ خطا در دریافت نسخه‌ها از گیت‌هاب.');
      }
    } catch (e) {
      if (window.showToast) window.showToast('❌ خطا در ارتباط با گیت‌هاب.');
    } finally {
      modalGithubData.isLoading = false;
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = origHtml;
      }
      renderGithubAppSyncModalCards();
    }
  }

  async function fetchSingleAppGithubInModal(appId) {
    if (!appId) return;
    const btn = $(`githubAppFetchBtn_${appId}`);
    const origHtml = btn ? btn.innerHTML : '';
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = `<img src="/static/img/icons/github.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block animate-spin" width="16" height="16" alt="" />`;
    }
    try {
      const res = await window.api.getGithubReleases(appId);
      if (res && res.ok) {
        if (res.versions?.[appId]) modalGithubData.versions[appId] = res.versions[appId];
        if (res.downloads?.[appId]) modalGithubData.downloads[appId] = res.downloads[appId];
        const metaMap = getClientMeta();
        if (window.showToast) window.showToast(`✅ نسخه ${res.versions?.[appId] || ''} برای ${metaMap[appId]?.name || appId} دریافت شد.`);
        if (window.hapticFeedback) window.hapticFeedback('success');
      } else {
        if (window.showToast) window.showToast('⚠️ نسخه‌ای برای این برنامه در گیت‌هاب یافت نشد.');
      }
    } catch (e) {
      if (window.showToast) window.showToast('❌ خطا در دریافت اطلاعات برنامه.');
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = origHtml;
      }
      renderGithubAppSyncModalCards();
    }
  }

  function applySingleAppGithubToForm(appId) {
    const meta = getClientMeta()[appId];
    if (!meta) return;
    const appName = meta.name || appId;
    const latestVer = modalGithubData.appEdits[`${appId}_ver`] ?? modalGithubData.versions[appId];

    for (const [os, appIds] of Object.entries(getOsAppsMap())) {
      if (!appIds.includes(appId)) continue;
      const specificVer = modalGithubData.downloads[appId]?.[os]?.version || latestVer;
      if (specificVer) {
        const verEl = $(`appVersion_${os}_${appId}`);
        if (verEl) {
          verEl.value = specificVer;
          window.adminActions?.updateAppCardVersionBadge?.(os, appId, specificVer);
        }
      }
      _applyGithubDownloadsForOs(appId, os, modalGithubData.downloads[appId]);

      const playLink = modalGithubData.appEdits[`${appId}_play`] ?? APP_STORE_PRESETS[appId]?.playStore;
      if (os === 'android' && playLink) {
        const mainEl = $(`appDownload_android_${appId}`);
        if (mainEl && (!mainEl.value || mainEl.value.includes('play.google.com'))) {
          mainEl.value = playLink;
        }
      }
      const appStoreLink = modalGithubData.appEdits[`${appId}_appstore`] ?? APP_STORE_PRESETS[appId]?.appStore;
      if ((os === 'ios' || os === 'macos') && appStoreLink) {
        const mainEl = $(`appDownload_${os}_${appId}`);
        if (mainEl && (!mainEl.value || mainEl.value.includes('apps.apple.com'))) {
          mainEl.value = appStoreLink;
        }
      }
    }

    if (typeof window.markAdminSettingsDirty === 'function') {
      window.markAdminSettingsDirty();
    }
    if (window.showToast) window.showToast(`✅ اطلاعات ${appName} با موفقیت به فرم تنظیمات اعمال شد.`);
    if (window.hapticFeedback) window.hapticFeedback('success');
  }

  function applyAllGithubSyncToForm() {
    let count = 0;
    for (const appId of Object.keys(getClientMeta())) {
      applySingleAppGithubToForm(appId);
      count++;
    }
    closeGithubAppSyncModal();
    if (window.showToast) window.showToast(`✅ تنظیمات ${count} برنامه با موفقیت بروز شد. برای ذخیره نهایی، دکمه «ذخیره تنظیمات» را بزنید.`);
  }

  function setGithubAppCustomField(appId, field, val) {
    modalGithubData.appEdits[`${appId}_${field}`] = val;
    applySingleAppGithubToForm(appId);
  }

  function renderGithubAppSyncModalCards() {
    const container = $('githubAppSyncListContainer');
    if (!container) return;
    const metaMap = getClientMeta();
    const osAppsMap = getOsAppsMap();
    const appIds = Object.keys(metaMap);

    if (appIds.length === 0) {
      container.innerHTML = `<div class="p-8 text-center t-muted text-xs">هیچ برنامه‌ای یافت نشد.</div>`;
      return;
    }

    container.innerHTML = appIds.map(appId => {
      const meta = metaMap[appId] || { name: appId };
      const appName = meta.name || appId;
      const currentVer = $(`appVersion_android_${appId}`)?.value || $(`appVersion_windows_${appId}`)?.value || $(`appVersion_ios_${appId}`)?.value || $(`appVersion_openwrt_${appId}`)?.value || meta.version || '';
      const latestVer = modalGithubData.appEdits[`${appId}_ver`] ?? (modalGithubData.versions[appId] || '');
      const dlInfo = modalGithubData.downloads[appId] || {};

      const isMultiOsApp = (appId === 'happ' && Boolean(dlInfo.android?.version)) ||
                           (appId === 'incy') ||
                           (Boolean(dlInfo.ios?.version) && Boolean(dlInfo.android?.version || dlInfo.windows?.version)) ||
                           (Boolean(dlInfo.android?.version) && Boolean(dlInfo.windows?.version) && dlInfo.android.version !== dlInfo.windows.version);

      const supportedOses = Object.entries(osAppsMap).filter(([_, ids]) => ids.includes(appId)).map(([os]) => os);
      const osBadges = supportedOses.map(os => {
        const info = OS_ICON_MAP[os];
        if (!info) return '';
        return `<span class="w-6 h-6 rounded-lg card-inset border border-card-border flex items-center justify-center p-1" title="${info.title}" aria-label="${info.title}"><img src="${info.icon}" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="${info.title}" /></span>`;
      }).join(' ');

      const isIosOnly = (supportedOses.length === 1 && supportedOses[0] === 'ios') || ['shadowrocket', 'streisand', 'onexray', 'rabbithole', 'stash', 'anywhere'].includes(appId);
      const applyIcon = isIosOnly ? '/static/img/icons/ios.svg?v=fl2' : '/static/img/icons/github.svg?v=fl2';

      let versionSectionHtml = '';
      if (isMultiOsApp) {
        const desktopVer = dlInfo.windows?.version || dlInfo.macos?.version || dlInfo.linux?.version || latestVer || '';
        const androidVer = dlInfo.android?.version || (appId === 'incy' ? '4.0.1' : '');
        const iosVer = dlInfo.ios?.version || '';
        const curDesktop = $(`appVersion_windows_${appId}`)?.value || $(`appVersion_macos_${appId}`)?.value || '';
        const curAndroid = $(`appVersion_android_${appId}`)?.value || '';
        const curIos = $(`appVersion_ios_${appId}`)?.value || '';

        versionSectionHtml = `
          <div class="space-y-1.5 text-xs card-inset rounded-xl p-2.5 border border-[var(--card-border)]">
            <div class="text-[10px] t-accent font-bold px-1 mb-1">آخرین نسخه (گیت‌هاب / اپ‌استور):</div>
            <div class="flex items-center justify-between px-1">
              <span class="t-muted text-[11px]">🖥️ نسخه دسکتاپ (Windows / Mac / Linux):</span>
              <b class="font-sans ${desktopVer ? 't-success font-bold' : 't-muted'} num-bidi" dir="ltr">${desktopVer ? `v${escapeHtml(desktopVer)}` : '—'}</b>
            </div>
            <div class="flex items-center justify-between px-1">
              <span class="t-muted text-[11px]">🤖 نسخه اندروید (Android):</span>
              <b class="font-sans ${androidVer ? 't-success font-bold' : 't-muted'} num-bidi" dir="ltr">${androidVer ? `v${escapeHtml(androidVer)}` : '—'}</b>
            </div>
            ${iosVer ? `
            <div class="flex items-center justify-between px-1">
              <span class="t-muted text-[11px]">🍎 نسخه آیفون (iOS App Store):</span>
              <b class="font-sans t-success font-bold num-bidi" dir="ltr">v${escapeHtml(iosVer)}</b>
            </div>` : ''}
            <div class="border-t border-card-border pt-1.5 mt-1 space-y-1">
              <div class="text-[10px] t-muted font-medium px-1">نسخه فعلی در تنظیمات:</div>
              <div class="flex items-center justify-between px-1">
                <span class="t-muted text-[11px]">دسکتاپ:</span>
                <b class="font-sans t-main num-bidi" dir="ltr">${escapeHtml(curDesktop || '—')}</b>
              </div>
              <div class="flex items-center justify-between px-1">
                <span class="t-muted text-[11px]">اندروید:</span>
                <b class="font-sans t-main num-bidi" dir="ltr">${escapeHtml(curAndroid || '—')}</b>
              </div>
              ${curIos ? `
              <div class="flex items-center justify-between px-1">
                <span class="t-muted text-[11px]">iOS:</span>
                <b class="font-sans t-main num-bidi" dir="ltr">${escapeHtml(curIos)}</b>
              </div>` : ''}
            </div>
          </div>
        `;
      } else {
        versionSectionHtml = `
          <div class="space-y-1.5 text-xs card-inset rounded-xl p-2.5 border border-[var(--card-border)]">
            <div class="flex items-center justify-between px-1">
              <span class="t-muted text-[11px]">نسخه فعلی:</span>
              <b class="font-sans t-main num-bidi" dir="ltr">${escapeHtml(currentVer || '—')}</b>
            </div>
            <div class="flex items-center justify-between px-1">
              <span class="t-muted text-[11px]">آخرین نسخه:</span>
              <b class="font-sans ${latestVer ? 'text-emerald-400 font-bold' : 't-muted'} num-bidi" dir="ltr">${latestVer ? `v${escapeHtml(latestVer)}` : '—'}</b>
            </div>
          </div>
        `;
      }

      return `
        <div class="card-inset rounded-2xl p-3 border border-[var(--card-border)] space-y-2.5">
          <div dir="ltr" class="flex items-center justify-between gap-2.5">
            <div class="flex items-center gap-2.5 min-w-0">
              <div class="w-10 h-10 rounded-xl card-inset p-1.5 flex items-center justify-center shrink-0 overflow-hidden shadow-inner">
                <img src="${escapeHtml(meta.iconImg || `/static/img/apps/${appId}.webp?v=fl4`)}" data-img-fallback="src" data-fallback-src="${escapeHtml(meta.iconImg || `/static/img/apps/${appId}.png?v=fl4`)}" class="w-full h-full object-contain rounded-lg" alt="${escapeHtml(appName)}" loading="lazy" />
              </div>
              <div class="min-w-0 text-left">
                <b class="text-sm t-main font-bold truncate block font-sans tracking-wide">${escapeHtml(appName)}</b>
              </div>
            </div>
            <div class="flex items-center gap-1 flex-wrap justify-end">
              ${osBadges}
            </div>
          </div>

          ${versionSectionHtml}

          <div dir="rtl" class="flex items-center justify-between pt-1 border-t border-[var(--card-border)]">
            <button type="button" data-act="applySingleAppGithubToForm" data-arg="${escapeHtml(appId)}" class="btn btn-primary text-xs py-1.5 px-3 rounded-xl font-bold flex items-center gap-1.5 shadow-sm transition active:scale-95" title="اعمال به فرم تنظیمات">
              <img src="${applyIcon}" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
              <span>اعمال</span>
            </button>
            <button type="button" id="githubAppFetchBtn_${appId}" data-act="fetchSingleAppGithubInModal" data-arg="${escapeHtml(appId)}" class="btn btn-secondary text-xs p-2 rounded-xl font-bold flex items-center justify-center shadow-sm transition active:scale-95" title="استعلام آخرین نسخه از گیت‌هاب" aria-label="استعلام">
              <img src="/static/img/icons/github.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="استعلام" />
            </button>
          </div>
        </div>
      `;
    }).join('');
  }

  async function syncAllGithubVersions() {
    openGithubAppSyncModal();
  }

  window.fetchGithubAppVersion = fetchGithubAppVersion;
  window.syncAllGithubVersions = syncAllGithubVersions;
  window.openGithubAppSyncModal = openGithubAppSyncModal;
  window.closeGithubAppSyncModal = closeGithubAppSyncModal;
  window.filterGithubAppSyncList = filterGithubAppSyncList;
  window.fetchAllGithubReleasesInModal = fetchAllGithubReleasesInModal;
  window.fetchSingleAppGithubInModal = fetchSingleAppGithubInModal;
  window.applySingleAppGithubToForm = applySingleAppGithubToForm;
  window.applyAllGithubSyncToForm = applyAllGithubSyncToForm;
  window.setGithubAppCustomField = setGithubAppCustomField;
})(window);
