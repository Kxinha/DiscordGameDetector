# Changelog

Release notes for each version. GitHub Actions publishes the section of a
version as the notes of its release (see docs/RELEASING.md). Older versions
are described on the [releases page](https://github.com/Kxinha/DiscordGameDetector/releases).

## 1.6.4

The AppImage opens on Ubuntu and Debian, and Start daemon works in it.

* On Ubuntu, Debian and the distros based on them, opening the AppImage showed nothing at all. Its start script had a command that their shell (dash) treats as a fatal error, in every version since 1.0.0. `install` and `daemon` were not affected.
* Opening the AppImage without running `install` showed the tray, but **Start daemon** did nothing, because the service it starts was not there. The first click now installs the app in `~/.local/bin` with both services, the same as `install`, and starts the daemon. **Restart daemon**, **Start at boot** and **Start tray at login** do it too, and a notification says why if the install fails.
* An updated AppImage left that installed copy on the old version, so the tray could offer the same update again and again. A newer AppImage now updates the copy when it opens.
* After an update, a tray started from a terminal that is itself an AppImage comes back instead of opening that terminal.
* The distro matrix now opens the AppImage and clicks **Start daemon** on all six distros. The results are in [docs/TESTING.md](https://github.com/Kxinha/DiscordGameDetector/blob/main/docs/TESTING.md).
* No Ubuntu, no Debian e nos derivados deles, abrir o AppImage não mostrava nada, e isso vinha desde a 1.0.0. Agora a bandeja abre, e o **Start daemon** dela, que não fazia nada sem o `install`, instala os serviços no primeiro clique e liga o daemon. Abrir um AppImage mais novo atualiza também a cópia instalada.

## 1.6.3

Tests and instructions only, the program is the same as 1.6.2.

* The README command for the AppImage is now `install`, which sets up the daemon and the tray. Just opening the AppImage shows only the tray.
* The distro matrix also installs from the AppImage, on Fedora and openSUSE, so a broken `install` like the one of [#1](https://github.com/Kxinha/DiscordGameDetector/issues/1) is caught before a release. The results are in [docs/TESTING.md](https://github.com/Kxinha/DiscordGameDetector/blob/main/docs/TESTING.md).
* A unit test that failed about once in 500 runs on a busy machine no longer does.
* Só testes e instruções, o programa é o mesmo da 1.6.2. O README agora manda usar o `install` do AppImage, que deixa o daemon e a bandeja prontos, e a matriz de testes passou a cobrir o AppImage.

## 1.6.2

Installing from the AppImage now sets up working services.

* `./DiscordPresence-*.AppImage install` left an empty `discord-game-presence.service`, which systemd treats as masked and refuses to enable. The service files were never inside the AppImage and the installer hid the error. The daemon and the tray services now come with it, and if a file is missing the install stops and says which one. Reported by micheal-hill in [#1](https://github.com/Kxinha/DiscordGameDetector/issues/1).
* If you already installed from an older AppImage, run `install` again with this one and it replaces the empty file. The script and the packages never had this problem.
* First version under GPL-3.0-or-later. Versions up to 1.6.1 stay under the MIT License.
* O `install` do AppImage deixava um serviço vazio, que o systemd não liga. Agora ele instala os dois serviços, do daemon e da bandeja, e quem já tinha instalado só precisa rodar de novo com este AppImage. O script e os pacotes nunca tiveram esse problema. Primeira versão com a licença GPL-3.0-or-later.

## 1.6.1

The update check no longer depends on the GitHub API.

* GitHub's API answers only 60 requests per hour for each address without a login, and every program on the computer shares that limit, so **Check for updates now** and **Update now** could fail with "HTTP Error 403: rate limit exceeded". The latest version now comes from the release page redirect, and the file list with every sha256 comes from the release's `SHA256SUMS`. GitLab is the second source and the API only the last one. The release notes come from CHANGELOG.md of that version.
* Versions before 1.6.1 still ask the API, so if the tray shows that 403 while updating to 1.6.1, try again after an hour or run the installer once.
* A busca por atualização não depende mais da API do GitHub, que só responde 60 vezes por hora para cada endereço, somando todos os programas do PC. A versão nova sai da página da release, com o GitLab de reserva.

## 1.6.0

Every game shows up by itself, including the ones Discord does not know.

* **Every game in Discord's list, automatically.** Steam games are recognized by their Steam ID (the `SteamLaunch AppId=N` that Steam puts around every game, native or Proton), which also covers games with no executable in Discord's list at all. Games started elsewhere (Heroic, Lutris, Bottles, Wine, native) are matched by their program with arRPC's rules. They show up with the name and icon Discord already has, the play time since you pressed Play, and the game's own process ID; they clear a couple of seconds after the game closes.
* **Games Discord does not know, under their own name.** Your own games, Steam games missing from Discord's list and anything with a menu shortcut in the Game category show up as "Playing *the game's name*" through one application of yours: paste its ID once in **Apps Discord can see → Games Discord doesn't know**. Discord's client shows the name sent with the activity instead of the application's (see docs/AUTO-DETECTION.md).
* **Control from the tray.** **Every game Discord knows (automatic)** turns it on or off, and **Games found automatically** lists what is open: untick a game to keep it off your profile, tick it again under Hidden to bring it back. Changes apply in seconds without restarting the daemon.
* Apps with their own entry (CS2, Minecraft, Roblox, L4D2, GTA SA, RuneScape, TBH) keep their detailed presence, and turning one of them off also keeps the automatic one away.
* Discord's list (13 MB) is downloaded once a week and turned into a 5 MB index by a separate process, so the daemon stays as small as before. `--scan` lists the games found and why.
* The window for adding an app is now a Qt window that follows the Plasma theme (needs PySide6, which the installer adds on KDE Plasma; without it the GTK window is used as before).

* Todo jogo que o Discord conhece aparece sozinho: os da Steam pelo ID da Steam (nativos ou Proton, até os sem executável na base), os outros pelo programa. Jogos que o Discord não conhece (os seus, os da Steam fora da base, os com atalho de jogo no menu) aparecem com o nome deles por um único app seu. Na bandeja dá para desligar tudo ou esconder um jogo só. A janela de adicionar app agora é em Qt.

## 1.5.11

Updates and links use the current GitHub and GitLab account names.

* The old account names only worked through redirects. The update check, the installer and the packages now point straight at the right place. Updating is recommended.
* As atualizações e os links agora usam o nome atual da conta no GitHub e no GitLab. Recomendado atualizar.

## 1.5.10

Lower CPU use while Discord Presence runs in the background.

* The daemon waits for the Discord IPC socket before starting detection and resumes automatically when the client comes back.
* Process scans reuse names and arguments for unchanged processes. Browser detection skips unrelated KWin window details and only reads tabs for a visible media site when checking browsing activity.
* The tray queries systemd once per refresh and updates only the affected submenu when the install type or app suggestions change.
* Menos CPU em segundo plano. O detector aguarda o socket do Discord, reaproveita dados de processos e reduz consultas ao KWin. A bandeja faz uma consulta ao systemd por atualização.

## 1.5.9

Games publish Rich Presence with their own process ID on Linux.

* CS2 uses the native game process when Steam also runs the cs2.sh launcher. Closing the game clears the same process ID. CS2 appeared in Recent Activity after a live test on Vesktop.
* The scan report shows the published PID and Discord application ID. Set `use_game_pid` to `false` for a game to compare with the previous behavior.
* No Linux, a presença do CS2 usa o PID do jogo mesmo com o script da Steam aberto. O CS2 apareceu em Atividade recente no teste com o Vesktop.

## 1.5.8

Tested on every distro the README promises.

* New distro matrix (`tests/distros/run.sh`): Arch, Ubuntu 24.04 and 26.04, Debian 13, Fedora and openSUSE Tumbleweed, each in a container with systemd as PID 1, a real `systemctl --user` session and a headless X server, installed both with `curl | bash` and with the native package. Each one starts a fake game that has to reach a fake Discord socket and clear when it closes, registers the tray with a StatusNotifier host (what Plasma uses), clicks its menu over D-Bus, and runs the unit tests with that distro's Python. `tests/distros/vm.sh` does the same in a real Ubuntu 24.04 VM (KVM). Results in [docs/TESTING.md](docs/TESTING.md).
* The Arch package listed the tray icon library (`libayatana-appindicator`) and `librsvg` as optional, so a plain `pacman -U` gave a daemon with no tray. They are real dependencies now. Found by the matrix.
* *Quit tray* sits apart from *Restart daemon*, behind a separator, and leaves a line in the journal when clicked, so a tray that closed has an explanation.

* Testado em todas as distros do README (containers e VM). O pacote do Arch agora puxa a biblioteca da bandeja, e o *Quit tray* ficou separado do *Restart daemon*.

## 1.5.7

Notifications with the app icon.

* Notifications asked for the `software-update-available` icon, which Breeze does not have, so KDE showed a blank file in its place, and the header had no icon at all. Every notification now carries the app's own icon and points to its menu entry, so KDE shows the icon in the header too.

* As notificações agora têm o ícone do app, no cabeçalho e ao lado do texto, em vez do arquivo em branco.

## 1.5.6

The tray is in the application menu.

* The script install (`curl ... | bash`, and the tray's own updates) never created a menu entry, so once the tray was closed with *Quit* there was no way to open it again without a terminal. The tray now adds **Discord Presence Tray** to the application menu the first time it runs from `~/.local/bin`. The entry starts the tray's user service, so it never opens a second copy. The `.pkg.tar.zst`, `.deb`, `.rpm` and AppImage already had their own entry and are left alone.
* Opening the tray while it is already running no longer adds a second icon.

* A bandeja aparece no menu do KDE (instalação por script), e abrir de novo não duplica o ícone.

## 1.5.5

The real reason YouTube kept disappearing.

* Chrome has a single media player (MPRIS) for all tabs, and it goes to the last tab that made a sound. A page that uses Web Audio (Agents Web, WhatsApp Web and other chat sites) playing a short notification takes the player and keeps it, showing "Paused" or "Stopped" with no title, while YouTube goes on playing in its tab. Measured in Chrome 158: only pressing play on the video again gives the player back, pausing does not. Now the video that was playing keeps the presence while its tab is still open on the same video, its time has not run out, and no other media is really playing for more than 20 s.
* A different title on a paused player is no longer taken as an ad: ads play, a paused title is another tab holding the player.
* The 1.5.4 muted video workaround is gone. Muting was not the cause (Chrome keeps publishing muted videos, verified), and the workaround could keep a paused video on the profile.

* O YouTube sumia porque outra aba (Agents, WhatsApp Web) tocava um aviso e pegava o único player de mídia do Chrome. Agora o vídeo que estava tocando segura a presença enquanto a aba dele continua aberta e o tempo não acabou. Mute nunca foi o problema, e o remendo da 1.5.4 saiu.

## 1.5.4

Muted YouTube videos show up again.

* Chrome only publishes a media player (MPRIS) for media with sound, so a muted video vanished from the presence, and in 1.5.3 nothing was shown at all. Now a YouTube video open in a visible Chrome window counts as watched even without sound: title, channel, cover and the time since it was opened. It stops after the length of the video (plus 2 min), or when the window is minimized or shows another page.

* Vídeo do YouTube mutado volta a aparecer: o Chrome não publica player de mídia sem som, então agora a janela visível com o vídeo aberto basta.

## 1.5.3

YouTube detection is faster and stops crying wolf.

* **Real time.** YouTube and YouTube Music are read every 2 s instead of 5 s, so a new video shows up in about 2 s. Updates are still spaced at least 4 s apart, under Discord's limit of 5 per 20 s.
* **No more "On channel <video title>".** The daemon read the saved session of Chrome profiles that were not even open, and mixed an old channel tab from them with the title of the window you are looking at. Now only profiles the browser has loaded count.
* **Far fewer false "Ad".** A title that does not match the tab is no longer called an ad when it is a real video: one Chrome knows from history (another tab, the next video, a thumbnail preview) or the one the window itself shows. The window title from KWin also identifies YouTube on its own while Chrome has not saved the session yet.
* **YouTube Premium.** New tray option *Presence details > YouTube > I have YouTube Premium* (config `"premium": true`): nothing is ever shown as an ad.

* Detecção do YouTube em tempo real (2 s), sem "No canal <título do vídeo>" vindo de perfil do Chrome fechado, bem menos "Anúncio" falso, e opção YouTube Premium na bandeja.

## 1.5.2

The AUR recipe is gone: the project is distributed only through the releases on GitHub and GitLab (script installer, `.pkg.tar.zst`, `.deb`, `.rpm`, AppImage). Nothing changes for an existing install.

* A receita do AUR foi removida: o projeto sai só pelas releases do GitHub e do GitLab.

## 1.5.1

Counter-Strike 2: the Game State Integration file is now written when the daemon starts, so map and score show up the first time you open CS2 (1.5.0 only wrote it with the game already open, which meant opening CS2 twice).

* O arquivo do CS2 agora é gravado quando o daemon inicia: mapa e placar já aparecem na primeira vez que você abre o jogo.

## 1.5.0

Counter-Strike 2 with map and score, Twitch, Netflix, Crunchyroll and Spotify in the browser, your own apps from a window, and the tray now says when Discord is the problem.

```bash
curl -fsSL https://raw.githubusercontent.com/Kxinha/DiscordGameDetector/main/install.sh | bash
```

Already on 1.4.x? The tray offers the update.

### New

* **Counter-Strike 2**: mode and map ("Competitivo · Mirage"), your team's score, your K/A/D, warmup and end of match, through Valve's official Game State Integration. The config file is written to every CS2 install found; restart CS2 once. Only 127.0.0.1, with a random token.
* **Twitch, Netflix, Crunchyroll and Spotify Web** in Chrome, Chromium, Brave, Vivaldi, Edge and Firefox. They are not in Discord's list, so each needs an Application ID of your own; the tray shows "(needs an Application ID)" and takes it in two clicks.
* **Add your own app…**: a small window to pick a running program, write the text and paste an Application ID. It checks the ID with Discord and shows "Friends will see: Playing *name*" before saving. **Edit an app** changes it later.
* **Discord status in the tray**: "Discord: Vesktop ready", or "⚠ Discord not found" / "⚠ Vesktop has Rich Presence off" with **How to fix this**, instead of a tray that looks broken.
* **Report a problem**: opens a GitHub issue already filled with version, distro, desktop, Discord client and the last log lines, or copies the same report. Titles, links, quoted text and your home path are removed first, and nothing is sent until you press Create.
* README in English (Portuguese kept in README.pt-BR.md), MIT LICENSE file, issue templates.
* GitHub Actions: tests, the daemon against a fake Discord, the installer and every package on each push; a tag publishes the release. Releases no longer depend on one PC.

### Em português

CS2 com mapa e placar, Twitch, Netflix, Crunchyroll e Spotify no navegador, janela para adicionar um app seu, aviso na bandeja quando o problema é o Discord (com o caminho para ligar o Rich Presence no Vesktop) e **Report a problem**, que abre a issue já preenchida sem títulos, links nem caminhos pessoais.
