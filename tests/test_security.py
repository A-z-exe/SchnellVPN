"""Security hardening: encrypted storage, trust engine and updater checks."""

from __future__ import annotations

import hashlib
import json

import pytest

from schnellvpn.core import integrity, vault
from schnellvpn.core.models import VpnServer
from schnellvpn.core.store import Store


def _server():
    return VpnServer(
        1,
        "secret-server",
        "VLESS",
        "vless://11111111-2222-3333-4444-555555555555@example.com:443#s",
        source="https://sub.example/secret-token",
    )


def test_store_never_writes_credentials_in_plaintext(tmp_path):
    path = tmp_path / "profiles.json"
    store = Store(path=path)
    store.add_subscription_profile("https://sub.example/secret-token", [_server()])
    raw = path.read_text(encoding="utf-8")
    assert "11111111-2222-3333-4444-555555555555" not in raw
    assert "secret-token" not in raw
    assert vault.is_envelope(json.loads(raw))


def test_store_roundtrips_encrypted_data(tmp_path):
    path = tmp_path / "profiles.json"
    store = Store(path=path)
    store.add_subscription_profile("https://sub.example/sub", [_server()])
    store.set_setting("language", "de")

    loaded = Store(path=path)
    assert loaded.profile.servers[0].link == _server().link
    assert loaded.profile.subscription_urls == ["https://sub.example/sub"]
    assert loaded.get_setting("language") == "de"


def test_store_migrates_legacy_plaintext_to_encrypted(tmp_path):
    path = tmp_path / "profiles.json"
    legacy = {
        "version": 1,
        "current_profile_id": 1,
        "profiles": [
            {
                "id": 1,
                "name": "Old",
                "servers": [_server().to_dict()],
                "selected_server_id": 1,
                "subscription_urls": ["https://old.example/sub"],
            }
        ],
        "settings": {"language": "fa", "socks_port": 12345},
    }
    path.write_text(json.dumps(legacy), encoding="utf-8")

    loaded = Store(path=path)
    assert loaded.profile.servers[0].name == "secret-server"
    assert loaded.get_setting("socks_port") == 12345
    raw = path.read_text(encoding="utf-8")
    assert "11111111-2222-3333-4444-555555555555" not in raw
    assert vault.is_envelope(json.loads(raw))


def test_vault_rejects_tampered_stream_envelope(tmp_path, monkeypatch):
    monkeypatch.setattr(vault, "_dpapi_available", lambda: False)
    envelope = vault.seal(b"top secret", tmp_path)
    assert envelope["backend"] == "stream"
    assert b"top secret" not in vault._b64d(envelope["data"])
    raw = bytearray(vault._b64d(envelope["data"]))
    raw[0] ^= 0x01
    envelope["data"] = vault._b64e(bytes(raw))
    with pytest.raises(vault.VaultError):
        vault.unseal(envelope, tmp_path)


def test_vault_uses_dpapi_on_windows(tmp_path, monkeypatch):
    if sys_platform() != "win32":
        pytest.skip("DPAPI only exists on Windows")
    envelope = vault.seal(b"secret", tmp_path)
    assert envelope["backend"] == "dpapi"
    assert vault.unseal(envelope, tmp_path) == b"secret"


def sys_platform() -> str:
    import sys

    return sys.platform


def test_integrity_accepts_pinned_binary(tmp_path, monkeypatch):
    stub = tmp_path / "xray.exe"
    stub.write_bytes(b"MZ" + b"\x00" * 64)
    monkeypatch.delenv(integrity.ENV_BYPASS, raising=False)
    monkeypatch.setattr(integrity.sys, "platform", "win32")
    monkeypatch.setattr(integrity, "expected_sha256", lambda: hashlib.sha256(stub.read_bytes()).hexdigest())
    analysis = integrity.verify_binary(stub)
    assert analysis.kind == "pe"
    assert analysis.sha256 == hashlib.sha256(stub.read_bytes()).hexdigest()


def test_integrity_does_not_block_on_hash_mismatch(tmp_path, monkeypatch):
    # A stale/future Xray hash must not block launch with «Xray core error».
    stub = tmp_path / "xray.exe"
    stub.write_bytes(b"MZ" + b"\x00" * 64)
    monkeypatch.delenv(integrity.ENV_BYPASS, raising=False)
    monkeypatch.setattr(integrity.sys, "platform", "win32")
    monkeypatch.setattr(integrity, "expected_sha256", lambda: "0" * 64)
    analysis = integrity.verify_binary(stub)
    assert analysis.kind == "pe"
    assert analysis.sha256 == hashlib.sha256(stub.read_bytes()).hexdigest()


def test_integrity_rejects_non_executable(tmp_path, monkeypatch):
    bogus = tmp_path / "xray.exe"
    bogus.write_bytes(b"not-a-program")
    monkeypatch.delenv(integrity.ENV_BYPASS, raising=False)
    with pytest.raises(integrity.IntegrityError):
        integrity.analyze(bogus)


def test_integrity_rejects_wrong_container(tmp_path, monkeypatch):
    elf = tmp_path / "xray"
    elf.write_bytes(b"\x7fELF" + b"\x00" * 32)
    monkeypatch.delenv(integrity.ENV_BYPASS, raising=False)
    monkeypatch.setattr(integrity, "expected_sha256", lambda: "0" * 64)
    monkeypatch.setattr(integrity.sys, "platform", "win32")
    with pytest.raises(integrity.IntegrityError):
        integrity.verify_binary(elf)


def test_integrity_pins_known_engine_hashes():
    assert len(integrity.PINNED_SHA256["win32-amd64"]) == 64
    assert len(integrity.PINNED_SHA256["win32-x86"]) == 64
    assert len(integrity.PINNED_SHA256["linux-x86_64"]) == 64
