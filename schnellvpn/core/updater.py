"""In-app updates from GitHub Releases (check, verify, self-replace)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .runner import app_data_dir

RELEASES_URL = "https://api.github.com/repos/A-z-exe/SchnellVPN/releases?per_page=30"
RELEASE_PAGE = "https://github.com/A-z-exe/SchnellVPN/releases"
MAX_BYTES = 300 * 1024 * 1024
USER_AGENT = "SchnellVPN-Windows"

# progress(done_bytes, total_bytes); total is 0 when the server did not say.
Progress = Callable[[int, int], None]


@dataclass
class UpdateInfo:
    version: str
    tag: str
    url: str
    sha256: Optional[str]
    notes: str = ""
    size: int = 0
    sha256_url: Optional[str] = None
    asset_name: str = ""


class UpdateCancelled(RuntimeError):
    """Raised by download() when the user requests cancellation."""


def version_parts(text: str) -> tuple[int, ...]:
    match = re.match(r"^[vV]?(\d+(?:\.\d+)*)", (text or "").strip())
    if not match:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(remote: str, current: str) -> bool:
    remote_parts = version_parts(remote)
    current_parts = version_parts(current)
    if not remote_parts:
        return False
    for index in range(max(len(remote_parts), len(current_parts))):
        left = remote_parts[index] if index < len(remote_parts) else 0
        right = current_parts[index] if index < len(current_parts) else 0
        if left != right:
            return left > right
    return False


def legacy_build() -> bool:
    """Windows 7 builds ship PySide2 (Qt 5), so PySide6 is absent."""
    try:
        return importlib.util.find_spec("PySide6") is None
    except (ImportError, ValueError):
        return False


def _asset_kind(name: str) -> Optional[str]:
    lower = name.lower()
    if lower.endswith(".exe"):
        # Releases also ship "SchnellVPN-<version>-Setup.exe", an NSIS installer.
        # It sorts before the portable exe in the release asset list and must
        # never be self-installed as the app binary (the helper expects the
        # portable exe to start and write its boot marker, not an installer UI).
        if "setup" in lower:
            return None
        return "win7" if "win7" in lower else "win"
    if lower.endswith(".appimage"):
        return "linux"
    return None


def _platform() -> str:
    return sys.platform


def asset_for_build(release: dict) -> Optional[dict]:
    """Pick our own build: Linux AppImage, Win7 exe or the x64 exe."""
    if _platform().startswith("linux"):
        wanted = "linux"
    else:
        wanted = "win7" if legacy_build() else "win"
    for asset in release.get("assets") or []:
        if _asset_kind(str(asset.get("name") or "")) == wanted:
            return asset
    return None


ALLOWED_DOWNLOAD_HOSTS = (
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
)


def _trusted_download_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    return parsed.scheme == "https" and parsed.hostname in ALLOWED_DOWNLOAD_HOSTS


def _combined_sums_name(asset_name: str) -> str:
    lower = asset_name.lower()
    if lower.endswith(".exe"):
        return "SHA256SUMS-Win7.txt" if "win7" in lower else "SHA256SUMS.txt"
    if lower.endswith(".appimage"):
        return "SHA256SUMS-Linux.txt"
    return "SHA256SUMS.txt"


def _checksum_url(assets: list[dict], asset_name: str) -> Optional[str]:
    """Find a checksum asset that covers ``asset_name``.

    Prefer a per-file ``<name>.sha256``; otherwise use the combined
    ``SHA256SUMS*.txt`` file shipped with the release. The actual filename
    match happens when the checksum file is parsed.
    """
    wanted = _combined_sums_name(asset_name)
    by_name = {
        str(candidate.get("name") or ""): str(
            candidate.get("browser_download_url") or ""
        )
        for candidate in assets
    }
    for candidate_name in (asset_name + ".sha256", wanted, "SHA256SUMS.txt"):
        url = by_name.get(candidate_name)
        if url and _trusted_download_url(url):
            return url
    for candidate_name, url in by_name.items():
        if candidate_name.startswith("SHA256SUMS") and candidate_name.endswith(".txt"):
            if _trusted_download_url(url):
                return url
    return None


def pick_release(
    releases: list[dict], current: str, allow_same: bool = False
) -> Optional[UpdateInfo]:
    current_parts = version_parts(current)
    for release in releases:
        if release.get("draft"):
            continue
        asset = asset_for_build(release)
        if asset is None:
            continue
        tag = str(release.get("tag_name") or "")
        tag_parts = version_parts(tag)
        same = bool(tag_parts) and tag_parts == current_parts
        if not is_newer(tag, current) and not (allow_same and same):
            continue
        asset_name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        # Never follow an update link outside GitHub's release infrastructure.
        if not _trusted_download_url(url):
            continue
        digest = str(asset.get("digest") or "")
        if digest.lower().startswith("sha256:"):
            digest = digest[7:]
        sha256_url = _checksum_url(list(release.get("assets") or []), asset_name)
        return UpdateInfo(
            version=".".join(str(part) for part in version_parts(tag)),
            tag=tag,
            url=url,
            sha256=digest or None,
            notes=str(release.get("body") or ""),
            size=int(asset.get("size") or 0),
            sha256_url=sha256_url,
            asset_name=asset_name,
        )
    return None


def _short_reason(exc: BaseException) -> str:
    text = str(getattr(exc, "reason", exc))
    if "timed out" in text or "timeout" in text:
        return "timed out"
    if "getaddrinfo" in text:
        return "DNS lookup failed"
    return text.splitlines()[0]


def _open(request: urllib.request.Request, timeout: float):
    """Open a URL through the system proxy first, then directly.

    GitHub can be slow or unreachable on a direct connection here; when the
    VPN client has set the system proxy the update should use that tunnel.
    `timeout` is a total budget across both attempts, so an unreachable proxy
    cannot double the wait.
    """
    error: Optional[Exception] = None
    deadline = time.monotonic() + timeout
    for opener in (
        urllib.request.build_opener(),
        urllib.request.build_opener(urllib.request.ProxyHandler({})),
    ):
        left = deadline - time.monotonic()
        if left <= 0.1:
            break
        try:
            return opener.open(request, timeout=left)
        except (urllib.error.URLError, OSError) as exc:
            error = exc
    if error is None:
        error = urllib.error.URLError("timed out")
    raise error  # type: ignore[misc]


def check(
    current_version: str, timeout: float = 4.0, allow_same: bool = False
) -> Optional[UpdateInfo]:
    """Newest Windows release newer than `current_version`, else None.

    With ``allow_same`` the matching release tag also counts, so an update
    notice can reinstall a refreshed build without bumping the version.
    """
    request = urllib.request.Request(
        RELEASES_URL,
        headers={
            "User-Agent": f"{USER_AGENT}/{current_version}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with _open(request, timeout) as response:
            payload = response.read(4 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub API: HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GitHub unreachable: {_short_reason(exc)}") from exc
    try:
        releases = json.loads(payload.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise RuntimeError("bad release list") from exc
    if not isinstance(releases, list):
        raise RuntimeError("bad release list")
    info = pick_release(releases, current_version, allow_same=allow_same)
    if info is not None and not info.url:
        return None
    return info


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(
    info: UpdateInfo,
    target_dir: Optional[Path] = None,
    progress: Optional[Progress] = None,
    cancel: Optional[Callable[[], bool]] = None,
) -> Path:
    """Fetch the update to a .part file, verify it, then publish it.

    A dropped connection never loses what was already downloaded: the next
    attempt asks for the remaining bytes with an HTTP Range header and appends
    them to the .part file (GitHub's release CDN supports ranges). Servers that
    ignore the range restart the file instead of corrupting it.

    The final name only appears once the file is complete and verified, so an
    installer helper can never pick up a half-written exe. `progress` is called
    with (done, total) while bytes arrive so the UI can show a percentage.

    `cancel` (when given) is polled between chunks; returning True aborts the
    download with `UpdateCancelled` while leaving the `.part` file in place so
    the next attempt can resume. `info.sha256_url`, if present, is fetched
    once at the start so a published checksum asset can still be validated
    even though GitHub's release API does not expose a digest.
    """
    target_dir = Path(target_dir or app_data_dir() / "updates")
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"SchnellVPN-{info.version}.exe"
    part = target.with_name(target.name + ".part")
    # Reject non-HTTPS remote links; local file:// payloads are only used by
    # tests and never come from the GitHub release API.
    scheme = urllib.parse.urlparse(info.url).scheme.lower()
    if scheme not in ("https", "file"):
        raise RuntimeError("update link is not HTTPS")
    # Fetch the published checksum asset when GitHub's API did not expose a
    # digest (older releases); newer releases usually carry a sha256 digest.
    if not info.sha256 and getattr(info, "sha256_url", None):
        try:
            fetched = _fetch_sha256(info.sha256_url, getattr(info, "asset_name", ""))
            if fetched:
                info.sha256 = fetched
        except Exception:  # noqa: BLE001 - _verify fails closed below
            pass
    error: Optional[Exception] = None
    for attempt in range(4):
        if cancel is not None and cancel():
            raise UpdateCancelled()
        if attempt:
            time.sleep(2)
        offset = part.stat().st_size if part.is_file() else 0
        if offset and info.size and offset > info.size:
            part.unlink(missing_ok=True)
            offset = 0
        if offset and info.size and offset == info.size:
            try:
                _verify(info, part)
            except RuntimeError:
                part.unlink(missing_ok=True)
                offset = 0
            else:
                part.replace(target)
                _clear_zone_marker(target)
                _report(progress, offset, offset)
                return target
        headers = {"User-Agent": f"{USER_AGENT}/{info.version}"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        request = urllib.request.Request(info.url, headers=headers)
        try:
            _fetch(request, part, offset, progress, info.size, cancel)
            _verify(info, part)
        except UpdateCancelled:
            raise
        except urllib.error.HTTPError as exc:
            if exc.code == 416:
                # The .part file no longer matches the remote file; start clean.
                part.unlink(missing_ok=True)
                error = RuntimeError("range not satisfiable")
                continue
            part.unlink(missing_ok=True)
            raise RuntimeError(f"HTTP {exc.code}") from exc
        except RuntimeError as exc:
            message = str(exc)
            if message in (
                "update file is too large",
                "update is not a Windows program",
                "missing checksum",
            ):
                part.unlink(missing_ok=True)
                raise
            if message == "checksum mismatch":
                part.unlink(missing_ok=True)
            # "incomplete download" keeps the .part file so the next attempt resumes.
            error = exc
            continue
        except (urllib.error.URLError, OSError) as exc:
            error = exc
            continue
        part.replace(target)
        _clear_zone_marker(target)
        _report(progress, target.stat().st_size, info.size or target.stat().st_size)
        return target
    raise RuntimeError(f"network error: {_short_reason(error)}")


def _report(progress: Optional[Progress], done: int, total: int) -> None:
    if progress is None:
        return
    try:
        progress(max(0, int(done)), max(0, int(total or 0)))
    except Exception:  # noqa: BLE001 - a UI callback must never break the download
        pass


def _clear_zone_marker(target: Path) -> None:
    try:
        # A "mark of the web" makes antivirus scan the fresh exe on first start,
        # which can race PyInstaller's temp extraction ("python312.dll missing").
        os.remove(str(target) + ":Zone.Identifier")
    except OSError:
        pass


def _fetch(
    request: urllib.request.Request,
    part: Path,
    offset: int = 0,
    progress: Optional[Progress] = None,
    total: int = 0,
    cancel: Optional[Callable[[], bool]] = None,
) -> None:
    with _open(request, 30) as response:
        status = int(getattr(response, "status", 0) or 0)
        if offset and status != 206:
            # The server ignored the Range header and sent the whole file.
            offset = 0
        mode = "ab" if offset else "wb"
        with part.open(mode) as out:
            done = offset
            last_report = 0.0
            _report(progress, done, total)
            while True:
                if cancel is not None and cancel():
                    raise UpdateCancelled()
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_BYTES:
                    raise RuntimeError("update file is too large")
                out.write(chunk)
                out.flush()
                now = time.monotonic()
                if now - last_report >= 0.2:
                    _report(progress, done, total)
                    last_report = now
            _report(progress, done, total)


def _fetch_sha256(url: str, asset_name: str = "") -> Optional[str]:
    """Fetch a checksum asset and return the digest for ``asset_name``.

    Supports both a single-hash ``<file>.sha256`` file and combined
    ``SHA256SUMS*.txt`` files (``<hex>  <filename>`` per line). When
    ``asset_name`` is given, only a line naming that file is accepted.
    """
    try:
        with _open(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), 10) as response:
            text = response.read(64 * 1024).decode("ascii", "replace").strip()
    except (urllib.error.URLError, OSError, ValueError):
        return None
    wanted = Path(asset_name).name.lower() if asset_name else ""
    if wanted:
        for line in text.splitlines():
            match = re.match(r"^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
            if match and Path(match.group(2)).name.lower() == wanted:
                return match.group(1)
        # A per-file checksum asset may contain only the bare hash.
        stripped = text.strip()
        if re.fullmatch(r"[0-9a-fA-F]{64}", stripped):
            return stripped
        return None
    # Backwards-compatible behaviour for a single-hash file.
    match = re.search(r"\b([0-9a-fA-F]{64})\b", text)
    return match.group(1) if match else None


def _verify(info: UpdateInfo, part: Path) -> None:
    size = part.stat().st_size
    if info.size and size != info.size:
        raise RuntimeError(f"incomplete download ({size} of {info.size} bytes)")
    if not info.sha256:
        raise RuntimeError("missing checksum")
    if sha256_of(part).lower() != info.sha256.lower():
        raise RuntimeError("checksum mismatch")
    with part.open("rb") as handle:
        if handle.read(2) != b"MZ":
            raise RuntimeError("update is not a Windows program")


def can_self_install() -> bool:
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def is_store_packaged() -> bool:
    """True when running from an MSIX/APPX package (Microsoft Store build).

    Store policy requires updates to come from the Store and forbids selling
    digital subscriptions through an external checkout inside the app, so the
    packaged build hides the buy button and never runs the GitHub updater.
    The portable GitHub exe is not packaged and keeps both features.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        length = ctypes.c_uint32(0)
        # APPMODEL_ERROR_NO_PACKAGE == 15700 when there is no package identity.
        rc = ctypes.windll.kernel32.GetCurrentPackageFullName(
            ctypes.byref(length), None
        )
        return rc != 15700
    except Exception:
        return False


def boot_marker(version: str) -> Path:
    """File the freshly started build touches once Qt is up."""
    return Path(tempfile.gettempdir()) / f"schnellvpn-boot-{version or 'any'}.ok"


HELPER_LOCK_MINUTES = 10
HELPER_START_SECONDS = 20.0
LOCK_NAME = "schnellvpn-update.lock"


def _powershell_path() -> str:
    """Full path to Windows PowerShell.

    `powershell.exe` alone depends on PATH, which antivirus/group policy or a
    stripped service environment can change; the absolute path is what a
    released build can rely on. Both Win7 and Win11 keep it there.
    """
    root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
    candidate = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if candidate.is_file():
        return str(candidate)
    return "powershell.exe"


def _pid_alive(pid: int) -> bool:
    """Is this PID still running?

    On Windows `os.kill(pid, 0)` is not a liveness check (Python maps it to
    TerminateProcess), so query the exit code through kernel32 instead.
    """
    if pid <= 4:
        return False
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    try:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        k32.CloseHandle.argtypes = (ctypes.c_void_p,)
        k32.GetExitCodeProcess.restype = wintypes.BOOL
        k32.GetExitCodeProcess.argtypes = (
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.DWORD),
        )
        handle = k32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            if not k32.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            k32.CloseHandle(ctypes.c_void_p(handle))
    except (AttributeError, OSError, ValueError):
        return False


def _lock_owner(lock: Path) -> int:
    try:
        raw = lock.read_bytes()
    except OSError:
        return 0
    # PowerShell 5.1 writes a mix of ANSI and UTF-16 depending on the cmdlet;
    # strip NULs so a UTF-16 PID is still recognised as a live owner.
    text = raw.decode("utf-8-sig", errors="ignore").replace("\x00", "").strip()
    first = text.splitlines()[0].strip() if text else ""
    return int(first) if first.isdigit() else 0


def _prepare_lock(lock: Path) -> bool:
    """True when a live helper already owns the lock.

    Older builds only checked the lock's age, so a helper that died before
    removing it made every retry exit silently for ten minutes - the user then
    saw "the update helper did not start" with the app still on the old
    version. A lock whose owner is gone is now removed instead of blocking.
    """
    if not lock.exists():
        return False
    owner = _lock_owner(lock)
    try:
        age = time.time() - lock.stat().st_mtime
    except OSError:
        age = HELPER_LOCK_MINUTES * 60 + 1
    if owner and _pid_alive(owner) and age < HELPER_LOCK_MINUTES * 60:
        return True
    lock.unlink(missing_ok=True)
    return False


def _prune_helper_scripts(current: Path) -> None:
    """Remove day-old helper scripts a failed launch left in %TEMP%."""
    try:
        for old in current.parent.glob("schnellvpn-update-*.ps1"):
            if old == current:
                continue
            try:
                if time.time() - old.stat().st_mtime > 24 * 3600:
                    old.unlink(missing_ok=True)
            except OSError:
                pass
    except OSError:
        pass


def _ps(text: object) -> str:
    """Quote a value for PowerShell with single quotes."""
    return "'" + str(text).replace("'", "''") + "'"


# Variables a PyInstaller onefile child inherits from the running build. If the
# replacement exe starts with them still pointing at the old archive, its
# bootloader treats itself as a child of that archive, skips extraction and
# exits before the window (and the boot marker) exists - every in-app update
# rolled back. PYINSTALLER_RESET_ENVIRONMENT tells PyInstaller 6.10+ to ignore
# them; removing them also covers the older 5.x `_MEIPASS2` bootloader.
_PYINSTALLER_ENV_VARS = (
    "_PYI_APPLICATION_HOME_DIR",
    "_PYI_ARCHIVE_FILE",
    "_PYI_PARENT_PROCESS_LEVEL",
    "_PYI_SPLASH_IPC",
    "_MEIPASS2",
)


def _clean_env() -> dict[str, str]:
    """Return an environment safe for launching the update helper/new build."""
    env = dict(os.environ)
    for key in list(env):
        upper = key.upper()
        if upper.startswith("_PYI_") or upper == "_MEIPASS2":
            env.pop(key, None)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def _helper_script(
    target: Path,
    update_path: Path,
    backup: Path,
    marker: Path,
    lock: Path,
    log_path: Path,
    version: str,
    old_pid: int = 0,
    old_parent_pid: int = 0,
) -> str:
    runtime_dir = r"%LOCALAPPDATA%\SchnellVPN\runtime"
    clear_names = ",".join(_ps(name) for name in _PYINSTALLER_ENV_VARS)
    return (
        "$ErrorActionPreference = 'SilentlyContinue'\n"
        "# Never pass the old build's PyInstaller onefile state to the new exe, and\n"
        "# tell its bootloader to reset it, or the fresh build exits without booting.\n"
        f"foreach ($name in @({clear_names})) {{\n"
        "  Remove-Item -Path ('Env:' + $name) -ErrorAction SilentlyContinue\n"
        "}\n"
        "$env:PYINSTALLER_RESET_ENVIRONMENT = '1'\n"
        f"$Target = {_ps(target)}\n"
        f"$Update = {_ps(update_path)}\n"
        f"$Backup = {_ps(backup)}\n"
        f"$Marker = {_ps(marker)}\n"
        f"$Lock = {_ps(lock)}\n"
        f"$Log = {_ps(log_path)}\n"
        f"$Version = {_ps(version)}\n"
        f"$Leaf = {_ps(target.name)}\n"
        f"$Runtime = {_ps(runtime_dir)}\n"
        f"$OldPid = {int(old_pid)}\n"
        f"$OldParent = {int(old_parent_pid)}\n"
        "$Runtime = [Environment]::ExpandEnvironmentStrings($Runtime)\n"
        "\n"
        "function Log([string]$line) {\n"
        "  Add-Content -Path $Log -Value ((Get-Date).ToString('yyyy-MM-dd HH:mm:ss') + ' ' + $line)\n"
        "}\n"
        "\n"
        "function Restore-Backup {\n"
        "  if (-not (Test-Path $Backup)) { Log 'restore skipped: no backup'; return }\n"
        "  if (Test-Path $Target) {\n"
        "    Remove-Item $Target -Force\n"
        "    if (Test-Path $Target) { Log 'restore skipped: new exe is in use'; return }\n"
        "  }\n"
        "  for ($i = 0; $i -lt 20; $i++) {\n"
        "    try { Rename-Item -Path $Backup -NewName $Leaf -ErrorAction Stop; break } catch { Start-Sleep -Seconds 1 }\n"
        "  }\n"
        "  if (Test-Path $Target) {\n"
        "    Log 'backup restored'\n"
        "    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'\n"
        "    Start-Process -FilePath $Target\n"
        "  }\n"
        "  else { Log 'restore failed: target missing' }\n"
        "}\n"
        "\n"
        "if (Test-Path $Lock) {\n"
        "  $age = ((Get-Date) - (Get-Item $Lock).LastWriteTime).TotalMinutes\n"
        "  $owner = 0\n"
        "  try { $owner = [int](Get-Content -Path $Lock -TotalCount 1) } catch { }\n"
        "  $alive = $false\n"
        "  if ($owner -gt 4) {\n"
        "    if (Get-Process -Id $owner -ErrorAction SilentlyContinue) { $alive = $true }\n"
        "  }\n"
        f"  if ($alive -and $age -lt {HELPER_LOCK_MINUTES}) {{ Log 'another installer is running'; exit 0 }}\n"
        "  Log 'removing stale lock'\n"
        "  Remove-Item $Lock -Force\n"
        "}\n"
        "$PID | Set-Content -Path $Lock -ErrorAction SilentlyContinue\n"
        "if (-not (Test-Path $Lock)) { [System.IO.File]::WriteAllText($Lock, [string]$PID) }\n"
        "Log ('installing ' + $Version)\n"
        "if (Test-Path $Marker) { Remove-Item $Marker -Force }\n"
        "if (Test-Path $Backup) { Remove-Item $Backup -Force }\n"
        "\n"
        "# Wait for the old build to fully exit. The exe can be renamed while it\n"
        "# is still running, but the fresh build would then see the single-instance\n"
        "# mutex still held, treat itself as a second launch and quit without ever\n"
        "# writing its boot marker - which looks like 'downloaded but never updated'.\n"
        "for ($i = 0; $i -lt 180; $i++) {\n"
        "  $alive = $false\n"
        "  if ($OldPid -gt 4)    { if (Get-Process -Id $OldPid -ErrorAction SilentlyContinue)    { $alive = $true } }\n"
        "  if ($OldParent -gt 4) { if (Get-Process -Id $OldParent -ErrorAction SilentlyContinue) { $alive = $true } }\n"
        "  if (-not $alive) { break }\n"
        "  Start-Sleep -Milliseconds 500\n"
        "}\n"
        "Log 'old build exited; replacing'\n"
        "\n"
        "$swapped = $false\n"
        "for ($i = 0; $i -lt 180; $i++) {\n"
        "  try { Rename-Item -Path $Target -NewName ($Leaf + '.old') -ErrorAction Stop; $swapped = $true; break } catch { Start-Sleep -Seconds 1 }\n"
        "}\n"
        "$placed = $false\n"
        "if ($swapped -and (Test-Path $Update)) {\n"
        "  for ($i = 0; $i -lt 10; $i++) {\n"
        "    try { Move-Item -Path $Update -Destination $Target -Force -ErrorAction Stop; $placed = $true; break } catch { Start-Sleep -Seconds 2 }\n"
        "  }\n"
        "}\n"
        "if (-not $swapped) { Log 'old exe stayed locked' }\n"
        "elseif (-not $placed) { Log 'downloaded update could not be moved into place' }\n"
        "\n"
        "$ok = $false\n"
        "if ($placed) {\n"
        "  # Let the antivirus finish scanning the fresh exe before it runs.\n"
        "  Start-Sleep -Seconds 6\n"
        "  if (Test-Path $Runtime) {\n"
        "    Get-ChildItem -Path $Runtime -Filter '_MEI*' | Where-Object { $_.PSIsContainer -and $_.LastWriteTime -lt (Get-Date).AddDays(-1) } | Remove-Item -Recurse -Force\n"
        "  }\n"
        "  for ($attempt = 1; $attempt -le 2; $attempt++) {\n"
        "    if ($attempt -gt 1) { Start-Sleep -Seconds 12 }\n"
        "    if (Test-Path $Marker) { Remove-Item $Marker -Force }\n"
        "    Log ('launch attempt ' + $attempt)\n"
        "    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'\n"
        "    $proc = Start-Process -FilePath $Target -PassThru\n"
        "    for ($j = 0; $j -lt 75; $j++) {\n"
        "      if (Test-Path $Marker) { $ok = $true; break }\n"
        "      if ($proc -ne $null -and $proc.HasExited) {\n"
        "        $code = 'unknown'\n"
        "        try { $code = $proc.ExitCode } catch { }\n"
        "        Log ('new build exited early with code ' + $code)\n"
        "        break\n"
        "      }\n"
        "      Start-Sleep -Seconds 1\n"
        "    }\n"
        "    if ($ok) { break }\n"
        "    Log ('launch attempt ' + $attempt + ' did not reach the app')\n"
        "    if ($proc -ne $null -and -not $proc.HasExited) { & taskkill.exe /PID $proc.Id /T /F | Out-Null }\n"
        "    Start-Sleep -Seconds 2\n"
        "  }\n"
        "}\n"
        "\n"
        "if ($ok) {\n"
        "  Log 'update ok'\n"
        "  for ($i = 0; $i -lt 5; $i++) {\n"
        "    if (-not (Test-Path $Backup)) { break }\n"
        "    Remove-Item $Backup -Force\n"
        "    Start-Sleep -Seconds 1\n"
        "  }\n"
        "} else {\n"
        "  Log 'new build failed to start; rolling back'\n"
        "  Restore-Backup\n"
        "}\n"
        "Remove-Item $Lock -Force\n"
        "Remove-Item -Path $MyInvocation.MyCommand.Path -Force\n"
    )


def install(
    update_path: Path,
    current_exe: Optional[Path] = None,
    version: str = "",
) -> None:
    """Swap the running exe from a hidden PowerShell helper and restart it.

    The helper renames the running exe away, moves the download in, launches it
    once (twice only if the first try never reaches the boot marker), and rolls
    back to the previous exe otherwise. It runs windowless, tracks the PID it
    started and kills only that process tree, so a failed launch leaves no
    stray dialogs, and it waits a few seconds before starting the new build so
    antivirus scanning of the fresh exe finishes first.
    """
    target = Path(current_exe or sys.executable).resolve()
    update_path = Path(update_path).resolve()
    if not update_path.is_file():
        raise RuntimeError("downloaded update is missing")

    # The helper must wait for this process (and the PyInstaller bootloader that
    # spawned it) to exit before launching the new build; otherwise the new build
    # sees the single-instance mutex still held and quits as a "second instance".
    old_pid = os.getpid()
    old_parent_pid = os.getppid() if sys.platform == "win32" else 0

    backup = target.with_name(target.name + ".old")
    marker = boot_marker(version)
    lock = Path(tempfile.gettempdir()) / LOCK_NAME
    if _prepare_lock(lock):
        # A live helper already waited for a previous attempt. It will finish
        # the swap, so quitting now is the correct move.
        return
    log_path = app_data_dir() / "updates" / "install.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    script = Path(tempfile.gettempdir()) / f"schnellvpn-update-{os.getpid()}.ps1"
    _prune_helper_scripts(script)
    # UTF-8 *with BOM*: PowerShell 5.1 decodes a BOM-less script with the system
    # ANSI code page, which mangles non-ASCII paths (e.g. a Persian username in
    # %TEMP%). The BOM makes it read UTF-8 on every Windows version we ship.
    script.write_text(
        _helper_script(
            target,
            update_path,
            backup,
            marker,
            lock,
            log_path,
            version,
            old_pid,
            old_parent_pid,
        ),
        encoding="utf-8-sig",
    )
    flags = 0
    if sys.platform == "win32":
        # Do NOT add DETACHED_PROCESS here: powershell.exe -File exits
        # immediately with code 0 and never runs the script when it is
        # detached from a console (reproduced on Windows 10/11), which made
        # updates download and verify but never install. CREATE_NO_WINDOW
        # already hides the window while keeping PowerShell functional.
        flags = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    try:
        subprocess.Popen(
            [
                _powershell_path(),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(script),
            ],
            cwd=str(script.parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
            close_fds=True,
            env=_clean_env(),
        )
    except OSError as exc:
        raise RuntimeError(f"could not start the update helper: {exc}") from exc
    deadline = time.monotonic() + HELPER_START_SECONDS
    while time.monotonic() < deadline:
        if lock.exists():
            return
        time.sleep(0.25)
    detail = ""
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        if lines:
            detail = f" ({lines[-1][:200]})"
    except OSError:
        pass
    raise RuntimeError(f"the update helper did not start{detail}")
