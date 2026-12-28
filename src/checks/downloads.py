"""Download clients: how Sonarr and Radarr are set up to use them, and the clients' own settings.

Sonarr and Radarr's download client list needs nothing extra. The clients'
own settings (qBittorrent, Transmission, Deluge, SABnzbd, NZBGet) need their connection in
Settings, and the Unraid settings let Setuparr check their folders too.
"""

from checks import PROBLEM, TIP, WARNING, finding, plural, unraid

AREA = "downloads"
TRASH_QBITTORRENT = "https://trash-guides.info/Downloaders/qBittorrent/Basic-Setup/"
TRASH_PATHS = "https://trash-guides.info/File-and-Folder-Structure/How-to-set-up/Unraid/"
TRASH_DOWNLOADERS = "https://trash-guides.info/Downloaders/"
TRASH_DELUGE_LABELS = "https://trash-guides.info/Downloaders/Deluge/Using-Labels/"
TRASH_SABNZBD = "https://trash-guides.info/Downloaders/SABnzbd/Basic-Setup/"
TRASH_NZBGET = "https://trash-guides.info/Downloaders/NZBGet/Basic-Setup/"
USENET = {"sabnzbd": ("SABnzbd", TRASH_SABNZBD), "nzbget": ("NZBGet", TRASH_NZBGET)}
CATEGORY_FIELD = {"sonarr": "tvCategory", "radarr": "movieCategory", "lidarr": "musicCategory"}
CATEGORY_EXAMPLE = {"sonarr": "tv-sonarr", "radarr": "radarr", "lidarr": "lidarr"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
CACHE_FIRST = ("yes", "only", "prefer")  # Unraid share settings that put new files on a cache pool
TRASH_UNPACKERR = "https://unpackerr.zip/docs/install/docker"
REMOVE_ACTIONS = {1: "removes the torrent", 3: "removes the torrent and its files"}
# Torrents removed before this share ratio or seeding time may not have been imported yet, and private trackers
# count them as hit-and-run
LOW_RATIO, LOW_MINUTES = 1, 24 * 60


def field(client, name):
    return next((f.get("value") for f in client.get("fields") or [] if f.get("name") == name), None)


def check_arr(service, label, d, clients=None):
    """Sonarr or Radarr's download clients. d holds clients and handling (config/downloadclient)."""
    findings = []
    clients = clients or {}
    active = [c for c in d["clients"] if c.get("enable")]

    if (d.get("handling") or {}).get("enableCompletedDownloadHandling") is False:
        findings.append(finding(
            "handling", AREA, PROBLEM, label,
            f"Completed Download Handling is off in {label}",
            f"{label} doesn't import anything your download clients finish, so downloads pile up and never reach "
            "your library.",
            steps=[f"In {label}, go to Settings > Download Clients and turn on Completed Download Handling."],
            link=TRASH_DOWNLOADERS))
    elif (d.get("handling") or {}).get("autoRedownloadFailed") is False:
        findings.append(finding(
            "redownload-failed", AREA, WARNING, label,
            f"{label} doesn't look for another release when a download fails",
            f"Redownload Failed is off, so when a download fails (missing articles, a broken archive, a fake), {label} "
            "marks it failed and stops there. The episode or film stays missing until you search by hand.",
            steps=[f"In {label}, go to Settings > Download Clients (Show Advanced) and, under Failed Download Handling, "
                   "turn on Redownload Failed."],
            link=TRASH_SABNZBD))

    # TRaSH ticks both Remove boxes on each usenet client, so Sonarr and Radarr clear their own jobs from the history
    # and see failures straight away
    usenet = [c for c in active if str(c.get("implementation", "")).lower() in USENET
              and (c.get("removeCompletedDownloads") is False or c.get("removeFailedDownloads") is False)]
    if usenet:
        findings.append(finding(
            "usenet-remove", AREA, TIP, label,
            f"{label} leaves finished usenet jobs in the download client's history",
            f"Remove Completed and Remove Failed are off on these clients, so the history keeps growing. {label} only "
            "looks at the newest jobs in it, so with a long history it can miss downloads that finished, and failed "
            "ones aren't cleared so another release can be tried.",
            steps=[f"In {label}, go to Settings > Download Clients, open each client below and, under Completed Download "
                   "Handling at the bottom, tick Remove Completed and Remove Failed."],
            items=[c["name"] for c in usenet], link=TRASH_SABNZBD))

    local = [c for c in active if str(field(c, "host") or "").strip().lower() in LOCAL_HOSTS]
    if local:
        findings.append(finding(
            "localhost", AREA, WARNING, label,
            f"{label} reaches {plural(len(local), 'download client')} at localhost",
            f"Inside a container, localhost is the container itself, not your server. Unless {label} shares its "
            "network with the client (for example both go through the same VPN container), it can't reach it.",
            steps=[f"In {label}, go to Settings > Download Clients and use your server's IP, or the client's container "
                   "name on a custom Docker network, as the host."],
            items=[f"{c['name']}: {field(c, 'host')}" for c in local], link=TRASH_DOWNLOADERS))

    key = CATEGORY_FIELD[service]
    uncategorised = [c for c in active if any(f.get("name") == key for f in c.get("fields") or [])
                     and not str(field(c, key) or "").strip()]
    if uncategorised:
        findings.append(finding(
            "no-category", AREA, WARNING, label,
            f"{plural(len(uncategorised), 'download client')} in {label} {'has' if len(uncategorised) == 1 else 'have'} "
            "no category",
            f"Without a category, {label}'s downloads are mixed in with everything else in the client. {label} then "
            "can't tell its own downloads apart, and they can't go to their own folder.",
            steps=[f"In {label}, open each download client below and set a category, e.g. "
                   f"{CATEGORY_EXAMPLE[service]}."],
            items=[c["name"] for c in uncategorised], link=TRASH_DOWNLOADERS))

    # SABnzbd and NZBGet don't make a category Sonarr or Radarr asks for: downloads go to their default folder
    for client_key, (name, link) in USENET.items():
        known = {c.lower() for c in ((clients.get(client_key) or {}).get("settings") or {}).get("categories") or {}}
        if client_key not in clients:
            continue
        unknown = [f"{c['name']}: {field(c, CATEGORY_FIELD[service])}" for c in active
                   if str(c.get("implementation", "")).lower() == client_key
                   and str(field(c, CATEGORY_FIELD[service]) or "").strip()
                   and str(field(c, CATEGORY_FIELD[service])).strip().lower() not in known]
        if unknown:
            findings.append(finding(
                f"usenet-category|{client_key}", AREA, WARNING, label,
                f"{label} sends downloads to a category {name} doesn't have",
                f"{name} doesn't create categories it's sent, so these downloads go to its default folder and get "
                f"its default settings, mixed in with everything else.",
                steps=[f"In {name}, add the category below (in {'Config > Categories' if client_key == 'sabnzbd' else 'Settings > Categories'}), "
                       f"or set {label}'s download client to one {name} has."],
                items=unknown, link=link))

    deluge = clients.get("deluge")
    if deluge and deluge["settings"].get("labels") is False:
        labelled = [c for c in active if c.get("implementation") == "Deluge" and str(field(c, key) or "").strip()]
        if labelled:
            findings.append(finding(
                "deluge-label", AREA, PROBLEM, label,
                f"{label} uses a category in Deluge, but Deluge's Label plugin is off",
                f"Deluge only knows categories through its Label plugin. With it off, {label} can't add downloads "
                "to Deluge.",
                steps=["In Deluge, go to Preferences > Plugins and turn on Label."],
                items=[c["name"] for c in labelled], link=TRASH_DELUGE_LABELS))
    return findings


def check_shared_categories(arrs):
    """Sonarr and Radarr sending downloads to the same client with the same category. arrs: {service: (label, d)}."""
    seen = {}
    for service, (label, d) in arrs.items():
        for c in d["clients"]:
            category = str(field(c, CATEGORY_FIELD[service]) or "").strip()
            if c.get("enable") and category:
                where = (c.get("implementation"), str(field(c, "host") or "").lower(), field(c, "port"), category)
                seen.setdefault(where, []).append(f"{label}: {c['name']}")
    findings = []
    for (app, host, port, category), users in seen.items():
        if len({u.split(":")[0] for u in users}) > 1:
            findings.append(finding(
                f"shared-category|{app}|{host}|{port}|{category}", AREA, PROBLEM, app or "Download client",
                f"Sonarr and Radarr use the same category, {category}, in {app}",
                "Each one sees the other's downloads as its own, tries to import them, and fails or puts them in "
                "the wrong place.",
                steps=["Give each its own category, e.g. tv-sonarr in Sonarr and radarr in Radarr."],
                items=users, link=TRASH_DOWNLOADERS))
    return findings


def container_for(snapshot, label):
    """The one Unraid container running this client, with its data mappings, or None."""
    if not snapshot:
        return None
    ignored = set(snapshot.get("ignored", []))
    found = [c for c in snapshot["containers"] if c["name"] not in ignored and unraid.role(c) == ("client", label)]
    if len(found) != 1:
        return None
    return {**found[0], "data": unraid.data_mounts(found[0])}


def mapping_for(container, path):
    """The data mapping a path inside the container falls under, or None."""
    path = unraid.clean(path)
    best = None
    for m in container["data"]:
        if unraid.inside(path, m["container"]) and (best is None or len(m["container"]) > len(best["container"])):
            best = m
    return best


def share_for(snapshot, mapping):
    """The Unraid share settings for the share a data mapping is in, or None."""
    where = unraid.location(mapping["host"]) if mapping else None
    if not where:
        return None
    return next((sh for sh in snapshot.get("shares", []) if sh["name"] == where[1]), None)


def host_path(mapping, path):
    """Where a path inside the container is on the server."""
    rest = unraid.clean(path)[len(unraid.clean(mapping["container"])):]
    return unraid.clean(mapping["host"] + rest)


def share_of(mapping, path):
    where = unraid.location(host_path(mapping, path))
    return where[1] if where else None


def check_archives(label, queue, snapshot=None):
    """Downloads waiting in Sonarr or Radarr's queue because they're RAR archives, which they can't import."""
    records = (queue or {}).get("records") if isinstance(queue, dict) else queue
    stuck = []
    for r in records or []:
        messages = [m for s in r.get("statusMessages") or [] for m in s.get("messages") or []]
        if any("archive" in m.lower() for m in messages):
            stuck.append(r.get("title") or "?")
    if not stuck:
        return []
    unpackerr = any("unpackerr" in f"{c['image']} {c['name']}".lower() for c in (snapshot or {}).get("containers", []))
    if unpackerr:
        detail = (f"{label} found RAR archives in these downloads and is waiting for them to be extracted. Unpackerr is "
                  f"installed but hasn't extracted them, so it's probably not connected to {label}.")
        steps = [f"In Unpackerr's template, set {label.upper()}_URL and {label.upper()}_API_KEY, and map the same "
                 "/data folder the download client uses.", "Check Unpackerr's log for errors."]
    else:
        detail = (f"{label} found RAR archives in these downloads. It can't import an archive, so they sit in the queue "
                  "forever. Some indexers, mostly private ones, release like this.")
        steps = ["Install Unpackerr from the Apps tab. It extracts archives as soon as they finish, then Sonarr and "
                 "Radarr import them and Unpackerr tidies up.",
                 f"In its template, set {label.upper()}_URL and {label.upper()}_API_KEY, and map the same /data folder "
                 "the download client uses."]
    return [finding("archives", AREA, WARNING, label, f"{label} can't import {plural(len(stuck), 'download')} packed "
                    "as RAR archives", detail, steps=steps, items=stuck, link=TRASH_UNPACKERR)]


def check_seeding(label, seeding):
    """qBittorrent removing torrents soon after they finish."""
    if not seeding or seeding.get("action") not in REMOVE_ACTIONS:
        return []
    ratio, minutes = seeding.get("ratio"), seeding.get("minutes")
    low = []
    if ratio is not None and 0 <= ratio < LOW_RATIO:
        low.append(f"Share ratio limit: {ratio:g}")
    if minutes is not None and 0 <= minutes < LOW_MINUTES:
        low.append(f"Seeding time limit: {minutes} minutes")
    if not low:
        return []
    return [finding(
        "seed-limits", AREA, WARNING, label, f"{label} removes torrents soon after they finish",
        f"When a torrent reaches these limits, {label} {REMOVE_ACTIONS[seeding['action']]}. That can happen before "
        "Sonarr or Radarr have imported it, and private trackers count a torrent removed this early as a hit-and-run.",
        steps=[f"In {label}, go to Tools > Options > BitTorrent > Seeding Limits and set the action to Stop torrent, "
               "or raise the limits.",
               "To remove torrents once they're imported, set Seed Ratio and Seed Time on each indexer in Sonarr and "
               "Radarr (or in Prowlarr) instead, so they only remove what they've imported."],
        items=low, link=TRASH_QBITTORRENT)]


def check_client(service, label, s, snapshot=None):
    """One client's own settings, from services.clients."""
    findings = []
    container = container_for(snapshot, label)
    if container:
        folders = [("Default save folder", s["save_path"])]
        if s.get("incomplete_path"):
            folders.append(("Unfinished downloads", s["incomplete_path"]))
        folders += [(f"Category {name}", path) for name, path in sorted(s["categories"].items()) if path]
        # A folder SABnzbd gives relative to its own config folder can't be placed, so it isn't counted
        lost = [(what, path) for what, path in folders if path and path.startswith("/") and not mapping_for(container, path)]
        if lost:
            findings.append(finding(
                "inside-container", AREA, PROBLEM, label,
                f"{label} saves downloads to a folder that isn't mapped to your shares",
                f"These folders aren't in any of {container['name']}'s folder mappings, so downloads are written "
                "inside the container. They fill up Docker's disk image, Sonarr and Radarr can't see them, and they're "
                "lost when the container is updated.",
                steps=[f"Map /mnt/user/data to /data in {container['name']}.",
                       f"In {label}, save downloads to /data/{'usenet' if service in USENET else 'torrents'}, with a "
                       "folder per category under it."],
                items=[f"{what}: {path}" for what, path in lost], link=TRASH_PATHS))

        save, unfinished = mapping_for(container, s["save_path"]), s.get("incomplete_path")
        unfinished_mapping = mapping_for(container, unfinished) if unfinished else None
        # One mapping can still span shares, like /mnt/user mapped to /mnt/user
        shares = {share_of(save, p) for p in (s["save_path"], unfinished)} if save and unfinished_mapping == save else set()
        other_share = None not in shares and len(shares) == 2
        if save and unfinished and (unfinished_mapping not in (None, save) or other_share):
            findings.append(finding(
                "incomplete-mapping", AREA, WARNING, label,
                f"{label} copies every finished download to another folder mapping",
                f"Unfinished downloads wait in {unfinished}, which is "
                + (f"on a different share from {s['save_path']}. Unraid keeps each share in its own folders, so "
                   if other_share else f"a different folder mapping from {s['save_path']}. Docker treats each mapping "
                   "as its own drive, so ")
                + "every finished download is copied in full instead of moved instantly.",
                steps=[f"In {label}, turn off the separate folder for unfinished downloads, or put it inside the same "
                       "mapping as the save folder, e.g. /data/torrents/incomplete."],
                items=[f"Save folder: {s['save_path']}", f"Unfinished downloads: {unfinished}"], link=TRASH_PATHS))

        share = share_for(snapshot, save)
        if s.get("preallocate") and share and share.get("shareUseCache") in CACHE_FIRST:
            findings.append(finding(
                "preallocate", AREA, WARNING, label,
                f"{label} reserves disk space on your cache for every download",
                f"Pre-allocate disk space for all files is on, and downloads go to the {share['name']} share, which "
                f"uses your cache. {label} keeps that space reserved until it's closed, so the cache can fill up and "
                "the mover can't free it. The TRaSH guide turns this off on Unraid with a cache.",
                steps=[f"In {label}, go to Tools > Options > Downloads and turn off Pre-allocate disk space for all files."],
                link=TRASH_QBITTORRENT))

        unraid.sent(snapshot, findings)

    findings += check_seeding(label, s.get("seeding"))
    if s.get("sorting"):
        findings.append(finding(
            "sorting", AREA, WARNING, label, f"{label} renames and moves finished downloads",
            f"Sorting is on, so {label} renames finished downloads and moves them into folders of its own. Sonarr and "
            f"Radarr then can't find them where {label} said they'd be, and imports fail. Leave renaming and sorting "
            "to Sonarr and Radarr.",
            steps=[f"In {label}, go to Config > Sorting and turn off each sorter below."],
            items=s["sorting"], link=TRASH_SABNZBD))
    unwanted = s.get("unwanted")
    if unwanted and (unwanted["action"] != "fail" or (unwanted["mode"] == "blacklist" and not unwanted["count"])):
        findings.append(finding(
            "unwanted-extensions", AREA, TIP, label, f"{label} downloads programs and scripts hidden in releases",
            "Fake releases often carry an .exe, a script or a shortcut instead of the video. Sonarr and Radarr ignore "
            f"those files, but {label} still downloads them, and "
            + ("pausing the job leaves it stuck in the queue." if unwanted["action"] == "pause" else
               "nothing tells Sonarr or Radarr to look for another release.")
            + " The TRaSH guide blocks a list of extensions and fails the job, so another release is tried.",
            steps=[f"In {label}, go to Config > Switches > Queue and add TRaSH's list (on the page linked below) to "
                   "Unwanted extensions.",
                   "Set its mode to Blacklist, and Action when unwanted extension detected to Fail job (move to History).",
                   "If you download games or programs with it too, give those their own category or instance instead."],
            link=TRASH_SABNZBD))
    risky = [name for key, name in (("abort_hopeless", "Abort jobs that cannot be completed"),
                                    ("verified_only", "Post-process only verified jobs")) if s.get(key) is False]
    if risky:
        findings.append(finding(
            "sab-switches", AREA, WARNING, label, f"{label} keeps going with downloads that are broken",
            "With these off, a download missing too much data runs to the end instead of failing early, and jobs that "
            "fail verification are still marked Completed. Sonarr and Radarr then try to import broken files instead "
            "of looking for another release.",
            steps=[f"In {label}, go to Config > Switches and turn these back on (the first is under Queue, the second "
                   "under Post processing)."],
            items=risky, link=TRASH_SABNZBD))
    if s.get("unpack") is False:
        findings.append(finding(
            "unpack-off", AREA, WARNING, label, f"{label} doesn't extract finished downloads",
            "Unpack is off, so most downloads stay as RAR archives, which Sonarr and Radarr can't import.",
            steps=[f"In {label}, go to Settings > Unpack and set Unpack to yes."],
            link=TRASH_NZBGET))
    if s.get("automatic") is False and s["categories"]:
        findings.append(finding(
            "manual-mode", AREA, TIP, label,
            f"{label}'s categories don't choose where downloads go",
            "Default Torrent Management Mode is Manual, so every download goes to the default save folder whatever "
            "its category. The TRaSH guide uses Automatic, so each category keeps its downloads in its own folder.",
            steps=[f"In {label}, go to Tools > Options > Downloads and set Default Torrent Management Mode to Automatic."],
            items=sorted(s["categories"]), link=TRASH_QBITTORRENT))

    if s.get("no_login_networks"):
        findings.append(finding(
            "no-login", AREA, TIP, label,
            f"{label} lets some networks in without a password",
            f"Anyone on these networks can control {label} and add downloads. That's usually your own network, so "
            "this may be on purpose, but a wide range or one shared with others is risky.",
            steps=[f"In {label}, go to Tools > Options > Web UI and narrow or turn off \"Bypass authentication for "
                   "clients in whitelisted IP subnets\"."],
            items=s["no_login_networks"], link=TRASH_QBITTORRENT))
    return findings
