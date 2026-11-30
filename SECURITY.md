# امنیت (Security Policy) — SchnellVPN

آخرین به‌روزرسانی: ۳۰ آبان ۱۴۰۵ (۲۰۲۶-۱۱-۳۰)

این صفحه بررسی‌های امنیتی SchnellVPN، نحوه‌ی گزارش نقاط ضعف، و نحوه‌ی مدیریت به‌روزرسانی، کانال فرمان و مسئولیت‌های امنیتی را توضیح می‌دهد.

## ۱. گزارش نقاط ضعف (Reporting a Vulnerability)

سیستم Private Vulnerability Reporting (PVR) برای این ریپو روی GitHub فعال است. لطفاً نقاط ضعف احتمالی را از طریق [Private Vulnerability Reporting](https://github.com/A-z-exe/SchnellVPN/security/advisories/new) گزارش دهید و به صورت عمومی Issue باز نکنید.

گزارش‌ها مستقیماً توسط توسعه‌دهنده بررسی می‌شوند. برای هر سوالی هم می‌توانید به ایمیل `amirHosseinzarei.org@gmail.com` مراجعه کنید.

## ۲. به‌روزرسانی و بررسی یکپارچگی (Update Integrity)

SchnellVPN از [GitHub Releases](https://github.com/A-z-exe/SchnellVPN/releases) به‌روزرسانی را بررسی می‌کند و قبل از نصب:

- **SHA-256** فایل دانلودی با مقدار منتشرشده در release مقایسه می‌شود.
- اگر دایجست تطابق نداشته باشد، نصب لغو می‌شود و کاربر مطلع می‌گردد.

فایل‌های binary دسکتاپ (`SchnellVPN.exe`، `SchnellVPN-Win7.exe`، `.deb`، `.AppImage`) **امضا Authenticode ندارند** (در حال حاضر). بنابراین SHA-256 تنها روش تایید پایداری برای نصب دسکتاپ است. اگر اطمینان بیشتر می‌خواهید، فایل دانلودی را قبل از اجرا با همین SUM بررسی کنید.

به‌روزرسانی هرگز بدون بررسی انجام نمی‌شود: هر فایل جدید قبل از اجرا با همان SHA-256 مقایسه می‌شود.

## ۳. کانال فرمان ادمین (Admin Command Channel)

یک Worker روی Cloudflare در آدرس `https://schnellvpn-admin.a-z-exe.workers.dev/v1/hello` چه می‌کند:

- هر نصب یک `install_id` تصادفی می‌سازد و فقط `platform`، `version` و `locale` را می‌فرستد.
- سرور کشور را از هدر `CF-IPCountry` (CDN) استخراج می‌کند — نه از اینکه کاربر بفرستد.
- پاسخ شامل اعلان (notices) و فرمان است که تنها چهار نوع مجاز را پذیرفته می‌شود:
  - `notice` — پیام ساده در برنامه
  - `force_update` — هشدار به‌روزرسانی اجباری
  - `disconnect` — قطع اتصال VPN (فقط در سطح برنامه، تونل را قطع می‌کند)
  - `setting` — تنظیمات از راه دور (زبان، تم، اتصال هوشمند و …)

برنامه هرگز کد ریموت اجرا نمی‌کند و هر فرمان نامعتبر یا نامشخص را نادیده می‌گیرد. اگر سرور در دسترس نباشد، برنامه **Fail-Open** عمل می‌کند و بدون تغییر عادی کار می‌کند. هر دستور دریافت‌شده به `/v1/ack` پاسخ داده می‌شود.

## ۴. اشکال‌زدایی و لاگ‌های محلی

Xray-core در سطح `warning` لاگ می‌دهد و هیچ access log ( Log دسترسی ) نگه نمی‌دارد، بنابراین سایت‌های بازدیدشدة کاربر ثبت نمی‌شوند.

تست عبور داده (TunnelProbe) یک درخواست واقعی HTTP از داخل تونل می‌فرستد تا وضعیت «متصل» تایید شود — این درخواست فقط به سرور مقصد VPN می‌رسد و نه سرور پروژه.

## ۵. هات‌اسپات و پروکسی محلی (بدون روت)

در حالت اشتراک‌گذاری یک پروکسی HTTP محلی روی پورت `10809` اجرا می‌شود که بدون احراز هویت روی شبکه‌ی محلی در دسترس است. فقط دستگاه‌های مقیم روی router شما می‌توانند به آن دسترسی داشته باشند و هیچ ترافیکی به سرور پروژه نمی‌رود.

## ۶. دسترسی‌های Android

در AndroidManifest.xml دسترسی‌های زیر اعلام شده‌اند:

- `FOREGROUND_SERVICE` — برای ادامه‌ی تونل VPN در پس‌زمینه
- `REQUEST_INSTALL_PACKAGES` — برای به‌روزرسانی درون‌برنامه‌ی APK
- `CAMERA` — فقط برای اسکن QR (فقط محلی، تصویر به هیچ‌جا ارسال نمی‌شود)
- `ACCESSIBILITY_SERVICE` — فقط نام برنامه‌ی پیش‌زمینه را می‌خواند تا اتوماسیون اتصال انجام شود؛ فقط محلی

هیچ دسترسی به مخاطبین، پیامک‌ها، یا موقعیت دقیق (GPS) نیاز ندارد.

## ۷. مجوز و مسئولیت

خودِ SchnellVPN تحت مجوز **MIT** منتشر شده است. استفاده از این برنامه باید مطابق قوانین کشور محل استفاده‌ی کاربر باشد. توسعه‌دهنده مسئولیتی در قبال نحوه‌ی استفاده‌ی کاربران نهایی ندارد.

---

# Security Policy — SchnellVPN
Last updated: 2026-11-30

This page covers SchnellVPN's security posture, how to report vulnerabilities, and how we handle updates, the admin command channel, and security boundary checks.

## 1. Reporting a vulnerability

Private Vulnerability Reporting (PVR) is enabled on GitHub. Please report potential security issues through [Private Vulnerability Reporting](https://github.com/A-z-exe/SchnellVPN/security/advisories/new) and do not open a public Issue.

Reports are reviewed directly by the developer. For any question you can also email `amirHosseinzarei.org@gmail.com`.

## 2. Updates and integrity checks

SchnellVPN checks for updates via [GitHub Releases](https://github.com/A-z-exe/SchnellVPN/releases) and before installing:

- The downloaded file's **SHA-256 digest** is compared against the value published in the release.
- If the digest mismatches, installation is aborted and the user is notified.

Desktop binaries (`SchnellVPN.exe`, `SchnellVPN-Win7.exe`, `.deb`, `.AppImage`) are **not Authenticode signed** at present. Therefore SHA-256 is the sole integrity check for desktop installs. If you want extra assurance, verify the downloaded file against the same SUM before running it.

Updates are never installed blindly: every new file is compared against its SHA-256 before execution.

## 3. Admin command channel

A Cloudflare Worker at `https://schnellvpn-admin.a-z-exe.workers.dev/v1/hello`:

- Each install generates a random `install_id` and sends only `platform`, `version`, and `locale`.
- The server extracts the country from the `CF-IPCountry` header (CDN), not because the user sends it.
- The response contains notices and commands; only four kinds are accepted:
  - `notice` — simple in-app message
  - `force_update` — mandatory-update warning
  - `disconnect` — stops the VPN (app-level only; tears down the tunnel)
  - `setting` — remote settings (language, theme, smart connect, etc.)

The app never executes remote code and ignores unknown or invalid commands. If the server is unreachable, the app **fails open** and keeps working normally with no change. Every received command is acknowledged via `/v1/ack`.

## 4. Debugging and local logs

Xray-core logs at `warning` level and keeps no access log, so websites visited by the user are never recorded.

The real data-passage test (TunnelProbe) sends one real HTTP request through the tunnel to confirm "connected" status — that request goes only to the VPN destination, never to the project server.

## 5. Hotspot and local proxy (no root)

When sharing the connection, a local HTTP proxy runs on port `10809` without authentication on the local network. Only peers on your own router can reach it, and no traffic goes to project servers.

## 6. Android permissions

Declared in `AndroidManifest.xml`:

- `FOREGROUND_SERVICE` — keeps the VPN tunnel running in background
- `REQUEST_INSTALL_PACKAGES` — for in-app APK updates
- `CAMERA` — QR scanning only (local; images are never sent anywhere)
- `AccessibilityService` — reads only the foreground app name for auto-connect automation, local only

No access to contacts, SMS, or precise GPS location is required.

## 7. License and disclaimer

SchnellVPN itself is distributed under the **MIT** license. Use of this app must comply with the laws of your country of use. The developer accepts no responsibility for how end users employ it.
