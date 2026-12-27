#!/usr/bin/env python3
# Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE.
# SPDX-License-Identifier: GPL-3.0-or-later

"""Ponta a ponta da deteccao automatica com um Discord falso.

Sobe o daemon de verdade com um catalogo de jogos falso e confere: um jogo da
Steam (reaper "SteamLaunch AppId=N" com o jogo Proton dentro) sai com o app
que a base liga ao AppId e o PID do executavel do jogo, nao do reaper nem dos
servicos do Wine; um jogo Wine fora da Steam sai pelo executavel; um jogo que
o Discord nao conhece, com atalho na categoria Game do menu, sai pelo app
"other-games" com o nome dele no campo "name"; esconder um jogo no config o
apaga em segundos, sem restart; fechar o jogo apaga com o mesmo PID; e o
SIGTERM apaga o resto.

Feito para rodar isolado, sem ver o Discord de verdade nem a rede:

    bwrap --ro-bind / / --dev /dev --proc /proc --unshare-pid --unshare-net \\
          --tmpfs /run/user/$(id -u) --tmpfs /tmp --die-with-parent \\
          python3 tests/e2e_auto.py
"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from e2e_fake_discord import FakeDiscord, spawn  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
DAEMON = ROOT / "discord-game-presence.py"
STEAM_GAME = "222222222222222222"
WINE_GAME = "333333333333333333"
OTHER = "444444444444444444"
APPS = [
    {"id": STEAM_GAME, "name": "Jogo da Steam", "icon_hash": "a1b2",
     "executables": [{"name": "bin/jogosteam.exe", "os": "win32", "is_launcher": False}],
     "third_party_skus": [{"distributor": "steam", "id": "4242"}]},
    {"id": WINE_GAME, "name": "Jogo Wine",
     "executables": [{"name": "jogo wine/jogowine.exe", "os": "win32", "is_launcher": False}],
     "third_party_skus": []},
]
STEAM_EXE = r"Z:\Steam\steamapps\common\Jogo\bin\jogosteam.exe"
WINE_EXE = r"Z:\Games\Jogo Wine\jogowine.exe"


def load_daemon():
    loader = importlib.machinery.SourceFileLoader("dgp", str(DAEMON))
    spec = importlib.util.spec_from_loader("dgp", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def main():
    if os.path.exists(f"/run/user/{os.getuid()}/bus"):
        sys.exit("rode dentro do bwrap (veja o docstring): o D-Bus real esta visivel")
    tmp = pathlib.Path(tempfile.mkdtemp())
    run, config, cache, data, dirs = (tmp / n for n in ("run", "config", "cache", "data", "dirs"))
    for folder in (run, config, cache / "discord-game-presence", data / "applications", dirs):
        folder.mkdir(parents=True)
    env = dict(os.environ, XDG_RUNTIME_DIR=str(run), XDG_CONFIG_HOME=str(config),
               XDG_CACHE_HOME=str(cache), XDG_DATA_HOME=str(data), XDG_DATA_DIRS=str(dirs),
               PYTHONUNBUFFERED="1")
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)

    dgp = load_daemon()
    (cache / "discord-game-presence" / "detectable.json").write_text(json.dumps(APPS))
    time.sleep(0.05)
    dgp.build_catalog(APPS, cache / "discord-game-presence" / "catalog.sqlite")

    # um jogo seu: atalho na categoria Game do menu apontando para o programa
    # dele, aqui um script (copiar o sleep nao serve: no Ubuntu ele e o
    # coreutils multi-chamada, que recusa outro nome)
    game_bin = data / "bin" / "MeuJogo"
    game_bin.parent.mkdir()
    game_bin.write_text("#!/bin/sh\nsleep \"$1\"\n")
    game_bin.chmod(0o755)
    (data / "applications" / "meujogo.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Meu Jogo\nExec={game_bin}\n"
        "Categories=Game;ArcadeGame;\n")

    games = {key: {"enabled": False} for key in dgp.GAMES}
    games["other-games"] = {"client_id": OTHER, "enabled": True}
    config_file = config / "discord-game-presence.json"
    config_file.write_text(json.dumps({"games": games}))

    results = []

    def check(label, ok, detail=""):
        results.append(ok)
        print(f"[{'ok' if ok else 'FALHOU'}] {label}{(': ' + detail) if detail else ''}",
              flush=True)

    child = ("import os, subprocess, time;"
             "run = lambda argv0: subprocess.Popen(['bash', '-c', 'exec -a \"$0\" sleep 300', argv0]);"
             "run(r'C:\\windows\\system32\\services.exe');"
             "run(os.environ['GAME_EXE']);"
             "time.sleep(300)")
    steam_started = time.time()
    reaper = subprocess.Popen(
        ["bash", "-c", 'exec -a /fake/steamrt64/reaper "$@"', "reaper", sys.executable, "-c",
         child, "SteamLaunch", "AppId=4242", "--", "proton", "waitforexitandrun"],
        start_new_session=True, env=dict(os.environ, GAME_EXE=STEAM_EXE))
    wine = spawn(WINE_EXE, "sleep", "300")
    mine = subprocess.Popen([str(game_bin), "300"])
    decoy = spawn("tail", sys.executable, "-c", "import time; time.sleep(300)", WINE_EXE,
                  STEAM_EXE)
    time.sleep(1.5)

    discord = FakeDiscord(str(run / "discord-ipc-0"))
    status = run / "discord-game-presence" / "status.json"
    daemon = subprocess.Popen([sys.executable, "-I", str(DAEMON)], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    steam_pid = None
    try:
        steam = discord.wait(lambda e: e[1] == STEAM_GAME and e[2], 20)
        check("jogo da Steam publicado pelo AppId", bool(steam))
        if steam:
            names = {}
            for pid in os.listdir("/proc"):
                if pid.isdigit():
                    try:
                        argv0 = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0]
                        names[int(pid)] = argv0.decode(errors="replace")
                    except OSError:
                        pass
            steam_pid = steam[3]
            check("com o PID do executavel do jogo, nao do reaper nem do Wine",
                  names.get(steam_pid) == STEAM_EXE, names.get(steam_pid, "?"))
            start = steam[2].get("timestamps", {}).get("start", 0)
            check("tempo desde o Jogar da Steam", abs(start - steam_started) <= 3,
                  f"{start - steam_started:+.1f}s")
            check("sem nome trocado (o Discord ja conhece o app)", "name" not in steam[2])
            check("icone do app como imagem",
                  steam[2].get("assets", {}).get("large_image", "").startswith(
                      f"https://cdn.discordapp.com/app-icons/{STEAM_GAME}/a1b2"))

        wine_shown = discord.wait(lambda e: e[1] == WINE_GAME and e[2], 15)
        check("jogo Wine fora da Steam publicado pelo executavel",
              bool(wine_shown) and wine_shown[3] == wine.pid)

        other = discord.wait(lambda e: e[1] == OTHER and e[2], 15)
        check("jogo que o Discord nao conhece sai com o nome dele",
              bool(other) and other[2].get("name") == "Meu Jogo" and other[3] == mine.pid,
              json.dumps(other[2]) if other else "nada")

        time.sleep(1)
        try:
            showing = json.loads(status.read_text())["showing"]
        except (OSError, ValueError, KeyError):
            showing = {}
        check("estado da bandeja lista os automaticos com nome",
              showing.get(f"auto:{STEAM_GAME}", {}).get("name") == "Jogo da Steam"
              and showing.get(f"auto:{STEAM_GAME}", {}).get("auto") == "steam"
              and showing.get("other:meu-jogo", {}).get("name") == "Meu Jogo", str(showing))
        scan = subprocess.check_output([sys.executable, "-I", str(DAEMON), "--scan"],
                                       env=env, text=True, timeout=30)
        check("scan explica a deteccao automatica",
              "Jogo da Steam [222222222222222222] via Steam 4242" in scan
              and "Meu Jogo (fora da base" in scan, scan.split("deteccao automatica:")[-1][:600])

        hidden_at = time.time()
        saved = json.loads(config_file.read_text())
        saved["auto"] = {"hidden": {WINE_GAME: "Jogo Wine"}}
        config_file.write_text(json.dumps(saved))
        gone = discord.wait(lambda e: e[1] == WINE_GAME and e[2] is None and e[0] > hidden_at, 12)
        check("esconder no config apaga em segundos, sem restart",
              bool(gone) and daemon.poll() is None,
              f"{gone[0] - hidden_at:.1f}s" if gone else "continuou")

        closed_at = time.time()
        os.killpg(reaper.pid, signal.SIGKILL)
        reaper.wait()
        closed = discord.wait(lambda e: e[1] == STEAM_GAME and e[2] is None
                              and e[0] > closed_at, 15)
        check("fechar o jogo apaga com o mesmo PID",
              bool(closed) and closed[3] == steam_pid,
              f"{closed[0] - closed_at:.1f}s" if closed else "nao apagou")

        known = {STEAM_GAME, WINE_GAME, OTHER}
        stray = [e for e in discord.events if e[2] and e[1] not in known]
        check("nada alem dos jogos foi publicado (iscas e servicos do Wine)", not stray,
              str(stray[:2]))
        again = [e for e in discord.events if e[1] == WINE_GAME and e[2] and e[0] > hidden_at + 3]
        check("o escondido nao voltou", not again)

        mark = time.time()
        daemon.send_signal(signal.SIGTERM)
        code = daemon.wait(timeout=15)
        cleared = discord.wait(lambda e: e[1] == OTHER and e[2] is None and e[0] >= mark, 3)
        check("SIGTERM apaga o que sobrou e sai com 0", bool(cleared) and code == 0,
              f"saida {code}")
    finally:
        for proc in (wine, mine, decoy):
            proc.kill()
        try:
            os.killpg(reaper.pid, signal.SIGKILL)
        except OSError:
            pass
        if daemon.poll() is None:
            daemon.kill()
        log = daemon.stdout.read() if daemon.stdout else ""
        print("--- log do daemon ---")
        print(log.strip()[-3000:])
    print(f"{sum(results)}/{len(results)} ok")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
