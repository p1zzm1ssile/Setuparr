"""Plugins and drivers: deprecated ones, recommended ones, versions, and hardware without its driver."""

from checks import PROBLEM, TIP, WARNING, finding, plural
from checks.unraid.common import (
    AREA,
    LSIO_GPU,
    NVIDIA_PLUGIN,
    REALTEK_PLUGIN,
    image_names,
    installed,
    plain,
    version_tuple,
)


def check_moderation(plugins, containers, moderation):
    if not moderation:
        return []
    listed = {k.lower(): v for k, v in moderation.items() if isinstance(v, dict) and (v.get("Blacklist") or v.get("Deprecated"))}
    found = []
    for p in plugins or []:
        if p["url"] and p["url"].lower() in listed:
            found.append(("plugin", p["file"], p["file"], listed[p["url"].lower()]))
    for c in containers:
        entry = next((listed[n] for n in sorted(image_names(c["image"])) if n in listed), None)
        if entry:
            found.append(("container", c["name"], c["image"], entry))
    findings = []
    for kind, name, what, entry in found:
        blacklisted = bool(entry.get("Blacklist"))
        reason = plain(entry.get("ModeratorComment")) or ("It's no longer maintained." if not blacklisted else "")
        findings.append(finding(
            f"moderation|{kind}|{name}", AREA, PROBLEM if blacklisted else WARNING, "Unraid",
            f"The {name} {kind} is {'blacklisted' if blacklisted else 'deprecated'} in Community Applications",
            f"Community Applications' moderators have {'blacklisted' if blacklisted else 'deprecated'} {what}. "
            f"{reason}".strip(),
            steps=[f"Remove it from the {'Plugins' if kind == 'plugin' else 'Docker'} page"
                   + (", and install the replacement the moderators suggest from Apps." if not blacklisted else
                      ". Leaving it installed can cause problems on your server.")],
            items=[what]))
    return findings


# Plugins most Unraid servers should have, and why
RECOMMENDED_PLUGINS = [
    (("fix.common.problems.plg",), "Fix Common Problems",
     "It checks the server for dozens of known problems Setuparr can't see, such as full drives, disk errors and "
     "out-of-date or broken plugins."),
    (("appdata.backup.plg", "appdata.backup.beta.plg"), "Appdata Backup",
     "It backs up every container's settings in appdata, which is the only copy of your Sonarr, Radarr and media "
     "server databases."),
]


def check_recommended_plugins(plugins):
    if not plugins:
        return []
    findings = []
    for files, name, why in RECOMMENDED_PLUGINS:
        if not installed(plugins, *files):
            findings.append(finding(
                f"plugin-missing|{files[0]}", AREA, TIP, "Unraid", f"The {name} plugin isn't installed", why,
                steps=[f"In Unraid, open Apps, search for {name} and install it."]))
    return findings


def check_plugin_versions(plugins, version):
    if not plugins or not version:
        return []
    current = version_tuple(version)
    wrong = []
    for p in plugins:
        if p.get("max") and current[:len(version_tuple(p["max"]))] > version_tuple(p["max"]):
            wrong.append(f"{p['file']}: made for Unraid {p['max']} and earlier")
        elif p.get("min") and current < version_tuple(p["min"]):
            wrong.append(f"{p['file']}: needs Unraid {p['min']} or later")
    if not wrong:
        return []
    return [finding(
        "plugin-version", AREA, WARNING, "Unraid", f"{plural(len(wrong), 'plugin')} {'isn' if len(wrong) == 1 else 'aren'}'t made for Unraid {version}",
        "Unraid's plugin manager won't update these, and they can break the web UI or stop the server booting "
        "cleanly. Usually there's a newer version, or Unraid now does the job itself.",
        steps=["Open Plugins and press Check for Updates.",
               "If there's no update, remove the plugin, then look in Apps for a replacement that supports your Unraid "
               "version."],
        items=wrong)]


GPU_CLASSES = ("0300", "0302", "0380")
GPU_VENDORS = {"8086": "Intel", "1002": "AMD", "10de": "Nvidia"}
REALTEK_DRIVERS = [
    # (PCI IDs, plugin files, driver) from Fix Common Problems' Realtek check
    ({"10ec:8125", "10ec:5000", "10ec:3000", "10ec:8162"}, ("unraid-r8125.plg",), "RTL8125"),
    ({"10ec:8126"}, ("unraid-r8126.plg", "unraid-r8125.plg"), "RTL8126"),
    ({"10ec:8168", "10ec:8161", "10ec:2502", "10ec:2600", "1186:4300", "1186:4b10"}, ("unraid-r8168.plg",), "RTL8168"),
]
CORAL = {"1ac1:089a"}


def check_hardware(hardware, plugins, servers, containers=()):
    """Drivers for the GPUs, network cards and Coral accelerators found, and whether the media servers get the GPU."""
    if not hardware:
        return []
    ids = {f"{d['vendor']}:{d['device']}" for d in hardware}
    gpus = sorted({GPU_VENDORS[d["vendor"]] for d in hardware if d["class"] in GPU_CLASSES and d["vendor"] in GPU_VENDORS})
    findings = []
    # The driver plugins only tell us anything if the plugins were sent
    if plugins is not None:
        if "Nvidia" in gpus and not installed(plugins, "nvidia-driver.plg"):
            findings.append(finding(
                "driver|nvidia", AREA, WARNING, "Unraid", "Your Nvidia GPU has no driver",
                "Unraid doesn't come with Nvidia's driver, so no container can use the GPU for transcoding until the "
                "Nvidia Driver plugin is installed.",
                steps=["In Unraid, open Apps, search for Nvidia Driver and install it, then reboot or restart Docker."],
                link=NVIDIA_PLUGIN))
        if "Intel" in gpus and not installed(plugins, "intel-gpu-top.plg"):
            findings.append(finding(
                "driver|intel", AREA, TIP, "Unraid", "Intel GPU TOP isn't installed",
                "The Intel GPU TOP plugin makes sure the Intel GPU driver is loaded, and shows how busy the GPU is, "
                "so you can see that Plex or Jellyfin is really transcoding on it.",
                steps=["In Unraid, open Apps, search for Intel GPU TOP and install it."]))
        if "AMD" in gpus and not installed(plugins, "radeontop.plg"):
            findings.append(finding(
                "driver|amd", AREA, TIP, "Unraid", "Radeon TOP isn't installed",
                "The Radeon TOP plugin loads the AMD GPU driver and shows how busy the GPU is.",
                steps=["In Unraid, open Apps, search for Radeon TOP and install it."]))
        for pci, files, driver in REALTEK_DRIVERS:
            if ids & pci and not installed(plugins, *files):
                findings.append(finding(
                    f"driver|{driver}", AREA, TIP, "Unraid", f"Your Realtek {driver} network card uses Unraid's built-in driver",
                    "Unraid's built-in driver for this card is known to drop out or run slowly. If you see network "
                    "problems, Realtek's own driver from the plugin usually fixes them.",
                    steps=[f"In Unraid, open Apps, search for {driver[:6]} and install the driver plugin, then reboot."],
                    link=REALTEK_PLUGIN))
        if ids & CORAL and not installed(plugins, "coral-driver.plg"):
            findings.append(finding(
                "driver|coral", AREA, WARNING, "Unraid", "Your Coral accelerator has no driver",
                "Unraid doesn't come with the driver for a PCIe or M.2 Coral, so Frigate and other containers can't "
                "use it.",
                steps=["In Unraid, open Apps, search for Coral Accelerator Module Drivers and install it, then reboot."]))

    displays = any(d["class"].startswith("03") for d in hardware)
    for c in containers:
        gpu = c.get("gpu") or {}
        if gpu.get("nvidia") and "Nvidia" not in gpus:
            findings.append(finding(
                f"gpu-missing-nvidia|{c['name']}", AREA, PROBLEM, "Unraid", f"{c['name']} is given an Nvidia GPU this server doesn't have",
                f"{c['name']} runs with the Nvidia runtime and NVIDIA_VISIBLE_DEVICES, but there's no Nvidia GPU here, "
                "so Docker can't start it.",
                steps=[f"Edit {c['name']} in Advanced View, remove --runtime=nvidia from Extra Parameters and remove the "
                       "NVIDIA_VISIBLE_DEVICES and NVIDIA_DRIVER_CAPABILITIES variables."]))
        if gpu.get("dri") and not ({"Intel", "AMD"} & set(gpus)):
            findings.append(finding(
                f"gpu-missing-dri|{c['name']}", AREA, WARNING, "Unraid", f"{c['name']} is given /dev/dri, but there's no Intel or AMD GPU",
                f"{c['name']} is given /dev/dri for hardware transcoding, but this server has no Intel or AMD GPU for "
                "it to use. " + ("A server board's own graphics shows up as /dev/dri too, but can't transcode."
                                 if displays else "Without one, /dev/dri doesn't exist and Docker can't start it."),
                steps=[f"Edit {c['name']} and remove the /dev/dri device (or --device=/dev/dri from Extra Parameters).",
                       "If the CPU has graphics, check it's turned on in the BIOS (often called iGPU or Multi-Monitor)."]))

    for server in servers:
        gpu = server.get("gpu") or {}
        if not gpus or gpu.get("dri") or gpu.get("nvidia"):
            continue
        name = f"{server['app']} ({server['name']})" if server["app"].lower() != server["name"].lower() else server["app"]
        steps = []
        if "Intel" in gpus or "AMD" in gpus:
            steps.append(f"For the {' or '.join(g for g in gpus if g != 'Nvidia')} GPU: edit {server['name']}, add a "
                         "Device (Add another Path, Port, Variable, Label or Device), and set it to /dev/dri.")
        if "Nvidia" in gpus:
            steps.append(f"For the Nvidia GPU: edit {server['name']} in Advanced View, add --runtime=nvidia to Extra "
                         "Parameters, and add the variables NVIDIA_VISIBLE_DEVICES (your GPU's ID from the Nvidia Driver "
                         "plugin page, or all) and NVIDIA_DRIVER_CAPABILITIES=all.")
        steps.append(f"Then turn on hardware transcoding in {server['app']}'s own settings"
                     + (" (Plex needs Plex Pass for it)." if server["app"] == "Plex" else "."))
        findings.append(finding(
            f"gpu|{server['name']}", AREA, WARNING, name, f"{name} can't use your GPU for transcoding",
            f"This server has {' and '.join(gpus)} graphics, but {server['name']} isn't given the GPU, so every "
            "transcode runs on the CPU: slower, hotter, and fewer streams at once.",
            steps=steps, items=[f"{g} GPU" for g in gpus], link=LSIO_GPU))
    return findings
