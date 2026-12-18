# حفظ حریم خصوصی (Privacy Policy) — SchnellVPN

آخرین به‌روزرسانی: ۳۰ آبان ۱۴۰۵ (۲۰۲۶-۱۱-۳۰)

SchnellVPN یک کلاینت VPN متن‌باز است. هدف این صفحه توضیح دقیق این است که چه اطلاعاتی (اگر وجود دارد) از کاربر جمع‌آوری می‌شود، چه چیزی به سرور پروژه می‌رود و چه چیزی هرگز جمع‌آوری نمی‌شود.

## ۱. هیچ حساب کاربری و هیچ اطلاعات شخصی

SchnellVPN نیازی به ثبت‌نام، ایمیل، شماره تلفن، نام یا هر شناسایی شخصی ندارد. هرگز نام کاربر، شماره تماس، آدرس یا شناسه ملی از کاربر درخواست نمی‌کند و هیچ پایگاه‌داده‌ای از کاربران در سرور پروژه نگهداری نمی‌شود.

## ۲. کانال اعلان و فرمان (Admin Channel) — نه-analytics، نه-telemetry

هر نصب SchnellVPN یک شناسه‌ی تصادفی (`install_id` به صورت UUID یک‌باره) در حافظه‌ی محلی دستگاه ایجاد می‌کند. پس از باز کردن برنامه، یک درخواست POST آشناساز (heartbeat) به آدرس زیر می‌رود:

```
POST https://schnellvpn-admin.a-z-exe.workers.dev/v1/hello
```

فقط فیلدهای زیر ارسال می‌شوند:

| فیلد | توضیح |
|------|----------|
| `install_id` | شناسه‌ی تصادفی تولیدشدة دستگاه (بدون ربط به هویت فرد) |
| `platform` | نام پلتفرم (`android` / `windows` / `linux`) |
| `version` | نسخه‌ی برنامه |
| `locale` | زبان کاربر (مثلاً `fa` یا `en`) |

سرور (یک Worker روی Cloudflare) کشور کاربر را از هدر `CF-IPCountry` در درخواست محاسبه می‌کند و ذخیره می‌کند — نه به دلیل اینکه کاربر آن را ارسال می‌کند، بلکه از طریق زیرساخت CDN. سرور هیچ لاگ طولانی‌مدت نگه نمی‌دارد و دیتای شخصی را به هیچ شخص یا سازمان خارجی به اشتراک نمی‌گذارد.

پاسخ سرور شامل دو بخش است:

1. **اعلان‌ها (notices):** پیام‌های عمومی که در برنامه نمایش داده می‌شوند.
2. **فرمان‌ها (commands):** `notice` (پیام ساده)، `force_update` (هشدار به‌روزرسانی اجباری)، `disconnect` (قطع اتصال VPN) و `setting` (تنظیمات از راه دور مانند زبان/تم/اتصال هوشمند). برنامه فقط چهار نوع معتبر را پذیرفته و بقیه را نادیده می‌گیرد.

برنامه همیشه پاسخ `/v1/ack` را برای فرمان‌های دریافت‌شده می‌فرستد تا سرور بداند فرمان دریافت و پردازش شده است.

**به عنوان کاربر:**

- نمی‌توانید غیرفعال (opt-out) کنید، چون هیچ هویتی برای غیرفعال‌سازی وجود ندارد — تنها یک `install_id` تصادفی است که فقط در دستگاه شما می‌ماند.
- اگر سرور اعلان در دسترس نباشد یا پاسخ نامعتبر بدهد، برنامه **بدون هیچ تاثیری در حالت عادی کار می‌کند** (fail-open). اتصال VPN به هیچ روشی مسدود نمی‌شود.

## ۳. چه چیزی هرگز جمع‌آوری نمی‌شود

- تاریخچه وب، DNS یا ترافیک اینترنتی.
- محتوای پیکت‌های عبور از تونل VPN.
- لیست برنامه‌های نصب‌شده (سرویس Accessibility فقط نام برنامه‌ای که در پیش‌زمینه اجراست را برای اتوماسیون استفاده می‌کند؛ فقط محلی).
- موقعیت جغرافیایی دقیق (GPS) — کشور فقط از `CF-IPCountry` در سطح CDN است و فاقد دقت دقیق است.
- پسورد، توکن، یا محتوای لینک‌های اشتراک (فقط در حافظه‌ی محلی کاربر نگهداری می‌شوند).

## ۴. به‌روزرسانی (Update)

برنامه از [GitHub Releases](https://github.com/A-z-exe/SchnellVPN/releases) به‌روزرسانی را بررسی می‌کند. قبل از نصب، **دایجست SHA-256** فایل دانلودی با مقدار منتشرشده در release مقایسه می‌شود؛ اگر تطابق نداشته باشد نصب انجام نمی‌شود. فایل‌های binary دسکتاپ امضا Authenticode ندارند (در حال حاضر)، بنابراین SHA-256 تنها روش تایید پایداری است.

**نسخه‌های فروشگاه:** در نسخهٔ گوگل‌پلی (AAB) به‌روزرسانی‌ها منحصراً از طریق خود گوگل‌پلی و Play In-App Updates انجام می‌شود و برنامه هیچ APK دانلود یا نصب نمی‌کند. در نسخهٔ مایکروسافت استور (MSIX) به‌روزرسانی‌ها از طریق مایکروسافت استور انجام می‌شود و آپدیتر داخلی گیت‌هاب غیرفعال است. دکمه‌های خرید اشتراک بیرونی نیز در این دو نسخه وجود ندارند. متن عمومی این سیاست در [docs/privacy.html](docs/privacy.html) (https://a-z-exe.github.io/SchnellVPN/privacy.html) میزبانی می‌شود.

## ۵. هات‌اسپات و پروکسی محلی

در حالت اشتراک‌گذاری اتصالات (hotspot) یک پروکسی HTTP محلی روی پورت `10809` اجرا می‌شود که بدون احراز هویت در شبکه‌ی محلی در دسترس است. دستگاه‌های مقیم باید به صورت دستی پروکسی را تنظیم کنند. این پروکسی فقط روی router شما در دسترس است و ترافیکی به سرور پروژه نمی‌رود.

## ۶. ایمیل گزارش باگ

اگر باگ پیدا کردید، می‌توانید به صورت اختیاری ایمیل بفرستید به:
`amirHosseinzarei.org@gmail.com`

ارسال ایمیل اختیاری است و محتوای آن مستقیماً توسط توسعه‌دهنده بررسی می‌شود، نه از طریق هیچ کانال تحلیلی عمومی.

## ۷. نگهداری داده (Data Retention)

سرور اعلان هیچ داده‌ی طولانی‌مدتی از کاربران نگهداری نمی‌کند (no retention). `install_id` فقط در دستگاه کاربر می‌ماند و هرگز به صورت فایل CSV یا ایمپورت به سرور نمی‌رود.

## ۸. مجوز و مسئولیت

خودِ SchnellVPN تحت مجوز **MIT** منتشر شده است. استفاده از این برنامه باید مطابق قوانین کشور محل استفاده‌ی کاربر باشد. توسعه‌دهنده مسئولیتی در قبال نحوه‌ی استفاده‌ی کاربران نهایی ندارد.

---

# Privacy Policy — SchnellVPN
Last updated: 2026-11-30

SchnellVPN is an open-source VPN client. This page explains exactly what data (if any) is collected, what is sent to project servers, and what is never collected.

## 1. No accounts, no personal data

SchnellVPN requires no signup, email, phone number, name, or any personal identifier. It never asks for your name, contacts, address, or government ID, and the project keeps no user database on its servers.

## 2. Admin channel — not analytics, not telemetry

Each SchnellVPN install generates a random install id (`install_id`, a one-off UUID) stored locally on the device. After opening, the app sends an anonymous POST heartbeat to:

```
POST https://schnellvpn-admin.a-z-exe.workers.dev/v1/hello
```

Only these fields are sent:

| Field | Meaning |
|-------|---------|
| `install_id` | Random per-install UUID, not linked to a person |
| `platform` | `android`, `windows`, or `linux` |
| `version` | App version |
| `locale` | User language (e.g. `fa`, `en`) |

The server (a Cloudflare Worker) derives the country from the `CF-IPCountry` header on the request — not because the user sends it — and stores it; no long-term user logs are kept, and personal data is not sold or shared.

The response contains:

1. **Notices** — public messages shown in the app.
2. **Commands** — `notice` (simple message), `force_update` (mandatory-update warning), `disconnect` (stop VPN), and `setting` (remote language/theme/smart-connect/etc.). The app accepts only these four kinds and ignores anything else.

The app always posts `/v1/ack` for received commands so the server knows they were handled.

**As a user:**

- You cannot opt out, because there is no identity to opt out of — only a random `install_id` that stays on your device.
- If the admin server is unreachable or returns invalid data, the app keeps working normally with no impact on your VPN connection (fail-open).

## 3. What is never collected

- Web/DNS history or internet traffic.
- Contents of packets tunneled through the VPN.
- List of installed apps (the Accessibility Service reads only the foreground app name locally, for automation).
- Precise GPS location — country comes only from `CF-IPCountry` at the CDN layer and is coarse.
- Passwords, tokens, or subscription link contents (kept locally only).

## 4. Updates

The app checks for updates via [GitHub Releases](https://github.com/A-z-exe/SchnellVPN/releases). Before installing, the downloaded file's **SHA-256 digest** is verified against the release value; if it mismatches, installation is aborted. Desktop binaries are not Authenticode signed at present, so SHA-256 is the sole integrity check.

## 5. Hotspot and local proxy

When sharing the connection (hotspot), a local HTTP proxy runs on port `10809` without authentication on the local network. Peers must configure the proxy manually. It is reachable only on your own router and sends no traffic to project servers.

## 6. Bug-report email

If you find a bug you may optionally email `amirHosseinzarei.org@gmail.com`. Sending email is optional and is read directly by the developer, not via any public analytics pipeline.

## 7. Data retention

The admin server keeps no long-term user data (no retention). The `install_id` stays only on the user's device and is never exported or uploaded as a file.

## 8. License and disclaimer

SchnellVPN itself is distributed under the **MIT** license. Use of this app must comply with the laws of your country of use. The developer accepts no responsibility for how end users employ it.
