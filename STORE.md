# انتشار SchnellVPN در فروشگاه‌ها (Google Play + Microsoft Store)

این سند توضیح می‌دهد نسخهٔ ۱.۷.۲۷ چه چیزهایی را برای فروشگاه‌ها آماده کرده، چه تفاوتی بین نسخهٔ گیت‌هاب و نسخه‌های فروشگاه هست، و برای ارسال به Play Console و Partner Center چه کارهایی باید انجام شود.

> **مهم:** ساخت بسته‌ها (AAB و MSIX) خودکار است، اما ارسال به فروشگاه نیاز به حساب توسعه‌دهنده، تأیید هویت، پرداخت هزینهٔ حساب و تکمیل فرم‌های کنسول دارد که فقط با حساب خودتان انجام می‌شود.

---

## ۱. خروجی‌های هر ریلیز

با هر تگ `v*` (مثلاً `v1.7.27`) این فایل‌ها ساخته و به ریلیز گیت‌هاب ضمیمه می‌شوند:

| فایل | برای | توضیح |
| --- | --- | --- |
| `SchnellVPN-<v>-arm64-v8a.apk` و بقیهٔ ABIها | گیت‌هاب (اندروید) | نسخهٔ کامل با آپدیتر گیت‌هاب و دکمهٔ خرید |
| `SchnellVPN-<v>-play.aab` | **گوگل‌پلی** | بستهٔ رسمی AAB برای آپلود در Play Console |
| `SchnellVPN-<v>-Setup.exe` | گیت‌هاب (ویندوز ۱۰/۱۱) | نصب‌کنندهٔ NSIS (نصب per-user در `%LOCALAPPDATA%\Programs\SchnellVPN` با میان‌بر و حذف‌کننده؛ به‌روزرسانی داخلی بدون دسترسی ادمین) |
| `SchnellVPN.exe` | گیت‌هاب (ویندوز ۱۰/۱۱) | نسخهٔ پرتابل کامل |
| `SchnellVPN-<v>.msix` | **مایکروسافت استور** | بستهٔ x64 برای آپلود در Partner Center |
| `SchnellVPN-Win7.exe` | گیت‌هاب (ویندوز ۷/۸/۸.۱) | فقط گیت‌هاب؛ استور ویندوز ۷ را نمی‌پذیرد |

فایل‌های `SHA256SUMS-Android.txt` (شامل APKها و AAB)، `SHA256SUMS.txt` (نسخهٔ پرتابل)، `SHA256SUMS-Setup.txt` (نصب‌کننده) و `SHA256SUMS-Msix.txt` هم منتشر می‌شوند.

---

## ۲. تفاوت نسخه‌ها

| ویژگی | گیت‌هاب (`github`) | گوگل‌پلی (`play`) | مایکروسافت استور (MSIX) |
| --- | --- | --- | --- |
| آپدیتر داخلی از گیت‌هاب | ✅ | ❌ (Play In-App Updates) | ❌ (به‌روزرسانی از استور) |
| مجوز `REQUEST_INSTALL_PACKAGES` | ✅ | ❌ حذف شده | — |
| روشن‌شدن خودکار با باز شدن اپ‌ها (Accessibility) | ✅ | ❌ حذف شده | — |
| دکمه‌های «خرید اشتراک» (checkout وب / تلگرام) | ✅ | ❌ پنهان | ❌ پنهان |
| Split Tunneling | ✅ | ✅ | — |
| VPN، پروفایل‌ها، QR، اتصال هوشمند، آقای شبکه، هات‌اسپات | ✅ | ✅ | ✅ |
| TUN (نیاز به دسترسی ادمین در ویندوز) | ✅ | — | پروکسی سیستم ✅؛ TUN فقط با اجرای ادمین |

نسخهٔ گیت‌هاب هیچ تغییری از نظر امکانات نکرده است.

---

## ۳. گوگل‌پلی — کارهای لازم

### ۳.۱. ساخت و آپلود
1. حساب **Google Play Console** بسازید (هزینهٔ یک‌بارهٔ ۲۵ دلار + تأیید هویت).
2. در Play Console یک اپ جدید با نام `SchnellVPN` و package name `com.schnellvpn.app` بسازید.
3. در بخش **App bundle explorer / Production** فایل `SchnellVPN-<v>-play.aab` را از صفحهٔ ریلیز گیت‌هاب (یا Artifacts ورک‌فلو) آپلود کنید.
4. **Play App Signing** را فعال کنید (کلید upload همان کلید ریلیز فعلی است؛ کلید امضا را در Play نگه دارید).
5. هر بار که نسخهٔ جدید می‌سازید `versionCode` و `versionName` باید افزایش پیدا کنند (`app/build.gradle.kts`).

> نکته: `versionCode` در نسخهٔ ۱.۷.۲۷ برابر `50` است. برای آپلود بعدی باید حداقل `51` شود.

### ۳.۲. اطلاعات فروشگاه (Store listing)
متن‌های آماده در `store/play/` قرار دارند:
- `listing-fa.md` (فارسی)
- `listing-en.md` (English)
- `listing-de.md` (Deutsch)

موارد گرافیکی که باید آماده کنید:
- آیکون ۵۱۲×۵۱۲ PNG (از `docs/icon.png` با اندازهٔ درست)
- Feature graphic 1024×500
- حداقل ۲ اسکرین‌شات گوشی (از صفحهٔ خانه و سرورها/تنظیمات)

### ۳.۳. Privacy Policy
آدرس عمومی:
`https://a-z-exe.github.io/SchnellVPN/privacy.html`

(فایل `docs/privacy.html` در همین ریپو است و با GitHub Pages منتشر می‌شود.)

### ۳.۴. Data safety (فرم ایمنی داده)
پاسخ‌های پیشنهادی بر اساس `PRIVACY.md`:

| سؤال | پاسخ |
| --- | --- |
| Does your app collect or share any of the required user data types? | **Yes** |
| Data type | **Device or other IDs** (`install_id` تصادفی) |
| Collected / Shared | Collected ✅ / Shared ❌ |
| Purpose | App functionality (کانال اعلان و فرمان) |
| Is data collection optional? | No (برای عملکرد کانال اعلان؛ بدون آن اپ کار می‌کند) |
| Is data encrypted in transit? | Yes (HTTPS) |
| Can users request deletion? | داده روی سرور نگهداری طولانی‌مدت نمی‌شود؛ `install_id` با حذف اپ پاک می‌شود |
| Location | **No** (کشور از هدر CDN محاسبه می‌شود؛ در فرم توضیح دهید) |
| App activity / Files / Messages / Contacts / Health / Financial / Photos / Audio / Calendar | **No** |
| Ads / analytics SDK | **No** |

> در فرم Data safety، توضیح شفاف دربارهٔ `install_id`، پلتفرم/نسخه/زبان و هدر `CF-IPCountry` بدهید. این داده‌ها به Worker پروژه (روی Cloudflare) ارسال می‌شوند.

### ۳.۵. App content و اعلان‌ها
- **VPN app declaration**: اپ از `VpnService` استاندارد اندروید استفاده می‌کند، هیچ ترافیکی را جمع‌آوری/ذخیره نمی‌کند و تبلیغات دستکاری نمی‌کند.
- **Ads**: No.
- **App access**: اپ حساب کاربری ندارد اما برای کار کردن به یک لینک اشتراک/کانفیگ نیاز دارد. در بخش «App access» توضیح دهید و یک **لینک تست معتبر** (یا روش دریافت آن) برای بازبین پلی قرار دهید.
- **Content rating**: فرم رده‌بندی سنی را پر کنید (معمولاً 3+ / همه سنین).
- **Target audience**: بزرگسالان/عمومی (نه کودکان).
- **مجوزهای حساس** (باید در Play Console اعلام و توجیه شوند):
  - `QUERY_ALL_PACKAGES`: برای نمایش لیست اپ‌ها در Split Tunneling و انتخاب اپ‌ها — بخش اصلی عملکرد VPN.
  - `PACKAGE_USAGE_STATS`: برای کارت «پرمصرف‌ترین اپ‌ها» (دسترسی ویژه که کاربر خودش فعال می‌کند).
  - `FOREGROUND_SERVICE_SYSTEM_EXEMPTED` + `FOREGROUND_SERVICE`: برای سرویس VPN در پیش‌زمینه.
  - `CAMERA`: اسکن QR (آفلاین با ZXing).
  - `POST_NOTIFICATIONS`، `RECEIVE_BOOT_COMPLETED`: اعلان وضعیت VPN و اتصال خودکار پس از بوت.
- مجوز `REQUEST_INSTALL_PACKAGES` و سرویس Accessibility در نسخهٔ Play **حذف شده‌اند** و نیازی به اعلام ندارند.

### ۳.۶. تست و انتشار
- ابتدا در **Internal testing** آپلود و نصب را تست کنید.
- برای حساب‌های شخصی جدید، پلی قبل از Production حداقل **۱۴ روز تست بسته با ۱۲ تستر** می‌خواهد.
- سپس Closed testing → Production.
- بعد از انتشار، نسخه‌های بعدی را از همین مسیر AAB آپلود کنید؛ کاربران پلی از طریق Play In-App Updates به‌روز می‌شوند.

---

## ۴. مایکروسافت استور — کارهای لازم

### ۴.۱. بستهٔ MSIX
ورک‌فلو `.github/workflows/windows.yml` جاب `msix` را اجرا می‌کند و `SchnellVPN-<v>.msix` را می‌سازد و به ریلیز می‌چسباند. ساخت محلی:

```powershell
powershell -File windows\build-msix.ps1 `
  -ExePath windows\dist\SchnellVPN.exe `
  -Version 1.7.27 `
  -IdentityName "<App identity Name>" `
  -Publisher "CN=<Publisher ID>" `
  -PublisherDisplayName "A-z-exe" `
  -OutputPath "dist\SchnellVPN-1.7.27.msix"
```

### ۴.۲. هویت اپ در Partner Center (مهم)
قبل از ارسال، در [Microsoft Partner Center](https://partner.microsoft.com/) یک اپ جدید بسازید و نام `SchnellVPN` را رزرو کنید. سپس از بخش **App identity** این سه مقدار را بردارید و در GitHub (Settings → Secrets and variables → Actions → **Variables**) تنظیم کنید:

| Variable | نمونه | توضیح |
| --- | --- | --- |
| `MSIX_IDENTITY_NAME` | `12345A-z-exe.SchnellVPN` | Name |
| `MSIX_PUBLISHER` | `CN=01234567-89ab-cdef-0123-456789abcdef` | Publisher (باید دقیقاً با گواهی/هویت مطابقت داشته باشد) |
| `MSIX_PUBLISHER_DISPLAY_NAME` | `A-z-exe` | Publisher display name |

اگر این مقادیر تنظیم نشوند، بستهٔ ساخته‌شده هویت پیش‌فرض آزمایشی (`SchnellVPN` / `CN=A-z-exe`) دارد و Partner Center آن را به‌عنوان بستهٔ همین اپ قبول نمی‌کند.

### ۴.۳. امضای بسته
- برای ارسال به Partner Center، بسته باید امضا شده باشد؛ **استور خودش بسته را با گواهی معتبر دوباره امضا می‌کند**.
- ورک‌فلو به‌صورت پیش‌فرض یک گواهی self-signed موقت هم‌نام با Publisher می‌سازد و بسته را با آن امضا می‌کند.
- اگر گواهی Code Signing خودتان را دارید، این Secrets را تنظیم کنید تا با آن امضا شود:
  - `MSIX_CERT_PFX_BASE64` — فایل PFX به Base64
  - `MSIX_CERT_PASSWORD` — رمز PFX
- نصب مستقیم (sideload) بستهٔ ساخته‌شده روی ویندوز فقط وقتی ممکن است که گواهی امضاکننده در سیستم مورد اعتماد باشد؛ برای همین نسخهٔ گیت‌هاب همچنان `SchnellVPN.exe` پرتابل را ارائه می‌دهد.

### ۴.۴. ارسال در Partner Center
1. حساب توسعه‌دهندهٔ **Microsoft Partner Center** (فردی حدود ۱۹ دلار یک‌بار) بسازید.
2. اپ جدید از نوع **MSIX / App package** با نام `SchnellVPN` بسازید.
3. فایل `SchnellVPN-<v>.msix` را از ریلیز گیت‌هاب آپلود کنید.
4. صفحهٔ Store listing: توضیحات (فارسی/انگلیسی/آلمانی از `store/play/listing-*.md` قابل استفاده است)، اسکرین‌شات‌های ۱۶:۹، آیکون، دسته‌بندی (Utilities / Security)، لینک حریم خصوصی `https://a-z-exe.github.io/SchnellVPN/privacy.html` و اطلاعات پشتیبانی.
5. **Age rating**، بازارها (حداقل ایران/آلمان/آمریکا یا همه)، قیمت‌گذاری (رایگان) و **Notes for certification** را پر کنید.
   - در Notes برای بازبین بنویسید: اپ برای اتصال به یک لینک اشتراک/کانفیگ نیاز دارد؛ نسخهٔ استور آپدیتر گیت‌هاب و خرید بیرونی را غیرفعال می‌کند؛ به‌روزرسانی‌ها از استور می‌آیند.
6. ارسال (Submit) و پیگیری وضعیت گواهی‌بندی.

> **محدودیت‌ها:** استور فقط ویندوز ۱۰ (نسخهٔ ۲۰۰۴ / build 19041) و ۱۱ را روی x64 می‌پذیرد. `SchnellVPN-Win7.exe` فقط در گیت‌هاب می‌ماند. TUN در ویندوز به دسترسی ادمین نیاز دارد؛ نسخهٔ استور با پروکسی سیستم بدون ادمین کار می‌کند.

---

## ۵. چه چیزهایی هنوز دست شماست؟

- [ ] ساخت حساب Google Play Console + پرداخت ۲۵ دلار + تأیید هویت
- [ ] ساخت حساب Microsoft Partner Center + پرداخت هزینهٔ ثبت‌نام + تأیید هویت
- [ ] رزرو نام اپ و کپی کردن سه مقدار App identity در GitHub Variables
- [ ] آماده‌سازی آیکون ۵۱۲×۵۱۲، Feature graphic و اسکرین‌شات‌ها
- [ ] آماده‌کردن یک لینک اشتراک تست برای بازبین‌های فروشگاه
- [ ] آپلود AAB در Play Console و MSIX در Partner Center و پر کردن فرم‌ها
- [ ] تست نسخهٔ نصب‌شده از فروشگاه روی دستگاه واقعی
