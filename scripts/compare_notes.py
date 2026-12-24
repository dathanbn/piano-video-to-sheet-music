"""Compare two note lists (.json from falling_notes.py, or .mid) and list every difference.

Usage: python compare_notes.py REFERENCE OTHER [--tol 0.08] [--show 40] [--beats SCORE.beats.json | --warp]

Use it after engraving: REFERENCE = notes.json, OTHER = the MIDI LilyPond made.
--beats (written by notes_to_score.py) converts REFERENCE to score time first, so a
free tempo compares exactly. --warp guesses the alignment instead, for two
recordings without a beats file. A note that is missing here was lost in
quantizing or voicing; an extra one was invented.
"""
import argparse, json
import numpy as np
import midi_io

def load(p):
    return json.load(open(p, encoding="utf-8"))["notes"] if p.endswith(".json") else midi_io.read(p)

def match(A, B, tol):
    """Greedy one-to-one matching by pitch, closest onsets first."""
    by = {}
    for j, n in enumerate(B): by.setdefault(n["p"], []).append(j)
    c = sorted((abs(a["t"] - B[j]["t"]), i, j) for i, a in enumerate(A) for j in by.get(a["p"], []) if abs(a["t"] - B[j]["t"]) <= tol)
    ua, ub, out = set(), set(), []
    for d, i, j in c:
        if i not in ua and j not in ub: ua.add(i); ub.add(j); out.append((i, j))
    return sorted(out)

def align(A, B, tol, warp):
    ta = np.array([n["t"] for n in A]); tb = np.array([n["t"] for n in B])
    B = [dict(n) for n in B]; o = ta[0] - tb[0]
    if not warp:   # the shift most same-pitch pairs agree on: a stray first note must not matter
        by = {}
        for n in B: by.setdefault(n["p"], []).append(n["t"])
        q = np.sort(np.concatenate([n["t"] - np.array(by.get(n["p"], [])) for n in A]))
        if len(q): k = np.searchsorted(q, q + tol) - np.arange(len(q)); i = int(np.argmax(k)); o = float(np.median(q[i:i + k[i]]))
    for n in B: n["t"] += o
    if warp:   # follow the drift outward from the start with a widening local fit
        done = 0.0; end = max(n["t"] for n in B); shift = 0.0; rate = 1.0; t0 = B[0]["t"]; orig = [n["t"] for n in B]
        knots = [(t0, t0)]; w = 4.0; x = t0
        while x < end:
            seg = [k for k, t in enumerate(orig) if x <= t < x + w]
            if seg:
                best = None
                for r in np.linspace(rate * .94, rate * 1.06, 49):
                    for off in np.linspace(-.12, .12, 13):
                        S = [dict(B[k], t=knots[-1][1] + off + (orig[k] - x) * r) for k in seg]
                        m = match([n for n in A if S[0]["t"] - .3 < n["t"] < S[-1]["t"] + .3], S, .06)
                        q = (len(m), -abs(r - rate) - abs(off))
                        if best is None or q > best[0]: best = (q, r, off)
                rate = best[1]; knots[-1] = (x, knots[-1][1] + best[2]); knots.append((x + w, knots[-1][1] + w * rate))
            else: knots.append((x + w, knots[-1][1] + w * rate))
            x += w
        kx, ky = zip(*knots)
        for n, t in zip(B, orig): n["t"] = float(np.interp(t, kx, ky))
    else:
        for _ in range(3):
            m = match(A, B, tol)
            if m:
                o = np.median([A[i]["t"] - B[j]["t"] for i, j in m])
                for n in B: n["t"] += o
    return B

NAMES = "C C# D D# E F F# G G# A A# B".split()
name = lambda p: f"{NAMES[p % 12]}{p // 12 - 1}"

def to_score_time(A, beats):
    j = json.load(open(beats))
    kt, kx = j.get("knots") or (j["beats"], np.arange(len(j["beats"]))); f = lambda t: float((np.interp(t, kt, kx) - j["origin"]) * j["seconds_per_beat"])
    return [dict(n, t=f(n["t"]), d=f(n["t"] + n["d"]) - f(n["t"])) for n in A]

def summary(ref, other, beats, tol=.08):
    """(found, correct, number missing, number extra) of an engraved MIDI against its source."""
    A, B = to_score_time(load(ref), beats), load(other); m = match(A, align(A, B, tol, False), tol)
    return len(m) / len(A), len(m) / len(B), len(A) - len(m), len(B) - len(m)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref"); ap.add_argument("other"); ap.add_argument("--tol", type=float, default=0.08)
    ap.add_argument("--show", type=int, default=40); ap.add_argument("--warp", action="store_true"); ap.add_argument("--beats")
    a = ap.parse_args(); A, B = load(a.ref), load(a.other)
    if a.beats: A = to_score_time(A, a.beats)
    if not A or not B: raise SystemExit(f"{len(A)} notes vs {len(B)} notes: nothing to compare")
    B = align(A, B, a.tol, a.warp); m = match(A, B, a.tol)
    err = np.array([abs(A[i]["t"] - B[j]["t"]) for i, j in m] or [0]) * 1000
    dl = np.array([abs(A[i]["d"] - B[j]["d"]) for i, j in m] or [0]) * 1000
    print(f"reference {len(A)}, other {len(B)}, matched {len(m)}  | found {len(m)/len(A):.1%}, correct {len(m)/len(B):.1%}")
    print(f"onset error median {np.median(err):.0f} ms, 95th pct {np.percentile(err, 95):.0f} ms | length error median {np.median(dl):.0f} ms")
    h = [(A[i].get("hand"), B[j].get("hand")) for i, j in m if A[i].get("hand") and B[j].get("hand")]
    if h: print(f"same hand {np.mean([x == y for x, y in h]):.1%}")
    ia, ib = {i for i, _ in m}, {j for _, j in m}
    d = [(n["t"], "missing", n) for i, n in enumerate(A) if i not in ia] + [(n["t"], "extra  ", n) for j, n in enumerate(B) if j not in ib]
    for t, k, n in sorted(d, key=lambda q: q[0])[:a.show]: print(f"  {k} {name(n['p']):4} at {t:7.2f} s, {n['d']:.2f} s long")
    if len(d) > a.show: print(f"  ... {len(d) - a.show} more")

if __name__ == "__main__":
    main()
