"""Leftovers from removed containers: appdata folders, templates, and Docker's unused images and volumes."""

from checks import TIP, finding, plural
from checks.unraid.common import APPDATA, AREA, DOCKER_UNUSED_BYTES, clean


def size_text(n):
    for unit in ("TB", "GB", "MB"):
        if n >= 1000 ** " KMGT".index(unit[0]):
            return f"{n / 1000 ** ' KMGT'.index(unit[0]):.1f} {unit}"
    return f"{n} bytes"


def unused_appdata(appdata, containers, installed=()):
    """Folders in appdata that no container maps, and that aren't named after an installed one (which may have no
    template). None if a container maps the whole of appdata, since then every folder looks used."""
    used = {n.lower() for n in [c["name"] for c in containers] + list(installed)}
    for c in containers:
        for m in c["mounts"]:
            match = APPDATA.match(clean(m["host"]))
            if match and not match.group(1):
                return None
            if match:
                used.add(match.group(1).lower())
    return [n for n in appdata if n.lower() not in used]


def check_cleanup(snapshot):
    """Leftovers from removed containers: appdata folders, templates, and Docker's unused images and volumes."""
    findings = []
    containers = snapshot["containers"]
    unused = unused_appdata(snapshot.get("appdata") or [], containers, snapshot.get("installed") or ())
    if unused:
        findings.append(finding(
            "appdata-unused", AREA, TIP, "Unraid",
            f"{plural(len(unused), 'appdata folder doesn', 'appdata folders don')}'t belong to any container",
            "No installed container maps " + ("this folder" if len(unused) == 1 else "these folders") + ", so they're "
            "probably left over from containers you've removed. They take up space on your cache"
            + (", and Appdata Backup still backs them up." if snapshot.get("backup") else "."),
            steps=["Check each one first. A folder can belong to a plugin, or to a compose container that maps it by "
                   "a relative path.",
                   "Move them out rather than deleting them straight away. In Unraid's terminal, for each one, run: "
                   "mkdir -p /mnt/user/appdata-removed && mv \"/mnt/user/appdata/NAME\" /mnt/user/appdata-removed/",
                   "Once everything has worked for a week or two, delete /mnt/user/appdata-removed."],
            items=unused))
    templates = snapshot.get("unused_templates") or []
    if templates:
        findings.append(finding(
            "templates-unused", AREA, TIP, "Unraid",
            f"Unraid still has templates for {plural(len(templates), 'container')} you've removed",
            "Unraid keeps the template of every container you've installed, so you can reinstall it with the same "
            "settings. Setuparr leaves these out of its checks, but they fill the template list in Add Container.",
            steps=["In Unraid, go to Apps > Previous Apps and remove the ones you won't reinstall."],
            items=templates))
    docker = snapshot.get("docker_unused") or {}
    images, volumes = docker.get("images", 0), docker.get("volumes", 0)
    if images + volumes >= DOCKER_UNUSED_BYTES:
        steps = []
        if images:
            steps.append("In Unraid's terminal, run docker image prune -a to delete the images no container uses. "
                         "Images of stopped containers are kept.")
        if volumes:
            steps.append("Run docker volume prune to delete the volumes no container uses.")
        findings.append(finding(
            "docker-unused", AREA, TIP, "Unraid", f"Docker is keeping {size_text(images + volumes)} it doesn't use",
            "These are old versions left behind by updates and the images and volumes of containers you've removed"
            + (f" ({size_text(images)} of images, {size_text(volumes)} of volumes)" if images and volumes else "")
            + ". They fill docker.img or the Docker folder, and when that's full, containers stop.",
            steps=steps))
    return findings
