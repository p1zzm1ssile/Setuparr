"""The download client connections, against small stand-ins that answer the way each client does."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from services.clients import CLIENTS
from services.connections import ServiceError, connected


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, body, headers=()):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))


class QBittorrent(Fake):
    def do_POST(self):
        if self.path == "/api/v2/auth/login":
            ok = self.body() == b"username=admin&password=right" and self.headers.get("Referer")
            return self.answer(200, b"Ok." if ok else b"Fails.", [("Set-Cookie", "SID=abc; path=/")] if ok else [])

    def do_GET(self):
        if self.headers.get("Cookie") not in ("SID=abc", "QBT_SID_8080=abc"):
            return self.answer(403, b"Forbidden")
        if self.path == "/api/v2/app/version":
            return self.answer(200, b"v5.0.0")
        if self.path == "/api/v2/app/preferences":
            return self.answer(200, {"save_path": "/data/torrents", "temp_path_enabled": True, "temp_path": "/data/torrents/incomplete",
                                     "auto_tmm_enabled": False, "preallocate_all": True, "max_ratio_enabled": True, "max_ratio": 1.5, "max_seeding_time_enabled": False, "max_seeding_time": 60, "max_ratio_act": 0,
                                     "bypass_auth_subnet_whitelist_enabled": True,
                                     "bypass_auth_subnet_whitelist": "192.168.1.0/24\n10.0.0.0/8"})
        if self.path == "/api/v2/torrents/categories":
            return self.answer(200, {"radarr": {"name": "radarr", "savePath": "/data/torrents/movies"},
                                     "tv-sonarr": {"name": "tv-sonarr", "savePath": ""}})


class QBittorrent52(QBittorrent):
    """qBittorrent 5.2 answers a sign-in with 204 and no text, or 401 for a wrong password."""

    def do_POST(self):
        if self.path == "/api/v2/auth/login":
            if self.body() == b"username=admin&password=right" and self.headers.get("Referer"):
                return self.answer(204, b"", [("Set-Cookie", "QBT_SID_8080=abc; HttpOnly; SameSite=Strict; path=/")])
            return self.answer(401, b"Unauthorized")


class Transmission(Fake):
    def do_POST(self):
        request = json.loads(self.body())
        if self.headers.get("Authorization") != "Basic YWRtaW46cmlnaHQ=":  # admin:right
            return self.answer(401, b"Unauthorized")
        if self.headers.get("X-Transmission-Session-Id") != "token":
            return self.answer(409, b"", [("X-Transmission-Session-Id", "token")])
        assert request["method"] == "session-get"
        self.answer(200, {"result": "success", "arguments": {"version": "4.0.5 (a6fe2a64aa)", "download-dir": "/data/torrents",
                                                             "incomplete-dir": "/incomplete", "incomplete-dir-enabled": False}})


class Deluge(Fake):
    connected = False

    def do_POST(self):
        request = json.loads(self.body())
        method, params = request["method"], request["params"]
        logged_in = self.headers.get("Cookie") == "_session_id=xyz"
        if method == "auth.login":
            ok = params == ["right"]
            return self.answer(200, {"result": ok, "error": None, "id": request["id"]},
                               [("Set-Cookie", "_session_id=xyz; Path=/json")] if ok else [])
        if not logged_in:
            return self.answer(200, {"result": None, "error": {"message": "Not authenticated", "code": 1}, "id": request["id"]})
        results = {
            "web.connected": Deluge.connected,
            "web.get_hosts": [["host1", "127.0.0.1", 58846, "localclient"]],
            "daemon.get_version": "2.1.1",
            "core.get_config_values": {"download_location": "/data/torrents/incomplete", "move_completed": True,
                                       "move_completed_path": "/data/torrents/complete"},
            "core.get_enabled_plugins": ["Label"],
            "label.get_labels": ["radarr", "tv-sonarr"],
        }
        if method == "web.connect":
            Deluge.connected = params == ["host1"]
            result = []
        elif method == "label.get_options":
            result = ({"apply_move_completed": True, "move_completed_path": "/data/torrents/movies"} if params == ["radarr"]
                      else {"apply_move_completed": False, "move_completed_path": ""})
        else:
            result = results[method]
        self.answer(200, {"result": result, "error": None, "id": request["id"]})


class SABnzbd(Fake):
    def do_GET(self):
        from urllib.parse import parse_qs, urlparse
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        if q.get("apikey") != "right":
            return self.answer(200, {"status": False, "error": "API Key Incorrect"})
        if q["mode"] == "version":
            return self.answer(200, {"version": "4.5.1"})
        return self.answer(200, {"config": {
            "misc": {"complete_dir": "/data/usenet/complete", "download_dir": "/data/usenet/incomplete",
                     "enable_tv_sorting": 0, "unwanted_extensions": ["exe", "lnk"], "unwanted_extensions_mode": 0,
                     "action_on_unwanted_extensions": 2, "fail_hopeless_jobs": 1, "safe_postproc": "0"},
            "categories": [{"name": "*", "dir": ""}, {"name": "tv", "dir": "tv"}, {"name": "movies", "dir": "/data/films"}],
            "sorters": [{"name": "Series Sorting", "is_active": 1}, {"name": "Off one", "is_active": 0}]}})


class NZBGet(Fake):
    def do_POST(self):
        import base64
        if self.headers.get("Authorization") != "Basic " + base64.b64encode(b"nzbget:right").decode():
            return self.answer(401, b"Unauthorized")
        method = json.loads(self.body())["method"]
        if method == "version":
            return self.answer(200, {"result": "24.3"})
        options = {"MainDir": "/data/usenet", "DestDir": "${MainDir}/completed", "InterDir": "${MainDir}/intermediate",
                   "AppendCategoryDir": "yes", "Unpack": "no", "Category1.Name": "tv", "Category1.DestDir": "",
                   "Category2.Name": "movies", "Category2.DestDir": "/data/films"}
        return self.answer(200, {"result": [{"Name": k, "Value": v} for k, v in options.items()]})


@pytest.fixture(scope="module")
def servers():
    started = {}
    for key, handler in (("qbittorrent", QBittorrent), ("qbittorrent52", QBittorrent52), ("transmission", Transmission),
                         ("deluge", Deluge), ("sabnzbd", SABnzbd), ("nzbget", NZBGet)):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        started[key] = (server, f"http://127.0.0.1:{server.server_address[1]}")
    yield {key: url for key, (_, url) in started.items()}
    for server, _ in started.values():
        server.shutdown()


def client(key, url, password="right", username="admin"):
    cfg = SimpleNamespace(**{f"{key}_url": url, f"{key}_username": username, f"{key}_password": password,
                             f"{key}_api_key": password, "request_timeout": 5})
    return CLIENTS[key](key, key.capitalize(), cfg)


def test_qbittorrent(servers):
    c = client("qbittorrent", servers["qbittorrent"])
    assert c.version() == "v5.0.0"
    assert c.settings() == {"save_path": "/data/torrents", "incomplete_path": "/data/torrents/incomplete",
                            "categories": {"radarr": "/data/torrents/movies", "tv-sonarr": ""}, "automatic": False,
                            "labels": None, "preallocate": True, "no_login_networks": ["192.168.1.0/24", "10.0.0.0/8"],
                            "seeding": {"ratio": 1.5, "minutes": None, "action": 0}}


def test_qbittorrent_5_2_signs_in(servers):
    assert client("qbittorrent", servers["qbittorrent52"]).version() == "v5.0.0"
    with pytest.raises(ServiceError, match="turned down the username or password"):
        client("qbittorrent", servers["qbittorrent52"], password="wrong").version()


def test_transmission_sends_back_its_session_id(servers):
    c = client("transmission", servers["transmission"])
    assert c.version() == "4.0.5"
    assert c.settings()["incomplete_path"] is None


def test_deluge_connects_its_web_ui_to_the_daemon(servers):
    c = client("deluge", servers["deluge"], username="")
    assert c.version() == "2.1.1"
    assert Deluge.connected
    s = c.settings()
    assert s["save_path"] == "/data/torrents/complete" and s["incomplete_path"] == "/data/torrents/incomplete"
    assert s["categories"] == {"radarr": "/data/torrents/movies", "tv-sonarr": ""} and s["labels"] is True


@pytest.mark.parametrize("key, message", [("qbittorrent", "turned down the username or password"),
                                          ("transmission", "turned down the username or password"),
                                          ("deluge", "turned down the password")])
def test_a_wrong_password(servers, key, message):
    with pytest.raises(ServiceError, match=message):
        client(key, servers[key], password="wrong", username="" if key == "deluge" else "admin").version()


def test_a_client_without_a_password_is_still_connected():
    cfg = SimpleNamespace(qbittorrent_enabled=True, qbittorrent_url="http://192.168.1.10:8080", qbittorrent_password="",
                          qbittorrent_username="", request_timeout=5)
    assert list(connected(cfg)) == ["qbittorrent"]


def test_qbittorrent_without_a_password_says_it_needs_one(servers):
    with pytest.raises(ServiceError, match="wants a username and password"):
        client("qbittorrent", servers["qbittorrent"], password="").version()


def test_sabnzbd(servers):
    c = client("sabnzbd", servers["sabnzbd"])
    assert c.version() == "4.5.1"
    s = c.settings()
    assert s["save_path"] == "/data/usenet/complete" and s["incomplete_path"] == "/data/usenet/incomplete"
    # A category folder is under the completed folder unless it's a full path; the default (*) isn't one
    assert s["categories"] == {"tv": "/data/usenet/complete/tv", "movies": "/data/films"}
    assert s["sorting"] == ["Series Sorting"]
    assert s["unwanted"] == {"mode": "blacklist", "action": "fail", "count": 2}
    assert s["abort_hopeless"] is True and s["verified_only"] is False
    with pytest.raises(ServiceError, match="turned down the API key"):
        client("sabnzbd", servers["sabnzbd"], password="wrong").version()


def test_nzbget(servers):
    c = client("nzbget", servers["nzbget"], username="nzbget")
    assert c.version() == "24.3"
    s = c.settings()
    assert s["save_path"] == "/data/usenet/completed" and s["incomplete_path"] == "/data/usenet/intermediate"
    assert s["categories"] == {"tv": "/data/usenet/completed/tv", "movies": "/data/films"}
    assert s["unpack"] is False
    with pytest.raises(ServiceError, match="turned down the username or password"):
        client("nzbget", servers["nzbget"], password="wrong", username="nzbget").version()


def test_sabnzbd_is_connected_with_an_api_key():
    cfg = SimpleNamespace(sabnzbd_enabled=True, sabnzbd_url="http://192.168.1.10:8080", sabnzbd_api_key="k",
                          request_timeout=5)
    assert type(connected(cfg)["sabnzbd"]).__name__ == "SABnzbd"
