"""Paths and settings. Every default can be overridden by an environment variable."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

EAR_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("EAR_DATA_DIR", EAR_DIR / "data"))
DEFAULT_CA = "/root/.ccr/ca-bundle.crt"

COLLECTION = "GooseBand"
ARTIST_NAMES = {"goose", "goose the band"}

# Names no person, project or address: a generic automated client, as asked.
USER_AGENT = "audience-tape-timing-harvester/0.1 (automated client; low rate; python-urllib)"

# A download URL is built from the first template. Others are tried in order only if
# listed in EAR_DOWNLOAD_TEMPLATES (JSON list). Hosts must be archive.org's own.
DEFAULT_TEMPLATES = ["https://archive.org/download/{identifier}/{file}"]


def templates_from_env():
    raw = os.environ.get("EAR_DOWNLOAD_TEMPLATES")
    return json.loads(raw) if raw else list(DEFAULT_TEMPLATES)


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: DATA_DIR)
    collection: str = COLLECTION
    api_base: str = "https://archive.org"
    delay_sec: float = 1.0          # between request starts, across all threads
    timeout_sec: float = 60.0
    max_tries: int = 6
    concurrency: int = 1            # never above 2, see fetch.MAX_CONCURRENCY
    budget_bytes: int = 20 * 10**9  # audio on disk at any moment
    keep_free_bytes: int = 5 * 10**9
    templates: list = field(default_factory=templates_from_env)

    @property
    def harvest_dir(self):
        return Path(self.data_dir) / "harvest"

    @property
    def items_dir(self):
        return self.harvest_dir / "items"

    @property
    def audio_dir(self):
        return Path(self.data_dir) / "audio"

    @property
    def setlists_path(self):
        return Path(self.data_dir) / "setlists.json"
