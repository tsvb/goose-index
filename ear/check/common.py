"""Shared by the blind check. Errors never quote a row, a name or a private path."""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WITHIN = 15.0
FLOOR = 0.5            # contract: below this confidence the start is withheld


class Refused(Exception):
    pass


def outside_repo(path: Path) -> Path:
    p = Path(path).resolve()
    if p == REPO or REPO in p.parents:
        raise Refused("marks and draws must be kept outside the repository")
    return p


def read_marks(path) -> tuple[dict[str, tuple[str, float]], int]:
    """{uniqueId: (recordingId, startSec)} and how many rows were left blank (no jam heard)."""
    marks, seen, blank = {}, set(), 0
    try:
        with open(outside_repo(path), newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                uid, rec = r["uniqueId"].strip(), r["recordingId"].strip()
                if not uid and not rec:
                    continue
                if not uid or not rec or uid in seen:
                    raise Refused("a row lacks an ID, or a performance is marked twice")
                seen.add(uid)
                raw = (r["startSec"] or "").strip()
                if not raw:
                    blank += 1
                    continue
                sec = float(raw)
                if not math.isfinite(sec) or sec < 0:
                    raise ValueError
                marks[uid] = (rec, sec)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, csv.Error):
        raise Refused("the marks file could not be read: it needs the columns "
                      "uniqueId,recordingId,startSec with plain seconds") from None
    return marks, blank


def read_maps(paths) -> dict[tuple[str, str], dict]:
    maps = {}
    try:
        for p in paths:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        m = json.loads(line)
                        key = (str(m["uniqueId"]), str(m["recording"]["id"]))
                        if key in maps:
                            raise Refused("the maps hold the same recording of a performance twice")
                        maps[key] = m
    except (OSError, KeyError, ValueError, TypeError):
        raise Refused("the maps file could not be read as contract JSON lines") from None
    return maps


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    p, d = k / n, 1 + z * z / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (mid - half) / d), min(1.0, (mid + half) / d)


def run(fn) -> None:
    """Run a command so that no traceback can show a private row."""
    try:
        fn()
    except Refused as e:
        sys.exit(f"refused: {e}")
    except Exception as e:                                # noqa: BLE001
        sys.exit(f"failed: {type(e).__name__} (details withheld to protect the marks)")
