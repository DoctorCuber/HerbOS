"""HerbOS mirrors the compositor image when more than one display is connected."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_session_starts_the_overlay_compositor_in_mirror_mode():
    session = (ROOT / "system/wayland/herbos-session.sh").read_text()
    assert 'COMPOSITOR_ARGS+=(-m mirror)' in session
    assert 'dbus-run-session -- "$COMPOSITOR" "${COMPOSITOR_ARGS[@]}" -- "$LAUNCH_CMD"' in session
    assert "exec dbus-run-session -- cage -s --" in session


def test_overlay_build_adds_cage_mirror_mode():
    source = (ROOT / "scripts/prepare-overlay.py").read_text()
    assert "CAGE_MULTI_OUTPUT_MODE_MIRROR" in source
    assert '-m mirror' in source
    assert "output_mirror_layout" in source
    assert "output_layout_add(output, 0, 0)" in source
    assert "output_get_layout_box" in source


def test_overlay_positions_controls_on_the_mirrored_primary_output():
    overlay = (ROOT / "system/wayland/overlay.c").read_text()
    assert "output_get_layout_box(tv.server, &box)" in overlay
