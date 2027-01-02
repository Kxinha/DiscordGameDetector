# Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE.
# SPDX-License-Identifier: GPL-3.0-or-later

"""Bandeja aberta direto do AppImage, sem ter rodado o install.

Ate a 1.6.3 o Start daemon dela pedia ao systemd um servico que nao existia e
nao acontecia nada. Aqui o AppImage e uma pasta montada como a de verdade, com
o AppRun de verdade: o que o clique instala e o que a pessoa recebe. So o
systemctl e de mentira, e o HOME e temporario. Pula sem GTK."""
import importlib.machinery
import importlib.util
import os
import pathlib
import re
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parent.parent
DAEMON = "discord-game-presence.service"
TRAY = "discord-game-presence-tray.service"
START = f"--user --no-block start {DAEMON}"

# responde pelo que esta no disco, como o systemd: sem arquivo, vazio ou carregado
SYSTEMCTL = """#!/bin/sh
echo "$*" >> "$CALLS"
for unit; do :; done
file="$HOME/.config/systemd/user/$unit"
case "$*" in
    *is-active*) echo inactive; exit 3 ;;
    *LoadState*)
        if [ -s "$file" ]; then echo loaded
        elif [ -e "$file" ]; then echo masked
        else echo not-found; fi ;;
esac
"""


def load(path):
    loader = importlib.machinery.SourceFileLoader("dgp_tray_appimage", str(path))
    spec = importlib.util.spec_from_loader("dgp_tray_appimage", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def version_of(path):
    return re.search(r'^VERSION = "(.*)"$', path.read_text(encoding="utf-8"), re.M).group(1)


class OpenedAppImage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        tmp = pathlib.Path(folder.name).resolve()
        self.home, self.app, self.calls = tmp / "home", tmp / "mnt", tmp / "calls"
        self.units = self.home / ".config/systemd/user"
        self.copy = self.home / ".local/bin/discord-game-presence.py"
        self.home.mkdir()
        self.calls.touch()

        # a mesma arvore que packaging/build.sh monta
        programs, units = self.app / "usr/bin", self.app / "usr/lib/systemd/user"
        programs.mkdir(parents=True)
        units.mkdir(parents=True)
        shutil.copy(ROOT / "discord-game-presence.py", programs / "discord-game-presence")
        shutil.copy(ROOT / "discord-presence-tray.py", programs / "discord-presence-tray")
        shutil.copy(ROOT / "packaging/appimage/AppRun", self.app / "AppRun")
        for unit in (DAEMON, TRAY):
            shutil.copy(ROOT / "systemd" / unit, units / unit)
        image = tmp / "DiscordPresence.AppImage"
        image.write_text(f'#!/bin/sh\necho "AppImage $*" >> "$CALLS"\nexec "{self.app}/AppRun" "$@"\n')
        image.chmod(0o755)
        stub = tmp / "stub"
        stub.mkdir()
        (stub / "systemctl").write_text(SYSTEMCTL)
        (stub / "systemctl").chmod(0o755)

        env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_") and k != "DGP_DAEMON"}
        env.update(HOME=str(self.home), PATH=f"{stub}:{os.environ['PATH']}", CALLS=str(self.calls),
                   APPIMAGE=str(image), APPDIR=str(self.app))
        patcher = patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        try:
            self.tray = load(programs / "discord-presence-tray")
        except (ImportError, ValueError) as error:
            self.skipTest(f"sem GTK/AppIndicator: {error}")

        self.told = []
        self.tray.notify = lambda body, **_: self.told.append(body)
        self.menu = object.__new__(self.tray.Tray)  # sem criar o icone
        self.menu.updating, self.menu.config = False, {}
        self.menu.refresh = self.menu.refresh_soon = lambda *_: None
        self.menu.pause_until = lambda: None

    def log(self):
        return self.calls.read_text().splitlines()

    def installs(self):
        return self.log().count("AppImage install")

    def put_units(self, text="[Service]\nExecStart=/bin/true\n"):
        self.units.mkdir(parents=True)
        for unit in (DAEMON, TRAY):
            (self.units / unit).write_text(text)

    def assertInstalled(self):
        for unit in (DAEMON, TRAY):
            self.assertIn("ExecStart=%h/.local/bin/", (self.units / unit).read_text())
        self.assertTrue(os.access(self.copy, os.X_OK))

    def test_start_daemon_installs_the_services_and_starts(self):
        self.menu.on_toggle_service()
        self.assertInstalled()
        self.assertGreater(self.log().index(START), self.log().index("--user daemon-reload"))
        self.assertIn("~/.local/bin", " ".join(self.told))  # a pessoa fica sabendo

    def test_start_daemon_with_the_service_in_place_just_starts(self):
        self.put_units()
        self.menu.on_toggle_service()
        self.assertIn(START, self.log())
        self.assertEqual((self.installs(), self.told), (0, []))

    def test_the_empty_service_of_1_6_1_is_replaced(self):
        self.put_units("")
        self.menu.on_toggle_service()
        self.assertInstalled()
        self.assertIn(START, self.log())

    def test_a_mask_made_by_hand_stays(self):
        self.units.mkdir(parents=True)
        (self.units / DAEMON).symlink_to("/dev/null")
        self.menu.on_toggle_service()
        self.assertEqual(self.installs(), 0)
        self.assertTrue((self.units / DAEMON).is_symlink())

    def test_the_appimage_of_another_program_is_never_run(self):
        # um terminal em AppImage passa APPIMAGE e APPDIR dele para quem abre por ele
        os.environ["APPDIR"] = str(self.home / "outro")
        self.menu.on_toggle_service()
        self.assertEqual(self.installs(), 0)

    def test_the_restart_after_an_update_opens_only_its_own_appimage(self):
        def opened():
            with patch.object(os, "execv", side_effect=SystemExit) as execv, self.assertRaises(SystemExit):
                self.menu.restart_tray()
            return execv.call_args.args[0]

        self.assertEqual(opened(), os.environ["APPIMAGE"])
        os.environ["APPDIR"] = str(self.home / "outro")
        self.assertEqual(opened(), sys.executable)

    def test_an_install_that_fails_says_why_and_starts_nothing(self):
        (self.app / "usr/lib/systemd/user" / DAEMON).unlink()
        self.menu.on_toggle_service()
        self.assertIn(DAEMON, " ".join(self.told))
        self.assertNotIn(START, self.log())

    def test_restart_daemon_installs_first(self):
        self.menu.on_restart()
        self.assertInstalled()
        self.assertIn(f"--user --no-block restart {DAEMON}", self.log())

    def test_start_at_boot_and_at_login_install_first(self):
        for handler, unit in ((self.menu.on_boot_toggled, DAEMON), (self.menu.on_login_toggled, TRAY)):
            with self.subTest(unit):
                shutil.rmtree(self.units, ignore_errors=True)
                handler(types.SimpleNamespace(get_active=lambda: True))
                self.assertInstalled()
                self.assertEqual(self.log()[-1], f"--user enable {unit}")

    def test_unticking_start_at_boot_installs_nothing(self):
        self.menu.on_boot_toggled(types.SimpleNamespace(get_active=lambda: False))
        self.assertEqual(self.installs(), 0)

    # a copia instalada fica para tras quando o AppImage se atualiza, e e dela
    # que a bandeja le a versao: ofereceria a mesma atualizacao para sempre
    def test_an_older_copy_follows_the_updated_appimage(self):
        self.copy.parent.mkdir(parents=True)
        self.copy.write_text('VERSION = "1.0.0"\n')
        self.tray.update_installed_copy()
        self.assertEqual(version_of(self.copy), version_of(ROOT / "discord-game-presence.py"))
        self.assertInstalled()
        self.assertIn(f"--user --no-block try-restart {DAEMON}", self.log())

    def test_an_older_copy_that_cannot_follow_says_why(self):
        self.copy.parent.mkdir(parents=True)
        self.copy.write_text('VERSION = "1.0.0"\n')
        (self.app / "usr/lib/systemd/user" / DAEMON).unlink()
        self.tray.update_installed_copy()
        self.assertIn(DAEMON, " ".join(self.told))
        self.assertNotIn(f"--user --no-block try-restart {DAEMON}", self.log())

    def test_a_copy_that_is_not_older_is_left_alone(self):
        self.copy.parent.mkdir(parents=True)
        for version in (version_of(ROOT / "discord-game-presence.py"), "99.0.0"):
            with self.subTest(version):
                self.copy.write_text(f'VERSION = "{version}"\n')
                self.tray.update_installed_copy()
                self.assertEqual(self.installs(), 0)

    def test_without_a_copy_opening_installs_nothing(self):
        self.tray.update_installed_copy()
        self.assertEqual(self.log(), [])


if __name__ == "__main__":
    unittest.main()
