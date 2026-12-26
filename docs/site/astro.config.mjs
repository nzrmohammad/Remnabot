import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

// Change this to your new documentation domain when ready (e.g. https://docs.yourdomain.com)
const SITE_URL = 'https://wiki.cloudvibe.ir';

export default defineConfig({
  site: SITE_URL,
  integrations: [
    starlight({
      title: {
        fa: 'مستندات Remnabot',
        en: 'Remnabot Docs',
      },
      description:
        'Complete official documentation for Remnabot — Telegram bot, Mini App, payments, webhooks, API reference, backups, security, and Remnawave automation.',
      defaultLocale: 'root',
      locales: {
        root: {
          label: 'فارسی',
          lang: 'fa',
          dir: 'rtl',
        },
        en: {
          label: 'English',
          lang: 'en',
          dir: 'ltr',
        },
      },
      customCss: ['./src/styles/custom.css'],
      lastUpdated: true,
      pagination: true,
      tableOfContents: {
        minHeadingLevel: 2,
        maxHeadingLevel: 3,
      },
      sidebar: [
        {
          label: 'شروع کار',
          translations: { en: 'Getting Started' },
          items: [
            {
              label: 'نمای کلی',
              translations: { en: 'Overview' },
              slug: 'start/overview',
            },
            {
              label: 'معرفی و ویژگی‌ها',
              translations: { en: 'Introduction & Features' },
              slug: 'start/intro',
            },
            {
              label: 'نصب سریع با Docker',
              translations: { en: 'Quick Install with Docker' },
              slug: 'start/install',
            },
            {
              label: 'تنظیم Nginx و HTTPS',
              translations: { en: 'Nginx & HTTPS Setup' },
              slug: 'start/nginx',
            },
          ],
        },
        {
          label: 'پیکربندی',
          translations: { en: 'Configuration' },
          items: [
            {
              label: 'متغیرهای محیطی (.env)',
              translations: { en: 'Environment Variables (.env)' },
              slug: 'reference/env',
            },
            {
              label: 'تاپیک‌های سوپرگروه ادمین',
              translations: { en: 'Admin Forum Topics' },
              slug: 'configuration/topics',
            },
            {
              label: 'دسترسی، عضویت اجباری و دیپلینک',
              translations: { en: 'Access Modes & Deep Links' },
              slug: 'configuration/access',
            },
          ],
        },
        {
          label: 'امکانات',
          translations: { en: 'Features' },
          items: [
            {
              label: 'سرویس تست (مستقیم و تانل)',
              translations: { en: 'Trial Service (Direct & Tunnel)' },
              slug: 'features/trial',
            },
            {
              label: 'مینی‌اپ و پنل مدیریت',
              translations: { en: 'Mini App & Admin Panel' },
              slug: 'features/mini-app',
            },
            {
              label: 'ابزارهای رشد و فروش',
              translations: { en: 'Growth & Retention Tools' },
              slug: 'features/growth',
            },
            {
              label: 'کلاینت‌های پشتیبانی‌شده (۲۸ اپلیکیشن)',
              translations: { en: 'Supported Clients (28 Apps)' },
              slug: 'features/clients',
            },
            {
              label: 'گزارش‌های دوره‌ای و پایش نودها',
              translations: { en: 'Reports & Node Monitoring' },
              slug: 'features/reports',
            },
          ],
        },
        {
          label: 'پرداخت‌ها',
          translations: { en: 'Payments' },
          items: [
            {
              label: 'نمای کلی کیف پول و امنیت مالی',
              translations: { en: 'Wallet Overview & Safety' },
              slug: 'features/payments',
            },
            {
              label: 'کارت‌به‌کارت خودکار (SMS)',
              translations: { en: 'Automated Card (SMS)' },
              slug: 'payments/card-auto',
            },
            {
              label: 'رمزارزها و نرخ خودکار',
              translations: { en: 'Crypto Gateways & Rates' },
              slug: 'payments/crypto',
            },
          ],
        },
        {
          label: 'مرجع فنی',
          translations: { en: 'Technical Reference' },
          items: [
            {
              label: 'مسیرهای API و وبهوک‌ها',
              translations: { en: 'API & Webhook Payloads' },
              slug: 'reference/api',
            },
            {
              label: 'دستورات، منوها و اسکوپ‌های پنل',
              translations: { en: 'Bot Menus & Panel Access' },
              slug: 'reference/commands',
            },
          ],
        },
        {
          label: 'مدیریت و عملیات',
          translations: { en: 'Operations' },
          items: [
            {
              label: 'وبهوک تلگرام و Remnawave',
              translations: { en: 'Telegram & Panel Webhooks' },
              slug: 'ops/webhook',
            },
            {
              label: 'بک‌آپ رمزنگاری‌شده و بازیابی',
              translations: { en: 'Backups & Restore' },
              slug: 'ops/backup',
            },
            {
              label: 'انتقال سرور و اسکریپت‌های شبکه',
              translations: { en: 'Migration & Networking Scripts' },
              slug: 'ops/migration',
            },
            {
              label: 'امنیت و چک‌لیست پروداکشن',
              translations: { en: 'Security & Hardening' },
              slug: 'ops/security',
            },
            {
              label: 'آپدیت، مایگریشن و مانیتورینگ',
              translations: { en: 'Updates & Monitoring' },
              slug: 'ops/updates',
            },
          ],
        },
        {
          label: 'عیب‌یابی و سوالات',
          translations: { en: 'Troubleshooting & FAQ' },
          items: [
            {
              label: 'رفع خطاهای رایج',
              translations: { en: 'Common Issues & Fixes' },
              slug: 'ops/troubleshooting',
            },
            {
              label: 'سوالات متداول (FAQ)',
              translations: { en: 'Frequently Asked Questions' },
              slug: 'ops/faq',
            },
          ],
        },
      ],
      head: [
        {
          tag: 'meta',
          attrs: { name: 'theme-color', content: '#0d0e11' },
        },
        {
          tag: 'link',
          attrs: {
            rel: 'preload',
            href: '/fonts/vazirmatn-arabic.woff2',
            as: 'font',
            type: 'font/woff2',
            crossorigin: 'anonymous',
          },
        },
      ],
    }),
  ],
});
