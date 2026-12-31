"""Trader-mode kill switch for the desktop client.

When Trader is active and the tunnel fails, internet access must not fall back
to the real IP.  On Windows with administrator rights we switch Windows
Firewall's default outbound policy to Block while allowing only the bundled
Xray executable, so the same server can still be probed and reconnected.  When
elevation is not available (or on non-Windows systems) we rely on the system
proxy: the caller stops Xray but leaves the proxy pointed at the now-dead local
port, which blocks every proxy-aware app and is restored on the next successful
connection or explicit disconnect.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .runner import app_data_dir, find_binary, is_admin

RULE_NAME = "SchnellVPN Trader KillSwitch"
DNS_RULE_NAME = RULE_NAME + " DNS"
MARKER_NAME = "killswitch.json"


def marker_path(data_dir: Optional[Path] = None) -> Path:
    return Path(data_dir or app_data_dir()) / "run" / MARKER_NAME


def _powershell(script: str) -> bool:
    try:
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _profile_defaults() -> dict[str, str]:
    try:
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                "Get-NetFirewallProfile -Profile Domain,Private,Public | "
                "Select-Object Name,DefaultOutboundAction | ConvertTo-Json -Compress",
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
        if result.returncode != 0:
            return {}
        raw = json.loads(result.stdout.strip() or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}
    if isinstance(raw, dict):
        raw = [raw]
    defaults: dict[str, str] = {}
    for item in raw if isinstance(raw, list) else []:
        name = str(item.get("Name") or "").strip()
        action = str(item.get("DefaultOutboundAction") or "").strip()
        if name and action in ("Allow", "Block"):
            defaults[name] = action
    return defaults


def _restore_profiles(defaults: dict[str, str]) -> None:
    for name, action in defaults.items():
        if name not in ("Domain", "Private", "Public"):
            continue
        if action not in ("Allow", "Block"):
            continue
        _powershell(
            f"Set-NetFirewallProfile -Profile {name} -DefaultOutboundAction {action}"
        )


def _remove_rule() -> None:
    _powershell(
        "Remove-NetFirewallRule -DisplayName '%s','%s' -ErrorAction SilentlyContinue"
        % (RULE_NAME, DNS_RULE_NAME)
    )


def _enable_firewall(original: dict[str, str], xray: Path) -> bool:
    escaped = str(xray).replace("'", "''")
    # Allow only the bundled core (outbound tunnel) and plain DNS so the OS
    # resolver can still find the node while everything else is blocked.
    added = _powershell(
        "Remove-NetFirewallRule -DisplayName '%s','%s' -ErrorAction SilentlyContinue; "
        "New-NetFirewallRule -DisplayName '%s' -Direction Outbound -Action Allow "
        "-Program '%s' -Profile Any -Enabled True | Out-Null; "
        "New-NetFirewallRule -DisplayName '%s' -Direction Outbound -Action Allow "
        "-Protocol UDP -RemotePort 53 -Profile Any -Enabled True | Out-Null; "
        "New-NetFirewallRule -DisplayName '%s' -Direction Outbound -Action Allow "
        "-Protocol TCP -RemotePort 53 -Profile Any -Enabled True | Out-Null"
        % (
            RULE_NAME,
            DNS_RULE_NAME,
            RULE_NAME,
            escaped,
            DNS_RULE_NAME,
            DNS_RULE_NAME,
        )
    )
    if not added:
        return False
    for name in ("Domain", "Private", "Public"):
        ok = _powershell(
            f"Set-NetFirewallProfile -Profile {name} -DefaultOutboundAction Block"
        )
        if not ok:
            _remove_rule()
            _restore_profiles(original)
            return False
    return True


class KillSwitch:
    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = Path(data_dir or app_data_dir())
        self.active = False
        self.mode = ""

    def enable(self) -> bool:
        if self.active:
            return True
        marker = marker_path(self.data_dir)
        marker.parent.mkdir(parents=True, exist_ok=True)
        xray = find_binary()
        if sys.platform == "win32" and is_admin() and xray is not None:
            original = _profile_defaults()
            payload = {"mode": "firewall", "xray": str(xray), "original": original}
            try:
                marker.write_text(json.dumps(payload), encoding="utf-8")
            except OSError:
                pass
            if _enable_firewall(original, xray):
                self.active = True
                self.mode = "firewall"
                return True
            marker.unlink(missing_ok=True)
        # Proxy-level black hole: the caller keeps the system proxy pointed at
        # the dead local tunnel port.
        try:
            marker.write_text(json.dumps({"mode": "proxy"}), encoding="utf-8")
        except OSError:
            return False
        self.active = True
        self.mode = "proxy"
        return True

    def disable(self) -> None:
        marker = marker_path(self.data_dir)
        mode = self.mode
        original: dict[str, str] = {}
        if marker.is_file():
            try:
                payload = json.loads(marker.read_text(encoding="utf-8"))
                mode = str(payload.get("mode") or mode)
                original = payload.get("original") or {}
            except (OSError, ValueError):
                pass
        if mode == "firewall":
            _remove_rule()
            _restore_profiles(original if isinstance(original, dict) else {})
        marker.unlink(missing_ok=True)
        self.active = False
        self.mode = ""

    def restore_stale(self) -> bool:
        """Undo a kill switch left behind by a crash. Returns True if restored."""
        marker = marker_path(self.data_dir)
        if not marker.is_file():
            return False
        try:
            payload = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            payload = {}
        if payload.get("mode") == "firewall":
            _remove_rule()
            original = payload.get("original") or {}
            _restore_profiles(original if isinstance(original, dict) else {})
        marker.unlink(missing_ok=True)
        self.active = False
        self.mode = ""
        return True
