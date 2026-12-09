from pathlib import Path


def test_invoice_service_logo_multiple_candidate_paths():
    """Invoice service should search multiple candidate paths to find local store logo."""
    content = Path("bot/services/invoice_service.py").read_text(encoding="utf-8")
    assert "candidate_paths = [" in content
    assert "base_dir / clean_path" in content


def test_invoice_logo_and_icon_wiring():
    """Invoice in TMA should always display the clean default icon 🧾 and RTL left-positioned plan icon."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )

    # In app.html, invItemTitle is followed by invItemIcon in RTL flex row (so icon is visually on the left)
    assert '<b id="invItemTitle" class="t-main text-xs">بسته اشتراک</b>' in app_html
    assert '<span id="invItemIcon" class="text-xs shrink-0">📦</span>' in app_html

    # Invoice header displays defaultIcon 🧾
    assert '<span id="invItemIcon" class="text-xs shrink-0">📦</span>' in app_html
    assert '<span id="invSellerDefaultIcon" class="text-2xl">🧾</span>' in app_html
    assert "$('invSellerDefaultIcon')" in app_js


def test_card_number_light_theme_visibility():
    """Card numbers must not have hardcoded white text overriding light theme."""
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")

    # wallet.js renderBluCardNumber checks isGraphic
    assert "const isGraphic = el.id === 'graphicCardNumberDisplay'" in wallet_js
    # regular DOM elements get pure spans without hardcoded white
    assert 'el.innerHTML = `<span class="tracking-wide font-black">${clean.slice(0, 4)}</span>' in wallet_js

    # components.css styles light mode card number with bold dark color
    assert "html.theme-light #topupCardNumber" in comp_css
    assert "html.theme-light #cardAutoCardNumber" in comp_css


def test_gift_modal_bidi_and_palette():
    """Gift modal must have clean BiDi placeholder with LRM and no broken hover:text-white."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )

    # Placeholder uses LRM to keep 'یا' strictly between username and number
    assert 'placeholder="@username &lrm;یا&lrm; 123456789"' in app_html

    # Inactive buttons do not have hover:text-white
    assert "t-muted hover:t-main" in app_html
    assert "t-muted hover:t-main" in app_js


def test_loyalty_modal_typography_and_dots_removed():
    """Loyalty discount numbers should use Vazirmatn and have no trailing dots."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )

    # In app.html, tier percentages use font-sans num-bidi
    assert 'id="loyaltyTierCard_silver_pct" class="text-emerald-500 font-bold font-sans num-bidi"' in app_html
    assert 'id="loyaltyTierCard_gold_pct" class="text-emerald-500 font-bold font-sans num-bidi"' in app_html

    # In app.js, current discount and all_tiers use font-sans
    assert '<span class="font-sans font-bold num-bidi"' in app_js

    # Trailing dots are removed from tier descriptions
    assert '<b class="text-emerald-500 font-bold">تخفیف</b>.' not in app_html
    assert 'سطح پیش‌فرض هنگام عضویت (بدون تخفیف)' in app_html


def test_kill_sessions_modals():
    """Both kill all sessions and kill single device must have dedicated modals."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")

    # Modals in HTML
    assert 'id="killAllSessionsModal"' in app_html
    assert 'id="killSingleDeviceModal"' in app_html
    assert 'id="confirmKillSingleDeviceBtn"' in app_html

    # Modals in JS list and handlers
    assert "'killAllSessionsModal'" in app_js
    assert "'killSingleDeviceModal'" in app_js
    assert "function openKillSingleDeviceModal" in app_js
    assert "function confirmKillSingleDevice" in app_js

    # .btn-danger component defined in components.css
    assert ".btn-danger {" in comp_css
    assert "html.theme-light .btn-danger" in comp_css


def test_bestseller_badge_and_button_gradient():
    """Bestseller button must have matching warm amber-orange gradient and detect Persian badge."""
    app_css = Path("bot/web/static/css/app.css").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")

    # app.css has high-contrast warm amber-orange gradient (>= 5.0:1 with white text)
    assert ".btn-plan-bestseller {" in app_css
    assert "linear-gradient(135deg, #b45309 0%, #c2410c 100%)" in app_css

    # shop.js handles bestseller with Persian word
    assert "planBadgeKey.includes('پرفروش')" in shop_js


def test_custom_plan_price_breakdown_label():
    """Custom plan breakdown must display percent with % on right and minus amount in value."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")

    assert 'id="customPlanDiscountPct"' in app_html
    assert 'تخفیف باشگاه مشتریان (<span dir="ltr" class="inline-block num-bidi font-bold"><span id="customPlanDiscountPct">0</span>%</span>):' in app_html
    assert 'تخفیف حجم انتخابی (<span dir="ltr" class="inline-block num-bidi font-bold"><span id="customPlanVolumeTierPct">0</span>%</span>):' in app_html

    # High contrast in light mode
    assert "html.theme-light #customPlanVolumeDiscountRow" in comp_css
    assert "html.theme-light #customPlanDiscountRow" in comp_css

    # In shop.js, loyalty percentage is set to label element and not suffixed onto value
    assert "const discPctEl = document.getElementById('customPlanDiscountPct');" in shop_js
    assert "if (discPctEl) discPctEl.innerText = loyaltyPct;" in shop_js


def test_delete_plan_modal_icon_placement():
    """In admin plan delete confirmation modal, the icon is placed to the left of the name."""
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    admin_plans = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")

    assert '<span id="deletePlanModalName" class="text-sm font-bold t-main truncate">نام تعرفه</span>' in admin_html
    assert '<span id="deletePlanModalIcon" class="text-base shrink-0">📦</span>' in admin_html
    assert "$('deletePlanModalIcon')" in admin_plans


def test_guidance_text_not_italic():
    """Guidance text for squad switch must not be italic."""
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    shop_renew = Path("bot/handlers/shop_renew.py").read_text(encoding="utf-8")

    assert "<i>راهنما: چنانچه قصد تغییر دسته سرور" not in shop_js
    assert "<i>راهنما: چنانچه قصد تغییر دسته سرور" not in shop_renew


def test_tronlink_deeplink_sun_amount_and_parameters():
    """TronLink DeepLink must specify valid parameters, Mainnet chainId (0x2b6653dc), and safe wallet launcher."""
    user_topup = "\n".join(
        Path(f"bot/web/{n}.py").read_text(encoding="utf-8")
        for n in ("user_topup", "user_topup_card", "user_topup_crypto", "user_topup_chain")
    )
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")

    # In user_topup_chain.py (TRON Mainnet = 728126428 = 0x2b6653dc)
    assert '"chainId": "0x2b6653dc"' in user_topup
    assert '"dappName": "Remnabot Cloud"' in user_topup
    assert '"actionId": action_id' in user_topup
    assert "safe_tron_uri" in user_topup

    # In wallet.js (desktop tronWeb direct signing + universal external redirect fallback)
    assert "window.tronWeb?.trx?.sendTransaction" in wallet_js
    assert "_openWalletUniversalUrl(redirectUrl)" in wallet_js


def test_gift_modal_clarity_and_nowrap():
    """Gift modal options must have high-contrast active gradient and nowrap labels."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )

    assert 'id="giftDeliveryBtn-direct"' in app_html
    assert "whitespace-nowrap" in app_html
    assert "bg-pink-600 text-white font-bold" in app_js
    assert "card-inset border border-card-border t-muted" in app_js


def test_invoice_caching_and_instant_load():
    """Invoices must be cached in memory (client) and FastCache (server) for instant render."""
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )
    user_shop = "\n".join(
        Path(f"bot/web/{n}.py").read_text(encoding="utf-8")
        for n in ("user_shop", "user_shop_gifts", "user_shop_custom", "user_shop_invoice")
    )

    assert "const invoiceClientCache = new Map();" in app_js
    assert "renderInvoiceModalFields(invoiceClientCache.get(orderId), orderId);" in app_js
    assert 'f"inv:ord:{telegram_id}:{order_id}"' in user_shop and "cache_key =" in user_shop
    assert "target_key = cache_key" in user_shop
    assert "await cache.set(target_key, inv_data, ttl_seconds=600)" in user_shop


def test_history_page_size_setting():
    """History page size must be customizable in settings (default 15) and reflected in UI."""
    from bot.services.app_settings import StoreSettings
    assert StoreSettings.__dataclass_fields__["history_page_size"].default == 15

    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    admin_settings_api = Path("bot/web/admin_settings_api.py").read_text(encoding="utf-8")
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    user_topup = "\n".join(
        Path(f"bot/web/{n}.py").read_text(encoding="utf-8")
        for n in ("user_topup", "user_topup_card", "user_topup_crypto", "user_topup_chain")
    )

    assert 'id="settingHistoryPageSize"' in admin_html
    assert "$('settingHistoryPageSize')" in admin_settings_js
    assert '"history_page_size":' in admin_settings_api
    assert '"history_page_size"' in admin_settings_api
    assert '"history_page_size": hist_page_val' in user_topup
    assert "function getTxPerPage()" in wallet_js
    assert "window.storeSettings?.history_page_size" in wallet_js


def test_client_autoconnect_app_names_and_compact_grid():
    """Client import buttons must use icon-only borderless grid filling the card."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )

    assert "grid grid-cols-6 gap-1.5 sm:gap-2 text-center" in app_html
    assert 'id="appImportStreisand"' in app_html
    assert 'w-11 h-11 sm:w-13 sm:h-13 rounded-2xl object-cover' in app_html



def test_admin_marketing_badges_and_plan_limit_label():
    """Marketing badges must be streamlined and plan limit must have stylish optional tag."""
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    admin_plans = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")

    # Marketing badges
    assert "': 'انتخاب کنید'" in admin_plans
    assert "'gaming': '🎮 ویژه گیمینگ'" in admin_plans
    assert "پینگ پایین" not in admin_plans
    assert "'antifilter':" not in admin_plans
    assert "'speed':" not in admin_plans

    # Plan limit label & optional badge
    assert "سقف تعداد فروش (خالی = نامحدود):" in admin_html
    assert ">اختیاری</span>" in admin_html

    # Badge modal list padding
    assert "scroll-right text-xs pl-1.5 pr-2 py-1" in admin_html


def test_top_consumers_period_sync():
    """Top consumers period must start on daily to match active UI button."""
    admin_charts = Path("bot/web/static/js/admin_charts.js").read_text(encoding="utf-8")

    assert "let currentTopConsumersPeriod = 'daily';" in admin_charts
    assert "renderAdminTopConsumersChart(c.top_consumers, 'daily')" in admin_charts



def test_user_profile_modal_high_contrast_in_dark_theme():
    """User profile modal Telegram ID must use t-main to stay high-contrast in dark mode."""
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    assert 'id="userProfModalId" class="font-sans t-main font-black text-xs select-all"' in admin_html
    assert 'text-slate-800 dark:text-slate-100' not in admin_html


def test_check_host_and_network_tools_removed_from_admin_ui():
    """Network Tools subtab and Check-Host picker modals were removed while backend HTTPS support remains."""
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    admin_nodes_js = Path("bot/web/static/js/admin_nodes.js").read_text(encoding="utf-8")
    admin_panel_js = Path("bot/web/static/js/admin_panel.js").read_text(encoding="utf-8")
    admin_infra = "\n".join(
        Path(f"bot/web/{n}.py").read_text(encoding="utf-8")
        for n in ("admin_infra_api", "admin_infra_ssl_releases", "admin_infra_tools")
    )

    assert 'id="subtabBtnNodesTools"' not in admin_html
    assert 'id="subtabContentNodesTools"' not in admin_html
    assert 'id="checkHostTypeModal"' not in admin_html
    assert 'id="checkHostNodesModal"' not in admin_html
    assert "window.openCheckHostTypeModal" not in admin_nodes_js
    assert 'data-action="host-diag"' not in admin_panel_js

    # admin_infra_tools still handles HTTPS and port properly for server node quick diagnostics
    assert 'is_https = original_host.startswith("https://")' in admin_infra
    assert 'query_host = f"https://{clean_host}"' in admin_infra


def test_ui_polish_round4():
    """Verify invoice icon placement, gift borders, card minimal mode, and admin layout."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")

    # 1. Invoice item title precedes item icon in RTL flex row (icon is on visual left)
    assert '<b id="invItemTitle" class="t-main text-xs">بسته اشتراک</b>' in app_html
    assert '<span id="invItemIcon" class="text-xs shrink-0">📦</span>' in app_html

    # 2. Gift modal active buttons have high-visibility border, components has .border-card-border
    assert ".border-card-border" in comp_css
    assert "border-color: var(--card-border);" in comp_css
    assert "border border-pink-500/40" in app_js
    assert 'id="giftTypeBtn-balance"' in app_html
    assert 'id="giftDeliveryBtn-direct"' in app_html

    # 3. History page size description text removed
    assert "تعداد فاکتورها و تراکنش‌های نمایش‌داده‌شده در هر صفحه کیف پول" not in admin_html
    assert 'id="settingHistoryPageSize"' in admin_html

    # 3.1 English +98 in Iran phone limit note and Internal Squad removed from label
    assert ('محدودیت احراز فقط برای شماره ایران (<span class="num-bidi font-sans" dir="ltr">+98</span>)' in admin_html or 'محدودیت احراز فقط برای شماره ایران (<span class="num-bidi font-mono" dir="ltr">+98</span>)' in admin_html)
    assert 'اسکواد متصل:</label>' in admin_html
    assert 'اسکواد متصل (Internal Squad):' not in admin_html

    # 4. Bank card minimal mode hides bank title and logo
    assert "const isMinimal = String(bankTmpl || '').toLowerCase() === 'minimal';" in wallet_js
    assert "titleEl.innerText = isMinimal ? '' : 'SamanBank';" in wallet_js
    assert "iconEl.style.display = isMinimal ? 'none' : '';" in wallet_js
    assert "backTextEl.innerText = isMinimal ? '' : 'Blu, But Lovely';" in wallet_js

    # 5. Plan modal removes squad auto-split description & uses modern switch toggle
    assert "تخصیص سرورهای این بسته به کاربر و تفکیک خودکار قیمت حجم/زمان" not in admin_html
    assert 'class="sr-only switch-checkbox" id="planModalActive" checked' in admin_html

    # 6. Network Tools ASN lookup UI removed cleanly from admin panel
    assert 'id="asnResultsBox"' not in admin_html
    assert 'data-act="copyAllAsnPrefixes"' not in admin_html


def test_vazirmatn_typography_guard():
    """Verify improper font-mono classes are replaced by Vazirmatn font-sans and num-bidi."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )

    # 1. Header username and inputs use font-sans
    assert 'id="headerUsername" class="font-bold t-accent text-xs max-w-[100px] truncate font-sans"' in app_html
    assert 'id="giftReceiverInput" placeholder="@username &lrm;یا&lrm; 123456789" class="input-base w-full p-2.5 rounded-xl text-xs outline-none text-left font-sans"' in app_html
    assert 'id="giftBalanceAmount" min="10000" step="5000" placeholder="مثال: 50,000" class="input-base w-full p-2.5 rounded-xl text-xs outline-none num-bidi font-sans"' in app_html
    assert 'id="topupAmountInput" placeholder="مبلغ دلخواه را وارد کنید (تومان)" class="input-base w-full px-3 py-2 rounded-xl outline-none text-xs mt-1 num-bidi font-sans"' in app_html

    # 2. Loyalty and countdown elements use font-sans / num-bidi
    assert 'id="loyaltyModalTotalSpent" class="text-xs t-main font-sans num-bidi"' in app_html
    assert 'id="countdownDays" class="text-xl font-black font-sans num-bidi t-warn block leading-tight"' in app_html
    assert 'id="bdayCountdownDays" class="text-xl font-black font-sans num-bidi t-pink block leading-tight"' in app_html

    # 3. Admin user page info uses font-sans num-bidi and semantic t-muted
    assert 'id="adminUsersPageInfo" class="font-sans num-bidi text-[11px] t-muted"' in admin_html


def test_topup_empty_default_and_manual_graphic_card():
    """Verify topup modal opens with empty input and manual card includes 3D graphic view."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")

    # In app.html and wallet.js, chargeWalletBtn opens topup modal cleanly via declarative action without hardcoded amount
    assert 'id="chargeWalletBtn" data-act="openTopupModal"' in app_html
    assert "async function openTopupModal(defaultAmt, forceCrypto = false) {" in wallet_js

    # In app.html, manual card mode has manualCardGraphicBox
    assert 'id="manualCardGraphicBox" class="card-graphic-box blu-card-perspective-box hidden my-2 select-none"' in app_html
    assert 'id="manualGraphicCardNumberDisplay"' in app_html
    assert 'id="manualGraphicCardHolderDisplay"' in app_html

    # In wallet.js, manual graphic elements are synced
    assert "const manualGraphicNum = document.getElementById('manualGraphicCardNumberDisplay');" in wallet_js
    assert "const manualGraphicHolder = document.getElementById('manualGraphicCardHolderDisplay');" in wallet_js


def test_revoke_sub_account_selection_and_modal():
    """Revoke sub should accept account_id and display target account name in confirmation modal."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "app_account_tools", "gift_invoice", "reports_hub", "profile_modals")
    )
    api_js = Path("bot/web/static/js/api.js").read_text(encoding="utf-8")
    user_shop_py = "\n".join(
        Path(f"bot/web/{n}.py").read_text(encoding="utf-8")
        for n in ("user_shop", "user_shop_gifts", "user_shop_custom", "user_shop_invoice")
    )

    # Target account label in modal
    assert 'id="revokeTargetAccountName"' in app_html
    assert "openRevokeModalTool" in app_js
    assert "اکانت هدف: ${accObj.username || accObj.id}" in app_js

    # api.js passes account_id
    assert "async revokeSub(accountId = null)" in api_js
    assert "window.api.revokeSub(window.currentAccountId)" in app_js

    # user_shop.py matches account_id
    assert 'account_id = data.get("account_id")' in user_shop_py
    assert "_select_panel_account(panel_users, account_id)" in user_shop_py
    assert 'str(acc.get("id") or "") == wanted or str(acc.get("uuid") or "") == wanted' in user_shop_py


def test_client_importers_icon_only_grid():
    """Verify 1-click importers display clean icon-only grid without redundant text labels."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )

    # Importers are icon-only with larger images filling the button
    assert '<!-- 1-Click App Importers (Icon-Only Borderless Grid) -->' in app_html
    assert '<img src="/static/img/apps/incy.webp" alt="Incy" class="w-11 h-11 sm:w-13 sm:h-13 rounded-2xl object-cover' in app_html
    assert '<img src="/static/img/apps/happ.webp" alt="Happ" class="w-11 h-11 sm:w-13 sm:h-13 rounded-2xl object-cover' in app_html
    assert '<span class="text-[9.5px] sm:text-[11px] font-medium t-muted truncate block max-w-full tracking-tighter sm:tracking-normal">Incy</span>' not in app_html


def test_orders_service_id_nullable_migration():
    """Verify orders.service_id is nullable in ORM/Alembic schema and dangerous runtime DDL is banned."""
    from bot.db.models import Order

    base_py = Path("bot/db/base.py").read_text(encoding="utf-8")
    user_shop_py = "\n".join(
        Path(f"bot/web/{n}.py").read_text(encoding="utf-8")
        for n in ("user_shop", "user_shop_gifts", "user_shop_custom", "user_shop_invoice")
    )
    baseline_py = Path("alembic/versions/0001_baseline_baseline_schema.py").read_text(encoding="utf-8")

    assert Order.__table__.columns["service_id"].nullable is True
    assert "sa.Column('service_id', sa.Integer(), nullable=True)" in baseline_py
    assert "ALTER TABLE" not in base_py
    assert "ALTER TABLE" not in user_shop_py


def test_coupon_card_ltr_code_copy_status_order():
    """Coupon cards should lay out code -> copy icon -> status badge left-to-right."""
    admin_plans = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")

    ltr_idx = admin_plans.find('<div class="flex items-center gap-2" dir="ltr">')
    copy_idx = admin_plans.find('class="btn-quick-copy-coupon', ltr_idx)
    badge_idx = admin_plans.find('${statusBadge}', copy_idx)
    assert ltr_idx != -1 and copy_idx != -1 and badge_idx != -1
    assert ltr_idx < copy_idx < badge_idx


def test_birthday_edit_hidden_after_registration():
    """Once birthday is registered, edit UI must not be shown in app frontend."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )

    assert "✏️ ویرایش تاریخ تولد" not in app_html
    assert "ویرایش تاریخ" not in app_js
    assert "ویرایش ✏️" not in app_js
    assert "if (hasBirthDate) {\n        bdayBtn.classList.add('hidden');" in app_js
    assert "if (existingDate && String(existingDate).trim()) {" in app_js


def test_campaign_delete_confirmation_modal():
    """Campaign deletion must use a dedicated custom modal rather than window.confirm."""
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    admin_settings = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    admin_js = Path("bot/web/static/js/admin.js").read_text(encoding="utf-8")

    for html_id in [
        'id="deleteCampaignModal"',
        'id="deleteCampaignModalName"',
        'id="deleteCampaignModalCode"',
        'id="confirmDeleteCampaignBtn"',
    ]:
        assert html_id in admin_html

    assert "openDeleteCampaignModal(" in admin_settings
    assert "closeDeleteCampaignModal(" in admin_settings
    assert "executeDeleteCampaign(" in admin_settings
    assert "confirm(`آیا از حذف کمپین" not in admin_settings
    assert "window.openDeleteCampaignModal" in admin_js


def test_no_monospace_font_anywhere_in_web():
    """Ensure monospace font family is completely replaced by Vazirmatn across web assets."""
    paths = [
        Path("bot/web/static/css/base.css"),
        Path("bot/web/static/css/components.css"),
        Path("bot/web/static/css/tailwind.min.css"),
        Path("bot/web/static/js/charts.js"),
        Path("bot/web/static/js/story.js"),
        Path("bot/web/static/js/app.js"),
        Path("bot/web/static/js/gift_invoice.js"),
        Path("bot/web/static/js/reports_hub.js"),
        Path("bot/web/static/js/profile_modals.js"),
        Path("bot/web/templates/app.html"),
        *sorted(Path("bot/web/templates/partials").rglob("*.html")),
        *sorted(Path("bot/web").glob("user_topup*.py")),
    ]
    for path in paths:
        content = path.read_text(encoding="utf-8")
        assert "monospace" not in content, f"Found residual monospace font in {path}"

    base_css = Path("bot/web/static/css/base.css").read_text(encoding="utf-8")
    assert ".font-mono, code, pre, kbd, samp" in base_css
    assert "Vazirmatn" in base_css
    tailwind_cfg = Path("tailwind.config.js").read_text(encoding="utf-8")
    assert "mono: ['Vazirmatn'" in tailwind_cfg


def test_latest_ui_and_font_polish_batch():
    """Verify receipt button guard, LTR plans, uniform borders, coupon layout, no italics, and no font-mono class in HTML/JS."""
    import re

    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    admin_plans = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    utils_js = Path("bot/web/static/js/utils.js").read_text(encoding="utf-8")
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    card_auto = Path("bot/services/payment/card_auto_service.py").read_text(encoding="utf-8")

    # 1. Card manual receipt submit button starts disabled and tracks duplicate/auto-paid guards
    assert 'id="submitCardTopupBtn" type="button" disabled' in app_html
    assert 'id="cardReceiptWarningBanner"' in app_html
    assert "window.updateCardTopupSubmitState" in wallet_js
    assert "knownDuplicateHashes" in wallet_js
    assert "recentPaidAutoAmounts" in wallet_js

    # 2. Admin plans LTR titles, restored shop styles/borders, and uniform neutral admin tag badges
    assert '<bdi dir="ltr"' in utils_js
    assert '<b dir="ltr" class="t-main text-sm font-bold truncate leading-tight">' in admin_plans
    assert "TAG_LABELS" in admin_plans
    assert "badge badge-plan-type" in admin_plans
    assert "border-card-border" in admin_plans
    assert "badge-stream" in shop_js
    assert "badge-family" in shop_js
    assert "border: 1px solid var(--card-border);" in comp_css

    # 3. Discount codes tab polish: no copy svg icon, compact buttons without .btn, 'نامحدود' without '(دائمی)'
    assert "نامحدود (دائمی)" not in admin_plans
    copy_btn_start = admin_plans.find('class="btn-quick-copy-coupon')
    copy_btn_end = admin_plans.find('</button>', copy_btn_start)
    assert copy_btn_start != -1 and "<svg" not in admin_plans[copy_btn_start:copy_btn_end]
    assert 'class="btn-coupon-usages btn-secondary flex-1 py-2 px-2' in admin_plans

    # 4. Zero italics anywhere in web assets or card_auto notifications, and zero font-mono classes in templates/non-minified JS
    assert "<i>" not in card_auto
    assert "<i>" not in app_html
    assert "<i>" not in admin_html
    assert ' class="hidden items-center gap-2 text-[11px] text-slate-400 italic"' not in app_html
    for asset_text in (app_html, admin_html, wallet_js, admin_plans, shop_js):
        assert not re.search(r"\bfont-mono\b", asset_text)


def test_latest_requested_ui_features_and_english_digits():
    """Verify gifts/achievements, no Persian digits anywhere in display strings, 3-mode hourly curve, no custom diamond, LTR invoice buyer, 4 new apps, and magenta BluBank card."""
    import re

    from bot.handlers.guide import APP_DISPLAY_NAMES, PLATFORMS
    from bot.web.admin_infra_api import GITHUB_REPOS
    from bot.web.user_subscription_detail import calc_usage_curves

    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "app_account_tools", "gift_invoice", "reports_hub", "profile_modals")
    )
    charts_js = Path("bot/web/static/js/charts.js").read_text(encoding="utf-8")
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    utils_js = Path("bot/web/static/js/utils.js").read_text(encoding="utf-8")
    admin_settings_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("admin_settings", "admin_tickets", "admin_github_sync")
    )
    fa_py = Path("bot/locales/fa.py").read_text(encoding="utf-8")

    # 1. Gifts & Achievements: no countdown in card, no 'بدون کد فعال', English 0
    assert "بدون کد فعال" not in app_js
    assert '<b id="achieveWonCoupons" class="font-sans t-success text-xs font-bold" dir="rtl">0 کد</b>' in app_html
    ach_fn = app_js[app_js.find("function renderUserAchievements"):app_js.find("window.renderUserAchievements")]
    assert "openBirthdayCountdownModal" not in ach_fn
    assert "شمارش معکوس" not in ach_fn

    # 2. Zero Persian/Eastern-Arabic digits in UI templates, JS outputs, and Persian locale
    digit_re = re.compile(r"[\u0660-\u0669\u06F0-\u06F9]")
    for content in (app_html, admin_html, app_js, charts_js, wallet_js, admin_settings_js, fa_py):
        assert not digit_re.search(content)
    # Only the input-normalization lookup arrays in utils.js may contain Persian digits
    utils_without_norm = "\n".join(
        line for line in utils_js.splitlines()
        if "const fa = ['۰'" not in line and "const ar = ['٠'" not in line
    )
    assert not digit_re.search(utils_without_norm)

    # 3. Peak hours exact hour (no range), Today-Yesterday-Compare order, and rolling 24h curve
    t_pos = app_html.find('id="repPeakModeTodayBtn"')
    y_pos = app_html.find('id="repPeakModeYesterdayBtn"')
    c_pos = app_html.find('id="repPeakModeCompareBtn"')
    assert 0 < t_pos < y_pos < c_pos
    assert "window.switchUserPeakHoursMode" in app_js
    assert "splitTodayIndex" in app_js
    assert "splitTodayIndex" in charts_js
    curves = calc_usage_curves(
        primary={"usedTrafficBytes": 5 * 1024**3},
        devices=[],
        traffic={},
        used_bytes=5 * 1024**3,
        today_used_gb=2.0,
        week_used_gb=8.0,
        panel_user_id="u1",
        source_breakdown=[],
        yesterday_used_gb=3.0,
    )
    hu = curves["hourly_usage"]
    yhu = curves["yesterday_hourly_usage"]
    assert len(hu["hourly_labels_24"]) == 24
    assert len(hu["hourly_data_24"]) == 24
    assert len(yhu["hourly_data_24"]) == 24
    assert hu["peak_hour"] and "-" not in hu["peak_hour"]
    assert yhu["peak_hour"] and "-" not in yhu["peak_hour"]

    # 4. Custom plan in transaction history has no diamond icon
    custom_block_start = wallet_js.find("if (isCustom) {")
    custom_block_end = wallet_js.find("} else {", custom_block_start)
    assert "💎" not in wallet_js[custom_block_start:custom_block_end]

    # 5. Official invoice Buyer label stays RTL while inner values are LTR; status icon is left of label
    buyer_idx = app_html.find('data-i18n="inv_buyer_lbl">خریدار:</span>')
    seller_idx = app_html.find('data-i18n="inv_seller_lbl">ارائه‌دهنده:</span>')
    assert buyer_idx != -1 and seller_idx != -1
    buyer_outer = app_html[buyer_idx - 160:buyer_idx + 20]
    buyer_inner = app_html[buyer_idx:buyer_idx + 120]
    seller_box = app_html[seller_idx - 160:seller_idx + 20]
    assert 'dir="ltr"' not in buyer_outer
    assert 'dir="ltr"' in buyer_inner
    assert 'dir="ltr"' not in seller_box
    assert '<span>پرداخت شده</span> <img src="/static/img/icons/check.svg' in app_html
    assert "<span>${escapeHtml(statusText)}</span> <span>${icon}</span>" in app_js

    # 6. Karing, PattN, PattNG, Zedsecure added across app configs, logos & guide + alternative app + Portable label
    for app_id in ("karing", "pattn", "pattng", "zedsecure"):
        assert app_id in APP_DISPLAY_NAMES
        assert app_id in GITHUB_REPOS
        assert f"id: '{app_id}'" in app_js
        assert f"{app_id}:" in admin_settings_js
        assert Path(f"bot/web/static/img/apps/{app_id}.png").is_file()
        assert Path(f"bot/web/static/img/apps/{app_id}.webp").is_file()
    assert any("Karing" in n for n, _ in PLATFORMS["ios"][1])
    assert any("PattNG" in n for n, _ in PLATFORMS["android"][1])
    assert any("PattN" in n for n, _ in PLATFORMS["windows"][1])
    assert any("Zedsecure" in n for n, _ in PLATFORMS["linux"][1])
    assert "لینک دانلود نسخه Portable:" in admin_html
    assert "پرتابل (Portable" not in admin_html
    for os_k in ("ios", "android", "windows", "macos", "linux"):
        assert f'id="appAlternative_{os_k}"' in admin_html
    assert "isAlternative" in app_js

    # 7. New magenta BluBank card theme color present
    assert "magenta:" in wallet_js
    assert "id: 'magenta'" in admin_settings_js

    # 8. Follow-up UX & copy fixes: toast newline, receipt btn bg, card_auto icon, referral note, OS field, Polygon label, topic size, modal scroll
    admin_js = Path("bot/web/static/js/admin.js").read_text(encoding="utf-8")
    assert "کپی شد:\\n${safeText}" in admin_js
    assert "bg-rose-950/40" not in app_html[app_html.find('id="removeReceiptImageBtn"'):app_html.find('id="removeReceiptImageBtn"') + 250]
    assert "card_auto: '💳'" in wallet_js
    assert "اولین خرید" in app_html
    assert "اولین خرید" in fa_py
    assert "سیستم‌عامل:" in app_js
    assert "Polygon PoS" not in admin_html
    assert "Polygon PoS" not in app_html
    assert 'id="settingTopicTopups"' in admin_html and 'text-[10px]' in admin_html
    assert "space-y-2.5 flex-1 min-h-0 max-h-[60vh] overflow-y-auto" in admin_html


def test_ui_polish_round6_layout_and_rtl_fixes():
    """Verify right scrollbars, App Media RTL badge & modal, tutorial cards, finance bar, and user tutorial header alignment."""
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")

    # 1. Right scrollbars on Host Editor form and Crypto Rates modal
    assert 'data-submit="panelCtrl.saveHost" class="space-y-2.5 text-xs overflow-y-auto custom-scroll scroll-right' in admin_html
    assert 'id="cryptoRatesContent" class="max-h-[62vh] overflow-y-auto custom-scroll scroll-right' in admin_html

    # 2. App Media badge places numbers on the right (RTL) and avoids 'بدون اسکرین‌شات'; modal drops label & Cancel btn
    assert "بدون اسکرین‌شات" not in admin_settings_js
    assert '<span dir="rtl" class="text-[10px] t-muted inline-flex items-center gap-1 app-media-admin-badge"' in admin_settings_js
    assert 'اسکرین‌شات‌های محیط برنامه:' not in admin_html
    assert 'data-act="adminActions.closeAppMediaModal" class="btn btn-secondary' not in admin_html

    # 3. Visual tutorials default collapsed on normalize, collapse per step, and use bordered SVG action buttons
    assert "collapsed: true," in admin_settings_js
    assert "toggleVisualTutorialStep(btn)" in admin_settings_js
    assert "_serializeVisualTutorials()" in admin_settings_js
    assert 'class="btn-icon' not in admin_settings_js[admin_settings_js.find("renderAdminVisualTutorials"):admin_settings_js.find("_readAndUploadAdminWebp")]

    # 4. Finance subtabs never wrap to uneven rows, TxID buttons avoid broken search.svg / emoji
    subtab_css = comp_css[comp_css.find(".admin-subtab-bar {"):comp_css.find(".admin-subtab-btn {")]
    assert "flex-wrap: nowrap;" in subtab_css
    assert "flex-wrap: wrap;" not in subtab_css
    txid_section = admin_html[admin_html.find('id="subtabContentTxidVerifier"'):admin_html.find('id="txidVerifyResultBox"')]
    assert "search.svg" not in txid_section
    assert "📋" not in txid_section

    # 5. User tutorial modal close button shares flex header row instead of top-3.5 absolute misalignment
    tut_modal = app_html[app_html.find('id="tutorialModal"'):app_html.find('id="tutorialOsTabsBar"')]
    assert 'id="closeTutorialModalBtn" type="button" class="modal-close-btn shrink-0"' in tut_modal
    assert "absolute top-3.5 end-3.5" not in tut_modal


def test_ui_polish_round7_scroll_solana_shop_and_docs():
    """Verify Solana pay button class, shop discount toggle beside desc, DNS no-scrollbar, desktop scroll helper, invoice right scrollbar, and README details."""
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    utils_js = Path("bot/web/static/js/utils.js").read_text(encoding="utf-8")
    app_html = "\n".join([
        Path("bot/web/templates/app.html").read_text(encoding="utf-8"),
        *(p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))),
    ])
    commerce_html = Path("bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    readme = Path("README.md").read_text(encoding="utf-8")

    # 1. Solana pay button styling
    assert ".btn-solana {" in comp_css
    assert 'id="openSolanaPayBtn" type="button" class="btn btn-solana w-full px-3 py-2.5' in wallet_js

    # 2. Shop discount toggle sits beside shop-plan-desc, and category tabs stay single-line
    assert '<p class="shop-plan-desc' in shop_js
    assert "${discountToggleBtnHtml}" in shop_js[shop_js.find("const descRowHtml"):shop_js.find("const cardHeaderHtml")]
    assert "overflow-x-auto no-scrollbar" in app_html[app_html.find("shopCategoryBtn-full") - 150:app_html.find("shopCategoryBtn-full")]
    assert "whitespace-nowrap shrink-0" in shop_js[shop_js.find("function switchShopCategory"):shop_js.find("function switchShopCategory") + 450]

    # 3. DNS filter tabs hide scrollbar cleanly
    assert 'class="flex items-center gap-1.5 overflow-x-auto pb-1 no-scrollbar"' in app_js

    # 4. Universal desktop mouse-wheel & drag horizontal scroller + modal backdrop scroll-right CSS
    assert "function initDesktopScrollEnhancers()" in utils_js
    assert "html[dir=\"rtl\"] .modal-backdrop" in comp_css
    assert 'id="invoiceModal"' in commerce_html and "overflow-y-auto custom-scroll scroll-right" in commerce_html[commerce_html.find('id="invoiceModal"'):commerce_html.find('id="invoiceModal"') + 260]

    # 5. Secondary backup channel placeholder shows @BackupChannel first
    assert 'id="settingSecondaryBackupChannel" dir="ltr" placeholder="@BackupChannel / -100..."' in admin_html

    # 6. README Client Applications matrix wrapped in collapsed <details>
    assert "<summary><b>📱 Click to expand Supported Client Applications &amp; OS Matrix" in readme

    # 7. Active tab buttons preserve full-color SVG icon detail (never flattened with brightness(0) invert(1))
    app_css = Path("bot/web/static/css/app.css").read_text(encoding="utf-8")
    assert "#shopCategoryBtn-full.bg-blue-600 img" in app_css
    assert "brightness(0) invert(1)" not in app_css
    subtab_icon_block = comp_css[comp_css.find(".admin-subtab-btn.is-active .ui-icon-img"):comp_css.find("/* Admin Top Consumers")]
    assert "brightness(0) invert(1)" not in subtab_icon_block


def test_invoice_watermark_email_profile_and_daily_nightly_12_ticks():
    """Verify compact crisp invoice watermark, User email row below phone, and 12 X-axis ticks on Daily/Nightly charts."""
    gift_js = Path("bot/web/static/js/gift_invoice.js").read_text(encoding="utf-8")
    charts_js = Path("bot/web/static/js/charts.js").read_text(encoding="utf-8")
    app_html = "\n".join([
        Path("bot/web/templates/app.html").read_text(encoding="utf-8"),
        *(p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))),
    ])
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")

    # 1. Invoice watermark compact size & edge-preserving PNG-only backdrop cleanup
    commerce_html = Path("bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    assert "function _prepareWatermarkCanvas(" in gift_js
    assert "const maxWm = 128;" in gift_js
    assert "dist < 46 || lum < 64" in gift_js
    assert 'id="invWatermarkLogo"' not in commerce_html

    # 2. Daily & Nightly bar charts show all 12 two-hour intervals
    assert "chartKey === 'repDailyChartCanvas' || chartKey === 'repNightlyChartCanvas'" in charts_js
    assert "maxTicksLimit: 12" in charts_js

    # 3. Email field sits directly after phone number in Account Identity and defaults empty
    phone_idx = app_html.find('id="profilePhone"')
    email_idx = app_html.find('id="profileEmail"')
    join_idx = app_html.find('id="profileJoinDate"')
    assert phone_idx != -1 and email_idx != -1 and join_idx != -1
    assert phone_idx < email_idx < join_idx
    assert "function saveUserEmail(" in app_js and "window.api.setEmail" in app_js


def test_user_panel_animations_skeletons_and_render_guards():
    """Verify tab crossfade, count-up, skeleton shimmer, micro-animations, and SWR DOM skip guards."""
    app_css = Path("bot/web/static/css/app.css").read_text(encoding="utf-8")
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    utils_js = Path("bot/web/static/js/utils.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    tools_js = Path("bot/web/static/js/app_account_tools.js").read_text(encoding="utf-8")
    app_html = "\n".join([
        Path("bot/web/templates/app.html").read_text(encoding="utf-8"),
        *(p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))),
    ])
    acct_html = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")

    # 1. Crossfade & micro-animation keyframes + reduced-motion support
    assert "@keyframes tabPaneEnter" in comp_css
    assert "@keyframes valuePop" in comp_css
    assert "@keyframes copyRippleRing" in comp_css
    assert "@media (prefers-reduced-motion: reduce)" in app_css
    assert "@media (prefers-reduced-motion: reduce)" in comp_css

    # 2. Skeleton shimmer CSS and template placeholders
    assert "@keyframes skeletonShimmer" in comp_css
    assert "skeleton-card" in app_html and "skeleton-line" in app_html
    assert "skeleton-card" in acct_html and "skeleton-line" in acct_html
    assert "renderSkeletonCards" in tools_js

    # 3. Shared helpers in utils.js and call sites in app.js
    assert "function animateCountUpOnce(" in utils_js
    assert "function triggerMicroAnim(" in utils_js
    assert "function renderSkeletonCards(" in utils_js
    assert "animateCountUpOnce(remainEl" in app_js
    assert "animateCountUpOnce(pctEl" in app_js
    assert "animateCountUpOnce(daysEl" in app_js
    assert "triggerMicroAnim(copySubBtn, 'copy-ripple'" in app_js
    assert "triggerMicroAnim(shopBalAmt, 'value-pop'" in app_js
    assert "progBar.classList.toggle('shimmer-bar'" in app_js

    # 4. Performance: unchanged DOM skip guards & startup sync throttling
    assert "container.dataset.renderSig === devSig" in app_js
    assert "countryList.dataset.renderSig !== countrySig" in app_js
    assert "_lastFullApiSyncAt" in app_js
    assert "setTimeout(() => {" in app_js[app_js.find("function _scheduleSecondaryTabWarmup"):app_js.find("function _scheduleSecondaryTabWarmup") + 550]


def test_wave2_animations_smart_shop_and_invoice_png_only_watermark():
    """Verify staggered list reveal, mobile bottom-sheet & swipe-to-dismiss, gauge smooth fill, and smart shop hints."""
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    utils_js = Path("bot/web/static/js/utils.js").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    tools_js = Path("bot/web/static/js/app_account_tools.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    app_html = "\n".join([
        Path("bot/web/templates/app.html").read_text(encoding="utf-8"),
        *(p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))),
    ])

    # 1. Mobile bottom-sheet & staggered card reveal CSS + JS
    assert "@keyframes modalBottomSheet" in comp_css
    assert "@keyframes staggerCardIn" in comp_css
    assert ".stagger-reveal" in comp_css
    assert "function applyStaggerReveal(" in utils_js
    assert "function initModalSwipeToDismiss(" in utils_js
    assert "applyStaggerReveal?.(shopContainer, '.shop-plan-card'" in shop_js
    assert "applyStaggerReveal?.(txContainer, '.tx-row-item'" in wallet_js
    assert "applyStaggerReveal?.(configsModalList, '.config-row-item'" in tools_js

    # 2. Dashboard gauge fills cleanly from 0% (stroke-dashoffset="314.15") via rAF
    assert 'id="gaugeProgress"' in app_html and 'stroke-dashoffset="314.15"' in app_html
    assert "gaugeProgress.dataset.gaugePainted" in app_js

    # 3. Custom plan per-GB price & next volume tier hint (recommendation badge removed cleanly per user request)
    assert "_pickRecommendedPlanId" not in shop_js
    # 4. Connection guide SVG icons (no medal/button emojis), trusted email domains & no hint, improved badge texts
    user_repo_py = Path("bot/db/repositories/user_repo.py").read_text(encoding="utf-8")
    assert "ALLOWED_EMAIL_DOMAINS" in user_repo_py
    assert "_ALLOWED_EMAIL_DOMAINS" in app_js
    assert "prof_email_hint" not in app_html
    assert "استریک" not in tools_js
    assert ("medal-gold.svg" in app_js or "uiIcon('medal_gold'" in app_js) and ("medal-silver.svg" in app_js or "uiIcon('medal_silver'" in app_js) and ("medal-bronze.svg" in app_js or "uiIcon('medal_bronze'" in app_js)
    assert 'data-recommended-plan="1"' not in shop_js
    assert "_buildTutorialCodeBlockHtml" in app_js and "_buildTutorialLinkChipHtml" in app_js
    assert "tut-step-code" in Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    assert "function _resolveVolumeTierInfo(" in shop_js
    assert 'id="customPlanPerGbHint"' in app_html and 'id="customPlanNextTierHint"' in app_html
    assert "customPlanPerGbHint" in shop_js and "customPlanNextTierHint" in shop_js

    # 5. Daily/Nightly zero-usage bar rendering, admin user modal email, lazy tab partials, and GPU lag containment
    charts_js = Path("bot/web/static/js/charts.js").read_text(encoding="utf-8")
    reports_js = Path("bot/web/static/js/reports_hub.js").read_text(encoding="utf-8")
    admin_users_modal = Path("bot/web/templates/partials/admin/users_modals.html").read_text(encoding="utf-8")
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    assert "minBarLength: 4" in charts_js
    assert "zeroFill" in charts_js
    assert "renderBarChart('repNightlyChartCanvas', yest12" in reports_js
    assert 'id="userProfModalEmail"' in admin_users_modal and "userProfModalCopyEmailBtn" in admin_users_js
    assert "contain: layout style;" in comp_css
    assert "backdrop-filter: none;" in comp_css
    assert "content-visibility: auto;" in comp_css
    assert Path("bot/web/templates/partials/app/tab_wallet.html").is_file()
    assert Path("bot/web/templates/partials/app/tab_profile.html").is_file()
    assert 'id="tab-wallet" data-partial-replace="1"' in Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    assert 'id="tab-profile" data-partial-replace="1"' in Path("bot/web/templates/app.html").read_text(encoding="utf-8")


def test_header_layout_swap_and_dark_theme_surface_parity():
    """Verify support/theme buttons precede profile cluster in RTL header and header/footer share surface tokens."""
    raw_app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    utils_js = Path("bot/web/static/js/utils.js").read_text(encoding="utf-8")

    # 1. Support + Theme buttons come before profile cluster (Right vs Left in RTL), profile hugs left in LTR
    top_bar_start = raw_app_html.index('id="topHeaderBar"')
    top_bar_end = raw_app_html.index('id="contentArea"')
    header_slice = raw_app_html[top_bar_start:top_bar_end]
    assert header_slice.index('id="openSupportBtn"') < header_slice.index('id="headerProfileCluster"')
    assert 'id="headerProfileCluster" dir="ltr"' in header_slice

    # 2. Dark mode header/footer use --frame-bg (matching #phoneFrame) while light theme uses --page-bg
    assert "background-color: var(--frame-bg);" in comp_css
    assert "html.theme-light .top-nav-bar" in comp_css
    assert "const hColor = isLight ? '#f1f5f9' : '#111a2e';" in utils_js

    # 3. Weekly quests persist cache & handle already_claimed cleanly; shop uses 'سرعت پایدار روی سرورها'
    eng_js = Path("bot/web/static/js/engagement.js").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    assert "_claimingQuestIds" in eng_js
    assert "res?.already_claimed" in eng_js
    assert "window.saveUserCache?.(window.lastUserData);" in eng_js
    assert "سرعت پایدار روی سرورها" in shop_js
    assert "ترافیک پایدار روی سرورها" not in shop_js
