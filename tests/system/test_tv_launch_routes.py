import asyncio
import sys
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "system" / "app-adapter"))
import herbos_app_manager as app_mgr_mod
from herbos_database import HerbOSDatabase
from herbos_home_assistant import HomeAssistantClient


def test_remote_launch_routes_and_search(tmp_path: Path, monkeypatch):
    """Exercise the TV app, keyboard and remote routes without launching apps on the test host."""
    monkeypatch.setenv("HERBOS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("HERBOS_PROFILES_ROOT", str(tmp_path / "profiles"))
    monkeypatch.setenv("HERBOS_ANDROID_SHARED", str(tmp_path / "HerbOS-Shared"))
    import herbos_v11_routes as routes
    monkeypatch.setattr(routes, "HerbOSDatabase", lambda: HerbOSDatabase(db_path=tmp_path / "herbos.db"))
    monkeypatch.setattr(routes, "HomeAssistantClient", lambda: HomeAssistantClient(secret_path=tmp_path / "ha.json"))

    async def run():
        app = app_mgr_mod.create_app()
        manager = app["manager"]
        assert "herbos_waydroid" not in app and "herbos_hybrid_apps" not in app
        calls = []

        def switch(app_id, query="", reason=""):
            calls.append((app_id, query))
            return True

        monkeypatch.setattr(manager, "request_supervisor_switch", switch)
        monkeypatch.setattr(manager, "is_supervisor_active", lambda: True)
        async with TestClient(TestServer(app)) as client:
            keyboard = await client.post("/api/osk/request", json={
                "inputYRatio": 0.8, "fieldType": "password", "initialValue": "private",
            })
            meta = await keyboard.json()
            assert meta["dockPosition"] == "top" and meta["initialValue"] == ""
            committed = await client.post("/api/osk/commit", json={"text": "example", "submit": True})
            result = await committed.json()
            assert result["ok"] and result["length"] == 7 and "text" not in result
            assert "text" not in manager.osk_svc.committed_history[-1]
            for native_id in ("kodi", "jellyfin"):
                with monkeypatch.context() as patch:
                    patch.setattr(manager, "get_active_supervised_app", lambda: native_id)
                    patch.setattr(manager.kodi_remote, "send", lambda key, active: key == "OK" and active())
                    remote = await client.post("/api/remote/event", json={
                        "action": "OK", "deviceName": "HDMI-CEC TV Remote", "type": "REMOTE_KEY",
                    })
                    assert (await remote.json()) == {"ok": True, "broadcasted": 0}
                    assert await manager.route_native_remote("MENU")
                    assert calls[-1] == ("launcher", "/?controls=1")

            with monkeypatch.context() as patch:
                patch.setattr(manager, "get_active_supervised_app", lambda: "mirror")
                before = len(calls)
                patch.setattr(manager, "display_key", lambda key: key == "MENU")
                assert await manager.route_native_remote("MENU")
                assert len(calls) == before
                reply = await client.post("/api/remote/event", json={
                    "action": "BACK", "deviceName": "HDMI-CEC TV Remote", "type": "REMOTE_KEY",
                })
                assert (await reply.json())["ok"]
                assert calls[before:] == [("launcher", "")]

            async def launch(app_id, search=""):
                return await client.post("/api/apps/launch", json={
                    "appId": app_id, "spawnRealProcess": True, "search": search,
                })

            for app_id in ("youtube", "netflix", "primevideo", "espn", "disneyplus", "hbomax",
                           "hulu", "peacock", "jiohotstar", "spotify",
                           "sonyliv", "kodi", "plex", "jellyfin", "browser", "mirror"):
                reply = await launch(app_id)
                data = await reply.json()
                assert reply.status == 200 and data["ok"] and data["supervised"], (app_id, data)
                assert calls[-1] == (app_id, "")
            search_prefixes = {
                "youtube": "https://www.youtube.com/tv#/search?q=",
                "netflix": "https://www.netflix.com/search?q=",
                "primevideo": "https://www.primevideo.com/search?phrase=",
                "espn": "https://www.espn.com/search/_/q/",
                "disneyplus": "https://www.disneyplus.com/search?q=",
                "hbomax": "https://play.max.com/search?q=",
                "hulu": "https://www.hulu.com/search?q=",
                "peacock": "https://www.peacocktv.com/search?q=",
                "spotify": "https://open.spotify.com/search/",
                "browser": "https://www.google.com/search?q=",
            }
            for app_id, prefix in search_prefixes.items():
                reply = await launch(app_id, "A & B/#")
                assert reply.status == 200 and calls[-1] == (app_id, prefix + "A%20%26%20B%2F%23")
            assert calls[-1] == ("browser", "https://www.google.com/search?q=A%20%26%20B%2F%23")
            assert app_mgr_mod.APP_REGISTRY["browser"]["url"] == "https://www.google.com/"
            assert (await launch("kodi", "test")).status == 400
            catalog = await (await client.get("/api/apps/managed")).json()
            assert {item["appId"] for item in catalog["apps"]} == set(app_mgr_mod.APP_REGISTRY)
            assert "youtube" in app_mgr_mod.APP_REGISTRY
            for app_id in ("espn", "disneyplus", "hbomax", "hulu", "peacock"):
                assert app_id in app_mgr_mod.APP_REGISTRY
            count = len(calls)
            assert (await launch("android:com.example.tv")).status == 404
            assert len(calls) == count
            for route in ("/api/android/metrics", "/api/android/apps", "/api/android/status"):
                assert (await client.get(route)).status == 404
            assert all("/api/android" not in str(r.resource) for r in app.router.routes())
            monkeypatch.setattr(manager, "request_supervisor_switch", lambda *args, **kwargs: False)
            assert (await launch("netflix")).status == 503

    asyncio.run(run())


def test_tv_boot_and_app_switcher_have_no_package_runtime():
    for path in ("system/scripts/herbos-app-supervisor", "system/scripts/herbos-launch-app",
                 "system/wayland/herbos-session.sh", "system/app-adapter/herbos_app_manager.py",
                 "system/app-adapter/herbos_v11_routes.py"):
        content = (REPO_ROOT / path).read_text().lower()
        for tag in ("waydroid", "android:", "herbos_android", "/api/android", "keeper_pid"):
            assert tag not in content, (path, tag)
    assert app_mgr_mod.APP_REGISTRY["youtube"]["url"] == "https://www.youtube.com/tv"
    assert app_mgr_mod.APP_REGISTRY["kodi"]["url"] == "native://kodi"
    assert app_mgr_mod.APP_REGISTRY["jellyfin"]["url"] == "native://jellyfin"
    supervisor = (REPO_ROOT / "system/scripts/herbos-app-supervisor").read_text(encoding="utf-8")
    launch = (REPO_ROOT / "system/scripts/herbos-launch-app").read_text(encoding="utf-8")
    stop = (REPO_ROOT / "system/scripts/herbos-graceful-browser-stop").read_text(encoding="utf-8")
    for app_id, url in (
        ("espn", "https://www.espn.com/watch/"),
        ("disneyplus", "https://www.disneyplus.com/"),
        ("hbomax", "https://www.max.com/"),
        ("hulu", "https://www.hulu.com/"),
        ("peacock", "https://www.peacocktv.com/"),
    ):
        assert app_mgr_mod.APP_REGISTRY[app_id]["url"] == url
        assert app_id in supervisor
        assert f"    {app_id})" in launch
        assert url in launch
        assert app_id in stop
    assert not (REPO_ROOT / "system/services/herbos-waydroid.service").exists()
    assert 'BROWSER_BIN="/usr/bin/chromium"' in launch
    assert "/opt/brave.com/brave/brave" in launch
    assert 'if [ "${PROFILE_SLUG}" = browser ]; then' in launch
    assert "    browser)" in launch
    assert "/usr/bin/chromium" in launch
    assert "brave" in stop
    packages = (REPO_ROOT / "installer/package-lists/herbos.list.chroot").read_text(encoding="utf-8")
    assert "chromium" in packages.splitlines()
    assert "brave-browser" in packages.splitlines()


def test_upgrade_cleanup_requires_a_matching_snapshot_and_preserves_user_data(tmp_path):
    import json
    import runpy
    retire = runpy.run_path(str(REPO_ROOT / "scripts/ota-migrations/retire_legacy.py"))["migrate"]
    version = tmp_path / "etc/herbos/version"
    version.parent.mkdir(parents=True)
    version.write_text("1.5.0-beta.2")
    package = tmp_path / "opt/herbos/system/app-adapter/herbos_android_routes.py"
    package.parent.mkdir(parents=True)
    package.write_text("# previous code")
    image = tmp_path / "var/lib/waydroid/images/system.img"
    image.parent.mkdir(parents=True)
    image.write_text("keep")
    (package.parent / "herbos_waydroid_manager.py").symlink_to(image)
    info = tmp_path / "var/lib/herbos/ota/rollback/1.5.0-beta.1/recovery.json"
    info.parent.mkdir(parents=True)
    record = {"fromVersion": "1.5.0-beta.1", "toVersion": "1.3.5", "status": "applied", "backedUpFiles": []}
    info.write_text(json.dumps(record))
    retire(tmp_path)
    assert package.exists()
    record["toVersion"] = version.read_text()
    info.write_text(json.dumps(record))
    retire(tmp_path)
    retire(tmp_path)
    assert not package.exists() and image.read_text() == "keep"
    assert (package.parent / "herbos_waydroid_manager.py").is_symlink()
    rel = str(package.relative_to(tmp_path))
    assert json.loads(info.read_text())["backedUpFiles"] == [rel]
    assert (info.parent / "files" / rel).read_text() == "# previous code"


def test_identity_migration_moves_previous_paths_onto_herbos(tmp_path):
    import runpy
    migrate = runpy.run_path(str(REPO_ROOT / "scripts/ota-migrations/retire_legacy.py"))["migrate_identity"]
    (tmp_path / "etc/rltv").mkdir(parents=True)
    (tmp_path / "etc/rltv/version").write_text("1.6.4\n")
    (tmp_path / "etc/rltv/ota.conf").write_text("OTA_PRODUCT=HerbOS\n")
    (tmp_path / "var/lib/rltv/ota").mkdir(parents=True)
    (tmp_path / "opt/rltv/system").mkdir(parents=True)
    (tmp_path / "etc/hostname").write_text("rltv-os\n")
    migrate(tmp_path)
    assert (tmp_path / "etc/herbos/version").read_text() == "1.6.4\n"
    assert (tmp_path / "etc/herbos/ota.conf").read_text() == "OTA_PRODUCT=HerbOS\n"
    assert (tmp_path / "var/lib/herbos/ota").is_dir()
    assert (tmp_path / "opt/herbos/system").is_dir()
    assert (tmp_path / "etc/hostname").read_text() == "herbos\n"
    assert (tmp_path / "etc/rltv").is_symlink()
    assert (tmp_path / "opt/rltv").is_symlink()
    assert (tmp_path / "var/lib/rltv").is_symlink()
