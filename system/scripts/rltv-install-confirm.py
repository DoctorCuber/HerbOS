"""Confirm one disk on the live console. Only an explicit Install + Enter succeeds."""
import curses
import os
import select
import sys
import time
from pathlib import Path

BACK = 10  # Return to disk selection. Any other nonzero exit aborts the installer.


def clean(text):
    return " ".join("".join(c if " " <= c <= "~" else " " for c in text).split())


def console_keys():
    """Use individual Linux key-down events, without parsing terminal escape bytes."""
    import evdev
    from evdev import ecodes as ec

    keys = {
        ec.KEY_LEFT: curses.KEY_LEFT, ec.KEY_UP: curses.KEY_UP,
        ec.KEY_RIGHT: curses.KEY_RIGHT, ec.KEY_DOWN: curses.KEY_DOWN,
        ec.BTN_DPAD_LEFT: curses.KEY_LEFT, ec.BTN_DPAD_UP: curses.KEY_UP,
        ec.BTN_DPAD_RIGHT: curses.KEY_RIGHT, ec.BTN_DPAD_DOWN: curses.KEY_DOWN,
        ec.KEY_TAB: 9, ec.KEY_ENTER: 10, ec.KEY_KPENTER: 10, ec.KEY_OK: 10,
        ec.KEY_SELECT: 10, ec.KEY_BACK: 27, ec.KEY_ESC: 27, ec.KEY_BACKSPACE: 27,
        ec.KEY_HOME: curses.KEY_HOME, ec.KEY_HOMEPAGE: curses.KEY_HOME,
        getattr(ec, "BTN_A", ec.BTN_SOUTH): 10, getattr(ec, "BTN_SOUTH", 0x130): 10,
        getattr(ec, "BTN_B", ec.BTN_EAST): 27, getattr(ec, "BTN_EAST", 0x131): 27,
    }
    hat_x = getattr(ec, "ABS_HAT0X", 16)
    hat_y = getattr(ec, "ABS_HAT0Y", 17)

    def abs_codes(dev):
        codes = set()
        for item in dev.capabilities().get(ec.EV_ABS, ()):
            codes.add(item[0] if isinstance(item, tuple) else item)
        return codes
    devices = {}
    rescan = 0
    try:
        while True:
            if time.monotonic() >= rescan:
                for path in set(evdev.list_devices()) - devices.keys():
                    try:
                        dev = evdev.InputDevice(path)
                    except OSError:
                        continue
                    caps = set(dev.capabilities().get(ec.EV_KEY, ()))
                    if keys.keys() & caps or abs_codes(dev) & {hat_x, hat_y}:
                        devices[path] = dev
                    else:
                        dev.close()
                rescan = time.monotonic() + 1
            if not devices:
                return
            ready, _, _ = select.select(list(devices.values()), [], [], 1)
            for dev in ready:
                try:
                    for event in dev.read():
                        # Never auto-confirm on a held or auto-repeating button.
                        mapped = None
                        if event.type == ec.EV_KEY and event.value == 1:
                            mapped = keys.get(event.code, 0)
                        elif event.type == ec.EV_ABS and event.value:
                            # Xbox 360 D-pads report hat axes, not BTN_DPAD_*.
                            if event.code == hat_x:
                                mapped = curses.KEY_LEFT if event.value < 0 else curses.KEY_RIGHT
                            elif event.code == hat_y:
                                mapped = curses.KEY_UP if event.value < 0 else curses.KEY_DOWN
                        if mapped is not None:
                            if Path("/sys/class/tty/tty0/active").read_text().strip() != "tty1":
                                yield curses.KEY_HOME
                            yield mapped
                except OSError:
                    devices.pop(dev.path).close()
                    yield 0  # Disarm on disconnect.
    finally:
        for dev in devices.values():
            dev.close()


def confirm(screen, device, details):
    curses.curs_set(0)
    screen.keypad(True)
    curses.set_escdelay(450)
    selected = False
    hint = ""
    buttons = console_keys() if os.ttyname(0) == "/dev/tty1" else None
    accent = danger = focused = curses.A_BOLD
    if curses.has_colors():
        curses.init_pair(1, curses.COLOR_CYAN, curses.COLOR_BLACK)
        curses.init_pair(2, curses.COLOR_YELLOW, curses.COLOR_BLACK)
        curses.init_pair(3, curses.COLOR_BLACK, curses.COLOR_CYAN)
        curses.init_pair(4, curses.COLOR_WHITE, curses.COLOR_RED)
        accent |= curses.color_pair(1)
        danger |= curses.color_pair(2)
        focused |= curses.color_pair(3)
    else:
        focused |= curses.A_REVERSE

    # Discard any pending keys from the disk picker before showing this decision.
    curses.flushinp()
    while True:
        height, width = screen.getmaxyx()
        if width < 48 or height < 16 or len(device) > width - 4:
            return 1
        top = (height - 16) // 2
        def line(row, text, attr=curses.A_NORMAL):
            text = text[:width - 4]
            screen.addstr(top + row, (width - len(text)) // 2, text, attr)

        screen.erase()
        line(0, "RLTV OS    /    DISK SETUP", accent)
        line(2, "Install RLTV OS on this disk?", curses.A_BOLD)
        line(4, device, accent)
        line(5, details)
        line(7, "All data on this disk may be erased.", danger)
        line(8, "Its bootloader will be replaced.")
        install_style = curses.A_BOLD | curses.color_pair(4) if curses.has_colors() else focused
        screen.addstr(top + 10, width // 2 - 20,
                      "    Cancel    " if selected else " >  CANCEL  < ",
                      curses.A_NORMAL if selected else focused)
        screen.addstr(top + 10, width // 2 + 6,
                      " > INSTALL  < " if selected else "   Install    ",
                      install_style if selected else curses.A_NORMAL)
        line(12, "Left / Up = Cancel    Right / Down = Install")
        line(13, "Esc to go back     Tab to switch")
        line(15, hint or ("Enter / OK to install" if selected else "Enter / OK to cancel"),
             danger if selected or hint else accent)
        screen.refresh()
        # On the live VT an arrow can arrive as a split Escape sequence.
        # Keep ncurses for display, and for terminal-only preview sessions.
        if buttons is None:
            key = screen.getch()
        else:
            key = next(buttons, curses.ERR)
            # Do not pass the console's copy of the event to the disk menu.
            curses.flushinp()
        hint = ""
        if key in (curses.KEY_LEFT, curses.KEY_UP, curses.KEY_BTAB):
            selected = False
        elif key in (curses.KEY_RIGHT, curses.KEY_DOWN):
            selected = True
        elif key == 9:
            selected = not selected
        elif key in (10, 13, curses.KEY_ENTER):
            return 0 if selected else BACK
        elif key in (27, 8, 127, curses.KEY_BACKSPACE):
            return BACK
        elif key in (curses.KEY_HOME, curses.ERR):
            return 1
        else:
            # Never let a letter hotkey, terminal resize or stray key arm a write.
            selected = False
            hint = "Use arrows, then Enter / OK."


if __name__ == "__main__":
    if len(sys.argv) != 3 or not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.exit(1)
    try:
        sys.exit(curses.wrapper(confirm, clean(sys.argv[1]), clean(sys.argv[2])))
    except (curses.error, KeyboardInterrupt, OSError):
        sys.exit(1)
