"""Run from ear/: python -m voice.run. Measures the recordings in data/voice-sample.json.

Fetches through the harvester (permitted tapes only, one request a second) and deletes each file
once measured. Safe to stop and restart. Needs tensorflow and onnxruntime on top of
requirements.txt, and in data/voice-models/ the Spleeter v1.4.0 2stems weights (spl/) and the
unpacked silero-vad 6.3 wheel (silero/). Took 1.8 s per minute of audio on 3 threads."""
import json
import shutil
from pathlib import Path

import numpy as np

from harvest.config import Settings
from harvest.fetch import Fetcher
from harvest.httpc import Client

from . import measure

DATA = Path(__file__).parent.parent / "data"
OUT = DATA / "voice"


def main():
    s = Settings(data_dir=DATA / "voice-live", delay_sec=1.0, concurrency=2)
    s.harvest_dir.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    shutil.copy(DATA / "harvest/COLLECTION_NOTICE.txt", s.harvest_dir)
    todo = [x for x in json.loads((DATA / "voice-sample.json").read_text()) if not (OUT / f"{x['uid']}.npz").exists()]
    uid = {x["key"]: x["uid"] for x in todo}

    def after(path, e):
        try:
            m = measure.measure(measure.decode(str(path)))
        except Exception as ex:
            print("MEASURE FAILED", e["file"], repr(ex)[:200], flush=True)
            path.unlink(missing_ok=True)
            return False
        np.savez_compressed(OUT / f"{uid[e['identifier'] + '/' + e['file']]}.npz", **m)
        return True

    jobs = []
    for x in todo:
        ident, file = x["key"].split("/", 1)
        jobs.append({"key": x["key"], "identifier": ident, "file": file, "format": x["fmt"], "size": x["bytes"], "md5": x["md5"], "hosts": [], "for": []})
    print(Fetcher(Client(s), s, after=after, delete_after=True).run(jobs))
    print("audio left", [str(p) for p in s.audio_dir.rglob("*") if p.is_file()])


if __name__ == "__main__":
    main()
