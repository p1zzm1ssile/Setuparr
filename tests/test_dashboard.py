"""What changed since the last run, each app's score, Re-check and notifications."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import utils.config as config
from checks import finding
from core import runner
from services import notify


def found(key, app="Sonarr", severity="warning"):
    return finding(key, "arr", severity, app, f"{app} {key}", "")


def test_each_apps_score_and_the_average():
    findings = [found("a", "Sonarr", "problem"), found("b", "Sonarr", "problem"), found("c", "Unraid", "tip")]
    checked = {"unraid": True, "sonarr": True, "radarr": True, "plex": False}
    assert runner.app_scores(findings, checked) == {"Radarr": 100, "Sonarr": 80, "Unraid": 99}
    assert runner.score(findings, checked)["score"] == round((100 + 80 + 99) / 3)
    # Connecting another app with nothing wrong doesn't lower the score
    assert runner.score(findings, {**checked, "plex": True})["score"] >= runner.score(findings, checked)["score"]
    # Without knowing what was checked, it's the old sum
    assert runner.score(findings)["score"] == 79


def test_changes_since_the_last_run():
    a, b, c = found("a"), found("b"), found("c")
    checked = {"sonarr": True}
    previous = {"ran_at": 100, "findings": [a, b], "checked": checked}
    diff = runner.changes(previous, [b, c], checked, [])
    assert diff["new"] == [c["id"]] and [g["title"] for g in diff["gone"]] == [a["title"]] and diff["complete"]
    assert diff["since"] == 100
    # An app that couldn't be read this time doesn't make its findings look fixed
    diff = runner.changes(previous, [c], {"sonarr": False}, [])
    assert diff["gone"] == [] and not diff["complete"]
    assert runner.changes(previous, [c], checked, ["Can't reach Sonarr"])["gone"] == []
    assert runner.changes(None, [c], checked, []) is None


class Hook(BaseHTTPRequestHandler):
    received = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        Hook.received.append((self.path, dict(self.headers), body))
        status = 404 if self.path == "/missing" else 204
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()


@pytest.fixture(scope="module")
def hook():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Hook)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture
def settings(monkeypatch, hook):
    monkeypatch.setattr(config, "notify_kind", "discord")
    monkeypatch.setattr(config, "notify_url", f"{hook}/discord")
    monkeypatch.setattr(config, "notify_level", "problems")
    Hook.received.clear()
    return hook


def test_discord_ntfy_and_webhook(settings):
    findings = [found("a", severity="problem"), found("b", severity="warning")]
    assert notify.send(findings) == "Setuparr found 1 new problem and 1 new warning"
    path, _, body = Hook.received[-1]
    assert path == "/discord" and "**Setuparr found" in json.loads(body)["content"]

    notify.send(findings[:1], "ntfy", f"{settings}/topic")
    path, headers, body = Hook.received[-1]
    assert headers["Title"] == "Setuparr found 1 new problem" and headers["Priority"] == "high"
    assert body.decode() == "Problem: Sonarr: Sonarr a"

    notify.send(findings, "webhook", f"{settings}/any")
    data = json.loads(Hook.received[-1][2])
    # Only the severity, app and title: never the details, which can name folders and addresses
    assert data["findings"][0] == {"severity": "problem", "app": "Sonarr", "title": "Sonarr a"}

    with pytest.raises(notify.NotifyError, match="answered 404"):
        notify.send(findings, "webhook", f"{settings}/missing")
    with pytest.raises(notify.NotifyError, match="must start with"):
        notify.send(findings, "webhook", "ftp://x")


def test_only_new_findings_at_the_chosen_level_are_sent_after_a_run(settings, monkeypatch):
    stale, fresh, mild = found("old", severity="problem"), found("new", severity="problem"), found("w")
    runner._write(runner.RESULTS_FILE, {"ran_at": 1, "findings": [stale], "errors": [], "checked": {"unraid": False}})
    monkeypatch.setattr(runner, "connected", lambda cfg: {})
    monkeypatch.setattr(runner, "snapshot", lambda: None)
    monkeypatch.setattr(runner.downloads, "check_shared_categories", lambda arrs: [dict(stale), dict(fresh), dict(mild)])
    assert runner.run()
    [(_, _, body)] = Hook.received
    content = json.loads(body)["content"]
    assert "Sonarr new" in content and "Sonarr old" not in content and "Sonarr w" not in content
    assert set(runner.results()["changes"]["new"]) == {fresh["id"], mild["id"]}

    # Nothing new the next time: nothing sent
    assert runner.run()
    assert len(Hook.received) == 1


def test_recheck_says_whether_a_finding_is_still_there(monkeypatch):
    stays, goes = found("stays"), found("goes")
    runner._write(runner.RESULTS_FILE, {"ran_at": 1, "findings": [stays, goes], "errors": [], "checked": {}})
    monkeypatch.setattr(runner, "connected", lambda cfg: {})
    monkeypatch.setattr(runner, "snapshot", lambda: None)
    monkeypatch.setattr(runner.downloads, "check_shared_categories", lambda arrs: [dict(stays)])
    monkeypatch.setattr(config, "notify_kind", "off")
    assert runner.recheck(stays["id"])["fixed"] is False
    runner._write(runner.RESULTS_FILE, {"ran_at": 1, "findings": [stays, goes], "errors": [], "checked": {}})
    assert runner.recheck(goes["id"])["fixed"] is True
    with pytest.raises(ValueError, match="isn't there"):
        runner.recheck("nope")


def test_a_notification_address_has_to_be_a_web_address():
    errors = config.update({"notify_url": "javascript:alert(1)"})
    assert "notify_url" in errors


def test_send_a_test_uses_the_settings_on_screen(settings):
    import utils.web as web
    assert web.notify_test({"notify_kind": "off"}) == {"ok": False, "message": "Choose where to send notifications first"}
    result = web.notify_test({"notify_kind": "ntfy", "notify_url": f"{settings}/topic"})
    assert result == {"ok": True, "message": "Sent a test notification to ntfy"}
    assert Hook.received[-1][0] == "/topic"
