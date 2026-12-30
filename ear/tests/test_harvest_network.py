"""Inventory and fetch against a local server and a local refusing proxy. No outside host is asked."""
import hashlib
import http.server
import json
import threading
import urllib.parse

import pytest
from test_harvest_fixtures import DATE, SET, item, setlists, show

from harvest import cli, count, fetch, httpc, inventory
from harvest.config import Settings
from harvest.setlists import track_seconds
from harvest.util import read_json, write_json

IDENT = f"goose{DATE}.mk4.flac16"


class Fake(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        s = self.server
        s.seen.append((self.path, dict(self.headers)))
        queue = s.script.get(self.path.split("?")[0])
        step = queue.pop(0) if queue else None
        if step:
            code, headers, body = step
        else:
            code, headers, body = s.route(self)
        self.send_response(code)
        cut = headers.pop("X-Cut", None)
        headers.setdefault("Content-Length", str(len(body)))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body[:int(cut)] if cut else body)
        if cut:
            self.close_connection = True


@pytest.fixture
def server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    srv.seen, srv.script, srv.items, srv.audio = [], {}, {}, {}
    srv.base = f"http://127.0.0.1:{srv.server_address[1]}"

    def route(h):
        p = urllib.parse.urlsplit(h.path)
        q = urllib.parse.parse_qs(p.query)
        def js(o):
            return 200, {"Content-Type": "application/json"}, json.dumps(o).encode()
        if p.path.startswith("/metadata/"):
            return js(srv.items.get(p.path.rsplit("/", 1)[1], {}))
        if p.path == "/services/search/v1/scrape":
            ids = sorted(i for i in srv.items if i != "GooseBand")
            at = int(q.get("cursor", ["0"])[0])
            out = {"items": [{"identifier": i} for i in ids[at:at + 2]], "count": 2, "total": len(ids)}
            if at + 2 < len(ids):
                out["cursor"] = str(at + 2)
            return js(out)
        if p.path == "/advancedsearch.php":
            ids = sorted(i for i in srv.items if i != "GooseBand")
            return js({"responseHeader": {}, "response": {"numFound": len(ids), "start": 0, "docs": [{"identifier": i} for i in ids]}})
        if p.path.startswith("/download/"):
            return 302, {"Location": srv.base + "/node" + p.path[len("/download"):]}, b""
        if p.path.startswith("/node/"):
            body = srv.audio[urllib.parse.unquote(p.path[len("/node/"):])]
            r = h.headers.get("Range")
            if r:
                a = int(r[6:-1])
                return 206, {"Content-Range": f"bytes {a}-{len(body) - 1}/{len(body)}", "Content-Type": "audio/mpeg"}, body[a:]
            return 200, {"Content-Type": "audio/mpeg"}, body
        return 404, {}, b""

    srv.route = route
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def world(server, tmp_path):
    raw = item(IDENT, [(f"t{i:02d}", n, track_seconds(t) + 10) for i, (n, t) in enumerate(SET, 1)])
    for f in raw["files"]:
        if f["name"].endswith((".mp3", ".flac")):
            body = f["name"].encode() * 5000
            server.audio[f"{IDENT}/{f['name']}"] = body
            f["size"], f["md5"] = str(len(body)), hashlib.md5(body).hexdigest()
    server.items = {IDENT: raw, "GooseBand": {"metadata": {"identifier": "GooseBand", "description": "<p>Rules &amp; terms</p>"}, "files": []}}
    s = Settings(data_dir=tmp_path, api_base=server.base, delay_sec=0, templates=[server.base + "/download/{identifier}/{file}"],
                 keep_free_bytes=0)
    write_json(s.setlists_path, setlists([show(1, DATE, SET)]))
    waits = []
    c = httpc.Client(s, sleep=waits.append, host_ok=lambda h: h == "127.0.0.1", schemes=("http",))
    c.waits = waits
    return s, c, server


def quiet(*a):
    pass


def prepared(world, **kw):
    s, c, _ = world
    inventory.run(c, s, log=quiet)
    count.match_all(s, log=quiet)
    return fetch.plan(s, log=quiet, **kw)


def test_inventory_pages_saves_and_resumes(world):
    s, c, srv = world
    for i in range(4):
        srv.items[f"goose2021-01-0{i + 1}.x"] = item(f"goose2021-01-0{i + 1}.x", [("t1", "Arcadia", 900)])
    assert inventory.run(c, s, log=quiet) == {"items": 5, "read": 5, "failed": {}}
    assert "<p>Rules &amp; terms</p>" in (s.harvest_dir / "COLLECTION_NOTICE.txt").read_text()
    assert inventory.run(c, s, log=quiet)["read"] == 0
    agent = srv.seen[0][1]["User-Agent"]
    assert "@" not in agent and "urllib" in agent


def test_inventory_falls_back_to_advancedsearch(world):
    s, c, srv = world
    srv.script["/services/search/v1/scrape"] = [(200, {}, b'{"error": "changed"}')]
    assert inventory.run(c, s, log=quiet)["items"] == 1


def test_a_short_listing_is_an_error(world):
    s, c, srv = world
    srv.script["/services/search/v1/scrape"] = [(200, {}, b'{"items": [], "total": 9}')]
    with pytest.raises(inventory.BadShape):
        list(inventory.scrape(c, s))


def test_count(world):
    s, c, _ = world
    prepared(world)
    out = count.report(s, log=quiet)
    e = out["eligible"]
    assert e["performances"] == 7 and e["timed_picks"] == 1 and e["long_unpicked"] == 2
    assert out["target_sizes"] == {"long_unpicked": 2, "timed_picks": 1}


def test_fetch_picks_the_small_file_and_checks_it(world):
    s, c, srv = world
    jobs = prepared(world)
    assert len(jobs) == 7 and all(j["file"].endswith(".mp3") for j in jobs)
    f = fetch.Fetcher(c, s, log=quiet)
    r = f.run(jobs)
    assert r["settled"] == 7 and not r["stopped"]
    done = read_json(s.harvest_dir / "fetched.json")
    e = done[f"{IDENT}/t01.mp3"]
    assert (s.data_dir / e["path"]).read_bytes() == srv.audio[f"{IDENT}/t01.mp3"]
    n = len(srv.seen)
    assert fetch.Fetcher(c, s, log=quiet).run(jobs)["settled"] == 7 and len(srv.seen) == n


def test_targets_only(world):
    jobs = prepared(world, only="long")
    assert {j["file"] for j in jobs} == {"t02.mp3", "t04.mp3"}


def test_broken_transfer_resumes(world):
    s, c, srv = world
    jobs = prepared(world)[:1]
    path = "/node/" + jobs[0]["key"]
    body = srv.audio[jobs[0]["key"]]
    srv.script[path] = [(200, {"Content-Length": str(len(body)), "X-Cut": "1000"}, body)]
    assert fetch.Fetcher(c, s, log=quiet).run(jobs)["settled"] == 1
    ranges = [h.get("Range") for p, h in srv.seen if p == path]
    assert ranges == [None, "bytes=1000-"]


def test_backoff_honors_retry_after(world):
    s, c, srv = world
    jobs = prepared(world)[:1]
    srv.script["/download/" + jobs[0]["key"]] = [(429, {"Retry-After": "120"}, b""), (503, {}, b"")]
    assert fetch.Fetcher(c, s, log=quiet).run(jobs)["settled"] == 1
    assert max(c.waits) > 100


def test_corrupt_file_is_not_kept(world):
    s, c, srv = world
    jobs = prepared(world)[:1]
    srv.audio[jobs[0]["key"]] = b"x" * jobs[0]["size"]
    r = fetch.Fetcher(c, s, log=quiet).run(jobs)
    assert r["failed"] == 1 and not [p for p in s.audio_dir.rglob("*") if p.is_file()]


def test_budget_and_release(world):
    s, c, srv = world
    jobs = prepared(world)
    s.budget_bytes = int(jobs[0]["size"] * 1.5)
    r = fetch.Fetcher(c, s, log=quiet).run(jobs)
    assert r["settled"] == 1 and "budget" in r["stopped"]
    seen = []
    f = fetch.Fetcher(c, s, after=lambda p, e: seen.append(p.exists()) or True, delete_after=True, log=quiet)
    assert f.run(jobs)["settled"] == 7
    assert seen == [True] * 7 and not [p for p in s.audio_dir.rglob("*") if p.is_file()]
    n = len(srv.seen)
    f.run(jobs)
    assert len(srv.seen) == n


def test_no_fetch_before_the_notice_is_saved(world):
    s, c, _ = world
    with pytest.raises(SystemExit):
        fetch.Fetcher(c, s, log=quiet).run([])


def test_review_items_are_never_planned(world):
    s, c, srv = world
    srv.items[IDENT]["metadata"]["source"] = "SBD"
    assert prepared(world) == []


def test_unsafe_file_names():
    for bad in ("../x.mp3", "/etc/x.mp3", "a/../../x.mp3", "a\\b.mp3", "a\n.mp3", ""):
        assert not fetch.safe_name(bad)
    p = fetch.local_path(Settings(), "goose1", "a b/c.mp3")
    assert p.parent.name == "goose1" and p.suffix == ".mp3"


class RefusingProxy(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_CONNECT(self):
        self.server.asked.append(self.path)
        self.send_response(403, "Forbidden")
        self.end_headers()


@pytest.fixture
def refusing(monkeypatch):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), RefusingProxy)
    srv.asked = []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k in ("HTTPS_PROXY", "https_proxy"):
        monkeypatch.setenv(k, f"http://127.0.0.1:{srv.server_address[1]}")
    for k in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(k, "127.0.0.1")
    yield srv
    srv.shutdown()
    srv.server_close()


def test_refused_node_host_is_named_and_not_retried(world, refusing):
    s, c, srv = world
    jobs = prepared(world)
    node = "ia800001.us.archive.org"
    for j in jobs:
        srv.script["/download/" + j["key"]] = [(302, {"Location": f"https://{node}/1/items/{j['key']}"}, b"")]
    c2 = httpc.Client(s, sleep=quiet, host_ok=lambda h: h == "127.0.0.1" or httpc.archive_host(h), schemes=("http", "https"))
    r = fetch.Fetcher(c2, s, log=quiet).run(jobs)
    assert r["refused_hosts"] == {node: "403 Forbidden"} and node in r["stopped"]
    assert r["hosts_named_by_items_left"] == [node]
    assert refusing.asked == [f"{node}:443"]


def test_another_configured_path_is_tried_once_refused(world, refusing):
    s, c, srv = world
    jobs = prepared(world)[:1]
    node = "ia800001.us.archive.org"
    srv.script["/download/" + jobs[0]["key"]] = [(302, {"Location": f"https://{node}/x"}, b"")]
    s.templates = s.templates + [srv.base + "/node/{identifier}/{file}"]
    c2 = httpc.Client(s, sleep=quiet, host_ok=lambda h: h == "127.0.0.1" or httpc.archive_host(h), schemes=("http", "https"))
    assert fetch.Fetcher(c2, s, log=quiet).run(jobs)["settled"] == 1
    assert len(refusing.asked) == 1


def test_cli_reports_a_refused_host(refusing, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("harvest.config.DATA_DIR", tmp_path)
    assert cli.main(["inventory"]) == 2
    assert "archive.org" in capsys.readouterr().out and refusing.asked == ["archive.org:443"]


def test_redirect_away_from_archive_org_is_refused(tmp_path):
    c = httpc.Client(Settings(data_dir=tmp_path))
    for u in ("https://example.com/x", "https://archive.org.example.com/x", "ftp://archive.org/x", "https://u@archive.org/x"):
        with pytest.raises(httpc.UntrustedRedirect):
            c._check(u)
    assert c._check("http://ia800001.us.archive.org/x")[0].startswith("https://")


def test_two_at_a_time_with_a_command_hook(world, tmp_path):
    s, c, srv = world
    jobs = prepared(world)
    s.concurrency = 9
    f = fetch.Fetcher(c, s, after=cli.command_hook("test -s"), delete_after=False, log=quiet)
    assert f.run(jobs)["settled"] == 7
    assert all(e["features"] is True for e in read_json(s.harvest_dir / "fetched.json").values())
    f = fetch.Fetcher(c, s, after=cli.command_hook("false"), delete_after=True, log=quiet)
    for e in f.state.values():
        e["features"] = False
    f.run(jobs)
    assert len([p for p in s.audio_dir.rglob("*") if p.is_file()]) == 7  # a failed hook never deletes
