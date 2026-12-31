"""Seconds of singing in one measured recording. Settings were fixed on 8 tapes of 2 songs."""
import numpy as np
from scipy.ndimage import uniform_filter1d

STEP = 0.5  # seconds per value


def score(z) -> np.ndarray:
    """z: one file from voice.run. The separated voice's share of the power, times voice detection."""
    share = z["vox"][:, 8:27].sum(1) / (z["mix"][:, 8:27].sum(1) + 1e-12)
    return np.sqrt(uniform_filter1d(np.sqrt(share), 10) * uniform_filter1d(z["vadv"], 10))


def spans(m):
    d = np.diff(np.concatenate([[0], m.astype(int), [0]]))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def sung(z, over=0.2, gap=4.0, least=5.0) -> list[tuple[float, float]]:
    """(from, to) in seconds on the file's clock: gaps up to 4 s bridged, runs under 5 s dropped."""
    m = score(z) > over
    for a, b in spans(~m):
        if a > 0 and b < len(m) and (b - a) * STEP <= gap:
            m[a:b] = True
    return [(float(a * STEP), float(b * STEP)) for a, b in spans(m) if (b - a) * STEP >= least]
