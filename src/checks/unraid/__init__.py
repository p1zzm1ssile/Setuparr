"""Reading Unraid's Docker templates and share settings, and checking them.

Setuparr never looks around the server itself. It reads only the files it's
given: the Docker templates (/boot/config/plugins/dockerMan/templates-user),
the share settings (/boot/config/shares), Compose Manager's compose files,
Unraid's Docker, share, network, identification and display settings
(/boot/config/docker.cfg, share.cfg, network.cfg, ident.cfg and
plugins/dynamix/dynamix.cfg), the installed plugins (/boot/config/plugins/*.plg)
and Appdata Backup's settings. The terminal command also sends the Unraid
version, the PCI IDs of the server's devices (lspci -n), the state of the disks
(/var/local/emhttp/disks.ini) and the order containers start in
(/var/lib/docker/unraid-autostart), the names of the containers Docker has
(installed ones), the names of the folders in appdata, and how much space
Docker's unused images and volumes take.

Those files can hold VPN passwords, API keys and other personal details, so
they're read in memory and only what the checks need is kept: each container's
name, image, folder mappings and host ports, its PUID, PGID and UMASK, whether
it's given a GPU or a custom network, which container's network it uses, and
whether its time zone matches Unraid's; the few Unraid settings the checks below
look at (never IP addresses, server names, email settings or time zones); each
disk's slot name, state, size, free space, errors and temperature (never serial
numbers or device names); each plugin's file name, where it came from and the
Unraid versions it's made for; and Appdata Backup's schedule, destination and
skipped containers; the names of appdata folders and installed containers; and
the size of Docker's unused images and volumes. Nothing else is stored: not passwords, keys, other
variables, network names or time zones.
"""

from checks.unraid.backups import check_backup, check_mover
from checks.unraid.cleanup import check_cleanup

# Used by the other checks, the runner and the web UI
from checks.unraid.common import (  # noqa: F401
    GUIDE,
    MODERATION_URL,
    UploadError,
    as_seen_by,
    clean,
    data_mounts,
    inside,
    location,
    role,
    sync_tool,
)
from checks.unraid.containers import check_downloads, check_ids, check_mixed_paths, check_shares
from checks.unraid.disks import check_alerts, check_disks, check_parity_schedule, check_smb, check_time
from checks.unraid.docker import check_docker_logs, check_extra_parameters, check_ports, check_start_order
from checks.unraid.parse import build_snapshot, parse_size, read_upload  # noqa: F401
from checks.unraid.plugins import check_hardware, check_moderation, check_plugin_versions, check_recommended_plugins
from checks.unraid.server import check_disk_temps, check_ram_transcoding, check_server, check_unpackerr
from checks.unraid.settings import check_docker_storage, check_exclusive, check_hardlink_support, check_macvlan

# The checks


def check(snapshot, moderation=None):
    """moderation: Community Applications' moderation list, or None if it couldn't be downloaded."""
    containers = [c for c in snapshot["containers"] if c["name"] not in set(snapshot.get("ignored", []))]
    for c in containers:
        c["role"], c["app"] = role(c)
        c["data"] = data_mounts(c)
    arrs = [c for c in containers if c["role"] == "arr"]
    clients = [c for c in containers if c["role"] == "client"]
    findings = []
    findings += check_downloads(arrs, clients)
    findings += check_mixed_paths(containers)
    findings += check_ids(arrs + clients + [c for c in containers if c["role"] == "server"])
    findings += check_shares(snapshot["shares"], arrs + clients)
    settings = snapshot.get("settings") or {}
    findings += check_hardlink_support(settings.get("share"), arrs)
    findings += check_exclusive(settings.get("share"), snapshot["shares"], containers)
    findings += check_docker_storage(settings.get("docker"), settings.get("share"), snapshot["shares"])
    findings += check_macvlan(settings.get("docker"), settings.get("network"), containers, snapshot.get("unraid_version"))
    findings += check_moderation(snapshot.get("plugins"), containers, moderation)
    findings += check_recommended_plugins(snapshot.get("plugins"))
    findings += check_hardware(snapshot.get("hardware"), snapshot.get("plugins"),
                               [c for c in containers if c["role"] == "server"], containers)
    findings += check_plugin_versions(snapshot.get("plugins"), snapshot.get("unraid_version"))
    findings += check_ports(containers, settings.get("ident"))
    findings += check_start_order(containers, snapshot.get("autostart"))
    findings += check_docker_logs(settings.get("docker"))
    findings += check_extra_parameters(containers)
    findings += check_disks(snapshot.get("disks"))
    findings += check_parity_schedule(snapshot.get("disks"), settings.get("dynamix"))
    findings += check_alerts(settings.get("dynamix"))
    findings += check_time(settings.get("ident"), containers)
    findings += check_smb(snapshot["shares"])
    findings += check_mover(settings.get("share"), snapshot["shares"], arrs + clients, snapshot.get("disks"))
    findings += check_backup(snapshot.get("backup"), snapshot.get("plugins"), snapshot["shares"], containers)
    findings += check_cleanup(snapshot)
    findings += check_disk_temps(snapshot.get("disks"))
    findings += check_server(settings, snapshot.get("plugins"))
    findings += check_ram_transcoding([c for c in containers if c["role"] == "server"])
    findings += check_unpackerr(containers)
    return sent(snapshot, findings)


def sent(snapshot, findings):
    """Mark findings that come from the Unraid settings with when they were sent, since they don't change until
    the settings are sent again."""
    for f in findings:
        f["unraid_sent"] = snapshot.get("imported_at")
    return findings


def summary(snapshot):
    """What was found in the upload, for the Unraid page."""
    ignored = set(snapshot.get("ignored", []))
    out = []
    for c in snapshot["containers"]:
        kind, app = role(c)
        out.append({"name": c["name"], "image": c["image"], "role": kind, "app": app, "ignored": c["name"] in ignored,
                    "mounts": [f"{m['host']} → {m['container']}" for m in c["mounts"]]})
    return {"containers": out, "shares": [s["name"] for s in snapshot["shares"]], "imported_at": snapshot.get("imported_at"),
            "settings": sorted(f"{k}.cfg" for k in snapshot.get("settings") or {}),
            "plugins": [p["file"] for p in snapshot.get("plugins") or []],
            "hardware": len(snapshot["hardware"]) if "hardware" in snapshot else None,
            "disks": len(snapshot["disks"]) if "disks" in snapshot else None,
            "autostart": len(snapshot["autostart"]) if "autostart" in snapshot else None,
            "backup": "backup" in snapshot,
            "unraid_version": snapshot.get("unraid_version"),
            "unused_templates": len(snapshot["unused_templates"]) if "unused_templates" in snapshot else None,
            "appdata": len(snapshot["appdata"]) if "appdata" in snapshot else None}
