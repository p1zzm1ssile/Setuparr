"""Disks, parity, alerts, time and SMB shares."""

import re

from checks import PROBLEM, TIP, WARNING, finding, plural
from checks.unraid.common import AREA, UNRAID_DOCS, UNRAID_MOVER, UNRAID_NOTIFY, UNRAID_PARITY

# Disks, parity, alerts and time

# Disk states Unraid shows in red or yellow on the Main page
BAD_DISK = {"DISK_DSBL": "is disabled, and its contents are being emulated from parity",
            "DISK_DSBL_NEW": "is disabled and waiting to be rebuilt",
            "DISK_INVALID": "has invalid contents and needs rebuilding",
            "DISK_WRONG": "isn't the disk that was assigned to this slot",
            "DISK_NP_MISSING": "is missing"}


def disk_label(disk):
    return {"parity": "Parity", "parity2": "Parity 2", "flash": "The flash drive"}.get(disk["name"]) or (
        f"Disk {disk['name'][4:]}" if re.fullmatch(r"disk\d+", disk["name"]) else f"The {disk['name']} pool device")


def as_int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return 0


def check_disks(disks):
    if not disks:
        return []
    findings = []
    for d in disks:
        label = disk_label(d)
        if d.get("status") in BAD_DISK:
            findings.append(finding(
                f"disk-state|{d['name']}", AREA, PROBLEM, "Unraid", f"{label} {BAD_DISK[d['status']]}",
                "Until it's fixed the array has no protection left: if another disk fails, its data is lost. Writes to "
                "an emulated disk are slow too.",
                steps=["Open Tools > Diagnostics and download them, then look at the disk's SMART report on the Main "
                       "page (click the disk).",
                       "If the disk is healthy (often it's a loose cable), rebuild onto it: stop the array, unassign the "
                       "disk, start the array, stop it, assign the disk again and start the array.",
                       "If it's failing, replace it and rebuild onto the new disk. Ask on the Unraid forum with your "
                       "diagnostics if you're not sure."],
                link=UNRAID_PARITY))
        if d.get("unmountable"):
            findings.append(finding(
                f"disk-unmountable|{d['name']}", AREA, PROBLEM, "Unraid", f"{label} is unmountable",
                "Unraid can't read the file system on it, so its files aren't in your shares. Don't format it: that "
                "erases the data and, on the array, updates parity to match.",
                steps=["Start the array in Maintenance mode, click the disk on the Main page and run Check Filesystem "
                       "Status without -n to repair it.",
                       "Ask on the Unraid forum with your diagnostics (Tools > Diagnostics) if the repair doesn't work."],
                link=UNRAID_DOCS))
    errors = sorted(f"{disk_label(d)}: {as_int(d.get('numErrors'))}" for d in disks if as_int(d.get("numErrors")) > 0)
    if errors:
        findings.append(finding(
            "disk-errors", AREA, WARNING, "Unraid", f"{plural(len(errors), 'disk')} had read or write errors",
            "The Errors column on the Main page isn't zero. It's often a loose or bad cable, but can be a failing "
            "disk. Unraid disables a disk when a write to it fails.",
            steps=["Click each disk on the Main page and look at its SMART attributes, especially Reallocated, Pending "
                   "and UDMA CRC errors. CRC errors mean the cable; the others mean the disk.",
                   "Reseat or replace the cable, then run a parity check. The counts reset when the server restarts."],
            items=errors, link=UNRAID_DOCS))

    data = [d for d in disks if d.get("type") == "Data" and d.get("status") not in ("DISK_NP", None)]
    parity = [d for d in disks if d.get("type") == "Parity" and d.get("status") not in ("DISK_NP", "DISK_NP_DSBL", None)]
    if data and not parity:
        findings.append(finding(
            "no-parity", AREA, WARNING, "Unraid", "Your array has no parity drive",
            "Without parity, a failed array disk loses everything on it. One parity drive protects against any one "
            "disk failing; it has to be at least as big as your biggest data disk.",
            steps=["Add a disk at least as big as your largest data disk, stop the array and assign it to the Parity "
                   "slot, then start the array to build parity."],
            items=[disk_label(d) for d in data], link=UNRAID_PARITY))

    names = {d["name"] for d in disks}
    for d in disks:
        size, free = as_int(d.get("fsSize")), as_int(d.get("fsFree"))
        member = re.sub(r"\d+$", "", d["name"]) != d["name"] and re.sub(r"\d+$", "", d["name"]) in names
        if d.get("type") not in ("Cache", "Flash") or member or size <= 0 or free / size > 0.1:
            continue
        flash = d.get("type") == "Flash"
        what = "The flash drive" if flash else f"The {d['name']} pool"
        findings.append(finding(
            f"full|{d['name']}", AREA, WARNING, "Unraid", f"{what} is {round(100 - free * 100 / size)}% full",
            ("Unraid saves its settings and updates to the flash drive. When it's full, settings don't save and "
             "updates fail." if flash else
             f"When {d['name']} fills up, downloads stop, containers' databases can be damaged, and Docker can stop "
             "working if it lives there."),
            steps=(["Delete old files from the flash drive's previous folder and any old diagnostics or logs saved "
                    "there, from the flash share or Main > Flash."] if flash else
                   ["Run the mover (Main > Move) if shares on this pool are set to move to the array.",
                    "Check which shares are filling it (Shares, Compute All), and give downloads shares a Minimum "
                    "free space so new files go to the array first."]),
            link=UNRAID_MOVER if not flash else UNRAID_DOCS))
    return findings


def check_parity_schedule(disks, dynamix):
    if not disks or not dynamix or dynamix.get("parity.mode") != "0":
        return []
    if not any(d.get("type") == "Parity" and d.get("status") == "DISK_OK" for d in disks):
        return []
    return [finding(
        "parity-schedule", AREA, WARNING, "Unraid", "Parity checks aren't scheduled",
        "A parity check reads every disk end to end. It finds disks that are going bad and parity that's wrong while "
        "you can still fix them, instead of when a disk fails and you need to rebuild. Unraid suggests once a month.",
        steps=["In Settings > Scheduler, set Parity Check to Monthly, at a time the server is quiet, and leave Write "
               "corrections to parity on No."],
        link=UNRAID_PARITY)]


def check_alerts(dynamix):
    """dynamix.cfg's notify settings add 1 for the browser, 2 for email and 4 for agents (Discord, Pushover...)."""
    if not dynamix:
        return []
    if as_int(dynamix.get("notify.alert") or "1") & 6:
        return []
    return [finding(
        "alerts", AREA, WARNING, "Unraid", "Unraid only tells you about failing disks in its web UI",
        "Alerts, like a disk being disabled or overheating, are only shown when you open Unraid's web UI. A failed "
        "disk can go unnoticed for weeks, and then a second failure loses data.",
        steps=["In Settings > Notification Settings, set up email (SMTP Settings) or a notification agent such as "
               "Discord, Pushover, Telegram or ntfy.",
               "Tick Email or Agents for Alerts and Warnings, and press Test to check it arrives."],
        link=UNRAID_NOTIFY)]


def check_time(ident, containers):
    findings = []
    if ident and ident.get("USE_NTP") == "no":
        findings.append(finding(
            "ntp", AREA, WARNING, "Unraid", "Unraid's clock isn't set from the internet",
            "Without NTP, the clock drifts. A clock that's minutes out breaks secure connections, logins with "
            "two-factor codes and indexer searches, and schedules run at the wrong time.",
            steps=["In Settings > Date and Time, set Time sync to NTP and keep the suggested time servers (or "
                   "pool.ntp.org), then Apply."],
            link=UNRAID_DOCS))
    differs = sorted(c["name"] for c in containers if c.get("tz_differs"))
    if differs:
        findings.append(finding(
            "timezone", AREA, TIP, "Unraid",
            f"{plural(len(differs), 'container')} {'runs' if len(differs) == 1 else 'run'} on a different time zone from Unraid",
            "Times in their logs, schedules and history don't match Unraid's, which makes problems hard to line up "
            "and can run tasks at the wrong hour. Compose containers without a TZ variable run on UTC.",
            steps=["For a Docker template: edit it and remove the TZ variable, so Unraid's time zone is used.",
                   "For a compose file: add TZ with your time zone (e.g. Europe/London) to each service's environment."],
            items=differs))
    return findings


def check_smb(shares):
    """appdata holds every app's API keys and databases, so it shouldn't be readable by anyone on the network."""
    findings = []
    for s in shares:
        if s["name"] != "appdata" or s.get("shareExport") in (None, "", "-"):
            continue
        if s.get("shareSecurity") in ("public", "secure"):
            findings.append(finding(
                "smb|appdata", AREA, WARNING, "Unraid", "Anyone on your network can read appdata",
                f"appdata is shared over SMB as {'Public' if s['shareSecurity'] == 'public' else 'Secure'}, so anyone "
                "on your network can open it without a password"
                + (" and change or delete files" if s["shareSecurity"] == "public" else "")
                + ". It holds every app's API keys, passwords and databases.",
                steps=["In Shares > appdata, set SMB Security Settings > Export to No, or set Security to Private and "
                       "give only your own user Read/Write access."],
                link=UNRAID_DOCS))
    return findings
