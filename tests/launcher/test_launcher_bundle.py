from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def test_launcher_production_build_artifacts():
    dist = ROOT / "launcher" / "dist"
    assert (dist / "index.html").exists(), "Compiled index.html must exist"
    assert (dist / "herbos-logo.svg").exists(), "OS branding logo must exist in dist"
    for app_id in ["youtube", "netflix", "primevideo", "espn", "disneyplus", "hbomax", "hulu", "peacock", "jiohotstar", "spotify", "kodi", "plex", "jellyfin", "browser", "settings"]:
        assert (dist / f"icons-{app_id}.svg").exists(), f"Missing icon for {app_id}"
