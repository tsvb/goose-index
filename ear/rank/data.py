"""Read-only pull of Goose performances, and the loader every rank command uses.

    python -m rank.data            # writes ear/data/performances.csv

The jam-chart notes and the footnotes are never pulled: both can say outright that an
editor liked the performance.
"""
from __future__ import annotations

import argparse
import csv
import os
import subprocess
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

EAR = Path(__file__).resolve().parents[1]
DEFAULT_CSV = EAR / "data" / "performances.csv"
DEFAULT_DB = "postgres://goose:goose@localhost:5432/goose_almanac"
GOOSE = 1

SQL = f"""copy (
  select p.unique_id, s.show_id, s.show_date, coalesce(s.show_order, 1) as show_order,
         p.song_id, g.name as song, g.is_original::int as is_original, p.set_type, p.set_number,
         p.position, p.track_time, p.transition_id, p.is_jamchart::int as is_jamchart
  from performances p join shows s using (show_id) join songs g using (song_id)
  where s.artist_id = {GOOSE}
  order by s.show_date, show_order, s.show_id, p.position, p.unique_id
) to stdout with csv header"""


def seconds(track_time: str | None) -> float:
    """'M:SS' or 'H:MM:SS' to seconds; nan when the site has no usable length."""
    try:
        parts = [int(x) for x in (track_time or "").split(":")]
    except ValueError:
        return float("nan")
    if len(parts) not in (2, 3):
        return float("nan")
    total = 0
    for x in parts:
        total = total * 60 + x
    return float(total) if total > 0 else float("nan")


def pull(out: Path = DEFAULT_CSV, db: str | None = None) -> Path:
    db = db or os.environ.get("EAR_DATABASE_URL") or DEFAULT_DB
    print(f"reading from {urlsplit(db).hostname} (read only)")
    env = {**os.environ, "PGOPTIONS": "-c default_transaction_read_only=on"}
    res = subprocess.run(["psql", db, "-v", "ON_ERROR_STOP=1", "-c", SQL],
                         capture_output=True, env=env)
    if res.returncode:
        raise SystemExit("psql failed: " + res.stderr.decode()[-300:])
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(res.stdout)
    return out


def load(path: Path = DEFAULT_CSV) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "uid": r["unique_id"], "show": r["show_id"],
                "date": date.fromisoformat(r["show_date"]), "order": int(r["show_order"]),
                "song_id": r["song_id"], "song": r["song"],
                "original": int(r["is_original"]), "set_type": r["set_type"],
                "set": r["set_number"], "pos": int(r["position"] or 0),
                "sec": seconds(r["track_time"]),
                "trans": int(r["transition_id"] or 0), "pick": int(r["is_jamchart"]),
            })
    rows.sort(key=lambda r: (r["date"], r["order"], r["show"], r["pos"], r["uid"]))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db")
    ap.add_argument("--out", type=Path, default=DEFAULT_CSV)
    a = ap.parse_args()
    print(f"{len(load(pull(a.out, a.db)))} performances -> {a.out}")
