"""python -m harvest.cli setlists|inventory|review|match|count|fetch|release  (run from ear/)"""
import argparse
import json
import shlex
import subprocess
import sys

from . import count, fetch, inventory, setlists
from .config import Settings
from .httpc import Client, GaveUp, ProxyRefused
from .util import printable


def command_hook(command):
    """Run `command <audio path>` without a shell; exit code 0 means the features are saved."""
    argv = shlex.split(command)
    return lambda path, entry: subprocess.run([*argv, str(path)]).returncode == 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m harvest.cli", description="Audience-tape inventory and harvester")
    p.add_argument("--delay", type=float, default=1.0, help="seconds between request starts (at least 0.5)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setlists", help="export setlists from the local Postgres again")
    a = sub.add_parser("inventory", help="list the collection and save every item's metadata")
    a.add_argument("--refresh", action="store_true", help="read items again even if unchanged")
    a.add_argument("--limit", type=int)
    sub.add_parser("match", help="judge each item and tie its files to performances")
    a = sub.add_parser("review", help="list the items a person has to judge, with reasons")
    a.add_argument("--excluded", action="store_true", help="list the excluded items instead")
    sub.add_parser("count", help="how much permitted tape there is")
    a = sub.add_parser("fetch", help="download audio into data/audio")
    a.add_argument("--only", choices=["all", "long", "picks", "targets"], default="targets")
    a.add_argument("--song", action="append")
    a.add_argument("--per-performance", type=int, default=1)
    a.add_argument("--combined", action="store_true", help="also files that hold several songs")
    a.add_argument("--limit", type=int)
    a.add_argument("--concurrency", type=int, choices=[1, 2], default=1)
    a.add_argument("--budget-gb", type=float, default=20)
    a.add_argument("--after", metavar="COMMAND", help="run COMMAND <audio path> on each finished file")
    a.add_argument("--delete-after", action="store_true", help="delete the audio when COMMAND succeeds")
    a.add_argument("--dry-run", action="store_true")
    a = sub.add_parser("release", help="delete fetched audio whose features are saved")
    a.add_argument("key", nargs="+", help="<identifier>/<file> as in data/harvest/fetched.json")
    o = p.parse_args(argv)
    s = Settings(delay_sec=max(0.5, o.delay))

    try:
        if o.cmd == "setlists":
            d = setlists.export(s)
            print(f"{len(d['shows'])} shows, {len(d['songs'])} songs: {s.setlists_path}")
        elif o.cmd == "inventory":
            r = inventory.run(Client(s), s, refresh=o.refresh, limit=o.limit)
            print(json.dumps(r, indent=1))
            return 1 if r["failed"] else 0
        elif o.cmd == "match":
            items = count.match_all(s)
            print(f"{len(items)} items judged and matched: {s.harvest_dir / 'matches.json'}")
        elif o.cmd == "review":
            want = "excluded" if o.excluded else "review"
            for it in count.load_matches(s):
                if it["verdict"] == want:
                    print(f"{it['identifier']}  [{it['kind']}]  source: {printable(it['source'], 160)}")
                    for r in it["reasons"]:
                        print(f"    - {printable(r, 200)}")
        elif o.cmd == "count":
            count.report(s)
        elif o.cmd == "release":
            f = fetch.Fetcher(None, s)
            for k in o.key:
                if k not in f.state or "file" not in f.state[k]:
                    print(f"not a fetched file: {k!r}")
                    return 1
                f.release(k)
        elif o.cmd == "fetch":
            s.concurrency, s.budget_bytes = o.concurrency, int(o.budget_gb * 10**9)
            jobs = fetch.plan(s, o.only, o.song, o.per_performance, o.combined)
            size = sum(j["size"] or 0 for j in jobs)
            print(f"{len(jobs)} files, {size / 1e9:.1f} GB")
            if o.dry_run:
                return 0
            if o.delete_after and not o.after:
                p.error("--delete-after needs --after")
            f = fetch.Fetcher(Client(s), s, after=command_hook(o.after) if o.after else None, delete_after=o.delete_after)
            r = f.run(jobs, o.limit)
            print(json.dumps(r, indent=1))
            return 1 if r["stopped"] or r["failed"] else 0
    except ProxyRefused as e:
        print(f"The session's proxy refuses the host {e.host} ({e.detail}). Allow that host, then run this again.")
        return 2
    except (GaveUp, inventory.BadShape) as e:
        print(f"Stopped: {e}. Run the same command again to resume.")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
