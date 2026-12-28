<p align="center"><img src="src/web/logo.png" alt="Setuparr" width="280"></p>

# Setuparr

Checks your Unraid media setup against the TRaSH guides and Unraid's own advice, then fixes what doesn't match with one button, or shows you how to fix it yourself.

It only reads from your apps. Nothing is changed until you press **Fix it**, and every fix can be undone from the
Dashboard.

## What it checks

Press **Run checks** on the Dashboard (they also run by themselves once a day). Each finding says what's wrong, why it
matters and how to fix it, with a link to the TRaSH guide. Some have a **Fix it** button. You can dismiss anything you've
decided to leave as it is.

### Your Unraid setup

From the Docker templates and share settings you give it on the **Unraid** page (see below):

- **Hardlinks and instant moves:** whether Sonarr and Radarr see downloads and your library through one mapping, as the
  TRaSH guide sets out, or copy every download.
- **Downloads they can't reach:** library apps whose mappings don't include any download client's folder.
- **Paths that don't match:** a download client saving to `/downloads` while Sonarr sees the same folder as
  `/data/torrents`, which needs a Remote Path Mapping.
- **`/mnt/user` mixed with a disk or pool path** for the same share, a known way to lose data.
- **PUID, PGID and UMASK** that differ between containers.
- **appdata or system shares** that can end up on the array, and downloads and media spread over several shares.
- **The mover filling your cache:** a downloads or media share set to move from the array to the cache.
- **Hard link support turned off** in Global Share Settings (Tunable (support Hard Links)), the TRaSH guide's first step.
- **appdata through the FUSE layer:** appdata reached through `/mnt/user` when it could be an exclusive share, which
  Unraid 6.12 added so containers skip the slower FUSE layer.
- **Where Docker lives:** `docker.img` or Docker's folder on the array, or Docker's folder going through the FUSE layer,
  against Unraid's own advice on Settings > Docker.
- **macvlan with bridging on** when containers have their own IP address, which Unraid's 6.12.4 release notes say
  crashes the server on 6.12.10 and earlier.
- **Ports:** two containers mapped to the same host port, or a container on the port Unraid's own web UI uses.
- **Start order:** a container that goes through another container's network (qBittorrent through Gluetun) but starts
  before it, or starts when the other doesn't, and media containers that don't start by themselves.
- **Docker's log rotation** turned off, so logs can fill docker.img.
- **Extra Parameters:** Docker's `--restart` used instead of Unraid's Autostart, and containers running as Privileged.
- **Disks:** a disk that's disabled, emulated, missing or unmountable, read or write errors, no parity drive, no
  scheduled parity check, and a pool or the flash drive over 90% full.
- **Alerts** only shown in the web UI, so a failed disk goes unnoticed.
- **Time:** NTP turned off, and containers on a different time zone from Unraid.
- **appdata shared over SMB** as Public or Secure, so anyone on your network can read your API keys.
- **The mover:** running every hour, a downloads or media share with no minimum free space, or one that never leaves
  the cache.
- **Appdata Backup:** no schedule, no destination, backups on the same pool as appdata, the flash drive not backed up,
  and media containers skipped.

### Plugins and hardware

From the plugins and PCI IDs the terminal command sends:

- Plugins and containers that Community Applications' moderators have **deprecated or blacklisted**, the same list Fix
  Common Problems uses. Setuparr downloads it from GitHub once a day.
- **Fix Common Problems** or **Appdata Backup** not installed, and plugins made for a different Unraid version.
- An **Nvidia, Intel or AMD GPU** without its driver plugin (Nvidia Driver, Intel GPU TOP, Radeon TOP), **Plex,
  Jellyfin or Emby not given the GPU**, so every transcode runs on the CPU, and containers given a GPU the server
  doesn't have.
- A **Realtek RTL8125, RTL8126 or RTL8168** network card on Unraid's built-in driver, and a **Coral** accelerator with
  no driver.
- **Server settings:** Unraid on DHCP, Telnet turned on, disks that never spin down or are running hot, the array
  not starting by itself, no UPS set up, and Plex, Jellyfin or Emby transcoding to RAM with no memory limit.
- **Cleanup:** appdata folders no installed container uses, templates for containers you've removed, and more than
  1 GB of Docker images and volumes nothing uses. Setuparr never deletes anything itself.

### Download clients (Sonarr, Radarr, Lidarr, qBittorrent, Transmission, Deluge, SABnzbd, NZBGet)

From Sonarr and Radarr's download client settings:

- Completed Download Handling turned off, so nothing gets imported, and Redownload Failed turned off, so a failed
  download isn't replaced by another release.
- SABnzbd or NZBGet clients without Remove Completed and Remove Failed ticked, as the TRaSH guide sets them.
- Download clients reached at `localhost`, which inside a container is the container itself.
- Download clients with no category, and Sonarr and Radarr sharing one category in the same client.
- Deluge used with a category while its Label plugin is off.
- Unpackerr not given an address for Sonarr, Radarr or Lidarr, not mapped to your downloads, or seeing a different
  folder than they do at the same path (from its Unraid template).
- Downloads stuck in the queue because they're RAR archives, with no Unpackerr to extract them (or Unpackerr not
  connected).

When you connect qBittorrent, Transmission, Deluge, SABnzbd or NZBGet under **Settings** (Setuparr only reads their
settings):

- Downloads saved to a folder that isn't in the client's folder mappings, so they stay inside the container (needs
  your Unraid settings).
- Unfinished downloads kept in a different folder mapping or share, so every finished download is copied.
- qBittorrent: categories that don't choose the folder (Manual torrent management), pre-allocation on a cached share,
  networks let in without a password, and seeding limits that remove torrents before they're imported or seeded.
- SABnzbd and NZBGet: Sonarr or Radarr sending downloads to a category the client doesn't have (so they land in its
  default folder), SABnzbd's sorting renaming and moving finished downloads, and NZBGet's Unpack turned off.
- SABnzbd: no blacklist of unwanted extensions (programs and scripts in fake releases) that fails the job, and Abort
  jobs that cannot be completed or Post-process only verified jobs turned off.

### Library (Sonarr, Radarr, Lidarr)

- Root folders Sonarr or Radarr can't reach.
- Use Hardlinks instead of Copy turned off.
- Propers and Repacks not set to Do Not Prefer when you use the TRaSH Repack/Proper custom format.
- Rename Episodes or Rename Movies turned off.

### Health, security, profiles and backups (Sonarr, Radarr, Lidarr)

Lidarr gets every check here except the custom format ones, which follow the TRaSH guides and they don't cover Lidarr.

- Anything on Sonarr or Radarr's own **System > Status** health list, like failing indexers or an unreachable
  download client.
- **No login**, or no password asked on your network, which a reverse proxy on the same server opens to everyone.
- **Set Permissions** turned on, which fights Unraid's PUID, PGID and UMASK.
- **No recycle bin**, quality profiles nothing uses, and Radarr films set to be grabbed as soon as they're announced.
- **Analyse video files** turned off, so quality, HDR and codecs are guessed from the release name, and **Unmonitor
  deleted** episodes or films turned on, so anything lost to a failed disk or a mistake is never fetched again.
- **Quality profiles:** no custom formats at all, a profile where every custom format scores 0, a Minimum Custom
  Format Score no release can reach, Upgrade Until set to the lowest quality, and upgrades turned off when custom
  formats would pick better releases.
- **Backups** turned off, or saved to a folder that isn't mapped, so they're lost when the container is updated.

### Bazarr

Connect Bazarr under **Settings** (its API key is in Settings > General > Security):

- Anything on Bazarr's own health list, such as no languages profile or a root folder it can't reach.
- Not connected to Sonarr or Radarr (or not to one you use), or looking for them at `localhost`.
- No default languages profile, so new series or films get no subtitles.
- No subtitle providers, or every provider paused.
- Bazarr seeing Sonarr or Radarr's folders at a different path with no path mapping, or not at all (needs your Unraid
  settings).
- Backups set to Manually.

### Seerr

- Requests sent with a quality profile or root folder Sonarr or Radarr no longer has, so they're turned down.
- No default server for TV, films or 4K, servers Seerr can't reach, and films added to be grabbed as soon as they're
  announced.

### Prowlarr

- Sonarr, Radarr or Lidarr missing from Prowlarr's apps, so they don't get its indexers.
- Sync turned off, or set to Add and Remove Only so changes never reach the app.
- Prowlarr or the app's address set to localhost, which inside a container is the container itself.
- No indexers turned on, and indexers Prowlarr has paused after errors.
- Prowlarr's own health messages, no login, and backups turned off.

### Plex, Jellyfin and Emby

- Hardware transcoding off when the container is given a GPU.
- A transcode folder that isn't mapped, so transcodes fill Docker's own storage.
- New downloads not noticed straight away (Plex's automatic scan or Jellyfin and Emby's real time monitoring off).
- Plex on Docker's bridge network with no LAN Networks set, so home devices can count as remote, and Plex not backing
  up its database.
- Jellyfin and Emby: failed scheduled tasks, accounts (above all administrators) with no password, and a restart
  waiting.

### Tags (Sonarr, Radarr, Lidarr, Prowlarr, Seerr)

- Tags nothing uses (**Fix it** deletes them).
- Indexers, download clients and profiles limited to a tag no series or film has, so they're never used.
- Every indexer or download client tagged, leaving untagged series or films with none.
- Tags that look like the same thing, such as `4k` and `4-k`.
- Prowlarr: FlareSolverr with no tag or no indexer sharing its tag, and apps that get no indexers because of their tags.
- Seerr: tags it adds to requests that were deleted in Sonarr or Radarr.

### Anime (Sonarr, Seerr)

- Series TVDB calls anime that aren't set to the Anime series type (**Fix it** sets them), Japanese animation that may be
  anime, and normal shows set to Anime.
- Anime outside your anime root folder or quality profile, and other shows inside them.
- An anime episode format without the absolute episode number.
- Indexers with no anime categories.
- Seerr with no anime root folder or profile, so requested anime lands in your TV setup.

### One-click TRaSH quality profiles

The **Profiles** page lists the TRaSH guide's quality profiles for Sonarr and Radarr, in the guide's own groups
(Standard, Anime, French, German, SQP). **Preview** shows exactly what would change: the profile to add (or the one with
the same name to update), and each custom format with its score, marked as added, updated to TRaSH's version or
already matching. Under **Custom format groups**, switch TRaSH's extra groups for that profile on or off, such as HDR
boosts, release groups or other countries' streaming services; the ones TRaSH turns on by default start on, and the
preview updates as you switch. Where TRaSH says two custom formats shouldn't be used together (such as SDR and SDR
(no WEBDL)), only the first is added. **Import** then adds the custom formats and the profile. Nothing is deleted, scores you've given your own custom formats are kept, and each import can be undone under
**Recent fixes** on the Dashboard. The guide's files are downloaded from GitHub at most once a day and kept in the
config folder (`trash-sonarr.json`, `trash-radarr.json`); nothing about your setup is sent.

### Your Sonarr and Radarr against the TRaSH guide

Each check run compares Sonarr and Radarr with the guide as it is today, so a setup made once doesn't quietly go out of
date. Shown under **TRaSH guide** on the Dashboard.

- **Profiles that have drifted:** a profile named after a TRaSH profile whose custom formats are missing, out of date
  or scored differently, or whose minimum score, upgrades or Upgrade Until differ. **Update to TRaSH** brings it up to
  date the same way an import does, and can be undone. Profiles with your own names are never compared.
- **Quality sizes** that differ from TRaSH's, when you use TRaSH profiles. They're compared with the sizes TRaSH made
  for the profiles most of your series or films use: anime sizes for anime profiles, and SQP-1's or the SQP UHD sizes
  for Radarr's SQP profiles. **Use TRaSH sizes** sets them, and can be undone. Sizes left at unlimited aren't counted.
- **Custom formats that clash:** a profile (any profile) scoring two custom formats TRaSH says to use only one of.
- **Retired custom formats:** custom formats TRaSH has taken out of the guide, such as Wrong Language (now Language:
  Not Original), with the replacement where there is one.
- **Naming** that isn't one of TRaSH's formats, with the right one to paste in for the media server you've connected
  (Plex, Jellyfin or Emby). Anime naming has its own check.

This downloads the guide's files on the first check run of the day, if the Profiles page hasn't already.

If **Recyclarr**, **Configarr** or **Notifiarr** runs on your server (from your Unraid settings), these findings point
you to its settings instead and have no Fix it button: a change made in Setuparr would be undone at its next sync. The
Profiles page says so too.

### Your limits (Sonarr, Radarr)

Two sliders on the Sonarr and Radarr tabs in **Settings** set the highest resolution and the largest file you want, for
films and for series' episodes separately. Both start at **No limit**, which turns these checks off. Shown under
**Your limits** on the Dashboard.

- **Profiles that go higher:** the quality profiles your films or series use that allow qualities above your highest
  resolution. **Turn off above 1080p** (or whichever you chose) unticks them, moving Upgrade Until down to the best
  quality left, and can be undone.
- **Quality sizes that go bigger:** Sonarr and Radarr limit sizes in MB per minute, so Setuparr works out the size that
  keeps nine in ten of your films, or your series' episodes, under your limit from how long they run. **Keep to my
  limit** brings bigger or unlimited sizes down to it, and can be undone. The TRaSH quality size check then compares
  with your limit wherever it's below TRaSH's, so the two don't undo each other.
- **What you already have** above your highest resolution or over your largest size (for series, on average per
  episode), to keep or replace as you like.

### Guides

The **Guides** page explains the Extra Parameters you can give a container in Unraid's Advanced View: GPUs, memory and
CPU limits, networking (like sending a container through a VPN container), logs and health checks, and permissions,
with what each does, when to use it and an example.

### Coming next

- Your own genre rules (Kids, Documentaries, Stand-up…) and what doesn't follow them.
- More **Fix it** buttons, including for download client settings, and anime checks for Radarr.

### Health score

Each app Setuparr checks gets a score out of 100: 10 off for each problem, 4 for each warning and 1 for each tip, not
counting ones you've dismissed. The Dashboard shows each app's score, worst first, and the health score is their
average, so connecting another app with nothing wrong doesn't pull it down. It's saved after every check, so you can
see whether your setup is getting better or worse over the last week.

### What changed, Re-check and notifications

- After each check run, the Dashboard says what's new since the run before and what's fixed or gone. Nothing is shown
  as fixed when an app couldn't be read that time.
- **Re-check** on a finding runs the checks again and tells you straight away whether it's gone.
- **Notifications** (Settings > General): send new problems, or new problems and warnings, to a Discord webhook, an
  ntfy topic or any webhook that takes JSON. Only each finding's app and title are sent, never the details.
  **Send a test** tries it before you save. The nightly script on the Unraid page still sends Unraid notifications
  too.

## Giving Setuparr your Unraid settings

Setuparr never looks around your server and doesn't need the Docker socket. It reads only the Unraid settings files
you send it: the Docker templates, the share settings and Compose Manager's compose files.

It also reads Unraid's `docker.cfg`, `share.cfg`, `network.cfg`, `ident.cfg`, `disk.cfg`, `plugins/dynamix/dynamix.cfg` and the UPS settings, the
installed plugins' `.plg` files and Appdata Backup's settings. The terminal command adds your Unraid version, the PCI
IDs from `lspci -n` (numbers like `0300:8086:4680`, which say what kind of GPU and network card you have), the state of
your disks (`/var/local/emhttp/disks.ini`), the order containers start in (`/var/lib/docker/unraid-autostart`), the
names of your installed containers (`docker ps -a`) and of the folders in `/mnt/user/appdata`, and how much space
Docker's unused images and volumes take (`docker system df`).

**Passwords, API keys and personal details are removed.** The files are read in memory, and only what the checks need
is kept: each container's name, image, folder mappings and host ports, its PUID, PGID and UMASK, whether it's given a
GPU or its own IP address, which container's network it uses, and whether its time zone matches Unraid's; for
Unpackerr, which apps it's given an address for (only the names, never the addresses or API keys); the few
Unraid settings the checks look at; each disk's slot (like disk1), state, size, free space, error count and temperature; each
plugin's file name, the address it was installed from and the Unraid versions it's made for; Appdata Backup's
schedule, destination and skipped containers; the names of your installed containers and appdata folders; and the size
of Docker's unused images and volumes. Everything else (passwords, API keys, VPN details, email settings, IP
addresses, disk serial numbers, the server's name, other settings, network names and time zones) is dropped as the
files are read and never saved. Folder and container names are kept because the checks need them, so if one is named after a person, that name
is kept too.

**From Unraid's terminal (easiest).** On Setuparr's **Unraid** page, press **Get the command** and copy it. In Unraid,
click the `>_` icon at the top right, paste it and press Enter. It packs the files and sends them straight to
Setuparr, so nothing is written to disk on the way. The command works once, for 15 minutes, and the page updates by
itself when the files arrive.

**Or choose the files.** Export the flash share over SMB (read-only is fine), open `\\tower\flash\config`, and
choose the `plugins\dockerMan\templates-user` and `shares` folders, or a zip of them. Add `docker.cfg`, `share.cfg`,
`network.cfg`, `ident.cfg`, `plugins\dynamix\dynamix.cfg`, the `plugins\appdata.backup` folder and the `.plg` files in
`plugins` for the Docker, share, time, alert, backup and plugin checks. Only those files are sent, from your browser to
Setuparr. The disk, start order, GPU, network card and Unraid version checks need the terminal command.

Unraid keeps templates for containers you've removed. The terminal command leaves those out by itself; if you choose the
files instead, untick them on the Unraid page or they're checked too. Send the files again whenever you change a
container.

**Check every night, with Unraid notifications.** On the **Unraid** page, press **Show the script** and add it with the
User Scripts plugin (Settings > User Scripts > Add New Script), scheduled daily. Every night it sends the same files to
Setuparr on your own network, waits for the checks, and calls Unraid's own `notify` script when there's a new problem or
warning, so it appears like Unraid's other notifications (and by email or Discord if you've set those up in Unraid).
It only talks to Setuparr; nothing goes to the internet. The script holds a key that keeps working; **Make a new key**
on the same page stops an old copy working.

If you used Setuparr 0.2.0's instructions, an `unraid-config.tar.gz` may still be in Setuparr's config folder. The
Unraid page offers to read it and delete it, or just delete it.

## Install on Unraid

1. Add the template from [`unraid/setuparr.xml`](unraid/setuparr.xml), or search Community Apps for Setuparr.
2. Keep the **Config** folder at `/mnt/user/appdata/setuparr`.
3. Start it, open the web UI (port 9893), and create your login with the setup code from the container's log.
4. Add your apps and download clients under **Settings** (addresses start with `http://`) and press **Test connection**
   on each.
5. Give it your Unraid settings on the **Unraid** page, then press **Run checks** on the Dashboard.

## Install with Docker

```bash
docker run -d --name setuparr \
  -p 9893:9893 \
  -e PUID=99 -e PGID=100 -e UMASK=022 \
  -v /path/to/appdata/setuparr:/config \
  ghcr.io/p1zzm1ssile/setuparr:latest
```

Or with Docker Compose:

```yaml
services:
  setuparr:
    image: ghcr.io/p1zzm1ssile/setuparr:latest
    container_name: setuparr
    ports:
      - 9893:9893
    environment:
      - PUID=99
      - PGID=100
      - UMASK=022
    volumes:
      - ./setuparr:/config
    restart: unless-stopped
```

Setuparr runs as **PUID** and **PGID** (Unraid's `nobody:users`, 99 and 100, unless you set them) with **UMASK**, never
as root. On start it gives its config folder to that user if anything in it belongs to someone else, so updating from
0.8.0 or earlier, which ran as root, needs nothing from you.

Every setting is in the web UI. To pre-fill them on first start, see `.env.tmpl` for the environment variables.

## First run

1. Open `http://your-server:9893`.
2. Enter the **setup code** from Setuparr's log. It's printed when Setuparr starts (in Unraid, click the Setuparr icon and
   choose **Logs**; with Docker, run `docker logs setuparr`). This stops anyone else on your network, or anyone reaching
   it through a misconfigured proxy, from creating the account before you.
3. Create your login. The password needs at least 8 characters, with an uppercase letter, a lowercase letter, a number
   and a special character.

## Login and security

> ⚠️ **Keep Setuparr on your home network.** It can change the settings of Sonarr, Radarr, Prowlarr and Seerr and holds their API keys and your download clients' passwords. We don't recommend putting it behind a reverse proxy
> (Nginx Proxy Manager, SWAG, Traefik, Cloudflare Tunnel and the like) for access from outside your network. To reach
> it remotely, use a VPN such as WireGuard or Tailscale.

- The password is stored as a scrypt hash in `/config/auth.json`, never in plain text.
- After 5 wrong passwords, that address is locked out for 5 minutes. Behind a reverse proxy every visitor seems to come
  from the proxy's address, so one person could lock everyone out: if you use one anyway, list it under **My reverse
  proxies** (Settings > General) and wrong passwords are counted for each visitor's own address instead.
- Logins last 7 days and survive restarts and updates. Only a hash of each login is saved, in `/config/sessions.json`,
  and changing your password signs everyone out.
- **Skip login on my local network** (Settings > General) lets devices on the networks you list in without a password.
  It never applies to requests that arrive through a reverse proxy.
- Changing an app's address needs its API key entered again, so a saved key can't be sent somewhere new.
- Saved API keys and passwords are never sent back to the browser, and `settings.json`, `auth.json` and `sessions.json` are only readable by the
  account Setuparr runs as.
- **Forgotten your password?** Delete `auth.json` from the config folder and restart Setuparr. It will ask you to create
  a login again, with a new setup code in the log. Your settings are kept.

## Health check

- **HTTP:** `GET /health` returns the status as JSON, with HTTP 200 when healthy and 503 when not.
- **Command line:** `docker exec setuparr /entrypoint.sh python3 healthcheck.py` exits with 0 when healthy, 1 when not.
- **Docker:** the image includes a `HEALTHCHECK`, so `docker ps` shows `healthy` or `unhealthy`.

## Free forever

Every feature in Setuparr is free and always will be. There are no paid tiers, no Pro account, no subscriptions and no telemetry, and new features will be free too. Services Setuparr works with, like Sonarr, Radarr, Prowlarr, Seerr, Jellyfin, Emby and Plex, have their own terms.

## About the developer

I'm an ISO 27001 Lead Auditor with combined-type ADHD, dyslexia and dyscalculia. I can read code and follow its logic and security well, but writing it out myself isn't possible. So I design what Setuparr does and how it works, and use AI as an assistive tool to write the code from that design. I review and test every change before it's released.

## Contact

Bugs and ideas: [open an issue](https://github.com/p1zzm1ssile/Setuparr/issues/new?title=%5BSetuparr%5D%20). For anything
private, email [p1zzm1ssilerepo@gmail.com](mailto:p1zzm1ssilerepo@gmail.com?subject=Setuparr). Both are also on the Contact page in the web UI.

## Licence

MIT. See [LICENSE](LICENSE).
