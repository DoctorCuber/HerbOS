#!/usr/bin/env python3
"""Build the private TV compositor against Debian 13's installed wlroots ABI."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from cursor_art import write_header

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
URL = "https://deb.debian.org/debian/pool/main/c/cage/cage_0.2.0.orig.tar.gz"
SHA = "9d3f659e0f19636a958f9e1bf4d22268d7e2705d7e2989888401ec443c1cb6c3"


def replace(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError(f"Unexpected Cage source in {path}")
    path.write_text(text.replace(old, new))


def have_debian_wlroots():
    return shutil.which("pkg-config") is not None and subprocess.run(
        ["pkg-config", "--exists", "wlroots-0.18"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0


def build_in_debian_container():
    """Ubuntu and other hosts ship a different wlroots ABI than the TV image."""
    if os.environ.get("HERBOS_OVERLAY_IN_DEBIAN") == "1":
        raise SystemExit("Debian 13 wlroots 0.18 is required to build herbos-cage")
    if shutil.which("docker") is None:
        raise SystemExit(
            "herbos-cage must be built against Debian 13 wlroots 0.18. "
            "Build on Debian 13, or install Docker so this script can use a Debian 13 container."
        )
    uid, gid = os.getuid(), os.getgid()
    print("Host wlroots is not Debian 13's 0.18 ABI. Building herbos-cage in debian:trixie.")
    subprocess.run(
        [
            "docker", "run", "--rm",
            "-v", f"{ROOT}:/src",
            "-w", "/src",
            "-e", "HERBOS_OVERLAY_IN_DEBIAN=1",
            "debian:trixie",
            "bash", "-lc",
            "export DEBIAN_FRONTEND=noninteractive; "
            "apt-get update && apt-get install -y --no-install-recommends "
            "meson ninja-build pkg-config gcc libc6-dev python3 python3-pil "
            "libwlroots-0.18-dev libwayland-dev libxkbcommon-dev wayland-protocols && "
            "python3 scripts/prepare-overlay.py && "
            f"chown -R {uid}:{gid} dist/herbos-cage dist/cage-LICENSE dist/cage_0.2.0.orig.tar.gz",
        ],
        check=True,
    )


def main():
    if not have_debian_wlroots():
        build_in_debian_container()
        return
    DIST.mkdir(exist_ok=True)
    archive = DIST / "cage_0.2.0.orig.tar.gz"
    if not archive.exists():
        with urlopen(URL, timeout=60) as response:
            archive.write_bytes(response.read())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise ValueError("Bad Cage source checksum")
    with TemporaryDirectory() as tmp:
        with tarfile.open(archive) as source:
            source.extractall(tmp, filter="data")
        root, = Path(tmp).glob("*/cage.c")
        root = root.parent
        shutil.copyfile(ROOT / "system/wayland/overlay.c", root / "overlay.c")
        shutil.copyfile(ROOT / "system/wayland/pointer.inc", root / "pointer.inc")
        write_header(root / "cursor_art.h")
        replace(root / "meson.build", "  'cage.c',", "  'cage.c', 'overlay.c',")
        replace(root / "server.h", "void server_terminate", """struct wlr_keyboard;
void tv_start(struct cg_server *);
void tv_stop(void);
void tv_position(void);
bool tv_key(struct cg_seat *, struct wlr_keyboard *, void *);
bool tv_pointer_enabled(void);
void tv_pointer_motion(struct cg_seat *);
void tv_pointer_button(struct cg_seat *, bool);
void tv_pointer_reset(void);
void server_terminate""")
        replace(root / "cage.c", "wl_display_run(server.wl_display);",
                "tv_start(&server);\n\twl_display_run(server.wl_display);\n\ttv_stop();")
        replace(root / "seat.c", "/* Translate from libinput keycode to an xkbcommon keycode. */",
                "if (tv_key(seat, keyboard, data)) {\n"
                "\t\twlr_idle_notifier_v1_notify_activity(seat->server->idle, seat->seat);\n\t\treturn;\n\t}")
        seat = root / "seat.c"
        for setter in ("set_xcursor(seat->cursor, seat->xcursor_manager, DEFAULT_XCURSOR)",
                       "set_surface(seat->cursor, event->surface, event->hotspot_x, event->hotspot_y)"):
            replace(seat, "wlr_cursor_" + setter, "if (!tv_pointer_enabled()) wlr_cursor_" + setter)
        replace(seat, "wlr_cursor_unset_image(seat->cursor);",
                "tv_pointer_reset();\n\t\twlr_cursor_unset_image(seat->cursor);")
        for line, event in [
            ("wlr_cursor_warp_absolute(seat->cursor, &event->pointer->base, event->x, event->y);",
             "if (dx || dy) tv_pointer_motion(seat);"),
            ("wlr_cursor_move(seat->cursor, &event->pointer->base, event->delta_x, event->delta_y);",
             "if (event->delta_x || event->delta_y) tv_pointer_motion(seat);"),
            ("struct wlr_pointer_axis_event *event = data;", "tv_pointer_motion(seat);"),
            ("struct wlr_pointer_button_event *event = data;",
             "tv_pointer_button(seat, event->state == WL_POINTER_BUTTON_STATE_PRESSED);"),
        ]:
            replace(seat, line, line + "\n\t" + event)
        replace(root / "output.c", "wlr_scene_output_commit(output->scene_output, NULL);",
                "tv_position();\n\twlr_scene_output_commit(output->scene_output, NULL);")
        replace(root / "server.h", "\tCAGE_MULTI_OUTPUT_MODE_LAST,\n",
                "\tCAGE_MULTI_OUTPUT_MODE_LAST,\n\tCAGE_MULTI_OUTPUT_MODE_MIRROR,\n")
        replace(root / "cage.c",
                '\t\t" -m last Use only the last connected output\\n"\n',
                '\t\t" -m last Use only the last connected output\\n"\n'
                '\t\t" -m mirror Show the same image on every connected output\\n"\n')
        replace(root / "cage.c",
                '\t\t\t} else if (strcmp(optarg, "extend") == 0) {\n'
                '\t\t\t\tserver->output_mode = CAGE_MULTI_OUTPUT_MODE_EXTEND;\n'
                '\t\t\t}\n',
                '\t\t\t} else if (strcmp(optarg, "extend") == 0) {\n'
                '\t\t\t\tserver->output_mode = CAGE_MULTI_OUTPUT_MODE_EXTEND;\n'
                '\t\t\t} else if (strcmp(optarg, "mirror") == 0) {\n'
                '\t\t\t\tserver->output_mode = CAGE_MULTI_OUTPUT_MODE_MIRROR;\n'
                '\t\t\t}\n')
        replace(root / "output.h",
                "void output_set_window_title(struct cg_output *output, const char *title);\n",
                "void output_set_window_title(struct cg_output *output, const char *title);\n"
                "void output_get_layout_box(struct cg_server *server, struct wlr_box *box);\n")
        replace(root / "output.c",
                '#include <wlr/types/wlr_output_layout.h>\n',
                '#include <wlr/types/wlr_output_layout.h>\n#include <wlr/util/box.h>\n')
        replace(root / "output.c",
                "static void\noutput_enable(struct cg_output *output)\n",
                """static struct cg_output *
mirror_primary(struct cg_server *server)
{
	struct cg_output *output;
	struct cg_output *primary = NULL;

	wl_list_for_each (output, &server->outputs, link) {
		if (output->wlr_output->enabled) {
			primary = output;
		}
	}
	return primary;
}

static void
output_mirror_layout(struct cg_server *server)
{
	struct cg_output *primary = mirror_primary(server);
	struct cg_output *output;

	if (!primary || primary->wlr_output->width <= 0 || primary->wlr_output->height <= 0) {
		return;
	}

	wl_list_for_each (output, &server->outputs, link) {
		struct wlr_output *wlr_output = output->wlr_output;
		float scale = 1.0f;

		if (!wlr_output->enabled || !output->scene_output) {
			continue;
		}
		if (output != primary && wlr_output->width > 0 && wlr_output->height > 0) {
			float scale_x = (float)wlr_output->width / (float)primary->wlr_output->width;
			float scale_y = (float)wlr_output->height / (float)primary->wlr_output->height;
			scale = scale_x < scale_y ? scale_x : scale_y;
			if (scale <= 0.0f) {
				scale = 1.0f;
			}
		}
		if (wlr_output->scale != scale) {
			struct wlr_output_state state = {0};
			wlr_output_state_set_scale(&state, scale);
			wlr_output_commit_state(wlr_output, &state);
		}
		output_layout_add(output, 0, 0);
	}
}

void
output_get_layout_box(struct cg_server *server, struct wlr_box *box)
{
	if (server->output_mode == CAGE_MULTI_OUTPUT_MODE_MIRROR) {
		struct cg_output *primary = mirror_primary(server);
		if (primary) {
			wlr_output_layout_get_box(server->output_layout, primary->wlr_output, box);
			return;
		}
	}
	wlr_output_layout_get_box(server->output_layout, NULL, box);
}

static void
output_enable(struct cg_output *output)
""")
        replace(root / "output.c",
                "	if (wlr_output_commit_state(wlr_output, &state)) {\n"
                "		output_layout_add_auto(output);\n"
                "	}\n"
                "\n"
                "	update_output_manager_config(output->server);\n"
                "}\n",
                "	if (wlr_output_commit_state(wlr_output, &state)) {\n"
                "		if (output->server->output_mode == CAGE_MULTI_OUTPUT_MODE_MIRROR) {\n"
                "			output_mirror_layout(output->server);\n"
                "		} else {\n"
                "			output_layout_add_auto(output);\n"
                "		}\n"
                "	}\n"
                "\n"
                "	update_output_manager_config(output->server);\n"
                "}\n")
        replace(root / "output.c",
                "	free(output);\n"
                "\n"
                "	if (wl_list_empty(&server->outputs) && was_nested_output) {\n",
                "	free(output);\n"
                "\n"
                "	if (server->output_mode == CAGE_MULTI_OUTPUT_MODE_MIRROR) {\n"
                "		output_mirror_layout(server);\n"
                "		view_position_all(server);\n"
                "	}\n"
                "\n"
                "	if (wl_list_empty(&server->outputs) && was_nested_output) {\n")
        replace(root / "output.c",
                "	wlr_log(WLR_DEBUG, \"Enabling new output %s\", wlr_output->name);\n"
                "	if (wlr_output_commit_state(wlr_output, &state)) {\n"
                "		output_layout_add_auto(output);\n"
                "	}\n",
                "	wlr_log(WLR_DEBUG, \"Enabling new output %s\", wlr_output->name);\n"
                "	if (wlr_output_commit_state(wlr_output, &state)) {\n"
                "		if (server->output_mode == CAGE_MULTI_OUTPUT_MODE_MIRROR) {\n"
                "			output_mirror_layout(server);\n"
                "		} else {\n"
                "			output_layout_add_auto(output);\n"
                "		}\n"
                "	}\n")
        replace(root / "view.c",
                "	wlr_output_layout_get_box(view->server->output_layout, NULL, &layout_box);\n",
                "	output_get_layout_box(view->server, &layout_box);\n")
        subprocess.run(["meson", "setup", "build", "--wrap-mode=nodownload", "--buildtype=release",
                        "-Dman-pages=disabled"], cwd=root, check=True)
        subprocess.run(["meson", "compile", "-C", "build"], cwd=root, check=True)
        shutil.copy2(root / "LICENSE", DIST / "cage-LICENSE")
        shutil.copy2(root / "build/cage", DIST / "herbos-cage")


if __name__ == "__main__":
    main()
