"""Telling you about new problems outside Setuparr: a Discord webhook, an ntfy topic, or any webhook that takes JSON.

Only what's new since the last check run is sent: each finding's severity, app and title. Never the details, which
can name folders, containers and addresses.
"""

import requests

import app_info
import utils.config as config
from checks import PROBLEM, WARNING

KINDS = {"discord": "Discord", "ntfy": "ntfy", "webhook": "Webhook (JSON)"}
LEVELS = {"problems": (PROBLEM,), "warnings": (PROBLEM, WARNING)}
MARKS = {PROBLEM: "Problem", WARNING: "Warning"}
DISCORD_LIMIT = 1900
MOST = 10


class NotifyError(ValueError):
    pass


def enabled():
    return bool(config.notify_kind in KINDS and config.notify_url)


def worth_sending(findings):
    """The findings at or above the chosen level, most severe first."""
    wanted = LEVELS.get(config.notify_level, LEVELS["problems"])
    return sorted([f for f in findings if f["severity"] in wanted], key=lambda f: wanted.index(f["severity"]))


def message(findings):
    """(title, lines) for findings."""
    problems = sum(1 for f in findings if f["severity"] == PROBLEM)
    counts = [f"{problems} new problem{'s' if problems != 1 else ''}"] if problems else []
    if len(findings) > problems:
        n = len(findings) - problems
        counts.append(f"{n} new warning{'s' if n != 1 else ''}")
    lines = [f"{MARKS[f['severity']]}: {f['app']}: {f['title']}" for f in findings[:MOST]]
    if len(findings) > MOST:
        lines.append(f"and {len(findings) - MOST} more")
    return f"{app_info.NAME} found {' and '.join(counts)}", lines


def send(findings, kind=None, url=None):
    """Send findings with the saved settings, or with kind and url to test settings before saving them."""
    kind = kind or config.notify_kind
    url = (url or config.notify_url or "").strip()
    if kind not in KINDS:
        raise NotifyError("Choose where to send notifications first")
    if not url.lower().startswith(("https://", "http://")):
        raise NotifyError("The address must start with https:// or http://")
    title, lines = message(findings)
    problem = any(f["severity"] == PROBLEM for f in findings)
    try:
        if kind == "discord":
            text = f"**{title}**\n" + "\n".join(f"- {l}" for l in lines)
            r = requests.post(url, json={"username": app_info.NAME, "content": text[:DISCORD_LIMIT]},
                              timeout=config.request_timeout)
        elif kind == "ntfy":
            r = requests.post(url, data="\n".join(lines).encode(), timeout=config.request_timeout,
                              headers={"Title": title, "Priority": "high" if problem else "default",
                                       "Tags": "rotating_light" if problem else "warning"})
        else:
            r = requests.post(url, timeout=config.request_timeout, json={
                "app": app_info.NAME, "title": title,
                "findings": [{"severity": f["severity"], "app": f["app"], "title": f["title"]} for f in findings]})
    except requests.RequestException as e:
        raise NotifyError(f"Couldn't reach {KINDS[kind]} ({e.__class__.__name__})")
    if not r.ok:
        raise NotifyError(f"{KINDS[kind]} answered {r.status_code}. Check the address")
    return title


def test(kind, url):
    sample = [{"severity": PROBLEM, "app": app_info.NAME, "title": "This is a test notification"}]
    send(sample, kind, url)
    return f"Sent a test notification to {KINDS[kind]}"
