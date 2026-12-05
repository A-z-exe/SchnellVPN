"""Profile storage writes credentials; on Linux the file must stay private."""

import os
import stat

import pytest

from schnellvpn.core.models import VpnServer
from schnellvpn.core.store import Store


def _server(name, source=""):
    return VpnServer(0, name, "VLESS",
                     f"vless://id@example.com:443?type=tcp#{name}", source=source)


def test_each_subscription_gets_its_own_profile(tmp_path):
    store = Store(path=tmp_path / "profiles.json")
    first = store.add_subscription_profile("https://a.example/sub",
                                           [_server("normal"), _server("info")])
    second = store.add_subscription_profile("https://b.example/sub", [_server("other")])

    assert [p.id for p in store.profiles] == [1, 2]
    assert first.subscription_urls == ["https://a.example/sub"]
    assert second.subscription_urls == ["https://b.example/sub"]
    assert {s.source for s in first.servers} == {"https://a.example/sub"}
    assert store.current_profile_id == 2
    # Profile 1 keeps its own servers after the second subscription is added.
    assert {s.name for s in store.profiles[0].servers} == {"normal", "info"}


def test_update_profile_changes_name_and_subscription_url(tmp_path):
    store = Store(path=tmp_path / "profiles.json")
    profile = store.add_subscription_profile("https://old.example/sub", [_server("a")])

    store.update_profile(profile.id, "My link", ["https://new.example/sub"])

    assert store.profiles[0].name == "My link"
    assert store.profiles[0].subscription_urls == ["https://new.example/sub"]
    assert store.profiles[0].servers[0].source == "https://new.example/sub"


def test_delete_profile_renumbers_the_rest(tmp_path):
    store = Store(path=tmp_path / "profiles.json")
    store.add_subscription_profile("https://a.example/sub", [_server("a")])
    store.add_subscription_profile("https://b.example/sub", [_server("b")])
    third = store.add_subscription_profile("https://c.example/sub", [_server("c")])
    assert store.current_profile_id == 3

    store.delete_profile(2)

    assert [p.id for p in store.profiles] == [1, 2]
    assert [p.subscription_urls[0] for p in store.profiles] == [
        "https://a.example/sub", "https://c.example/sub"
    ]
    # Deleting the active profile selects the next one (old 3 became 2).
    assert store.current_profile_id == 2


def test_delete_last_profile_resets_to_empty_default(tmp_path):
    """Deleting the only profile must fully clear configs, not silently fail."""
    store = Store(path=tmp_path / "profiles.json")
    profile = store.add_subscription_profile("https://a.example/sub", [_server("a")])

    store.delete_profile(profile.id)

    assert len(store.profiles) == 1
    assert store.profiles[0].servers == []
    assert store.profiles[0].subscription_urls == []
    assert store.current_profile_id == 1


def test_update_profile_removing_url_drops_its_servers(tmp_path):
    """Editing a profile and removing its sub link deletes that link's servers."""
    store = Store(path=tmp_path / "profiles.json")
    profile = store.add_subscription_profile("https://old.example/sub", [_server("a")])

    store.update_profile(profile.id, profile.name, [])

    assert store.profiles[0].subscription_urls == []
    assert store.profiles[0].servers == []
    assert store.profiles[0].selected_server_id == 0


def test_update_profile_keeps_manual_servers_when_url_removed(tmp_path):
    store = Store(path=tmp_path / "profiles.json")
    profile = store.add_subscription_profile("https://old.example/sub", [_server("a")])
    manual = _server("manual", source="manual")
    profile.servers.append(manual)

    store.update_profile(profile.id, profile.name, [])

    assert [s.name for s in store.profiles[0].servers] == ["manual"]


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions only")
def test_profile_file_and_dir_are_private(tmp_path):
    path = tmp_path / "cfg" / "profiles.json"
    Store(path=path).save()

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_legacy_default_ports_migrate_to_new_range(tmp_path):
    """Pre-1.7.7 files stored the 10808/10809 defaults; loading must move
    them to 20808/20809 so both apps can co-exist with v2rayN."""
    path = tmp_path / "profiles.json"
    seed = Store(path=path)
    seed.settings["socks_port"] = 10808
    seed.settings["http_port"] = 10809
    seed.save()

    loaded = Store(path=path)
    assert loaded.settings["socks_port"] == 20808
    assert loaded.settings["http_port"] == 20809
    # Migration is idempotent once the new values are persisted.
    loaded.save()
    assert Store(path=path).settings["socks_port"] == 20808


def test_custom_ports_are_never_migrated(tmp_path):
    path = tmp_path / "profiles.json"
    seed = Store(path=path)
    seed.settings["socks_port"] = 12345
    seed.settings["http_port"] = 12346
    seed.save()

    loaded = Store(path=path)
    assert loaded.settings["socks_port"] == 12345
    assert loaded.settings["http_port"] == 12346
