"""Reading the files Unraid sends: Docker templates, compose files, share and Unraid settings, disks, plugins.

Only what the checks need is kept. See the package docstring for exactly what."""

import io
import posixpath
import re
import tarfile
import xml.etree.ElementTree as ET
import zipfile

import yaml

from checks.unraid.common import (
    APP_NAMES,
    BACKUP_FOLDERS,
    BUILT_IN_NETWORKS,
    COMPOSE_NAMES,
    DYNAMIX_DEFAULTS,
    KEPT_DISK,
    KEPT_SETTINGS,
    KEPT_VARIABLES,
    MAX_APPDATA,
    MAX_FILE,
    MAX_FILES,
    MAX_TOTAL,
    SETTINGS_FILES,
    UploadError,
)

# Reading the files


def read_upload(files):
    """[(name, bytes)] -> {"templates", "compose", "shares", "settings", "plugins", "disks", "autostart", "backup":
    [(name, bytes)]}, archives opened."""
    found = {"templates": [], "compose": [], "shares": [], "settings": [], "plugins": [], "disks": [], "autostart": [],
             "backup": []}
    total = 0

    def add(name, data):
        nonlocal total
        total += len(data)
        if total > MAX_TOTAL:
            raise UploadError("That's more than 50 MB. Only the templates, shares and compose folders are needed")
        lower = name.lower().replace("\\", "/")
        base = posixpath.basename(lower)
        if lower.endswith((".zip",)):
            return open_zip(data, add)
        if lower.endswith((".tar.gz", ".tgz", ".tar")):
            return open_tar(data, add)
        if len(data) > MAX_FILE:
            return
        folder = posixpath.basename(posixpath.dirname(lower))
        if base.endswith(".plg") and folder in ("", "plugins"):
            found["plugins"].append((base, data))
        elif base == "disks.ini":
            found["disks"].append((base, data))
        elif base == "unraid-autostart":
            found["autostart"].append((base, data))
        elif base == "config.json" and folder in BACKUP_FOLDERS:
            found["backup"].append((folder, data))
        elif base in SETTINGS_FILES and "/shares/" not in "/" + lower:
            found["settings"].append((base, data))
        elif base.endswith(".xml"):
            found["templates"].append((base, data))
        elif base.endswith(".cfg") and ("/shares/" in "/" + lower or not posixpath.dirname(lower)):
            found["shares"].append((base, data))
        elif base in COMPOSE_NAMES:
            found["compose"].append((lower, data))

    for name, data in files:
        add(name, data)
    return found


def open_zip(data, add):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members = [m for m in z.infolist() if not m.is_dir()]
            if len(members) > MAX_FILES:
                raise UploadError("The zip has too many files in it")
            for m in members:
                if m.file_size <= MAX_FILE:
                    add(m.filename, z.read(m))
    except zipfile.BadZipFile:
        raise UploadError("The zip file couldn't be opened")


def open_tar(data, add):
    try:
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            members = [m for m in t.getmembers() if m.isfile()]
            if len(members) > MAX_FILES:
                raise UploadError("The archive has too many files in it")
            for m in members:
                if m.size <= MAX_FILE:
                    add(m.name, t.extractfile(m).read())
    except tarfile.TarError:
        raise UploadError("The archive couldn't be opened")


def kept_variables(pairs):
    return {k: str(v) for k, v in pairs if k in KEPT_VARIABLES and v is not None}


UNPACKERR_LINK = re.compile(r"^UN_(SONARR|RADARR|LIDARR|READARR|WHISPARR)_\d+_URL$")


def unpackerr_links(name, image, pairs):
    """For Unpackerr only: which apps it's given an address for (UN_SONARR_0_URL and so on), by name, never the
    addresses or keys, and whether it's set up with variables at all (it can use a config file instead)."""
    if "unpackerr" not in f"{image} {name}".lower():
        return {}
    pairs = [(str(k), v) for k, v in pairs]
    apps = {APP_NAMES[m.group(1).lower()] for k, v in pairs if v and (m := UNPACKERR_LINK.match(k))}
    return {"unpackerr": {"variables": any(k.startswith("UN_") and v for k, v in pairs), "apps": sorted(apps)}}


def parse_template(name, data):
    """One Unraid Docker template -> a container, or None if it isn't one."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return None
    if root.tag != "Container":
        return None
    text = lambda tag: (root.findtext(tag) or "").strip()
    mounts, variables, devices, ports = [], [], [], []
    for c in root.findall("Config"):
        kind, target, value = c.get("Type", ""), (c.get("Target") or "").strip(), (c.text or "").strip()
        if kind == "Path" and value and target:
            mounts.append({"host": value, "container": target, "mode": c.get("Mode", "rw")})
        elif kind == "Variable":
            variables.append((target, value))
        elif kind == "Device":
            devices.append(value)
        elif kind == "Port":
            ports.append((value, target, c.get("Mode") or "tcp"))
    # Version 1 templates
    for v in root.findall("Data/Volume"):
        host, target = (v.findtext("HostDir") or "").strip(), (v.findtext("ContainerDir") or "").strip()
        if host and target:
            mounts.append({"host": host, "container": target, "mode": (v.findtext("Mode") or "rw").strip()})
    for v in root.findall("Environment/Variable"):
        variables.append(((v.findtext("Name") or "").strip(), (v.findtext("Value") or "").strip()))
    for p in root.findall("Networking/Publish/Port"):
        ports.append(((p.findtext("HostPort") or "").strip(), (p.findtext("ContainerPort") or "").strip(),
                      (p.findtext("Protocol") or "tcp").strip()))
    container = text("Name") or re.sub(r"^my-|\.xml$", "", name)
    network = text("Network") or text("Networking/Mode")
    joined = re.search(r"--(?:net|network)(?:=|\s+)['\"]?container:([^'\"\s]+)", text("ExtraParams"))
    if joined:
        network = "container:" + joined.group(1)
    kind = network_kind(network)
    return {
        "name": container,
        "source": "template",
        "image": text("Repository"),
        "mounts": mounts,
        "variables": kept_variables(variables),
        **unpackerr_links(container, text("Repository"), variables),
        "custom_network": network.lower() not in BUILT_IN_NETWORKS and not network.startswith("container:"),
        "network": kind,
        "network_of": network.split(":", 1)[1].strip() if kind == "container" else None,
        "ports": published_ports(ports, kind),
        "gpu": gpu_access(devices, text("ExtraParams"), dict(variables)),
        "flags": extra_flags(text("ExtraParams")),
        "privileged": text("Privileged").lower() == "true" or "--privileged" in extra_flags(text("ExtraParams")),
        # Unraid gives every container its own time zone unless the template sets TZ. Only whether the two match is
        # kept (in build_snapshot), never the time zone.
        "_tz": dict(variables).get("TZ") or None,
    }


def extra_flags(extra):
    """The names of the flags in Extra Parameters (--restart, --memory...), never their values, which can hold
    passwords."""
    return sorted(set(re.findall(r"(?:^|\s)(--[a-z][a-z-]*)", extra or "")))[:50]


def network_kind(network):
    """bridge (ports are published on Unraid's address), host (the app uses Unraid's address and its own port),
    own_ip (macvlan or ipvlan, e.g. br0: ports aren't published), container (another container's network) or none.
    Any other name is a network made with docker network create, which is a bridge."""
    network = (network or "").strip().lower()
    if network.startswith(("container:", "service:")):
        return "container"
    if network in ("host", "none"):
        return network
    if re.fullmatch(r"(br|eth|bond|wlan|vhost)\d+(\.\d+)?", network):
        return "own_ip"
    return "bridge"


def published_ports(ports, kind):
    """[(host port, container port, protocol)] -> ["8989/tcp"], the ports a container takes on Unraid's address."""
    if kind not in ("bridge", "host"):
        return []
    out = set()
    for host, target, protocol in ports:
        port = (target if kind == "host" else host) or ""
        protocol = "udp" if str(protocol).lower() == "udp" else "tcp"
        if re.fullmatch(r"\d{1,5}", port.strip()) and 0 < int(port) < 65536:
            out.add(f"{int(port)}/{protocol}")
    return sorted(out, key=lambda p: (int(p.split("/")[0]), p))


def gpu_access(devices, extra, variables, nvidia_runtime=False):
    """Whether a container is given an Intel or AMD GPU (/dev/dri), or an Nvidia one (the Nvidia runtime and
    NVIDIA_VISIBLE_DEVICES). Only these two yes/no answers are kept, not the parameters themselves."""
    extra = extra or ""
    dri = any("/dev/dri" in d for d in devices) or bool(re.search(r"--device[= ]+/dev/dri", extra))
    runtime = nvidia_runtime or bool(re.search(r"--runtime[= ]+nvidia|--gpus[= ]", extra))
    return {"dri": dri, "nvidia": runtime and bool(str(variables.get("NVIDIA_VISIBLE_DEVICES") or "").strip())}


def parse_compose(name, data):
    try:
        doc = yaml.safe_load(data) or {}
    except yaml.YAMLError:
        return []
    containers = []
    for service, spec in (doc.get("services") or {}).items():
        if not isinstance(spec, dict):
            continue
        mounts = []
        for v in spec.get("volumes") or []:
            if isinstance(v, str):
                parts = v.split(":")
                if len(parts) >= 2 and parts[0].startswith("/"):
                    mounts.append({"host": parts[0], "container": parts[1], "mode": parts[2] if len(parts) > 2 else "rw"})
            elif isinstance(v, dict) and str(v.get("source", "")).startswith("/"):
                mounts.append({"host": v["source"], "container": v.get("target", ""),
                               "mode": "ro" if v.get("read_only") else "rw"})
        env = spec.get("environment") or {}
        pairs = env.items() if isinstance(env, dict) else [tuple(str(e).split("=", 1)) if "=" in str(e) else (str(e), None) for e in env]
        pairs = list(pairs)
        reserved = (((spec.get("deploy") or {}).get("resources") or {}).get("reservations") or {}).get("devices") or []
        reserved_nvidia = any(isinstance(d, dict) and d.get("driver") == "nvidia" for d in reserved)
        variables = dict(pairs)
        mode = str(spec.get("network_mode") or "")
        kind = network_kind(mode)
        tz = variables.get("TZ")
        if reserved_nvidia:
            # Compose's own way of giving a container an Nvidia GPU needs no variable
            variables.setdefault("NVIDIA_VISIBLE_DEVICES", "all")
        own_ip = any(network_kind(str(n)) == "own_ip" for n in spec.get("networks") or {})
        containers.append({
            "name": spec.get("container_name") or service,
            "source": "compose",
            "image": str(spec.get("image", "")),
            "mounts": mounts,
            "variables": kept_variables(pairs),
            **unpackerr_links(spec.get("container_name") or service, str(spec.get("image", "")), pairs),
            "custom_network": own_ip,
            "network": "own_ip" if own_ip and kind == "bridge" else kind,
            "network_of": mode.split(":", 1)[1].strip() if kind == "container" else None,
            "ports": [] if own_ip else published_ports(compose_ports(spec.get("ports")), kind),
            "gpu": gpu_access([str(d) for d in spec.get("devices") or []], "", variables,
                              spec.get("runtime") == "nvidia" or reserved_nvidia),
            "privileged": spec.get("privileged") is True,
            # Compose doesn't add Unraid's time zone, so a container without TZ runs on UTC
            "_tz": str(tz) if tz else "UTC",
        })
    return containers


def compose_ports(ports):
    """Compose's ports, short ("8080:80/udp", "127.0.0.1:8080:80") or long syntax, as (host, container, protocol).
    Ports Docker picks itself, and ranges, are left out."""
    out = []
    for p in ports or []:
        if isinstance(p, dict):
            out.append((str(p.get("published") or ""), str(p.get("target") or ""), str(p.get("protocol") or "tcp")))
            continue
        spec, _, protocol = str(p).partition("/")
        parts = spec.rsplit(":", 2)
        if len(parts) >= 2:
            out.append((parts[-2], parts[-1], protocol or "tcp"))
    return out


def parse_cfg(data):
    """Unraid's KEY="value" settings files. An interface's settings in network.cfg, like BRIDGING[0], are read as
    eth0's, with no index."""
    values = {}
    for line in data.decode("utf-8", "replace").splitlines():
        match = re.match(r'^\s*(\w+)(\[0\])?\s*=\s*"?(.*?)"?\s*$', line)
        if match and match.group(1) not in values:
            values[match.group(1)] = match.group(3)
    return values


def parse_ini(data):
    """Files with [sections] (dynamix.cfg, disks.ini) -> {section: {key: value}}."""
    sections, current = {}, None
    for line in data.decode("utf-8", "replace").splitlines():
        header = re.match(r'^\s*\["?([^"\]]+)"?\]\s*$', line)
        if header:
            current = sections.setdefault(header.group(1), {})
            continue
        match = re.match(r'^\s*(\w+)\s*=\s*"?(.*?)"?\s*$', line)
        if match and current is not None:
            current.setdefault(match.group(1), match.group(2))
    return sections


def parse_settings(name, data):
    kind = SETTINGS_FILES[name]
    if kind == "dynamix":
        values = {f"{section}.{k}": v for section, keys in parse_ini(data).items() for k, v in keys.items()}
        values = {**DYNAMIX_DEFAULTS, **values}
    else:
        values = parse_cfg(data)
    return kind, {k: values[k] for k in KEPT_SETTINGS[kind] if k in values}


def parse_disks(data):
    """disks.ini: the array and pool slots, their state, size, free space, errors and temperature. Serial numbers
    and device names are dropped."""
    disks = []
    for section, values in parse_ini(data).items():
        if values.get("type") not in ("Parity", "Data", "Cache", "Flash"):
            continue
        disk = {k: values[k] for k in KEPT_DISK if k in values}
        disk["name"] = disk.get("name") or section
        disk["unmountable"] = values.get("fsStatus", "").lower().startswith("unmountable")
        disks.append(disk)
    return disks


def parse_autostart(data):
    """unraid-autostart: the containers that start with Docker, one per line in the order they start, each with an
    optional wait in seconds."""
    return [line.split()[0] for line in data.decode("utf-8", "replace").splitlines() if line.strip()][:500]


def parse_backup(data):
    """Appdata Backup's config.json: its schedule, destination, whether it backs up the flash drive, and which
    containers it skips. Its scripts and everything else are dropped."""
    import json
    try:
        config = json.loads(data)
    except ValueError:
        return None
    if not isinstance(config, dict):
        return None
    skipped = sorted(name for name, c in (config.get("containerSettings") or {}).items()
                     if isinstance(c, dict) and "yes" in (c.get("skip"), c.get("skipBackup")))
    return {"frequency": str(config.get("backupFrequency") or "disabled"),
            "destination": str(config.get("destination") or ""),
            "flash": str(config.get("flashBackup") or "yes"),
            "skipped": skipped}


def parse_plugin(name, data):
    """An installed plugin: its file name, and the address it was installed from (which is how Community
    Applications' moderation list names it). Its scripts and everything else are dropped."""
    url, versions = "", {}
    try:
        root = ET.fromstring(data)
        if root.tag == "PLUGIN":
            url = (root.get("pluginURL") or "").strip()
            versions = {k: root.get(k) or "" for k in ("min", "max")}
    except ET.ParseError:
        # Some use an entity Python can't expand; the address is still in the DOCTYPE
        match = re.search(rb'<!ENTITY\s+pluginURL\s+"([^"]+)"', data)
        if match:
            url = match.group(1).decode("utf-8", "replace")
        for k in ("min", "max"):
            match = re.search(rb'<PLUGIN[^>]*\s' + k.encode() + rb'="([\d.]+)"', data)
            if match:
                versions[k] = match.group(1).decode()
    if "&" in url or not url.startswith(("http://", "https://")):
        url = ""
    plugin = {"file": name, "url": url}
    # The Unraid versions the plugin is made for, when it says
    for k, v in versions.items():
        if re.fullmatch(r"\d+(\.\d+){0,3}", v.strip()):
            plugin[k] = v.strip()
    return plugin


def parse_hardware(header):
    """lspci -n, as "class:vendor:device" words (e.g. 0300:8086:4680), into a list of devices. Anything else is
    dropped."""
    devices = []
    for word in (header or "").split()[:300]:
        match = re.fullmatch(r"([0-9a-fA-F]{4}):([0-9a-fA-F]{4}):([0-9a-fA-F]{4})", word.strip())
        if match:
            devices.append({"class": match.group(1).lower(), "vendor": match.group(2).lower(), "device": match.group(3).lower()})
    return devices


def same_zone(tz):
    """UTC goes by several names."""
    tz = (tz or "").strip()
    return "UTC" if tz.upper() in ("UTC", "ETC/UTC", "GMT", "ETC/GMT", "UNIVERSAL", "ZULU", "ETC/UCT", "UCT") else tz


def parse_version(text):
    match = re.search(r"\d+\.\d+(\.\d+)?(-[\w.]+)?", text or "")
    return match.group(0) if match else None


def parse_share(name, data):
    values = parse_cfg(data)
    keep = ("shareUseCache", "shareCachePool", "shareCachePool2", "shareAllocator", "shareSplitLevel", "shareFloor",
            "shareExport", "shareSecurity")
    return {"name": name[:-4], **{k: values[k] for k in keep if k in values}}


def parse_size(text):
    """Docker's sizes, such as 1.2GB or 300kB, in bytes."""
    m = re.match(r"\s*([\d.]+)\s*([kKMGT]?)B", text or "")
    if not m:
        return 0
    return int(float(m.group(1)) * 1000 ** " KMGT".index(m.group(2).upper() or " "))


def parse_docker_df(header):
    """docker system df's Type|Reclaimable lines, joined with ;. Only the unused images and volumes are kept."""
    out = {}
    for part in (header or "").split(";"):
        kind, _, size = part.partition("|")
        key = {"Images": "images", "Local Volumes": "volumes"}.get(kind.strip())
        if key:
            out[key] = parse_size(size)
    return out or None


def parse_host(host):
    """What the terminal command adds about the server itself: the containers Docker has (space-separated), the
    folders in appdata (separated by /, which can't be in a name) and docker system df."""
    host = host or {}
    installed = (host.get("containers") or "").split()
    appdata = sorted({n.strip() for n in (host.get("appdata") or "").split("/") if n.strip()})[:MAX_APPDATA]
    return {"installed": installed or None, "appdata": appdata if host.get("appdata") is not None else None,
            "docker_unused": parse_docker_df(host.get("docker"))}


def build_snapshot(raw, hardware=None, version=None, host=None):
    containers, seen = [], set()
    for name, data in raw["templates"]:
        c = parse_template(name, data)
        if c and c["name"] not in seen:
            seen.add(c["name"])
            containers.append(c)
    for name, data in raw["compose"]:
        for c in parse_compose(name, data):
            if c["name"] not in seen:
                seen.add(c["name"])
                containers.append(c)
    shares = [parse_share(n, d) for n, d in raw["shares"]]
    settings = dict(parse_settings(n, d) for n, d in raw.get("settings", []))
    plugins = sorted((parse_plugin(n, d) for n, d in raw.get("plugins", [])), key=lambda p: p["file"])
    disks = [d for _, data in raw.get("disks", [])[:1] for d in parse_disks(data)]
    autostart = [parse_autostart(data) for _, data in raw.get("autostart", [])[:1]]
    # The beta plugin's settings, if both are there, are the ones in use only when the beta is installed
    backups = {folder: parse_backup(data) for folder, data in raw.get("backup", [])}
    installed_files = {p["file"] for p in plugins}
    backup = next((backups[f] for f in BACKUP_FOLDERS[::-1] if backups.get(f) and f + ".plg" in installed_files),
                  None) or next((b for b in backups.values() if b), None)
    if not containers and not shares and not settings and not plugins and not disks:
        raise UploadError("No Docker templates, compose files or share settings were found in what you uploaded")
    server_tz = next((parse_cfg(d).get("timeZone") for n, d in raw.get("settings", []) if n == "ident.cfg"), None)
    for c in containers:
        tz = c.pop("_tz", None)
        # Only whether it matches is kept, not the time zone
        if server_tz and (tz or c["source"] == "compose"):
            c["tz_differs"] = same_zone(tz) != same_zone(server_tz)
    host = parse_host(host)
    unused_templates = []
    if host["installed"]:
        # Unraid keeps the template of every container you've ever installed
        installed = set(host["installed"])
        unused_templates = sorted((c["name"] for c in containers if c["source"] == "template" and c["name"] not in installed),
                                  key=str.lower)
        containers = [c for c in containers if c["source"] != "template" or c["name"] in installed]
    snap = {"containers": sorted(containers, key=lambda c: c["name"].lower()),
            "shares": sorted(shares, key=lambda s: s["name"].lower()),
            "settings": settings}
    # Left out when they weren't sent, so the checks that need them know not to guess
    if plugins:
        snap["plugins"] = plugins
    if disks:
        snap["disks"] = disks
    if autostart:
        snap["autostart"] = autostart[0]
    if backup:
        snap["backup"] = backup
    if hardware is not None:
        snap["hardware"] = parse_hardware(hardware)
    if parse_version(version):
        snap["unraid_version"] = parse_version(version)
    if host["installed"]:
        snap["installed"] = sorted(set(host["installed"]), key=str.lower)
        snap["unused_templates"] = unused_templates
    if host["appdata"] is not None:
        snap["appdata"] = host["appdata"]
    if host["docker_unused"]:
        snap["docker_unused"] = host["docker_unused"]
    return snap
