"""Containers' folder mappings: hardlinks between download clients and Sonarr/Radarr, paths, PUID/PGID, shares."""

from checks import PROBLEM, TIP, TRASH_HARDLINKS, TRASH_UNRAID, WARNING, finding
from checks.unraid.common import AREA, as_seen_by, inside, location


def check_downloads(arrs, clients):
    findings = []
    for arr in arrs:
        sees, missing, mismatched = [], [], []
        for client in clients:
            for m in client["data"]:
                if as_seen_by(arr["data"], m["host"]) is not None:
                    shared = [m["host"]]
                else:
                    # The arr may only see part of what the client's mapping holds
                    shared = [a["host"] for a in arr["data"] if inside(a["host"], m["host"])]
                if not shared:
                    missing.append(f"{client['name']} ({m['host']})")
                for host in shared:
                    sees.append(host)
                    arr_path, client_path = as_seen_by(arr["data"], host), as_seen_by(client["data"], host)
                    if arr_path != client_path:
                        mismatched.append((client, host, client_path, arr_path))

        name = f"{arr['app']} ({arr['name']})" if arr["app"].lower() != arr["name"].lower() else arr["app"]
        if clients and missing and not sees:
            findings.append(finding(
                f"no-downloads|{arr['name']}", AREA, PROBLEM, name,
                f"{name} can't see any download client's downloads",
                f"None of {name}'s folder mappings include the folders your download clients save to, so it "
                "can't import what they download.",
                steps=[
                    "Make one share called data, with torrents (or usenet) and media folders inside it.",
                    f"Map /mnt/user/data to /data in {name} and in every download client.",
                    "Set the download client to save to /data/torrents, and the root folders to /data/media/... .",
                ],
                items=missing, link=TRASH_UNRAID))

        covering = {id(a) for a in arr["data"] for h in sees if inside(h, a["host"])}
        others = [a for a in arr["data"] if id(a) not in covering]
        if covering and others:
            findings.append(finding(
                f"hardlinks|{arr['name']}", AREA, PROBLEM, name,
                f"{name} copies every download instead of hardlinking it",
                f"{name} sees downloads and your library through separate folder mappings. Docker treats each "
                "mapping as its own drive, so files can't be hardlinked or moved instantly between them: every "
                "import is a full copy, and anything still seeding takes up its space twice.",
                steps=[
                    "Put downloads and media in one share, e.g. /mnt/user/data/torrents and /mnt/user/data/media.",
                    f"Replace {name}'s separate mappings with a single one: /mnt/user/data to /data.",
                    "Do the same in your download clients, then point root folders and download paths at /data/... .",
                ],
                items=[f"{a['container']} = {a['host']}" for a in arr["data"]], link=TRASH_HARDLINKS))

        for client, host, client_path, arr_path in mismatched:
            findings.append(finding(
                f"paths|{arr['name']}|{client['name']}|{host}", AREA, WARNING, name,
                f"{client['app'] or client['name']} and {name} see downloads at different paths",
                f"{client['name']} saves downloads to {client_path}, but {name} sees that folder as {arr_path}. "
                f"{name} then needs a Remote Path Mapping to import, and imports fail if it's missing or wrong.",
                steps=[
                    f"Map the folder to the same path in both, e.g. /mnt/user/data to /data in {client['name']} and {arr['name']}.",
                    f"Or add a Remote Path Mapping in {name} (Settings > Download Clients) from {client_path} to {arr_path}.",
                ],
                items=[f"{host}: {client['name']} {client_path}, {arr['name']} {arr_path}"], link=TRASH_UNRAID))
    return findings


def check_mixed_paths(containers):
    by_share = {}
    for c in containers:
        for m in c["data"]:
            where = location(m["host"])
            if where:
                by_share.setdefault(where[1], {}).setdefault(where[0], []).append(f"{c['name']}: {m['host']}")
    findings = []
    for share, kinds in by_share.items():
        if "user" in kinds and "disk" in kinds:
            findings.append(finding(
                f"mixed|{share}", AREA, PROBLEM, "Unraid",
                f"The {share} share is mapped both as /mnt/user and as a disk or pool",
                f"Some containers reach {share} through /mnt/user/{share} and others straight through a disk or pool. "
                "Moving or copying a file between the two kinds of path can empty it, which is a known way to lose "
                "data on Unraid.",
                steps=[f"Map {share} through /mnt/user/{share} in every container."],
                items=kinds["user"] + kinds["disk"], link=TRASH_UNRAID))
    return findings


def check_ids(containers):
    findings = []
    for variable, what in (("PUID", "user"), ("PGID", "group")):
        values = {}
        for c in containers:
            if variable in c["variables"]:
                values.setdefault(c["variables"][variable], []).append(c["name"])
        if len(values) > 1:
            findings.append(finding(
                f"ids|{variable}", AREA, WARNING, "Unraid",
                f"Your media containers don't all run as the same {what} ({variable})",
                "Files one container creates may not be readable or movable by another, which shows up as "
                "\"permission denied\" or failed imports. On Unraid it's usually PUID 99 and PGID 100.",
                steps=[f"Set {variable} to the same value in every container below, then restart them."],
                items=[f"{', '.join(sorted(n))}: {variable}={v}" for v, n in sorted(values.items())], link=TRASH_UNRAID))

    umasks = {}
    for c in containers:
        value = c["variables"].get("UMASK") or c["variables"].get("UMASK_SET")
        if value:
            umasks.setdefault(value, []).append(c["name"])
    unusual = {v: n for v, n in umasks.items() if v.lstrip("0") not in ("2", "22")}
    if len(umasks) > 1 or unusual:
        findings.append(finding(
            "ids|UMASK", AREA, TIP, "Unraid",
            "Your media containers set different file permissions (UMASK)",
            "UMASK sets who can change the files a container creates. The TRaSH guide uses 002 everywhere, so every "
            "container in the group can manage every file.",
            steps=["Set UMASK to 002 in every container below, then restart them."],
            items=[f"{', '.join(sorted(n))}: UMASK={v}" for v, n in sorted(umasks.items())], link=TRASH_UNRAID))
    return findings


def check_shares(shares, media_containers):
    findings = []
    by_name = {s["name"]: s for s in shares}
    for name in ("appdata", "system"):
        share = by_name.get(name)
        if share and share.get("shareUseCache") in ("yes", "no"):
            findings.append(finding(
                f"share|{name}", AREA, WARNING, "Unraid",
                f"The {name} share can end up on the array",
                f"{name} is set to {'move to the array' if share['shareUseCache'] == 'yes' else 'live on the array'}. "
                "Container databases are much slower there, and the mover can't move files a running container has "
                "open, so they get stuck half moved.",
                steps=[f"In Shares > {name}, set the primary storage to your cache pool and the secondary storage to none "
                       "(on Unraid before 6.12: Use cache pool: Only or Prefer)."],
                link=TRASH_UNRAID))

    used = set()
    for c in media_containers:
        for m in c["data"]:
            where = location(m["host"])
            if where:
                used.add(where[1])
    for name in sorted(used):
        share = by_name.get(name)
        if share and share.get("shareUseCache") == "prefer":
            findings.append(finding(
                f"share-prefer|{name}", AREA, WARNING, "Unraid",
                f"The mover fills your cache with the {name} share",
                f"The {name} share holds downloads or media, and the mover is set to move it from the array to the "
                "cache. A media library soon outgrows a cache pool, and once the cache is full, downloads fail.",
                steps=[f"In Shares > {name}, set the primary storage to your cache pool, the secondary storage to the "
                       "array and the mover action to Cache -> Array (on Unraid before 6.12: Use cache pool: Yes)."],
                link=TRASH_UNRAID))

    if len(used) > 1 and any(c["role"] == "arr" for c in media_containers):
        findings.append(finding(
            "share|split", AREA, TIP, "Unraid",
            "Downloads and media are spread over several shares",
            "Hardlinks only work inside one share. The TRaSH guide keeps torrents, usenet and media in a single share "
            "(usually called data), so moves are instant and seeding files don't take up space twice.",
            steps=["Move everything into one share, e.g. data/torrents, data/usenet and data/media, and map it as /data."],
            items=sorted(used), link=TRASH_UNRAID))
    return findings
