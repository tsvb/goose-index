"""Download the smallest adequate file for each wanted performance, politely and resumably.

State lives in data/harvest/fetched.json, keyed "<identifier>/<file>". A file whose features
are done and whose audio is deleted stays recorded, so it is never downloaded again.
"""
import concurrent.futures
import hashlib
import http.client
import re
import shutil
import threading
import time
import urllib.parse

from . import count, inventory, setlists
from .httpc import GaveUp, HttpError, ProxyRefused, UntrustedRedirect
from .util import read_json, valid_identifier, write_json

MAX_CONCURRENCY = 2
# Smallest first among those that keep enough of the sound. 64 kbps is left out.
PREFER = ["vbr mp3", "ogg vorbis", "opus", "mpeg-4 audio", "mp3", "192kbps mp3", "256kbps mp3", "320kbps mp3",
          "flac", "shorten", "24bit flac"]
EXT = {".mp3", ".ogg", ".opus", ".m4a", ".flac", ".shn"}
UNKNOWN_SIZE = 300 * 10**6
CHUNK = 1 << 18


class Stop(Exception):
    """End the whole run cleanly; everything finished so far is kept."""


def choose(files):
    ok = [f for f in files if not f["private"] and f["format"].strip().lower() in PREFER
          and safe_name(f["name"]) and "." + f["name"].rsplit(".", 1)[-1].lower() in EXT]
    return min(ok, key=lambda f: PREFER.index(f["format"].strip().lower()), default=None)


def safe_name(name):
    return (bool(name) and not name.startswith("/") and "\\" not in name
            and all(p not in ("", ".", "..") for p in name.split("/"))
            and not re.search(r"[\x00-\x1f\x7f]", name))


def local_path(s, ident, name):
    """Never built from the remote file name: a hash, and an extension from a fixed list."""
    ext = "." + name.rsplit(".", 1)[-1].lower()
    if not valid_identifier(ident) or ext not in EXT:
        raise ValueError("unusable name")
    return s.audio_dir / ident / (hashlib.sha256(name.encode()).hexdigest()[:20] + ext)


def plan(s, only="all", songs=None, per_performance=1, include_combined=False, log=print):
    """Files to download, most wanted first. Only eligible items and usable ties."""
    data = setlists.load(s, log)
    long_unpicked, picks = count.targets(data)
    wanted = {"long": long_unpicked, "picks": picks, "targets": long_unpicked | picks}.get(only)
    songs = {x.lower() for x in songs} if songs else None
    cands = {}
    for it in count.load_matches(s):
        if it["verdict"] != "eligible":
            continue
        for t in it["tracks"]:
            if not t["usable"] or (t["shape"] == "combined" and not include_combined):
                continue
            for u, name in zip(t["unique_ids"], t["songs"]):
                if (wanted is None or u in wanted) and (songs is None or name.lower() in songs):
                    cands.setdefault(u, []).append((it, t))
    shape = {"single": 0, "split": 1, "combined": 2}
    order = sorted(cands, key=lambda u: (u not in long_unpicked, u not in picks, u))
    jobs, records = {}, {}
    for u in order:
        taken = set()
        for it, t in sorted(cands[u], key=lambda c: (shape[c[1]["shape"]], -c[1]["confidence"], c[0]["identifier"])):
            if len(taken) >= per_performance:
                break
            if it["source_key"] in taken:
                continue
            ident = it["identifier"]
            if ident not in records:
                raw = read_json(s.items_dir / f"{ident}.json")
                records[ident] = {x["name"]: x for x in inventory.record(ident, raw)["tracks"]}
            picked = [choose(records[ident][n]["files"]) if n in records[ident] else None for n in t["files"]]
            if not all(picked):
                continue
            taken.add(it["source_key"])
            for part, f in enumerate(picked):
                k = f"{ident}/{f['name']}"
                job = jobs.setdefault(k, {"key": k, "identifier": ident, "file": f["name"], "format": f["format"],
                                          "size": f["size"], "md5": f["md5"], "hosts": it["hosts"], "for": []})
                job["for"].append({"unique_ids": t["unique_ids"], "shape": t["shape"], "part": part,
                                   "parts": len(picked), "confidence": t["confidence"]})
    return list(jobs.values())


class Fetcher:
    def __init__(self, client, s, after=None, delete_after=False, log=print):
        """after(path, entry) -> bool runs once per finished file: compute features there.
        If it returns True and delete_after is set, the audio is deleted."""
        self.client, self.s, self.after, self.delete_after, self.log = client, s, after, delete_after, log
        self.state_path = s.harvest_dir / "fetched.json"
        self.state = read_json(self.state_path, {})
        self.lock = threading.Lock()
        self.hook_lock = threading.Lock()
        self.reserved = 0
        self.stop = None
        self.refused = {}

    # -- disk --
    def used(self):
        d = self.s.audio_dir
        return sum(p.stat().st_size for p in d.rglob("*") if p.is_file()) if d.exists() else 0

    def reserve(self, need):
        with self.lock:
            self.s.audio_dir.mkdir(parents=True, exist_ok=True)
            free = shutil.disk_usage(self.s.audio_dir).free
            if self.used() + self.reserved + need > self.s.budget_bytes:
                raise Stop("the audio budget is full: compute features and release files, or raise --budget-gb")
            if free - self.reserved - need < self.s.keep_free_bytes:
                raise Stop("the disk is nearly full")
            self.reserved += need

    def note(self, key, **kw):
        with self.lock:
            self.state.setdefault(key, {}).update(kw)
            write_json(self.state_path, self.state)

    def release(self, key):
        """Delete a file's audio once its features exist."""
        e = self.state[key]
        local_path(self.s, e["identifier"], e["file"]).unlink(missing_ok=True)
        self.note(key, status="released")

    # -- one file --
    def urls(self, job):
        for tpl in self.s.templates:
            yield tpl.format(identifier=urllib.parse.quote(job["identifier"], safe=""),
                             file=urllib.parse.quote(job["file"], safe="/"))

    def one(self, job):
        key = job["key"]
        if self.stop:
            return
        old = self.state.get(key, {})
        path = local_path(self.s, job["identifier"], job["file"])
        if old.get("status") == "released" or (old.get("status") == "done" and path.exists()):
            if old["status"] == "done" and self.after and not old.get("features"):
                self.finish(key, path)
            return
        part = path.with_name(path.name + ".part")
        need = job["size"] or UNKNOWN_SIZE
        try:
            held = max(0, need - (part.stat().st_size if part.exists() else 0))
            self.reserve(held)
        except Stop as e:
            self.stop = self.stop or str(e)
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.download(job, part, need)
            part.replace(path)
        except ProxyRefused as e:
            # Another node would only be refused too: name the host and end the run.
            self.refused[e.host] = e.detail
            self.stop = f"the proxy refuses {e.host} ({e.detail}); it must be allowed before files can be fetched"
            return
        except GaveUp as e:
            self.stop = f"archive.org is not answering: {e}"
            return
        except (HttpError, UntrustedRedirect, BadFile) as e:
            self.note(key, status="failed", error=str(e)[:300], identifier=job["identifier"], file=job["file"])
            self.log(f"failed {key!r}: {e}")
            return
        finally:
            with self.lock:
                self.reserved -= held
        self.note(key, status="done", error=None, identifier=job["identifier"], file=job["file"],
                  format=job["format"], bytes=path.stat().st_size, md5=job["md5"], **{"for": job["for"]},
                  path=str(path.relative_to(self.s.data_dir)), fetched_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        self.finish(key, path)

    def finish(self, key, path):
        if not self.after:
            return
        with self.hook_lock:
            ok = bool(self.after(path, self.state[key]))
        self.note(key, features=ok)
        if ok and self.delete_after:
            self.release(key)

    def download(self, job, part, limit):
        """Try each configured address; within one, resume, then check size and md5."""
        last = None
        for url in self.urls(job):
            for attempt in range(4):
                try:
                    self.stream(url, part, limit)
                    self.verify(job, part)
                    return
                except BadFile as e:
                    part.unlink(missing_ok=True)
                    last = e
                    if attempt >= 1:
                        break
                except (http.client.HTTPException, OSError) as e:
                    if getattr(e, "errno", None) in (28, 13, 30):  # disk full, no permission, read-only
                        raise
                    last = GaveUp(f"{url}: transfer kept breaking ({type(e).__name__}: {e})")  # resume from .part
                except (ProxyRefused, HttpError) as e:
                    last = e
                    break
            # A refused or missing address falls through to the next configured one, if any.
        raise last

    def stream(self, url, part, limit):
        have = part.stat().st_size if part.exists() else 0
        if have and have >= limit:
            if have == limit:
                return
            part.unlink()
            have = 0
        try:
            r = self.client.open(url, {"Range": f"bytes={have}-"} if have else {})
        except HttpError as e:
            if e.status == 416 and have:
                part.unlink()
                raise BadFile("the server rejected the resume point") from None
            raise
        with r:
            if have and not (r.status == 206 and re.match(rf"bytes {have}-", r.headers.get("Content-Range") or "")):
                have = 0
            if (r.headers.get("Content-Type") or "").lower().startswith("text/html"):
                raise BadFile("got a web page, not audio")
            want = r.headers.get("Content-Length")
            got = 0
            with open(part, "ab" if have else "wb") as out:
                while chunk := r.read(CHUNK):
                    got += len(chunk)
                    if have + got > limit:
                        raise BadFile("longer than the size archive.org lists")
                    out.write(chunk)
            if want and want.isdigit() and got < int(want):
                raise ConnectionError("short read")

    def verify(self, job, part):
        size = part.stat().st_size
        if job["size"] is not None and size != job["size"]:
            raise BadFile(f"size {size}, expected {job['size']}")
        if job["md5"]:
            h = hashlib.md5(usedforsecurity=False)
            with open(part, "rb") as f:
                while chunk := f.read(1 << 20):
                    h.update(chunk)
            if h.hexdigest() != job["md5"]:
                raise BadFile("md5 does not match")
        elif job["size"] is None and not size:
            raise BadFile("empty file")

    def run(self, jobs, limit=None):
        if not (self.s.harvest_dir / "COLLECTION_NOTICE.txt").exists():
            raise SystemExit("no saved collection notice: run inventory first, and read the notice")
        todo = [j for j in jobs if not self.settled(j)][:limit]
        workers = max(1, min(MAX_CONCURRENCY, self.s.concurrency))
        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            for f in [pool.submit(self.one, j) for j in todo]:
                f.result()
        left = [j for j in jobs if not self.settled(j)]
        return {"wanted": len(jobs), "settled": len(jobs) - len(left), "left": len(left),
                "failed": sum(1 for j in jobs if self.state.get(j["key"], {}).get("status") == "failed"),
                "stopped": self.stop, "refused_hosts": self.refused,
                "hosts_named_by_items_left": sorted({h for j in left for h in j["hosts"]}) if self.refused else []}

    def settled(self, job):
        e = self.state.get(job["key"], {})
        if e.get("status") == "released":
            return True
        return (e.get("status") == "done" and local_path(self.s, job["identifier"], job["file"]).exists()
                and (not self.after or bool(e.get("features"))))


class BadFile(Exception):
    pass
