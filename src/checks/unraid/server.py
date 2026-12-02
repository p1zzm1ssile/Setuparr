"""The server: disk temperatures, Unraid's own settings, transcoding to RAM and Unpackerr."""

from checks import PROBLEM, TIP, WARNING, finding, plural
from checks.unraid.common import AREA, GUIDE, HOT_DISK, RAM_FOLDERS, UNRAID_DOCS, clean, inside
from checks.unraid.disks import as_int, disk_label

# Plugins and drivers


def check_disk_temps(disks):
    hot = []
    for d in disks or []:
        limit, temp = HOT_DISK.get(d.get("type")), as_int(d.get("temp"))  # "*" when spun down
        if limit and temp >= limit:
            hot.append(f"{disk_label(d)}: {temp}°C")
    if not hot:
        return []
    return [finding(
        "hot-disks", AREA, WARNING, "Unraid", f"{plural(len(hot), 'disk is', 'disks are')} running hot",
        "Hard drives last longest below about 45°C, and wear out faster above 50°C. Parity checks and long copies "
        "make it worse.",
        steps=["Check the case fans are spinning and the drive cage isn't clogged with dust.",
               "Set Settings > Disk Settings > Default spin down delay so idle disks spin down and cool off.",
               "Unraid warns you at the temperatures in Settings > Disk Settings; lower them if they're above 45°C "
               "and 55°C."],
        items=hot, link=UNRAID_DOCS)]


def check_server(settings, plugins):
    """Unraid's own network, disk and power settings."""
    findings = []
    network, ident, disk, ups = (settings.get(k) or {} for k in ("network", "ident", "disk", "ups"))
    if network.get("USE_DHCP") == "yes":
        findings.append(finding(
            "dhcp", AREA, TIP, "Unraid", "Unraid gets its address from your router",
            "If the router gives Unraid a different address after a restart, your bookmarks, the apps you've pointed "
            "at Unraid's address and any port forwards stop working.",
            steps=["Reserve Unraid's address in your router's DHCP settings (often called a static lease or "
                   "reservation), or set a static address in Settings > Network Settings."],
            link=UNRAID_DOCS))
    if ident.get("USE_TELNET") == "yes":
        findings.append(finding(
            "telnet", AREA, WARNING, "Unraid", "Telnet is turned on",
            "Telnet sends your root password unencrypted, so anyone on your network can read it. SSH does the same job "
            "safely.",
            steps=["In Settings > Management Access, set Use TELNET to No, then Apply."],
            link=UNRAID_DOCS))
    if disk.get("spindownDelay") == "0":
        findings.append(finding(
            "spindown", AREA, TIP, "Unraid", "Disks never spin down",
            "Default spin down delay is Never, so every array disk spins all day, even when nothing reads from it. "
            "That uses power and keeps them warm. Media servers usually only need one disk awake at a time.",
            steps=["In Settings > Disk Settings, set Default spin down delay to 30 minutes or an hour."],
            link=UNRAID_DOCS))
    if disk.get("startArray") == "no":
        findings.append(finding(
            "start-array", AREA, TIP, "Unraid", "The array doesn't start by itself after a restart",
            "After a power cut or an update, your shares and containers stay off until you start the array by hand. "
            "That's expected if your array is encrypted and you type the key at each start.",
            steps=["If it isn't encrypted, set Settings > Disk Settings > Enable auto start to Yes."],
            link=UNRAID_DOCS))
    nut = any(p["file"].lower().startswith("nut") for p in plugins or [])
    # disk.cfg is always there when the terminal command was used, so a missing UPS file means it's never been set up
    if disk and ups.get("SERVICE") != "enable" and not nut:
        findings.append(finding(
            "no-ups", AREA, TIP, "Unraid", "Unraid doesn't know about a UPS",
            "Without a UPS, a power cut stops the server mid-write, which can damage files and starts a parity check. "
            "If you have one, Unraid can shut down cleanly before its battery runs out.",
            steps=["Connect the UPS's USB cable to the server and turn on Settings > UPS Settings > Start APC UPS "
                   "daemon (it works with most brands), or install the NUT plugin for other UPSes.",
                   "If you don't have a UPS, a small one for the server and router is worth considering."],
            link=UNRAID_DOCS))
    return findings


def check_ram_transcoding(servers):
    """Plex, Jellyfin or Emby transcoding to RAM with no memory limit."""
    unlimited = []
    for c in servers:
        ram = [m for m in c["mounts"] if any(inside(clean(m["host"]), f) for f in RAM_FOLDERS)]
        if ram and "--memory" not in c.get("flags", []):
            unlimited.append(f"{c['name']}: {ram[0]['host']} → {ram[0]['container']}")
    if not unlimited:
        return []
    return [finding(
        "ram-transcode", AREA, TIP, "Unraid", "Transcodes in RAM have no size limit",
        "These containers transcode to a folder in RAM. Nothing stops it growing: a few streams at once, or a stuck "
        "transcode, can use all your memory, and then Unraid stops containers to free some.",
        steps=["Edit the container, switch to Advanced View and add --memory=8G (or what you can spare) to Extra "
               "Parameters. The transcode folder counts towards it.",
               "Or map /dev/shm instead of /tmp, which Unraid limits to half your RAM."],
        items=unlimited, link=GUIDE)]


UNPACKERR_DOCS = "https://unpackerr.zip/docs/install/docker"


def check_unpackerr(containers):
    """Unpackerr not linked to the apps that are installed, or seeing the downloads somewhere other than they do."""
    arrs = {c["app"]: c for c in containers if c["role"] == "arr" and c["app"] in ("Sonarr", "Radarr", "Lidarr")}
    findings = []
    for c in containers:
        info = c.get("unpackerr")
        if not info:
            continue
        if info["variables"]:
            missing = sorted(a for a in arrs if a not in info["apps"])
            if missing:
                findings.append(finding(
                    f"unpackerr-links|{c['name']}", "downloads", WARNING, "Unpackerr",
                    f"Unpackerr doesn't extract downloads for {' or '.join(missing)}",
                    f"{c['name']} has no address for {' or '.join(missing)}, so downloads that come as RAR archives stay "
                    "in the queue and are never imported.",
                    steps=[f"Edit {c['name']} and, for each app, add its address and API key, e.g. UN_SONARR_0_URL "
                           "= http://192.168.1.10:8989 and UN_SONARR_0_API_KEY (UN_RADARR_0_URL and "
                           "UN_RADARR_0_API_KEY for Radarr, UN_LIDARR_0_... for Lidarr)."],
                    items=missing, link=UNPACKERR_DOCS))
        linked = [arrs[a] for a in (info["apps"] if info["variables"] else arrs) if a in arrs]
        if not c["data"]:
            findings.append(finding(
                f"unpackerr-no-data|{c['name']}", "downloads", PROBLEM, "Unpackerr", "Unpackerr can't see your downloads",
                f"{c['name']} has no folder mapping for your downloads, so it can't find the archives to extract.",
                steps=[f"Edit {c['name']} and map the same folder, to the same path, that your download client and "
                       "Sonarr and Radarr use, e.g. /mnt/user/data to /data."],
                link=UNPACKERR_DOCS))
            continue
        different = []
        for arr in linked:
            for m in arr["data"]:
                for u in c["data"]:
                    if u["container"] == m["container"] and u["host"] != m["host"]:
                        different.append(f"{m['container']}: {arr['name']} → {m['host']}, {c['name']} → {u['host']}")
        if different:
            findings.append(finding(
                f"unpackerr-paths|{c['name']}", "downloads", PROBLEM, "Unpackerr",
                "Unpackerr sees a different folder than Sonarr and Radarr at the same path",
                "Sonarr and Radarr tell Unpackerr where each download is, by their own path. Here the same path is a "
                "different folder in Unpackerr, so it looks in the wrong place and nothing is extracted.",
                steps=[f"Edit {c['name']} and map the same host folder to the same path as Sonarr and Radarr do."],
                items=sorted(set(different)), link=UNPACKERR_DOCS))
    return findings
