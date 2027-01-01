"""Offscreen checks for desktop Trader mode and its kill switch."""

from __future__ import annotations

import gc
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import schnellvpn.ui.main_window as mw
from shiboken6 import delete as delete_qt

from schnellvpn.core.models import VpnServer
from schnellvpn.core.store import Store


class FakeKillSwitch:
    def __init__(self):
        self.active = False

    def enable(self):
        self.active = True
        return True

    def disable(self):
        self.active = False


class FakeClient:
    """Accepts every link except the ones listed in `bad_links`."""

    def __init__(self, bad_links=()):
        self.bad_links = set(bad_links)
        self.running = False
        self.link = ""
        self.stats_server = ""
        self.kill_switch = FakeKillSwitch()
        self.blackhole_calls = 0
        self.disconnect_calls = 0
        self.socks_port = 10808
        self.http_port = 10809
        self.tun_active = False

    def connect(
        self, link, socks_port, http_port, use_system_proxy, tun=False, heavy=False
    ):
        if link in self.bad_links:
            raise RuntimeError("boom")
        self.link = link
        self.running = True
        return 40

    def disconnect(self):
        self.running = False
        self.disconnect_calls += 1
        self.kill_switch.disable()

    def blackhole(self, socks_port=10808, http_port=10809):
        self.running = False
        self.kill_switch.enable()
        self.blackhole_calls += 1

    def logs(self, max_bytes=20000):
        return ""


def pump(app, predicate, timeout=6.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return predicate()


@pytest.fixture(scope="module", autouse=True)
def settle(qt_app):
    yield
    for _ in range(10):
        qt_app.processEvents()
    gc.collect()


@pytest.fixture(autouse=True)
def fast_reconnects(monkeypatch):
    monkeypatch.setattr(mw, "RECONNECT_DELAYS", (0, 0, 0, 0, 0))


def server(server_id, name):
    return VpnServer(id=server_id, name=name, label="VMess", link=f"vmess://{name}")


def make_window(tmp_path, qt_app, servers, bad_links=()):
    store = Store(path=tmp_path / "profiles.json", data_dir=tmp_path)
    store.profile.servers = servers
    store.profile.selected_server_id = servers[0].id
    store.set_setting("always_on", False)
    store.set_setting("smart_connect", True)
    store.set_setting("mr_network", True)
    store.set_setting("trader", True)
    window = mw.MainWindow(store, tmp_path)
    window.client = FakeClient(bad_links)
    return window


def test_trader_blocks_and_retries_same_server_without_failover(tmp_path, qt_app):
    servers = [server(1, "primary"), server(2, "backup")]
    window = make_window(tmp_path, qt_app, servers, bad_links={"vmess://primary"})
    try:
        window._connect_clicked()
        assert pump(qt_app, lambda: window.client.blackhole_calls >= 1)
        assert window.client.kill_switch.active is True
        assert window.state == mw.STATE_RECONNECTING
        assert window.client.link != "vmess://backup"
        assert window.store.profile.selected_server_id == 1
        # The server comes back: the same config reconnects and the kill
        # switch is lifted once the tunnel is verified.
        window.client.bad_links.clear()
        assert pump(qt_app, lambda: window.state == mw.STATE_CONNECTED)
        assert window.current_server.id == 1
        assert window.client.link == "vmess://primary"
        assert pump(qt_app, lambda: window.client.kill_switch.active is False)
        assert window._trader_blocked is False
    finally:
        window.shutdown()
        delete_qt(window)


def test_trader_drop_blocks_internet_until_reconnect(tmp_path, qt_app):
    servers = [server(1, "primary"), server(2, "backup")]
    window = make_window(tmp_path, qt_app, servers)
    window.client.running = True
    window.current_server = servers[0]
    window.state = mw.STATE_CONNECTED
    window.client.kill_switch.active = False
    window.client.bad_links.add("vmess://primary")
    try:
        window._start_recovery()
        assert pump(qt_app, lambda: window.client.blackhole_calls >= 1)
        assert window.client.kill_switch.active is True
        assert window.current_server.id == 1
        assert window.state == mw.STATE_RECONNECTING
        window.client.bad_links.clear()
        assert pump(qt_app, lambda: window.state == mw.STATE_CONNECTED)
        assert window.current_server.id == 1
        assert pump(qt_app, lambda: window.client.kill_switch.active is False)
    finally:
        window.shutdown()
        delete_qt(window)


def test_trader_disconnect_prompt_keep_blocked(tmp_path, qt_app, monkeypatch):
    servers = [server(1, "primary")]
    window = make_window(tmp_path, qt_app, servers)
    window.client.running = True
    window.current_server = servers[0]
    window.state = mw.STATE_CONNECTED
    monkeypatch.setattr(window, "_ask_trader_disconnect", lambda: "block")
    try:
        window._connect_clicked()
        assert pump(qt_app, lambda: window.state == mw.STATE_IDLE and not window._busy)
        assert window._trader_blocked is True
        assert window.client.kill_switch.active is True
        assert window.client.disconnect_calls == 0

        # Pressing Connect again in blocked state reconnects the same server.
        window._connect_clicked()
        assert pump(qt_app, lambda: window.state == mw.STATE_CONNECTED)
        assert window.current_server.id == 1
        assert pump(qt_app, lambda: window.client.kill_switch.active is False)
    finally:
        window.shutdown()
        delete_qt(window)


def test_trader_disconnect_prompt_release_and_cancel(tmp_path, qt_app, monkeypatch):
    servers = [server(1, "primary")]
    window = make_window(tmp_path, qt_app, servers)
    window.client.running = True
    window.current_server = servers[0]
    window.state = mw.STATE_CONNECTED
    choice = {"value": "cancel"}
    monkeypatch.setattr(window, "_ask_trader_disconnect", lambda: choice["value"])
    try:
        window._connect_clicked()
        assert window.state == mw.STATE_CONNECTED
        assert window.client.running is True
        assert window.client.disconnect_calls == 0

        choice["value"] = "release"
        window._connect_clicked()
        assert pump(qt_app, lambda: window.state == mw.STATE_IDLE and not window._busy)
        assert window._trader_blocked is False
        assert window.client.kill_switch.active is False
        assert window.client.disconnect_calls == 1
    finally:
        window.shutdown()
        delete_qt(window)


def test_trader_quit_requires_confirmation(tmp_path, qt_app, monkeypatch):
    servers = [server(1, "primary")]
    window = make_window(tmp_path, qt_app, servers)
    window.client.running = True
    window.current_server = servers[0]
    window.state = mw.STATE_CONNECTED
    answers = {"value": False}
    monkeypatch.setattr(window, "_confirm_trader_release", lambda _key: answers["value"])
    try:
        window.close()
        assert window.client.running is True
        answers["value"] = True
        window.close()
        assert window.client.kill_switch.active is False
    finally:
        window.shutdown()
        delete_qt(window)


def test_trader_off_while_blocked_releases_internet(tmp_path, qt_app, monkeypatch):
    servers = [server(1, "primary")]
    window = make_window(tmp_path, qt_app, servers)
    window.client.running = True
    window.current_server = servers[0]
    window.state = mw.STATE_CONNECTED
    monkeypatch.setattr(window, "_ask_trader_disconnect", lambda: "block")
    try:
        window._connect_clicked()
        assert pump(qt_app, lambda: window._trader_blocked and not window._busy)

        class FakeDialog:
            def __init__(self, *args, **kwargs):
                pass

            def exec(self):
                return mw.QDialog.Accepted

            def values(self):
                return {
                    "language": "fa",
                    "theme": "dark",
                    "socks_port": 10808,
                    "http_port": 10809,
                    "use_system_proxy": True,
                    "use_tun": False,
                    "minimize_to_tray": True,
                    "smart_connect": True,
                    "always_on": False,
                    "mr_network": True,
                    "trader": False,
                }

        monkeypatch.setattr(mw, "SettingsDialog", FakeDialog)
        window._open_settings()
        assert window.store.get_setting("trader", False) is False
        assert pump(qt_app, lambda: not window._trader_blocked and not window._busy)
        assert window.client.kill_switch.active is False
        assert window.client.disconnect_calls == 1
    finally:
        window.shutdown()
        delete_qt(window)
