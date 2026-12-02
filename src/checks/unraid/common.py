"""Shared settings, links and small helpers for the Unraid checks: what a container is, and where a folder is."""

import posixpath
import re

AREA = "unraid"
KEPT_VARIABLES = {"PUID", "PGID", "UMASK", "UMASK_SET"}
# The only settings kept from Unraid's own settings files
KEPT_SETTINGS = {
    "docker": ("DOCKER_ENABLED", "DOCKER_IMAGE_TYPE", "DOCKER_IMAGE_FILE", "DOCKER_NETWORK_TYPE", "DOCKER_LOG_ROTATION"),
    "share": ("shareUserExclusive", "fuse_useino", "shareMoverSchedule"),
    "network": ("BRIDGING", "USE_DHCP"),
    "ident": ("USE_NTP", "USE_SSL", "PORT", "PORTSSL", "USE_TELNET"),
    "disk": ("spindownDelay", "startArray"),
    "ups": ("SERVICE",),
    # dynamix.cfg has sections; its email settings are never kept
    "dynamix": ("parity.mode", "notify.alert", "notify.warning"),
}
SETTINGS_FILES = {"docker.cfg": "docker", "share.cfg": "share", "network.cfg": "network", "ident.cfg": "ident",
                  "dynamix.cfg": "dynamix", "disk.cfg": "disk", "dynamix.apcupsd.cfg": "ups"}
# Unraid's own defaults for the dynamix.cfg settings above, used when they aren't in the file
DYNAMIX_DEFAULTS = {"parity.mode": "0", "notify.alert": "1", "notify.warning": "1"}
# What's kept of each disk in disks.ini: no serial numbers (id) or device names
KEPT_DISK = ("name", "type", "status", "fsSize", "fsFree", "numErrors", "temp")
# A disk this hot (°C) wears out faster. Pools are often NVMe, which runs hotter
HOT_DISK = {"Parity": 50, "Data": 50, "Cache": 70}
# Folders on the server that live in RAM
RAM_FOLDERS = ("/tmp", "/dev/shm")
BACKUP_FOLDERS = ("appdata.backup", "appdata.backup.beta")
MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 50 * 1024 * 1024
MAX_FILES = 5000
MAX_APPDATA = 1000
# The cleanup finding for Docker's unused images and volumes only shows from this size
DOCKER_UNUSED_BYTES = 1024 ** 3
APPDATA = re.compile(r"^/mnt/[^/]+/appdata(?:/([^/]+))?")
COMPOSE_NAMES = {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}

# What a container is, from its image name
ROLES = [
    ("arr", ("sonarr", "radarr", "lidarr", "readarr", "whisparr")),
    ("client", ("qbittorrent", "deluge", "transmission", "rtorrent", "rutorrent", "sabnzbd", "nzbget", "rdtclient")),
    ("server", ("jellyfin", "plex", "emby")),
]
APP_NAMES = {
    "sonarr": "Sonarr", "radarr": "Radarr", "lidarr": "Lidarr", "readarr": "Readarr", "whisparr": "Whisparr",
    "qbittorrent": "qBittorrent", "deluge": "Deluge", "transmission": "Transmission", "rtorrent": "rTorrent",
    "rutorrent": "rTorrent", "sabnzbd": "SABnzbd", "nzbget": "NZBGet", "rdtclient": "RDTClient",
    "jellyfin": "Jellyfin", "plex": "Plex", "emby": "Emby",
}
# Top-level folders under /mnt that aren't pools
NOT_POOLS = {"user", "user0", "remotes", "disks", "addons", "rootshare"}
# Docker networks that aren't custom (macvlan or ipvlan) ones
BUILT_IN_NETWORKS = {"", "bridge", "host", "none"}

UNRAID_EXCLUSIVE = "https://unraid.net/blog/6-12-0-stable"
UNRAID_MACVLAN = "https://docs.unraid.net/unraid-os/release-notes/6.12.4/"
# Setuparr's own Extra Parameters guide
GUIDE = "#/guides"
UNRAID_DOCS = "https://docs.unraid.net/unraid-os/manual/"
UNRAID_PARITY = "https://docs.unraid.net/unraid-os/manual/storage-management/#parity-checks"
UNRAID_NOTIFY = "https://docs.unraid.net/unraid-os/manual/additional-settings/#notification-settings"
UNRAID_MOVER = "https://docs.unraid.net/unraid-os/manual/shares/user-shares/#minimum-free-space"
APPDATA_BACKUP = "https://forums.unraid.net/topic/137710-plugin-appdatabackup/"
REALTEK_PLUGIN = "https://forums.unraid.net/topic/141349-plugin-realtek-r8125-r8168-and-r81526-drivers/"
NVIDIA_PLUGIN = "https://forums.unraid.net/topic/98978-plugin-nvidia-driver/"
LSIO_GPU = "https://docs.linuxserver.io/images/docker-plex/#hardware-acceleration"
# Community Applications' moderation list: the deprecated and blacklisted plugins and containers that Fix Common
# Problems warns about too
MODERATION_URL = "https://raw.githubusercontent.com/Squidly271/Community-Applications-Moderators/master/Moderation.json"


class UploadError(ValueError):
    pass


def version_tuple(version):
    return tuple(int(n) for n in re.findall(r"\d+", (version or "").split("-")[0])[:3])


# Working out what's what


def role(container):
    # lscr.io/linuxserver/sonarr:latest -> sonarr
    image = container["image"].lower().split("@")[0].rsplit("/", 1)[-1].split(":")[0]
    name = f"{image} {container['name'].lower()}"
    for kind, apps in ROLES:
        for app in apps:
            if app in name:
                return kind, APP_NAMES[app]
    return None, None


# Containers that keep Sonarr and Radarr's profiles, custom formats, quality sizes and naming in line with TRaSH
SYNC_TOOLS = (("recyclarr", "Recyclarr"), ("configarr", "Configarr"), ("notifiarr", "Notifiarr"))


def sync_tool(snapshot):
    """The name of the TRaSH sync tool running on this server (Recyclarr, Configarr or Notifiarr), or None."""
    if not snapshot:
        return None
    ignored = set(snapshot.get("ignored", []))
    for c in snapshot.get("containers") or []:
        if c["name"] in ignored:
            continue
        image = c["image"].lower().split("@")[0].rsplit("/", 1)[-1].split(":")[0]
        for key, name in SYNC_TOOLS:
            if key in f"{image} {c['name'].lower()}":
                return name
    return None


def clean(path):
    path = posixpath.normpath(path.strip())
    return "/" if path == "/" else path.rstrip("/")


def inside(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def data_mounts(container):
    """Folder mappings that hold media or downloads, rather than the app's own config."""
    out = []
    for m in container["mounts"]:
        host, target = clean(m["host"]), clean(m["container"])
        if not host.startswith("/mnt/") or "/appdata" in host or target in ("/config", "/transcode", "/tmp"):
            continue
        if host.split("/")[2] in ("user", "user0") and len(host.split("/")) > 3 and host.split("/")[3] == "system":
            continue
        out.append({"host": host, "container": target})
    return out


def location(host):
    """("user" or "disk", share name) for a host path under /mnt."""
    parts = host.split("/")
    if len(parts) < 4:
        return None
    top, share = parts[2], parts[3]
    if top in ("user", "user0"):
        return "user", share
    if re.match(r"disk\d+$", top) or top not in NOT_POOLS:
        return "disk", share
    return None


def as_seen_by(mounts, host):
    """The path a container sees host at, or None if it can't see it."""
    best = None
    for m in mounts:
        if inside(host, m["host"]) and (best is None or len(m["host"]) > len(best["host"])):
            best = m
    if best is None:
        return None
    return clean(best["container"] + host[len(best["host"]):])


# Unraid's own settings


def share_of(path):
    """("user", share), ("disk", share) or ("array", share) for a host path, or None."""
    parts = clean(path).split("/")
    if len(parts) < 4 or parts[1] != "mnt":
        return None
    if parts[2] in ("user", "user0"):
        return "user", parts[3]
    if re.match(r"disk\d+$", parts[2]):
        return "array", parts[3]
    if parts[2] not in NOT_POOLS:
        return "disk", parts[3]
    return None


def plain(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text or "")).strip()


def image_names(image):
    """The names Community Applications might list an image under."""
    image = image.lower().split("@")[0]
    for prefix in ("docker.io/", "index.docker.io/", "registry.hub.docker.com/"):
        if image.startswith(prefix):
            image = image[len(prefix):]
    image = image.removeprefix("library/")
    names = {image}
    if ":" in image.rsplit("/", 1)[-1]:
        names.add(image.rsplit(":", 1)[0])
    else:
        names.add(image + ":latest")
    return names


def installed(plugins, *files):
    return any(p["file"] in files for p in plugins or [])
