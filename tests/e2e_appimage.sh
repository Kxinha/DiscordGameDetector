#!/usr/bin/env bash
# Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE.
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Ponta a ponta do AppImage, no mesmo arquivo que vai para a release:
#
#   packaging/build.sh appimage && bash tests/e2e_appimage.sh
#   bash tests/e2e_appimage.sh outro/DiscordPresence-X.Y.Z-x86_64.AppImage
#
# Ate a 1.6.1 o AppImage saia sem os servicos e o install escondia o erro: ficava
# um .service de 0 bytes, que o systemd trata como mascarado e nao liga (issue #1).
#
# Nada do usuario e tocado: o HOME e temporario e o systemctl que o install chama
# e de mentira. Quem julga os servicos e o systemctl de verdade, com --root numa
# pasta a parte, sem falar com o systemd que esta rodando.
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$REPO/discord-game-presence.py")"
APP="${1:-$REPO/dist/DiscordPresence-$VERSION-x86_64.AppImage}"
[ -f "$APP" ] || { echo "nao achei $APP, rode packaging/build.sh appimage"; exit 2; }
SYSTEMCTL="$(command -v systemctl)" || { echo "precisa do systemctl"; exit 2; }

T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
cp "$APP" "$T/app.AppImage"; chmod +x "$T/app.AppImage"
mkdir "$T/stub"
cat > "$T/stub/systemctl" <<S
#!/bin/sh
echo "systemctl \$*" >> "$T/calls.log"
S
printf '#!/bin/sh\necho "python3 $*"\n' > "$T/stub/python3"  # diz quem ia rodar, sem abrir janela
chmod +x "$T/stub/systemctl" "$T/stub/python3"
export PATH="$T/stub:$PATH" TMPDIR="$T"
export APPIMAGE_EXTRACT_AND_RUN=1  # nem todo lugar que testa tem FUSE

DAEMON=discord-game-presence.service
TRAY=discord-game-presence-tray.service
FAIL=0
ok() { if eval "$2"; then echo "[ok] $1"; else echo "[FALHOU] $1"; FAIL=1; fi; }
new_home() {
    export HOME="$T/$1"
    BIN="$HOME/.local/bin" UNITS="$HOME/.config/systemd/user"
    mkdir -p "$HOME"
}
# o programa que o servico chama existe e e executavel (%h e a pasta do usuario)
runs() {
    local exe; exe="$(sed -n 's/^ExecStart=//p' "$UNITS/$1")"
    [ -n "$exe" ] && [ -x "${exe/#%h/$HOME}" ]
}
# o systemd aceita ligar o que foi instalado (um arquivo vazio da "is masked")
enables() {
    local root="$T/root"
    rm -rf "$root"; mkdir -p "$root/etc/systemd/user"
    cp "$UNITS"/*.service "$root/etc/systemd/user/"
    "$SYSTEMCTL" --quiet --global --root="$root" enable "$@"
}

echo "--- install numa pasta limpa"
new_home limpo
"$T/app.AppImage" install > "$T/o1" 2>&1; c1=$?
cat "$T/o1"
ok "saiu com 0" '[ $c1 = 0 ]'
ok "daemon e bandeja em ~/.local/bin, executaveis" '[ -x "$BIN/discord-game-presence.py" ] && [ -x "$BIN/discord-presence-tray.py" ]'
ok "o servico do daemon chama esse programa" 'runs $DAEMON'
ok "o servico da bandeja tambem" 'runs $TRAY'
ok "o systemd aceita ligar os dois" 'enables $DAEMON $TRAY'
ok "recarregou o systemd do usuario" 'grep -q -- "--user daemon-reload" "$T/calls.log"'
ok "diz como ligar os dois" 'grep -q "enable --now $DAEMON" "$T/o1" && grep -q "enable --now $TRAY" "$T/o1"'

echo "--- por cima do .service vazio que a 1.6.1 deixava"
new_home quebrado
mkdir -p "$UNITS"; : > "$UNITS/$DAEMON"
"$T/app.AppImage" install > "$T/o2" 2>&1; c2=$?
ok "conserta quem ja tinha instalado" '[ $c2 = 0 ] && enables $DAEMON $TRAY'

echo "--- aberto com dois cliques, e como a bandeja se reabre depois de atualizar"
# o dash, que e o sh do Debian e do Ubuntu, encerra o script num shift sem
# argumento: ate a 1.6.3 abrir o AppImage neles nao mostrava nada
for arg in "" tray; do
    "$T/app.AppImage" $arg > "$T/o4" 2>&1; c4=$?
    ok "abre a bandeja ${arg:-sem argumento} (sh = $(readlink -f /bin/sh))" \
        '[ $c4 = 0 ] && grep -q "^python3 .*/usr/bin/discord-presence-tray$" "$T/o4"'
done

echo "--- AppImage montado sem os servicos"
new_home faltando
( cd "$T" && env -u APPIMAGE_EXTRACT_AND_RUN ./app.AppImage --appimage-extract >/dev/null )
rm -rf "$T/squashfs-root/usr/lib"
"$T/squashfs-root/AppRun" install > "$T/o3" 2>&1; c3=$?
cat "$T/o3"
ok "falha em vez de dizer que instalou" '[ $c3 != 0 ] && ! grep -q "^Installed" "$T/o3"'
ok "diz qual arquivo faltou" 'grep -q "systemd/user/$DAEMON" "$T/o3"'
ok "nao deixa um .service vazio" '[ ! -e "$UNITS/$DAEMON" ] || [ -s "$UNITS/$DAEMON" ]'
exit $FAIL
