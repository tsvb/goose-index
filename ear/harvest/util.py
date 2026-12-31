"""Small helpers for untrusted metadata and safe file writes."""
import html
import json
import os
import re
import unicodedata
from pathlib import Path

IDENTIFIER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,150}")


def valid_identifier(s):
    return isinstance(s, str) and bool(IDENTIFIER_RE.fullmatch(s)) and ".." not in s


def text(value):
    """A metadata field may be missing, a string, a number or a list of any of these."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "\n".join(t for t in (text(v) for v in value) if t)
    if isinstance(value, dict):
        return ""
    return str(value)


def as_list(value):
    if value is None:
        return []
    return [text(v) for v in value] if isinstance(value, (list, tuple)) else [text(value)]


def plain(value):
    """Metadata text with HTML removed, line structure kept."""
    s = text(value)
    s = re.sub(r"(?i)<\s*(br|/p|/div|/li|/tr|/h\d)\b[^>]{0,200}>", "\n", s)
    s = re.sub(r"<[a-zA-Z/!][^<>]{0,2000}>", " ", s)
    s = html.unescape(s).replace("\r\n", "\n").replace("\r", "\n")
    return unicodedata.normalize("NFKC", s)


def printable(value, limit=200):
    """Safe to show on a terminal: no control or bidi characters, bounded length."""
    s = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in text(value))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[: limit - 3] + "..."


def parse_length(value):
    """archive.org file length: '512.34' seconds, or 'm:ss' / 'h:mm:ss'. None if unusable."""
    s = text(value).strip()
    if re.fullmatch(r"\d+(\.\d+)?", s):
        sec = float(s)
    elif re.fullmatch(r"\d{1,3}(:\d{1,2}){1,2}(\.\d+)?", s):
        sec = 0.0
        for part in s.split(":"):
            sec = sec * 60 + float(part)
    else:
        return None
    return sec if 0 < sec < 86400 else None


def parse_int(value):
    s = text(value).strip()
    return int(s) if re.fullmatch(r"\d{1,18}", s) else None


def write_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    if isinstance(data, bytes):
        tmp.write_bytes(data)
    else:
        tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, path)


def write_json(path, obj):
    write_atomic(path, json.dumps(obj, ensure_ascii=False, indent=1))


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
