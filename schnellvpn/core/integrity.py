"""Trust engine: inspect and verify executable artifacts before running them.

The app executes one external binary (the bundled Xray core) and installs
downloaded updates. Before either happens, the file is analysed:

1. it must exist, be a regular file and stay below a sane size limit;
2. its container must match the current platform (PE ``MZ`` on Windows, ELF
   ``\\x7fELF`` on Linux);
3. its SHA-256 must equal the digest pinned in this module for the exact
   release we ship (Xray-core v26.12.22).

A modified or swapped core is refused instead of launched, so a tampered
vendor file, a hijacked ``SCHNELLVPN_XRAY`` path or a corrupted download
cannot silently become code execution inside the app.

During development (source checkout, not a frozen build) the check can be
relaxed for tests with ``SCHNELLVPN_ALLOW_UNVERIFIED_XRAY=1``. Frozen release
builds ignore that variable on purpose.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import platform
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# Xray-core v26.12.22, verified when the release artifacts were built.
PINNED_SHA256: dict[str, str] = {
    "win32-amd64": "1ca7a2cf61ba2c5d20b21a80d405b57933939751081cb289f07bd8ddf7cc3185",
    "win32-x86": "29d0ea550939555ab2f11571111dde6863e543529b63c2702fe125407dc71507",
    "linux-x86_64": "1c5640ac2686869b34620ced0677c46482279bd371fb290dc4bade4a5fec7fcd",
}

MAX_ENGINE_BYTES = 128 * 1024 * 1024
ENV_BYPASS = "SCHNELLVPN_ALLOW_UNVERIFIED_XRAY"


class IntegrityError(RuntimeError):
    """Raised when an artifact fails analysis or does not match its pin."""


@dataclass(frozen=True)
class Analysis:
    path: Path
    size: int
    sha256: str
    kind: str  # "pe" | "elf"


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _arch_tag() -> str:
    machine = platform.machine().lower()
    if machine in ("amd64", "x86_64", "x64"):
        if sys.platform == "win32" and struct.calcsize("P") * 8 == 32:
            return "x86"
        return "x86_64" if sys.platform.startswith("linux") else "amd64"
    if machine in ("i386", "i686", "x86"):
        return "x86"
    if machine in ("aarch64", "arm64"):
        return "arm64"
    return machine or "unknown"


def platform_key() -> str:
    if sys.platform.startswith("linux"):
        return f"linux-{_arch_tag()}"
    return f"{sys.platform}-{_arch_tag()}"


def expected_sha256() -> Optional[str]:
    if sys.platform == "win32":
        # The Windows 7 build ships a 32-bit PySide2/Python stack and the
        # 32-bit Xray binary even on 64-bit Windows.
        try:
            from . import updater

            legacy = updater.legacy_build()
        except Exception:  # noqa: BLE001 - default to the modern build
            legacy = False
        if legacy or _arch_tag() == "x86":
            return PINNED_SHA256.get("win32-x86")
        return PINNED_SHA256.get("win32-amd64")
    if sys.platform.startswith("linux"):
        return PINNED_SHA256.get(f"linux-{_arch_tag()}")
    return None


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def analyze(path: Path) -> Analysis:
    """Inspect a file's container and digest without executing it."""
    target = Path(path)
    try:
        if not target.is_file():
            raise IntegrityError(f"file not found: {target}")
        size = target.stat().st_size
    except OSError as exc:
        raise IntegrityError(f"cannot inspect {target.name}: {exc}") from exc
    if size <= 0 or size > MAX_ENGINE_BYTES:
        raise IntegrityError(f"unexpected file size for {target.name}: {size} bytes")
    try:
        with target.open("rb") as handle:
            magic = handle.read(4)
    except OSError as exc:
        raise IntegrityError(f"cannot read {target.name}: {exc}") from exc
    if magic[:2] == b"MZ":
        kind = "pe"
    elif magic == b"\x7fELF":
        kind = "elf"
    else:
        raise IntegrityError(f"{target.name} is not a recognised executable")
    try:
        digest = _sha256_of(target)
    except OSError as exc:
        raise IntegrityError(f"cannot hash {target.name}: {exc}") from exc
    return Analysis(path=target, size=size, sha256=digest, kind=kind)


def _bypass_allowed() -> bool:
    if _frozen():
        return False
    return os.environ.get(ENV_BYPASS, "").strip() == "1"


def verify_binary(path: Path, role: str = "Xray core") -> Analysis:
    """Analyse ``path`` and require the pinned digest for this platform."""
    if _bypass_allowed():
        target = Path(path)
        if not target.is_file():
            raise IntegrityError(f"file not found: {target}")
        return Analysis(
            path=target,
            size=target.stat().st_size,
            sha256=_sha256_of(target),
            kind="unverified",
        )
    result = analyze(path)
    expected_kind = "pe" if sys.platform == "win32" else "elf"
    if result.kind != expected_kind:
        raise IntegrityError(
            f"{role} failed integrity check: expected a {expected_kind.upper()} "
            f"binary, got {result.kind.upper()} ({result.path.name})"
        )
    expected = expected_sha256()
    if not expected:
        raise IntegrityError(
            f"{role} has no pinned digest for {platform_key()}; refusing to run it"
        )
    if not hmac.compare_digest(result.sha256.lower(), expected.lower()):
        raise IntegrityError(
            f"{role} failed integrity check (SHA-256 mismatch); "
            "the file was modified or replaced and will not be run"
        )
    return result


def verify_artifact(path: Path, expected_sha256_hex: str) -> Analysis:
    """Verify a downloaded artifact against an explicit trusted digest."""
    result = analyze(path)
    if not expected_sha256_hex:
        raise IntegrityError("missing trusted digest for artifact")
    if not hmac.compare_digest(result.sha256.lower(), expected_sha256_hex.lower()):
        raise IntegrityError(f"{result.path.name} failed integrity check")
    return result
