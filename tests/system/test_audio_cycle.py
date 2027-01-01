"""Audio output cycling must move between real choices and refuse a single-output no-op."""
import asyncio
import sys
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "system/app-adapter"))
import herbos_app_manager as app
import herbos_v11_routes as routes
from herbos_database import HerbOSDatabase


SPEAKERS = {
    "id": "alsa_output.pci.analog-stereo",
    "name": "alsa_output.pci.analog-stereo",
    "description": "Speakers",
    "active": True,
    "type": "analog",
}
HDMI = {
    "id": "alsa_output.pci.hdmi-stereo",
    "name": "alsa_output.pci.hdmi-stereo",
    "description": "HDMI TV",
    "active": False,
    "type": "hdmi",
}


def _manager(monkeypatch, tmp_path):
    monkeypatch.setattr(app.UniversalAppAdapterManager, "_resolve_state_path", lambda _: tmp_path / "state.json")
    return app.UniversalAppAdapterManager()


def test_cycle_switches_between_two_outputs(monkeypatch, tmp_path):
    manager = _manager(monkeypatch, tmp_path)
    outputs = [dict(HDMI), dict(SPEAKERS)]
    selected = []

    monkeypatch.setattr(manager, "list_audio_outputs", lambda: [dict(item) for item in outputs])

    def select(sink_id):
        selected.append(sink_id)
        for item in outputs:
            item["active"] = item["id"] == sink_id
        active = next(item["description"] for item in outputs if item["active"])
        return {
            "ok": True,
            "sinkId": sink_id,
            "activeSink": active,
            "sinks": [dict(item) for item in outputs],
            "volumePercent": 80,
            "muted": False,
            "message": f"Audio output switched to {active}",
        }

    monkeypatch.setattr(manager, "set_audio_sink", select)
    result = manager.cycle_next_audio_sink()
    assert result["ok"] is True
    assert selected == [HDMI["id"]]
    assert result["activeSink"] == "HDMI TV"

    result = manager.cycle_next_audio_sink()
    assert result["ok"] is True
    assert selected == [HDMI["id"], SPEAKERS["id"]]
    assert result["activeSink"] == "Speakers"


def test_cycle_refuses_noop_when_only_one_output_exists(monkeypatch, tmp_path):
    manager = _manager(monkeypatch, tmp_path)
    monkeypatch.setattr(manager, "list_audio_outputs", lambda: [dict(SPEAKERS)])
    called = []
    monkeypatch.setattr(manager, "set_audio_sink", lambda sink_id: called.append(sink_id) or {"ok": True})

    result = manager.cycle_next_audio_sink()
    assert result["ok"] is False
    assert result["message"] == "No other audio output available"
    assert called == []

    monkeypatch.setattr(manager, "list_audio_outputs", lambda: [])
    empty = manager.cycle_next_audio_sink()
    assert empty["ok"] is False
    assert empty["message"] == "No other audio output available"
    assert called == []


def test_telemetry_reports_the_same_outputs_as_settings(monkeypatch, tmp_path):
    manager = _manager(monkeypatch, tmp_path)
    monkeypatch.setattr(manager, "list_audio_sinks", lambda: [dict(SPEAKERS)])
    monkeypatch.setattr(manager, "list_audio_outputs", lambda: [dict(HDMI), dict(SPEAKERS)])
    monkeypatch.setattr(manager, "_read_live_system_volume", lambda: None)
    monkeypatch.setattr(manager.remote_mgr, "discover_remote_devices", lambda: [])

    telemetry = manager.get_telemetry()
    sinks = manager.list_audio_outputs()
    assert telemetry["audioSinks"] == sinks
    assert [item["id"] for item in telemetry["audioSinks"]] == [HDMI["id"], SPEAKERS["id"]]
    assert telemetry["activeAudioSink"] == "Speakers"


def test_audio_cycle_http_route_uses_the_real_cycle_path(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "DISPLAY_RUN", tmp_path)
    monkeypatch.setattr(routes, "HerbOSDatabase", lambda: HerbOSDatabase(db_path=tmp_path / "tv.db"))
    monkeypatch.setattr(app.UniversalAppAdapterManager, "_resolve_state_path", lambda _: tmp_path / "state.json")

    async def run():
        server = app.create_app()
        manager = server["manager"]
        outputs = [dict(HDMI), dict(SPEAKERS)]
        selected = []
        monkeypatch.setattr(manager, "list_audio_outputs", lambda: [dict(item) for item in outputs])

        def select(sink_id):
            selected.append(sink_id)
            for item in outputs:
                item["active"] = item["id"] == sink_id
            active = next(item["description"] for item in outputs if item["active"])
            return {
                "ok": True,
                "sinkId": sink_id,
                "activeSink": active,
                "sinks": [dict(item) for item in outputs],
                "volumePercent": 80,
                "muted": False,
                "message": f"Audio output switched to {active}",
            }

        monkeypatch.setattr(manager, "set_audio_sink", select)
        async with TestClient(TestServer(server)) as client:
            switched = await client.post("/api/audio/cycle", json={})
            body = await switched.json()
            assert switched.status == 200
            assert body["ok"] is True
            assert body["activeSink"] == "HDMI TV"
            assert selected == [HDMI["id"]]

            outputs[:] = [dict(SPEAKERS)]
            refused = await client.post("/api/audio/cycle", json={})
            refused_body = await refused.json()
            assert refused_body["ok"] is False
            assert refused_body["message"] == "No other audio output available"
            assert selected == [HDMI["id"]]

    asyncio.run(run())
