#!/usr/bin/env python3
"""Hypr Live Lyrics Manager: GTK4 control panel & shortcut cheat-sheet for Quickshell Live Lyrics."""

import json
import os
import subprocess
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

CONFIG_PATH = Path.home() / ".config/illogical-impulse/config.json"
QS_CONFIG = os.environ.get("QS_CONFIG", "end4-pC")


def run_ipc(action: str) -> None:
    subprocess.Popen(
        ["qs", "-c", QS_CONFIG, "ipc", "call", "liveLyrics", action],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def read_state() -> dict:
    try:
        data = json.loads(CONFIG_PATH.read_text())
        return data.get("background", {}).get("widgets", {}).get("liveLyrics", {})
    except Exception:
        return {}


class LyricsManagerWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title="Hypr Live Lyrics Manager")
        self.set_default_size(420, 440)
        self.set_resizable(False)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(20)
        root.set_margin_bottom(20)
        root.set_margin_start(20)
        root.set_margin_end(20)
        self.set_child(root)

        title = Gtk.Label(label="Hypr Live Lyrics")
        title.add_css_class("title-2")
        title.set_halign(Gtk.Align.START)
        root.append(title)

        self.status_lbl = Gtk.Label(label="Checking status...")
        self.status_lbl.set_halign(Gtk.Align.START)
        self.status_lbl.add_css_class("dim-label")
        root.append(self.status_lbl)

        # Primary toggle + Resync
        row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.btn_toggle = Gtk.Button(label="Toggle On / Off")
        self.btn_toggle.set_hexpand(True)
        self.btn_toggle.add_css_class("suggested-action")
        self.btn_toggle.connect("clicked", lambda *_: self._trigger("toggle"))

        btn_resync = Gtk.Button(label="Resync (4s Audio)")
        btn_resync.set_hexpand(True)
        btn_resync.connect("clicked", lambda *_: self._trigger("resync"))
        row1.append(self.btn_toggle)
        row1.append(btn_resync)
        root.append(row1)

        # Mode & Format toggles
        row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.btn_overlay = Gtk.Button(label="Overlay / Wallpaper")
        self.btn_overlay.set_hexpand(True)
        self.btn_overlay.connect("clicked", lambda *_: self._trigger("toggleOverlay"))

        self.btn_format = Gtk.Button(label="Focus / Uniform")
        self.btn_format.set_hexpand(True)
        self.btn_format.connect("clicked", lambda *_: self._trigger("toggleFormat"))
        row2.append(self.btn_overlay)
        row2.append(self.btn_format)
        root.append(row2)

        # Offset controls
        row3 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_minus = Gtk.Button(label="Sync -0.5s")
        btn_minus.set_hexpand(True)
        btn_minus.connect("clicked", lambda *_: self._trigger("offsetMinus"))

        btn_plus = Gtk.Button(label="Sync +0.5s")
        btn_plus.set_hexpand(True)
        btn_plus.connect("clicked", lambda *_: self._trigger("offsetPlus"))
        row3.append(btn_minus)
        row3.append(btn_plus)
        root.append(row3)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        root.append(sep)

        hdr = Gtk.Label(label="Keyboard Shortcuts")
        hdr.add_css_class("heading")
        hdr.set_halign(Gtk.Align.START)
        root.append(hdr)

        shortcuts = [
            ("Resync (4s audio)", "SUPER + SHIFT + ALT + L"),
            ("Toggle Overlay / Wallpaper", "SUPER + ALT + O"),
            ("Toggle Focus / Uniform Scroll", "SUPER + ALT + Y (or click lyrics)"),
            ("Nudge Timing -0.5s / +0.5s", "SUPER + ALT + ,  /  ."),
            ("Toggle On / Off", "SUPER + ALT + L (or use button)"),
        ]
        grid = Gtk.Grid(column_spacing=16, row_spacing=6)
        for r, (name, keys) in enumerate(shortcuts):
            l1 = Gtk.Label(label=name, xalign=0)
            l1.set_hexpand(True)
            l2 = Gtk.Label(label=keys, xalign=1)
            l2.add_css_class("dim-label")
            grid.attach(l1, 0, r, 1, 1)
            grid.attach(l2, 1, r, 1, 1)
        root.append(grid)

        self._refresh_state()
        GLib.timeout_add(1000, self._refresh_state)

    def _trigger(self, action: str) -> None:
        run_ipc(action)
        GLib.timeout_add(150, self._refresh_state)

    def _refresh_state(self) -> bool:
        st = read_state()
        active = bool(st.get("active", False))
        overlay = bool(st.get("overlayMode", True))
        uniform = bool(st.get("uniformMode", False))
        self.status_lbl.set_text(
            f"State: {'Active' if active else 'Paused'}  •  "
            f"Mode: {'Overlay' if overlay else 'Wallpaper'}  •  "
            f"Format: {'Uniform' if uniform else 'Focus'}"
        )
        self.btn_toggle.set_label("Turn Off" if active else "Turn On")
        return True


def main() -> None:
    app = Gtk.Application(application_id="com.sabr.HyprLiveLyricsManager")
    app.connect("activate", lambda a: LyricsManagerWindow(a).present())
    app.run(None)


if __name__ == "__main__":
    main()
