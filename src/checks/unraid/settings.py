"""Unraid's own share and Docker settings: exclusive shares, hardlink support, Docker's storage, macvlan."""

from checks import PROBLEM, TIP, TRASH_UNRAID, WARNING, finding
from checks.unraid.common import AREA, UNRAID_EXCLUSIVE, UNRAID_MACVLAN, share_of, version_tuple


def check_hardlink_support(share_settings, arrs):
    if not arrs or (share_settings or {}).get("fuse_useino") != "no":
        return []
    return [finding(
        "tunable-hardlinks", AREA, PROBLEM, "Unraid",
        "Unraid's hard link support is turned off",
        "With Tunable (support Hard Links) set to No, Unraid's user shares can't make hardlinks, so Sonarr and Radarr "
        "copy every download even when your folders are laid out the TRaSH way. The TRaSH guide's first step is turning "
        "it on.",
        steps=["Stop the array, then in Settings > Global Share Settings set Tunable (support Hard Links) to Yes.",
               "Start the array again."],
        link=TRASH_UNRAID)]


def check_exclusive(share_settings, shares, containers):
    """appdata and system bypass Unraid's FUSE layer only as exclusive shares (Unraid 6.12 and later)."""
    if share_settings is None or "shareUserExclusive" not in share_settings:
        return []
    by_name = {s["name"]: s for s in shares}
    through_fuse = {}
    for c in containers:
        for m in c["mounts"]:
            where = share_of(m["host"])
            if where and where[0] == "user" and where[1] in ("appdata", "system"):
                through_fuse.setdefault(where[1], []).append(c["name"])
    findings = []
    for name, users in sorted(through_fuse.items()):
        share = by_name.get(name)
        if not share or share.get("shareUseCache") != "only":
            continue  # check_shares already says when it can end up on the array
        if share_settings["shareUserExclusive"] != "yes":
            findings.append(finding(
                f"exclusive|{name}", AREA, TIP, "Unraid",
                f"The {name} share goes through Unraid's slower FUSE layer",
                f"Containers reach {name} through /mnt/user, which goes through Unraid's FUSE layer (shfs) and slows "
                "down databases. Since Unraid 6.12, a share that lives only on a pool can be an exclusive share instead: "
                "/mnt/user then points straight at the pool, with no change to your container paths.",
                steps=["Stop the array, then in Settings > Global Share Settings set Permit exclusive shares to Yes.",
                       f"Start the array. Shares > {name} should now say Exclusive access: Yes. If it doesn't, the share "
                       "also has files on another disk or pool, or is exported over NFS."],
                items=sorted(set(users)), link=UNRAID_EXCLUSIVE))
    return findings


def check_docker_storage(docker, share_settings, shares):
    """Where Docker keeps its image or folder, following Unraid's own help text on Settings > Docker."""
    if not docker or docker.get("DOCKER_ENABLED") == "no" or not docker.get("DOCKER_IMAGE_FILE"):
        return []
    path = docker["DOCKER_IMAGE_FILE"]
    folder = docker.get("DOCKER_IMAGE_TYPE") == "folder"
    what = "Docker's folder" if folder else "Docker's image file (docker.img)"
    where = share_of(path)
    if not where:
        return []
    kind, name = where
    share = {s["name"]: s for s in shares}.get(name, {})
    if kind == "array" or (kind == "user" and share.get("shareUseCache") in ("yes", "no") and name != "system"):
        return [finding(
            "docker-storage", AREA, WARNING, "Unraid",
            f"{what} can end up on the array",
            f"{what} is at {path}, which can sit on the array's hard drives. Every container then runs from them: "
            "slower, and the drives never spin down. Unraid recommends keeping it on a pool, ideally an SSD.",
            steps=["Stop Docker in Settings > Docker (Enable Docker: No).",
                   f"Move it to a pool-only share, e.g. {'/mnt/user/system/docker/' if folder else '/mnt/user/system/docker/docker.img'}, "
                   "set the new location there, then start Docker again."],
            items=[path])]
    exclusive = (share_settings or {}).get("shareUserExclusive")
    if folder and kind == "user" and share.get("shareUseCache") == "only" and exclusive == "no":
        return [finding(
            "docker-folder-fuse", AREA, WARNING, "Unraid",
            "Docker's folder goes through Unraid's FUSE layer",
            f"Docker keeps its files as a folder at {path}, and through /mnt/user that goes through Unraid's FUSE layer "
            "(shfs), which is slow and can cause problems with Docker's own storage driver.",
            steps=["Stop the array, then in Settings > Global Share Settings set Permit exclusive shares to Yes, so "
                   f"/mnt/user/{name} points straight at the pool.",
                   f"Or stop Docker and point it at the pool path instead, e.g. /mnt/{share.get('shareCachePool') or 'cache'}"
                   f"{path[len('/mnt/user'):]}."],
            items=[path], link=UNRAID_EXCLUSIVE)]
    return []


def check_macvlan(docker, network, containers, version):
    """macvlan custom networks with bridging on caused crashes (call traces) on Unraid 6.12.10 and earlier."""
    if not docker or not network or not version or version_tuple(version) > (6, 12, 10):
        return []
    on_custom = sorted(c["name"] for c in containers if c.get("custom_network"))
    macvlan = docker.get("DOCKER_NETWORK_TYPE") != "1"
    if not on_custom or not macvlan or network.get("BRIDGING") != "yes":
        return []
    steps = ["Stop Docker in Settings > Docker, then set Docker custom network type to ipvlan.",
             "If your router needs each container to have its own MAC address (ipvlan shares one), instead set Enable "
             "Bridging to No in Settings > Network Settings > eth0, and Host access to custom networks to Enabled in "
             "Settings > Docker."]
    if version_tuple(version) < (6, 12, 4):
        steps = steps[:1] + ["Or update Unraid to 6.12.4 or later, which can run macvlan with bridging off."]
    return [finding(
        "macvlan", AREA, WARNING, "Unraid",
        "Containers with their own IP address can crash this Unraid version",
        f"Unraid {version} uses macvlan for custom Docker networks with bridging on. Unraid's release notes say this "
        "combination causes \"macvlan call traces\", which can freeze or crash the server.",
        steps=steps, items=on_custom, link=UNRAID_MACVLAN)]
