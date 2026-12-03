# مشارکت در توسعه (Contributing) — SchnellVPN

آخرین به‌روزرسانی: ۳۰ آبان ۱۴۰۵ (۲۰۲۶-۱۱-۳۰)

مشارکت شما خوش‌آمد است. SchnellVPN برای سه پلتفرم (اندروید، ویندوز، لینوکس) ساخته شده و می‌خواهیم کد پایدار، آزمایش‌پذیر و خوانا بماند.

## ۱. قبل از هر چیز

- [README.md](README.md) و [PRIVACY.md](PRIVACY.md) و [SECURITY.md](SECURITY.md) را بخوانید.
- اگر ایده‌ی جدیدی دارید، ابتدا یک [Issue](https://github.com/A-z-exe/SchnellVPN/issues) باز کنید تا بحث شود، قبل از اینکه کد بنویسید.
- در مورد نقاط ضعف امنیتی به جای Issue عمومی از [Private Vulnerability Reporting](https://github.com/A-z-exe/SchnellVPN/security/advisories/new) استفاده کنید.

## ۲. چگونه کد ارسال کنید (Workflow)

۱. ریپو را Fork کنید.
۲. یک branch جدید از `main` بسازید، با نام توصیفی (مثل `fix/...` یا `feat/...`).
۳. تغییرات را در آن branch commit کنید.
۴. branch را به Fork خود push کنید و یک [Pull Request](https://github.com/A-z-exe/SchnellVPN/pulls) باز کنید.
۵. نگهدارنده (maintainer) تغییرات را بررسی می‌کند و پس از تایید CI، آن را merge می‌کند.

**هرگز مستقیماً به `main` push نکنید.** همه‌ی تغییرات باید از طریق PR و پس از تایید نگهدارنده به `main` اضافه شوند.

## ۳. تست‌ها و CI

هر push و هر PR این‌ها را اجرا می‌کند:

| workflow | چه می‌کند |
|----------|----------|
| `build.yml` (Android) | `testDebugUnitTest` و `assembleRelease`؛ چک کند `libhev-socks5-tunnel.so` و `libgojni.so` در APK باشند |
| `windows.yml` (Windows) | نصب وابستگی‌های Python، ساخت exe، تست واحد مشترک |
| `linux.yml` (Linux) | نصب Qt/runtimeها، `python -m pytest tests -q`، ساخت `.deb` و `.AppImage` |

تست‌های واحد Android روی CI اجرا می‌شوند چون محیط محلی Java/Android SDK/ Gradle ممکن است وجود نداشته باشد.

## ۴. پیام commit

از الگوهای زیر استفاده کنید:

- `fix: ...` — رفع باگ
- `feat: ...` — ویژگی جدید
- `test: ...` — اضافه کردن یا تغییر تست
- `docs: ...` — تغییر در مستندات

مثال: `fix: v1.7.0 - resolve ping colour regression`

## ۵. نرم‌افزارهای مورد نیاز برایBuild محلی

### Android
- Android Studio / Java SDK / Gradle
- `libv2ray.aar` در `app/libs/` و `hev-socks5-tunnel` در `app/src/main/jni/` (همان چیدمانی که workflow انجام می‌دهد)

دستور:
```
git clone https://github.com/A-z-exe/SchnellVPN.git
cd SchnellVPN
./gradlew testDebugUnitTest assembleDebug
```

### دسکتاپ (ویندوز / لینوکس)
- Python 3.10+
- PySide6، pytest، pyinstaller (همان `requirements.txt` در پوشه‌ی مربوطه)

دستور تست مشترک:
```
python -m pytest tests -q
```

## ۶.에서ーディها (Rules)

- هر ویژگی جدید باید با تست همراه باشد (Unit test برای shared client، Instrumented test برای Android وقتی امکان‌پذیر است).
- فایل‌های تولیدشده (build artifacts: `.exe`، `.apk`، `.deb`، `.AppImage`) به repository commit نمی‌شوند؛ فقط در GitHub Releases پیوست می‌شوند.
- string‌های قابل ترجمه را در فایل‌های localization نگه دارید و متن کد را به تنهایی تغییر ندهید.
- برای هر تغییر در UI، لطفاً screenshot یا توضیحی از نحوه‌ی کارکرد ویژگی جدید را در PR اضافه کنید.

## ۷. نکات امنیتی

- هرگز Symbolic link یا فایل ناشناخته‌ای را در workflowها اجرا نکنید.
- هر تغییر در `UpdateManager` یا `schnellvpn/core/updater.py` باید بررسی SHA-256 را حفظ کند (blind install ایجاد نکنید).
- هر تغییر در AdminClient / AdminClient.kt باید تنها چهار نوع فرمان معتبر را بپذیرد (fail-open).

## ۸. لایسنس

ساير کد SchnellVPN تحت مجوز **MIT** است. با مشارکت، شما موافقت می‌کنید کد خود را تحت همین مجوز ارائه دهید.

---

# Contributing — SchnellVPN
Last updated: 2026-11-30

Contributions are welcome. SchnellVPN targets three platforms (Android, Windows, Linux) and we want the code to stay stable, testable, and honest.

## 1. Before anything

- Read [README.md](README.md), [PRIVACY.md](PRIVACY.md), and [SECURITY.md](SECURITY.md).
- If you have a new idea, open an [Issue](https://github.com/A-z-exe/SchnellVPN/issues) to discuss it before writing code.
- For security vulnerabilities, do **not** open a public Issue — use [Private Vulnerability Reporting](https://github.com/A-z-exe/SchnellVPN/security/advisories/new).

## 2. How to submit code (Workflow)

1. Fork the repo.
2. Create a new branch from `main` with a descriptive name (e.g. `fix/...` or `feat/...`).
3. Commit your changes on that branch.
4. Push the branch to your fork and open a [Pull Request](https://github.com/A-z-exe/SchnellVPN/pulls).
5. The maintainer reviews it and merges after CI passes.

**Never push directly to `main`.** All changes must go through a PR and be approved by a maintainer before merging into `main`.

## 3. Tests and CI

Every push and every PR runs:

| Workflow | What it does |
|----------|--------------|
| `build.yml` (Android) | `testDebugUnitTest` + `assembleRelease`; checks `libhev-socks5-tunnel.so` and `libgojni.so` exist inside the APK |
| `windows.yml` (Windows) | Installs Python deps, builds `.exe`, runs shared unit tests |
| `linux.yml` (Linux) | Installs Qt/runtime libs, runs `python -m pytest tests -q`, builds `.deb` and `.AppImage` |

Android unit tests run on CI because a local Java/Android SDK/Gradle toolchain may not be available.

## 4. Commit messages

Use these prefixes:

- `fix: ...` — bug fix
- `feat: ...` — new feature
- `test: ...` — add or change tests
- `docs: ...` — documentation changes

Example: `fix: v1.7.0 - resolve ping colour regression`

## 5. Local build requirements

### Android

- Android Studio / Java SDK / Gradle
- `libv2ray.aar` in `app/libs/` and `hev-socks5-tunnel` in `app/src/main/jni/` (same layout the workflow uses)

```
git clone https://github.com/A-z-exe/SchnellVPN.git
cd SchnellVPN
./gradlew testDebugUnitTest assembleDebug
```

### Desktop (Windows / Linux)

- Python 3.10+
- PySide6, pytest, pyinstaller (same `requirements.txt` in the relevant folder)

Shared unit tests:

```
python -m pytest tests -q
```

## 6. Rules

- Every new feature should ship with tests (unit tests for the shared client; instrumented tests for Android when possible).
- Build artifacts (`.exe`, `.apk`, `.deb`, `.AppImage`) are never committed to the repo — they are only attached to GitHub Releases.
- Keep translatable strings in the localization files; don't change only the code text.
- For any UI change, please add a screenshot or description of how the new feature works in the PR.

## 7. Security notes

- Never execute symlinked or unknown files in workflows.
- Any change to `UpdateManager` / `schnellvpn/core/updater.py` must keep the SHA-256 check — never introduce a blind install.
- Any change to AdminClient / AdminClient.kt must accept only the four valid command kinds (fail-open behavior).

## 8. License

All SchnellVPN code is distributed under the **MIT** license. By contributing you agree to license your contribution under the same terms.
