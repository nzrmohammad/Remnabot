/**
 * RemnaAdmin Pro - Finance & Topups Module (admin_finance.js)
 * Card-to-card payments, transaction review, crypto gateway rates and wallet balances.
 */
(function (window) {
  'use strict';

  const $ = id => document.getElementById(id);
  const api = window.api;
  const tg = window.Telegram?.WebApp;
  const formatNumber = window.formatNumber || (n => String(n));
  const showConfirmModal = (opts) => (window.showConfirmModal || window.adminActions?.showConfirmModal || ((o) => Promise.resolve(window.confirm(o?.message || 'آیا مطمئن هستید؟'))))(opts);
  const showOperationReportModal = (opts) => (window.showOperationReportModal || window.adminActions?.showOperationReportModal || ((o) => { if (window.showToast) window.showToast(o?.title || 'عملیات ثبت شد'); }))(opts);
  window.adminActions = window.adminActions || {};

  let currentWalletTarget = null;
  let _receiptPhotoReqSeq = 0;

  window.switchFinanceSubtab = function(subtab) {
    const tabs = [
      { key: 'topups', btn: $('subtabBtnTopups'), content: $('subtabContentTopups') },
      { key: 'campaigns', btn: $('subtabBtnCampaigns'), content: $('subtabContentCampaigns') },
      { key: 'txid', btn: $('subtabBtnTxidVerifier'), content: $('subtabContentTxidVerifier') },
    ];
    const activeKey = tabs.some(t => t.key === subtab) ? subtab : 'topups';

    if (window.hapticFeedback) window.hapticFeedback('selection');

    tabs.forEach(({ key, btn, content }) => {
      const isActive = key === activeKey;
      btn?.classList.toggle('is-active', isActive);
      btn?.setAttribute('aria-selected', isActive ? 'true' : 'false');
      content?.classList.toggle('hidden', !isActive);
    });

    if (activeKey === 'topups' && typeof fetchAdminTopups === 'function') {
      fetchAdminTopups();
    } else if (activeKey === 'campaigns') {
      if (typeof window.adminActions?.fetchAdminCampaigns === 'function') {
        window.adminActions.fetchAdminCampaigns();
      }
      if (typeof window.adminActions?.fetchAdminGiveaways === 'function') {
        window.adminActions.fetchAdminGiveaways();
      }
    }
  };


  // Finance, Topups & Crypto Actions
  Object.assign(window.adminActions, {
async handleTopup(topup_id, approved) {
      const ok = await showConfirmModal({
        title: approved ? 'تایید و شارژ فیش' : 'رد کردن فیش واریزی',
        message: `آیا از ${approved ? 'تایید و شارژ' : 'رد کردن'} این فیش مطمئن هستید؟`,
        confirmText: approved ? 'تایید و شارژ' : 'رد فیش',
        isDanger: !approved,
      });
      if (!ok) return;

      try {
        const res = await window.api.handleTopupAction(topup_id, approved);
        if (res && res.ok) {
          if (window.showToast) window.showToast(`✅ ${res.message}`);
          if (window.hapticFeedback) window.hapticFeedback('success');
          fetchAdminTopups();
          if (window.syncAdminOverview) window.syncAdminOverview();
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در تعیین تکلیف فیش'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (err) {
        if (window.showToast) window.showToast('خطا در برقراری ارتباط');
      }
    },

    async openCsvKindModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const cur = $('adminCsvExportKind')?.value || 'all';
      document.querySelectorAll('#adminCsvKindList [data-csv-kind]').forEach(btn => {
        const active = btn.getAttribute('data-csv-kind') === cur;
        btn.classList.toggle('border-cyan-500', active);
        btn.classList.toggle('border-card-border', !active);
      });
      $('adminCsvKindModal')?.classList.remove('hidden');
      window.hapticFeedback?.('selection');
    },

    closeCsvKindModal() {
      $('adminCsvKindModal')?.classList.add('hidden');
    },

    selectCsvKind(kind) {
      const labels = {
        all: 'همه تراکنش‌ها',
        orders: 'سفارش‌ها و خریدها',
        topups: 'فیش‌های کارت‌به‌کارت',
        card_auto: 'کارت آنی خودکار',
        crypto: 'رمزارزها',
        ledger: 'دفتر کل کیف پول',
        partners: 'عملکرد همکاران و فروش',
      };
      const norm = Object.prototype.hasOwnProperty.call(labels, kind) ? kind : 'all';
      if ($('adminCsvExportKind')) $('adminCsvExportKind').value = norm;
      if ($('adminCsvExportKindDisplay')) $('adminCsvExportKindDisplay').textContent = labels[norm];
      this.closeCsvKindModal();
      window.hapticFeedback?.('selection');
    },

    async openCsvDaysModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const cur = String($('adminCsvExportDays')?.value ?? '30');
      document.querySelectorAll('#adminCsvDaysList [data-csv-days]').forEach(btn => {
        const active = btn.getAttribute('data-csv-days') === cur;
        btn.classList.toggle('border-cyan-500', active);
        btn.classList.toggle('border-card-border', !active);
      });
      $('adminCsvDaysModal')?.classList.remove('hidden');
      window.hapticFeedback?.('selection');
    },

    closeCsvDaysModal() {
      $('adminCsvDaysModal')?.classList.add('hidden');
    },

    selectCsvDays(days) {
      const labels = {
        '7': '7 روز اخیر',
        '30': '30 روز اخیر',
        '90': '90 روز اخیر',
        '365': '1 سال اخیر',
        '0': 'کل تاریخچه',
      };
      const norm = Object.prototype.hasOwnProperty.call(labels, String(days)) ? String(days) : '30';
      if ($('adminCsvExportDays')) $('adminCsvExportDays').value = norm;
      if ($('adminCsvExportDaysDisplay')) $('adminCsvExportDaysDisplay').textContent = labels[norm];
      this.closeCsvDaysModal();
      window.hapticFeedback?.('selection');
    },

    async exportAccountingCsv() {
      const kind = $('adminCsvExportKind')?.value || 'all';
      const days = $('adminCsvExportDays')?.value ?? '30';
      const btn = $('adminExportCsvBtn');
      const prev = btn ? btn.textContent : '';
      if (btn) {
        btn.disabled = true;
        btn.textContent = '...';
      }
      try {
        const res = await window.api.downloadAccountingCsv(kind, days);
        if (!res || !res.ok || !res.blob) {
          window.showToast?.('⚠️ خطا در تهیه فایل حسابداری CSV');
          return;
        }
        const url = URL.createObjectURL(res.blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `remnabot_accounting_${kind}_${days}d.csv`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 3000);
        window.showToast?.('📥 فایل CSV حسابداری دانلود شد.', 'success');
        window.hapticFeedback?.('success');
      } catch (_) {
        window.showToast?.('❌ خطای شبکه در دانلود CSV');
      } finally {
        if (btn) {
          btn.disabled = false;
          btn.textContent = prev || 'دانلود CSV';
        }
      }
    },

// --- Wallet Actions ---
    async openWalletModal(telegram_id, name) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'users_modals');
      }
      currentWalletTarget = { telegram_id, name };
      const modal = $('walletModal');
      const title = $('walletModalTitle');
      const amtInput = $('walletModalAmount');
      const reasonInput = $('walletModalReason');
      if (modal) modal.classList.remove('hidden');
      if (title) title.innerHTML = `<img src="/static/img/icons/wallet.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0 inline-block align-middle ml-1.5" width="16" height="16" alt="" /><span>کیف پول: ${escapeHtml(name)}</span>`;
      if (amtInput) amtInput.value = '50000';
      if (reasonInput) reasonInput.value = 'شارژ دستی توسط مدیریت';
      amtInput?.focus();
    },

    closeWalletModal() {
      $('walletModal')?.classList.add('hidden');
      currentWalletTarget = null;
    },

    async applyWalletModification() {
      if (!currentWalletTarget) return;
      const rawAmount = parseInt($('walletModalAmount')?.value || '0', 10);
      if (isNaN(rawAmount) || rawAmount <= 0) {
        if (window.showToast) window.showToast('لطفاً مبلغ معتبری وارد کنید.');
        return;
      }
      const finalAmount = walletActionType === 'add' ? rawAmount : -rawAmount;
      const reason = $('walletModalReason')?.value?.trim() || 'شارژ توسط مدیریت';
      const submitBtn = $('walletModalSubmitBtn');
      if (submitBtn) { submitBtn.disabled = true; submitBtn.innerText = 'در حال ثبت...'; }

      try {
        const res = await window.api.modifyUserWallet(currentWalletTarget.telegram_id, finalAmount, reason);
        if (res && res.ok) {
          const oldBal = Number(res.old_balance !== undefined ? res.old_balance : 0);
          const newBal = Number(res.new_balance !== undefined ? res.new_balance : 0);
          const delta = Number(res.delta !== undefined ? res.delta : finalAmount);
          const isAdd = delta > 0;
          const targetName = currentWalletTarget.name;
          const targetId = currentWalletTarget.telegram_id;

          this.closeWalletModal();
          if (window.fetchAdminUsers) window.fetchAdminUsers();
          if (window.syncAdminOverview) window.syncAdminOverview();

          showOperationReportModal({
            title: 'گزارش تراکنش کیف پول',
            subtitle: isAdd ? 'افزایش موجودی با موفقیت ثبت شد' : 'کسر موجودی با موفقیت ثبت شد',
            iconType: 'success',
            items: [
              { label: 'کاربر منتخب', value: targetName },
              { label: 'شناسه تلگرام', value: `#${targetId}`, dir: 'ltr' },
              { label: 'نوع عملیات', value: isAdd ? 'افزایش اعتبار (شارژ دستی)' : 'کسر موجودی دستی', color: isAdd ? 't-success' : 't-danger' },
              { label: 'موجودی قبلی', value: `${formatNumber(oldBal)} تومان`, dir: 'rtl' },
              { label: 'مبلغ تغییر یافته', value: `${isAdd ? '+' : ''}${formatNumber(delta)} تومان`, color: isAdd ? 't-success' : 't-danger', dir: 'rtl' },
              { label: 'موجودی جدید کیف پول', value: `${formatNumber(newBal)} تومان`, highlight: true },
              { label: 'توضیحات / بابت', value: reason || 'ثبت توسط مدیریت' },
            ]
          });
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در تغییر موجودی'}`);
          if (window.hapticFeedback) window.hapticFeedback('error');
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطای شبکه در ثبت موجودی');
      } finally {
        if (submitBtn) { submitBtn.disabled = false; submitBtn.innerText = 'ثبت تغییر موجودی'; }
      }
    },

async openReceiptImageModal(photoUrl, topupId) {
      const reqSeq = ++_receiptPhotoReqSeq;
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      if (reqSeq !== _receiptPhotoReqSeq) return;
      const modal = $('receiptPhotoModal');
      const img = $('receiptModalImage');
      const spinner = $('receiptModalSpinner');
      const errBox = $('receiptModalError');
      const textBox = $('receiptModalTextInfo');
      const titleEl = $('receiptModalTitle');

      if (titleEl) titleEl.textContent = topupId ? `تصویر رسید فیش ${topupId}` : 'تصویر رسید واریزی';
      if (modal) modal.classList.remove('hidden');
      if (img) {
        img.onload = null;
        img.onerror = null;
        img.removeAttribute('src');
        img.classList.add('hidden');
      }
      if (textBox) textBox.classList.add('hidden');
      if (errBox) errBox.classList.add('hidden');
      if (spinner) spinner.classList.remove('hidden');

      try {
        const fetchUrl = photoUrl || `/api/admin/topup/photo?id=${encodeURIComponent(topupId || '')}`;
        let blob;
        try {
          blob = await window.api.getBlob(fetchUrl, { timeoutMs: 18000 });
        } catch (fetchErr) {
          if (fetchErr?.status === 404) {
            throw new Error('تصویری برای این فیش یافت نشد یا ثبت نشده است.');
          }
          if (fetchErr?.status === 504 || fetchErr?.isTimeout) {
            throw new Error('زمان دریافت تصویر از سرور تلگرام به پایان رسید. لطفاً مجدداً تلاش کنید.');
          }
          throw new Error('خطا در دریافت تصویر رسید از تلگرام');
        }

        if (reqSeq !== _receiptPhotoReqSeq) return;
        if (!blob || blob.size === 0) {
          throw new Error('فایل تصویر دریافت نشد.');
        }
        if (blob.type && !blob.type.startsWith('image/') && blob.type !== 'application/octet-stream') {
          throw new Error('فایل دریافتی از سرور یک تصویر معتبر نیست.');
        }

        const safeBlob = (!blob.type || blob.type === 'application/octet-stream')
          ? new Blob([blob], { type: 'image/jpeg' })
          : blob;
        const objectUrl = URL.createObjectURL(safeBlob);
        if (img) {
          if (img.dataset.objectUrl) {
            try { URL.revokeObjectURL(img.dataset.objectUrl); } catch (_) {}
          }
          img.dataset.objectUrl = objectUrl;
          img.loading = 'eager';
          let settled = false;
          let loadGuardTimer = null;
          const finishLoad = () => {
            if (settled) return;
            settled = true;
            if (loadGuardTimer) { clearTimeout(loadGuardTimer); loadGuardTimer = null; }
            if (reqSeq !== _receiptPhotoReqSeq) return;
            if (spinner) spinner.classList.add('hidden');
            img.classList.remove('hidden');
          };
          const failLoad = () => {
            if (settled) return;
            settled = true;
            if (loadGuardTimer) { clearTimeout(loadGuardTimer); loadGuardTimer = null; }
            if (reqSeq !== _receiptPhotoReqSeq) return;
            if (spinner) spinner.classList.add('hidden');
            if (errBox) {
              errBox.textContent = 'فرمت یا داده‌های این تصویر در مرورگر قابل نمایش نیست.';
              errBox.classList.remove('hidden');
            }
          };
          img.onload = finishLoad;
          img.onerror = failLoad;
          img.src = objectUrl;
          // Ensure image decodes eagerly even before unhiding in WebViews
          if (typeof img.decode === 'function') {
            img.decode().then(finishLoad).catch(() => {});
          }
          if (img.complete && img.naturalWidth > 0) {
            finishLoad();
          }
          loadGuardTimer = setTimeout(() => {
            if (!settled && reqSeq === _receiptPhotoReqSeq) {
              if (img.complete && img.naturalWidth > 0) finishLoad();
              else finishLoad(); // reveal decoded blob image instead of hanging spinner
            }
          }, 3000);
        }
      } catch (err) {
        if (reqSeq !== _receiptPhotoReqSeq) return;
        if (spinner) spinner.classList.add('hidden');
        if (errBox) {
          errBox.textContent = err.message || 'خطا در بارگذاری تصویر فیش';
          errBox.classList.remove('hidden');
        }
      }

      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    async showReceiptInfoModal(topupId, receiptHash, amount) {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const modal = $('receiptPhotoModal');
      const img = $('receiptModalImage');
      const spinner = $('receiptModalSpinner');
      const errBox = $('receiptModalError');
      const textBox = $('receiptModalTextInfo');
      const textContent = $('receiptModalTextContent');
      const titleEl = $('receiptModalTitle');

      if (titleEl) titleEl.textContent = `مشخصات فیش واریزی ${topupId}`;
      if (modal) modal.classList.remove('hidden');
      if (spinner) spinner.classList.add('hidden');
      if (errBox) errBox.classList.add('hidden');
      if (img) img.classList.add('hidden');

      let cleanText = receiptHash || 'بدون اطلاعات پیگیری';
      if (cleanText.startsWith('text:')) {
        cleanText = cleanText.substring(5);
      }

      if (textContent) {
        textContent.textContent = `${cleanText}\nمبلغ: ${amount} تومان`;
      }
      if (textBox) textBox.classList.remove('hidden');

      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    closeReceiptPhotoModal() {
      _receiptPhotoReqSeq++;
      const modal = $('receiptPhotoModal');
      const img = $('receiptModalImage');
      const spinner = $('receiptModalSpinner');
      if (spinner) spinner.classList.add('hidden');
      if (img) {
        img.onload = null;
        img.onerror = null;
        img.removeAttribute('src');
        if (img.dataset.objectUrl) {
          try { URL.revokeObjectURL(img.dataset.objectUrl); } catch (_) {}
          delete img.dataset.objectUrl;
        }
      }
      if (modal) modal.classList.add('hidden');
    },

async openCryptoRatesModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const modal = $('cryptoRatesModal');
      if (modal) modal.classList.remove('hidden');
      this.refreshLiveCryptoRates();
      if (window.hapticFeedback) window.hapticFeedback('impact');
    },

    closeCryptoRatesModal() {
      $('cryptoRatesModal')?.classList.add('hidden');
    },

    async refreshLiveCryptoRates(force = true) {
      const container = $('cryptoRatesContent');
      if (!container) return;
      container.innerHTML = '<div class="p-6 text-center text-xs text-slate-400">در حال استعلام جدیدترین نرخ‌ها از صرافی‌های معتبر...</div>';
      try {
        const res = await window.api.getAdminCryptoRates(force);
        if (!res || !res.ok) {
          container.innerHTML = `<div class="p-6 text-center text-xs t-danger">${escapeHtml(res?.error || 'خطا در دریافت نرخ‌ها')}</div>`;
          return;
        }

        const bestTon = res.best_ton || {};
        const bestUsdt = res.best_usdt || {};
        const bestEur = res.best_eur || {};
        const bestTrx = res.best_trx || {};
        const bestPol = res.best_pol || {};
        const bestBnb = res.best_bnb || {};
        const bestDoge = res.best_doge || {};
        const bestSol = res.best_sol || {};
        const bestXrp = res.best_xrp || {};
        const bestXlm = res.best_xlm || {};
        window.lastLiveCryptoRates = {
          ton: bestTon.price,
          usdt: bestUsdt.price,
          eur: bestEur.price,
          trx: bestTrx.price,
          pol: bestPol.price,
          bnb: bestBnb.price,
          doge: bestDoge.price,
          sol: bestSol.price,
          xrp: bestXrp.price,
          xlm: bestXlm.price,
        };
        if (bestEur.price) window.currentEurRate = bestEur.price;
        if (bestUsdt.price) window.currentUsdRate = bestUsdt.price;

        const _buildRateSectionHtml = (coinType, title, pricesObj, bestObj, usdPrice, usdDigits, btnCls, usdCls) => {
          const rows = Object.entries(pricesObj || {}).map(([src, p]) => `
            <div class="flex items-center justify-between py-1.5 px-2.5 rounded-xl card-inset border border-card-border hover:border-cyan-500/40 transition">
              <span class="t-main font-medium text-[11px]">${escapeHtml(src)}</span>
              <div class="flex items-center gap-2">
                <span class="font-sans font-bold t-main text-[11px] num-bidi">${formatNumber(p)} <span class="text-[11px] t-muted font-sans">تومان</span></span>
                <button type="button" data-act="adminActions.applySpecificRate" data-args='["${coinType}", ${Number(p)}, "$this"]' class="${btnCls} text-[11px] font-bold px-2 py-0.5 rounded-lg transition active:scale-95">
                  اعمال
                </button>
              </div>
            </div>`).join('');
          let globalRow = '';
          if (usdPrice) {
            const globalSrc = coinType === 'ton'
              ? (res.global_ton_source ? `${res.global_ton_source} (جهانی)` : 'بایننس (جهانی)')
              : 'بایننس (جهانی)';
            globalRow = `
              <div class="flex items-center justify-between py-1.5 px-2.5 rounded-xl card-inset border border-card-border hover:border-cyan-500/40 transition">
                <span class="t-main font-medium text-[11px]">${escapeHtml(globalSrc)}</span>
                <div class="flex items-center gap-2">
                  <span class="font-sans font-bold ${usdCls} text-[11px] num-bidi">$${Number(usdPrice).toFixed(usdDigits)}</span>
                  ${bestObj?.price ? `
                  <button type="button" data-act="adminActions.applySpecificRate" data-args='["${coinType}", ${Number(bestObj.price)}, "$this"]' class="${btnCls} text-[11px] font-bold px-2 py-0.5 rounded-lg transition active:scale-95">
                    اعمال
                  </button>` : ''}
                </div>
              </div>`;
          }
          const combined = rows + globalRow;
          return `
            <div class="space-y-1.5 mt-3 first:mt-0">
              <span class="text-[11px] font-bold t-muted block px-1">${escapeHtml(title)}</span>
              <div class="space-y-1">${combined || '<div class="text-[11px] t-muted text-center py-1">اطلاعاتی دریافت نشد</div>'}</div>
            </div>`;
        };

        const ratesBodyHtml = [
          _buildRateSectionHtml('usdt', 'استعلام صرافی‌های داخلی (USDT تتر):', res.usdt_prices, bestUsdt, null, 0, 'bg-transparent hover:bg-emerald-500/10 t-success border border-emerald-500/40', 't-success'),
          _buildRateSectionHtml('eur', 'استعلام نرخ ارز یورو (EUR):', res.eur_prices, bestEur, null, 0, 'bg-transparent hover:bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border border-indigo-500/40', 't-main'),
          _buildRateSectionHtml('ton', 'استعلام صرافی‌ها (TON تون):', res.ton_prices, bestTon, res.binance_usd, 2, 'bg-transparent hover:bg-cyan-500/10 t-accent border border-cyan-500/40', 'text-cyan-600 dark:text-cyan-300'),
          _buildRateSectionHtml('trx', 'استعلام صرافی‌ها (TRX ترون):', res.trx_prices, bestTrx, res.binance_trx_usd, 4, 'bg-transparent hover:bg-rose-500/10 t-danger border border-rose-500/40', 'text-rose-600 dark:text-rose-300'),
          _buildRateSectionHtml('pol', 'استعلام صرافی‌ها (POL پلیگان):', res.pol_prices, bestPol, res.binance_pol_usd, 4, 'bg-transparent hover:bg-purple-500/10 t-purple border border-purple-500/40', 't-purple'),
          _buildRateSectionHtml('bnb', 'استعلام صرافی‌ها (BNB بایننس کوین):', res.bnb_prices, bestBnb, res.binance_bnb_usd, 2, 'bg-transparent hover:bg-amber-500/10 t-warn border border-amber-500/40', 'text-amber-600 dark:text-amber-300'),
          _buildRateSectionHtml('doge', 'استعلام صرافی‌ها (DOGE دوج‌کوین):', res.doge_prices, bestDoge, res.binance_doge_usd, 4, 'bg-transparent hover:bg-yellow-500/10 text-yellow-600 dark:text-yellow-400 border border-yellow-500/40', 'text-yellow-600 dark:text-yellow-300'),
          _buildRateSectionHtml('sol', 'استعلام صرافی‌ها (SOL سولانا):', res.sol_prices, bestSol, res.binance_sol_usd, 2, 'bg-transparent hover:bg-teal-500/10 text-teal-600 dark:text-teal-400 border border-teal-500/40', 'text-teal-600 dark:text-teal-300'),
          _buildRateSectionHtml('xrp', 'استعلام صرافی‌ها (XRP ریپل):', res.xrp_prices, bestXrp, res.binance_xrp_usd, 4, 'bg-transparent hover:bg-sky-500/10 text-sky-600 dark:text-sky-400 border border-sky-500/40', 'text-sky-600 dark:text-sky-300'),
          _buildRateSectionHtml('xlm', 'استعلام صرافی‌ها (XLM استلار):', res.xlm_prices, bestXlm, res.binance_xlm_usd, 4, 'bg-transparent hover:bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border border-indigo-500/40', 'text-indigo-600 dark:text-indigo-300'),
        ].join('');

        container.innerHTML = `
          ${ratesBodyHtml}

          <!-- Stars Auto-Calculation from Live USDT Benchmark -->
          <div class="space-y-1.5 mt-3 pt-2.5 border-t border-card-border">
            <div class="flex items-center justify-between px-1">
              <span id="modalStarsBenchmarkTitle" class="text-[11px] font-bold t-warn flex items-center gap-1">
                <img src="/static/img/icons/star.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
                <span>نرخ پیشنهادی استارز:</span>
              </span>
            </div>
            <div class="space-y-1.5">
              <div class="flex items-center justify-between py-1.5 px-2.5 rounded-xl card-inset border border-card-border hover:border-cyan-500/40 transition">
                <div>
                  <span class="t-main font-bold text-[11px] flex items-center gap-1">
                    <img src="/static/img/icons/shield.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
                    <span>فرمول بدون ضرر</span>
                  </span>
                  <span class="text-[11px] t-muted">نقد کردن با کسر کارمزد تلگرام</span>
                </div>
                <div class="flex items-center gap-2">
                  <span id="modalStarsLosslessPrice" class="font-sans font-bold text-amber-700 dark:text-amber-300 text-[11px]"></span>
                  <button id="modalStarsLosslessBtn" class="bg-transparent hover:bg-amber-500/10 t-warn hover:text-amber-600 dark:hover:text-amber-300 border border-amber-500/40 text-[11px] font-bold px-2 py-0.5 rounded-lg transition active:scale-95">
                    اعمال
                  </button>
                </div>
              </div>
              <div class="flex items-center justify-between py-1.5 px-2.5 rounded-xl card-inset border border-card-border hover:border-cyan-500/40 transition">
                <div>
                  <span class="t-main font-bold text-[11px] flex items-center gap-1">
                    <img src="/static/img/icons/ticket.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" width="14" height="14" alt="" />
                    <span>نرخ خرید فرگمنت</span>
                  </span>
                  <span class="text-[11px] t-muted">بر اساس قیمت خرید استارز در فرگمنت</span>
                </div>
                <div class="flex items-center gap-2">
                  <span id="modalStarsFragmentPrice" class="font-sans font-bold text-blue-700 dark:text-blue-300 text-[11px]"></span>
                  <button id="modalStarsFragmentBtn" class="bg-transparent hover:bg-blue-500/10 text-blue-600 dark:text-blue-400 hover:text-blue-700 dark:hover:text-blue-300 border border-blue-500/40 text-[11px] font-bold px-2 py-0.5 rounded-lg transition active:scale-95">
                    اعمال
                  </button>
                </div>
              </div>
            </div>
          </div>
        `;

        const initialUsdt = bestUsdt.price || window.lastLiveCryptoRates?.usdt || window.currentUsdRate || 95000;
        this.updateModalStarsRates(initialUsdt);
      } catch (e) {
        container.innerHTML = '<div class="p-6 text-center text-xs t-danger">خطای ارتباط با سرور در استعلام نرخ‌ها</div>';
      }
    },

    updateModalStarsRates(usdtPrice) {
      const p = parseInt(usdtPrice || '0', 10) || window.currentUsdRate || 95000;
      const lossless = Math.max(100, Math.round(p * 0.0143));
      const fragment = Math.max(100, Math.round(p * 0.015));
      if (!window.lastLiveCryptoRates) window.lastLiveCryptoRates = {};
      window.lastLiveCryptoRates.stars = lossless;

      const titleEl = $('modalStarsBenchmarkTitle');
      if (titleEl) {
        const titleSpan = titleEl.querySelector('span');
        const label = `نرخ پیشنهادی استارز (بر اساس دلار ${formatNumber(p)} ت):`;
        if (titleSpan) {
          titleSpan.textContent = label;
        } else {
          titleEl.textContent = label;
        }
      }

      const losslessPriceEl = $('modalStarsLosslessPrice');
      if (losslessPriceEl) losslessPriceEl.innerHTML = `${formatNumber(lossless)} <span class="text-[11px] text-slate-400 font-sans">تومان</span>`;

      const fragmentPriceEl = $('modalStarsFragmentPrice');
      if (fragmentPriceEl) fragmentPriceEl.innerHTML = `${formatNumber(fragment)} <span class="text-[11px] text-slate-400 font-sans">تومان</span>`;

      const losslessBtn = $('modalStarsLosslessBtn');
      if (losslessBtn) {
        losslessBtn.onclick = () => window.adminActions.applySpecificRate('stars', lossless, losslessBtn);
        losslessBtn.textContent = 'اعمال';
        losslessBtn.classList.remove('bg-emerald-500/20', 'text-emerald-700', 'dark:text-emerald-300', 'text-emerald-300', 'border-emerald-500');
      }

      const fragmentBtn = $('modalStarsFragmentBtn');
      if (fragmentBtn) {
        fragmentBtn.onclick = () => window.adminActions.applySpecificRate('stars', fragment, fragmentBtn);
        fragmentBtn.textContent = 'اعمال';
        fragmentBtn.classList.remove('bg-emerald-500/20', 'text-emerald-700', 'dark:text-emerald-300', 'text-emerald-300', 'border-emerald-500');
      }
    },

    async applySpecificRate(type, val, btnEl) {
      if (!val) return;
      const numVal = parseInt(val, 10);
      if (isNaN(numVal) || numVal <= 0) return;

      if (!window.lastLiveCryptoRates) window.lastLiveCryptoRates = {};
      window.lastLiveCryptoRates[type] = numVal;

      const rateCfgMap = {
        usdt: { inputId: 'settingUsdtRate', field: 'usdt_rate_toman', label: 'تتر' },
        eur: { inputId: 'settingEurRate', field: 'eur_rate_toman', label: 'یورو' },
        ton: { inputId: 'settingTonRate', field: 'ton_rate_toman', label: 'تون' },
        trx: { inputId: 'settingTrxRate', field: 'trx_rate_toman', label: 'ترون' },
        pol: { inputId: 'settingPolRate', field: 'pol_rate_toman', label: 'پلیگان' },
        bnb: { inputId: 'settingBnbRate', field: 'bnb_rate_toman', label: 'بایننس کوین (BNB)' },
        doge: { inputId: 'settingDogeRate', field: 'doge_rate_toman', label: 'دوج‌کوین (DOGE)' },
        sol: { inputId: 'settingSolRate', field: 'sol_rate_toman', label: 'سولانا (SOL)' },
        xrp: { inputId: 'settingXrpRate', field: 'xrp_rate_toman', label: 'ریپل (XRP)' },
        xlm: { inputId: 'settingXlmRate', field: 'xlm_rate_toman', label: 'استلار (XLM)' },
        stars: { inputId: 'settingStarsRate', field: 'stars_rate_toman', label: 'استارز' },
      };
      const cfg = rateCfgMap[type];
      const payload = {};
      if (cfg) {
        const inp = $(cfg.inputId);
        if (inp) inp.value = numVal;
        payload[cfg.field] = numVal;
        if (type === 'usdt') {
          window.currentUsdRate = numVal;
          this.updateStarsHint();
          this.updateModalStarsRates(numVal);
        } else if (type === 'eur') {
          window.currentEurRate = numVal;
        }
      }

      if (btnEl) {
        const parent = btnEl.closest('.space-y-1') || btnEl.closest('.space-y-1\\.5');
        if (parent) {
          parent.querySelectorAll('button').forEach(b => {
            b.textContent = 'اعمال';
            b.classList.remove('bg-emerald-500/20', 'text-emerald-700', 'dark:text-emerald-300', 'text-emerald-300', 'border-emerald-500');
          });
        }
        btnEl.textContent = '✓ اعمال شد';
        btnEl.classList.add('bg-emerald-500/20', 'text-emerald-700', 'dark:text-emerald-300', 'border-emerald-500');
      }

      try {
        const res = await window.api.saveAdminSettings(payload);
        if (res && res.ok) {
          const typeName = cfg?.label || type.toUpperCase();
          if (window.showToast) window.showToast(`✅ نرخ ${typeName} به ${formatNumber(numVal)} تومان ذخیره شد`);
          if (window.hapticFeedback) window.hapticFeedback('success');
        } else {
          if (window.showToast) window.showToast(`⚠️ نرخ تنظیم شد اما در سرور ذخیره نشد: ${res?.error || ''}`);
        }
      } catch (err) {
        if (window.showToast) window.showToast('خطا در ذخیره نرخ در سرور');
      }
    },

    async applyLiveCryptoRates() {
      const rateMappings = [
        ['usdt', 'settingUsdtRate', 'usdt_rate_toman', 95000],
        ['ton', 'settingTonRate', 'ton_rate_toman', 0],
        ['eur', 'settingEurRate', 'eur_rate_toman', 105000],
        ['trx', 'settingTrxRate', 'trx_rate_toman', 0],
        ['pol', 'settingPolRate', 'pol_rate_toman', 0],
        ['bnb', 'settingBnbRate', 'bnb_rate_toman', 0],
        ['doge', 'settingDogeRate', 'doge_rate_toman', 0],
        ['sol', 'settingSolRate', 'sol_rate_toman', 0],
        ['xrp', 'settingXrpRate', 'xrp_rate_toman', 0],
        ['xlm', 'settingXlmRate', 'xlm_rate_toman', 0],
      ];
      const payload = {};
      rateMappings.forEach(([key, inpId, field, fallback]) => {
        const inp = $(inpId);
        const val = window.lastLiveCryptoRates?.[key] || parseInt(inp?.value || String(fallback), 10);
        if (inp && val) inp.value = val;
        if (key === 'usdt' && val) window.currentUsdRate = val;
        if (key === 'eur' && val) window.currentEurRate = val;
        payload[field] = val;
      });
      const starsInp = $('settingStarsRate');
      const usdtVal = payload.usdt_rate_toman || 95000;
      const hasLiveUsdt = Boolean(window.lastLiveCryptoRates?.usdt);
      const starsVal = window.lastLiveCryptoRates?.stars
        || (hasLiveUsdt ? Math.max(100, Math.round(usdtVal * 0.013)) : 0)
        || parseInt(starsInp?.value || '0', 10)
        || Math.max(100, Math.round(usdtVal * 0.013));
      if (starsInp && starsVal) starsInp.value = starsVal;
      payload.stars_rate_toman = starsVal;

      try {
        const res = await window.api.saveAdminSettings(payload);
        if (res && res.ok) {
          if (window.showToast) window.showToast('✅ تمامی نرخ‌ها با موفقیت ذخیره شدند');
          this.closeCryptoRatesModal();
          this.updateStarsHint();
          if (window.hapticFeedback) window.hapticFeedback('success');
        } else {
          if (window.showToast) window.showToast(`⚠️ ${res?.error || 'خطا در ثبت نرخ‌ها'}`);
        }
      } catch (e) {
        if (window.showToast) window.showToast('خطا در ذخیره نرخ‌ها');
      }
    }
  });

  let walletActionType = 'add';
  const walletActionAddBtn = $('walletActionAddBtn');
  const walletActionDeductBtn = $('walletActionDeductBtn');

  walletActionAddBtn?.addEventListener('click', () => {
    walletActionType = 'add';
    walletActionAddBtn.className = 'py-2 rounded-xl bg-emerald-600 text-white font-bold transition flex items-center justify-center gap-1 shadow-sm';
    walletActionDeductBtn.className = 'py-2 rounded-xl t-muted hover:t-main font-medium transition flex items-center justify-center gap-1';
  });

  walletActionDeductBtn?.addEventListener('click', () => {
    walletActionType = 'deduct';
    walletActionDeductBtn.className = 'py-2 rounded-xl bg-rose-600 text-white font-bold transition flex items-center justify-center gap-1 shadow-sm';
    walletActionAddBtn.className = 'py-2 rounded-xl t-muted hover:t-main font-medium transition flex items-center justify-center gap-1';
  });

  // --- 7. Pending Topups Fetcher ---
  async function fetchAdminTopups() {
    const container = $('adminPendingTopupsList');
    if (!container) return;
    if (!container.children || container.children.length === 0) {
      container.innerHTML = '<div class="p-4 text-center text-xs text-slate-400">در حال دریافت فیش‌ها...</div>';
    }

    try {
      const res = await window.api.getAdminTopups();
      if (!res || !res.ok) {
        container.innerHTML = `<div class="p-6 text-center t-danger text-xs">${escapeHtml(res?.error || 'خطا در دریافت فیش‌ها')}</div>`;
        return;
      }

      const topups = res.topups || [];
      const topupPing = $('topupsPendingPingBadge');
      const financeNavPing = $('financeNavPingBadge');
      if (topups.length > 0) {
        topupPing?.classList.remove('hidden');
        financeNavPing?.classList.remove('hidden');
      } else {
        topupPing?.classList.add('hidden');
        financeNavPing?.classList.add('hidden');
      }

      if (topups.length === 0) {
        container.innerHTML = `
          <div class="empty-state">
            <img src="/static/img/icons/receipt.svg?v=fl2" class="empty-state-icon" width="40" height="40" alt="" />
            <span class="empty-state-title">هیچ فیش واریزی در انتظاری وجود ندارد</span>
            <span class="empty-state-desc">تمامی پرداخت‌های کارت به کارت بررسی شده‌اند.</span>
          </div>
        `;
        return;
      }

      container.innerHTML = topups.map(t => {
        const uLabel = t.full_name || (t.username ? '@' + t.username : `کاربر ${t.telegram_id}`);
        const initial = (uLabel[0] || 'U').toUpperCase();
        const dateStr = t.created_at ? new Date(t.created_at).toLocaleDateString('fa-IR', { numberingSystem: 'latn', hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }) : '—';
        const avatarSrc = t.avatar_url || `/api/user/avatar?user_id=${t.telegram_id}`;
        const hasPhoto = Boolean(t.has_photo || t.receipt_photo_id || (t.receipt_hash && (t.receipt_hash.startsWith('img:') || t.receipt_hash.startsWith('photo:'))));
        const photoUrl = hasPhoto ? `/api/admin/topup/photo?id=${t.id}` : null;
        const usernameTag = t.username ? `@${t.username}` : '';

        return `
          <div class="topup-card card rounded-2xl p-3.5 space-y-3 shadow-md relative overflow-hidden transition hover:border-cyan-500/40">
            <!-- Top Status Row: Receipt & Status on right (بدون علامت #), Date on left -->
            <div class="flex items-center justify-between border-b border-card-border pb-2">
              <div class="flex items-center gap-1.5">
                <span class="font-sans text-xs font-bold t-warn">فیش ${t.id}</span>
                <span class="badge badge-warn rounded-lg text-[11px]">
                  <span class="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse"></span>
                  در انتظار بررسی
                </span>
              </div>
              <span class="font-sans text-[11px] t-subtle" dir="ltr">${dateStr}</span>
            </div>

            <!-- Middle Row: Username + Numeric ID on right, Circular Avatar + Name & Price on left -->
            <div class="flex items-center justify-between gap-2.5">
              <!-- Right column: Username on line 1, Numeric ID on line 2 -->
              <div class="flex flex-col items-start justify-center gap-0.5 font-sans text-[11px] t-muted min-w-0 text-right">
                ${t.username ? `<span dir="ltr" data-copy="@${escapeHtml(t.username)}" data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify(['@' + t.username, 'نام کاربری']))}" class="inline-block bidi-isolate cursor-pointer hover:t-accent t-muted font-sans truncate max-w-[130px] leading-tight" title="@${escapeHtml(t.username)}">@${escapeHtml(t.username)}</span>` : ''}
                <span dir="ltr" class="inline-block bidi-isolate cursor-pointer hover:t-accent t-subtle font-sans leading-tight" data-copy="${t.telegram_id}" data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify([String(t.telegram_id), 'شناسه عددی']))}" title="شناسه عددی">${t.telegram_id}</span>
              </div>

              <!-- Left column: Circular Avatar + Name + Price + Toman -->
              <div class="flex items-center gap-2.5 flex-shrink-0 min-w-0" dir="rtl">
                <div class="min-w-0 space-y-0.5 text-left" dir="rtl">
                  <b class="t-main text-xs font-bold block truncate max-w-[140px] cursor-pointer hover:t-accent" data-copy="${escapeHtml(uLabel)}" data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify([uLabel, 'نام']))}" title="${escapeHtml(uLabel)}">${escapeHtml(uLabel)}</b>
                  <div class="flex items-baseline justify-end gap-1 t-success font-bold" dir="rtl">
                    <span class="text-sm font-black font-sans leading-none">${formatNumber(t.amount || 0)}</span>
                    <span class="text-[11px] t-success font-sans">تومان</span>
                  </div>
                </div>
                <div class="w-10 h-10 rounded-full bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center font-bold text-white text-xs shadow flex-shrink-0 overflow-hidden relative">
                  <img data-auth-avatar="${escapeHtml(avatarSrc)}" alt="Avatar" class="w-full h-full object-cover hidden" />
                  <span class="font-bold">${escapeHtml(initial)}</span>
                </div>
              </div>
            </div>

            <!-- Action Buttons: Chat on right, Photo icon & Action buttons on left (همه بدون پس‌زمینه) -->
            <div class="flex items-center justify-between gap-2 pt-1 border-t border-card-border">
              <button type="button" data-action="chat" data-tgid="${t.telegram_id}" data-name="${escapeHtml(uLabel)}" data-tag="${escapeHtml(usernameTag || ('#' + t.telegram_id))}" data-topupid="${t.id}" data-act="adminActions.openUserChat" data-args="${escapeHtml(JSON.stringify([String(t.telegram_id), uLabel, usernameTag || ('#' + t.telegram_id), String(t.id)]))}" class="btn btn-secondary px-3 py-1.5 rounded-xl text-xs font-medium transition flex items-center gap-1.5 active:scale-95" title="گفتگوی مستقیم با کاربر">
                <img src="/static/img/icons/chat.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5 shrink-0" alt="" />
                <span>چت با کاربر</span>
              </button>

              <div class="flex items-center gap-1.5">
                ${hasPhoto ? `
                  <button type="button" data-photo-url="${escapeHtml(photoUrl)}" data-topupid="${t.id}" data-act="adminActions.openReceiptImageModal" data-args="${escapeHtml(JSON.stringify([photoUrl, Number(t.id)]))}" class="w-8 h-8 rounded-xl bg-transparent hover:bg-cyan-500/10 t-accent border border-cyan-500/40 flex items-center justify-center transition active:scale-95 shadow-sm" title="مشاهده تصویر فیش">
                    <img src="/static/img/icons/photo.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="تصویر فیش" />
                  </button>
                ` : `
                  <button type="button" data-action="receipt-info" data-topupid="${t.id}" data-hash="${escapeHtml(t.receipt_hash || '')}" data-amount="${formatNumber(t.amount || 0)}" data-act="adminActions.showReceiptInfoModal" data-args="${escapeHtml(JSON.stringify([String(t.id), String(t.receipt_hash || ''), formatNumber(t.amount || 0)]))}" class="w-8 h-8 rounded-xl bg-transparent hover:bg-cyan-500/10 t-accent border border-cyan-500/40 flex items-center justify-center transition active:scale-95 shadow-sm" title="مشاهده مشخصات رسید / کد پیگیری">
                    <img src="/static/img/icons/receipt.svg?v=fl2" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="مشخصات فیش" />
                  </button>
                `}
                <button type="button" data-act="adminActions.handleTopup" data-args="[${Number(t.id)}, false]" class="w-8 h-8 rounded-xl bg-transparent hover:bg-rose-500/10 text-rose-500 hover:t-danger border border-rose-500/40 flex items-center justify-center transition active:scale-95 font-bold text-sm shadow-sm" title="رد فیش">
                  <img src="/static/img/icons/cross.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" alt="رد" />
                </button>
                <button type="button" data-act="adminActions.handleTopup" data-args="[${Number(t.id)}, true]" class="w-8 h-8 rounded-xl bg-transparent hover:bg-emerald-500/10 t-success hover:opacity-80 border border-emerald-500/40 flex items-center justify-center transition active:scale-95 font-bold text-sm shadow-sm" title="تایید و شارژ موجودی">
                  <img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" alt="تایید" />
                </button>
              </div>
            </div>
          </div>
        `;
      }).join('');
      if (typeof window.hydrateAuthAvatars === 'function') window.hydrateAuthAvatars(container);
    } catch (err) {
      container.innerHTML = '<div class="p-4 text-center t-danger text-xs">خطای شبکه در دریافت فیش‌ها</div>';
    }
  }



  $('settingEurRate')?.addEventListener('input', (e) => {
    const val = parseInt(e.target.value, 10);
    if (!isNaN(val) && val > 0) {
      window.currentEurRate = val;
    }
  });

  $('settingUsdtRate')?.addEventListener('input', (e) => {
    const val = parseInt(e.target.value, 10);
    if (!isNaN(val) && val > 0) {
      window.currentUsdRate = val;
    }
  });

  $('refreshTopupsBtn')?.addEventListener('click', () => {
    fetchAdminTopups();
    if (window.hapticFeedback) window.hapticFeedback('impact');
  });

  $('viewPendingBtn')?.addEventListener('click', () => {
    if (typeof window.switchFinanceSubtab === 'function') {
      window.switchFinanceSubtab('topups');
    }
    const ticketsNav = document.querySelector('.admin-nav-btn[data-admin-tab="tab-admin-tickets"]');
    ticketsNav?.click();
    if (window.hapticFeedback) window.hapticFeedback('impact');
  });

  // Global modal triggers for inline onclick backwards-compatibility
  const TXID_NETWORK_OPTIONS = [
    { id: 'auto', label: 'تشخیص خودکار (Auto)', desc: 'تشخیص شبکه از روی الگوی آدرس یا TxID', icon: '/static/img/icons/globe.svg?v=fl2' },
    { id: 'TON', label: 'تون (TON)', desc: 'شبکه Toncoin / TON Center', icon: '/static/img/icons/ton.svg?v=fl2' },
    { id: 'TRX', label: 'ترون (TRX)', desc: 'شبکه TRON / TRC20', icon: '/static/img/icons/tron.svg?v=fl2' },
    { id: 'POL', label: 'پالیگان (POL / Polygon)', desc: 'شبکه Polygon PoS / ERC20', icon: '/static/img/icons/polygon.svg?v=fl2' },
    { id: 'BNB', label: 'بایننس کوین (BNB / BSC)', desc: 'شبکه BNB Smart Chain (BEP20)', icon: '/static/img/icons/bnb.svg?v=fl2' },
    { id: 'DOGE', label: 'دوج‌کوین (DOGE)', desc: 'شبکه Dogecoin Mainnet', icon: '/static/img/icons/doge.svg?v=fl2' },
    { id: 'SOL', label: 'سولانا (SOL / Solana)', desc: 'شبکه Solana Mainnet', icon: '/static/img/icons/sol.svg?v=fl2' },
    { id: 'XRP', label: 'ریپل (XRP / XRPL)', desc: 'شبکه XRP Ledger Mainnet', icon: '/static/img/icons/xrp.svg?v=fl2' },
    { id: 'XLM', label: 'استلار (XLM / Stellar)', desc: 'شبکه Stellar Lumens Mainnet', icon: '/static/img/icons/xlm.svg?v=fl2' },
  ];

  Object.assign(window.adminActions, {
    async openTxidNetworkModal() {
      if (typeof window.ensureHtmlPartial === 'function') {
        await window.ensureHtmlPartial('admin', 'plans_finance_modals');
      }
      const modal = $('txidNetworkPickerModal');
      const list = $('txidNetworkPickerList');
      if (!modal || !list) return;
      const curVal = $('txidVerifyNetwork')?.value || 'auto';
      list.innerHTML = TXID_NETWORK_OPTIONS.map(opt => {
        const isSel = opt.id === curVal;
        return `
          <button type="button" data-act="adminActions.selectTxidNetwork" data-arg="${escapeHtml(opt.id)}" class="w-full p-3 rounded-2xl border transition cursor-pointer flex items-center justify-between gap-2.5 text-right ${isSel ? 'bg-blue-600/15 border-blue-500 shadow-sm' : 'card-inset border-card-border hover:border-cyan-500/40'}">
            <div class="flex items-center gap-2.5 min-w-0">
              <div class="w-8 h-8 rounded-xl card-inset border border-card-border flex items-center justify-center shrink-0">
                <img src="${escapeHtml(opt.icon)}" class="ui-icon-img w-4 h-4 shrink-0" width="16" height="16" alt="" />
              </div>
              <div class="min-w-0">
                <b class="text-xs ${isSel ? 't-accent' : 't-main'} block truncate">${escapeHtml(opt.label)}</b>
                <span class="text-[10px] t-muted block truncate mt-0.5">${escapeHtml(opt.desc)}</span>
              </div>
            </div>
            ${isSel ? '<span class="w-5 h-5 rounded-full bg-cyan-500/20 t-accent border border-cyan-500/40 flex items-center justify-center shrink-0"><img src="/static/img/icons/check.svg?v=fl2" class="ui-icon-img w-3 h-3" width="12" height="12" alt="✓" /></span>' : ''}
          </button>`;
      }).join('');
      modal.classList.remove('hidden');
      window.hapticFeedback?.('selection');
    },
    closeTxidNetworkModal() {
      $('txidNetworkPickerModal')?.classList.add('hidden');
    },
    selectTxidNetwork(netId) {
      const chosen = TXID_NETWORK_OPTIONS.find(o => o.id === netId) || TXID_NETWORK_OPTIONS[0];
      const inp = $('txidVerifyNetwork');
      const lbl = $('txidVerifyNetworkLabel');
      const icon = $('txidVerifyNetworkIcon');
      if (inp) inp.value = chosen.id;
      if (lbl) lbl.textContent = chosen.label;
      if (icon) icon.src = chosen.icon;
      this.closeTxidNetworkModal();
      window.hapticFeedback?.('selection');
    },

    async pasteTxidVerifyInput() {
      const inp = $('txidVerifyInput');
      if (!inp) return;
      try {
        const text = await navigator.clipboard.readText();
        if (text) {
          inp.value = text.trim();
          window.hapticFeedback?.('selection');
        }
      } catch (_) {
        inp.focus();
      }
    },

    async verifyCryptoTx() {
      const inp = $('txidVerifyInput');
      const netSel = $('txidVerifyNetwork');
      const btn = $('txidVerifyBtn');
      const outBox = $('txidVerifyResultBox');
      const txId = (inp?.value || '').trim();
      const network = netSel?.value || 'auto';

      if (!txId) {
        if (window.showToast) window.showToast('⚠️ لطفاً شناسه تراکنش (TxID / Hash) را وارد کنید.');
        inp?.focus();
        return;
      }

      const origHtml = btn ? btn.innerHTML : '';
      if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<span class="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin shrink-0"></span><span>در حال استعلام از بلاک‌چین...</span>';
      }

      try {
        const res = await window.api.verifyAdminCryptoTx(txId, network);
        if (!outBox) return;
        outBox.classList.remove('hidden');

        if (!res || !res.ok) {
          outBox.innerHTML = `<div class="card p-3.5 rounded-2xl border border-rose-500/40 s-danger-soft text-xs t-danger font-bold">${escapeHtml(res?.error || 'خطا در استعلام تراکنش')}</div>`;
          return;
        }

        const isConfirmed = Boolean(res.found && res.confirmed);
        const isPending = Boolean(res.found && res.status === 'pending');
        const statusCls = isConfirmed
          ? 'border-emerald-500/40 s-success-soft t-success'
          : (isPending ? 'border-amber-500/40 s-warn-soft t-warn' : 'border-rose-500/40 s-danger-soft t-danger');
        const _txIc = (name, cls = 'w-3.5 h-3.5 shrink-0') => (typeof window.uiIcon === 'function' ? window.uiIcon(name, cls) : '');
        const statusIconHtml = isConfirmed ? _txIc('check') : (isPending ? _txIc('clock') : _txIc('close'));

        const walletMatchHtml = res.matched_store_wallet === true
          ? `<span class="badge badge-success inline-flex items-center gap-1">${_txIc('check', 'w-3 h-3 shrink-0')}<span>دقیقاً به کیف پول فروشگاه واریز شده</span></span>`
          : (res.matched_store_wallet === false
            ? `<span class="badge badge-danger inline-flex items-center gap-1">${_txIc('close', 'w-3 h-3 shrink-0')}<span>هشدار: مقصد ولت دیگری است!</span></span>`
            : `<span class="badge badge-warn inline-flex items-center gap-1">${_txIc('warning', 'w-3 h-3 shrink-0')}<span>ولت مقصد در تنظیمات فروشگاه ثبت نشده</span></span>`);

        const replayHtml = res.already_used && res.used_invoice
          ? `<div class="p-2.5 rounded-xl border border-amber-500/40 s-warn-soft text-[11px] t-warn space-y-1">
               <b class="inline-flex items-center gap-1">${_txIc('warning')}<span>این TxID قبلاً در سیستم استفاده شده است!</span></b>
               <div>فاکتور #${escapeHtml(res.used_invoice.invoice_id)} — کاربر: <b>${escapeHtml(res.used_invoice.full_name || res.used_invoice.username || res.used_invoice.telegram_id)}</b> (<span dir="ltr" class="num-bidi">${escapeHtml(res.used_invoice.telegram_id)}</span>) — ${formatNumber(res.used_invoice.amount_toman)} تومان</div>
             </div>`
          : `<div class="p-2 rounded-xl border border-emerald-500/30 s-success-soft text-[11px] t-success font-bold flex items-center gap-1.5">${_txIc('check')}<span>این TxID تاکنون در هیچ فاکتوری ثبت یا استفاده نشده است.</span></div>`;

        const tsDisplay = res.timestamp_iso ? new Date(res.timestamp_iso).toLocaleString('fa-IR') : '—';
        const tomanLine = res.approx_toman ? `<span class="text-[11px] t-muted">(${formatNumber(res.approx_toman)} تومان)</span>` : '';

        outBox.innerHTML = `
          <div class="card p-4 rounded-2xl border border-card-border space-y-3 text-xs shadow">
            <div class="p-2.5 rounded-xl border ${statusCls} flex items-center justify-between gap-2 flex-wrap">
              <span class="font-extrabold inline-flex items-center gap-1.5">${statusIconHtml}<span>${escapeHtml(res.status_label || '')}</span></span>
              <span class="px-2 py-0.5 rounded-lg card-inset border border-card-border font-sans font-bold text-[11px]" dir="ltr">${escapeHtml(res.network)}</span>
            </div>

            ${res.found ? `
              <div class="card-inset rounded-xl p-3 space-y-2 border border-card-border">
                <div class="flex items-center justify-between gap-2">
                  <span class="t-muted">مبلغ واریزی:</span>
                  <div class="flex items-center gap-1.5 font-sans">
                    ${tomanLine}
                    <b class="t-main font-extrabold num-bidi" dir="ltr">${escapeHtml(res.amount_formatted)}</b>
                  </div>
                </div>
                <div class="flex items-center justify-between gap-2 flex-wrap">
                  <span class="t-muted">تطابق با کیف پول شما:</span>
                  ${walletMatchHtml}
                </div>
                <div class="space-y-1 pt-1 border-t border-card-border">
                  <span class="t-muted text-[11px] block">کیف پول مقصد (دریافت‌کننده):</span>
                  <div class="flex items-center justify-between gap-2 card-inset p-2 rounded-lg" dir="ltr">
                    <span class="t-main font-sans text-[11px] break-all">${escapeHtml(res.to_address || '—')}</span>
                    ${res.to_address ? `<button type="button" data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify([res.to_address, 'آدرس مقصد']))}" class="hit-area-expand w-7 h-7 rounded-lg card border border-card-border hover:border-cyan-500/50 t-muted hover:t-accent flex items-center justify-center shrink-0 transition active:scale-95" title="کپی آدرس مقصد" aria-label="کپی آدرس مقصد"><img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" alt="" /></button>` : ''}
                  </div>
                </div>
                ${res.from_address ? `
                  <div class="space-y-1">
                    <span class="t-muted text-[11px] block">کیف پول مبدأ (فرستنده):</span>
                    <div class="flex items-center justify-between gap-2 card-inset p-2 rounded-lg" dir="ltr">
                      <span class="t-muted font-sans text-[11px] break-all">${escapeHtml(res.from_address)}</span>
                      <button type="button" data-act="adminActions.quickCopy" data-args="${escapeHtml(JSON.stringify([res.from_address, 'آدرس مبدأ']))}" class="hit-area-expand w-7 h-7 rounded-lg card border border-card-border hover:border-cyan-500/50 t-muted hover:t-accent flex items-center justify-center shrink-0 transition active:scale-95" title="کپی آدرس مبدأ" aria-label="کپی آدرس مبدأ"><img src="/static/img/icons/copy.svg?v=fl2" class="ui-icon-img w-3.5 h-3.5" alt="" /></button>
                    </div>
                  </div>
                ` : ''}
                ${res.comment ? `
                  <div class="flex items-center justify-between gap-2">
                    <span class="t-muted">کامنت / Memo:</span>
                    <span class="font-sans t-warn font-bold num-bidi" dir="ltr">${escapeHtml(res.comment)}</span>
                  </div>
                ` : ''}
                <div class="flex items-center justify-between gap-2">
                  <span class="t-muted">زمان تراکنش:</span>
                  <span class="t-main font-sans">${escapeHtml(tsDisplay)}</span>
                </div>
              </div>
            ` : ''}

            ${replayHtml}

            ${res.explorer_url ? `
              <a href="${escapeHtml(res.explorer_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary w-full py-2 rounded-xl text-xs font-bold flex items-center justify-center gap-1.5">
                ${_txIc('link')}<span>مشاهده در کاوشگر بلاک‌چین (Explorer)</span>
              </a>
            ` : ''}
          </div>
        `;
      } catch (err) {
        if (outBox) {
          outBox.classList.remove('hidden');
          outBox.innerHTML = '<div class="p-3 rounded-xl border border-rose-500/40 s-danger-soft text-xs t-danger font-bold">❌ خطا در ارتباط با سرور.</div>';
        }
      } finally {
        if (btn && origHtml) {
          btn.disabled = false;
          btn.innerHTML = origHtml;
        }
      }
    },
  });

  // Global exports
  window.fetchAdminTopups = fetchAdminTopups;
})(window);
