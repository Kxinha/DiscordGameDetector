# Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE.
# SPDX-License-Identifier: GPL-3.0-or-later

"""Bandeja: os controles da deteccao automatica (ligar, esconder um jogo,
jogos que o Discord nao conhece). Monta o menu sem criar o icone; pula sem
GTK ou sem tela (rode com xvfb-run para ver estes testes)."""
import importlib.machinery
import importlib.util
import os
import pathlib
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parent.parent
# a bandeja procura o daemon instalado primeiro; o teste e do daemon do repo
os.environ["DGP_DAEMON"] = str(ROOT / "discord-game-presence.py")

try:
    loader = importlib.machinery.SourceFileLoader("dgp_tray_auto",
                                                  str(ROOT / "discord-presence-tray.py"))
    spec = importlib.util.spec_from_loader("dgp_tray_auto", loader)
    tray = importlib.util.module_from_spec(spec)
    loader.exec_module(tray)
    DISPLAY = tray.Gtk.init_check([])[0]
except (ImportError, ValueError, AttributeError) as error:
    tray, DISPLAY, SKIP = None, False, str(error)
else:
    SKIP = "" if DISPLAY else "sem tela para o GTK"


def labels(menu):
    return [item.get_label() for item in menu.get_children()
            if not isinstance(item, tray.Gtk.SeparatorMenuItem)]


@unittest.skipIf(tray is None or not DISPLAY, f"bandeja sem GTK: {SKIP}")
class AutoMenu(unittest.TestCase):
    def setUp(self):
        self.config = {"auto": {"hidden": {"200": "Old Game"}}}
        self.saved = []
        self.patches = [
            patch.object(tray, "read_config", side_effect=lambda: dict(self.config)),
            patch.object(tray, "write_config", side_effect=self.write),
            patch.object(tray, "notify"),
        ]
        for p in self.patches:
            p.start()
        t = object.__new__(tray.Tray)
        t.daemon = tray.load_daemon()
        t.config = dict(self.config)
        t.auto_state, t.updating, t.suggestions, t.app_items = None, False, [], {}
        t.refresh = lambda: None
        self.tray = t

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def write(self, config):
        self.config = dict(config)
        self.saved.append(dict(config))

    def test_apps_menu_starts_with_the_automatic_detection(self):
        menu = self.tray.build_apps_menu()
        names = labels(menu)
        self.assertEqual(names[0], "Every game Discord knows (automatic)")
        self.assertEqual(names[1], "Games found automatically")
        self.assertEqual(names[2], "Games Discord doesn't know  (needs an Application ID)")
        self.assertTrue(self.tray.auto_toggle.get_active())

    def test_found_unknown_and_hidden_games(self):
        self.menu = self.tray.build_apps_menu()  # sem referencia o GTK destroi o menu
        reported = {"showing": {"auto:100": {"name": "Helldivers 2", "auto": "steam"},
                                "fakegame.exe": {"name": "Jogo Falso"}},
                    "unknown": ["Endless Dead"]}
        self.tray.update_auto_menu(reported)
        names = labels(self.tray.auto_item.get_submenu())
        self.assertIn("Helldivers 2", names)
        self.assertNotIn("Jogo Falso", names)  # entrada propria, nao automatica
        self.assertIn("Endless Dead  (set up “Games Discord doesn't know”)", names)
        self.assertIn("Old Game", names)

    def test_hiding_and_showing_a_game_writes_the_config(self):
        self.menu = self.tray.build_apps_menu()  # sem referencia o GTK destroi o menu
        item = tray.Gtk.CheckMenuItem(label="Helldivers 2")
        item.set_active(False)
        self.tray.on_auto_game_toggled(item, "100", "Helldivers 2")
        self.assertEqual(self.config["auto"]["hidden"],
                         {"200": "Old Game", "100": "Helldivers 2"})
        item.set_active(True)
        self.tray.config = dict(self.config)
        self.tray.on_auto_game_toggled(item, "200", "Old Game")
        self.assertEqual(self.config["auto"]["hidden"], {"100": "Helldivers 2"})

    def test_switching_the_detection_off(self):
        self.menu = self.tray.build_apps_menu()  # sem referencia o GTK destroi o menu
        self.tray.auto_toggle.set_active(False)
        self.assertIs(self.config["auto"]["enabled"], False)
        self.assertEqual(self.config["auto"]["hidden"], {"200": "Old Game"})

    def test_other_games_window_text(self):
        self.assertIn("each game's own name", tray.window_intro("other-games"))
        self.assertEqual(tray.window_intro("twitch"), tray.APP_WINDOW_INTRO)
        self.assertIn("each game's own name",
                      tray.lookup_text("other-games", "Friends will see: Playing Game"))
        self.assertEqual(tray.lookup_text("twitch", "Friends will see: Playing Twitch"),
                         "Friends will see: Playing Twitch")

    def test_presence_details_skip_the_virtual_entry(self):
        self.tray.config = {"games": {"other-games": {"client_id": "555555555555555555"}}}
        names = labels(self.tray.build_presence_menu())
        self.assertNotIn("Games Discord doesn't know", names)


if __name__ == "__main__":
    unittest.main()
