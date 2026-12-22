# Automatic detection

Since 1.6.0 the daemon shows every game Discord's own list knows, plus games
it does not know, without an entry per game. This page says how, and which
facts about Discord it relies on.

## Discord's list, as a small index

The list is public: `GET https://discord.com/api/v9/applications/detectable`
(no login), the same one Vesktop and arRPC download. In December 2026 it had
25,788 applications, 20,788 Steam IDs (`third_party_skus` with distributor
`steam`) and only 8 Linux executables.

`discord-game-presence --catalog` downloads it when the cached copy is older
than a week and writes only what detection needs to
`~/.cache/discord-game-presence/catalog.sqlite` (about 5 MB, 20,471
applications): names, icons, Steam IDs, executable names and their arguments.
The daemon runs it as a separate process at start and every six hours, so the
13 MB of JSON never lives in the daemon. Without the index (offline on the
first start, no `sqlite3` module) only the detection by Discord's list stops;
everything else keeps working.

## Who is who

| Source | How | Process ID sent to Discord |
|---|---|---|
| Steam | a `reaper` (or `steam-launch-wrapper`) whose arguments carry `SteamLaunch AppId=N`; the index maps N to the Discord application | the process in the reaper's tree that is one of the application's executables; if none is listed, the largest process that is not a wrapper (runtime, Proton, Wine services, overlays, crash reporters), chosen once and kept while it lives |
| Discord's list | arRPC's rules: path suffixes, arguments as whole words, launchers skipped, names shared by several games need more of the path. The name root (`Unturned.x86_64` for `unturned.exe`) only counts inside a game folder (`steamapps/common`, `Games`, Heroic, Lutris, Bottles, a Wine prefix) | the matched process |
| Menu shortcut | a `.desktop` file in the **Game** category whose `Exec` program (or script) is running; Steam links, Flatpak, terminals and known launchers are skipped | the matched process |
| Steam, not in the list | the name from `appmanifest_N.acf`; Proton and Steam runtimes are skipped | as for Steam |

A Steam game waits up to 12 seconds for its listed executable before falling
back to the largest process, so a launcher does not take the presence first.
Changing the process ID reopens the connection, which Discord slows down, so
it only changes when the chosen process ends or the listed executable appears.

Entries with their own detector (CS2, Minecraft, Roblox, L4D2, GTA SA,
RuneScape, TBH) keep it: an application ID that belongs to an entry, enabled
or not, is never published by the automatic detection.

## Games Discord does not know

Rich Presence needs an application ID, and normally Discord shows that
application's name. The current client takes the activity's own `name`
instead. From Discord's web client (`web.*.js` served by discord.com, read on
2026-12-21), the `SET_ACTIVITY` schema accepts
`name: e.string().min(1).max(128)` and the handler builds the activity as:

```js
_ = {...u, name: u.name ?? t.application.name, type: u.type ?? PLAYING}
```

The Social SDK documents the same override (`Activity::SetName`, June 2026).
So one application of yours, whatever it is called, can show "Playing
Endless Dead", "Playing MicroRPG" and so on. Its ID goes in the `other-games`
entry (tray: **Apps Discord can see → Games Discord doesn't know**). Without
it, those games are only listed in the tray and in `--scan`.

## One presence, not two

When the client detects the same game on its own (Vesktop 1.7 detects Steam
games through the same `SteamLaunch AppId=N` and Discord's list), Discord's
`LocalActivityStore` drops its plain "Playing *game*" if a Rich Presence
activity with that name or application is already there. Ours uses the
application from Discord's list, so they merge.

## Recent Activity

Discord records play time from the games its client detects itself
(`RunningGameStore`, `RUNNING_GAME_HEARTBEAT`). Rich Presence links to such a
game through the process ID, which is why the daemon sends the game's own
PID. On a client that does not detect the game by itself, the presence still
shows, but whether it lands in Recent Activity is up to Discord. See
[RECENT-ACTIVITY.md](RECENT-ACTIVITY.md) to compare.

## Turning it off

* Everything automatic: `{"auto": {"enabled": false}}` in
  `~/.config/discord-game-presence.json`, or the tray checkbox.
* One game: `{"auto": {"hidden": {"<application id>": "name"}}}`; games
  Discord does not know use the key `other:<name-in-lowercase-with-dashes>`.
  The tray writes this when you untick a game.

The daemon reads the file again when it changes; no restart needed.
