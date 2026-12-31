"""One recording -> small per-half-second features. No audio survives this step."""
from __future__ import annotations
import subprocess
from dataclasses import dataclass, asdict
import numpy as np

SR = 11025
N_FFT = 4096
HOP = 1024
STEP = 0.5  # seconds between feature frames


@dataclass
class Features:
    duration: float
    tuning: float          # semitones away from A440, in [-0.5, 0.5)
    treble: np.ndarray     # (n, 12) chroma 250-2000 Hz
    bass: np.ndarray       # (n, 12) chroma 55-250 Hz
    mel: np.ndarray        # (n, 24) log band energies
    rms: np.ndarray        # (n,) dB
    flux: np.ndarray       # (n,) onset activity
    centroid: np.ndarray   # (n,) Hz, log2
    pulse: np.ndarray      # (n, 24) onset autocorrelation, the tempo fingerprint

    def save(self, path):
        np.savez_compressed(path, **{k: np.asarray(v, dtype=np.float32) for k, v in asdict(self).items()})

    @classmethod
    def load(cls, path):
        with np.load(path) as z:
            d = {k: z[k] for k in z.files}
        d["duration"], d["tuning"] = float(d["duration"]), float(d["tuning"])
        return cls(**d)

    def cut(self, a: float, b: float) -> "Features":
        i, j = int(round(a / STEP)), int(round(b / STEP))
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, np.ndarray):
                d[k] = v[i:j]
        d["duration"] = min(b, self.duration) - a
        return Features(**d)


def decode(path: str, start: float | None = None, length: float | None = None) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-nostdin"]
    if start is not None:
        cmd += ["-ss", str(start)]
    if length is not None:
        cmd += ["-t", str(length)]
    cmd += ["-i", path, "-map", "0:a:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def _stft_mag(y: np.ndarray) -> np.ndarray:
    y = np.pad(y, N_FFT // 2)
    n = 1 + (len(y) - N_FFT) // HOP
    win = np.hanning(N_FFT).astype(np.float32)
    out = np.empty((n, N_FFT // 2 + 1), dtype=np.float32)
    for a in range(0, n, 512):
        idx = np.arange(a, min(n, a + 512))[:, None] * HOP + np.arange(N_FFT)[None]
        out[a:a + len(idx)] = np.abs(np.fft.rfft(y[idx] * win, axis=1))
    return out


def _tuning(mag: np.ndarray, freqs: np.ndarray) -> float:
    """Circular mean of how far spectral peaks sit from the equal-tempered grid."""
    lo, hi = np.searchsorted(freqs, [150, 1500])
    m = mag[::4, lo - 1:hi + 1]
    mid = m[:, 1:-1]
    peak = (mid > m[:, :-2]) & (mid > m[:, 2:]) & (mid > 4 * np.median(mid, axis=1, keepdims=True))
    t, b = np.nonzero(peak)
    if len(t) < 50:
        return 0.0
    l, c, r = (np.log(m[t, b + k] + 1e-9) for k in (0, 1, 2))
    d = 0.5 * (l - r) / np.minimum(l - 2 * c + r, -1e-6)
    f = (b + lo + np.clip(d, -0.5, 0.5)) * SR / N_FFT
    midi = 12 * np.log2(f / 440.0)
    z = np.sum(mid[t, b] ** 0.5 * np.exp(2j * np.pi * midi))
    return float(np.angle(z) / (2 * np.pi))


def _chroma_map(freqs, lo, hi, tuning):
    W = np.zeros((len(freqs), 12), dtype=np.float32)
    ok = (freqs >= lo) & (freqs <= hi)
    midi = 12 * np.log2(np.maximum(freqs, 1) / 440.0) - tuning
    near = np.round(midi)
    w = np.exp(-0.5 * ((midi - near) / 0.2) ** 2)
    W[np.nonzero(ok)[0], (near[ok].astype(int)) % 12] = w[ok]
    return W


def _mel_map(freqs, n=24, lo=60, hi=5200):
    e = np.geomspace(lo, hi, n + 2)
    W = np.zeros((len(freqs), n), dtype=np.float32)
    for i in range(n):
        up = (freqs - e[i]) / (e[i + 1] - e[i])
        dn = (e[i + 2] - freqs) / (e[i + 2] - e[i + 1])
        W[:, i] = np.clip(np.minimum(up, dn), 0, 1)
        if W[:, i].sum() == 0:
            W[np.argmin(abs(freqs - e[i + 1])), i] = 1
        W[:, i] /= W[:, i].sum()
    return W


def extract(y: np.ndarray) -> Features:
    dur = len(y) / SR
    freqs = np.fft.rfftfreq(N_FFT, 1 / SR)
    mag = _stft_mag(y)
    tun = _tuning(mag, freqs)
    # Local whitening: a tape's EQ and the room divide out, the notes stay.
    k = 65
    c = np.cumsum(np.pad(mag, ((0, 0), (k // 2 + 1, k // 2)), mode="edge"), axis=1)
    white = np.log1p(3 * np.maximum(mag / ((c[:, k:] - c[:, :-k]) / k + 1e-6) - 1, 0))
    tre = white @ _chroma_map(freqs, 250, 2000, tun)
    bas = white @ _chroma_map(freqs, 55, 250, tun)
    mel = np.log10(mag ** 2 @ _mel_map(freqs) + 1e-7)
    p = mag ** 2
    rms = p.sum(1)
    cen = np.log2((p @ freqs) / (rms + 1e-9) + 20)
    fl = np.maximum(np.diff(mel, axis=0, prepend=mel[:1]), 0).mean(1)

    fps = SR / HOP
    n = max(1, int(np.ceil(dur / STEP)))
    # Each frame summarizes a 1 s window centered on it.
    csum = lambda x: np.vstack([np.zeros((1, x.shape[1])), np.cumsum(x, axis=0, dtype=np.float64)])
    a = np.clip(((np.arange(n) * STEP - 0.25) * fps).round().astype(int), 0, len(mag) - 1)
    b = np.clip(((np.arange(n) * STEP + 0.75) * fps).round().astype(int), a + 1, len(mag))
    def pool(x):
        x = x if x.ndim == 2 else x[:, None]
        s = csum(x)
        return ((s[b] - s[a]) / (b - a)[:, None]).astype(np.float32)

    # Tempo fingerprint: autocorrelation of the onset curve over 8 s, lags 0.25-1.5 s.
    lags = np.unique(np.round(np.geomspace(0.25, 1.5, 24) * fps).astype(int))
    o = fl - np.convolve(fl, np.ones(21) / 21, "same")
    pulse = np.zeros((n, 24), np.float32)
    for q, L in enumerate(lags[:24]):
        x = np.zeros_like(o)
        x[:-L] = o[:-L] * o[L:]
        s = np.concatenate([[0], np.cumsum(x)])
        aa = np.clip(a - int(3.5 * fps), 0, len(o)); bb = np.clip(b + int(3.5 * fps), 0, len(o))
        pulse[:, q] = (s[bb] - s[aa]) / np.maximum(bb - aa, 1)
    pulse /= np.linalg.norm(pulse, axis=1, keepdims=True) + 1e-9

    return Features(dur, tun, pool(tre), pool(bas), pool(mel), 10 * np.log10(pool(rms)[:, 0] + 1e-9),
                    pool(fl)[:, 0], pool(cen)[:, 0], pulse)
