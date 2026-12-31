"""Export shows, performances and songs from the local Postgres to JSON, with psql."""
import json
import os
import subprocess
import urllib.parse

from .util import read_json, write_json

DEFAULT_DB = "postgres://goose:goose@localhost:5432/goose_almanac"

SQL = """
select json_build_object(
 'songs', (select json_agg(json_build_object('song_id', song_id, 'name', name) order by song_id) from songs),
 'shows', (select json_agg(x order by x.date, x.show_order, x.show_id) from (
   select s.show_id, s.show_date::text as date, s.show_order, s.notes, v.name as venue, v.city, v.state,
     (select json_agg(json_build_object('unique_id', p.unique_id, 'song_id', p.song_id, 'song', g.name,
        'set', p.set_number, 'position', p.position, 'track_time', p.track_time,
        'transition', p.transition, 'is_jamchart', p.is_jamchart) order by p.position, p.unique_id)
      from performances p join songs g using (song_id) where p.show_id = s.show_id) as performances
   from shows s left join venues v using (venue_id) where s.artist_id = 1) x))
"""


def track_seconds(t):
    if not t:
        return None
    try:
        sec = 0
        for part in t.split(":"):
            sec = sec * 60 + int(part)
        return sec or None
    except ValueError:
        return None


def export(s, log=print):
    db = os.environ.get("EAR_DATABASE_URL", DEFAULT_DB)
    log(f"reading setlists from {urllib.parse.urlsplit(db).hostname} (read-only)")
    env = {**os.environ, "PGOPTIONS": "-c default_transaction_read_only=on"}
    out = subprocess.run(["psql", db, "-X", "-At", "-v", "ON_ERROR_STOP=1", "-c", SQL],
                         env=env, capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(f"psql failed (is Postgres started?): {out.stderr.strip()[:400]}")
    data = json.loads(out.stdout)
    write_json(s.setlists_path, data)
    return data


def load(s, log=print):
    """The shows, each with `performances` in order and `sec` on every performance."""
    data = read_json(s.setlists_path) or export(s, log)
    for sh in data["shows"]:
        sh["performances"] = sh["performances"] or []
        for p in sh["performances"]:
            p["sec"] = track_seconds(p["track_time"])
    return data
