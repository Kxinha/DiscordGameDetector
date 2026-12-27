# Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE.
# SPDX-License-Identifier: GPL-3.0-or-later

"""Janela de adicionar app em Qt (PySide6): fora da tela, sem rede e sem a sessao.

Carrega a bandeja como o processo filho --app-window (sem GTK), com o Qt
offscreen, config, PATH e D-Bus apontando para uma pasta temporaria:
systemctl e notify-send sao scripts que so anotam como foram chamados, e a
consulta ao Discord e trocada por uma resposta fixa. Pula sem PySide6.
"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="dgp-qt-window-"))
FAKE = TMP / "bin"
FAKE.mkdir()
for tool in ("systemctl", "notify-send", "xdg-open"):
    (FAKE / tool).write_text(f'#!/bin/sh\necho "{tool} $*" >> "{TMP}/calls"\n')
    (FAKE / tool).chmod(0o755)
os.environ.update(XDG_CONFIG_HOME=str(TMP / "config"), XDG_CACHE_HOME=str(TMP / "cache"),
                  XDG_DATA_HOME=str(TMP / "data"), XDG_RUNTIME_DIR=str(TMP),
                  PATH=f"{FAKE}:{os.environ.get('PATH', '/usr/bin')}",
                  QT_QPA_PLATFORM="offscreen", DBUS_SESSION_BUS_ADDRESS=f"unix:path={TMP}/no-bus")
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ.pop("DISPLAY", None)

try:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError as error:
    tray, SKIP = None, f"sem PySide6: {error}"
else:
    argv, sys.argv = sys.argv, [sys.argv[0], "--app-window"]   # o modo filho, sem GTK
    try:
        loader = importlib.machinery.SourceFileLoader("dgp_tray_qt", str(ROOT / "discord-presence-tray.py"))
        spec = importlib.util.spec_from_loader("dgp_tray_qt", loader)
        tray = importlib.util.module_from_spec(spec)
        loader.exec_module(tray)
    finally:
        sys.argv = argv
    SKIP = ""
    APP = QApplication.instance() or QApplication(["test"])

APP_ID = "123456789012345678"


class FakeProc:
    def __init__(self, prog, exe):
        self.prog, self.exe = prog, exe


class FakeDaemon:
    SYSTEM_PREFIXES = ("/usr/",)
    SHELL_NAMES = ("bash",)

    def processes(self):
        return [FakeProc("MyGame.exe", "/home/u/Games/MyGame.exe"), FakeProc("bash", "/usr/bin/bash"),
                FakeProc("plasmashell", "/usr/bin/plasmashell")]

    def is_running(self, name, _entry):
        return name == "MyGame.exe"


def calls(wait_for=None):
    """What the fake tools were called with; notify-send runs in the background, so wait for it."""
    path = TMP / "calls"
    for _ in range(200):
        text = path.read_text() if path.exists() else ""
        if wait_for is None or wait_for in text:
            break
        time.sleep(0.01)
    return text


def settle(window, until, rounds=200):
    """Processa eventos ate a condicao valer (a consulta roda numa thread)."""
    for _ in range(rounds):
        APP.processEvents()
        if until():
            return True
        window.thread().msleep(10)
    return False


@unittest.skipIf(tray is None, f"janela Qt: {SKIP}")
class QtAppWindow(unittest.TestCase):
    def setUp(self):
        (TMP / "calls").unlink(missing_ok=True)
        tray.CONFIG.unlink(missing_ok=True)
        tray.look_up_app_id = lambda value: (f"Friends will see: Playing Test {value[-2:]}",
                                             "https://cdn.discordapp.com/app-icons/x/y.png")

    def shot(self, window, name):
        folder = os.environ.get("DGP_TEST_SHOTS")
        if folder:
            os.makedirs(folder, exist_ok=True)
            window.adjustSize()
            window.grab().save(os.path.join(folder, f"{name}.png"))

    def test_add_own_program(self):
        window = tray.make_qt_app_window({"proc": None, "entry": {}, "id_only": False}, FakeDaemon())
        window.show()
        self.assertEqual([window.program.itemText(i) for i in range(window.program.count())],
                         ["MyGame.exe"])        # programas do sistema e shells ficam fora
        window.program.setCurrentText("MyGame.exe")
        self.assertEqual(window.running.text(), "Open right now")
        window.details.setText("My Game")
        window.app_id.setText(APP_ID)
        self.assertTrue(settle(window, lambda: "Friends will see" in window.id_info.text()))
        self.shot(window, "add-app")
        window.save_button.click()
        self.assertEqual(window.result(), QDialog.DialogCode.Accepted)
        game = json.loads(tray.CONFIG.read_text())["games"]["MyGame.exe"]
        self.assertEqual((game["client_id"], game["manual_client_id"], game["details"], game["state"]),
                         (APP_ID, APP_ID, "My Game", "Playing"))
        self.assertEqual(game["large_image"], "https://cdn.discordapp.com/app-icons/x/y.png")
        self.assertIn("systemctl --user --no-block restart discord-game-presence.service", calls())
        self.assertIn("My Game saved", calls("My Game saved"))

    def test_id_for_built_in_entry(self):
        window = tray.make_qt_app_window({"proc": "twitch", "entry": {"details": "Twitch"},
                                          "id_only": True, "label": "Twitch"}, FakeDaemon())
        window.show()
        self.assertEqual(window.windowTitle(), "Twitch: set Application ID")
        self.assertFalse(hasattr(window, "program"))
        window.app_id.setText(APP_ID)
        settle(window, lambda: "Friends will see" in window.id_info.text())
        self.shot(window, "set-id")
        window.save_button.click()
        game = json.loads(tray.CONFIG.read_text())["games"]["twitch"]
        self.assertEqual((game["client_id"], game["enabled"]), (APP_ID, True))
        self.assertIn("Twitch saved", calls("Twitch saved"))

    def test_bad_id_is_not_saved(self):
        window = tray.make_qt_app_window({"proc": None, "entry": {}, "id_only": False}, FakeDaemon())
        window.show()
        window.program.setCurrentText("Other.exe")
        self.assertEqual(window.running.text(), "Not open right now")
        window.app_id.setText("123")
        self.assertIn("17 to 21", window.id_info.text())
        window.save_button.click()
        self.assertNotEqual(window.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(window.id_info.text(), "Paste the Application ID first")
        self.assertFalse(tray.CONFIG.exists())
        self.assertNotIn("systemctl", calls())

    def test_closing_ends_with_1(self):
        make, load = tray.make_qt_app_window, tray.load_daemon

        def make_and_close(spec, daemon):
            window = make(spec, daemon)
            QTimer.singleShot(200, window.reject)   # Cancel, once the window is up
            return window
        tray.make_qt_app_window, tray.load_daemon = make_and_close, FakeDaemon
        try:
            self.assertEqual(tray.qt_app_window_main('{"proc": null, "entry": {}}'), 1)
        finally:
            tray.make_qt_app_window, tray.load_daemon = make, load
        self.assertFalse(tray.CONFIG.exists())

    def test_broken_spec_ends_with_2(self):
        self.assertEqual(tray.qt_app_window_main("{not json"), 2)


    def test_child_mode_loads_neither_gtk_nor_qt(self):
        """--app-window: no GTK at all, and Qt only once the window opens."""
        code = ("import sys, importlib.machinery as m, importlib.util as u; sys.argv = ['t', '--app-window']; "
                f"l = m.SourceFileLoader('t', {str(ROOT / 'discord-presence-tray.py')!r}); "
                "mod = u.module_from_spec(u.spec_from_loader('t', l)); l.exec_module(mod); "
                "print('gi' in sys.modules, 'PySide6.QtWidgets' in sys.modules)")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.split(), ["False", "False"], out.stderr)


try:  # the tray side (GTK), for how it starts the Qt window and what it does after
    gtk_loader = importlib.machinery.SourceFileLoader("dgp_tray_gtk", str(ROOT / "discord-presence-tray.py"))
    gtk_tray = importlib.util.module_from_spec(importlib.util.spec_from_loader("dgp_tray_gtk", gtk_loader))
    gtk_loader.exec_module(gtk_tray)
except (ImportError, ValueError) as error:
    gtk_tray, GTK_SKIP = None, str(error)
else:
    GTK_SKIP = ""


class SyncThread:
    """The wait for the window in the same thread, so the test sees the end of it."""
    def __init__(self, target, args=(), daemon=None):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


class FakeChild:
    def __init__(self, code):
        self.code, self.done = code, False

    def poll(self):
        return self.code if self.done else None

    def wait(self):
        self.done = True
        return self.code


@unittest.skipIf(gtk_tray is None, f"bandeja sem GTK: {GTK_SKIP}")
class TrayStartsQtWindow(unittest.TestCase):
    def open(self, code):
        started, events = [], []
        fake_tray = object.__new__(gtk_tray.Tray)        # sem __init__: sem icone de verdade
        fake_tray.config = {"games": {}}
        fake_tray.rebuild_menu = lambda: events.append("menu")
        fake_tray.refresh = lambda: events.append("refresh")

        def popen(args, **_kw):
            started.append(args)
            return FakeChild(code)
        with mock.patch.object(gtk_tray, "qt_window_possible", lambda: True), \
                mock.patch.object(gtk_tray.subprocess, "Popen", popen), \
                mock.patch.object(gtk_tray.GLib, "idle_add", lambda f, *a: f(*a)), \
                mock.patch.object(gtk_tray, "AppWindow", lambda *a, **k: events.append(("gtk", a, k))), \
                mock.patch.object(gtk_tray.threading, "Thread", SyncThread):
            fake_tray.open_app_window("twitch", {"details": "Twitch"}, id_only=True, label="Twitch")
        self.assertIsNone(fake_tray.qt_window)
        return started, events

    def test_saved_reloads_the_menu(self):
        started, events = self.open(0)
        self.assertEqual(started[0][:3], [sys.executable, str(ROOT / "discord-presence-tray.py"), "--app-window"])
        self.assertEqual(json.loads(started[0][3]), {"proc": "twitch", "entry": {"details": "Twitch"},
                                                     "id_only": True, "label": "Twitch"})
        self.assertEqual(events, ["menu", "refresh"])

    def test_cancel_changes_nothing(self):
        _started, events = self.open(1)
        self.assertEqual(events, [])

    def test_qt_failing_opens_the_gtk_window(self):
        _started, events = self.open(2)
        self.assertEqual(events[0][0], "gtk")
        self.assertEqual(events[0][2], {"id_only": True, "label": "Twitch"})


if __name__ == "__main__":
    unittest.main()
