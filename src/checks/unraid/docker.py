"""Ports, start order, Docker's logs and Extra Parameters."""

from checks import PROBLEM, TIP, WARNING, finding, plural
from checks.unraid.common import AREA, GUIDE, UNRAID_DOCS

# Ports, start order and Docker's logs


def check_ports(containers, ident):
    """Two containers on the same host port, or one on the port Unraid's web UI uses: Docker won't start the second."""
    ident = ident or {}
    ui = {f"{ident.get('PORT') or '80'}/tcp": "Unraid's web UI"}
    if ident.get("USE_SSL") in ("yes", "auto"):
        ui[f"{ident.get('PORTSSL') or '443'}/tcp"] = "Unraid's web UI (HTTPS)"
    by_port = {}
    for c in containers:
        for port in c.get("ports") or []:
            by_port.setdefault(port, []).append(c["name"])
    findings = []
    for port, names in sorted(by_port.items(), key=lambda p: int(p[0].split("/")[0])):
        number = port.split("/")[0]
        if port in ui:
            findings.append(finding(
                f"port-ui|{port}", AREA, PROBLEM, "Unraid",
                f"{' and '.join(sorted(names))} {'uses' if len(names) == 1 else 'use'} port {number}, which {ui[port]} needs",
                f"Unraid's web UI is on port {number}, so Docker can't give it to a container too: the container won't "
                "start, or if it starts first, you can't open Unraid's web UI.",
                steps=[f"Edit {names[0]} and change the host port {number} to a free one, e.g. 8{number.zfill(3)}. The "
                       "port inside the container (Container Port) stays the same."],
                items=sorted(names)))
        elif len(set(names)) > 1:
            findings.append(finding(
                f"port|{port}", AREA, WARNING, "Unraid",
                f"{plural(len(set(names)), 'container')} want port {number}",
                f"{', '.join(sorted(set(names)))} are all mapped to port {number} on Unraid. Only one container can "
                "have a port, so whichever starts second won't start. If one of them is an old template you don't "
                "use, untick it on the Unraid page.",
                steps=["Edit all but one of them and change the host port to a free one. The port inside the container "
                       "(Container Port) stays the same, and anything that reaches the app at that port needs the new one."],
                items=sorted(set(names))))
    return findings


def check_start_order(containers, autostart):
    """Containers that use another container's network (e.g. qBittorrent through Gluetun) need it running first,
    and the media apps should start by themselves after a reboot."""
    if not autostart:
        return []
    order = {name: i for i, name in enumerate(autostart)}
    findings = []
    for c in containers:
        other = c.get("network_of")
        if not other or c["source"] != "template" or c["name"] not in order:
            continue
        if other not in order:
            findings.append(finding(
                f"start-network|{c['name']}", AREA, PROBLEM, "Unraid",
                f"{c['name']} starts by itself, but {other}, whose network it uses, doesn't",
                f"{c['name']} has no network of its own: it goes through {other}'s. After a reboot {other} isn't "
                f"started, so {c['name']} fails to start too.",
                steps=[f"On the Docker page, turn on Autostart for {other}, and drag it above {c['name']}."],
                items=[c["name"], other]))
        elif order[other] > order[c["name"]]:
            findings.append(finding(
                f"start-order|{c['name']}", AREA, PROBLEM, "Unraid",
                f"{c['name']} starts before {other}, whose network it uses",
                f"{c['name']} goes through {other}'s network, but Unraid starts it first, so after a reboot it fails "
                f"to start, or starts with no network.",
                steps=[f"On the Docker page, unlock the order (the padlock at the top right) and drag {other} above "
                       f"{c['name']}.",
                       f"Then give {other} a wait of 10 seconds or so in its Autostart setting, so it's connected before "
                       f"{c['name']} starts."],
                items=[f"{order[c['name']] + 1}. {c['name']}", f"{order[other] + 1}. {other}"]))

    left_out = sorted(c["name"] for c in containers
                      if c.get("role") and c["source"] == "template" and c["name"] not in order)
    if left_out:
        findings.append(finding(
            "autostart", AREA, TIP, "Unraid",
            f"{plural(len(left_out), 'media container')} "
            + ("doesn't start by itself" if len(left_out) == 1 else "don't start by themselves"),
            "Autostart is off for the containers below, so after a reboot or an Unraid update they stay stopped until "
            "you start them. If one is an old template you don't use, untick it on the Unraid page instead.",
            steps=["On the Docker page, turn on Autostart for each container below."],
            items=left_out))
    return findings


def check_docker_logs(docker):
    if not docker or docker.get("DOCKER_ENABLED") == "no" or docker.get("DOCKER_LOG_ROTATION") != "no":
        return []
    return [finding(
        "docker-logs", AREA, WARNING, "Unraid", "Docker's log rotation is turned off",
        "Each container's log then grows for ever. A chatty container can fill docker.img or your cache pool, and "
        "when that's full, containers stop working.",
        steps=["Stop Docker in Settings > Docker (Enable Docker: No).",
               "Set Docker LOG rotation to Enabled (Unraid's default keeps one 50 MB file per container), then start "
               "Docker again."],
        link=UNRAID_DOCS)]


def check_extra_parameters(containers):
    findings = []
    restart = sorted(c["name"] for c in containers if "--restart" in (c.get("flags") or []))
    if restart:
        findings.append(finding(
            "restart", AREA, WARNING, "Unraid",
            f"{plural(len(restart), 'container')} {'uses' if len(restart) == 1 else 'use'} Docker's --restart instead of "
            "Unraid's Autostart",
            "A --restart policy in Extra Parameters makes Docker start the container as soon as Docker starts, before "
            "Unraid's own Autostart. It ignores your start order and wait times, so a container that goes through a "
            "VPN container can start before it, and it starts again even after you stop it for maintenance.",
            steps=["Edit each container below in Advanced View, remove --restart=... from Extra Parameters, and turn on "
                   "Autostart on the Docker page instead."],
            items=restart, link=GUIDE))
    for c in containers:
        if not c.get("privileged"):
            continue
        media = bool(c.get("role"))
        findings.append(finding(
            f"privileged|{c['name']}", AREA, WARNING if media else TIP, "Unraid", f"{c['name']} runs as Privileged",
            f"Privileged gives {c['name']} full control of Unraid: every disk, device and kernel setting. If the app "
            "is ever compromised, so is the server. "
            + ("Media apps never need it." if media else
               "Few containers need it; most only need one device or capability."),
            steps=[f"Edit {c['name']}, switch Privileged off (or remove --privileged from Extra Parameters).",
                   "If it then stops working, give it only what it needs, e.g. --device=/dev/dri for a GPU, or "
                   "--cap-add=NET_ADMIN and --device=/dev/net/tun for a VPN. Setuparr's Guides page lists these."],
            link=GUIDE))
    return findings
