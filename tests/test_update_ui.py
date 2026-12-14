"""Offscreen checks for the update progress dialog and the egress-IP hints."""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QMessageBox

import schnellvpn.ui.main_window as mw
from schnellvpn.core import updater
from schnellvpn.core.models import VpnServer
from schnellvpn.core.store import Store


def server(server_id, name):
    return VpnServer(id=server_id, name=name, label="Vless", link=f"vless://{name}")


def make_window(tmp_path, qt_app, language="en"):
    store = Store(path=tmp_path / "profiles.json", data_dir=tmp_path)
    store.profile.servers = [server(1, "s1")]
    store.profile.selected_server_id = 1
    store.set_setting("language", language)
    window = mw.MainWindow(store, tmp_path)
    return window


def pump(app, predicate, timeout=6.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return predicate()


INFO = updater.UpdateInfo(
    version="9.9.9",
    tag="v9.9.9-windows-beta",
    url="https://example.invalid/SchnellVPN-9.9.9.exe",
    sha256=None,
)


def test_progress_dialog_shows_percent_and_cancel(qt_app, tmp_path):
    window = make_window(tmp_path, qt_app)
    dialog = mw._UpdateProgressDialog(window, INFO.version)
    dialog.set_progress(50, 10, 20)
    assert dialog._bar.value() == 50
    assert "50" in dialog._label.text()
    saw_cancel = []
    dialog.cancelled.connect(lambda: saw_cancel.append(True))
    dialog._cancel.click()
    assert saw_cancel == [True]
    # The second click must not re-emit: the button disables itself.
    assert not dialog._cancel.isEnabled()
    dialog.close()
    window.close()


def test_cancelled_download_reports_update_cancelled(qt_app, tmp_path, monkeypatch):
    window = make_window(tmp_path, qt_app)

    def fake_download(info, target_dir=None, progress=None, cancel=None):
        assert cancel is not None
        # The real download polls `cancel` between chunks; the fake does the
        # same: wait (up to a few seconds) until the user cancels.
        deadline = time.monotonic() + 5.0
        while not cancel() and time.monotonic() < deadline:
            time.sleep(0.01)
        raise updater.UpdateCancelled()

    monkeypatch.setattr(updater, "download", fake_download)
    window._download_update(INFO)
    assert window._update_dialog is not None
    window._update_dialog._cancel.click()
    assert pump(
        qt_app, lambda: window._update_dialog is None and window._cancel_update is False
    )
    assert "Update cancelled" in window.hint_label.text()
    # The Update action in the kebab menu is usable again, so a retry can resume
    # the .part.
    assert window.update_action.isEnabled()
    window.close()


def test_download_progress_reaches_the_dialog(qt_app, tmp_path, monkeypatch):
    window = make_window(tmp_path, qt_app)
    out = tmp_path / "SchnellVPN-9.9.9.exe"
    out.write_bytes(b"MZ")

    def fake_download(info, target_dir=None, progress=None, cancel=None):
        progress(10, 20)
        progress(20, 20)
        return out

    monkeypatch.setattr(updater, "download", fake_download)
    # The user declines the restart prompt: the file is kept for a retry.
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *_a, **_k: QMessageBox.No)
    )
    window._download_update(INFO)
    dialog = window._update_dialog
    assert dialog is not None
    assert pump(qt_app, lambda: dialog._bar.value() == 100)
    assert pump(qt_app, lambda: window._update_dialog is None)
    assert "verified" in window.hint_label.text()  # update_ready
    assert window.update_action.isEnabled()
    assert not window._installing
    window.close()


def test_public_ip_same_as_direct_explains_the_cause(qt_app, tmp_path):
    window = make_window(tmp_path, qt_app)
    window.state = mw.STATE_CONNECTED
    window._public_ip_done(("203.0.113.7", "203.0.113.7"))
    hint = window.hint_label.text()
    assert "203.0.113.7" in hint
    assert "same as your direct IP" in hint
    window.close()


def test_public_ip_verified_when_the_egress_changes(qt_app, tmp_path):
    window = make_window(tmp_path, qt_app)
    window.state = mw.STATE_CONNECTED
    window._public_ip_done(("203.0.113.7", "198.51.100.9"))
    hint = window.hint_label.text()
    assert "Egress IP 203.0.113.7" in hint
    assert "198.51.100.9" in hint
    window.close()


def test_public_ip_unavailable_keeps_the_verified_hint(qt_app, tmp_path):
    window = make_window(tmp_path, qt_app)
    window.state = mw.STATE_CONNECTED
    window._public_ip_done((None, None))
    assert "Public IP check unavailable" in window.hint_label.text()
    window.close()


def test_public_ip_hint_is_ignored_after_disconnect(qt_app, tmp_path):
    window = make_window(tmp_path, qt_app)
    window.state = mw.STATE_IDLE
    window._public_ip_done(("1.1.1.1", "2.2.2.2"))
    # Not connected: the stale result must not rewrite the hint.
    assert "1.1.1.1" not in window.hint_label.text()
    window.close()
