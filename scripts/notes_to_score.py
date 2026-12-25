"""Turn timed notes into a readable LilyPond piano score.

Usage: python notes_to_score.py notes.json|file.mid OUT.ly --title "..." [--composer "..."]
         [--bpm 76] [--meter 4/4] [--downbeat SECONDS] [--key "d minor"] [--keychange "33:es major"]
         [--grid 16|32] [--no-triplets] [--rubato] [--pulse L|R]

A MIDI made by notation software already holds the beat, meter and key: they are used as
they are. For anything played by a person (or read off a video), this
guesses the tempo, beat positions, meter, first downbeat and key, moves the barlines to
where the chords change if that fits clearly better (barlines.py), then quantizes,
splits held notes into a second voice, and writes notes, ties, triplets, rolled
chords and clef changes. READ THE REPORT IT PRINTS: every guess is listed with how
sure it is, and each one has an option that overrides it. Meter and downbeat are the
guesses most often wrong; engrave, look, listen, then rerun with the right values.

--bpm       quarter-note tempo (dotted-quarter tempo for 6/8, 9/8, 12/8)
--downbeat  time in seconds (as in notes.json) of any note that starts a bar
--rubato    follow a changing tempo beat by beat (chosen by itself when needed)
--pulse     best for very free playing over a steady accompaniment: take the beat from
            that hand, whose every attack is one eighth note (bass-chord-chord and the
            like; with --meter 3/4 each is a quarter). Gaps are read as skipped eighths only when the bass pattern agrees.
Keys: --key "Eb major" or "f# minor" (LilyPond names such as "es major" work too).
"""
import argparse, json, os, re
import numpy as np
import barlines, midi_io
from compare_notes import load, name

Q = 24                                                     # ticks per quarter note
LETTERS = "fcgdaeb"; NATURAL = dict(c=0, d=2, e=4, f=5, g=7, a=9, b=11)

# ---------- beat ----------
def groups(notes, tol=.035):
    t, w = [], []
    for n in sorted(notes, key=lambda n: n["t"]):
        v = 1 + (.8 if n["p"] < 52 else 0) + min(1, n["d"])
        if t and n["t"] - t[-1] < tol: w[-1] += v
        else: t.append(n["t"]); w.append(v)
    return np.array(t), np.sqrt(np.array(w))

def grid_score_each(x, T, compound, tol=.03):
    """How well onsets (x, in beats of length T) sit on the beat, rewarding strong positions."""
    tol = tol / T; s = np.full(len(x), -.6)
    lv = ((1, 1.0), (3, .8), (6, .5)) if compound else ((1, 1.0), (2, .8), (4, .5), (3, .45))
    for div, gain in lv:
        e = np.abs(x * div - np.round(x * div)) / div; s = np.maximum(s, (gain + .6) * np.exp(-(e / tol) ** 2 / 2) - .6)
    return s

def grid_score(x, w, T, compound): return float((grid_score_each(x, T, compound) * w).sum() / w.sum())

def tempo_prior(t, T, compound):
    """Comfortable tempo, and a typical note of an eighth or so rather than a half or a 32nd."""
    ioi = np.median(np.diff(t)) / T * (3 / 2 if compound else 1)
    return -.35 * np.log2(60 / T / (66 if compound else 88)) ** 2 - .06 * abs(np.log2(ioi / .5))

def fit_beat(t, w, compound, bpm=None):
    """Best constant beat. Returns (score, T, phase)."""
    span = t[-1] - t[0]; lo, hi = (bpm * .97, bpm * 1.03) if bpm else (40, 190)
    f = np.arange(lo / 60, hi / 60, .12 / max(span, 4)); best = (-9, .5, 0)
    div = 6 if compound else 4
    R = np.array([abs((w * np.exp(2j * np.pi * t * div * q)).sum()) for q in f]) / w.sum()
    if not compound: R = np.maximum(R, .9 * np.array([abs((w * np.exp(2j * np.pi * t * 3 * q)).sum()) for q in f]) / w.sum())
    for i in np.argsort(-R)[:60]:
        T = 1 / f[i]; ph = -np.angle((w * np.exp(2j * np.pi * t * div / T)).sum()) / (2 * np.pi)
        for k in range(div):
            p = (k - ph) * T / div; prior = 0 if bpm else tempo_prior(t, T, compound)
            s = grid_score((t - p) / T, w, T, compound) + prior
            if s > best[0]: best = (s, T, p)
    s, T, p = best                                         # polish by least squares on the grid
    for _ in range(4):
        x = (t - p) / T * div; k = np.round(x); ok = np.abs(x - k) < .25
        if ok.sum() > 8: b, a = np.polyfit(k[ok] / div, t[ok], 1); T, p = b, a
    return best[0], T, p

def residual(t, beats, compound):
    x = np.interp(t, beats, np.arange(len(beats))); T = np.interp(t, beats[:-1], np.diff(beats)); e = np.full(len(t), 9.)
    for d in ((6,) if compound else (4, 3)): e = np.minimum(e, np.abs(x * d - np.round(x * d)) / d)
    return e * T

def track(t, w, compound, bpm=None, dt=.01):
    """Beats through a drifting tempo: of all beat sequences, the one whose beats and
    subdivisions explain the onsets best, with a cost for changing speed (Viterbi)."""
    lo, hi = (bpm * .72, bpm * 1.38) if bpm else (44, 176)
    P = np.unique(np.round(60 / np.geomspace(hi, lo, int(np.log(hi / lo) / .025)) / dt).astype(int)); J = len(P); big = P.max()
    t0 = t[0] - big * dt; N = int((t[-1] - t0) / dt) + 2 * big; S = np.zeros((N + big, J)); o = np.round((t - t0) / dt).astype(int)
    for j, L in enumerate(P):                              # S[i, j]: value of one beat of length L starting at i
        g = grid_score_each(np.arange(L) / L, L * dt, compound, .035) + (0 if bpm else tempo_prior(t, L * dt, compound))
        for k, q in zip(o, w): S[max(0, k - L + 1):k + 1, j] += (g[::-1] * q)[max(0, L - 1 - k):]
    lr = np.log(P * dt); pen = 60 * (lr[:, None] - lr[None]) ** 2; V = np.zeros((N + big + 1, J)); nxt = np.zeros((N + big + 1, J), int); best = V.copy()
    for i in range(N - 1, -1, -1):
        V[i] = S[i] + best[np.minimum(i + P, N + big), np.arange(J)]
        m = V[i][None] - pen; nxt[i] = m.argmax(1); best[i] = m[np.arange(J), nxt[i]]
    first = slice(0, big); i, j = np.unravel_index(np.argmax(V[first]), V[first].shape); out = [i]
    while i < N - 1:
        i2 = i + P[j]
        if i2 >= N: break
        j = nxt[i2, j]; i = i2; out.append(i)
    b = np.array(out) * dt + t0
    for k in range(1, len(b) - 1):                         # settle each beat on the notes that sit on it
        near = np.abs(t - b[k]) < .035
        if near.any(): b[k] = .5 * b[k] + .5 * np.average(t[near], weights=w[near])
    while len(b) > 2 and b[1] <= t[0] + .03: b = b[1:]
    return b

def attacks(notes, hand, tol=.09):
    """Onsets of one hand, and which of them are bass notes (well below what follows)."""
    g = []
    for n in sorted((n for n in notes if n["hand"] == hand), key=lambda n: n["t"]):
        if g and n["t"] - g[-1][0] < tol: g[-1][1] = min(g[-1][1], n["p"])
        else: g.append([n["t"], n["p"]])
    t, p = np.array([x[0] for x in g]), np.array([x[1] for x in g] + [g[-1][1]] if g else [])
    return t, np.array([p[i + 1] - p[i] >= 5 and (i == 0 or p[i - 1] - p[i] >= 3) for i in range(len(t))], bool)

def bass_period(bass):
    """Attacks from one bass note to the next, and how regular that is."""
    d = np.diff(np.flatnonzero(bass))
    if len(d) < 8: return 0, 0.
    k = np.bincount(d); return int(k.argmax()), float(k.max() / len(d))

def pulse_knots(notes, hand, compound):
    """(times, positions in beats) of the accompaniment's attacks. Each attack is one eighth
    after the last, unless the gap and the place of the bass notes both say some were skipped."""
    t, bass = attacks(notes, hand); three = bass_period(bass)[0] % 3 == 0; per = 3 if compound or three else 2; n = len(t)
    if n < 12: raise SystemExit("--pulse: that hand plays too few notes to carry the beat")
    if bass_period(bass)[0] % per: print("        --pulse: bass notes do not come once a beat; check the bars closely")
    g = np.diff(t); m = np.array([np.median(g[max(0, i - 6):i + 7]) for i in range(n - 1)])
    e = np.array([[(1. if b else -.6) if r == 0 else (-.5 if b else 0.) for r in range(per)] for b in bass])
    V = np.full((n, per), -1e9); V[0] = e[0]; back = np.zeros((n, per), int)
    for i in range(1, n):
        for r in range(per):
            w = g[i-1] / m[i-1]; ks = list(range(1, 2 * per + 1)); far = int(round(w))
            if w > 8: ks += range(far - per, far + per + 1)   # the pattern stopped for a while (a cadenza, a solo)
            c = [V[i-1, (r - k) % per] - 1.5 * abs(np.log2(w / k)) - min(k - 1., 1.5 if w > 8 else 99) for k in ks]
            j = int(np.argmax(c)); back[i, r] = ks[j]; V[i, r] = c[j] + e[i, r]
    r = int(V[-1].argmax()); step = []
    for i in range(n - 1, 0, -1): step.append(back[i, r]); r = (r - back[i, r]) % per
    return t, (r + np.r_[0, np.cumsum(step[::-1])]) / (1 if three and not compound else per)     # bass-chord-chord in 3/4: each is a quarter

def pulse_beats(notes, hand, compound):
    """Beats from the accompaniment, plus knots (time -> beat number) for warping everything else."""
    t, x = pulse_knots(notes, hand, compound); T = (t[-1] - t[0]) / (x[-1] - x[0]); end = max(n["t"] + n["d"] for n in notes)
    a = int(np.ceil(max(0, t[0] - min(n["t"] for n in notes)) / T)) + 1; b = int((end - t[-1]) / T) + 3
    t = np.r_[t[0] - (x[0] + a) * T, t, t[-1] + b * T]; x = np.r_[-a, x, x[-1] + b] + a
    return np.interp(np.arange(int(x[-1]) + 1), x, t), (t, x)

def warp(notes, beats, knots):
    """Copies of the notes, moved so that the accompaniment divides every beat evenly."""
    f = lambda t: float(np.interp(np.interp(t, *knots), np.arange(len(beats)), beats))
    return [dict(n, t=f(n["t"]), d=max(.01, f(n["t"] + n["d"]) - f(n["t"]))) for n in notes]

def auto_pulse(notes, a):
    """For free playing: a hand that keeps one bass pattern going through most of the piece
    tells the beat better than any tracking. Returns (hand, compound) or None."""
    span = notes[-1]["t"] - notes[0]["t"]
    for h in "LR":
        t, bass = attacks(notes, h); q, r = bass_period(bass)
        if r < .7 or q not in (2, 3, 4, 6) or len(t) < 40 or np.minimum(np.diff(t), 2).sum() < .7 * span: continue
        c = q % 3 == 0 and not (a.meter and not a.meter.endswith("/8"))
        if a.meter and a.meter.endswith("/8") != c: continue
        x = pulse_knots(notes, h, c)[1]; one = np.diff(x) / np.diff(x).min()
        if (one < 1.1).mean() > .9: return h, c

def on_grid(notes):
    """True if a MIDI's notes sit on its own quarter-note grid, so it was written, not played."""
    x = np.array([n["q"] for n in notes]); e = np.min([np.abs(x * d - np.round(x * d)) / d for d in (8, 6)], axis=0)
    return bool((e < .012).mean() > .93)

def written_beats(song, compound, bpb):
    """Beats of a written MIDI. Only where the bar starts is open: files with a pickup often don't say."""
    notes = song["notes"]; u = 1.5 if compound else 1.; end = max(n["qe"] for n in notes); best = None
    # one weight per attack, not per note: long notes and real bass notes are strong, thick chords are not
    hold = {}
    for n in notes: k = round(n["q"], 3); hold[k] = max(hold.get(k, 0), n["qe"] - n["q"])
    t, bass = attacks(notes, "L"); T = np.array([n["t"] for n in notes])
    low = {round(notes[int(np.abs(T - k).argmin())]["q"], 3) for k in t[bass]} if len(t) else set()
    x = np.array(sorted(hold)); w = np.array([.5 + min(2, hold[k]) + (3 if k in low else 0) for k in x])
    on = lambda sub: float(w[np.abs((x - sub) / u - np.round((x - sub) / u)) * u < .02].sum() / w.sum()) + (.08 if sub == 0 else 0)
    for sub in [max(np.arange(0, u, .5), key=on)]:         # where the weight falls is a beat
        q = np.arange(sub - u, end + 2 * u, u); beats = np.array([song["sec"](x) for x in q]); C = []
        for v, m, ph in find_meter(notes, beats, None, None, bpb):
            C.append((v + (.3 if abs((q[ph] / (m * u)) % 1) < .01 else 0), m, ph))    # bars usually count from the start
        C.sort(reverse=True)
        if best is None or C[0][0] > best[1][0][0]: best = (beats, C, q)
    return best

def find_beats(notes, a, compound):
    t, w = groups(notes); s, T, p = fit_beat(t, w, compound, a.bpm); end = max(n["t"] + n["d"] for n in notes)
    first = np.floor((t[0] - p) / T + .02); const = p + (first + np.arange(int((end - t[0]) / T) + 4)) * T
    r = residual(t, const, compound); good = float((r < .03).mean()); steady = good > .85 and not a.rubato
    if steady: return const, s, True, good
    b = track(t, w, compound, a.bpm); g = float((residual(t, b, compound) < .035).mean())
    while b[-1] < end: b = np.r_[b, 2 * b[-1] - b[-2]]
    return b, s, False, g

def find_meter(notes, beats, want, downbeat, bpb=None):
    """Beats per bar and which beat starts a bar, from bass notes, long notes and harmony changes."""
    n = len(beats); s = np.zeros(n); pcs = np.zeros((n, 12)); per = np.diff(beats).mean()
    for q in notes:
        x = np.interp(q["t"], beats, np.arange(n)); k = int(round(x))
        if k < n and abs(x - k) < .12: s[k] += .5 + min(2, q["d"] / per) * .5 + (1.6 if q["p"] < 50 else .5 if q["p"] < 57 else 0)
        for j in range(int(x), min(n, int(x + q["d"] / per) + 1)): pcs[j, q["p"] % 12] += 1
    u = pcs / np.maximum(1e-9, np.linalg.norm(pcs, axis=1, keepdims=True))
    ch = np.array([0] + [1 - u[max(0, i-2):i].mean(0) @ u[i:i+2].mean(0) for i in range(1, n)]); s = np.minimum(s, np.percentile(s, 95)); s = s / (s.std() or 1) + 1.5 * ch / (ch.std() or 1)
    c = []
    for m in ([bpb] if bpb else [4, 3]):
        for ph in range(m):
            if downbeat is not None and round(np.interp(downbeat, beats, np.arange(n))) % m != ph: continue
            on = np.arange(n) % m == ph; v = s[on].mean() - s[~on].mean()
            if m == 4: v = v + .25 * (s[np.arange(n) % 4 == (ph + 2) % 4].mean() - s[np.arange(n) % 2 != ph % 2].mean())
            c.append((float(v), m, ph))
    c.sort(reverse=True); return c

# ---------- pitch ----------
def ring(notes, beats, ph, bpb, pedal):
    """Notes heard in a recording end when the finger lifts, though the pedal or the music
    carries them on. Write them out to the hand's next note, and stop held ones at the barline."""
    x = lambda t: float(np.interp(t, beats, np.arange(len(beats)))); T = lambda k: float(np.interp(k, np.arange(len(beats)), beats)); down = lambda t: any(a <= t <= b for a, b in pedal)
    for h in "LR":
        H = sorted((n for n in notes if n["hand"] == h), key=lambda n: n["t"]); at = []
        for n in H:
            if not at or n["t"] - at[-1] > .07: at.append(n["t"])
        for n in H:
            a, end = x(n["t"]), x(n["t"] + n["d"]); nx = next((x(t) for t in at if t > n["t"] + .07), 1e9)
            bar = ph + (np.floor((a + .1 - ph) / bpb) + 1) * bpb
            if end - a < 1.6 and (h == "L" or nx - end <= 1 or down(n["t"] + n["d"])): e = nx
            else: e = min(end, nx) if end - a < 1.6 else end
            stop = bar if bar - a > 1.1 else max(bar, min(nx, bar + bpb))       # a note tied into the next bar may stay
            n["d"] = max(.05, min(T(max(a + .2, min(e, stop))) - n["t"], 30))

def find_key(notes):
    M = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]; m = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
    h = np.zeros(12)
    for n in notes: h[n["p"] % 12] += min(2, n["d"]) + .1
    r = sorted(((np.corrcoef(np.roll(pr, k), h)[0, 1], k, mode) for k in range(12) for pr, mode in ((M, "major"), (m, "minor"))), reverse=True)
    return r

def key_from(k, mode):
    """(fifths, tonic name): the spelling with the fewest accidentals."""
    f = ((k + (3 if mode == "minor" else 0)) * 7 + 5) % 12 - 5
    return f, lof_name(f + (3 if mode == "minor" else 0))

def lof_name(l):
    """Dutch note name of a position on the line of fifths (C = 0)."""
    x, acc = LETTERS[(l + 1) % 7], (l + 1) // 7
    return x + ("is" * acc if acc > 0 else {"e": "s", "a": "s"}.get(x, "es") + "es" * (-acc - 1) if acc < 0 else "")

def parse_key(s):
    """'es major', and also 'Eb major', 'F# minor', 'Bbm'."""
    m = re.fullmatch(r"\s*([A-Ga-g])(#|♯|b|♭|is|es|s)?\s*(major|minor|maj|min|m)?\s*", s)
    if not m: raise SystemExit(f'Key not understood: "{s}". Write it like "Eb major" or "f# minor".')
    x, acc = m[1].lower(), {"#": "is", "♯": "is", "b": "es", "♭": "es", "s": "es"}.get(m[2], m[2] or "")
    nm = {"ees": "es", "aes": "as"}.get(x + acc, x + acc); mode = "minor" if (m[3] or "major") in ("minor", "min", "m") else "major"; acc = nm[1:].replace("ees", "es").count("is") - (nm[1:].count("es") or (1 if nm in ("es", "as") else 0))
    l = LETTERS.index(nm[0]) - 1 + 7 * acc; return l - (3 if mode == "minor" else 0), nm, mode

def spell(p, fifths, mode):
    lo = fifths - (2 if mode == "minor" else 3); l = (p * 7 - lo) % 12 + lo; x = LETTERS[(l + 1) % 7]; acc = (l + 1) // 7
    o = (p - acc - NATURAL[x]) // 12 - 4; return lof_name(l) + ("'" * o if o > 0 else "," * -o)

# ---------- quantize ----------
def quantize(notes, beats, unit, grid, triplets):
    """Adds start/end ticks (s, e). Beats with triplets are chosen per hand and beat."""
    n = len(beats); pos = lambda t: np.interp(t, beats, np.arange(n)); T = np.median(np.diff(beats)); fine = Q * 4 // grid
    for h in "RL":
        H = sorted((q for q in notes if q["hand"] == h), key=lambda q: (q["t"], q["p"])); i = 0
        for q in H: q["x"] = float(pos(q["t"])); q["arp"] = False
        while i < len(H):                                  # rolled chords: rising, fast, all held together
            j = i + 1; lim = min(.075, .45 * T * fine / unit)
            while j < len(H) and .012 < H[j]["t"] - H[j-1]["t"] < lim and H[j]["p"] > H[j-1]["p"]: j += 1
            g = H[i:j]
            if len(g) >= 3 and min(q["t"] + q["d"] for q in g) > g[-1]["t"] + .1:
                xs = [g[0]["x"], g[-1]["x"]]; x = min(xs, key=lambda v: abs(v * unit / fine - round(v * unit / fine)))
                for q in g: q["x"] = x; q["arp"] = True
            i = j if len(g) >= 3 else i + 1
        kind = {}
        if triplets and unit == Q:
            by = {}
            for x in sorted({round(q["x"], 3) for q in H}): by.setdefault(int(np.floor(x + .06)), []).append(x)
            for k, xs in by.items():
                f = np.array(xs) - k; err = lambda d: np.abs(f * d - np.round(f * d)) / d
                e4, e3, e6 = err(24 / fine), err(3), err(6); mid = ((np.abs(f - 1/3) < .07) | (np.abs(f - 2/3) < .07)).sum()
                if len(xs) >= 5 and e6.max() < .05 and e6.mean() < .6 * e4.mean(): kind[k] = 4
                elif mid and e3.max() < .09 and e3.mean() < .55 * e4.mean(): kind[k] = 8
            for k in [k for k in kind if len(by[k]) == 1 and kind.get(k - 1) != 8 and kind.get(k + 1) != 8]: del kind[k]
        def snap(x, late=False):
            k = int(np.floor(x + (.0 if late else .06))); g = kind.get(k, fine); return k * unit + int(round((x - k) * unit / g)) * g
        for q in H:
            q["s"] = snap(q["x"]); q["e"] = max(snap(float(pos(q["t"] + q["d"])), True), q["s"] + kind.get(q["s"] // unit, fine))
    seen = {}; out = []
    for q in sorted(notes, key=lambda q: (q["s"], q["p"], -q["e"])):   # one key cannot sound twice at once
        k = (q["s"], q["p"])
        if k in seen: seen[k]["e"] = max(seen[k]["e"], q["e"]); continue
        seen[k] = q; out.append(q)
    last = {}
    for q in out:
        if q["p"] in last and last[q["p"]]["e"] > q["s"]: last[q["p"]]["e"] = q["s"]
        last[q["p"]] = q
    return out, len(notes) - len(out)

# ---------- voices ----------
def voices(H, bar, nbars):
    """Per bar two lists of pieces (start, end, pitch, tie_in, tie_out, arp), ticks inside the bar."""
    bars = [[] for _ in range(nbars)]; cut = 0
    for q in H:
        a = q["s"]
        while a < q["e"]:
            b = a // bar; z = min(q["e"], (b + 1) * bar); bars[b].append(dict(a=a - b*bar, b=z - b*bar, p=q["p"], tin=a > q["s"], tout=z < q["e"], arp=q["arp"] and a == q["s"])); a = z
    out, prev = [], {}
    for P in bars:
        on = sorted({x["a"] for x in P}); held = []
        for x in P:
            nxt = next((o for o in on if o > x["a"]), bar); over = min(x["b"], bar) - nxt
            x["over"] = nxt < bar and over >= Q / 2 and over >= .3 * (x["b"] - x["a"])
        S = [x for x in P if x["over"]]; M = [x for x in P if not x["over"]]
        # a note struck together with a held one belongs to it unless something moves above/below it
        mv = {x["a"] for x in M}
        for x in list(M):
            mates = [s for s in S if s["a"] == x["a"] and abs(s["b"] - x["b"]) <= Q / 4]
            if mates: M.remove(x); S.append(x)
        was = {x["p"]: prev.get(x["p"], 0) for x in P if x["tin"]}
        if not S or not M:
            v = 1 if was and all(was.values()) else 0; V = [[], []]; V[v] = P
        else:
            up = np.mean([x["p"] for x in S]) >= np.mean([x["p"] for x in M]); V = [S, M] if up else [M, S]
            fits = lambda V: sum(was[x["p"]] == i for i in (0, 1) for x in V[i] if x["tin"])
            if fits(V[::-1]) > fits(V) and abs(np.mean([x["p"] for x in S]) - np.mean([x["p"] for x in M])) < 5: V = V[::-1]
        for i in (0, 1):                                   # ties need both ends in one voice
            for x in V[i]:
                if x["tin"] and was.get(x["p"], i) != i: x["broken"] = True; cut += 1
        prev = {x["p"]: i for i in (0, 1) for x in V[i] if x["tout"]}; out.append(V)
    return out, cut

def chords(P, bar):
    """Pieces of one voice to consecutive (start, end, pieces) with no overlaps."""
    st = sorted({x["a"] for x in P}); out = []; t = 0
    for i, a in enumerate(st):
        C = [x for x in P if x["a"] == a]; nxt = st[i + 1] if i + 1 < len(st) else bar; e = min(nxt, max(x["b"] for x in C))
        if nxt - e <= Q / 2: e = nxt                        # small gaps are touch, not rests
        if a > t: out.append((t, a, None))
        out.append((a, e, C)); t = e
    if t < bar: out.append((t, bar, None))
    return out

# ---------- writing ----------
DUR = {144: "1.", 96: "1", 72: "2.", 48: "2", 36: "4.", 24: "4", 18: "8.", 12: "8", 6: "16", 3: "32"}
def split(a, b, bar, compound, rest):
    out = []
    while a < b:
        for d in DUR:
            if d > b - a: continue
            if compound:
                if a % 36 == 0: ok = d in (144, 72, 36) and (d < 144 or a == 0) or d < 36 and d != 18 + 0 * rest
                else: ok = a % 36 + d <= 36 and (a % 12 == 0 and d in (24, 12, 6) or d <= 12 - a % 12)
            elif rest: ok = d in (96, 48, 24, 12, 6, 3) and a % d == 0
            elif a % 24 == 0:
                ok = d <= 96 and (d != 96 or a == 0) and (d != 72 or a in (0, 24)) and not (d == 36 and bar == 96 and a % 48 == 24)
            elif a % 12 == 0: ok = d <= 12 or d == 24 and (a + 12) % 48 != 0 or d == 36 and a % 48 == 12
            elif a % 6 == 0: ok = d <= 6 or a % 24 == 6 and d in (12, 18)
            else: ok = d == 3
            if ok: break
        else: d = 3
        out.append((a, d)); a += d
    return out

def write_voice(P, bar, compound, names, spacer, start=0):
    if not P: return f"s1*{bar - start}/96" if spacer else " ".join("r" + DUR[d] for _, d in split(start, bar, bar, compound, True)) if start else f"R1*{bar}/96"
    ev = chords(P, bar); trip = set()
    if not compound:
        for a, b, _ in ev:
            for x in (a, b):
                if x % 3: trip.add(x // Q)
                elif x % 4 == 0 and x % 6: trip.add(x // Q)
    cells = []                                             # (start, length, written value, pieces, is last cell of event, tuplet?)
    for a, b, C in ev:
        if b <= start: continue
        a = max(a, start); x = a; mine = []
        while x < b:
            k = x // Q
            if k in trip and not (x % Q == 0 and b - x >= Q):
                z = min(b, (k + 1) * Q)
                while x < z:
                    d = next(d for d in (16, 12, 8, 4) if d <= z - x and (d != 16 or x % Q in (0, 8))); mine.append((x, {16: "4", 12: "8.", 8: "8", 4: "16"}[d], True)); x += d
            else:
                z = min([b] + [m * Q for m in trip if m * Q > x and not (b >= (m + 1) * Q)])
                mine += [(s, DUR[d], False) for s, d in split(x, z, bar, compound, C is None)]; x = z
        cells += [(s, w, C, i == 0, i == len(mine) - 1, tr) for i, (s, w, tr) in enumerate(mine)]
    out, open_ = [], None
    for s, w, C, first, last, tr in cells:
        k = s // Q if tr else None
        if open_ is not None and k != open_: out.append("}"); open_ = None
        if tr and open_ is None: out.append("\\tuplet 3/2 {"); open_ = k
        if C is None: out.append(("s" if spacer else "r") + w); continue
        C = sorted({x["p"]: x for x in C}.values(), key=lambda x: x["p"]); tie = [(x["tout"] if last else True) for x in C]; nm = [names(x["p"]) for x in C]
        arp = "\\arpeggio" if first and len(C) > 2 and any(x["arp"] for x in C) else ""
        if len(C) == 1: out.append(nm[0] + w + ("~" if tie[0] else ""))
        elif all(tie): out.append("<" + " ".join(nm) + ">" + w + "~" + arp)
        else: out.append("<" + " ".join(q + ("~" if z else "") for q, z in zip(nm, tie)) + ">" + w + arp)
    if open_ is not None: out.append("}")
    return " ".join(out)

def staff_music(H, hand, bar, nbars, compound, keys, start):
    V, cut = voices(H, bar, nbars); v1, v2 = [], []; clef = "treble" if hand == "R" else "bass"; mode = None; key = None
    for b, (A, B) in enumerate(V):
        f = [k for k in keys if k[0] <= b][-1]; names = lambda p: spell(p, f[1], f[3]); pre = ""
        if f is not key: pre += f"\\key {f[2]} \\{f[3]} "; key = f
        ps = [x["p"] for x in A + B]
        if ps:
            want = clef
            if clef == "bass" and min(ps) >= 55 and np.mean(ps) >= 62: want = "treble"
            elif clef == "treble" and max(ps) <= 65 and np.mean(ps) <= 57: want = "bass"
            if want != clef or b == 0: pre += f"\\clef {want} "; clef = want
        elif b == 0: pre += f"\\clef {clef} "
        m = "\\voiceOne" if A and B else "\\oneVoice"
        if m != mode: pre += m + " "; mode = m; pre2 = ("\\voiceTwo " if A and B else "\\oneVoice ")
        else: pre2 = ""
        s = start if b == 0 else 0; up = bool(ps) and min(ps) >= 84 and max(ps) >= 91
        o, c = ("\\ottava 1 ", " \\ottava 0") if up else ("", "")
        v1.append(f"  {pre}{o}{write_voice(A, bar, compound, names, bool(B), s)}{c} | % {b + 1}")
        v2.append(f"  {pre2}{write_voice(B, bar, compound, names, True, s)} | % {b + 1}")
    return "\n".join(v1), "\n".join(v2), cut, any(B for _, B in V)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("notes"); ap.add_argument("out"); ap.add_argument("--title", default="Untitled"); ap.add_argument("--composer", default="")
    ap.add_argument("--bpm", type=float); ap.add_argument("--meter"); ap.add_argument("--downbeat", type=float); ap.add_argument("--key")
    ap.add_argument("--keychange", action="append", default=[]); ap.add_argument("--grid", type=int, choices=(16, 32))
    ap.add_argument("--no-triplets", action="store_true"); ap.add_argument("--rubato", action="store_true"); ap.add_argument("--pulse", choices=("L", "R"))
    a = ap.parse_args(); song = midi_io.load(a.notes) if a.notes.lower().endswith((".mid", ".midi")) else None
    notes = song["notes"] if song else [dict(n) for n in load(a.notes)]
    pedal = song["pedal"] if song else json.load(open(a.notes, encoding="utf-8")).get("pedal", [])
    if len(notes) < 8: raise SystemExit("Too few notes to find a beat")
    if any(n.get("hand") is None for n in notes):
        tr = sorted({n.get("track", 0) for n in notes})
        if len(tr) == 2:
            m = [np.mean([n["p"] for n in notes if n["track"] == k]) for k in tr]; r = tr[int(m[1] > m[0])]
            for n in notes: n["hand"] = "R" if n["track"] == r else "L"
        else:
            from falling_notes import pitch_hands
            pitch_hands(sorted(notes, key=lambda n: n["t"])); print("hands: guessed from pitch")
    num, den = map(int, a.meter.split("/")) if a.meter else (None, None); compound = den == 8 and num % 3 == 0
    if den and den not in (4, 2) and not compound: raise SystemExit("Supported meters: x/4, x/2, 6/8, 9/8, 12/8")
    knots = C = None; written = bool(song) and on_grid(notes) and not (a.bpm or a.rubato or a.pulse or a.downbeat is not None)
    if written:
        M = song["meters"]
        if M and not a.meter:
            ends = [m[0] for m in M[1:]] + [max(n["qe"] for n in notes)]; span = {}
            for (q, x, y), z in zip(M, ends): span[x, y] = span.get((x, y), 0) + z - q
            x, y = max(span, key=span.get)
            if y in (2, 4) or y == 8 and x % 3 == 0: num, den, compound = x, y, y == 8; a.meter = f"{x}/{y}"
            if len(span) > 1 or not num: print(f"        this file has meters {', '.join(f'{p}/{q}' for p, q in span)}; one meter is used throughout" + (f" ({a.meter})" if num else ""))
        beats, C, beat_q = written_beats(song, compound, (num // 3 if compound else num * 4 // den) if num else None); steady = True; good = 1.
    elif a.pulse: beats, knots = pulse_beats(notes, a.pulse, compound); steady = False
    else:
        beats, s, steady, good = find_beats(notes, a, compound)
        auto = None if steady or a.bpm or a.rubato else auto_pulse(notes, a)
        if auto:
            a.pulse, compound = auto; beats, knots = pulse_beats(notes, a.pulse, compound)
            print(f"        very free tempo: taking the beat from the steady {'left' if a.pulse == 'L' else 'right'} hand" + (f" ({'dotted beats; --meter 3/4 if it is a waltz' if compound else 'plain beats'}; --rubato turns this off)"))
    if knots: notes = warp(notes, beats, knots); good = float((residual(groups(notes)[0], beats, compound) < .035).mean())
    T = float(np.median(np.diff(beats)))
    unit = 36 if compound else Q; bpb = (num // 3 if compound else num * 4 // den) if num else None
    C = C or find_meter(notes, beats, None, a.downbeat, bpb)
    if not C: raise SystemExit("--downbeat does not fall on a beat")
    v, bpb, ph = C[0]
    if not (written or knots or compound or a.downbeat is not None) and (not num or den == 4 and num in (3, 4)):
        r = barlines.improve(notes, beats, bpb, ph, [num] if num else [4, 3])
        if r:
            beats, bpb, ph, slips, v, old = r; steady = steady and not slips; C = [(v, bpb, ph)]
            print(f"        barlines moved to where the chords change (fit {v:.2f}, was {old:.2f})" + (f"; bars of odd length near {', '.join(f'{x:.0f}' for x in slips)} s, check there" if slips else ""))
    if pedal and not written: ring(notes, beats, ph, bpb, pedal)
    bar = bpb * unit
    if not num: num, den = (bpb * 3, 8) if compound else (bpb, 4)
    print(f"tempo   {60 / T:.1f} per {'dotted ' if compound else ''}quarter, {'as written in the file' if written else 'steady' if steady else 'FOLLOWED beat by beat (rubato)'}; {good:.0%} of onsets within 30 ms of the grid" + ("" if good > .85 or a.pulse else "   <- weak: wrong tempo or meter? try --bpm (also half/double) or --meter 6/8"))
    if not a.pulse and not steady:
        for h in "LR":
            q, r = bass_period(attacks(notes, h)[1])
            if r > .7 and q in (2, 3, 4, 6): print(f"        the {'left' if h == 'L' else 'right'} hand repeats a bass pattern every {q} notes: try --pulse {h}" + (" --meter 12/8 (or 6/8)" if q in (3, 6) and not compound else ""))
    alt = [c for c in C[1:3]]
    print(f"meter   {num}/{den}{'' if a.meter else ' (guess)'}, a bar starts at {beats[ph]:.2f} s" + (f" (strength {v:.2f}; runners-up " + ", ".join(f"{m * 3 if compound else m}/{8 if compound else 4} from {beats[p]:.2f} s: {q:.2f}" for q, m, p in alt) + ")" if alt else "") + ("   <- CLOSE CALL, check it" if alt and not (a.meter and a.downbeat is not None) and alt[0][0] > .6 * v else ""))
    # shift so bar 0 starts on a downbeat at or before the first note
    fine = quantize([dict(n) for n in notes], beats, unit, a.grid or 16, not a.no_triplets)
    if not a.grid and fine[1] > max(2, .005 * len(notes)):   # notes fell on top of each other: too coarse
        print("        fast ornaments or runs: writing down to 32nd notes (--grid 16 for plainer rhythms)"); fine = quantize([dict(n) for n in notes], beats, unit, 32, not a.no_triplets)
    notes, dup = fine; s0 = min(n["s"] for n in notes); off = ph * unit
    off += ((s0 - off) // bar) * bar
    for n in notes: n["s"] -= off; n["e"] -= off
    first = min(n["s"] for n in notes); start = first // unit * unit; nbars = -(-max(n["e"] for n in notes) // bar)
    tail = [n for n in notes if n["s"] >= (nbars - 1) * bar]
    if not tail and nbars > 1 and max(n["e"] for n in notes) - (nbars - 1) * bar <= Q / 2:   # last chord spilling a hair over the bar
        nbars -= 1
        for n in notes: n["e"] = min(n["e"], nbars * bar)
    if a.key: f, tonic, mode = parse_key(a.key)
    else:
        r = find_key(notes); f, tonic = key_from(r[0][1], r[0][2]); mode = r[0][2]
        print(f"key     {tonic} {mode} (guess, fit {r[0][0]:.2f}; next " + ", ".join(f"{key_from(k, m)[1]} {m} {c:.2f}" for c, k, m in r[1:3]) + ")")
    keys = [(0, f, tonic, mode)]
    if written and not a.key and song["keys"]:
        K = [(q, x, mi) for q, x, mi in song["keys"] if -7 <= x <= 7]; q0 = beat_q[ph]; nm = lambda x, mi: (x, lof_name(x + (3 if mi else 0)), "minor" if mi else "major")
        if any(x for _q, x, _m in K) or find_key(notes)[0][1] == 0:   # many programs write "C major" without meaning it
            keys = [(0, *nm(*K[0][1:]))] + [(int(round((q - q0) / (bar / Q))) - (off - ph * unit) // bar, *nm(x, mi)) for q, x, mi in K[1:]]
            keys = [k for i, k in enumerate(keys) if i == 0 or 0 < k[0] < nbars and k[1:] != keys[i-1][1:]]; f = keys[0][1]; print(f"        the file says {keys[0][2]} {keys[0][3]}: using that" + (f", with {len(keys) - 1} key change(s)" if len(keys) > 1 else ""))
    for k in a.keychange: b, nm = k.split(":"); keys.append((int(b) - (0 if start else 1), *parse_key(nm)))
    keys.sort()
    if not a.keychange and len(keys) == 1:                 # hint at modulations
        for b in range(0, nbars - 7, 8):
            seg = [n for n in notes if b * bar <= n["s"] < (b + 8) * bar]
            if len(seg) > 30:
                c, k, m = find_key(seg)[0]; g = key_from(k, m)
                if abs(g[0] - f) > 2 and c > .8: print(f"        bars {max(1, b + (not start))}-{b + (not start) + 7} look more like {g[1]} {m}: a key change? (--keychange \"{max(1, b + (not start))}:{g[1]} {m}\")")
    out = {}; lost = 0
    for h in "RL": *out[h], = staff_music([n for n in notes if n["hand"] == h], h, bar, nbars, compound, keys, start); lost += out[h][2]
    print(f"score   {nbars} bars" + (f", pickup of {(bar - start) / unit:g} beats" if start else "") + f", {len(notes)} notes" + (f", {dup} doubled notes merged" if dup else "") + (f", {lost} held notes re-struck at a barline (voice change)" if lost else ""))
    esc = lambda x: x.replace("\\", "").replace('"', '\\"'); part = f"\\partial 32*{(bar - start) // 3} " if start else ""
    beat = "4." if compound else "4"; body = []
    for h, nm in (("R", "right"), ("L", "left")): body.append(f"{nm}One = {{\n{out[h][0]}\n  \\bar \"|.\"\n}}\n\n{nm}Two = {{\n{out[h][1]}\n}}\n")
    st = lambda nm: f"""      \\new Staff = "{nm}" \\with {{ connectArpeggios = ##f }} <<
        \\global
        \\new Voice = "{nm}1" {{ \\{nm}One }}
        \\new Voice = "{nm}2" {{ \\{nm}Two }}
      >>"""
    ly = f"""\\version "2.24.0"
% Written by notes_to_score.py. One line per bar; edit freely.
\\header {{
  title = "{esc(a.title)}"
  composer = "{esc(a.composer)}"
  tagline = ##f
}}
\\paper {{
  #(set-paper-size "letter")
  indent = 0
  top-margin = 12\\mm
  bottom-margin = 12\\mm
  left-margin = 13\\mm
  right-margin = 13\\mm
  ragged-last-bottom = ##t
}}

global = {{ \\numericTimeSignature \\time {num}/{den} \\tempo {beat} = {round(60 / T)} {part}}}

{chr(10).join(body)}
music = \\new PianoStaff <<
{st("right")}
{st("left")}
>>

\\score {{
  << \\music >>
  \\layout {{
    \\context {{ \\Staff \\RemoveEmptyStaves \\override VerticalAxisGroup.remove-empty = ##f }}
    \\context {{ \\Score \\override BarNumber.break-visibility = ##(#f #f #t) }}
  }}
}}
\\score {{
  \\unfoldRepeats << \\music >>
  \\midi {{ }}
}}
"""
    ly = ly.replace("\n    \\context { \\Staff \\RemoveEmptyStaves \\override VerticalAxisGroup.remove-empty = ##f }", "").replace(' \\with { connectArpeggios = ##f }', "")
    open(a.out, "w", encoding="utf-8", newline="\n").write(ly)
    bf = os.path.splitext(a.out)[0] + ".beats.json"        # lets compare_notes.py line video time up with score time
    json.dump({"beats": [round(float(b), 4) for b in beats], "origin": (off + start) / unit, "seconds_per_beat": 60 / round(60 / T),
               **({"knots": [[round(float(q), 4) for q in k] for k in knots]} if knots else {})}, open(bf, "w"))
    print(f"wrote {a.out} and {bf}")

if __name__ == "__main__":
    main()
