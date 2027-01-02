#!/usr/bin/env bash
# Copyright (C) 2026 Kxinha. This credit must be kept, see the end of LICENSE.
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Runs inside the container as the normal user "tester" (real systemd user
# manager and session bus). $1 = script | package | appimage, $2 = distro name.
set -u
KIND="$1"; DISTRO="$2"
res() { echo "RESULT|$1|$2|${3:-}"; }
UNITS=(discord-game-presence.service discord-game-presence-tray.service)
# is-enabled exits 0 when only one of them is, so look at what it says of both
units_enabled() {
    res "daemon and tray units enabled" \
        "$([ "$(systemctl --user is-enabled "${UNITS[@]}" 2>/dev/null)" = $'enabled\nenabled' ] && echo ok || echo fail)" \
        "$(systemctl --user is-enabled "${UNITS[@]}" 2>&1 | tr '\n' ' ')"
}
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
cd ~

# a headless X server, as a desktop session would have
Xvfb :99 -screen 0 1280x800x24 >/dev/null 2>&1 &

if [ "$KIND" = script ]; then
    # exactly what the README says, with the release served from the test files
    cat /src/install.sh | SKIP_VESKTOP=1 DGP_RELEASE_URL=file:///rel bash > /tmp/install.log 2>&1
    code=$?
    res "installer (curl, then bash) exits 0" "$([ $code = 0 ] && echo ok || echo fail)" "$(tail -3 /tmp/install.log | tr '\n' ' ')"
    res "installer verified sha256" "$(grep -q 'sha256 conferido' /tmp/install.log && echo ok || echo fail)"
    res "dependencies installed with the distro's package manager" \
        "$(grep -q 'instalando dependencias' /tmp/install.log && echo ok || echo fail)" \
        "$(grep 'instalando dependencias' /tmp/install.log | head -1)"
    units_enabled
elif [ "$KIND" = appimage ]; then
    # the AppImage carries the app, Python and GTK come from the distro
    case "$DISTRO" in
        arch)      sudo pacman -S --noconfirm --needed python iproute2 python-gobject gtk3 \
                       libayatana-appindicator librsvg ;;
        ubuntu*|debian*) sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
                       python3 iproute2 python3-gi gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1 librsvg2-common ;;
        fedora)    sudo dnf install -y python3 iproute python3-gobject gtk3 libappindicator-gtk3 librsvg2 ;;
        opensuse*) sudo zypper --non-interactive install python3 iproute2 python3-gobject gtk3 \
                       libayatana-appindicator3-1 typelib-1_0-AyatanaAppIndicator3-0_1 ;;
        *)         false ;;
    esac > /tmp/install.log 2>&1
    code=$?
    res "Python and GTK come from the distro" "$([ $code = 0 ] && echo ok || echo fail)" "$(tail -2 /tmp/install.log | tr '\n' ' ')"
    [ $code = 0 ] || { echo "SUMMARY|$KIND|fail|dependencies"; exit 1; }
    cp /rel/DiscordPresence-*.AppImage app.AppImage && chmod +x app.AppImage
    # a container has no FUSE and its /tmp is noexec
    image_env=(env TMPDIR="$HOME" APPIMAGE_EXTRACT_AND_RUN=1)
    # first what many people do, just open it and use the menu; then clean up
    "${image_env[@]}" python3 /src/tests/distros/checks.py opened
    systemctl --user disable --now "${UNITS[@]}" > /dev/null 2>&1
    rm -f ~/.local/bin/discord-*.py ~/.config/systemd/user/discord-game-presence*.service
    systemctl --user daemon-reload
    # and what the README says
    "${image_env[@]}" ./app.AppImage install > /tmp/install.log 2>&1
    code=$?
    res "AppImage install exits 0" "$([ $code = 0 ] && echo ok || echo fail)" "$(tail -3 /tmp/install.log | tr '\n' ' ')"
    systemctl --user enable "${UNITS[@]}" > /tmp/enable.log 2>&1 || cat /tmp/enable.log
    units_enabled
else
    case "$DISTRO" in
        arch)        sudo pacman -U --noconfirm /rel/*.pkg.tar.zst ;;
        ubuntu*|debian*) sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y /rel/*.deb ;;
        fedora)      sudo dnf install -y /rel/*.rpm ;;
        *)           false ;;
    esac > /tmp/install.log 2>&1
    code=$?
    res "native package installs with its dependencies" "$([ $code = 0 ] && echo ok || echo fail)" "$(tail -2 /tmp/install.log | tr '\n' ' ')"
    [ $code = 0 ] || { echo "SUMMARY|$KIND|fail|package"; exit 1; }
    systemctl --user daemon-reload
fi

python3 /src/tests/distros/checks.py "$KIND"
checks=$?

if [ "$KIND" = script ]; then
    rm -rf /tmp/src && mkdir /tmp/src && tar -C /src --exclude=./.build --exclude=./dist --exclude=./tests/distros/out --exclude=__pycache__ -cf - . | tar -C /tmp/src -xf -
    (cd /tmp/src && python3 -m unittest discover -s tests) > /tmp/unit.log 2>&1
    grep -A30 '^FAIL:\|^ERROR:' /tmp/unit.log
    out="$(grep '^FAIL:\|^ERROR:' /tmp/unit.log | tr '\n' ' ')$(tail -3 /tmp/unit.log | tr '\n' ' ')"
    res "unit tests with this distro's python $(python3 -c 'import platform; print(platform.python_version())')" \
        "$(echo "$out" | grep -q '^.*OK' && echo ok || echo fail)" "$out"
fi
exit $checks
