"""Barlines from chord changes, for playing with a drifting tempo.

A beat tracker can slip by half a beat and never notice, above all when the bass is
syncopated (3+3+2 and the like). Chords, though, nearly always change on a barline. This
looks for the row of evenly spaced moments where the harmony changes most, and hangs the
beats on it. Used by notes_to_score.py, which keeps it only if it explains the piece better.
"""
import numpy as np

def changes(notes, T):
    """(times, strength 0..1): how much the accompaniment's notes differ after each attack from before it."""
    N = sorted((n for n in notes if n.get("hand") == "L" or n["p"] < 55), key=lambda n: n["t"])
    if len(N) < 16: return np.zeros(0), np.zeros(0)
    t = np.array([n["t"] for n in N]); at = [t[0]]
    for x in t[1:]:
        if x - at[-1] > .06: at.append(x)
    at = np.array(at); p = np.array([n["p"] for n in N])
    def chord(a, b, own=0.):
        k = (t >= a) & (t < b); v = np.zeros(12)
        if k.any(): np.add.at(v, p[k] % 12, 1.); v[p[k].min() % 12] += 1.5
        if own: k = (t >= a) & (t < a + .09); np.add.at(v, p[k] % 12, own)      # the last note of the old chord is not a change
        return v / (np.linalg.norm(v) or 1), k.any()
    s = np.zeros(len(at))
    for i, x in enumerate(at):
        (u, a), (v, b) = chord(x - 2.1 * T, x - .03), chord(x - .03, x + 1.6 * T, 2.5)
        k = (t > x - 1.6 * T) & (t < x + 1.9 * T); low = p[(t > x - .03) & (t < x + .06)].min()
        s[i] = (1 - u @ v if a and b else .3) * (1 if low <= p[k].min() else .4) + (.35 if low <= p[k].min() else 0)    # chords change on a bass note
    return at, s

def find_bars(notes, beats, m, slip=2.5):
    """Best row of barlines on the half beats of a tracked beat, m beats apart. Where the tracker
    slipped, a bar may come out longer or shorter, at a price. Returns (times, contrast, slips)."""
    T = float(np.median(np.diff(beats))); at, s = changes(notes, T)
    if len(at) < 16: return None
    n = 2 * len(beats) - 1; E = np.interp(np.arange(n) / 2, np.arange(len(beats)), beats); S = np.zeros(n); s = (s - s.mean()) / (s.std() or 1)
    k = np.abs(at[:, None] - E[None]).argmin(1); near = np.abs(at - E[k]) < .16 * T
    for i, v in zip(k[near], s[near]): S[i] = v if S[i] == 0 else max(S[i], v)
    S = np.clip(S, -2, 2); D = 2 * m; steps = [d for d in range(D - 3, D + 4)]; V = np.full(n, -1e9); B = np.full(n, -1)
    for i in range(n):
        if i < D: V[i] = S[i]
        for d in steps:
            if i - d >= 0 and V[i - d] + S[i] - (slip * (1 + .25 * abs(d - D)) if d != D else 0) > V[i]: V[i] = V[i - d] + S[i] - (slip * (1 + .25 * abs(d - D)) if d != D else 0); B[i] = i - d
    i = n - D + int(V[n - D:].argmax()); out = [i]
    while B[i] >= 0: i = B[i]; out.append(i)
    out = out[::-1]; b = E[out]
    return b, contrast(at, changes(notes, T)[1], b), [round(float(E[a]), 1) for a, c in zip(out[:-1], out[1:]) if c - a != D], out

def contrast(at, s, bars):
    """How much more the harmony changes at the barlines than anywhere else."""
    d = np.abs(at[:, None] - np.asarray(bars)[None]).min(1) < .07
    return float(s[d].mean() - s[~d].mean()) if d.sum() > 4 and (~d).any() else 0.

def beats_on(notes, beats, row, m):
    """Beats that start a bar at every barline of the row (half-beat numbers from find_bars).
    Returns (beats, how many of them come before the first barline)."""
    T = float(np.median(np.diff(beats))); at, s = changes(notes, T); good = at[s > s.mean()]
    E = lambda k: float(np.interp(k / 2, np.arange(len(beats)), beats)); b = []
    for k in row:                                                    # sit exactly on the chord
        x = E(k); near = good[np.abs(good - x) < .3 * T] if len(good) else good
        b.append(float(near[np.abs(near - x).argmin()]) if len(near) else x)
    out = [E(k) for k in range(row[0] - 2, -1, -2)][::-1]; ph = len(out)
    for k, j, x, y in zip(row[:-1], row[1:], b[:-1], b[1:]):         # inside the bar keep the tracked beat, stretched to fit
        for q in range(m): z = E(k + q * (j - k) / m); out.append(x + (z - E(k)) / (E(j) - E(k)) * (y - x))
    out.append(b[-1]); out += [E(k) for k in range(row[-1] + 2, 2 * len(beats) - 1, 2)]
    out = np.array(out); keep = np.r_[True, np.diff(out) > .3 * T]; return out[keep], ph

def improve(notes, beats, m, ph, meters):
    """Better barlines than 'm beats, starting at beat ph', or None. Returns (beats, m, ph, slips, contrast, old contrast)."""
    T = float(np.median(np.diff(beats))); at, s = changes(notes, T)
    if len(at) < 40: return None
    old = contrast(at, s, beats[ph::m]); c = [(r[1], k, r) for k in meters for r in [find_bars(notes, beats, k)] if r]
    if not c: return None
    v, k, r = max(c, key=lambda x: x[0])
    if v < .4 or v < old + .2 or len(r[2]) > len(r[3]) / 8: return None
    b, first = beats_on(notes, beats, r[3], k); return b, k, first % k, r[2], v, old
