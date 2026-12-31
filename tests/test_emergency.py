"""Offline emergency config: sealed storage, validation and QR display."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import schnellvpn.ui.dialogs as dialogs
import schnellvpn.ui.main_window as mw
from schnellvpn.core.store import Store

LINK = "vless://11111111-2222-3333-4444-555555555555@example.com:443?security=tls&type=ws#Emergency"
INFO_LINK = "vless://11111111-2222-3333-4444-555555555555@info.example.com:443?security=tls&type=ws#Info"


def test_emergency_link_is_encrypted_at_rest(tmp_path):
    store = Store(path=tmp_path / "profiles.json", data_dir=tmp_path)
    store.set_setting("emergency_link", LINK)
    raw = (tmp_path / "profiles.json").read_text(encoding="utf-8")
    assert LINK not in raw
    assert "example.com" not in raw

    reloaded = Store(path=tmp_path / "profiles.json", data_dir=tmp_path)
    assert reloaded.get_setting("emergency_link") == LINK


def test_emergency_link_validation():
    assert mw.MainWindow._valid_emergency_link(LINK) is True
    assert mw.MainWindow._valid_emergency_link(INFO_LINK) is False
    assert mw.MainWindow._valid_emergency_link("https://example.com/sub") is False
    assert mw.MainWindow._valid_emergency_link("") is False
    assert mw.MainWindow._valid_emergency_link("not-a-link") is False


def test_settings_dialog_saves_selected_and_shows_offline_qr(qt_app, monkeypatch):
    dialog = dialogs.SettingsDialog("fa", {}, selected_link=LINK)
    try:
        dialog._save_selected_emergency()
        assert dialog.emergency_edit.text() == LINK
        assert dialog.values()["emergency_link"] == LINK

        shown = {}

        class FakeShareDialog:
            def __init__(self, lang, text, copied_key="copied", parent=None, title=""):
                shown.update(lang=lang, text=text, title=title)

            def exec(self):
                return mw.QDialog.Accepted

        monkeypatch.setattr(dialogs, "ShareDialog", FakeShareDialog)
        dialog._show_emergency_qr()
        assert shown["text"] == LINK
        assert shown["title"] == dialog.tr_("emergency_qr_title")

        dialog.emergency_edit.setText(INFO_LINK)
        assert dialog._valid_emergency(dialog.emergency_edit.text()) is False
    finally:
        dialog.deleteLater()
        qt_app.processEvents()
