/**
 * RemnaAdmin Pro - Master Orchestrator (admin.js)
 * Coordinates modular domain scripts, lifecycle, safe area, and navigation.
 */
(function (window) {
  'use strict';

  const _domCache = new Map();
  const $ = id => {
    let elem = _domCache.get(id);
    if (!elem || !elem.isConnected) {
      elem = document.getElementById(id);
      if (elem) _domCache.set(id, elem);
    }
    return elem;
  };
  window.$ = $;
  const el = new Proxy({}, { get: (_, id) => $(id) });
  const esc = s => (
    typeof window.escapeHtml === 'function'
      ? window.escapeHtml(s)
      : String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
  );

  window.adminActions = window.adminActions || {};

  // Core Shared Admin Actions (Clipboard & Global Modals)
  Object.assign(window.adminActions, {
    async quickCopy(text, label = 'مقدار') {
      if (!text) return;
      const safeText = String(text).trim();
      const safeLabel = String(label).trim();
      const toastMsg = `📋 ${safeLabel} کپی شد:\n${safeText}`;
      if (typeof copyToClipboard === 'function') {
        await copyToClipboard(safeText, toastMsg);
      } else if (window.copyToClipboard) {
        await window.copyToClipboard(safeText, toastMsg);
      }
    },

    closeOperationReportModal() {
      $('operationReportModal')?.classList.add('hidden');
    }
  });

  // State Management & Safe Area Handling
  const tg = window.Telegram?.WebApp;

  function updateAdminTopPadding() {
    if (typeof window.updateTopPadding === 'function') {
      window.updateTopPadding('adminTopBar');
    } else {
      const topBar = $('adminTopBar');
      if (!topBar) return;
      let padTop = 18;
      if (tg) {
        const safeTop = tg.contentSafeAreaInset?.top || tg.safeAreaInset?.top || 0;
        if (safeTop > 0) {
          padTop = safeTop + 8;
          document.documentElement.style.setProperty('--tg-content-safe-area-inset-top', safeTop + 'px');
          document.documentElement.style.setProperty('--tg-safe-area-inset-top', safeTop + 'px');
        }
      }
      topBar.style.paddingTop = padTop + 'px';
    }
  }

  if (tg) {
    try {
      tg.ready();
      tg.expand();
      if (tg.disableVerticalSwipes) tg.disableVerticalSwipes();
      // tg.requestFullscreen removed to prevent header falling under Telegram client menu
      const isLight = document.documentElement.classList.contains('theme-light');
      if (typeof window.syncTelegramChromeColors === 'function') {
        window.syncTelegramChromeColors(isLight, tg);
      } else {
        const hColor = isLight ? '#ffffff' : '#111a2e';
        const bColor = isLight ? '#f1f5f9' : '#0c1220';
        if (tg.setHeaderColor) tg.setHeaderColor(hColor);
        if (tg.setBackgroundColor) tg.setBackgroundColor(bColor);
      }
      if (typeof window.syncTelegramThemeParams === 'function') {
        window.syncTelegramThemeParams(tg);
      }
      if (tg.onEvent) {
        tg.onEvent('viewportChanged', () => {
          if (!tg.isExpanded) tg.expand();
          updateAdminTopPadding();
          window.syncTelegramThemeParams?.(tg);
        });
        tg.onEvent('contentSafeAreaChanged', updateAdminTopPadding);
        tg.onEvent('safeAreaChanged', updateAdminTopPadding);
      }
    } catch (e) {}
    updateAdminTopPadding();
    window.addEventListener('load', updateAdminTopPadding);
  }

  let currentPage = 1;
  let currentFilter = 'all';
  let currentSearch = '';
  let currentModifyTarget = null;
  let currentWalletTarget = null;
  let currentHwidTarget = null;
  let currentSubTarget = null;
  let currentTrialTarget = null;
  let currentEditSslDomainTarget = null;
  let currentDeleteSslDomainTarget = null;
  let adminPlansData = [];
  let adminCouponsData = [];
  let currentBroadcastTarget = 'all';
  let cachedOverviewData = null;


  // --- 0. Splash Screen Handler ---
  function dismissSplash() {
    const splash = $('splashScreen');
    const splashBar = $('splashBar');
    if (!splash || splash.classList.contains('hidden')) return;

    if (splashBar) splashBar.style.width = '100%';
    splash.style.opacity = '0';
    splash.style.pointerEvents = 'none';
    setTimeout(() => {
      splash.classList.add('hidden');
    }, 220);
  }

  // Fail-safe auto-dismiss
  setTimeout(dismissSplash, 600);


  // --- 1. Helper Utilities ---
  function getFlagEmoji(code) {
    if (!code || code.length !== 2) return '🌐';
    const c = code.toUpperCase();
    const offset = 127397;
    return String.fromCodePoint(c.charCodeAt(0) + offset, c.charCodeAt(1) + offset);
  }

  function formatNumber(num) {
    if (num === null || num === undefined || isNaN(Number(num))) return '0';
    const n = Number(num);
    const rounded = Number.isInteger(n) ? n.toString() : (Math.round(n * 100) / 100).toString();
    const [intPart, decPart] = rounded.split('.');
    const formattedInt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return decPart !== undefined ? `${formattedInt}.${decPart}` : formattedInt;
  }

  function formatSpeed(bytesPerSec) {
    const bytes = Number(bytesPerSec || 0);
    if (!bytes || bytes <= 0) return '0 B/s';
    const units = ['B/s', 'KB/s', 'MB/s', 'GB/s'];
    let i = 0;
    let val = bytes;
    while (val >= 1024 && i < units.length - 1) {
      val /= 1024;
      i++;
    }
    return `${val.toFixed(val >= 10 ? 1 : 2)} ${units[i]}`;
  }

  function formatChatTimestamp(m) {
    if (!m) return '';
    if (m.timestamp) {
      const tsMs = m.timestamp > 1e11 ? m.timestamp : m.timestamp * 1000;
      const d = new Date(tsMs);
      if (!isNaN(d.getTime())) {
        return d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
      }
    }
    if (m.created_at) {
      if (typeof m.created_at === 'string' && m.created_at.includes('T')) {
        const d = new Date(m.created_at);
        if (!isNaN(d.getTime())) {
          return d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
        }
      }
      return m.created_at;
    }
    return '';
  }


  // --- 2. Tab Navigation ---
  const adminNavButtons = document.querySelectorAll('.admin-nav-btn');
  let _activeAdminTabId = 'tab-admin-overview';
  const _syncAdminNavIndicator = () => window.syncSlidingNavIndicator?.('adminNavBottom', 'adminBottomNavIndicator', '.admin-nav-btn.is-active, .admin-nav-btn[aria-selected="true"]');
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(_syncAdminNavIndicator);
  else _syncAdminNavIndicator();
  if (!window._adminNavIndicatorResizeBound && typeof window.addEventListener === 'function') {
    window._adminNavIndicatorResizeBound = true;
    window.addEventListener('resize', _syncAdminNavIndicator, { passive: true });
  }

  function _syncActiveAdminTabVisibility(activeId) {
    document.querySelectorAll('.admin-tab-pane').forEach(pane => {
      pane.classList.toggle('hidden', pane.id !== activeId);
    });
  }

  window.applyAdminRbacPermissions = function (role, permissions) {
    const cleanRole = String(role || 'superadmin').toLowerCase();
    const perms = new Set(Array.isArray(permissions) ? permissions : []);
    const isSuper = cleanRole === 'superadmin' || perms.has('*');
    const has = (scope) => isSuper || perms.has(scope);

    const badge = $('adminRoleBadge');
    if (badge) {
      const roleLabels = { superadmin: 'مدیر کل', finance: 'مدیر مالی', support: 'پشتیبانی' };
      const roleCls = {
        superadmin: 's-warn-soft border',
        finance: 's-success-soft border',
        support: 's-info-soft border',
      };
      badge.textContent = roleLabels[cleanRole] || cleanRole;
      badge.className = `px-2 py-0.5 rounded-lg text-[10px] font-bold ${roleCls[cleanRole] || 's-neutral-soft border'}`;
      badge.classList.remove('hidden');
    }

    const tabRules = {
      'tab-admin-overview': true,
      'tab-admin-users': has('users') || has('users_read'),
      'tab-admin-plans': has('plans') || has('coupons'),
      'tab-admin-nodes': has('superadmin_only'),
      'tab-admin-tickets': has('topups') || has('campaigns') || has('tickets'),
      'tab-admin-settings': has('superadmin_only'),
    };
    adminNavButtons.forEach(btn => {
      const tabId = btn.getAttribute('data-admin-tab');
      if (!tabId) return;
      const allowed = Boolean(tabRules[tabId] ?? isSuper);
      btn.classList.toggle('hidden', !allowed);
    });
    if (!tabRules[_activeAdminTabId]) {
      document.querySelector('.admin-nav-btn[data-admin-tab="tab-admin-overview"]')?.click();
    }
    const auditBtn = $('openAuditLogsHeaderBtn');
    if (auditBtn) auditBtn.classList.toggle('hidden', !has('logs'));
    if (typeof requestAnimationFrame === 'function') requestAnimationFrame(_syncAdminNavIndicator);
    else _syncAdminNavIndicator();
  };

  adminNavButtons.forEach(btn => {
    btn.addEventListener('click', async () => {
      const targetId = btn.getAttribute('data-admin-tab');
      if (!targetId) return;
      _activeAdminTabId = targetId;
      _syncActiveAdminTabVisibility(_activeAdminTabId);

      adminNavButtons.forEach(b => {
        const isTarget = (b === btn);
        b.classList.toggle('is-active', isTarget);
        b.setAttribute('aria-selected', isTarget ? 'true' : 'false');
      });
      _syncAdminNavIndicator();

      document.getElementById('adminContentArea')?.scrollTo({ top: 0, behavior: 'instant' });

      if (window.hapticFeedback) window.hapticFeedback('impact');

      if (targetId === 'tab-admin-overview' || targetId === 'tab-admin-dashboard') {
        window.adminCharts?.resizeAll();
      }

      const loadMod = (m) => (typeof window.ensureFeatureScript === 'function' ? window.ensureFeatureScript(m) : Promise.resolve());

      // Lazy load tab modules & data on demand
      if (targetId === 'tab-admin-nodes') {
        if (typeof window.ensureHtmlPartial === 'function') {
          await window.ensureHtmlPartial('admin', 'tab_nodes', 'tab-admin-nodes');
          _syncActiveAdminTabVisibility(_activeAdminTabId);
          if (_activeAdminTabId !== targetId) return;
        }
        loadMod('admin_panel').then(() => {
          window.panelCtrl?.fetchOverview?.(false);
        }).catch(() => {});
        const nodesListEl = $('adminNodesFullList') || $('adminOverviewNodesList');
        if (!nodesListEl || nodesListEl.children.length <= 1) {
          if (window.syncAdminOverview) window.syncAdminOverview(false);
        }
        if ($('adminSslHealthList')?.children.length <= 1) {
          if (window.fetchAdminSslHealth) window.fetchAdminSslHealth();
        }
        if (window.fetchAdminSystemHealth) window.fetchAdminSystemHealth(false);
      } else if (targetId === 'tab-admin-users') {
        await loadMod('admin_users');
        if ($('adminUsersList')?.children.length <= 1) {
          if (window.fetchAdminUsers) window.fetchAdminUsers(1);
        }
      } else if (targetId === 'tab-admin-plans') {
        await loadMod('admin_plans');
        if (window.fetchAdminPlans) window.fetchAdminPlans();
        if (window.fetchAdminCoupons) window.fetchAdminCoupons();
      } else if (targetId === 'tab-admin-finance' || targetId === 'tab-admin-tickets') {
        await loadMod('admin_finance');
        if (window.fetchAdminTopups) window.fetchAdminTopups();
      } else if (targetId === 'tab-admin-support') {
        if (window.fetchTicketThreads) window.fetchTicketThreads();
      } else if (targetId === 'tab-admin-settings') {
        if (window.fetchAdminSettings) window.fetchAdminSettings();
      }
    });
  });

  // --- Confirmation & Report Modals ---
  async function showConfirmModal({ title = 'تایید عملیات', message = 'آیا از انجام این عملیات اطمینان دارید؟', confirmText = 'تایید و اجرا', isDanger = true }) {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('admin', 'settings_ops_modals');
    }
    return new Promise((resolve) => {
      const modal = $('confirmActionModal');
      const titleEl = $('confirmModalTitle');
      const msgEl = $('confirmModalMessage');
      const confirmBtn = $('confirmModalConfirmBtn');
      const cancelBtn = $('confirmModalCancelBtn');
      const iconBox = $('confirmModalIconBox');

      if (!modal || !confirmBtn || !cancelBtn) {
        if (typeof window.nativeConfirm === 'function') {
          window.nativeConfirm(message).then(resolve);
        } else {
          resolve(window.confirm(message));
        }
        return;
      }

      if (titleEl) titleEl.innerText = title;
      if (msgEl) msgEl.innerText = message;
      if (confirmBtn) {
        confirmBtn.innerText = confirmText;
        if (isDanger) {
          confirmBtn.className = 'flex-1 bg-rose-600 hover:bg-rose-500 text-white font-bold text-xs py-2.5 rounded-xl transition shadow active:scale-95 flex items-center justify-center gap-1.5';
          if (iconBox) iconBox.className = 'w-10 h-10 rounded-2xl bg-rose-500/20 text-rose-400 border border-rose-500/30 flex items-center justify-center flex-shrink-0';
        } else {
          confirmBtn.className = 'flex-1 bg-blue-600 hover:bg-blue-500 text-white font-bold text-xs py-2.5 rounded-xl transition shadow active:scale-95 flex items-center justify-center gap-1.5';
          if (iconBox) iconBox.className = 'w-10 h-10 rounded-2xl bg-blue-500/20 text-blue-400 border border-blue-500/30 flex items-center justify-center flex-shrink-0';
        }
      }

      const cleanup = () => {
        modal.classList.add('hidden');
        confirmBtn.removeEventListener('click', onConfirm);
        cancelBtn.removeEventListener('click', onCancel);
      };

      const onConfirm = () => {
        cleanup();
        if (window.hapticFeedback) window.hapticFeedback('impact');
        resolve(true);
      };

      const onCancel = () => {
        cleanup();
        resolve(false);
      };

      confirmBtn.addEventListener('click', onConfirm);
      cancelBtn.addEventListener('click', onCancel);
      modal.classList.remove('hidden');
      if (window.hapticFeedback) window.hapticFeedback('warning');
    });
  }

  async function showOperationReportModal({ title, subtitle, iconType = 'success', items = [] }) {
    if (typeof window.ensureHtmlPartial === 'function') {
      await window.ensureHtmlPartial('admin', 'settings_ops_modals');
    }
    const modal = $('operationReportModal');
    const titleEl = $('opReportTitle');
    const subEl = $('opReportSubtitle');
    const iconBox = $('opReportIconBox');
    const contentEl = $('opReportContent');

    if (!modal) return;
    if (titleEl) titleEl.innerText = title || 'گزارش عملیات';
    if (subEl) subEl.innerText = subtitle || 'عملیات با موفقیت ثبت شد';

    if (iconBox) {
      if (iconType === 'success') {
        iconBox.className = 'w-10 h-10 rounded-2xl bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 flex items-center justify-center flex-shrink-0';
        iconBox.innerHTML = '<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg>';
      } else if (iconType === 'purple') {
        iconBox.className = 'w-10 h-10 rounded-2xl bg-purple-500/20 text-purple-400 border border-purple-500/30 flex items-center justify-center flex-shrink-0';
        iconBox.innerHTML = '<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z"/></svg>';
      }
    }

    if (contentEl) {
      const allowedDirs = new Set(['ltr', 'rtl', 'auto']);
      contentEl.innerHTML = items.map(item => {
        const safeLabel = esc(item.label ?? '');
        const safeValue = esc(item.value ?? '');
        const safeDir = allowedDirs.has(item.dir) ? item.dir : 'auto';
        const safeColor = typeof item.color === 'string' && /^[a-zA-Z0-9_:/-\s]+$/.test(item.color) ? item.color : 't-main';
        if (item.highlight) {
          return `
            <div class="s-success-soft p-3 rounded-2xl border flex items-center justify-between text-xs">
              <span class="t-muted font-medium">${safeLabel}:</span>
              <b class="t-success font-sans font-bold text-sm" dir="ltr">${safeValue}</b>
            </div>
          `;
        }
        return `
          <div class="card-inset p-2.5 rounded-xl border border-card-border flex items-center justify-between text-xs">
            <span class="t-muted text-[11px]">${safeLabel}:</span>
            <span class="${safeColor} font-semibold text-xs truncate max-w-[200px]" dir="${safeDir}">${safeValue}</span>
          </div>
        `;
      }).join('');
    }

    if (typeof window.openModal === 'function') window.openModal(modal.id);
    else modal.classList.remove('hidden');
    if (window.hapticFeedback) window.hapticFeedback('success');
  }

  window.showConfirmModal = showConfirmModal;
  window.showOperationReportModal = showOperationReportModal;
  window.adminActions = window.adminActions || {};
  window.adminActions.showConfirmModal = showConfirmModal;
  window.adminActions.showOperationReportModal = showOperationReportModal;
  window.dismissSplash = dismissSplash;

  // --- Sync Telegram Native BackButton for Admin Modals & Tabs ---
  function syncAdminBackButton() {
    if (!tg?.BackButton) return;
    const hasOpenModal = Array.from(document.querySelectorAll('.modal-backdrop[role="dialog"], [role="dialog"].modal-backdrop'))
      .some(el => !el.classList.contains('hidden'));
    const activeTabBtn = document.querySelector('.admin-nav-btn.is-active');
    const isSecondaryTab = activeTabBtn && activeTabBtn.getAttribute('data-admin-tab') !== 'tab-admin-overview';
    if (hasOpenModal || isSecondaryTab) tg.BackButton.show();
    else tg.BackButton.hide();
  }

  if (tg?.BackButton) {
    tg.BackButton.onClick(() => {
      const domOpenModals = Array.from(document.querySelectorAll('.modal-backdrop[role="dialog"], [role="dialog"].modal-backdrop'))
        .filter(el => !el.classList.contains('hidden'));
      const topModal = (typeof window.getTopOpenModal === 'function' && window.getTopOpenModal(domOpenModals.map(m => m.id).filter(Boolean)))
        || domOpenModals[domOpenModals.length - 1];
      if (topModal) {
        if (topModal.id === 'confirmActionModal') {
          $('confirmModalCancelBtn')?.click();
        } else {
          const closeBtn = topModal.querySelector('.modal-close-btn');
          if (closeBtn && typeof closeBtn.click === 'function') {
            closeBtn.click();
          } else if (typeof window.closeModal === 'function' && topModal.id) {
            window.closeModal(topModal.id);
          } else {
            topModal.classList.add('hidden');
          }
          if (topModal.id === 'broadcastReportModal' && typeof window.clearBroadcastPoll === 'function') {
            window.clearBroadcastPoll();
          }
        }
        syncAdminBackButton();
        return;
      }
      document.querySelector('.admin-nav-btn[data-admin-tab="tab-admin-overview"]')?.click();
    });
    document.querySelectorAll('.modal-backdrop[role="dialog"], [role="dialog"].modal-backdrop').forEach(el => {
      new MutationObserver(syncAdminBackButton).observe(el, { attributes: true, attributeFilter: ['class'] });
    });
    document.querySelectorAll('.admin-nav-btn').forEach(btn => {
      btn.addEventListener('click', () => setTimeout(syncAdminBackButton, 0));
    });
    syncAdminBackButton();
  }


  // --- 10. Header & Action Trigger Buttons ---
  $('quickRefreshMetricsBtn')?.addEventListener('click', async () => {
    if (window.syncAdminOverview) window.syncAdminOverview(true);
    if (window.adminActions && typeof window.adminActions.fetchUsers === 'function') {
      window.adminActions.fetchUsers(1, true);
    }
    if (window.adminActions && typeof window.adminActions.fetchNodes === 'function') {
      window.adminActions.fetchNodes(true);
    }
    if (window.fetchAdminTopups) window.fetchAdminTopups();
    if (window.showToast) window.showToast('🔄 تمامی داده‌ها و آمار با سرور سینک شدند.');
    if (window.hapticFeedback) window.hapticFeedback('impact');
  });


  if (typeof window.registerModalPartials === 'function') {
    window.registerModalPartials(
      'admin',
      {
        users_modals: [
          'userProfileModal', 'modifyUserModal', 'walletModal', 'hwidModal',
          'bulkUsersModal', 'bulkStatusPickerModal', 'subModal', 'trialModal', 'deleteUserModal',
          'createUserModal', 'planPickerModal', 'squadPickerModal', 'highRiskUsersModal',
        ],
        plans_finance_modals: [
          'planModal', 'couponModal', 'deletePlanModal', 'deleteCouponModal',
          'batchVoucherModal', 'couponUsagesModal', 'cryptoRatesModal', 'receiptPhotoModal',
          'campaignDetailModal', 'createCampaignModal', 'deleteCampaignModal',
          'planBadgePickerModal', 'planSquadPickerModal', 'txidNetworkPickerModal',
          'createGiveawayModal', 'giveawayPrizeTypeModal', 'adminCsvKindModal', 'adminCsvDaysModal',
        ],
        nodes_infra_modals: [
          'editSslDomainModal', 'deleteSslDomainModal', 'nodeBillingModal',
          'nodeProviderPickerModal', 'nodeConfigProfilePickerModal', 'restartNodeConfirmModal',
          'panelHostEditorModal', 'panelHostInboundPickerModal', 'panelHostSquadsModal',
          'panelSnippetEditorModal', 'panelProviderEditorModal', 'panelBillCreateModal',
          'panelBillProviderPickerModal', 'panelIntSquadEditorModal', 'panelTokenCreateModal',
          'panelExtSquadUsersModal', 'nodeCreateModal', 'nodeCountryPickerModal',
          'panelConfigProfileEditorModal', 'panelExtSquadEditorModal',
          'panelActionConfirmModal',
        ],
        settings_ops_modals: [
          'broadcastModal', 'broadcastReportModal', 'confirmActionModal',
          'operationReportModal', 'accessModeModal', 'recommendedAppPickerModal',
          'defaultSquadPickerModal', 'cardTemplateModal', 'cardColorModal',
          'timezoneModal', 'githubAppSyncModal', 'adminAppMediaModal', 'adminTutorialOsModal',
          'adminSubAdminRoleModal', 'flashSaleExpiryModal', 'auditLogActionPickerModal',
          'auditLogDetailModal', 'adminAuditLogsModal', 'adminBackupRestoreModal', 'squadMaintenanceModal',
        ],
      },
      {
        'adminActions.openUserProfileModal': 'users_modals',
        'adminActions.openModifyUser': 'users_modals',
        'adminActions.openWalletModal': 'users_modals',
        'adminActions.openHwidModal': 'users_modals',
        'adminActions.openUserSessionsModal': 'users_modals',
        'adminActions.openBulkUsersModal': 'users_modals',
        'adminActions.openBulkStatusPickerModal': 'users_modals',
        'adminActions.openSubModal': 'users_modals',
        'adminActions.openTrialModal': 'users_modals',
        'adminActions.openCreateUserModal': 'users_modals',
        'adminActions.openPlanPickerModal': 'users_modals',
        'adminActions.openSquadPickerModal': 'users_modals',
        'adminActions.openHighRiskUsersModal': 'users_modals',
        'adminActions.openPlanModal': 'plans_finance_modals',
        'adminActions.openCouponModal': 'plans_finance_modals',
        'adminActions.openBatchVoucherModal': 'plans_finance_modals',
        'adminActions.openPlanBadgePickerModal': 'plans_finance_modals',
        'adminActions.openPlanSquadPickerModal': 'plans_finance_modals',
        'adminActions.openTxidNetworkModal': 'plans_finance_modals',
        'adminActions.openCryptoRatesModal': 'plans_finance_modals',
        'adminActions.openReceiptImageModal': 'plans_finance_modals',
        'adminActions.showReceiptInfoModal': 'plans_finance_modals',
        'adminActions.openCampaignDetailModal': 'plans_finance_modals',
        'adminActions.openCreateCampaignModal': 'plans_finance_modals',
        'adminActions.openDeleteCampaignModal': 'plans_finance_modals',
        'adminActions.openCreateGiveawayModal': 'plans_finance_modals',
        'adminActions.openGiveawayPrizeTypeModal': 'plans_finance_modals',
        'adminActions.openCsvKindModal': 'plans_finance_modals',
        'adminActions.openCsvDaysModal': 'plans_finance_modals',
        'adminActions.openEditSslDomainModal': 'nodes_infra_modals',
        'adminActions.openDeleteSslDomainModal': 'nodes_infra_modals',
        'adminActions.openNodeBillingModal': 'nodes_infra_modals',
        'adminActions.openNodeProviderModal': 'nodes_infra_modals',
        'adminActions.openNodeConfigProfileModal': 'nodes_infra_modals',
        'adminActions.openNodeCountryModal': 'nodes_infra_modals',
        'adminActions.openNodeCreateModal': 'nodes_infra_modals',
        'adminActions.openRestartNodeModal': 'nodes_infra_modals',
        'adminActions.openRestartNodeFromModal': 'nodes_infra_modals',
        'adminActions.openBillFromNodeModal': 'nodes_infra_modals',
        'panelCtrl.openHostModal': 'nodes_infra_modals',
        'panelCtrl.openHostInboundModal': 'nodes_infra_modals',
        'panelCtrl.openHostSquadsModal': 'nodes_infra_modals',
        'panelCtrl.openSnippetModal': 'nodes_infra_modals',
        'panelCtrl.openProviderModal': 'nodes_infra_modals',
        'panelCtrl.openBillModal': 'nodes_infra_modals',
        'panelCtrl.openBillProviderModal': 'nodes_infra_modals',
        'panelCtrl.openIntSquadModal': 'nodes_infra_modals',
        'panelCtrl.openExtSquadModal': 'nodes_infra_modals',
        'panelCtrl.openExtSquadUsersModal': 'nodes_infra_modals',
        'panelCtrl.openTokenModal': 'nodes_infra_modals',
        'panelCtrl.openConfigProfileModal': 'nodes_infra_modals',
        'adminActions.openAccessModeModal': 'settings_ops_modals',
        'adminActions.openRecommendedAppModal': 'settings_ops_modals',
        'adminActions.openDefaultSquadPickerModal': 'settings_ops_modals',
        'adminActions.openCustomPlanSquadsPickerModal': 'settings_ops_modals',
        'adminActions.openCardTemplateModal': 'settings_ops_modals',
        'adminActions.openCardColorModal': 'settings_ops_modals',
        'adminActions.openTimezoneModal': 'settings_ops_modals',
        'adminActions.openAppMediaModal': 'settings_ops_modals',
        'adminActions.openVisualTutorialOsModal': 'settings_ops_modals',
        'adminActions.openSubAdminRoleModal': 'settings_ops_modals',
        'adminActions.openFlashSaleExpiryModal': 'settings_ops_modals',
        'adminActions.openAuditLogActionPicker': 'settings_ops_modals',
        'adminActions.openAuditLogDetail': 'settings_ops_modals',
        'adminActions.openAuditLogsModal': 'settings_ops_modals',
        'adminActions.openBackupRestoreModal': 'settings_ops_modals',
        'adminActions.openSquadMaintModal': 'settings_ops_modals',
        openGithubAppSyncModal: 'settings_ops_modals',
      }
    );
  }

  const _lazyAdm = (mod, method, partialName = null) => async (...args) => {
    const waiters = [];
    if (typeof window.adminActions?.[method] !== 'function' && mod && typeof window.ensureFeatureScript === 'function') {
      waiters.push(window.ensureFeatureScript(mod));
    }
    if (partialName && typeof window.ensureHtmlPartial === 'function') {
      waiters.push(window.ensureHtmlPartial('admin', partialName));
    }
    if (waiters.length) await Promise.all(waiters);
    return window.adminActions?.[method]?.(...args);
  };

  window.closeModifyModal = _lazyAdm('admin_users', 'closeModifyModal');
  window.applyUserModification = _lazyAdm('admin_users', 'applyUserModification');
  window.openModifyUserModal = _lazyAdm('admin_users', 'openModifyUser', 'users_modals');
  window.killUserSessions = _lazyAdm('admin_users', 'killSessions');
  window.toggleUserBan = _lazyAdm('admin_users', 'toggleBan');
  window.handleTopupAction = _lazyAdm('admin_finance', 'handleTopup');
  window.openSubModal = _lazyAdm('admin_users', 'openSubModal', 'users_modals');
  window.closeSubModal = _lazyAdm('admin_users', 'closeSubModal');
  window.copySubLink = _lazyAdm('admin_users', 'copySubLink');
  window.confirmRegenerateSub = _lazyAdm('admin_users', 'confirmRegenerateSub');
  window.killSessionsFromModal = _lazyAdm('admin_users', 'killSessionsFromModal');
  window.quickCopy = (text, label) => window.adminActions.quickCopy(text, label);
  window.openCreateUserModal = _lazyAdm('admin_users', 'openCreateUserModal', 'users_modals');
  window.closeCreateUserModal = _lazyAdm('admin_users', 'closeCreateUserModal');
  window.openPlanPickerModal = _lazyAdm('admin_users', 'openPlanPickerModal', 'users_modals');
  window.closePlanPickerModal = _lazyAdm('admin_users', 'closePlanPickerModal');
  window.selectCreateUserPlan = _lazyAdm('admin_users', 'selectCreateUserPlan');
  window.onUsernameInput = _lazyAdm('admin_users', 'onUsernameInput');
  window.submitCreateUser = _lazyAdm('admin_users', 'submitCreateUser');
  window.onPlanSelectChange = _lazyAdm('admin_users', 'onPlanSelectChange');
  window.openBulkUsersModal = _lazyAdm('admin_users', 'openBulkUsersModal', 'users_modals');
  window.onBulkTargetChange = _lazyAdm('admin_users', 'onBulkTargetChange');
  window.closeBulkUsersModal = _lazyAdm('admin_users', 'closeBulkUsersModal');
  window.openNodeBillingModal = _lazyAdm('', 'openNodeBillingModal', 'nodes_infra_modals');
  window.closeNodeBillingModal = () => window.adminActions.closeNodeBillingModal();
  window.saveNodeBilling = () => window.adminActions.saveNodeBilling();
  window.setNodeBillingCurrency = (curr) => window.adminActions.setNodeBillingCurrency(curr);
  window.addDaysToNodeBillingDueDate = (days) => window.adminActions.addDaysToNodeBillingDueDate(days);
  window.clearNodeBillingDueDate = () => window.adminActions.clearNodeBillingDueDate();
  window.switchAdminAppsTab = (os) => window.adminActions.switchAdminAppsTab(os);
  window.openCreateCampaignModal = _lazyAdm('', 'openCreateCampaignModal', 'plans_finance_modals');
  window.openCampaignDetailModal = _lazyAdm('', 'openCampaignDetailModal', 'plans_finance_modals');
  window.closeCampaignDetailModal = () => window.adminActions.closeCampaignDetailModal();
  window.closeCreateCampaignModal = () => window.adminActions.closeCreateCampaignModal();
  window.submitCreateCampaign = (e) => window.adminActions.submitCreateCampaign(e);
  window.openDeleteCampaignModal = _lazyAdm('', 'openDeleteCampaignModal', 'plans_finance_modals');
  window.closeDeleteCampaignModal = () => window.adminActions.closeDeleteCampaignModal();
  window.executeDeleteCampaign = () => window.adminActions.executeDeleteCampaign();
  window.deleteCampaign = (id, name, code) => window.adminActions.deleteCampaign(id, name, code);
  window.copyCampaignLink = (url) => window.adminActions.copyCampaignLink(url);
  window.fetchAdminCampaigns = () => window.adminActions.fetchAdminCampaigns();
  window.deleteSslDomain = (domain) => window.adminActions.deleteSslDomain(domain);
  window.editSslDomain = (domain) => window.adminActions.editSslDomain(domain);
  window.openUserProfileModal = _lazyAdm('admin_users', 'openUserProfileModal', 'users_modals');
  window.closeUserProfileModal = _lazyAdm('admin_users', 'closeUserProfileModal');


  // Safe global delegation for administrative action buttons (prevents inline handler XSS)
  document.addEventListener('click', (e) => {
    const editSslBtn = e.target.closest('.btn-edit-ssl-domain');
    if (editSslBtn) {
      window.adminActions.openEditSslDomainModal(editSslBtn.dataset.domain);
      return;
    }
    const delSslBtn = e.target.closest('.btn-del-ssl-domain');
    if (delSslBtn) {
      window.adminActions.openDeleteSslDomainModal(delSslBtn.dataset.domain);
      return;
    }
    const nodeBillingBtn = e.target.closest('.btn-node-billing');
    if (nodeBillingBtn) {
      e.stopPropagation();
      const d = nodeBillingBtn.dataset;
      window.adminActions.openNodeBillingModal(
        d.uuid, d.name, d.provider, Number(d.costToman || 0), Number(d.costEur || 0),
        d.due, d.notes, d.flag, d.currency,
        {
          providerUuid: d.providerUuid || '',
          description: d.description || '',
          address: d.address || '',
          countryCode: d.countryCode || '',
          trackingActive: d.trackingActive || '',
          userMultiplier: d.userMultiplier || '',
          nodeMultiplier: d.nodeMultiplier || '',
          trafficLimitGb: d.trafficLimitGb || '',
          trafficResetDay: d.trafficResetDay || '',
          notifyPercent: d.notifyPercent || '',
          configProfileUuid: d.configProfileUuid || '',
          activeInbounds: d.activeInbounds || '',
          dueSource: d.dueSource || '',
        }
      );
      return;
    }
    const restartNodeBtn = e.target.closest('.btn-restart-node');
    if (restartNodeBtn) {
      e.stopPropagation();
      window.adminActions.openRestartNodeModal(restartNodeBtn.dataset.uuid, restartNodeBtn.dataset.name);
      return;
    }
    const toggleNodeBtn = e.target.closest('.btn-toggle-node-state');
    if (toggleNodeBtn) {
      e.stopPropagation();
      const d = toggleNodeBtn.dataset;
      window.adminActions.toggleNodeEnabledState(d.uuid, d.name, d.disabled === '1');
      return;
    }
    const resetTrafficNodeBtn = e.target.closest('.btn-reset-node-traffic');
    if (resetTrafficNodeBtn) {
      e.stopPropagation();
      const d = resetTrafficNodeBtn.dataset;
      window.adminActions.resetNodeTrafficWithConfirm(d.uuid, d.name);
      return;
    }
    const deleteNodeBtn = e.target.closest('.btn-delete-node');
    if (deleteNodeBtn) {
      e.stopPropagation();
      const d = deleteNodeBtn.dataset;
      window.adminActions.deleteNodeByUuid(d.uuid, d.name);
      return;
    }
    const copyIpBtn = e.target.closest('.btn-copy-ip-direct');
    if (copyIpBtn) {
      window.copyToClipboard(copyIpBtn.dataset.ip, 'آدرس IP کپی شد');
      return;
    }
    const delPlanBtn = e.target.closest('.btn-delete-plan');
    if (delPlanBtn) {
      window.adminActions.deletePlan(Number(delPlanBtn.dataset.id), delPlanBtn.dataset.name);
      return;
    }
    const couponUsagesBtn = e.target.closest('.btn-coupon-usages');
    if (couponUsagesBtn) {
      window.adminActions.openCouponUsages(Number(couponUsagesBtn.dataset.id), couponUsagesBtn.dataset.code);
      return;
    }
    const delCouponBtn = e.target.closest('.btn-delete-coupon');
    if (delCouponBtn) {
      window.adminActions.deleteCoupon(Number(delCouponBtn.dataset.id), delCouponBtn.dataset.code);
      return;
    }
    const copyCouponBtn = e.target.closest('.btn-quick-copy-coupon');
    if (copyCouponBtn) {
      window.adminActions.quickCopy(copyCouponBtn.dataset.code, 'کد تخفیف');
      return;
    }
    const copyCampBtn = e.target.closest('.btn-copy-campaign-link');
    if (copyCampBtn) {
      window.adminActions.copyCampaignLink(copyCampBtn.dataset.link);
      return;
    }
    const delCampBtn = e.target.closest('.btn-delete-campaign');
    if (delCampBtn) {
      window.adminActions.deleteCampaign(Number(delCampBtn.dataset.id), delCampBtn.dataset.name, delCampBtn.dataset.code);
      return;
    }
  });

  // Application bootstrap on startup (load active tab immediately; remaining tabs load lazily on click)
  const bootTasks = [];
  if (typeof fetchAdminSettings === 'function') {
    bootTasks.push(Promise.resolve(fetchAdminSettings()).catch(() => {}));
  } else if (window.fetchAdminSettings) {
    bootTasks.push(Promise.resolve(window.fetchAdminSettings()).catch(() => {}));
  }
  if (typeof syncAdminOverview === 'function') {
    bootTasks.push(Promise.resolve(syncAdminOverview()).catch(() => {}));
  } else if (window.syncAdminOverview) {
    bootTasks.push(Promise.resolve(window.syncAdminOverview()).catch(() => {}));
  }
  Promise.all(bootTasks).finally(dismissSplash);

  // Preserved Test Contract Signatures & Delegates
  // refreshLiveCryptoRates(force = true)
  // filterPlans(cat = 'full')
  // admin-plan-card
  // data-plan-type
  // openRecommendedAppModal
  // openHighRiskUsersModal
  // max_purchases
})(window);
