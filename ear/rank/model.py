"""The ranker: a small boosted-tree model on setlist facts, monotone in length.

Audio, when maps exist, enters as a second stage: an adjustment added to the metadata
log-odds. A performance without a map gets no adjustment, so whether a map exists can never
act as a feature (the maps are not made at random, and missingness would leak that).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingClassifier

from .features import NAMES, RISING

SEED = 20261230
CONFIDENCE_FLOOR = 0.5
AUDIO = ["jam_len_min", "jam_share", "peak_height", "build", "n_changes"]
MIN_AUDIO_PICKS = 40      # fewer picked performances with maps than this: audio stays off


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


class MetaRanker:
    def fit(self, X, y):
        self.gbm = [HistGradientBoostingClassifier(
            max_iter=80, learning_rate=0.04, max_leaf_nodes=8, min_samples_leaf=30,
            l2_regularization=5.0, max_features=0.4, early_stopping=False,
            monotonic_cst=[int(n in RISING) for n in NAMES],
            random_state=SEED + k).fit(X, y) for k in range(5)]
        return self

    def logit(self, X):
        return np.mean([_logit(g.predict_proba(X)[:, 1]) for g in self.gbm], axis=0)


class AudioAdjust:
    """score = metadata log-odds + b . z(audio), no intercept; missing audio adds zero."""

    def __init__(self, ridge=10.0):
        self.ridge, self.on = ridge, False

    def fit(self, meta_logit, A, y):
        has = np.isfinite(A).any(axis=1) & np.isfinite(meta_logit)
        self.on = int(y[has].sum()) >= MIN_AUDIO_PICKS
        if not self.on:
            return self
        with np.errstate(invalid="ignore"):
            self.mu = np.array([np.nanmean(c) if np.isfinite(c).any() else 0.0
                                for c in A[has].T])
            self.sd = np.array([np.nanstd(c) if np.isfinite(c).any() else 1.0
                                for c in A[has].T])
        self.sd[self.sd == 0] = 1.0
        Z, m, t = self._z(A[has]), meta_logit[has], y[has]

        def loss(b):
            s = m + Z @ b
            p = 1 / (1 + np.exp(-s))
            return (np.logaddexp(0, s) - t * s).sum() + self.ridge / 2 * b @ b, \
                Z.T @ (p - t) + self.ridge * b
        self.b = minimize(loss, np.zeros(A.shape[1]), jac=True, method="L-BFGS-B").x
        return self

    def _z(self, A):
        return np.nan_to_num((A - self.mu) / self.sd, nan=0.0)

    def add(self, meta_logit, A):
        return meta_logit + self._z(A) @ self.b if self.on else meta_logit


def audio_row(m: dict) -> list[float]:
    """Five audio facts from one contract map; a withheld start gives none of them."""
    nan5 = [math.nan] * len(AUDIO)
    jam = m.get("jam")
    if not jam or (jam.get("confidence") or 0) < CONFIDENCE_FLOOR:
        return nan5
    dur, start = float(m["durationSec"]), float(jam["startSec"])
    end = float(jam["returnSec"]) if jam.get("returnSec") is not None else dur
    e = np.asarray(m.get("energy") or [], float)
    peak = build = math.nan
    a, b = int(start), int(min(end, len(e)))
    if b - a >= 40:
        sm = np.convolve(e[a:b], np.ones(20) / 20, mode="valid")
        peak = sm.max() - np.median(e[:a]) if a >= 20 else math.nan
        build = sm.max() - e[a:a + 30].mean()
    n = sum(1 for c in m.get("changes") or [] if start <= c["sec"] <= end)
    return [(end - start) / 60, (end - start) / dur, peak, build, float(n)]


def load_audio(paths, rows) -> np.ndarray:
    """Audio matrix aligned with rows. Several maps of one performance: the site's choice,
    highest jam confidence, ties to the longer recording."""
    best: dict[str, tuple] = {}
    for p in paths or []:
        with open(Path(p), encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                m = json.loads(line)
                key = ((m.get("jam") or {}).get("confidence") or 0, m["durationSec"])
                if m["uniqueId"] not in best or key > best[m["uniqueId"]][0]:
                    best[m["uniqueId"]] = (key, m)
    A = np.full((len(rows), len(AUDIO)), np.nan)
    for i, r in enumerate(rows):
        if r["uid"] in best:
            A[i] = audio_row(best[r["uid"]][1])
    return A


class Ranker:
    """Metadata model plus the audio slot. `fit` needs rows in date order."""

    def fit(self, X, y, A=None, dates=None):
        self.meta = MetaRanker().fit(X, y)
        self.audio = AudioAdjust()
        if A is not None and np.isfinite(A).any():
            oof = np.full(len(y), np.nan)          # past-only metadata scores to adjust
            cuts = [int(len(y) * q) for q in (0.3, 0.45, 0.6, 0.8, 1.0)]
            if dates is not None:                  # never split a night across folds
                cuts = [next((j for j in range(c, len(y)) if dates[j] != dates[c - 1]), len(y))
                        for c in cuts]
            for lo, hi in zip(cuts, cuts[1:]):
                if hi > lo:
                    oof[lo:hi] = MetaRanker().fit(X[:lo], y[:lo]).logit(X[lo:hi])
            self.audio.fit(oof, A, y)
        return self

    def score(self, X, A=None):
        m = self.meta.logit(X)
        s = m if A is None else self.audio.add(m, A)
        return 1 / (1 + np.exp(-s))
