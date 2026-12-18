# Agent workflow for this repo

These rules are mandatory for every change in this repository.

## 1. Local first, GitHub second

Before any `git commit`, `git push`, or tag:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1
```

If it exits non-zero, fix the problem and run it again. Never push a red build.
This gate runs the desktop pytest suite and the Android `testDebugUnitTest`
(which compiles the app), so Kotlin compile errors and test failures are caught
locally instead of burning a CI round.

On a version bump or before tagging, also check version sync:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1 -Version 1.7.22
```

## 2. What local verification does and does not cover

- Covered: Python/desktop tests, Kotlin compilation, Android JVM unit tests,
  version sync (desktop `__version__` == Android `versionName`).
- Not covered: signed release builds, NDK/native packaging, PyInstaller,
  Windows 7 build, Linux `.deb`/`.AppImage`. Those are CI-only; CI is the
  authoritative environment for release artifacts.

## 3. Releases

- One version number for every platform. On a tag, CI enforces that
  `schnellvpn/__init__.py` and `app/build.gradle.kts` both equal the tag.
- Release only by pushing a `vX.Y.Z` tag; never claim a release is done until
  the tag workflow is green and every expected asset is attached.
- If a tag was pushed but its release was never created, it is safe to fix the
  commit and move that tag. If a release was already published, bump to a new
  version instead of rewriting the published tag.
- Report failures as failures. A green main run does not prove the tag/release
  run is green; check the tag run explicitly.

## 4. Test execution details

- `tests/conftest.py` exits the pytest process right after the session summary on
  Windows (and on Linux CI) to avoid a PySide6/Qt teardown crash (`0xC0000005`)
  that can happen after every test has already passed. Keep that guard in place.
- An Android "Unit tests" failure in CI is usually a compile error, not an
  assertion failure. Check the failing log before changing test logic.
- Theming is inline QSS in `schnellvpn/ui/theme.py`; do not add `.qss` files.
