from schnellvpn.core import updater

import os

import pytest


@pytest.fixture(autouse=True)
def windows_platform(monkeypatch):
    monkeypatch.setattr(updater, "_platform", lambda: "win32")


def _release(tag, assets, **extra):
    payload = {"tag_name": tag, "assets": assets, "draft": False}
    payload.update(extra)
    return payload


def _asset(name, digest=""):
    return {
        "name": name,
        "browser_download_url": f"https://github.com/A-z-exe/SchnellVPN/releases/download/test/{name}",
        "digest": digest,
    }


def test_version_parts_ignore_prefix_and_suffix():
    assert updater.version_parts("v0.2.0-windows-beta") == (0, 2, 0)
    assert updater.version_parts("1.4.3") == (1, 4, 3)
    assert updater.version_parts("nightly") == ()


def test_is_newer_compares_numerically():
    assert updater.is_newer("v0.2.0-windows-beta", "0.1.0")
    assert updater.is_newer("v0.10.0-windows-beta", "0.9.9")
    assert not updater.is_newer("v0.2.0-windows-beta", "0.2.0")
    assert not updater.is_newer("v0.1.9-windows-beta", "0.2.0")
    assert not updater.is_newer("nightly", "0.2.0")


def test_pick_release_skips_android_only_and_old_windows():
    releases = [
        _release("v1.4.3", [_asset("SchnellVPN-1.4.3.apk")]),
        _release("v0.1.0-windows-beta", [_asset("SchnellVPN.exe")]),
        _release("v0.2.0-windows-beta", [_asset("SchnellVPN.exe", "sha256:abcd")]),
    ]
    info = updater.pick_release(releases, "0.1.0")
    assert info is not None
    assert info.version == "0.2.0"
    assert info.tag == "v0.2.0-windows-beta"
    assert info.sha256 == "abcd"


def test_pick_release_returns_none_when_up_to_date():
    releases = [
        _release("v1.4.3", [_asset("SchnellVPN-1.4.3.apk")]),
        _release("v0.2.0-windows-beta", [_asset("SchnellVPN.exe")]),
    ]
    assert updater.pick_release(releases, "0.2.0") is None


def test_pick_release_allow_same_offers_refreshed_current_release():
    releases = [
        _release("v1.8.7", [_asset("SchnellVPN-1.8.7.exe")]),
    ]
    info = updater.pick_release(releases, "1.8.7", allow_same=True)
    assert info is not None
    assert info.version == "1.8.7"
    assert updater.pick_release(releases, "1.8.8", allow_same=True) is None


def test_pick_release_skips_drafts():
    releases = [
        _release("v9.0.0", [_asset("SchnellVPN.exe")], draft=True),
        _release("v0.2.0-windows-beta", [_asset("SchnellVPN.exe")]),
    ]
    info = updater.pick_release(releases, "0.1.0")
    assert info is not None
    assert info.version == "0.2.0"


import hashlib
from pathlib import Path

from schnellvpn.core import updater as _updater

PAYLOAD = b"MZ" + b"z" * (1024 * 1024)


def _local_info(tmp_path, digest, payload=PAYLOAD, size=0):
    source = tmp_path / "payload.bin"
    source.write_bytes(payload)
    return _updater.UpdateInfo(
        version="9.9.9",
        tag="v9.9.9-windows-beta",
        url=source.as_uri(),
        sha256=digest,
        size=size,
    )


def test_download_verifies_digest(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    info = _local_info(tmp_path, digest, size=len(PAYLOAD))
    target = updater.download(info, tmp_path / "updates")
    assert target.is_file()
    assert target.name == "SchnellVPN-9.9.9.exe"
    assert target.stat().st_size == len(PAYLOAD)
    assert not (tmp_path / "updates" / "SchnellVPN-9.9.9.exe.part").exists()


def test_download_rejects_bad_digest(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    info = _local_info(tmp_path, "0" * 64)
    try:
        updater.download(info, tmp_path / "updates")
    except RuntimeError as exc:
        assert "checksum" in str(exc)
    else:
        raise AssertionError("bad digest was accepted")
    assert not (tmp_path / "updates" / "SchnellVPN-9.9.9.exe").exists()
    assert not (tmp_path / "updates" / "SchnellVPN-9.9.9.exe.part").exists()


def test_download_rejects_truncated_file(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    info = _local_info(tmp_path, digest, size=len(PAYLOAD) + 42)
    try:
        updater.download(info, tmp_path / "updates")
    except RuntimeError as exc:
        assert "incomplete" in str(exc)
    else:
        raise AssertionError("truncated download was accepted")
    assert not (tmp_path / "updates" / "SchnellVPN-9.9.9.exe").exists()
    # The partial bytes are kept on purpose so a later attempt can resume.
    assert (tmp_path / "updates" / "SchnellVPN-9.9.9.exe.part").is_file()


def test_download_rejects_non_exe(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    payload = b"PK\x03\x04" + b"z" * 1024
    digest = hashlib.sha256(payload).hexdigest()
    info = _local_info(tmp_path, digest, payload=payload)
    try:
        updater.download(info, tmp_path / "updates")
    except RuntimeError as exc:
        assert "Windows program" in str(exc)
    else:
        raise AssertionError("non-exe payload was accepted")
    assert not (tmp_path / "updates" / "SchnellVPN-9.9.9.exe").exists()


def test_install_helper_is_hidden_and_kills_only_its_own_tree(tmp_path, monkeypatch):
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(_updater, "app_data_dir", lambda: tmp_path)
    monkeypatch.setattr(_updater.tempfile, "gettempdir", lambda: str(temp))
    launched = {}

    def fake_popen(args, **kwargs):
        launched["args"] = list(args)
        launched["flags"] = kwargs.get("creationflags", 0)
        launched["env"] = kwargs.get("env")
        launched["script"] = Path(args[-1])
        (temp / "schnellvpn-update.lock").touch()
        return object()

    monkeypatch.setattr(_updater.subprocess, "Popen", fake_popen)
    current = tmp_path / "SchnellVPN.exe"
    current.write_bytes(b"MZ old")
    update = tmp_path / "SchnellVPN-9.9.9.exe"
    update.write_bytes(b"MZ new")

    _updater.install(update, current_exe=current, version="9.9.9")

    # A released build must not depend on PATH for PowerShell.
    assert Path(launched["args"][0]).name.lower() == "powershell.exe"
    assert "-WindowStyle" in launched["args"]
    text = launched["script"].read_text(encoding="utf-8-sig")
    assert "schnellvpn-boot-9.9.9.ok" in text
    assert "schnellvpn-update.lock" in text
    assert "install.log" in text
    assert "taskkill.exe /PID" in text
    assert "taskkill /F /IM" not in text
    assert r"%LOCALAPPDATA%\SchnellVPN\runtime" in text
    assert "ping" not in text
    # The helper must wait for the old build (and its PyInstaller bootloader) to
    # exit before launching the new one, or the new build bails on the
    # single-instance mutex and rolls back.
    assert "$OldPid" in text
    assert "Get-Process -Id $OldPid" in text
    assert "old build exited" in text
    # Regression: the old build's PyInstaller onefile variables must never reach
    # the helper or the replacement exe, or the new build skips extraction and
    # exits before writing its boot marker (every in-app update rolled back).
    assert "$env:PYINSTALLER_RESET_ENVIRONMENT = '1'" in text
    assert "_PYI_ARCHIVE_FILE" in text
    assert "_MEIPASS2" in text
    assert launched["env"] is not None
    assert launched["env"].get("PYINSTALLER_RESET_ENVIRONMENT") == "1"
    assert not any(
        key.upper().startswith("_PYI_") or key.upper() == "_MEIPASS2"
        for key in launched["env"]
    )
    if _updater.sys.platform == "win32":
        assert launched["flags"] & _updater.subprocess.CREATE_NO_WINDOW
        # Regression: DETACHED_PROCESS makes powershell.exe -File exit with
        # code 0 without running the helper, so the update never installs.
        assert not launched["flags"] & getattr(_updater.subprocess, "DETACHED_PROCESS", 0)


def test_install_helper_drops_inherited_pyinstaller_environment(tmp_path, monkeypatch):
    """Regression: launched from a frozen onefile build, the helper inherited
    `_PYI_*` / `_MEIPASS2` pointing at the old archive. The replacement exe then
    believed it was a child of that archive, skipped extraction and never wrote
    its boot marker, so the helper rolled back. Those variables must be gone and
    the bootloader told to reset its environment."""
    temp, current, update = _install_fixture(tmp_path, monkeypatch)
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", r"C:\old\_MEI12345")
    monkeypatch.setenv("_PYI_ARCHIVE_FILE", str(current))
    monkeypatch.setenv("_PYI_PARENT_PROCESS_LEVEL", "1")
    monkeypatch.setenv("_PYI_SPLASH_IPC", "1234")
    monkeypatch.setenv("_MEIPASS2", r"C:\old\_MEI12345")
    captured = {}

    def fake_popen(args, **kwargs):
        captured["env"] = kwargs.get("env")
        captured["script"] = Path(args[-1])
        (temp / "schnellvpn-update.lock").touch()
        return object()

    monkeypatch.setattr(_updater.subprocess, "Popen", fake_popen)
    _updater.install(update, current_exe=current, version="9.9.9")

    env = captured["env"]
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    for name in _updater._PYINSTALLER_ENV_VARS:
        assert name not in env
    assert not any(key.upper().startswith("_PYI_") for key in env)
    # The parent process's own environment must stay untouched.
    assert _updater.os.environ["_PYI_APPLICATION_HOME_DIR"] == r"C:\old\_MEI12345"
    # The helper clears the variables again right before launching either exe,
    # including the rollback relaunch.
    text = captured["script"].read_text(encoding="utf-8-sig")
    assert text.count("$env:PYINSTALLER_RESET_ENVIRONMENT = '1'") >= 3
    assert "Remove-Item -Path ('Env:' + $name)" in text
    assert "Start-Process -FilePath $Target" in text


def test_install_helper_script_has_a_utf8_bom(tmp_path, monkeypatch):
    """Regression: PowerShell 5.1 decodes a BOM-less script with the system
    ANSI code page, which mangles non-ASCII paths. The helper must be UTF-8
    *with* BOM so it reads correctly on every Windows version we ship."""
    temp, current, update = _install_fixture(tmp_path, monkeypatch)
    captured = {}

    def fake_popen(args, **kwargs):
        captured["script"] = Path(args[-1])
        (temp / "schnellvpn-update.lock").touch()
        return object()

    monkeypatch.setattr(_updater.subprocess, "Popen", fake_popen)
    _updater.install(update, current_exe=current, version="9.9.9")
    raw = captured["script"].read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")


def test_install_helper_survives_a_non_ascii_temp_dir(tmp_path, monkeypatch):
    """A Persian username puts %TEMP% on a non-ASCII path; the quoted paths in
    the helper must round-trip so the script PowerShell 5.1 runs is valid."""
    temp = tmp_path / "temp-کاربر-نمونه"
    temp.mkdir()
    monkeypatch.setattr(_updater, "app_data_dir", lambda: tmp_path)
    monkeypatch.setattr(_updater.tempfile, "gettempdir", lambda: str(temp))
    captured = {}

    def fake_popen(args, **kwargs):
        captured["script"] = Path(args[-1])
        (temp / "schnellvpn-update.lock").touch()
        return object()

    monkeypatch.setattr(_updater.subprocess, "Popen", fake_popen)
    current = tmp_path / "SchnellVPN.exe"
    current.write_bytes(b"MZ old")
    update = tmp_path / "SchnellVPN-9.9.9.exe"
    update.write_bytes(b"MZ new")

    _updater.install(update, current_exe=current, version="9.9.9")
    raw = captured["script"].read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert str(temp) in text


def test_install_fails_when_the_helper_never_starts(tmp_path, monkeypatch):
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(_updater, "app_data_dir", lambda: tmp_path)
    monkeypatch.setattr(_updater.tempfile, "gettempdir", lambda: str(temp))
    monkeypatch.setattr(_updater.subprocess, "Popen", lambda *_, **__: object())
    clock = {"now": 0.0}
    monkeypatch.setattr(_updater.time, "monotonic", lambda: clock["now"])

    def tick(_seconds):
        clock["now"] += 1.0

    monkeypatch.setattr(_updater.time, "sleep", tick)
    current = tmp_path / "SchnellVPN.exe"
    current.write_bytes(b"MZ old")
    update = tmp_path / "SchnellVPN-9.9.9.exe"
    update.write_bytes(b"MZ new")

    try:
        _updater.install(update, current_exe=current, version="9.9.9")
    except RuntimeError as exc:
        assert "helper" in str(exc)
    else:
        raise AssertionError("a missing helper was accepted")


def test_asset_selection_follows_the_build(monkeypatch):
    release = {
        "assets": [
            {"name": "SchnellVPN.exe", "browser_download_url": "x64"},
            {"name": "SchnellVPN-Win7.exe", "browser_download_url": "win7"},
        ]
    }
    monkeypatch.setattr(_updater, "legacy_build", lambda: False)
    assert _updater.asset_for_build(release)["browser_download_url"] == "x64"
    monkeypatch.setattr(_updater, "legacy_build", lambda: True)
    assert _updater.asset_for_build(release)["browser_download_url"] == "win7"


def test_linux_build_picks_the_appimage(monkeypatch):
    monkeypatch.setattr(_updater, "_platform", lambda: "linux")
    release = {
        "assets": [
            {"name": "SchnellVPN.exe", "browser_download_url": "exe"},
            {"name": "SchnellVPN-1.5.0-x86_64.AppImage", "browser_download_url": "app"},
        ]
    }
    assert _updater.asset_for_build(release)["browser_download_url"] == "app"


class _FakeResponse:
    def __init__(self, body: bytes, status: int):
        self.body = body
        self.status = status
        self.pos = 0

    def read(self, size: int = -1) -> bytes:
        chunk = self.body[self.pos:self.pos + size]
        self.pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


def _fake_remote(monkeypatch, seen, honor_range=True):
    def fake_open(request, timeout):
        header = request.get_header("Range")
        seen.append(header)
        offset = int(header.split("=")[1].rstrip("-")) if header else 0
        if honor_range and offset:
            return _FakeResponse(PAYLOAD[offset:], 206)
        return _FakeResponse(PAYLOAD, 200)

    monkeypatch.setattr(_updater, "_open", fake_open)


def test_download_resumes_from_partial_file(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    info = _local_info(tmp_path, digest, size=len(PAYLOAD))
    target_dir = tmp_path / "updates"
    target_dir.mkdir()
    (target_dir / "SchnellVPN-9.9.9.exe.part").write_bytes(PAYLOAD[:300_000])
    seen: list = []
    _fake_remote(monkeypatch, seen)
    result = _updater.download(info, target_dir)
    assert seen[0] == "bytes=300000-"
    assert result.read_bytes() == PAYLOAD
    assert not (target_dir / "SchnellVPN-9.9.9.exe.part").exists()


def test_download_restarts_when_range_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    info = _local_info(tmp_path, digest, size=len(PAYLOAD))
    target_dir = tmp_path / "updates"
    target_dir.mkdir()
    (target_dir / "SchnellVPN-9.9.9.exe.part").write_bytes(PAYLOAD[:300_000])
    seen: list = []
    _fake_remote(monkeypatch, seen, honor_range=False)
    result = _updater.download(info, target_dir)
    assert seen[0] == "bytes=300000-"
    assert result.read_bytes() == PAYLOAD


def test_download_publishes_a_complete_part_without_network(tmp_path, monkeypatch):
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    info = _local_info(tmp_path, digest, size=len(PAYLOAD))
    target_dir = tmp_path / "updates"
    target_dir.mkdir()
    (target_dir / "SchnellVPN-9.9.9.exe.part").write_bytes(PAYLOAD)

    def no_network(*_args, **_kwargs):
        raise AssertionError("the network was used for a complete file")

    monkeypatch.setattr(_updater, "_open", no_network)
    result = _updater.download(info, target_dir)
    assert result.read_bytes() == PAYLOAD


def test_download_reports_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    info = _local_info(tmp_path, digest, size=len(PAYLOAD))
    seen: list[tuple[int, int]] = []
    _fake_remote(monkeypatch, [])
    result = _updater.download(
        info, tmp_path / "updates", progress=lambda done, total: seen.append((done, total))
    )
    assert result.read_bytes() == PAYLOAD
    assert seen
    assert seen[0] == (0, len(PAYLOAD))
    assert seen[-1] == (len(PAYLOAD), len(PAYLOAD))
    assert len({done for done, _total in seen}) > 1


def _install_fixture(tmp_path, monkeypatch):
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(_updater, "app_data_dir", lambda: tmp_path)
    monkeypatch.setattr(_updater.tempfile, "gettempdir", lambda: str(temp))
    current = tmp_path / "SchnellVPN.exe"
    current.write_bytes(b"MZ old")
    update = tmp_path / "SchnellVPN-9.9.9.exe"
    update.write_bytes(b"MZ new")
    return temp, current, update


def test_install_removes_a_lock_left_by_a_dead_helper(tmp_path, monkeypatch):
    temp, current, update = _install_fixture(tmp_path, monkeypatch)
    lock = temp / "schnellvpn-update.lock"
    # A helper that crashed before cleanup leaves its PID behind. The old code
    # only looked at the file's age, so every retry for ten minutes exited with
    # "the update helper did not start" and the app never updated.
    lock.write_text("999999", encoding="ascii")
    monkeypatch.setattr(_updater, "_pid_alive", lambda _pid: False)

    launched = []

    def fake_popen(args, **kwargs):
        launched.append(list(args))
        (temp / "schnellvpn-update.lock").write_text(str(os.getpid()), encoding="ascii")
        return object()

    monkeypatch.setattr(_updater.subprocess, "Popen", fake_popen)
    _updater.install(update, current_exe=current, version="9.9.9")
    assert launched


def test_install_does_not_start_a_second_helper(tmp_path, monkeypatch):
    temp, current, update = _install_fixture(tmp_path, monkeypatch)
    lock = temp / "schnellvpn-update.lock"
    lock.write_text(str(os.getpid()), encoding="ascii")

    def fake_popen(*_args, **_kwargs):
        raise AssertionError("a second helper was started")

    monkeypatch.setattr(_updater.subprocess, "Popen", fake_popen)
    _updater.install(update, current_exe=current, version="9.9.9")


def test_helper_recovers_from_an_unowned_lock(tmp_path, monkeypatch):
    temp, current, update = _install_fixture(tmp_path, monkeypatch)
    captured = {}

    def fake_popen(args, **kwargs):
        captured["script"] = Path(args[-1])
        (temp / "schnellvpn-update.lock").touch()
        return object()

    monkeypatch.setattr(_updater.subprocess, "Popen", fake_popen)
    _updater.install(update, current_exe=current, version="9.9.9")
    script = captured["script"].read_text(encoding="utf-8-sig")
    # The helper itself must ignore an empty/dead lock instead of exiting 0.
    assert "$owner" in script
    assert "Get-Process -Id $owner" in script
    assert "removing stale lock" in script


def test_lock_owner_reads_a_utf16_pid(tmp_path):
    lock = tmp_path / "schnellvpn-update.lock"
    lock.write_bytes(str(os.getpid()).encode("utf-16"))
    assert _updater._lock_owner(lock) == os.getpid()


def test_download_cancel_keeps_the_part_file(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    info = _local_info(tmp_path, digest, size=len(PAYLOAD))
    state = {"cancelled": False}

    class Slow:
        """Streams the payload in CDN-sized chunks, like the real one."""

        def __init__(self):
            self.pos = 0

        def read(self, size: int = -1) -> bytes:
            start = self.pos
            self.pos = min(self.pos + 256 * 1024, len(PAYLOAD))
            state["cancelled"] = True  # the user hits Cancel
            return PAYLOAD[start : self.pos]

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(_updater, "_open", lambda *_args: Slow())
    with pytest.raises(_updater.UpdateCancelled):
        _updater.download(info, tmp_path / "updates", cancel=lambda: state["cancelled"])
    part = tmp_path / "updates" / "SchnellVPN-9.9.9.exe.part"
    # Exactly one chunk arrived before the cancel; it must survive so the
    # next attempt resumes instead of starting over.
    assert part.is_file()
    assert part.stat().st_size == 256 * 1024
    assert not (tmp_path / "updates" / "SchnellVPN-9.9.9.exe").exists()


def test_download_resumes_after_a_cancelled_attempt(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    info = _local_info(tmp_path, digest, size=len(PAYLOAD))
    part = tmp_path / "updates" / "SchnellVPN-9.9.9.exe.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(PAYLOAD[: 256 * 1024])  # the kept chunk from a cancelled run

    seen_ranges = []

    def fake_open(request, timeout):
        header = request.get_header("Range")
        seen_ranges.append(header)
        return _FakeResponse(PAYLOAD[256 * 1024 :], 206)

    monkeypatch.setattr(_updater, "_open", fake_open)
    target = _updater.download(info, tmp_path / "updates")
    assert target.read_bytes() == PAYLOAD
    assert seen_ranges == [f"bytes={256 * 1024}-"]


def test_download_fetches_a_published_checksum_asset(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    info = _local_info(tmp_path, None, size=len(PAYLOAD))
    info.sha256_url = "https://example.invalid/SchnellVPN-9.9.9.exe.sha256"
    fetched = []
    monkeypatch.setattr(
        _updater, "_fetch_sha256", lambda url, asset_name="": fetched.append(url) or digest
    )
    target = _updater.download(info, tmp_path / "updates")
    assert target.is_file()
    assert fetched == ["https://example.invalid/SchnellVPN-9.9.9.exe.sha256"]


def test_download_rejects_when_the_published_checksum_is_wrong(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    info = _local_info(tmp_path, None, size=len(PAYLOAD))
    info.sha256_url = "https://example.invalid/SchnellVPN-9.9.9.exe.sha256"
    monkeypatch.setattr(_updater, "_fetch_sha256", lambda _url, asset_name="": "0" * 64)
    try:
        _updater.download(info, tmp_path / "updates")
    except RuntimeError as exc:
        assert "checksum" in str(exc)
    else:
        raise AssertionError("payload did not match the published checksum")
    assert not (tmp_path / "updates" / "SchnellVPN-9.9.9.exe").exists()


def test_pick_release_finds_a_sibling_checksum_asset():
    release = _release(
        "v9.9.9-windows-beta",
        [_asset("SchnellVPN-9.9.9.exe"), _asset("SchnellVPN-9.9.9.exe.sha256")],
    )
    info = _updater.pick_release([release], "1.0.0")
    assert info is not None
    assert info.url.endswith("SchnellVPN-9.9.9.exe")
    assert info.sha256_url == "https://github.com/A-z-exe/SchnellVPN/releases/download/test/SchnellVPN-9.9.9.exe.sha256"
    assert info.sha256 is None


def test_pick_release_without_a_checksum_asset_keeps_none():
    release = _release("v9.9.9-windows-beta", [_asset("SchnellVPN-9.9.9.exe")])
    info = _updater.pick_release([release], "1.0.0")
    assert info is not None
    assert info.sha256_url is None
    assert info.sha256 is None


def test_pick_release_never_self_installs_the_nsis_setup_exe():
    release = _release(
        "v1.7.31",
        [
            _asset("SchnellVPN-1.7.31-apk.apk"),
            _asset("SchnellVPN-1.7.31-Setup.exe", "sha256:setup"),
            _asset("SchnellVPN-Win7.exe", "sha256:win7"),
            _asset("SchnellVPN.exe", "sha256:portable"),
        ],
    )
    info = _updater.pick_release([release], "1.7.30")
    assert info is not None
    assert info.url.endswith("/SchnellVPN.exe")
    assert info.sha256 == "portable"


def test_pick_release_win7_skips_the_setup_exe_and_picks_the_win7_portable(monkeypatch):
    monkeypatch.setattr(updater, "legacy_build", lambda: True)
    release = _release(
        "v1.7.31",
        [
            _asset("SchnellVPN-1.7.31-Setup.exe"),
            _asset("SchnellVPN-Win7.exe", "sha256:win7"),
            _asset("SchnellVPN.exe", "sha256:portable"),
        ],
    )
    info = _updater.pick_release([release], "1.7.30")
    assert info is not None
    assert info.url.endswith("/SchnellVPN-Win7.exe")
    assert info.sha256 == "win7"


def test_pick_release_uses_combined_sha256sums_when_no_digest():
    release = _release(
        "v1.7.32",
        [
            _asset("SchnellVPN.exe"),
            _asset("SHA256SUMS.txt"),
        ],
    )
    info = _updater.pick_release([release], "1.7.31")
    assert info is not None
    assert info.asset_name == "SchnellVPN.exe"
    assert info.sha256 is None
    assert info.sha256_url.endswith("/SHA256SUMS.txt")


def test_pick_release_rejects_non_github_download_url():
    release = _release(
        "v9.9.9",
        [{
            "name": "SchnellVPN.exe",
            "browser_download_url": "https://evil.example/SchnellVPN.exe",
            "digest": "sha256:" + "a" * 64,
        }],
    )
    assert _updater.pick_release([release], "1.0.0") is None


def test_download_refuses_when_no_checksum_was_published(tmp_path, monkeypatch):
    monkeypatch.setattr(_updater.time, "sleep", lambda *_: None)
    info = _local_info(tmp_path, None, size=len(PAYLOAD))
    try:
        updater.download(info, tmp_path / "updates")
    except RuntimeError as exc:
        assert "missing checksum" in str(exc)
    else:
        raise AssertionError("unverified update was accepted")
    assert not (tmp_path / "updates" / "SchnellVPN-9.9.9.exe").exists()


def test_fetch_sha256_matches_asset_name_in_combined_sums(monkeypatch):
    digest = "a" * 64
    body = ("b" * 64 + "  SchnellVPN-Win7.exe\n" + digest + "  SchnellVPN.exe\n").encode()

    class _Resp:
        def read(self, _n):
            return body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(_updater, "_open", lambda _req, _timeout: _Resp())
    assert _updater._fetch_sha256("https://github.com/x/SHA256SUMS.txt", "SchnellVPN.exe") == digest
    assert _updater._fetch_sha256("https://github.com/x/SHA256SUMS.txt", "missing.exe") is None
