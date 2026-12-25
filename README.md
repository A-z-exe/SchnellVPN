# SchnellVPN

[![Build](https://github.com/A-z-exe/SchnellVPN/actions/workflows/build.yml/badge.svg)](https://github.com/A-z-exe/SchnellVPN/actions/workflows/build.yml)
[![Windows](https://github.com/A-z-exe/SchnellVPN/actions/workflows/windows.yml/badge.svg)](https://github.com/A-z-exe/SchnellVPN/actions/workflows/windows.yml)
![Platform](https://img.shields.io/badge/platform-Android-green)
![Windows](https://img.shields.io/badge/platform-Windows-blue)
![Linux](https://img.shields.io/badge/platform-Linux-yellow)
![Kotlin](https://img.shields.io/badge/Kotlin-Jetpack%20Compose-7F52FF)
![Version](https://img.shields.io/badge/version-1.7.28-blue)

**SchnellVPN** is a VPN client built on **Xray-core**, shipped for three platforms that share the
same engine, link formats and honesty checks (no "connected" before data really flows):

| | 🤖 **Android** (stable) | 🪟 **Windows** | 🐧 **Linux** |
| --- | --- | --- | --- |
| Version | **1.7.28** | **1.7.28** | **1.7.28** |
| Built with | Kotlin + Jetpack Compose | Python + PySide6 | Python + PySide6 |
| Engine | AndroidLibXrayLite | Xray-core 26.x (`xray.exe`, bundled) | Xray-core (bundled) |
| Tunnel | TUN (VpnService) + hev-socks5-tunnel | SOCKS/HTTP + WinINET system proxy | SOCKS/HTTP + GNOME (GSettings) proxy |
| Extras | QR import, split tunneling, per-app auto-connect, hotspot sharing, update notices | smart connect, failover, always-on reconnect, in-app update with rollback, update notices, connection log, bug-report email, live speed chart, profiles, tray, fa/en/de | `.deb` + portable AppImage, smart connect, failover, always-on reconnect, update notices, tray, crash-safe proxy restore, fa/en/de |
| Download | [APK per ABI](https://github.com/A-z-exe/SchnellVPN/releases/latest) | `SchnellVPN-<version>-Setup.exe` / `SchnellVPN.exe` / `SchnellVPN-Win7.exe` | `.deb` / `.AppImage` |

All three builds (`SchnellVPN.apk`, `SchnellVPN-<version>-Setup.exe`, `SchnellVPN.exe`, `SchnellVPN-Win7.exe`, `.deb`, `.AppImage`)
are attached to the same [release](https://github.com/A-z-exe/SchnellVPN/releases). The desktop
apps update themselves from that release; the Android app checks the same feed.

The Android APK installs on **Android 7.0 (API 24) through the latest release (Android 16/17)**.
The release ships one APK per CPU type so the download stays around 65 MB instead of 170 MB:
`*-arm64-v8a.apk` for nearly all phones, `*-armeabi-v7a.apk` for older 32-bit phones, and
`*-x86_64.apk` / `*-x86.apk` for emulators. Native libraries are 16 KB-page compatible, which
Android 15+ requires on 64-bit devices. The in-app updater picks the right APK automatically.

The Android app supports VLESS (Reality / WS / gRPC / XHTTP), VMess, Trojan, Shadowsocks and
SOCKS5 links, with multiple subscription profiles, QR import, direct config links, split tunneling,
per-app auto-connect, hotspot sharing, multi-language (فارسی / English / Deutsch) and in-app
updates from GitHub.

[⬇️ Download the latest APK](https://github.com/A-z-exe/SchnellVPN/releases/latest) · [🌐 Website](https://a-z-exe.github.io/SchnellVPN/) · [📦 Releases](https://github.com/A-z-exe/SchnellVPN/releases)

کلاینت VPN برای اندروید با رابط کاربری Jetpack Compose که روی هسته‌ی Xray کار می‌کند.
نسخه‌های دسکتاپ با Python و PySide6 در پوشه‌های [`windows/`](windows/README.md) و
[`linux/`](linux/README.md) هستند و همان هسته، فرمت لینک‌ها و تست واقعی عبور داده را دارند؛
در لینوکس پروکسی سیستم از طریق GNOME/GSettings تنظیم می‌شود (بدون TUN).
## 📦 Related Projects

- [**BugBountyToolkit (BBT)**](https://github.com/A-z-exe/BugBountyToolkit) — Bug bounty assessment automation (v2.6.0)
- [**dns-intel**](https://github.com/A-z-exe/dns-intel) — DNS recon & asset discovery platform (v0.3.0)
- [**bbt-os**](https://github.com/A-z-exe/bbt-os) — Kali Linux provisioning for security workstations

Privacy + Recon + Assessment = complete security workflow.

## ✨ ویژگی‌ها

### اتصال و پروتکل
- ✅ پشتیبانی از VLESS (TCP / WS / gRPC / HTTPUpgrade / XHTTP همراه TLS و Reality)، VMess، Trojan، Shadowsocks و لینک‌های SOCKS5 (`socks://`)
- ✅ **Mux اختیاری با `?mux=8` روی لینک**: چند اتصال روی یک تونل TLS برای کاهش handshake؛ پیش‌فرض خاموش است (سرورهای sing-box فقط smux/yamux را می‌فهمند) و برای XTLS Vision هرگز فعال نمی‌شود
- ✅ **TCP Fast Open** برای حذف یک رفت‌وبرگشت در هر اتصال جدید
- ✅ **تأخیر واقعی کانفیگ (Real Delay)** مثل v2rayNG/Hiddify: یک هسته‌ی موقت Xray برای هر کانفیگ و عبور یک درخواست HTTP واقعی؛ نمایش Timeout برای بالای ۴۰۰۰ms
- ✅ پینگ مجدد سرور انتخاب‌شده از نوار پایین (در حالت متصل، از داخل تونل واقعی)
- ✅ **تست عبور واقعی دیتا بعد از اتصال**: تا وقتی یک درخواست واقعی از داخل تونل موفق نشود، وضعیت «متصل» اعلام نمی‌شود؛ در صورت عدم عبور دیتا، اتصال قطع و خطا نمایش داده می‌شود.
- ✅ **جلوگیری از اتصال بدون اینترنت**: اگر وای‌فای/دیتا خاموش باشد، اتصال و پینگ انجام نمی‌شود و عدد الکی نمایش داده نمی‌شود.
- ✅ **تست پینگ خارج از VPN**: پینگ همیشه روی شبکه‌ی واقعی (Wi‑Fi/دیتا) انجام می‌شود و وقتی VPN روشن است از داخل تونل رد نمی‌شود.
- ✅ **پینگ واقعی تونل در صفحه‌ی سرورها**: سرورِ متصل همان پینگ واقعی صفحه‌ی خانه را نشان می‌دهد.
- ✅ **پایش مداوم عبور داده**: هر ۳۰ ثانیه تونل تست می‌شود (۹۰ ثانیه وقتی صفحه خاموش است)؛ در صورت قطع داده «بدون داده» نمایش داده و اتصال خودکار قطع می‌شود.
- ✅ **اتصال هوشمند (بهترین سرور)**: دکمه‌ی ⚡ همه‌ی سرورها را تست و سریع‌ترین را وصل می‌کند و در صورت عدم پاسخ‌دهی **خودکار** به سرور بعدی سوئیچ می‌شود؛ انتخاب دستی سرور همیشه محترم است.
- ✅ **آقای شبکه (دستیار هوشمند اتوماتیک)**: پیش‌فرض **روشن** است؛ وقتی اتصال می‌افتد، بهترین سرور جایگزین را خودکار انتخاب می‌کند و با اعلانِ نام‌دار خبرت می‌دهد. در تنظیمات می‌توانی خاموشش کنی؛ چیپِ «🧑‍💻 آقای شبکه» هم در صفحه‌ی خانه وضعیت را نشان می‌دهد.
- ✅ **ویرایش هر سرور**: تغییر نام و لینک کانفیگ با دکمه‌ی مداد.
- ✅ **تغییر سرور در حین اتصال**: با انتخاب سرور جدید، اتصال کامل قطع و دوباره وصل می‌شود.
- ✅ **پینگ مجدد سرور انتخاب‌شده** از نوار پایین کنار دکمه‌ی اتصال/قطع.
- ✅ نمایش مدت اتصال، حجم مصرفی و سرعت لحظه‌ای

### پروفایل و سرور
- ✅ **پروفایل‌های مستقل (پروفایل ۱، ۲، ۳ …)**: هر اشتراک سرورها و سرور انتخابی خودش را دارد
- ✅ ورود لینک Subscription (لیست ساده، Base64، یا JSON به سبک v2rayN)
- ✅ **افزودن لینک مستقیم سرور** (vless / vmess / trojan / ss / socks) بدون نیاز به اشتراک
- ✅ اسکن QR با دوربین
- ✅ بروزرسانی اشتراک + تست پینگ خودکار + مرتب‌سازی از کمترین پینگ
- ✅ **بهینه‌سازی مصرف اینترنت**: `gzip` + `ETag`/`Last-Modified` برای اشتراک‌ها (اگر تغییر نکرده باشد فقط پاسخ 304 دریافت می‌شود و فایل دوباره دانلود نمی‌شود)
- ✅ **بهینه‌سازی مصرف باتری**: آمار هر ۲ ثانیه، توقف بازسازی اعلان هنگام خاموش بودن صفحه و کاهش پایش داده در حالت خواب صفحه
- ✅ **اشتراک‌گذاری پروفایل** با لینک و **QR Code** (کپی یا ارسال به اپ‌های دیگر)

### اتوماسیون و شبکه
- ✅ **Split tunneling**: انتخاب اپ‌هایی که نباید از VPN عبور کنند (مثل همراه بانک)
- ✅ **روشن شدن خودکار VPN با باز شدن اپ‌های انتخابی** (نیاز به فعال‌کردن سرویس Accessibility)
- ✅ **اتصال خودکار بعد از روشن شدن گوشی**
- ✅ **قطع اتصال هنگام قفل شدن صفحه**
- ✅ **اشتراک VPN روی هات‌اسپات (بدون روت)** به‌صورت پروکسی محلی روی پورت `10809` + راهنمای کامل اتصال دستگاه‌ها

### رابط کاربری
- ✅ **صفحه‌ی اول با انیمیشن ورود لوگو** به وسط صفحه
- ✅ **تم شیشه‌ای در همه‌ی صفحه‌ها** + حالت تاریک/روشن
- ✅ **کارت پرمصرف‌ترین اپ‌ها در ۲۴ ساعت گذشته** + نمایش لحظه‌ای اپی که دارد مصرف می‌کند
- ✅ **اعلان غنی**: مدت اتصال، سرعت لحظه‌ای و حجم کل
- ✅ **آیکن اختصاصی اپ در نوار وضعیت** کنار آیکن اینترنت
- ✅ **رابط کاربری چندزبانه**: فارسی، English، Deutsch (با تغییر خودکار جهت‌چیدمان RTL/LTR)
- ✅ **به‌روزرسانی درون‌برنامه از GitHub**: بررسی نسخه، دانلود، بررسی SHA-256 و اجرای نصب‌کننده
- ✅ **کانال اعلان و فرمان بدون حساب کاربری**: هر نصب یک شناسه‌ی تصادفی می‌سازد و فقط پلتفرم/نسخه/زبان را می‌فرستد تا پیام‌ها و فرمان‌های اضطراری (به‌روزرسانی اجباری، قطع اتصال) را بگیرد؛ اگر این سرور در دسترس نباشد، اپ بدون تغییر عادی کار می‌کند

> ⚠️ پلاگین‌های Shadowsocks (v2ray-plugin و …) پشتیبانی نمی‌شوند و این لینک‌ها موقع ورود رد می‌شوند.
> پروتکل‌های Hysteria2 / TUIC / WireGuard در هسته‌ی Xray وجود ندارند؛ اگر اشتراکی فقط شامل این‌ها باشد، پیام مشخص نمایش داده می‌شود.

## 🧱 معماری

```
اپ‌ها ─► TUN (VpnService) ─► hev-socks5-tunnel ─► SOCKS 127.0.0.1:10808 ─► Xray-core ─► سرور
```

- `SchnellVpnService.kt` — VpnService، foreground service، چرخه‌ی اتصال، تست تونل و آمار
- `XrayConfigBuilder.kt` — تبدیل لینک/JSON به کانفیگ Xray
- `SubscriptionFetcher.kt` — دانلود و پارس Subscription
- `TunnelProbe.kt` — بررسی واقعی عبور دیتا از تونل
- `NetworkUtils.kt` — بررسی اینترنت، IP محلی و وضعیت Accessibility
- `HevBridge.kt` + `hev/htproxy/TProxyService.kt` — پل JNI به hev-socks5-tunnel
- `ProfileStore.kt` / `ServerProfile.kt` — ذخیره‌ی پروفایل‌های مستقل
- `AppsScreen.kt` / `TriggerAccessibilityService.kt` — مدیریت اپ‌ها و روشن‌کردن خودکار
- `ShareDialog.kt` / `HotspotInfoDialog.kt` — اشتراک‌گذاری QR و راهنمای هات‌اسپات
- `PingTester.kt`, `ProfileManager.kt`, `VpnStatus.kt`, `MainActivity.kt`

نکات مهم طراحی (برای جلوگیری از باگ‌های قبلی):

1. کلاس JNI باید دقیقاً `hev.htproxy.TProxyService` با امضاهای `(String,Int):Boolean`، `():Boolean`، `():Boolean`، `():LongArray` باشد؛ هر ناهم‌خوانی یعنی SIGABRT موقع لود.
2. خود اپ با `addDisallowedApplication` از VPN مستثنی شده، وگرنه ترافیک Xray به TUN برمی‌گردد (حلقه).
3. `startForegroundService` حتماً باید با `startForeground` جواب داده شود.
4. Xray فقط SOCKS محلی باز می‌کند (`startLoop(config, 0)`)؛ TUN فقط دست hev است.
5. `hev-socks5-tunnel` روی یک commit ثابت (`HEV_REF` در workflow) پین شده.
6. بعد از اتصال، `TunnelProbe` از طریق SOCKS یک درخواست واقعی می‌فرستد؛ فقط در صورت موفقیت وضعیت «متصل» می‌شود.

## 🚀 ساخت و تست

### Build ابری (GitHub Actions)

با هر push یا PR، workflow اول **تست‌های واحد** را اجرا می‌کند، بعد APK را می‌سازد و وجود `libhev-socks5-tunnel.so` و `libgojni.so` داخل APK را چک می‌کند.
APK از بخش **Artifacts** همان run یا از **Releases** قابل دانلود است.

### Build محلی

```
git clone https://github.com/A-z-exe/SchnellVPN.git
cd SchnellVPN
# libv2ray.aar را در app/libs/ و hev-socks5-tunnel را در app/src/main/jni/ بگذار (مثل workflow)
./gradlew testGithubDebugUnitTest testPlayDebugUnitTest assembleGithubDebug
```

### نسخه‌های فروشگاه (گوگل‌پلی و مایکروسافت استور)

پروژه دو فلیور اندروید دارد:

- **`github`** — همان APKهای مستقیم گیت‌هاب با آپدیتر درون‌برنامه‌ای، خرید اشتراک و روشن‌شدن خودکار با باز شدن اپ‌ها:
  `./gradlew assembleGithubRelease`
- **`play`** — بستهٔ رسمی **AAB** برای گوگل‌پلی؛ به‌روزرسانی با Play In-App Updates، بدون `REQUEST_INSTALL_PACKAGES`، بدون سرویس Accessibility و بدون دکمهٔ خرید بیرونی:
  `./gradlew bundlePlayRelease`

برای ویندوز، بستهٔ **MSIX** مایکروسافت استور با `windows/build-msix.ps1` ساخته می‌شود و جاب `msix` در ورک‌فلو ویندوز آن را به ریلیز می‌چسباند. نسخهٔ بسته‌بندی‌شده (Store) آپدیتر گیت‌هاب و دکمهٔ خرید اشتراک را غیرفعال می‌کند؛ نسخهٔ پرتابل `SchnellVPN.exe` دست‌نخورده می‌ماند.

راهنمای کامل ارسال، متن‌های فروشگاه و چک‌لیست‌ها: [`STORE.md`](STORE.md) · متن‌های پلی: [`store/play/`](store/play/) · سیاست حریم خصوصی عمومی: <https://a-z-exe.github.io/SchnellVPN/privacy.html>

## 🔐 تنظیم سرورها

لینک Subscription یا لینک مستقیم سرور را در صفحه‌ی ورود وارد کن. لینک‌های `http://` نیز پشتیبانی می‌شوند (برای سازگاری با اشتراک‌های قدیمی)؛ با این حال استفاده از `https://` امن‌تر است.

## ❓ سوالات متداول (FAQ)

**SchnellVPN چیست؟** یک کلاینت VPN متن‌باز برای اندروید است که با Kotlin، Jetpack Compose و Xray-core ساخته شده و از VLESS (Reality)، VMess، Trojan و Shadowsocks پشتیبانی می‌کند.

**آیا رایگان است؟** بله، سورس‌کد روی GitHub عمومی است و APK از بخش Releases رایگان دانلود می‌شود.

**چه پروتکل‌هایی پشتیبانی می‌شوند؟** VLESS (Reality / WS / gRPC / HTTPUpgrade / XHTTP)، VMess، Trojan و Shadowsocks.

**آیا به Google Play Services نیاز دارد؟** نه؛ اسکن QR به‌صورت آفلاین با ZXing انجام می‌شود.

**روی اندروید ۱۶ و ۱۷ نصب می‌شود؟** بله؛ از اندروید ۸ تا آخرین نسخه بدون مشکل نصب می‌شود. برای گوشی معمولی فایل `*-arm64-v8a.apk`، برای گوشی‌های ۳۲ بیتی قدیمی `*-armeabi-v7a.apk` و برای شبیه‌ساز `*-x86_64.apk` را نصب کن؛ کتابخانه‌های نیتیو با پشتیبانی صفحه‌ی حافظه‌ی ۱۶ کیلوبایتی (الزام اندروید ۱۵ به بعد) ساخته شده‌اند و به‌روزرسانی درون‌برنامه خودش APK مناسب گوشی را انتخاب می‌کند.

**اشتراک روی هات‌اسپات روت می‌خواهد؟** نه. یک پروکسی HTTP محلی روی پورت `10809` اجرا می‌شود و دستگاه‌ها باید پروکسی را دستی تنظیم کنند. اشتراک شفاف بدون روت در اندروید ممکن نیست.

**چه اطلاعاتی به سرور پروژه می‌رود؟** هیچ حساب یا اطلاعات شخصی. هر نصب یک شناسه‌ی تصادفی (`install_id`) می‌سازد و همراه پلتفرم/نسخه/زبان یک‌بار پس از باز شدن به سرور اعلان پروژه می‌فرستد تا پیام‌ها و فرمان‌های اضطراری دریافت شوند؛ در دسترس نبودن این سرور هیچ اثری روی اتصال ندارد.

**اینترنت گوشی خاموش باشد چه می‌شود؟** اپ اجازه‌ی اتصال نمی‌دهد و پینگ الکی نشان نمی‌دهد؛ درستی مسیر هم بعد از اتصال با یک درخواست واقعی از داخل تونل بررسی می‌شود.

## 📚 مستندات

- [حریم خصوصی / Privacy Policy](PRIVACY.md) — چه داده‌ای (اگر باشد) جمع‌آوری می‌شود، کانال اعلان و فرمان، و سیاست نگهداری داده. نسخهٔ عمومی: <https://a-z-exe.github.io/SchnellVPN/privacy.html>
- [انتشار در فروشگاه‌ها / STORE.md](STORE.md) — ساخت و ارسال نسخهٔ گوگل‌پلی (AAB) و مایکروسافت استور (MSIX)، چک‌لیست‌ها و تفاوت نسخه‌ها.
- [امنیت / Security Policy](SECURITY.md) — نحوه‌ی گزارش نقاط ضعف، یکپارچگی به‌روزرسانی (SHA-256) و مرزهای امنیتی.
- [مشارکت / Contributing](CONTRIBUTING.md) — ارسال pull request، CI، و قواعد کد.

## 📄 مجوز

خودِ SchnellVPN تحت مجوز **MIT** منتشر شده است؛ متن کامل در فایل [`LICENSE`](LICENSE).

کتابخانه‌ی `AndroidLibXrayLite` تحت LGPL-3.0، `hev-socks5-tunnel` تحت MIT و Xray-core تحت MPL-2.0 منتشر شده‌اند؛ جزئیات در ریپوهای اصلی‌شان.

## ⚠️ هشدار مسئولیت

استفاده از این اپ باید مطابق قوانین کشور محل استفاده‌ی کاربر باشد. توسعه‌دهنده مسئولیتی در قبال نحوه‌ی استفاده‌ی کاربران نهایی ندارد.
