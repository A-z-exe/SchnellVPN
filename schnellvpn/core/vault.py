"""Authenticated encryption for data stored on disk.

Sensitive local data (subscription URLs, server credentials, settings) used to
be written as plain UTF-8 JSON in ``profiles.json``. This module seals that
payload before it touches the disk:

* **Windows** — DPAPI (``CryptProtectData``) ties the ciphertext to the current
  Windows user, so another account or a copied file cannot be read, and any
  modification is rejected by the MAC inside DPAPI.
* **Other platforms** — an authenticated stream cipher built from HMAC-SHA256
  (CTR-style keystream + encrypt-then-MAC) with a random 256-bit key stored in
  a 0600 key file next to the data.

The envelope is versioned so future formats can migrate without guessing:

    {"magic": "schnellvpn-vault-v1", "backend": "dpapi", "data": "<b64>"}
    {"magic": "schnellvpn-vault-v1", "backend": "stream",
     "nonce": "<b64>", "data": "<b64>", "tag": "<b64>"}
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
from pathlib import Path
from typing import Any, Optional

MAGIC = "schnellvpn-vault-v1"
KEY_FILE = ".vault-key"
NONCE_BYTES = 16
TAG_BYTES = 32
DPAPI_ENTROPY = b"SchnellVPN-vault-v1"


class VaultError(RuntimeError):
    """Raised when a sealed payload cannot be opened or was tampered with."""


def _b64e(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64d(text: str) -> bytes:
    try:
        return base64.b64decode(str(text).encode("ascii"), validate=True)
    except Exception as exc:  # noqa: BLE001 - malformed envelope
        raise VaultError("malformed vault payload") from exc


def is_envelope(data: Any) -> bool:
    return isinstance(data, dict) and data.get("magic") == MAGIC


def _dpapi_available() -> bool:
    return sys.platform == "win32"


def _dpapi(data: bytes, protect: bool) -> bytes:
    """Call CryptProtectData / CryptUnprotectData for the current user."""
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(DATA_BLOB),
        wintypes.LPCWSTR,
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(DATA_BLOB),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    in_buffer = ctypes.create_string_buffer(data, len(data))
    entropy_buffer = ctypes.create_string_buffer(DPAPI_ENTROPY, len(DPAPI_ENTROPY))
    in_blob = DATA_BLOB(len(data), ctypes.cast(in_buffer, ctypes.POINTER(ctypes.c_char)))
    entropy_blob = DATA_BLOB(
        len(DPAPI_ENTROPY),
        ctypes.cast(entropy_buffer, ctypes.POINTER(ctypes.c_char)),
    )
    out_blob = DATA_BLOB()
    flags = 0x1  # CRYPTPROTECT_UI_FORBIDDEN

    if protect:
        ok = crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            "SchnellVPN",
            ctypes.byref(entropy_blob),
            None,
            None,
            flags,
            ctypes.byref(out_blob),
        )
    else:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            ctypes.byref(entropy_blob),
            None,
            None,
            flags,
            ctypes.byref(out_blob),
        )
    if not ok:
        error = ctypes.get_last_error()
        raise VaultError(f"DPAPI failed (error {error})")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _key_path(key_dir: Path) -> Path:
    return Path(key_dir) / KEY_FILE


def _restrict(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _load_key(key_dir: Path) -> bytes:
    """Read the per-install stream-cipher key, creating it on first use."""
    root = Path(key_dir)
    root.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        _restrict(root, 0o700)
    path = _key_path(root)
    if path.is_file():
        try:
            key = path.read_bytes()
        except OSError as exc:
            raise VaultError("cannot read vault key") from exc
        if len(key) >= 32:
            return key[:32]
    key = secrets.token_bytes(32)
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(key)
    if os.name != "nt":
        _restrict(temp, 0o600)
    os.replace(temp, path)
    return key


def _stream_keys(key: bytes) -> tuple[bytes, bytes]:
    enc = hmac.new(key, b"schnellvpn-vault-enc", hashlib.sha256).digest()
    mac = hmac.new(key, b"schnellvpn-vault-mac", hashlib.sha256).digest()
    return enc, mac


def _xor_keystream(data: bytes, key: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    counter = 0
    offset = 0
    while offset < len(data):
        block = hmac.new(
            key, nonce + counter.to_bytes(8, "big"), hashlib.sha256
        ).digest()
        chunk = data[offset : offset + len(block)]
        for index, byte in enumerate(chunk):
            out[offset + index] = byte ^ block[index]
        offset += len(chunk)
        counter += 1
    return bytes(out)


def _seal_stream(data: bytes, key_dir: Path) -> dict[str, Any]:
    key = _load_key(key_dir)
    enc_key, mac_key = _stream_keys(key)
    nonce = secrets.token_bytes(NONCE_BYTES)
    ciphertext = _xor_keystream(data, enc_key, nonce)
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    return {
        "magic": MAGIC,
        "backend": "stream",
        "nonce": _b64e(nonce),
        "data": _b64e(ciphertext),
        "tag": _b64e(tag),
    }


def _open_stream(envelope: dict[str, Any], key_dir: Path) -> bytes:
    nonce = _b64d(envelope.get("nonce", ""))
    ciphertext = _b64d(envelope.get("data", ""))
    tag = _b64d(envelope.get("tag", ""))
    if len(nonce) != NONCE_BYTES or len(tag) != TAG_BYTES:
        raise VaultError("malformed vault payload")
    key = _load_key(key_dir)
    enc_key, mac_key = _stream_keys(key)
    expected = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise VaultError("vault integrity check failed")
    return _xor_keystream(ciphertext, enc_key, nonce)


def seal(data: bytes, key_dir: Path) -> dict[str, Any]:
    """Encrypt ``data`` and return a JSON-serialisable envelope."""
    if _dpapi_available():
        try:
            protected = _dpapi(data, protect=True)
            return {"magic": MAGIC, "backend": "dpapi", "data": _b64e(protected)}
        except VaultError:
            # Fall through to the portable backend rather than losing data.
            pass
    return _seal_stream(data, key_dir)


def unseal(envelope: dict[str, Any], key_dir: Path) -> bytes:
    """Decrypt and authenticate an envelope produced by :func:`seal`."""
    if not is_envelope(envelope):
        raise VaultError("not a vault envelope")
    backend = envelope.get("backend")
    if backend == "dpapi":
        if not _dpapi_available():
            raise VaultError("DPAPI payload requires Windows")
        return _dpapi(_b64d(envelope.get("data", "")), protect=False)
    if backend == "stream":
        return _open_stream(envelope, key_dir)
    raise VaultError("unknown vault backend")


def seal_json(payload: Any, key_dir: Path) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return json.dumps(seal(raw, key_dir), separators=(",", ":"))


def unseal_json(text: str, key_dir: Path) -> Any:
    try:
        envelope = json.loads(text)
    except json.JSONDecodeError as exc:
        raise VaultError("vault file is not valid JSON") from exc
    raw = unseal(envelope, key_dir)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VaultError("vault plaintext is not valid JSON") from exc
