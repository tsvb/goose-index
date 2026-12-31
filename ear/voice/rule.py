"""The rule in docs/ear/SINGING.md: singing can count against a jam start, and never for one."""
from collections import defaultdict

LEAST = 8.0  # seconds in one sung run
FROM, TO = 10.0, 150.0  # where after the start it must begin


def contradicts(runs, start, end):
    """runs: (from, to) seconds of singing, on the recording's clock. end: the shown return, or the
    end of the song. True when a written passage seems to follow the start."""
    long = sorted((a, b) for a, b in runs if b - a >= LEAST and a < end)
    near = [r for r in long if start + FROM <= r[0] <= start + TO]
    if not near:
        return False
    last = near[-1]
    after = [a for a, _ in long if a > last[0]]
    rest = min(after + [end]) - last[1]
    return rest > near[0][0] - start


def flagged_songs(verdicts):
    """verdicts: (song, contradicts) for each version tested."""
    by = defaultdict(list)
    for song, bad in verdicts:
        by[song].append(bool(bad))
    return {s for s, v in by.items() if (len(v) >= 4 and 2 * sum(v) >= len(v)) or (2 <= len(v) <= 3 and all(v))}


def sung_soon(runs, start: float) -> bool:
    """The stricter test for a start with few versions behind it: any sung run of 8 seconds or
    more beginning in the 150 seconds after it. See docs/ear/SPARSE.md."""
    return any(b - a >= 8 and 0 <= a - start <= 150 for a, b in runs)
