"""python -m engine.cli extract <audio>   features for one file (the harvester's --after hook)
python -m engine.cli map [--songs ID ...] [--out FILE]   maps for everything with features"""
from __future__ import annotations
import argparse, csv, hashlib, json, os, sys, urllib.parse
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")  # one process per core already; before numpy loads
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from .features import Features, decode, extract, SR
from .align import embed
from .jam import analyze, JamMap, MAX_PARTNERS

ENGINE = "ear-0.1.0"
DATA = Path(os.environ.get("EAR_DATA", Path(__file__).resolve().parent.parent / "data"))


def feature_path(audio: Path) -> Path:
    rel = audio.resolve().relative_to((DATA / "audio").resolve())
    return DATA / "features" / rel.parent / (rel.name + ".npz")


def do_extract(audio: Path) -> int:
    y = decode(str(audio))
    if len(y) < 20 * SR:
        print(f"{audio.name}: under 20 seconds of audio", file=sys.stderr)
        return 1
    out = feature_path(audio)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp.npz")
    extract(y).save(tmp)
    tmp.replace(out)
    return 0


def join(parts: list[Features]) -> Features:
    if len(parts) == 1:
        return parts[0]
    d = {k: np.concatenate([getattr(p, k) for p in parts]) for k in
         ("treble", "bass", "mel", "rms", "flux", "centroid", "pulse")}
    return Features(duration=sum(p.duration for p in parts), tuning=parts[0].tuning, **d)


def versions(data=None) -> list[dict]:
    """Every single- or split-file tie the harvester fetched whose features are all present."""
    data = data or DATA
    perfs = {r["unique_id"]: r for r in csv.DictReader(open(data / "performances.csv"))}
    ties: dict[tuple, dict] = {}
    for e in json.loads((data / "harvest" / "fetched.json").read_text()).values():
        for t in e.get("for", []):
            if t["shape"] != "combined" and len(t["unique_ids"]) == 1:
                x = ties.setdefault((e["identifier"], t["unique_ids"][0]), {"n": t["parts"], "parts": {}})
                x["parts"][t["part"]] = (e["file"], data / "features" / Path(e["path"]).relative_to("audio"))
    out = []
    for (ident, uid), x in ties.items():
        files = [(f, p.with_name(p.name + ".npz")) for _, (f, p) in sorted(x["parts"].items())]
        p = perfs.get(uid)
        if p and len(files) == x["n"] and all(q.exists() for _, q in files):
            out.append({"uniqueId": uid, "songId": p["song_id"], "date": p["show_date"],
                        "id": ident, "file": files[0][0], "features": [q for _, q in files],
                        "listed": seconds(p.get("track_time"))})
    return sorted(out, key=lambda v: (v["songId"], v["date"], v["uniqueId"], v["id"]))


def partners(vs: list[dict], i: int, limit=MAX_PARTNERS) -> list[int]:
    """Other nights only. Another tape of the same night would match straight through the jam.

    One tape per night; half the nearest in time (same arrangement), half spread over the rest.
    """
    seen, pool = {vs[i]["uniqueId"]}, []
    for j in sorted(range(len(vs)), key=lambda j: hashlib.sha1((vs[j]["id"] + vs[j]["file"]).encode()).digest()):
        if vs[j]["uniqueId"] not in seen:
            seen.add(vs[j]["uniqueId"]); pool.append(j)
    if len(pool) <= limit:
        return pool
    day = np.array([np.datetime64(vs[j]["date"]).astype(int) for j in pool])
    order = [pool[k] for k in np.argsort(abs(day - np.datetime64(vs[i]["date"]).astype(int)), kind="stable")]
    near, rest = order[:limit // 2], sorted(order[limit // 2:], key=lambda j: vs[j]["date"])
    far = [rest[int(k)] for k in np.linspace(0, len(rest) - 1, limit - len(near))]
    return near + far


def seconds(t: str | None) -> int | None:
    p = (t or "").split(":")
    return sum(int(x) * 60 ** i for i, x in enumerate(reversed(p))) if all(x.isdigit() for x in p) else None


def lead_in(first_shared: float, duration: float, listed: int | None) -> float:
    """Crowd noise before the song. Versions first agreeing late may only mean a long intro,
    so never trim more than the file runs past the setlist's own time for the song."""
    return min(first_shared, max(0.0, duration - listed) if listed else 30.0)


def as_json(v: dict, m: JamMap) -> dict:
    """The contract's object: times move from the file's clock to the song's."""
    o = lead_in(m.offset, m.duration, v.get("listed"))
    r = lambda x: None if x is None else round(float(max(0, x - o)), 1)
    dur = round(float(m.duration - o), 1)
    e = [int(x) for x in m.energy[int(round(o)):]]
    n = int(np.ceil(dur))
    e = (e + [e[-1] if e else 0] * n)[:n]
    jam = None if m.start is None else {
        "startSec": r(m.start), "low": r(m.low), "high": r(m.high), "confidence": round(m.confidence, 3),
        "returnSec": r(m.ret), "peakSec": r(m.peak)}
    return {"schema": 1, "engine": ENGINE, "uniqueId": v["uniqueId"],
            "recording": {"source": "archive.org", "id": v["id"], "file": v["file"],
                          "url": "https://archive.org/details/" + urllib.parse.quote(v["id"], safe=""),
                          "songOffsetSec": round(o, 1)},
            "durationSec": dur, "energy": e, "jam": jam,
            "changes": [{**c, "sec": r(c["sec"])} for c in m.changes],
            "versionsCompared": m.partners, "score": None}


def settle(maps: list[dict]) -> None:
    """Versions of one song should tell one story. Some songs hold a groove after the last
    verse: chords that every version shares under a melody that none does. When some nights
    call that the jam and others the song, the ear does not know, so all of them say less."""
    got = [m for m in maps if m["jam"]]
    if len(got) < 4:
        return
    early = sum(m["walked"] >= 45 for m in got) / len(got)
    agree = max(early, 1 - early)
    for m in got:
        m["jam"]["confidence"] = round(m["jam"]["confidence"] * min(1.0, max(0.0, (agree - 0.5) / 0.3)), 3)


def some_versions(job) -> list[dict]:
    """Maps for some versions of one song. A much-played song is shared between processes."""
    vs, mine = job
    with_whom = {i: partners(vs, i) for i in mine}
    need = set(mine).union(*with_whom.values())
    F = {i: join([Features.load(p) for p in vs[i]["features"]]) for i in need}
    E, lines = {i: embed(f) for i, f in F.items()}, {}
    out = []
    for i in mine:
        m = analyze(F, i, with_whom[i], E, lines=lines)
        out.append({**as_json(vs[i], m), "walked": m.walked})
    return out


def do_map(out: Path, only=None, workers=None) -> int:
    songs: dict[str, list] = {}
    for v in versions():
        if not only or v["songId"] in only:
            songs.setdefault(v["songId"], []).append(v)
    n = 0
    tmp = out.with_suffix(".tmp")
    by_song: dict[str, list] = {}
    jobs = [(vs, range(a, min(a + 6, len(vs)))) for vs in sorted(songs.values(), key=len, reverse=True)
            for a in range(0, len(vs), 6)]
    with ProcessPoolExecutor(workers or os.cpu_count()) as ex, open(tmp, "w") as fh:
        for (vs, _), maps in zip(jobs, ex.map(some_versions, jobs)):
            by_song.setdefault(vs[0]["songId"], []).extend(maps)
        for maps in by_song.values():
            settle(maps)
            for m in maps:
                del m["walked"]
                fh.write(json.dumps(m) + "\n"); n += 1
    tmp.replace(out)
    print(f"{n} maps from {len(songs)} songs -> {out}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.cli")
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("extract").add_argument("audio", type=Path)
    m = s.add_parser("map"); m.add_argument("--songs", nargs="*"); m.add_argument("--out", type=Path, default=DATA / "maps.jsonl"); m.add_argument("--workers", type=int)
    o = p.parse_args(argv)
    return do_extract(o.audio) if o.cmd == "extract" else do_map(o.out, set(o.songs or []), o.workers)


if __name__ == "__main__":
    sys.exit(main())
