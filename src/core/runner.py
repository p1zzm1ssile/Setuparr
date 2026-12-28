"""Running the checks, keeping the results, and carrying out fixes.

Results, the Unraid snapshot and the fix history live as JSON in CONFIG_DIR.
A fix is only ever carried out from the server's own stored copy of a
finding: the browser sends nothing but the finding's id.
"""

import hmac
import json
import os
import secrets
import threading
import time

import requests

import app_info
import utils.config as config
from checks import (
    PROBLEM,
    SEVERITY_ORDER,
    TIP,
    WARNING,
    anime,
    arr,
    bazarr,
    downloads,
    drift,
    library,
    limits,
    media,
    plural,
    prowlarr,
    seerr,
    tags,
    unraid,
)
from services import trash
from services.connections import ServiceError, connected
from utils.logger import logger

RESULTS_FILE = os.path.join(config.config_dir, "results.json")
SNAPSHOT_FILE = os.path.join(config.config_dir, "unraid.json")
FIXES_FILE = os.path.join(config.config_dir, "fixes.json")
MODERATION_FILE = os.path.join(config.config_dir, "moderation.json")
SCHEDULE_FILE = os.path.join(config.config_dir, "schedule.json")
SCORES_FILE = os.path.join(config.config_dir, "scores.json")
# A health score out of 100: each finding that isn't dismissed takes off this much
SCORE_COST = {PROBLEM: 10, WARNING: 4, TIP: 1}
MAX_SCORES = 365
MODERATION_SECONDS = 24 * 3600
# Dropped into the config folder from Unraid's terminal, imported, then deleted
IMPORT_NAMES = ("unraid-config.tar.gz", "unraid-config.tgz", "unraid-config.zip", "unraid-config.tar")

_lock = threading.Lock()
_running = threading.Event()
# One fix, import or undo at a time, so a double click can't carry one out twice
_fix_lock = threading.Lock()
# fixes.json is changed from several web requests at once: read, change and write it under this
_history_lock = threading.RLock()
# When each finding was last fixed, so a check run that started before the fix doesn't offer it again
_fixed_at = {}


def _read(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, data):
    os.makedirs(config.config_dir, exist_ok=True)
    tmp = path + ".tmp"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def results():
    data = _read(RESULTS_FILE, {"ran_at": None, "findings": [], "errors": []})
    data["running"] = _running.is_set()
    dismissed = set(_read(FIXES_FILE, {}).get("dismissed", []))
    for f in data["findings"]:
        f["dismissed"] = f["id"] in dismissed
    return data


# The Unraid snapshot


def snapshot():
    return _read(SNAPSHOT_FILE, None)


def import_files(files, hardware=None, version=None, host=None):
    """[(name, bytes)] from an upload or the config folder, and what the terminal command adds: lspci -n's PCI IDs,
    the Unraid version, and the installed containers, appdata folders and Docker's unused space (host). Returns a
    summary."""
    snap = unraid.build_snapshot(unraid.read_upload(files), hardware, version, host)
    old = snapshot() or {}
    snap["ignored"] = [n for n in old.get("ignored", []) if any(c["name"] == n for c in snap["containers"])]
    snap["imported_at"] = time.time()
    _write(SNAPSHOT_FILE, snap)
    logger.log("ACTION", f"Imported Unraid settings: {len(snap['containers'])} containers, {len(snap['shares'])} shares")
    return unraid.summary(snap)


def leftover_file():
    """An archive from an earlier version's instructions, still sitting in the config folder."""
    return next((n for n in IMPORT_NAMES if os.path.isfile(os.path.join(config.config_dir, n))), None)


def delete_leftover():
    name = leftover_file()
    if name:
        os.remove(os.path.join(config.config_dir, name))
        logger.info(f"Deleted {name} from the config folder")


def moderation():
    """Community Applications' list of deprecated and blacklisted plugins and containers, downloaded at most once a
    day. Only the entries the checks use are kept. None if it has never been downloaded and can't be now."""
    cached = _read(MODERATION_FILE, None)
    if cached and time.time() - cached.get("fetched_at", 0) < MODERATION_SECONDS:
        return cached["entries"]
    try:
        r = requests.get(unraid.MODERATION_URL, timeout=20)
        r.raise_for_status()
        entries = {k: {f: v[f] for f in ("Blacklist", "Deprecated", "ModeratorComment") if f in v}
                   for k, v in r.json().items() if isinstance(v, dict) and (v.get("Blacklist") or v.get("Deprecated"))}
        _write(MODERATION_FILE, {"fetched_at": time.time(), "entries": entries})
        return entries
    except (requests.RequestException, OSError, ValueError, AttributeError) as e:
        logger.warning(f"Couldn't download Community Applications' moderation list | {e}")
        return cached["entries"] if cached else None


# One-time links for sending the files straight from Unraid's terminal, so nothing is written to disk
PUSH_SECONDS = 15 * 60
_push_tokens = {}


def new_push_token():
    now = time.time()
    for token, expires in list(_push_tokens.items()):
        if expires < now:
            _push_tokens.pop(token, None)
    token = secrets.token_urlsafe(24)
    _push_tokens[token] = now + PUSH_SECONDS
    return token


def use_push_token(token):
    """A valid token's expiry time, once: the token then stops working. 0 if it isn't valid. If what was sent with it
    couldn't be read, give_back_push_token makes it work again, so a failed upload doesn't need a new link."""
    for known, expires in list(_push_tokens.items()):
        if hmac.compare_digest(known, token or "") and expires >= time.time():
            _push_tokens.pop(known, None)
            return expires
    return 0


def give_back_push_token(token, expires):
    if expires >= time.time():
        _push_tokens[token] = expires


# A key for a script on Unraid that sends the files on a schedule and shows new problems as an Unraid notification.
# Unlike the one-time links it keeps working until a new one is made.
SCAN_WAIT_SECONDS = 600


def schedule_key(new=False):
    """The scheduled scan key, made the first time it's asked for."""
    data = _read(SCHEDULE_FILE, {})
    if new or not data.get("key"):
        data = {"key": secrets.token_urlsafe(24), "notified": []}
        _write(SCHEDULE_FILE, data)
        logger.log("ACTION", "Made a new key for scheduled scans")
    return data["key"]


def use_schedule_key(key):
    known = _read(SCHEDULE_FILE, {}).get("key")
    return bool(known) and hmac.compare_digest(known, key or "")


def scan_and_report():
    """Run the checks now and say what's new since the last scheduled scan, as (importance, subject, description)
    for Unraid's notify script, or None if nothing is. Only problems and warnings count, and dismissed ones don't."""
    deadline = time.time() + SCAN_WAIT_SECONDS
    # If a run is already going, it may have started before the new files arrived, so wait and run again
    while not run():
        if time.time() > deadline:
            raise ValueError("the checks were busy for too long")
        time.sleep(1)
    current = [f for f in results()["findings"] if f["severity"] in (PROBLEM, WARNING) and not f["dismissed"]]
    data = _read(SCHEDULE_FILE, {})
    notified = set(data.get("notified", []))
    new = [f for f in current if f["id"] not in notified]
    # Remember what's there now, so a fixed problem that comes back is reported again
    data["notified"] = [f["id"] for f in current]
    _write(SCHEDULE_FILE, data)
    if not new:
        return None
    problems = [f for f in new if f["severity"] == PROBLEM]
    counts = [plural(len(problems), "new problem")] if problems else []
    if len(new) > len(problems):
        counts.append(plural(len(new) - len(problems), "new warning"))
    description = "; ".join(f"{f['app']}: {f['title']}" for f in new[:5])
    if len(new) > 5:
        description += f"; and {len(new) - 5} more"
    return ("alert" if problems else "warning", f"{app_info.NAME} found {' and '.join(counts)}", description)


def import_from_config_folder():
    """Import an archive left in the config folder, then delete it, since it can hold passwords."""
    for name in IMPORT_NAMES:
        path = os.path.join(config.config_dir, name)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                data = f.read()
            summary = import_files([(name, data)])
            os.remove(path)
            logger.info(f"Deleted {name} from the config folder after importing it")
            return summary
    raise unraid.UploadError(f"There's no {IMPORT_NAMES[0]} in Setuparr's config folder yet")


def set_ignored(names):
    snap = snapshot()
    if not snap:
        raise ValueError("Nothing has been imported yet")
    known = {c["name"] for c in snap["containers"]}
    snap["ignored"] = sorted(n for n in names if n in known)
    _write(SNAPSHOT_FILE, snap)


def forget_snapshot():
    if os.path.exists(SNAPSHOT_FILE):
        os.remove(SNAPSHOT_FILE)


# Fetching from the apps


ITEM_PATHS = {"sonarr": "/series", "radarr": "/movie", "lidarr": "/artist"}
ARRS = (("sonarr", "Sonarr"), ("radarr", "Radarr"), ("lidarr", "Lidarr"))


def fetch_arr(arr, kind):
    data = {
        "tags": arr.call("GET", "/tag/detail"),
        "indexers": arr.call("GET", "/indexer"),
        "clients": arr.call("GET", "/downloadclient"),
        "items": arr.call("GET", ITEM_PATHS[kind]),
        "roots": arr.call("GET", "/rootfolder"),
        "profiles": arr.call("GET", "/qualityprofile"),
        "naming": arr.call("GET", "/config/naming"),
    }
    # Only some checks need these, and Sonarr v3 has no custom formats
    for key, path in (("media", "/config/mediamanagement"), ("handling", "/config/downloadclient"),
                      ("formats", "/customformat"), ("health", "/health"), ("host", "/config/host"),
                      ("queue", "/queue?pageSize=250"), ("definitions", "/qualitydefinition")):
        try:
            data[key] = arr.call("GET", path)
        except ServiceError:
            data[key] = None
    return data


def fetch_client(client):
    return {"label": client.label, "settings": client.settings()}


def fetch_prowlarr(p):
    data = {"tags": p.call("GET", "/tag/detail"), "indexers": p.call("GET", "/indexer"),
            "proxies": p.call("GET", "/indexerproxy"), "apps": p.call("GET", "/applications")}
    for key, path in (("status", "/indexerstatus"), ("health", "/health"), ("host", "/config/host")):
        try:
            data[key] = p.call("GET", path)
        except ServiceError:
            data[key] = None
    return data


def _optional(service, path, pick=None):
    try:
        found = service.call("GET", path)
    except ServiceError:
        return None
    return pick(found) if pick and found is not None else found


def fetch_jellyfin(s):
    """Jellyfin or Emby: only the settings the checks use are kept."""
    info = s.call("GET", "/System/Info") or {}
    return {
        "info": {k: info.get(k) for k in ("HasPendingRestart", "HasUpdateAvailable", "Version")},
        "encoding": _optional(s, "/System/Configuration/encoding",
                              lambda e: {k: e.get(k) for k in ("HardwareAccelerationType", "TranscodingTempPath")}),
        "libraries": _optional(s, "/Library/VirtualFolders", lambda found: [
            {"name": l.get("Name"), "monitor": (l.get("LibraryOptions") or {}).get("EnableRealtimeMonitor")}
            for l in found or []]),
        "tasks": _optional(s, "/ScheduledTasks", lambda found: [
            {"name": t.get("Name"), "status": (t.get("LastExecutionResult") or {}).get("Status")} for t in found or []]),
        "users": _optional(s, "/Users", lambda found: [
            {"name": u.get("Name"), "password": u.get("HasPassword"),
             "admin": (u.get("Policy") or {}).get("IsAdministrator")} for u in found or []]),
    }


PLEX_PREFS = ("HardwareAcceleratedCodecs", "TranscoderTempDirectory", "FSEventLibraryUpdatesEnabled", "LanNetworks",
              "ButlerTaskBackupDatabase", "ScheduledLibraryUpdatesEnabled")


def fetch_plex(s):
    """Only the Plex settings the checks use."""
    prefs = (s.call("GET", "/:/prefs") or {}).get("MediaContainer", {}).get("Setting") or []
    return {"prefs": {p["id"]: p.get("value") for p in prefs if p.get("id") in PLEX_PREFS}}


def fetch_seerr(s):
    servers = []
    for kind in ("sonarr", "radarr"):
        for settings in s.call("GET", f"/settings/{kind}") or []:
            try:
                found = s.call("GET", f"/service/{kind}/{settings['id']}") or {}
                live = {k: found.get(k) for k in ("profiles", "rootFolders", "tags")}
            except ServiceError:
                live = None  # The server may be down
            servers.append({"kind": kind, "settings": settings, "live": live,
                            "live_tags": live["tags"] if live else None})
    return {"servers": servers}


def fetch_bazarr(b):
    """Bazarr's settings (read in memory only: they hold API keys and provider passwords), health and providers."""
    data = {"settings": b.call("GET", "/system/settings")}
    for key, path in (("health", "/system/health"), ("providers", "/providers")):
        try:
            data[key] = (b.call("GET", path) or {}).get("data")
        except (ServiceError, AttributeError):
            data[key] = None
    return data


def trash_guide(app):
    """TRaSH's files for app, or None if they've never been downloaded and can't be now."""
    try:
        return trash.guide(app)
    except trash.TrashError as e:
        logger.warning(f"Skipped comparing {trash.APPS[app]} with the TRaSH guides | {e}")
        return None


def run():
    """Run every check that has what it needs. Safe to call from several threads."""
    if not _lock.acquire(blocking=False):
        return False
    _running.set()
    started = time.time()
    try:
        findings, errors = [], []
        services = connected(config)
        fetched = {}
        fetchers = {**{key: (lambda s, key=key: fetch_arr(s, key)) for key, _ in ARRS},
                    "prowlarr": fetch_prowlarr, "seerr": fetch_seerr, "bazarr": fetch_bazarr,
                    "jellyfin": fetch_jellyfin, "emby": fetch_jellyfin, "plex": fetch_plex,
                    **{key: fetch_client for key in app_info.CLIENTS}}
        for key, fetch in fetchers.items():
            if key in services:
                try:
                    fetched[key] = fetch(services[key])
                except ServiceError as e:
                    logger.warning(f"Couldn't read from {key}: {e}")
                    errors.append(str(e))

        def run_check(name, fn, *args):
            try:
                findings.extend(fn(*args))
            except Exception as e:  # A bug in one check shouldn't hide the others
                logger.error(f"The {name} check failed | {e}")
                errors.append(f"The {name} check failed: {e}")

        snap = snapshot()
        if snap:
            run_check("Unraid", unraid.check, snap,
                      moderation() if snap.get("plugins") or snap.get("containers") else None)
        clients = {key: fetched[key] for key in app_info.CLIENTS if key in fetched}
        for key, label in ARRS:
            if key in fetched:
                run_check(f"{label} tags", tags.check_arr, key, label, fetched[key])
                run_check(f"{label} library", library.check, key, label, fetched[key])
                run_check(f"{label} profiles and health", arr.check, key, label, fetched[key], snap)
                run_check(f"{label} download clients", downloads.check_arr, key, label, fetched[key], clients)
                run_check(f"{label} queue", downloads.check_archives, label, fetched[key].get("queue"), snap)
                if key in limits.THINGS:
                    run_check(f"{label} limits", limits.check, key, label, fetched[key],
                              getattr(config, f"{key}_max_resolution", 0), getattr(config, f"{key}_max_size_gb", 0))
        run_check("shared categories", downloads.check_shared_categories,
                  {key: (label, fetched[key]) for key, label in ARRS if key in fetched})
        for key, client in clients.items():
            run_check(client["label"], downloads.check_client, key, client["label"], client["settings"], snap)
        if "prowlarr" in fetched:
            run_check("Prowlarr tags", tags.check_prowlarr, fetched["prowlarr"])
            run_check("Prowlarr", prowlarr.check, fetched["prowlarr"], snap,
                      {key: label for key, label in ARRS if key in services})
        for key in media.SERVERS:
            if key in fetched:
                run_check(media.SERVERS[key], media.check, key, fetched[key], snap)
        if "seerr" in fetched:
            run_check("Seerr tags", tags.check_seerr, fetched["seerr"])
            run_check("Seerr", seerr.check, fetched["seerr"])
        if "bazarr" in fetched:
            run_check("Bazarr", bazarr.check, fetched["bazarr"], snap, [k for k in ("sonarr", "radarr") if k in services])
        servers = [key for key in ("plex", "jellyfin", "emby") if key in services]
        for key in trash.APPS:
            if key in fetched:
                run_check(f"{trash.APPS[key]} against TRaSH", drift.check, key, trash.APPS[key], fetched[key],
                          trash_guide(key), servers,
                          limits.mb_per_minute(key, fetched[key], getattr(config, f"{key}_max_size_gb", 0)),
                          unraid.sync_tool(snap))
        if "sonarr" in fetched:
            run_check("anime", anime.check, fetched["sonarr"], fetched.get("seerr"))

        findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["area"], f["title"]))
        with _fix_lock:
            for f in findings:
                if f.get("fix") and _fixed_at.get(f["id"], 0) >= started:
                    f["fix"] = None
            for finding_id in [k for k, at in _fixed_at.items() if at < started]:
                _fixed_at.pop(finding_id, None)
        ran_at = time.time()
        checked = {"unraid": bool(snap), **{k: k in fetched for k in fetchers}}
        previous = _read(RESULTS_FILE, None)
        diff = changes(previous, findings, checked, errors)
        _write(RESULTS_FILE, {"ran_at": ran_at, "findings": findings, "errors": errors, "checked": checked,
                              "changes": diff})
        record_score(ran_at, results()["findings"], checked)
        logger.info(f"Checks finished: {len(findings)} found" + (f", {len(errors)} couldn't run" if errors else ""))
        if diff:
            send_notification([f for f in findings if f["id"] in set(diff["new"])])
        return True
    finally:
        _running.clear()
        _lock.release()


def _one_score(findings):
    return max(0, 100 - sum(SCORE_COST[f["severity"]] for f in findings))


def app_scores(findings, checked=None):
    """{app: score out of 100} for each app that was checked or has findings. Dismissed findings don't count."""
    labels = {key: label for key, label, *_ in app_info.SERVICES}
    apps = {("Unraid" if key == "unraid" else labels.get(key, key)): [] for key, done in (checked or {}).items() if done}
    for f in findings:
        if not f.get("dismissed"):
            apps.setdefault(f["app"], []).append(f)
    return {app: _one_score(found) for app, found in sorted(apps.items())}


def score(findings, checked=None):
    """The health score now and the counts behind it. Dismissed findings don't count. With checked (what the last
    run could read), it's the average of each app's own score, so connecting another app doesn't pull it down."""
    active = [f for f in findings if not f.get("dismissed")]
    counts = {s: sum(1 for f in active if f["severity"] == s) for s in SCORE_COST}
    per_app = app_scores(findings, checked) if checked else {}
    overall = round(sum(per_app.values()) / len(per_app)) if per_app else _one_score(active)
    return {"score": overall, **counts}


def changes(previous, findings, checked, errors):
    """What's new and what's gone since the last run, or None after the first. Gone ones only count when this run
    read everything the last one did, so an app that couldn't be reached doesn't look fixed."""
    if not previous or not previous.get("ran_at"):
        return None
    dismissed = set(_history().get("dismissed", []))
    before = {f["id"]: f for f in previous.get("findings") or []}
    now = {f["id"] for f in findings}
    new = [f["id"] for f in findings if f["id"] not in before and f["id"] not in dismissed]
    complete = not errors and all(checked.get(k) for k, done in (previous.get("checked") or {}).items() if done)
    gone = [{"title": f.get("title"), "app": f.get("app"), "severity": f.get("severity")} for i, f in before.items()
            if i not in now and i not in dismissed] if complete else []
    try:
        score_before = score([{**f, "dismissed": f["id"] in dismissed} for f in before.values()],
                             previous.get("checked"))["score"]
    except (KeyError, TypeError):
        score_before = None
    return {"since": previous["ran_at"], "new": new, "gone": gone, "complete": complete, "score_before": score_before}


def send_notification(new):
    from services import notify
    if not notify.enabled():
        return
    wanted = notify.worth_sending(new)
    if not wanted:
        return
    try:
        logger.info(f"Notification sent: {notify.send(wanted)}")
    except notify.NotifyError as e:
        logger.warning(f"Couldn't send the notification | {e}")


def recheck(finding_id):
    """Run the checks now and say whether a finding is still there."""
    found = next((f for f in results()["findings"] if f["id"] == finding_id), None)
    if not found:
        raise ValueError("That finding isn't there any more. Reload the page")
    deadline = time.time() + SCAN_WAIT_SECONDS
    while not run():
        if time.time() > deadline:
            raise ValueError("The checks are busy. Try again in a minute")
        time.sleep(1)
    still = any(f["id"] == finding_id for f in results()["findings"])
    return {"fixed": not still,
            "message": "Still there. Check the steps, or the app's own logs" if still else "Fixed. It's gone from the list"}


def record_score(at, findings, checked=None):
    history = _read(SCORES_FILE, [])
    history.append({"at": at, **score(findings, checked)})
    _write(SCORES_FILE, history[-MAX_SCORES:])


def scores():
    """Every run's health score, oldest first."""
    return _read(SCORES_FILE, [])


def run_in_background():
    threading.Thread(target=run, daemon=True).start()


# Fixes


def _history():
    return _read(FIXES_FILE, {"fixes": [], "dismissed": []})


def _service(key):
    service = connected(config).get(key)
    if not service:
        raise ValueError(f"{key.capitalize()} isn't connected any more. Check Settings")
    return service


def apply_fix(finding_id):
    with _fix_lock:
        message = _apply_fix(finding_id)
        _fixed_at[finding_id] = time.time()
        # Take the button away straight away, rather than when the checks have run again
        data = _read(RESULTS_FILE, None)
        if data:
            for f in data.get("findings", []):
                if f["id"] == finding_id:
                    f["fix"] = None
            _write(RESULTS_FILE, data)
    run_in_background()
    return message


def _apply_fix(finding_id):
    found = next((f for f in _read(RESULTS_FILE, {}).get("findings", []) if f["id"] == finding_id), None)
    if not found or not found.get("fix"):
        raise ValueError("That fix isn't available any more. Run the checks again")
    action, params = found["fix"]["action"], found["fix"]["params"]

    if action == "delete_tag":
        service = _service(params["service"])
        tag = service.call("GET", f"/tag/{params['tag_id']}")
        detail = next((t for t in service.call("GET", "/tag/detail") if t["id"] == params["tag_id"]), None)
        if detail and tags.linked(detail):
            raise ValueError(f"The tag \"{tag['label']}\" is in use now, so it wasn't deleted. Run the checks again")
        service.call("DELETE", f"/tag/{params['tag_id']}")
        undo = {"action": "create_tag", "params": {"service": params["service"], "label": tag["label"]}}
        message = f"Deleted the tag \"{tag['label']}\" from {service.label}"

    elif action == "set_series_type":
        service = _service("sonarr")
        before = {}
        for series_id in params["series_ids"]:
            series = service.call("GET", f"/series/{series_id}")
            before[str(series_id)] = series.get("seriesType")
            series["seriesType"] = params["type"]
            service.call("PUT", f"/series/{series_id}", series)
        undo = {"action": "restore_series_type", "params": {"types": before}}
        message = f"Set {len(before)} series to {params['type'].capitalize()} in Sonarr"

    elif action == "trash_import":
        service = _service(params["app"])
        message, undo_params = trash.apply(params["app"], service, params["trash_id"])
        undo = {"action": "undo_trash_import", "params": undo_params}

    elif action == "set_quality_sizes":
        service = _service(params["service"])
        ref = drift.size_reference(params["service"], trash.guide(params["service"]), params.get("trash_id"))
        if not ref:
            raise ValueError("TRaSH's quality sizes couldn't be found. Run the checks again")
        before = service.call("GET", "/qualitydefinition")
        wanted = {q["quality"]: q for q in ref.get("qualities") or []}
        changed, after = 0, []
        for d in before:
            q = wanted.get((d.get("quality") or {}).get("name"))
            new = dict(d)
            if q:
                for key, field, _ in drift.SIZE_FIELDS:
                    # An empty (unlimited) value is left as it is, as the check doesn't count it
                    want = drift.wanted_size(q.get(key), params.get("cap"))
                    if new.get(field) is not None and want is not None and new[field] != want:
                        new[field] = want
            changed += new != d
            after.append(new)
        if not changed:
            raise ValueError(f"{service.label}'s quality sizes already match TRaSH's. Run the checks again")
        service.call("PUT", "/qualitydefinition/update", after)
        undo = {"action": "restore_quality_sizes", "params": {"service": params["service"], "definitions": before}}
        message = f"Set {changed} quality size{'s' if changed != 1 else ''} in {service.label} to TRaSH's"
    elif action == "cap_resolution":
        service = _service(params["service"])
        before, changed = [], []
        for profile_id in params["profile_ids"]:
            profile = service.call("GET", f"/qualityprofile/{profile_id}")
            capped = limits.capped_profile(profile, params["max_resolution"])
            if capped and capped != profile:
                service.call("PUT", f"/qualityprofile/{profile_id}", capped)
                before.append(profile)
                changed.append(profile.get("name"))
        if not changed:
            raise ValueError(f"Those profiles in {service.label} have changed since the check. Run the checks again")
        undo = {"action": "restore_profiles", "params": {"service": params["service"], "profiles": before}}
        message = (f"Turned off the qualities above {limits.resolution_name(params['max_resolution'])} in "
                   f"{', '.join(changed)} in {service.label}")

    elif action == "cap_quality_sizes":
        service = _service(params["service"])
        before = service.call("GET", "/qualitydefinition")
        after = limits.capped_definitions(before, params["cap"])
        changed = sum(a != b for a, b in zip(after, before))
        if not changed:
            raise ValueError(f"{service.label}'s quality sizes already keep to your limit. Run the checks again")
        service.call("PUT", "/qualitydefinition/update", after)
        undo = {"action": "restore_quality_sizes", "params": {"service": params["service"], "definitions": before}}
        message = (f"Brought {changed} quality size{'s' if changed != 1 else ''} in {service.label} down to "
                   f"{params['cap']:g} MB per minute")
    else:
        raise ValueError("Unknown fix")

    _remember(found["title"], message, undo)
    return message


def _remember(title, message, undo):
    with _history_lock:
        history = _history()
        history["fixes"].insert(0, {"id": f"{time.time_ns() // 1000}", "at": time.time(), "title": title,
                                    "message": message, "undo": undo, "undone": False})
        history["fixes"] = history["fixes"][:200]
        _write(FIXES_FILE, history)
    logger.log("ACTION", message)


# TRaSH quality profiles


def trash_profiles(app):
    """The TRaSH profiles that can be imported into app, and the names of the profiles it has now."""
    profiles = trash.catalogue(trash.guide(app))
    service = connected(config).get(app)
    try:
        have = [p.get("name") for p in service.call("GET", "/qualityprofile") or []] if service else []
    except ServiceError:
        have = []
    return {"groups": profiles, "connected": bool(service), "have": have, "syncer": unraid.sync_tool(snapshot())}


def trash_preview(app, trash_id, groups=None):
    return trash.preview(app, _service(app), trash_id, groups)


def import_trash_profile(app, trash_id, groups=None):
    with _fix_lock:
        service = _service(app)
        message, undo = trash.apply(app, service, trash_id, groups)
        _remember("Imported a TRaSH profile", message, {"action": "undo_trash_import", "params": undo})
    run_in_background()
    return message


def undo_fix(fix_id):
    with _fix_lock:
        message = _undo_fix(fix_id)
    logger.log("ACTION", f"Undo: {message}")
    run_in_background()
    return message


def _undo_fix(fix_id):
    history = _history()
    entry = next((f for f in history["fixes"] if f["id"] == fix_id), None)
    if not entry or entry["undone"]:
        raise ValueError("That can't be undone")
    action, params = entry["undo"]["action"], entry["undo"]["params"]
    if action == "create_tag":
        service = _service(params["service"])
        service.call("POST", "/tag", {"label": params["label"]})
        message = f"Added the tag \"{params['label']}\" back to {service.label}"
    elif action == "restore_series_type":
        service = _service("sonarr")
        for series_id, old in params["types"].items():
            series = service.call("GET", f"/series/{series_id}")
            series["seriesType"] = old
            service.call("PUT", f"/series/{series_id}", series)
        message = f"Put {len(params['types'])} series back to their old series type in Sonarr"
    elif action == "restore_quality_sizes":
        service = _service(params["service"])
        service.call("PUT", "/qualitydefinition/update", params["definitions"])
        message = f"Put the quality sizes in {service.label} back as they were"
    elif action == "restore_profiles":
        service = _service(params["service"])
        for profile in params["profiles"]:
            service.call("PUT", f"/qualityprofile/{profile['id']}", profile)
        message = f"Put {', '.join(p.get('name') or '?' for p in params['profiles'])} back as before in {service.label}"
    elif action == "undo_trash_import":
        service = _service(params["app"])
        trash.put_back(service, params)
        profile = params.get("profile") or {}
        name = profile.get("name") or (profile.get("previous") or {}).get("name") or "the profile"
        message = (f"Removed \"{name}\" and the custom formats it added from {service.label}" if "created" in profile
                   else f"Put \"{name}\" and its custom formats back as they were in {service.label}")
    else:
        raise ValueError("Unknown undo")
    # Read it again: a Dismiss may have changed it while the undo ran
    with _history_lock:
        history = _history()
        for f in history["fixes"]:
            if f["id"] == fix_id:
                f["undone"] = True
        _write(FIXES_FILE, history)
    return message


def fixes():
    return [{k: v for k, v in f.items() if k != "undo"} for f in _history()["fixes"]]


def set_dismissed(finding_id, dismissed):
    with _history_lock:
        history = _history()
        ids = set(history.get("dismissed", []))
        (ids.add if dismissed else ids.discard)(finding_id)
        history["dismissed"] = sorted(ids)
        _write(FIXES_FILE, history)
