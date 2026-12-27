#!/usr/bin/env python3
# Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE.
# SPDX-License-Identifier: GPL-3.0-or-later

"""Deteccao automatica: catalogo em SQLite, jogos da Steam pelo AppId, jogos
fora da Steam pelo executavel e jogos que o Discord nao conhece pelo atalho
de jogo do menu. Processos, pais e atalhos sao montados na hora."""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_daemon():
    loader = importlib.machinery.SourceFileLoader(
        "dgp_auto", str(ROOT / "discord-game-presence.py"))
    spec = importlib.util.spec_from_loader("dgp_auto", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


dgp = load_daemon()
Proc = dgp.Proc

APPS = [
    {"id": "100", "name": "Helldivers 2", "icon_hash": "abc",
     "executables": [{"name": "bin/helldivers2.exe", "os": "win32", "is_launcher": False}],
     "third_party_skus": [{"distributor": "steam", "id": "553850"}]},
    {"id": "101", "name": "Casualties: Unknown", "executables": [],
     "third_party_skus": [{"distributor": "steam", "id": "4576490"}]},
    {"id": "102", "name": "Phasmophobia", "icon_hash": "def",
     "executables": [{"name": "phasmophobia/phasmophobia.exe", "os": "win32",
                      "is_launcher": False}],
     "third_party_skus": [{"distributor": "steam", "id": "739630"}]},
    {"id": "103", "name": "Project Zomboid",
     "executables": [{"name": "projectzomboid64.exe", "os": "win32", "is_launcher": False}],
     "third_party_skus": [{"distributor": "steam", "id": "108600"}]},
    {"id": "104", "name": "Counter-Strike 2",
     "executables": [{"name": "win64/cs2.exe", "os": "win32", "is_launcher": False}],
     "third_party_skus": [{"distributor": "steam", "id": "730"}]},
    {"id": "105", "name": "Split Game",
     "executables": [{"name": "split.exe", "os": "win32", "is_launcher": False}],
     "third_party_skus": []},
    {"id": "106", "name": "Only Xbox", "executables": [],
     "third_party_skus": [{"distributor": "xbox", "id": "9ABC"}]},
    {"id": "107", "name": "Launcher Only",
     "executables": [{"name": "launcher.exe", "os": "win32", "is_launcher": True}],
     "third_party_skus": []},
]


def proc(pid, argv, comm="", exe="", start=None):
    p = Proc(pid, argv, comm or os.path.basename(argv[0]), exe)
    p._start = start
    return p


class CatalogCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.tmp.name) / "catalog.sqlite"
        self.count = dgp.build_catalog(APPS, self.path)
        self.catalog = dgp.Catalog(self.path)
        self.patches = [patch.object(dgp, "CATALOG", self.catalog)]
        for p in self.patches:
            p.start()
        dgp._STEAM_PICK.clear()
        dgp._DESKTOP.update(stamp=-1e9, dirs=None, games={})

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.catalog.close()
        self.tmp.cleanup()


class Catalog(CatalogCase):
    def test_only_detectable_apps_are_kept(self):
        self.assertEqual(self.count, 6)  # sem "Only Xbox" e sem "Launcher Only"
        self.assertIsNone(self.catalog.app("106"))
        self.assertIsNone(self.catalog.app("107"))

    def test_steam_lookup(self):
        self.assertEqual(self.catalog.steam_app("553850")["name"], "Helldivers 2")
        self.assertEqual(self.catalog.steam_app(4576490)["id"], "101")
        self.assertIsNone(self.catalog.steam_app("1"))

    def test_same_rules_as_the_json_index(self):
        db = dgp.detectable_index(APPS)
        for path in (r"Z:\S\common\Helldivers 2\bin\helldivers2.exe",
                     r"Z:\G\Phasmophobia\Phasmophobia.exe", "/g/pz/ProjectZomboid64",
                     r"C:\L\launcher.exe", r"C:\x\helldivers2.exe"):
            with self.subTest(path=path):
                plain = dgp.match_detectable([path], "", db)
                sql = dgp.match_detectable([path], "", self.catalog.index())
                self.assertEqual(plain and plain[0]["id"], sql and sql[0]["id"])

    def test_stale_and_version(self):
        with patch.object(dgp, "catalog_path", return_value=self.path), \
                patch.object(dgp, "detectable_cache",
                             return_value=pathlib.Path(self.tmp.name) / "none.json"):
            self.assertFalse(dgp.catalog_stale())
            old = time.time() - dgp.DETECTABLE_MAX_AGE - 10
            os.utime(self.path, (old, old))
            self.assertTrue(dgp.catalog_stale())

    def test_reopens_when_the_file_is_replaced(self):
        self.assertTrue(self.catalog.ready())
        dgp.build_catalog(APPS[:1], self.path)
        self.catalog.checked = -1e9
        self.assertEqual(self.catalog.size(), 1)

    def test_missing_catalog_is_not_an_error(self):
        empty = dgp.Catalog(pathlib.Path(self.tmp.name) / "nope.sqlite")
        self.assertFalse(empty.ready())
        self.assertIsNone(empty.steam_app("553850"))
        self.assertEqual(empty.executables("x.exe"), [])


class SteamLaunch(unittest.TestCase):
    def test_reaper_and_wrapper(self):
        reaper = proc(1, ["/s/steamrt64/reaper", "SteamLaunch", "AppId=730", "--", "/g/cs2.sh"])
        wrapper = proc(2, ["/s/steam-launch-wrapper", "--", "/s/reaper", "SteamLaunch",
                           "AppId=730", "--", "x"])
        self.assertEqual(dgp.steam_launch_appid(reaper), "730")
        self.assertEqual(dgp.steam_launch_appid(wrapper), "730")

    def test_decoys(self):
        for argv in (["grep", "SteamLaunch", "AppId=730"],
                     ["/s/reaper", "SteamLaunch", "AppId=0", "--"],
                     ["/s/reaper", "SteamLaunch", "--", "AppId=730"],
                     ["/s/reaper", "SteamLaunch AppId=730"],
                     ["bash", "-c", "reaper SteamLaunch AppId=730"]):
            with self.subTest(argv=argv):
                self.assertIsNone(dgp.steam_launch_appid(proc(3, argv)))

    def test_wrappers_are_not_the_game(self):
        for argv in (["/s/steamrt64/reaper", "SteamLaunch"], ["/usr/bin/python3",
                     "/s/Proton 9.0/proton", "waitforexitandrun", "x.exe"],
                     [r"C:\windows\system32\services.exe"], ["/usr/bin/wineserver"],
                     ["/bin/sh", "/g/cs2.sh"], [r"C:\windows\system32\steam.exe", "x.exe"],
                     ["/s/pressure-vessel/bin/pv-adverb", "--"]):
            with self.subTest(argv=argv):
                self.assertTrue(dgp.steam_wrapper(proc(4, argv)))
        self.assertFalse(dgp.steam_wrapper(proc(5, [r"Z:\g\bin\helldivers2.exe"])))
        self.assertFalse(dgp.steam_wrapper(proc(6, ["/g/cs2/game/bin/linuxsteamrt64/cs2"])))


class AutoScan(CatalogCase):
    def scan(self, procs, parents):
        with patch.object(dgp, "ppid_map", return_value=parents), \
                patch.object(dgp, "proc_rss", side_effect=lambda pid: pid), \
                patch.object(dgp, "desktop_games", return_value={}), \
                patch.object(dgp, "steam_app_name", return_value=None):
            return dgp.auto_scan_now(procs)

    def test_proton_game_by_steam_id_with_the_game_pid(self):
        now = time.time()
        procs = [proc(10, ["/s/reaper", "SteamLaunch", "AppId=553850", "--", "x"], start=now - 60),
                 proc(11, ["/usr/bin/python3", "/s/Proton/proton", "waitforexitandrun"]),
                 proc(12, [r"C:\windows\system32\steam.exe", "x"]),
                 proc(13, [r"C:\windows\system32\services.exe"]),
                 proc(14, [r"Z:\S\common\Helldivers 2\bin\helldivers2.exe"], start=now - 50)]
        parents = {10: 1, 11: 10, 12: 11, 13: 12, 14: 12}
        found, unknown = self.scan(procs, parents)
        self.assertEqual(list(found), ["100"])
        item = found["100"]
        self.assertEqual((item["source"], item["steam"], item["hit"].pid), ("steam", "553850", 14))
        self.assertEqual(item["hit"].start, now - 60)  # desde o Jogar na Steam
        self.assertEqual(item["image"],
                         "https://cdn.discordapp.com/app-icons/100/abc.png?size=256")
        self.assertEqual(unknown, {})

    def test_game_without_executables_in_the_database(self):
        now = time.time()
        procs = [proc(20, ["/s/reaper", "SteamLaunch", "AppId=4576490", "--"], start=now - 30),
                 proc(21, ["/bin/sh", "/g/run.sh"]),
                 proc(22, ["/g/Casualties/CasualtiesUnknown.x86_64"]),
                 proc(23, ["/g/Casualties/crash_handler"])]
        found, _ = self.scan(procs, {20: 1, 21: 20, 22: 21, 23: 22})
        self.assertEqual(found["101"]["hit"].pid, 23)  # o maior (rss falso = pid)
        self.assertIsNone(found["101"]["image"])

    def test_native_game_by_name_inside_the_steam_tree(self):
        now = time.time()
        procs = [proc(30, ["/s/reaper", "SteamLaunch", "AppId=730", "--"], start=now - 40),
                 proc(31, ["/bin/bash", "/g/game/cs2.sh", "-steam"]),
                 proc(32, ["/g/game/bin/linuxsteamrt64/cs2", "-steam"]),
                 proc(33, ["/g/game/bin/linuxsteamrt64/steamwebhelper"])]
        found, _ = self.scan(procs, {30: 1, 31: 30, 32: 31, 33: 32})
        self.assertEqual(found["104"]["hit"].pid, 32)

    def test_waits_a_moment_for_the_real_executable(self):
        now = time.time()
        procs = [proc(40, ["/s/reaper", "SteamLaunch", "AppId=739630", "--"], start=now - 2),
                 proc(41, [r"Z:\g\Phasmophobia\Launcher.exe"])]
        found, _ = self.scan(procs, {40: 1, 41: 40})
        self.assertEqual(found, {})  # o executavel da base ainda nao abriu
        procs[0]._start = now - dgp.STEAM_GRACE - 1
        found, _ = self.scan(procs, {40: 1, 41: 40})
        self.assertEqual(found["102"]["hit"].pid, 41)

    def test_pid_stays_until_the_real_game_shows_up(self):
        now = time.time()
        reaper = proc(50, ["/s/reaper", "SteamLaunch", "AppId=739630", "--"],
                      start=now - dgp.STEAM_GRACE - 5)
        launcher = proc(51, [r"Z:\g\Phasmophobia\Launcher.exe"])
        game = proc(52, [r"Z:\g\Phasmophobia\Phasmophobia.exe"])
        found, _ = self.scan([reaper, launcher], {50: 1, 51: 50})
        self.assertEqual(found["102"]["hit"].pid, 51)
        found, _ = self.scan([reaper, launcher, game], {50: 1, 51: 50, 52: 50})
        self.assertEqual(found["102"]["hit"].pid, 52)  # trocou uma vez, para o jogo
        found, _ = self.scan([reaper, launcher, game], {50: 1, 51: 50, 52: 50})
        self.assertEqual(found["102"]["hit"].pid, 52)

    def test_outside_steam_by_executable(self):
        procs = [proc(60, [r"Z:\home\u\Games\Phasmophobia\Phasmophobia.exe"], start=5.0),
                 proc(61, ["/home/u/Games/pz/ProjectZomboid64"],
                      exe="/home/u/Games/pz/ProjectZomboid64", start=6.0)]
        found, _ = self.scan(procs, {})
        self.assertEqual(found["102"]["source"], "exe")
        self.assertEqual(found["102"]["hit"].pid, 60)
        self.assertEqual(found["103"]["hit"].pid, 61)

    def test_name_roots_only_in_game_folders(self):
        procs = [proc(70, ["/opt/tools/split"], exe="/opt/tools/split")]
        found, _ = self.scan(procs, {})
        self.assertEqual(found, {})  # "split" fora de uma pasta de jogos
        procs = [proc(71, ["/home/u/Games/Split/split"], exe="/home/u/Games/Split/split")]
        found, _ = self.scan(procs, {})
        self.assertEqual(list(found), ["105"])

    def test_steam_game_outside_the_database_is_unknown(self):
        now = time.time()
        procs = [proc(80, ["/s/reaper", "SteamLaunch", "AppId=999", "--"], start=now - 30),
                 proc(81, ["/g/Some Game/game.x86_64"])]
        with patch.object(dgp, "ppid_map", return_value={80: 1, 81: 80}), \
                patch.object(dgp, "proc_rss", return_value=1), \
                patch.object(dgp, "desktop_games", return_value={}), \
                patch.object(dgp, "steam_icon", return_value=None), \
                patch.object(dgp, "steam_app_name", side_effect=lambda a: {
                    "999": "Some Game"}.get(a)):
            found, unknown = dgp.auto_scan_now(procs)
        self.assertEqual(found, {})
        self.assertEqual(unknown["other:some-game"]["hit"].pid, 81)
        self.assertEqual(unknown["other:some-game"]["source"], "steam")

    def test_proton_tools_are_not_games(self):
        procs = [proc(90, ["/s/reaper", "SteamLaunch", "AppId=998", "--"], start=1.0),
                 proc(91, ["/x/tool"])]
        for tool in ("Proton Voice Files", "Wallpaper Engine", "SteamVR"):
            with self.subTest(tool=tool), \
                    patch.object(dgp, "ppid_map", return_value={90: 1, 91: 90}), \
                    patch.object(dgp, "desktop_games", return_value={}), \
                    patch.object(dgp, "steam_app_name", return_value=tool):
                _found, unknown = dgp.auto_scan_now(procs)
                self.assertEqual(unknown, {})

    def test_no_catalog_means_no_database_detection(self):
        empty = dgp.Catalog(pathlib.Path(self.tmp.name) / "nope.sqlite")
        with patch.object(dgp, "CATALOG", empty):
            found, _ = self.scan([proc(95, [r"Z:\g\Phasmophobia\Phasmophobia.exe"])], {})
        self.assertEqual(found, {})


class DesktopShortcuts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.game = self.dir / "EndlessDead"
        self.game.write_text("binario")
        self.script = self.dir / "jogar.sh"
        self.script.write_text("#!/bin/sh\n")

    def tearDown(self):
        self.tmp.cleanup()

    def entry(self, name, text):
        path = self.dir / name
        path.write_text(text)
        return dgp.read_desktop(path)

    def test_game_category_only(self):
        found = self.entry("ed.desktop", f"[Desktop Entry]\nType=Application\nName=Endless Dead\n"
                                         f"Exec={self.game}\nCategories=Game;ActionGame;\n")
        self.assertEqual(found["name"], "Endless Dead")
        self.assertEqual(found["program"], str(self.game))
        self.assertIsNone(self.entry("app.desktop", "[Desktop Entry]\nName=Editor\n"
                                                    f"Exec={self.game}\nCategories=Utility;\n"))

    def test_action_suffix_leaves_the_game_name(self):
        for name in ("Leila \u2014 Jogar", "Leila - Play", "Leila: Launch"):
            with self.subTest(name=name):
                found = self.entry("l.desktop", f"[Desktop Entry]\nName={name}\n"
                                                f"Exec={self.script}\nCategories=Game;\n")
                self.assertEqual(found["name"], "Leila")

    def test_launchers_wrappers_and_store_links_are_skipped(self):
        for name, exec_line in (("Steam", "/usr/bin/steam %U"),
                                ("DS3", "steam steam://rungameid/374320"),
                                ("Sober", "/usr/bin/flatpak run org.vinegarhq.Sober"),
                                ("Prism Launcher", "prismlauncher %U"),
                                ("Servidor Unturned", "konsole -e /x/unturned-servidor"),
                                ("Game 1", "xdg-open steam://rungameid/225840 %u")):
            with self.subTest(name=name):
                self.assertIsNone(self.entry("x.desktop", f"[Desktop Entry]\nName={name}\n"
                                                          f"Exec={exec_line}\n"
                                                          "Categories=Game;\n"))

    def test_exec_parsing(self):
        self.assertEqual(dgp.desktop_program(f'env FOO=1 "{self.game}" %f'), str(self.game))
        self.assertIsNone(dgp.desktop_program("not-a-real-program-xyz"))
        self.assertIsNone(dgp.desktop_program('broken "quote'))

    def test_process_of_a_shortcut(self):
        games = {str(self.game): {"name": "Endless Dead"},
                 str(self.script): {"name": "Leila"}}
        binary = proc(1, [str(self.game)], exe=str(self.game))
        script = proc(2, ["/bin/bash", str(self.script)], exe="/usr/bin/bash")
        other = proc(3, ["/bin/bash", "/elsewhere/jogar.sh"], exe="/usr/bin/bash")
        self.assertEqual(dgp.desktop_hit(binary, games)["name"], "Endless Dead")
        self.assertEqual(dgp.desktop_hit(script, games)["name"], "Leila")
        self.assertIsNone(dgp.desktop_hit(other, games))

    def test_unknown_game_from_a_shortcut(self):
        games = {str(self.game): {"name": "Endless Dead", "program": str(self.game),
                                  "desktop": "ed.desktop"}}
        procs = [proc(5, [str(self.game)], exe=str(self.game), start=7.0)]
        empty = dgp.Catalog(self.dir / "nope.sqlite")
        with patch.object(dgp, "CATALOG", empty), \
                patch.object(dgp, "desktop_games", return_value=games):
            found, unknown = dgp.auto_scan_now(procs)
        self.assertEqual(found, {})
        self.assertEqual(unknown["other:endless-dead"]["hit"].pid, 5)
        self.assertEqual(unknown["other:endless-dead"]["hit"].start, 7.0)


class Wanted(unittest.TestCase):
    def setUp(self):
        self.found = {"100": {"id": "100", "name": "Helldivers 2", "source": "steam",
                              "image": None, "hit": dgp.Hit(14, 1.0)},
                      "104": {"id": "104", "name": "Counter-Strike 2", "source": "steam",
                              "image": None, "hit": dgp.Hit(32, 1.0)}}
        self.unknown = {"other:endless-dead": {"key": "other:endless-dead",
                                               "name": "Endless Dead", "source": "desktop",
                                               "image": None, "hit": dgp.Hit(5, 2.0)}}
        self.games = {"cs2": {"client_id": "104", "large_text": "Counter-Strike 2"},
                      "other-games": dict(dgp.GAMES["other-games"])}
        self.settings = {"enabled": True, "hidden": {}}

    def wanted(self):
        with patch.object(dgp, "auto_scan", return_value=(self.found, self.unknown)), \
                patch.object(dgp, "auto_settings", return_value=self.settings), \
                patch.dict(dgp.GAMES, self.games, clear=True):
            return dgp.auto_wanted()

    def test_known_games_skip_their_own_entries(self):
        wanted = self.wanted()
        self.assertEqual(sorted(wanted), ["auto:100"])  # CS2 tem entrada propria
        self.assertEqual(wanted["auto:100"][0], "100")

    def test_hidden_and_switched_off(self):
        self.settings["hidden"] = {"100": "Helldivers 2"}
        self.assertEqual(self.wanted(), {})
        self.settings = {"enabled": False, "hidden": {}}
        self.assertEqual(self.wanted(), {})

    def test_unknown_games_need_the_other_games_id(self):
        self.assertNotIn("other:endless-dead", self.wanted())
        self.games["other-games"]["client_id"] = "555555555555555555"
        wanted = self.wanted()
        self.assertEqual(wanted["other:endless-dead"][0], "555555555555555555")
        self.settings["hidden"] = {"other:endless-dead": "Endless Dead"}
        self.assertNotIn("other:endless-dead", self.wanted())

    def test_unknown_game_with_its_own_entry_is_not_shown_twice(self):
        self.games["other-games"]["client_id"] = "555555555555555555"
        with patch.dict(dgp._EXPLICIT, {"pids": {5}, "names": set()}):
            self.assertNotIn("other:endless-dead", self.wanted())
        with patch.dict(dgp._EXPLICIT, {"pids": set(), "names": {"endless dead"}}):
            self.assertNotIn("other:endless-dead", self.wanted())

    def test_disabled_entry_silences_the_automatic_one_too(self):
        self.games["cs2"]["enabled"] = False
        self.assertNotIn("auto:104", self.wanted())


class Activity(unittest.TestCase):
    def test_known_game_activity(self):
        item = {"name": "Helldivers 2", "source": "steam",
                "image": "https://cdn.discordapp.com/app-icons/100/abc.png?size=256",
                "hit": dgp.Hit(14, 1000.0)}
        game = dgp.auto_entry("auto:100", "100", item)
        activity = dgp.build_activity(game, (None, None), dgp.hit_start(item["hit"]))
        self.assertEqual(activity["timestamps"], {"start": 1000})
        self.assertNotIn("name", activity)  # o Discord ja sabe o nome do app
        self.assertNotIn("details", activity)
        self.assertEqual(activity["assets"]["large_image"], item["image"])
        self.assertEqual(dgp.presence_pid(item["hit"], game), 14)

    def test_unknown_game_carries_its_name(self):
        item = {"name": "Endless Dead", "source": "desktop", "image": None,
                "hit": dgp.Hit(5, 2000.0)}
        game = dgp.auto_entry("other:endless-dead", "555555555555555555", item)
        activity = dgp.build_activity(game, (None, None), 2000.0)
        self.assertEqual(activity["name"], "Endless Dead")
        self.assertNotIn("large_image", activity.get("assets", {}))
        self.assertNotIn("name", dgp.legacy_activity(activity))

    def test_name_is_cleaned(self):
        out = dgp.sanitize_activity({"name": "  x" * 100})
        self.assertLessEqual(len(out["name"]), 128)
        self.assertNotIn("name", dgp.sanitize_activity({"name": " "}))

    def test_hit_helpers(self):
        hit = dgp.Hit(42, 123.0)
        self.assertEqual(dgp.presence_pid(hit, {}), 42)
        self.assertEqual(dgp.presence_pid(hit, {"use_game_pid": False}), os.getpid())
        self.assertEqual(dgp.hit_start(hit), 123.0)


class Settings(unittest.TestCase):
    def test_reads_hidden_and_enabled_when_the_file_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = pathlib.Path(tmp) / "c.json"
            with patch.object(dgp, "CONFIG", config):
                dgp._AUTO_CFG.update(stamp=("x",))
                self.assertEqual(dgp.auto_settings(), {"enabled": True, "hidden": {}})
                config.write_text(json.dumps({"auto": {"enabled": False,
                                                       "hidden": ["100"]}}))
                self.assertEqual(dgp.auto_settings(),
                                 {"enabled": False, "hidden": {"100": "100"}})
                config.write_text(json.dumps({"auto": {"hidden": {"100": "Helldivers 2"}},
                                              "tray": {"x": 1}}))
                self.assertEqual(dgp.auto_settings(),
                                 {"enabled": True, "hidden": {"100": "Helldivers 2"}})


class ProcMemo(unittest.TestCase):
    def test_memo_follows_the_same_process(self):
        old = Proc(5, ["/g/x.exe"], "x.exe", "")
        old.memo["auto"] = ("stamp", True, None)
        same = Proc(5, ["/g/x.exe"], "x.exe", "", previous=old)
        other = Proc(5, ["/g/y.exe"], "y.exe", "", previous=old)
        self.assertIs(same.memo, old.memo)
        self.assertEqual(other.memo, {})


if __name__ == "__main__":
    unittest.main()
