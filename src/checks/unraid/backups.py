"""The mover and backups."""

from checks import TIP, WARNING, finding, plural
from checks.unraid.common import APPDATA_BACKUP, AREA, UNRAID_MOVER, clean, installed, location, share_of

# The mover and backups


def media_shares(media_containers):
    used = set()
    for c in media_containers:
        for m in c["data"]:
            where = location(m["host"])
            if where:
                used.add(where[1])
    return used


def check_mover(share_settings, shares, media_containers, disks):
    findings = []
    by_name = {s["name"]: s for s in shares}
    used = media_shares(media_containers)
    cron = ((share_settings or {}).get("shareMoverSchedule") or "").split()
    moving = [n for n in sorted(used) if by_name.get(n, {}).get("shareUseCache") == "yes"]
    if len(cron) == 5 and cron[1].startswith("*") and moving:
        findings.append(finding(
            "mover-hourly", AREA, TIP, "Unraid", "The mover runs every hour",
            "Each run spins up the array's disks, and moving files that are still being downloaded, seeded or "
            "imported slows everything down. Once a day, at night, is usually enough when the cache has room for a "
            "day's downloads.",
            steps=["In Settings > Scheduler > Mover Settings, set the mover schedule to Daily, at a quiet time."],
            items=moving, link=UNRAID_MOVER))
    for name in sorted(used):
        share = by_name.get(name)
        if not share:
            continue
        if share.get("shareUseCache") == "yes" and share.get("shareFloor") == "0":
            findings.append(finding(
                f"floor|{name}", AREA, WARNING, "Unraid", f"The {name} share has no minimum free space",
                f"New files in {name} go to the cache until it's completely full, and then a download or import fails "
                "half written. With a minimum free space, Unraid sends new files to the array once the cache gets low.",
                steps=[f"In Shares > {name}, set Minimum free space to a bit more than the largest file you download "
                       "(e.g. 100GB), or empty it to let Unraid work it out."],
                link=UNRAID_MOVER))
        array = disks is None or any(d.get("type") == "Data" and d.get("status") == "DISK_OK" for d in disks or [])
        if share.get("shareUseCache") == "only" and array:
            findings.append(finding(
                f"cache-only|{name}", AREA, WARNING, "Unraid", f"The {name} share never leaves the cache",
                f"{name} holds downloads or media, but it has no secondary storage, so the mover never moves it to the "
                "array. A library soon outgrows a cache pool, and when the pool's full, downloads fail. If this pool "
                "is meant to hold your whole library, dismiss this.",
                steps=[f"In Shares > {name}, set the secondary storage to the array and the mover action to Cache -> "
                       "Array (on Unraid before 6.12: Use cache pool: Yes)."],
                link=UNRAID_MOVER))
    return findings


def check_backup(backup, plugins, shares, containers):
    if not backup or (plugins is not None and not installed(plugins, "appdata.backup.plg", "appdata.backup.beta.plg")):
        return []
    findings = []
    if not backup["destination"]:
        return [finding(
            "backup-destination", AREA, WARNING, "Appdata Backup", "Appdata Backup has nowhere to save backups",
            "No destination is set, so it can't back anything up.",
            steps=["In Settings > Appdata Backup, choose a Backup destination on the array or another server, then "
                   "set a schedule."],
            link=APPDATA_BACKUP)]
    if backup["frequency"] == "disabled":
        findings.append(finding(
            "backup-schedule", AREA, WARNING, "Appdata Backup", "Appdata Backup never runs by itself",
            "Its schedule is Disabled, so backups only happen when you press Backup. The last backup is as old as the "
            "last time you remembered.",
            steps=["In Settings > Appdata Backup, set Scheduled backup frequency to Weekly (or Daily), at a quiet time."],
            link=APPDATA_BACKUP))
    if backup["flash"] == "no":
        findings.append(finding(
            "backup-flash", AREA, WARNING, "Appdata Backup", "The flash drive isn't backed up",
            "The flash drive holds your whole Unraid setup: disk assignments, shares, Docker templates and plugins. "
            "Flash drives fail, and without a backup you set everything up again by hand. Skip this if Unraid Connect "
            "backs it up for you.",
            steps=["In Settings > Appdata Backup, set Backup the flash drive? to Yes."],
            link=APPDATA_BACKUP))

    by_name = {s["name"]: s for s in shares}
    appdata_pool = by_name.get("appdata", {}).get("shareCachePool") or "cache"
    where = share_of(backup["destination"])
    same = False
    if where:
        kind, name = where
        dest = by_name.get(name, {})
        top = clean(backup["destination"]).split("/")[2]
        same = (name == "appdata" or (kind == "disk" and top == appdata_pool)
                or (kind == "user" and dest.get("shareUseCache") == "only" and (dest.get("shareCachePool") or "cache") == appdata_pool))
    if same:
        findings.append(finding(
            "backup-same-pool", AREA, WARNING, "Appdata Backup", "Appdata backups are on the same pool as appdata",
            f"Backups go to {backup['destination']}, which is on the {appdata_pool} pool with appdata itself. If the "
            "pool fails, you lose your apps and their backups together.",
            steps=["In Settings > Appdata Backup, choose a destination on the array (a share with no cache, or one the "
                   "mover moves to the array) or on another server."],
            items=[backup["destination"]], link=APPDATA_BACKUP))

    skipped = sorted(c["name"] for c in containers if c.get("role") and c["name"] in set(backup["skipped"]))
    if skipped:
        findings.append(finding(
            "backup-skipped", AREA, WARNING, "Appdata Backup",
            f"Appdata Backup skips {plural(len(skipped), 'media container')}",
            "Their settings and databases aren't backed up, so losing the cache pool means setting them up again and "
            "losing their history.",
            steps=["In Settings > Appdata Backup, set Skip? to No for each container below."],
            items=skipped, link=APPDATA_BACKUP))
    return findings
