# Changelog

## 0.14.0

Brought up to date with the TRaSH guides as of 27 December 2026.

- **Clashing custom formats:** TRaSH now lists custom formats that shouldn't be used together. Switching on the SDR
  group on the Profiles page imported both SDR and SDR (no WEBDL); now only the first is added. A new check warns when
  a profile scores both formats of such a pair.
- **Retired custom formats:** a new check lists custom formats TRaSH has taken out of the guide, such as Wrong
  Language (now Language: Not Original). Formats that leave the guide later are found by comparing each day's
  download with the one before.
- **The right quality sizes:** the size check compares with the set TRaSH made for the profiles you use most: anime
  sizes for anime profiles (Sonarr's profiles now name their set), and the SQP-1 or SQP UHD sizes for Radarr's SQP
  profiles. Before, it always used the sizes for ordinary series and films.
- **More SABnzbd checks from the TRaSH guide:** no blacklist of unwanted extensions that fails the job, and Abort jobs
  that cannot be completed or Post-process only verified jobs turned off.
- **Failed downloads:** Sonarr or Radarr with Redownload Failed off, and SABnzbd or NZBGet clients without Remove
  Completed and Remove Failed ticked.
- Fixed the link to TRaSH's Sonarr anime profiles page.
- The guide copy kept in the config folder is downloaded again once, to pick up TRaSH's list of clashing formats.

## 0.13.0

- **Custom format groups on the Profiles page:** after **Preview**, switch TRaSH's extra custom format groups for the
  profile on or off (HDR boosts, release groups, streaming services and so on). TRaSH's defaults start on, the preview
  updates as you switch, and **Import** adds the groups you chose. The drift check still compares against TRaSH's
  defaults, and scores from groups you added are kept when a profile is updated.

## 0.12.0

- **A score for each app:** the Dashboard shows each app's own score, worst first, and the health score is now their
  average, so connecting another app with nothing wrong no longer pulls it down. Scores saved before this version
  used the old sum, so the line may jump once.
- **What changed:** after each check run, the Dashboard lists what's new since the run before and what's fixed or
  gone. When an app couldn't be read, nothing is shown as fixed until it can.
- **Re-check** on each finding runs the checks again and says straight away whether it's gone.
- **Notifications:** send new problems (or problems and warnings) to Discord, ntfy or any JSON webhook, under
  Settings > General > Notifications, with **Send a test**. Only each finding's app and title are sent.
- Under the hood: the Unraid checks are split by area (`src/checks/unraid/`), the web UI's script is split by page,
  and CI now lints the Python code with Ruff.

## 0.11.0

- **SABnzbd and NZBGet:** connect them under Settings. Their folders get the same checks as the torrent clients
  (downloads saved inside the container, unfinished downloads on another mapping or share), plus Sonarr or Radarr
  sending downloads to a category the client doesn't have, SABnzbd's sorting renaming and moving finished downloads,
  and NZBGet's Unpack turned off.
- **Recyclarr, Configarr and Notifiarr:** when one runs on your server, the TRaSH guide findings point you to its
  settings and have no Fix it button, since a change made here would be undone at its next sync. The Profiles page
  says so too.
- **Analyse video files** turned off in Sonarr or Radarr, and **Unmonitor deleted** episodes or films turned on.

## 0.10.0

- **Your limits:** new sliders on the Sonarr and Radarr tabs in **Settings** for the highest resolution and the largest
  file you want, set separately for films and for series' episodes. They start at **No limit**, so nothing changes until
  you move them.
- With a limit set, each check run points out, under the new **Your limits** area on the Dashboard: quality profiles in
  use that allow qualities above your resolution (**Turn off above…** unticks them), quality sizes that let releases
  bigger than your limit through, worked out from how long your films and episodes run (**Keep to my limit** brings
  them down), and films or series you already have above either limit. Both buttons can be undone under
  **Recent fixes**.
- The TRaSH quality size check compares with your own size limit wherever it's lower than TRaSH's.

## 0.9.0

- **Your profiles against TRaSH:** each check run compares the Sonarr and Radarr profiles named after a TRaSH profile
  with the guide as it is today: custom formats that are missing, out of date or scored differently, and a different
  minimum score, upgrades setting or Upgrade Until. **Update to TRaSH** brings a profile up to date, keeping the scores
  of your own custom formats, and can be undone under **Recent fixes**.
- **Quality sizes:** when you use TRaSH profiles, sizes that differ from TRaSH's are listed, and **Use TRaSH sizes**
  sets them (undo under **Recent fixes**). Sizes left at unlimited aren't counted.
- **Naming:** Sonarr and Radarr naming that isn't one of TRaSH's formats, with the one to paste in for the media server
  you've connected.
- All three are under the new **TRaSH guide** area on the Dashboard. The guide's files now include TRaSH's quality
  sizes and naming, so they're downloaded again once after updating.

## 0.8.1

- **No longer runs as root:** Setuparr now runs as **PUID** and **PGID** (99 and 100, Unraid's `nobody:users`, unless
  you set them) with **UMASK**, like your other containers. On start it hands its config folder to that user, so files
  written by older versions as root are taken care of. The Unraid template has the three new variables under
  **Show more settings**.
- **Locked out by someone else behind a reverse proxy:** wrong passwords were counted per address, and behind a proxy
  everyone shares the proxy's. List your proxy under **My reverse proxies** (Settings > General) and each visitor is
  counted on their own. Forwarding headers from anywhere else are still ignored.
- **Logins survive restarts and updates.** Only a hash of each login is saved, in `sessions.json`. Deleting `auth.json`
  to reset a forgotten password signs everyone out too.
- **Fix it and Undo can't run twice:** a double click, or a second tab, used to be able to carry out a fix or an undo
  again. The Fix it button now goes as soon as the fix is made, and a Dismiss made while a fix or undo is running is
  no longer lost.
- **A failed upload from Unraid's terminal keeps its link,** so you can run the same command again instead of getting
  a new one.
- **Builds are repeatable:** the base image and Python packages are pinned to versions, with Dependabot proposing
  updates each week, and a published version's image is never replaced: merging without bumping the version only
  updates `latest`.

## 0.8.0

- **One-click TRaSH quality profiles:** the new **Profiles** page lists the TRaSH guide's profiles for Sonarr and
  Radarr. **Preview** shows the profile and every custom format and score it would add or update; **Import** adds
  them. Only the custom formats TRaSH turns on by default are added, nothing is deleted, scores you've given your own
  custom formats are kept, and each import can be undone under **Recent fixes**. The guide's files are downloaded from
  GitHub at most once a day.
- **Prowlarr:** Sonarr, Radarr or Lidarr missing from its apps, sync turned off or set to Add and Remove Only,
  localhost addresses, no indexers turned on, indexers paused after errors, and its own health, login and backups.
  Shown under **Prowlarr** on the Dashboard.
- **Plex, Jellyfin and Emby:** connect them under Settings (Emby is new). Hardware transcoding off when the container
  has a GPU, transcodes written inside the container, new files not noticed straight away, Plex's LAN Networks and
  database backups, and in Jellyfin and Emby failed scheduled tasks, accounts with no password and a pending restart.
  Only the settings these checks use are read. Shown under **Plex, Jellyfin & Emby** on the Dashboard.
- **Unpackerr:** not given an address for Sonarr, Radarr or Lidarr, no downloads folder mapped, or a different folder
  than Sonarr and Radarr at the same path. From its Unraid template, only which apps it has an address for is kept,
  never the addresses or API keys. **Get the command again** (or send the templates again) to get these checks.

## 0.7.0

- **Cleanup:** appdata folders no installed container uses, templates Unraid keeps for containers you've removed, and
  more than 1 GB of Docker images and volumes nothing uses. Setuparr never deletes anything: each finding lists what's
  left over and how to move it out safely.
- **Templates of removed containers are left out of the checks by themselves** when you use the terminal command, so
  you no longer need to untick them.
- **Check every night, with Unraid notifications:** the Unraid page has a script for the User Scripts plugin. It sends
  the files to Setuparr on your own network every night, runs the checks, and shows any new problem or warning as an
  Unraid notification. Nothing goes to the internet. It uses a key that keeps working, unlike the one-time command;
  **Make a new key** stops an old copy of the script working.
- **Download clients:** qBittorrent seeding limits that remove torrents before Sonarr or Radarr import them (and count
  as hit-and-run on private trackers), unfinished downloads on a different share from finished ones, and downloads
  stuck in Sonarr or Radarr's queue as RAR archives with no Unpackerr to extract them.
- **Health score:** the Dashboard shows a score out of 100 (minus 10 for each problem, 4 for each warning and 1 for
  each tip; dismissed ones don't count), how it's changed over the last week, and a line of past scores. Each check
  run is saved in `scores.json`, up to the last 365.
- **Lidarr:** connect it under Settings. It gets the same library, download client, tag, health, security, profile and
  backup checks as Sonarr and Radarr, except the TRaSH custom format ones. Readarr isn't included because it has been
  retired by its developers.
- **Seerr:** requests sent with a quality profile or root folder that Sonarr or Radarr no longer has, no default
  server for TV, films or 4K, servers it can't reach, and films added with Minimum Availability set to Announced.
  Shown under **Seerr** on the Dashboard.
- **From the idea list:** Unraid on DHCP, Telnet on, disks that never spin down or run hot, the array not starting by
  itself, no UPS, Plex, Jellyfin or Emby transcoding to RAM with no memory limit, Sonarr and Radarr with no recycle
  bin or unused quality profiles, and Radarr films grabbed as soon as they're announced. The terminal command now
  also sends `disk.cfg` and the UPS settings (only the settings above and the disks' temperature are kept).
- The terminal command now also sends the names of your installed containers and of the folders in appdata, and how
  much space Docker's unused images and volumes take. **Get the command again** to get the cleanup checks.

## 0.6.0

- **More of Unraid's own settings are checked:**
  - **Ports:** two containers on the same host port, or a container on the port Unraid's web UI uses.
  - **Start order:** a container that goes through another's network (like qBittorrent through Gluetun) starting
    before it, or without it, and media containers that don't start by themselves.
  - **Disks:** disabled, emulated, missing or unmountable disks, read and write errors, no parity drive, parity checks
    not scheduled, and a pool or the flash drive over 90% full.
  - **Docker:** log rotation turned off.
  - **Alerts** only shown in the web UI, **NTP** turned off, and containers on a different **time zone** from Unraid.
  - **appdata shared over SMB** so anyone on your network can read it.
  - **The mover:** running every hour, downloads or media shares with no minimum free space, or never leaving the cache.
  - **Appdata Backup:** no schedule or destination, backups on the same pool as appdata, the flash drive not backed up,
    and media containers skipped.
  - **Plugins** made for a different Unraid version, and containers given a GPU the server doesn't have.
- The terminal command on the Unraid page now also sends `ident.cfg`, `dynamix.cfg`, Appdata Backup's settings,
  `disks.ini` and Docker's start order. Only what the checks use is kept: never disk serial numbers, IP addresses,
  email settings or time zones. Host ports are now kept too. **Get the command again** and run it to get the new checks.
- Choosing files by hand now accepts `.plg` files, which were left out before.
- **Sonarr and Radarr:** their own health warnings, no login or no password on your network, Set Permissions turned
  on, quality profiles (no custom formats, all scores 0, a minimum score nothing can reach, no upgrades) and backups
  that are off or saved where they're lost on update. Shown under **Sonarr & Radarr** on the Dashboard.
- **Bazarr:** connect it under Settings. Setuparr checks its health list, its link to Sonarr and Radarr, default
  languages profiles, subtitle providers, path mappings against your Unraid templates, and backups.
- **Guides page** explaining Unraid's Extra Parameters, and checks for `--restart` in Extra Parameters and containers
  running as Privileged. Only the flags' names are kept, never their values.
- A finding's link now says where it goes (Unraid docs, Servarr wiki, Bazarr wiki...) instead of always "TRaSH guide".

## 0.5.0

- **More Unraid checks, from Unraid's own docs and Fix Common Problems as well as TRaSH:**
  - Hard link support (Tunable (support Hard Links)) turned off in Global Share Settings.
  - appdata going through Unraid's slower FUSE layer when it could be an exclusive share.
  - Docker's image or folder on the array, or Docker's folder going through the FUSE layer.
  - macvlan with bridging on, which crashes Unraid 6.12.10 and earlier.
- **Plugins:** plugins and containers that Community Applications has deprecated or blacklisted (its moderation list
  is downloaded once a day), and Fix Common Problems or Appdata Backup not installed.
- **Hardware:** Nvidia, Intel and AMD GPUs, Realtek network cards and Coral accelerators without their driver plugin,
  and Plex, Jellyfin or Emby not given the GPU for transcoding.
- The terminal command on the Unraid page now also sends `docker.cfg`, `share.cfg`, `network.cfg` and the plugin
  files, the Unraid version, and `lspci -n`'s PCI IDs. Only the settings these checks use are kept, never IP addresses.
  **Get the command again** and run it to get the new checks.

## 0.4.2

- **qBittorrent 5.2 works.** qBittorrent 5.2 answers a correct sign-in with no text, where older versions said "Ok.",
  so Setuparr said it had turned down the username or password even when they were right. Both answers are now
  understood, as is 5.2's way of saying a password is wrong.

## 0.4.1

- Download client passwords are saved as `qbittorrent_password`, `transmission_password` and `deluge_password` in
  `settings.json`, not under an API key name. Passwords saved by 0.4.0 are moved over when Setuparr starts.
- Findings that come from your Unraid settings now say when those settings were sent, with a link to send them again.
  They don't change after you change a container until you do.
- Apps Setuparr can't read from are written to the log too, not only shown on the Dashboard.

## 0.4.0

- **Download clients:** connect qBittorrent, Transmission and Deluge under Settings. Setuparr only reads their settings,
  and checks where they save downloads, unfinished downloads on another folder mapping, qBittorrent's torrent
  management mode, pre-allocation on a cached share and networks let in without a password.
- **Sonarr and Radarr download client checks:** Completed Download Handling off, clients at `localhost`, clients with no
  category, Sonarr and Radarr sharing a category, and Deluge's Label plugin.
- **Library checks** in Sonarr and Radarr: root folders they can't reach, hardlinks off, Propers and Repacks against the
  TRaSH Repack/Proper custom format, and renaming off. Radarr now gets its root folders, profiles and naming read too.
- **Unraid:** a downloads or media share the mover moves onto the cache.

## 0.3.0

- **Nothing is written to disk any more.** The terminal command on the Unraid page now sends the Unraid files straight
  to Setuparr with a one-time link (it works once, for 15 minutes), instead of leaving a file in appdata.
- A leftover `unraid-config.tar.gz` from 0.2.0 can be read and deleted, or just deleted, from the Unraid page.
- Even less is kept from the Unraid files: ports, networks and time zones are now dropped too, as no check needs them.
  The Unraid page and README say exactly what's kept.

## 0.2.1

- Jellyfin 10.11 no longer turns down the API key: the key is now sent the way newer Jellyfin expects.

## 0.2.0

- **Unraid page:** import your Docker templates, share settings and compose files from Unraid's terminal or by choosing
  them. Only folder mappings, images, networks, ports and PUID/PGID/UMASK/TZ are kept; passwords and keys never are.
- **Unraid checks:** hardlinks and instant moves, downloads a library app can't reach, paths that need a Remote Path
  Mapping, `/mnt/user` mixed with disk or pool paths, PUID/PGID/UMASK, and appdata, system and data shares.
- **Tag checks** in Sonarr, Radarr, Prowlarr and Seerr.
- **Anime checks** in Sonarr and Seerr.
- **Fix it** for unused tags and anime series type, with **Undo** under Recent fixes.
- Findings can be dismissed, and the checks run once a day (Settings > General).
- Addresses must start with `http://` or `https://`.

## 0.1.0

- First release: web UI with login, Dashboard, Logs, Settings and Contact pages.
- Connections to each app, with **Test connection**.
- Health check in the web UI, at `/health`, and as a Docker health check.
- The Dashboard lists the checks coming in the next releases.
