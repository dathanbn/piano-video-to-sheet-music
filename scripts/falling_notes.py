"""Read the notes out of a falling-notes (Synthesia-style) piano video.

Usage: python falling_notes.py VIDEO_OR_URL OUTDIR [--start 0:05 --end 3:10]
         [--calibrate C4=640 --calibrate C6=981 --keyboard-top 560] [--octave N]
         [--hands auto|color|pitch|none] [--sensitivity 0.25]

How it works
 1. Finds the on-screen keyboard and which key is where (2-3 grouping of black keys).
 2. Measures how fast the notes move.
 3. "Unrolls" the video: every frame shows a stretch of the piece, so all frames
    are averaged along the motion into one long piano roll. Sparks, particles,
    watermarks and compression noise do not move with the notes and wash out.
 4. Cuts the roll into notes, and splits hands by note color when there are two.

Writes to OUTDIR
  keyboard.png       CHECK THIS FIRST: the keys as the script understood them
  roll_01.png ...    the unrolled piano roll with detected notes outlined (time runs down)
  notes.json         every note: t (s), d (s), p (MIDI pitch), hand, rgb
  performance.mid    the same notes as MIDI, exact video timing

Not covered here (video_to_midi.py listens to those): videos with no moving note bars (only a filmed keyboard), and
keyboards that move or zoom during the video (use --start/--end to cut to the steady part).
"""
import argparse, colorsys, json, os
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.signal import find_peaks
import midi_io
from compare_notes import name
from guides import font
from video_common import add_source_args, fetch, frames, parse_time, probe, stills

# centre of each key within an octave, in white-key widths from the left edge of C
CENTER = {0: .5, 1: .93, 2: 1.5, 3: 2.07, 4: 2.5, 5: 3.5, 6: 3.9, 7: 4.5, 8: 5.0, 9: 5.5, 10: 6.1, 11: 6.5}
BLACKS = (1, 3, 6, 8, 10)
upos = lambda p: (p // 12) * 7 + CENTER[p % 12]

def runs(m):
    e = np.flatnonzero(np.diff(np.r_[0, m.astype(np.int8), 0])); return e[::2], e[1::2]

def row_keys(row):
    """Decode one pixel row as black keys. Returns (matches, centres, pitch classes) or None."""
    lo, hi = np.percentile(row, 4), np.percentile(row, 90)
    if hi - lo < 50: return None
    a, b = runs(row < (lo + hi) / 2); w = b - a; W = len(row)
    keep = (w > W / 300) & (w < W / 12); a, b, w = a[keep], b[keep], w[keep]
    if len(w) < 7: return None
    med = np.median(w); ok = (w > .6 * med) & (w < 1.5 * med); a, b = a[ok], b[ok]
    c = (a + b - 1) / 2; d = np.diff(c)
    if len(c) < 7: return None
    small = np.median(np.sort(d)[:max(3, len(d) // 2)])
    best = None
    for ph in range(5):     # which black key the first one is
        pc = [BLACKS[(ph + i) % 5] for i in range(len(c))]
        long = np.array([pc[i] in (3, 10) for i in range(len(d))])
        good = np.where(long, (d > 1.35 * small) & (d < 2.4 * small), (d > .75 * small) & (d < 1.35 * small))
        if best is None or good.mean() > best[0]: best = (good.mean(), pc)
    return (best[0], c, best[1]) if best[0] >= .9 else None

def find_keyboard(med):
    """Returns (top row, bottom of black keys, [(x, midi pitch)] of the black keys)."""
    g = med.mean(axis=2); H, W = g.shape; hits = {}
    for y in range(int(H * .2), H):
        r = row_keys(g[y])
        if r: hits[y] = r
    if len(hits) < 4: return None
    n = np.median([len(r[1]) for r in hits.values()])
    ys = [y for y, r in hits.items() if abs(len(r[1]) - n) <= 1]
    groups = np.split(np.array(ys), np.flatnonzero(np.diff(ys) > max(3, H // 150)) + 1)
    band = max(groups, key=len); full = [y for y in band if len(hits[y][1]) == n] or list(band)
    ref = hits[full[len(full) // 2]]
    same = [hits[y][1] for y in full if len(hits[y][1]) == len(ref[1]) and hits[y][2] == ref[2]]
    c = np.median(np.stack(same), axis=0); pcs = ref[2]
    pit, o = [], 0
    for i, pc in enumerate(pcs):
        if i and pc <= pcs[i - 1]: o += 1
        pit.append(pc + 12 * o)
    # octave: a full 88-key board starts on A#0; otherwise centre the visible part near E4
    if len(pit) == 36 and pcs[0] == 10: shift, sure = 22 - pit[0], True
    else: shift, sure = 12 * round((64 - (pit[0] + pit[-1]) / 2) / 12), False
    return int(band[0]), int(band[-1]), [(float(x), p + shift) for x, p in zip(c, pit)], sure

def key_map(points, W):
    """x centre and white-key width for every key inside the frame, from known (x, pitch) points."""
    px = np.array([x for x, _ in points]); pu = np.array([upos(p) for _, p in points])
    k = np.polyfit(pu, px, 1); res = np.interp
    def x(u):   # linear fit plus the interpolated local residual (lens or perspective stretch)
        return np.polyval(k, u) + res(u, pu, px - np.polyval(k, pu))
    keys = {p: float(x(upos(p))) for p in range(12, 121)}
    ww = float(k[0]); lim = {p: ww * (.3 if p % 12 in BLACKS else .45) for p in keys}
    return {p: c for p, c in keys.items() if c - lim[p] > -.15 * ww and c + lim[p] < W + .15 * ww and 21 <= p <= 108}, ww

def key_columns(keys, ww, W):
    """Pixel ranges to sample: three per key (for white keys only the part no black bar
    covers), then six 'votes' per black key, three on each side of the crack between
    the two white keys underneath it (see unspill)."""
    out, votes = [], []
    def add(L, x0, x1): q = int(np.clip(round(x0), 0, W - 2)); L.append((q, int(np.clip(round(x1), q + 1, max(q + 1, W - 1)))))
    for p, c in keys.items():
        if p % 12 in BLACKS:
            a, b = c - .2 * ww, c + .2 * ww; crack = (keys.get(p - 1, c - .5 * ww) + keys.get(p + 1, c + .5 * ww)) / 2; m = max(1.2, .06 * ww)
            for x in (*np.linspace(c - .25 * ww, min(crack - m, c - .1 * ww), 3), *np.linspace(max(crack + m, c + .1 * ww), c + .25 * ww, 3)): add(votes, x - .5, x + .5)
        else:
            a, b = c - .4 * ww, c + .4 * ww
            if p - 1 in keys and (p - 1) % 12 in BLACKS: a = max(a, keys[p - 1] + .36 * ww)
            if p + 1 in keys and (p + 1) % 12 in BLACKS: b = min(b, keys[p + 1] - .36 * ww)
        e = np.linspace(a, b, 4)
        for i in range(3): add(out, e[i], e[i + 1])
    return out + votes

def reduce(frame, cols, cs):
    """rows x W x 3 -> rows x (3 per key) x 3 colour means."""
    h, w, _ = frame.shape; g = frame.transpose(1, 0, 2).reshape(w, -1)
    s = np.add.reduceat(g, np.minimum(cs.T.ravel(), w - 1), axis=0, dtype=np.float32)[::2]
    return (s / (cs[1] - cs[0])[:, None]).reshape(-1, h, 3).transpose(1, 0, 2)

def background(X):
    """Empty-lane colour for every row and lane, from frames x rows x lanes x 3. The
    median over time fails where one note is held for most of the video, so lanes that
    differ from their neighbours use only the frames that look like the neighbours."""
    bg = np.median(X, axis=0); near = ndi.median_filter(bg, size=(9, 37, 1), mode="nearest")
    for y, k in zip(*np.nonzero(np.abs(bg - near).max(-1) > 40)):
        ok = np.abs(X[:, y, k] - near[y, k]).max(-1) < 30
        if ok.mean() >= .1: bg[y, k] = np.median(X[ok, y, k], axis=0)
    return bg

def shift_score(A, B, smax):
    """Summed correlation of B against A moved down by s, for s in -smax..smax."""
    n = A.shape[1] + smax; n = 1 << int(np.ceil(np.log2(n + smax)))
    f = np.fft.irfft((np.conj(np.fft.rfft(A, n, axis=1)) * np.fft.rfft(B, n, axis=1)).sum(axis=(0, 2)), n)
    return np.r_[f[-smax:], f[:smax + 1]]

def peak(s, i):
    if 0 < i < len(s) - 1:
        a, b, c = s[i - 1], s[i], s[i + 1]; q = a - 2 * b + c
        return i + (0.5 * (a - c) / q if q else 0)
    return float(i)

def fall_speed(chunks, fps):
    """Pixels per second (positive = falling), and per-chunk estimates."""
    est = []
    for D in chunks:                         # D: frames x rows x keys, 0 where background
        E = np.diff(D, axis=1); T, R, _ = E.shape
        if (np.abs(E) > 15).mean() < 2e-4 or T < 8: continue
        L1 = max(1, round(fps * .1)); sm = R // 2
        s = shift_score(E[:-L1], E[L1:], sm)
        s[sm - 1:sm + 2] = -1e30             # ignore anything that stands still
        v = (peak(s, int(np.argmax(s))) - sm) / L1
        for sec in (.25, .5, .9):            # refine over longer and longer gaps
            L = round(fps * sec)
            if L >= T - 4 or abs(v) * L > R * .7: break
            s = shift_score(E[:-L], E[L:], R - 1); c = R - 1 + round(v * L); w = max(3, round(abs(v) * L * .04))
            lo = max(0, c - w); v = (peak(s, lo + int(np.argmax(s[lo:c + w + 1]))) - (R - 1)) / L
        est.append(v * fps)
    return est

def find_cuts(a, b, sig, third, edges, dt):
    """Narrow breaks inside a run: two notes in a row on one key. A gap or an outline
    crosses the whole bar, so all three sub-columns must show it."""
    m = max(3, round(.025 / dt)); lev = np.median(sig[a:b])
    if b - a <= 2 * m + 2: return []
    c = third[a:b].astype(np.float32); base = ndi.median_filter(c, size=(max(9, round(.25 / dt)) | 1, 1, 1), mode="nearest")
    dev = np.maximum(np.abs(c - base).max(-1).min(-1), ndi.uniform_filter1d(edges[a:b].min(-1).astype(np.float32), 3))
    pk, _ = find_peaks(dev, height=.25 * lev, prominence=.2 * lev, width=(None, 8), rel_height=.5); cuts = []
    glow = [(i + j) // 2 for i, j in zip(*runs(sig[a:b] < .4 * lev)) if j - i >= m]       # a gap lit up by glow is dim, not dark
    for k in sorted([*pk, *glow]):
        if m <= k < b - a - m and (not cuts or a + k - cuts[-1] > m): cuts.append(a + int(k))
    return cuts

def drop_label_cuts(R, dt):
    """Letters printed on the bars sit at a fixed distance after every note start.
    Cuts that keep happening at one distance are letters, not repeated notes."""
    first = [(c[0] - a) * dt for a, b, c in R if c]
    if len(first) < 6: return 0
    tol = max(.015, 2.5 * dt); long = [r for r in R if (r[1] - r[0]) * dt > .15]; f = np.array(first); n = 0
    x = f[np.argmax([(np.abs(f - q) < tol).sum() for q in f])]
    if x > .35 or (np.abs(f - x) < tol).sum() < .3 * len(long): return 0
    for r in R:
        keep = [c for i, c in enumerate(r[2]) if not any(abs((c - q) * dt - x) < tol for q in [r[0], *r[2][:i]])]
        n += len(r[2]) - len(keep); r[2] = keep
    return n

def trim(i, j, sig):
    half = .5 * np.median(sig[i:j])
    while i < j and sig[i] < half: i += 1
    while j > i and sig[j - 1] < half: j -= 1
    return i, j

def hue(rgb):
    h, l, s = colorsys.rgb_to_hls(*(np.clip(rgb, 0, 255) / 255)); return h * 2 * np.pi, s * (1 - abs(2 * l - 1))

def color_hands(notes):
    """Two clear note colours -> hands. Returns a message; sets n['hand'] only if convinced."""
    hc = np.array([hue(n["rgb"]) for n in notes]); d = np.array([n["d"] for n in notes])
    if np.median(hc[:, 1]) < .12: return "notes have no usable colour"
    z = np.exp(1j * hc[:, 0]); best = None
    for t0 in np.linspace(0, 2 * np.pi, 24, endpoint=False):
        c = [np.exp(1j * t0), np.exp(1j * (t0 + 2.1))]
        for _ in range(12):
            lab = np.argmax([np.real(z * np.conj(q)) for q in c], axis=0)
            c = [z[lab == k].mean() if (lab == k).any() else c[k] for k in (0, 1)]; c = [q / (abs(q) or 1) for q in c]
        cost = np.mean(1 - np.max([np.real(z * np.conj(q)) for q in c], axis=0))
        if best is None or cost < best[0]: best = (cost, lab, c)
    cost, lab, c = best; sep = np.degrees(abs(np.angle(c[0] * np.conj(c[1])))); share = min(lab.mean(), 1 - lab.mean())
    pit = np.array([n["p"] for n in notes])
    if sep < 22 or share < .03: return "all notes share one colour"
    if cost > .035: return "colours vary too much to mean hands (rainbow or per-note colours?)"
    m = [np.average(pit[lab == k], weights=d[lab == k]) for k in (0, 1)]
    if abs(m[0] - m[1]) < 4: return "two colours, but they do not separate low from high"
    r = int(m[1] > m[0])
    for n, k in zip(notes, lab): n["hand"] = "R" if k == r else "L"
    return f"hands from colour (hues {sep:.0f} degrees apart, {np.mean(lab != r):.0%} left)"


def pitch_hands(notes, span=14):
    """No colour help: follow two moving hand positions through time (dynamic programming).
    Keys still held down count too: one hand cannot hold a melody and reach far below it."""
    ts = []; groups = []
    for n in notes:
        if ts and n["t"] - ts[-1] < .035: groups[-1].append(n)
        else: ts.append(n["t"]); groups.append([n])
    P, st, en = (np.array(x) for x in zip(*((n["p"], n["t"], n["t"] + min(n["d"], 4)) for n in notes)))
    splits = np.arange(40, 88); prev = None; back = []
    for i, g in enumerate(groups):
        p = sorted(n["p"] for n in g); cost = np.zeros(len(splits))
        near = [n["p"] for h in groups[max(0, i - 6):i + 7] for n in h]; held = [int(x) for x in P[(st < ts[i] - .001) & (en > ts[i] + .06)]]
        for k, s in enumerate(splits):
            lo, hi = [q for q in p if q < s], [q for q in p if q >= s]
            L, R = [q for q in near if q < s], [q for q in near if q >= s]
            for h, q in ((lo, [x for x in held if x < s]), (hi, [x for x in held if x >= s])):
                if h: cost[k] += 1.5 * max(0, h[-1] - h[0] - span) + max(0, len(h) - 5) * 4
                if h and q: cost[k] += .6 * min(12, max(0, max(h[-1], *q) - min(h[0], *q) - span))
            if L: cost[k] += .10 * np.std(L)
            if R: cost[k] += .10 * np.std(R)
            cost[k] += .01 * abs(s - 60) + (.6 if not L or not R else 0)
            if L and R: cost[k] -= .05 * min(12, min(R) - max(L))
        if prev is None: prev = cost; back.append(None); continue
        gap = min(1.0, ts[i] - ts[i - 1]); tr = prev[None] + (.25 / (.3 + gap)) * np.abs(splits[:, None] - splits[None]) * .5
        j = tr.argmin(1); back.append(j); prev = tr[np.arange(len(splits)), j] + cost
    k = int(prev.argmin())
    for i in range(len(groups) - 1, -1, -1):
        for n in groups[i]: n["hand"] = "R" if n["p"] >= splits[k] else "L"
        if back[i] is not None: k = int(back[i][k])
    octaves(groups)

def octaves(groups, share=.6):
    """Octaves are played by one hand: low ones by the left, and the melody's by the right
    wherever the melody runs in octaves (a lone octave below a melody note proves nothing)."""
    P = [{n["p"] for n in g} for g in groups]; pair = np.array([max(p) - 12 in p for p in P], float); solo = np.array([len(p) == 1 and max(p) < 60 for p in P])
    for i, g in enumerate(groups):
        near = slice(max(0, i - 6), i + 7); runs = pair[near][~solo[near]].mean() if (~solo[near]).any() else 0
        L, R = [n for n in g if n["hand"] == "L"], [n for n in g if n["hand"] == "R"]; top = max(P[i])
        if L:
            for n in R:
                if n["p"] <= 53 and n["p"] - 12 in P[i] and n["p"] < top: n["hand"] = "L"
        if runs >= share and top - 12 in P[i] and top >= 60 and (R or min(P[i]) >= 53):
            for n in L:
                if n["p"] >= top - 12: n["hand"] = "R"

def unspill(P, sig, third, votes, thr):
    """White-key bars are usually drawn a full key wide, so they also cover part of the
    neighbouring black-key lanes. Such spill looks like the white lane on its own side
    of the crack, on both sides. A real black-key bar covers the crack, so on at least
    one side it differs from the white lane there. Six samples vote on it."""
    at = {p: k for k, p in enumerate(P)}; sm = lambda q: ndi.uniform_filter1d(q.astype(np.float32), 5, axis=0)
    for i, p in enumerate(p for p in P if p % 12 in BLACKS):
        k = at[p]; idx = np.flatnonzero(ndi.binary_dilation(sig[:, k] > thr, iterations=6))
        if not len(idx): continue
        real = np.zeros(len(idx), bool); won = np.zeros(len(idx), int); need = np.maximum(.35 * sig[idx, k], 14)[:, None]
        for q, side, near in ((p - 1, 0, 2), (p + 1, 3, 0)):
            if q not in at: continue
            err = np.abs(sm(votes[:, i, side:side + 3])[idx] - sm(third[:, at[q], near])[idx][:, None]).max(-1)
            v = (err > need).sum(1); real |= v == 3; won += v
        real |= won >= 4
        g = np.zeros(len(sig), np.uint8); g[idx] = ~real
        gone = ndi.median_filter(g, 11) > 0              # decide in stretches, not single rows
        for x, y in zip(*runs(sig[:, k] > thr)):         # and a very short bar as a whole, or its ends get eaten
            if y - x <= 24: core = sig[x:y, k] >= .5 * sig[x:y, k].max(); gone[x:y] = g[x:y][core].mean() > .5
        sig[gone, k] = 0

def drop_bleed(notes, level):
    """A bar's glow can faintly light the keys around it. Drop low-contrast twins, and
    anything far dimmer than a real note sounding on the same key or within two keys."""
    out = []; rel = lambda n: n["contrast"] / level[n["p"] % 12 in BLACKS]
    for i, n in enumerate(notes):
        twin = any(abs(m["p"] - n["p"]) == 1 and abs(m["t"] - n["t"]) < .05 and abs(m["d"] - n["d"]) < .08 and rel(n) < .55 * rel(m)
                   for m in notes[max(0, i - 8):i + 9])
        halo = any(m["contrast"] > (2.6 if rel(n) < .5 else 4) * n["contrast"] and abs(m["p"] - n["p"]) <= 2
                   and m["t"] < n["t"] + n["d"] + .1 and m["t"] + m["d"] > n["t"] - .1 for m in notes)
        if not (twin or halo): out.append(n)
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_source_args(ap)
    ap.add_argument("--calibrate", action="append", default=[], metavar="KEY=X", help="x pixel (in keyboard.png) of the centre of a key; give at least two, far apart")
    ap.add_argument("--keyboard-top", type=int, help="y pixel (in keyboard.png) where the notes meet the keys")
    ap.add_argument("--octave", type=int, default=0, help="shift all pitches by this many octaves (partial keyboards)")
    ap.add_argument("--hands", choices=("auto", "color", "pitch", "none"), default="auto")
    ap.add_argument("--sensitivity", type=float, default=.25, help="note threshold as a fraction of typical note contrast; lower finds fainter notes")
    ap.add_argument("--min-length", type=float, default=.04)
    a = ap.parse_args(); os.makedirs(a.outdir, exist_ok=True); out = lambda f: os.path.join(a.outdir, f)
    src = fetch(a.source, a.outdir, a.cookies_from_browser); info = probe(src)
    t0 = parse_time(a.start) or 0; t1 = min(parse_time(a.end) or 1e9, info["duration"])
    W = min(1280, info["w"] // 2 * 2); H = round(info["h"] * W / info["w"]); fps = min(60, info["fps"])
    print(f"{info['w']}x{info['h']} {info['fps']:.2f} fps, using {W}x{H}, {t0:.1f}-{t1:.1f} s")

    # 1. keyboard
    S = stills(src, np.linspace(t0 + (t1 - t0) * .02, t1 - (t1 - t0) * .03, 48), (W, H)); med = np.median(np.stack(S), axis=0).astype(np.uint8)
    kb = find_keyboard(med); view = Image.fromarray(med)
    if a.calibrate:
        pts = []
        for c in a.calibrate:
            k, x = c.split("="); pc = "C D EF G A B".index(k[0].upper()) + k.count("#") - k[1:].count("b")
            pts.append((float(x), pc + 12 * (int(k.lstrip("ABCDEFGabcdefg#")) + 1)))
        if len(pts) < 2: raise SystemExit("--calibrate needs at least two keys")
        pts.sort(); sure = True; top = a.keyboard_top or (kb[0] if kb else None)
        if top is None: raise SystemExit("Also pass --keyboard-top")
        if kb and kb[3]:                                   # a full 88-key board was recognised: does it agree?
            auto, aw = key_map(kb[2], W); off = [p for x, p in pts if p in auto and abs(auto[p] - x) > .6 * aw]
            if off: print("WARNING: --calibrate disagrees with the recognised 88-key keyboard, where " + ", ".join(f"{name(p)} is at x={auto[p]:.0f}" for p in off) + ". Using your values.")
    else:
        if not kb:
            view.save(out("keyboard.png")); raise SystemExit(f"No keyboard recognised. Open {out('keyboard.png')}, read off the x of two C keys and the y "
                "where notes meet the keys, and pass --calibrate C2=X --calibrate C6=X --keyboard-top Y. No keyboard at all? This mode does not apply.")
        top, _, pts, sure = kb; top = a.keyboard_top or top
    pts = [(x, p + 12 * a.octave) for x, p in pts]
    keys, ww = key_map(pts, W); P = list(keys)
    print(f"keyboard top y={top}, {len(P)} keys {name(P[0])}-{name(P[-1])}, white keys {ww:.1f} px wide"
          + ("" if sure or a.octave else "   <- partial keyboard: the OCTAVE IS A GUESS, check it against the audio or a label; fix with --octave"))
    if ww < 17: print(f"WARNING: white keys are only {ww:.0f} px wide. Expect phantom black keys and semitone slips; get a 720p or better copy if one exists")
    d = ImageDraw.Draw(view); d.line((0, top, W, top), fill=(255, 0, 0), width=2)
    for p, x in keys.items():
        if p % 12 in BLACKS: d.line((x, top, x, top + 14), fill=(0, 255, 255), width=2)
        else:
            y = min(H - 14, top + (H - top) * .8); d.line((x, y, x, y + 10), fill=(255, 0, 255), width=2)
            if p % 12 == 0: d.text((x - 9, y - 18), name(p), fill=(255, 0, 0), font=font(15))
    view.save(out("keyboard.png"))

    # 2. speed
    cols = key_columns(keys, ww, W); cs = np.array(cols).T; mid = slice(1, 3 * len(P), 3); area = (0, top)
    if top < 60: raise SystemExit("Hardly any room above the keyboard: is --keyboard-top right?")
    bg_full = background(np.stack([reduce(f[:top], cols, cs) for f in S]))
    dur = t1 - t0; n = min(8, max(1, int(dur / 3))); span = min(1.3, dur)
    from concurrent.futures import ThreadPoolExecutor
    def chunk(s): return np.stack([np.abs(reduce(f, cols, cs)[:, mid] - bg_full[:, mid]).max(-1) for _, f in frames(src, fps, (W, H), s, s + span, area)])
    with ThreadPoolExecutor(4) as ex: chunks = list(ex.map(chunk, np.linspace(t0 + dur * .04, max(t0, t1 - dur * .06 - span), n)))
    est = np.array(fall_speed(chunks, fps))
    if not len(est): raise SystemExit("Nothing seems to move above the keyboard. Is this a falling-notes video? Check keyboard.png and --start/--end.")
    v = float(np.median(est)); agree = np.abs(est - v) < .015 * abs(v)
    if not agree.any(): v = float(est[np.argmin(np.abs(est - v))]); agree = est == v
    v = float(np.median(est[agree])); steady = agree.mean() >= .6
    print(f"notes {'fall' if v > 0 else 'rise'} at {abs(v):.1f} px/s ({agree.sum()} of {len(est)} samples agree)"
          + ("" if steady else "   <- speed is not constant or not clear; using a thin strip near the keys, timing will be rougher. Samples: " + " ".join(f"{x:.0f}" for x in est)))

    # 3. unroll
    skip = max(4, round(H * .025)); band = min(top - skip, round(abs(v) * (.6 if steady else .12)), 300); band = max(band, 12)
    y1 = top - skip; y0 = max(0, y1 - band); y = np.arange(y0, y1)
    look = (top - y) / v                                   # seconds between this row and the keyboard
    dt = 1 / abs(v); lo = t0 + look.min() - .1; N = int((t1 - lo + look.max() + .2) / dt) + 2; nc = len(cols); nk = 3 * len(P)
    cnt = np.zeros(N, np.float32); bg = bg_full[y0:y1]
    acc = np.zeros((N, nc, 3), np.float16); hit = np.zeros((N, nk), np.float16); edg = np.zeros((N, nk), np.float16)   # half precision: long videos
    flip = v > 0
    def part(k0, k1):        # frames k0..k1; its own arrays, so parts can run side by side
        i0 = int(((k0 / fps) + look.min() - lo) / dt); m0 = int((k1 - k0) / fps / dt) + len(y) + 4
        A, B, C = np.zeros((m0, nc, 3), np.float32), np.zeros((m0, nk), np.float32), np.zeros(m0, np.float32); G = np.zeros_like(B)
        # start a quarter frame early so the seek lands exactly on frame k0
        for j, (_, f) in enumerate(frames(src, fps, (W, H), max(0, (k0 - .25) / fps), (k1 - .25) / fps, (y0, y1))):
            K = reduce(f, cols, cs); D = np.abs(K[:, :nk] - bg[:, :nk]).max(-1)
            i = int(round(((k0 + j) / fps + look[-1 if flip else 0] - lo) / dt)) - i0
            if flip: K, D = K[::-1], D[::-1]
            E = np.zeros_like(D); E[1:-1] = np.abs(K[2:, :nk] - K[:-2, :nk]).max(-1)   # per frame, so thin gaps cannot average away
            m = min(len(D), m0 - i)
            if i < 0 or m <= 0: continue
            A[i:i + m] += K[:m]; B[i:i + m] += D[:m]; G[i:i + m] += E[:m]; C[i:i + m] += 1
        return i0, A, B, C, G
    e = np.linspace(round(t0 * fps), int(t1 * fps), max(2, int(dur / 15) + 1)).astype(int)
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
        for i0, A, B, C, G in ex.map(part, e[:-1], e[1:]):
            m = min(len(C), N - i0); acc[i0:i0 + m] += A[:m]; hit[i0:i0 + m] += B[:m]; edg[i0:i0 + m] += G[:m]; cnt[i0:i0 + m] += C[:m]
    n1 = np.maximum(cnt, 1)[:, None]; acc /= n1[..., None]; edg = (edg / n1).reshape(N, -1, 3); hit = (hit / n1).reshape(N, -1, 3)
    sig = np.median(hit, axis=2).astype(np.float32); third = acc[:, :nk].reshape(N, -1, 3, 3); votes = acc[:, nk:].reshape(N, -1, 6, 3); col = third.mean(axis=2, dtype=np.float32)

    # 4. notes
    fg = sig[sig > 25]
    if len(fg) < 50: raise SystemExit("No notes stood out from the background. Try --sensitivity 0.15 or check keyboard.png.")
    isb = np.array([p % 12 in BLACKS for p in P]); level = {}
    for b in (False, True):
        q = sig[:, isb == b]; q = q[q > 25]; level[b] = float(np.percentile(q, 70)) if len(q) > 50 else float(np.percentile(fg, 70))
    unspill(P, sig, third, votes, max(16, a.sensitivity * level[True]))
    q = sig[:, isb]; q = q[q > 25]
    if len(q) > 50: level[True] = float(np.percentile(q, 70))
    notes = []
    found = {k: [[i, j, find_cuts(i, j, sig[:, k], third[:, k], edg[:, k], dt)] for i, j in zip(*runs(sig[:, k] > max(16, a.sensitivity * level[isb[k]])))]
             for k in range(len(P))}
    lab = drop_label_cuts([r for q in found.values() for r in q], dt)
    if lab: print(f"  ignored {lab} marks printed at a fixed spot on the bars (note names?)")
    for k, p in enumerate(P):
        for i, j in [trim(x, y, sig[:, k]) for r in found[k] for x, y in zip([r[0], *r[2]], [*r[2], r[1]])]:
            if (j - i) * dt < a.min_length: continue
            t = lo + i * dt; e = lo + j * dt; c = slice(i + (j - i) // 5, max(i + (j - i) // 5 + 1, j - (j - i) // 5))
            if t > t1 or e < t0: continue
            notes.append({"t": round(t, 4), "d": round(e - t, 4), "p": p, "hand": None, "contrast": round(float(np.median(sig[c, k])), 1),
                          "rgb": [int(q) for q in np.median(col[c, k], axis=0)]})
    notes.sort(key=lambda q: (q["t"], q["p"])); before = len(notes); notes = drop_bleed(notes, level)
    if not notes: raise SystemExit("No notes found")
    msg = color_hands(notes) if a.hands in ("auto", "color") else ""
    if a.hands == "pitch" or (a.hands == "auto" and notes[0]["hand"] is None):
        pitch_hands(notes); msg += "; " * bool(msg) + "hands GUESSED from pitch, check crossings"
    faint = sum(q["contrast"] < .35 * level[q["p"] % 12 in BLACKS] for q in notes)
    print(f"{len(notes)} notes, {name(min(q['p'] for q in notes))}-{name(max(q['p'] for q in notes))}, first at {notes[0]['t']:.2f} s, last at {notes[-1]['t']:.2f} s; {msg}")
    if before > len(notes): print(f"  dropped {before - len(notes)} faint marks around brighter notes (glow)")
    if faint > .02 * len(notes): print(f"  {faint} notes are fainter than usual: look for them (yellow) in the roll images")
    json.dump({"source": a.source if "://" in a.source else os.path.basename(a.source), "fall_px_per_s": round(v, 2), "steady": bool(steady), "octave_certain": bool(sure), "notes": notes}, open(out("notes.json"), "w"), indent=0)
    midi_io.write(out("performance.mid"), notes)

    # 5. roll pictures, 20 s each, 60 px per second
    for f in os.listdir(a.outdir):
        if f.startswith("roll_") and f.endswith(".png"): os.remove(out(f))
    kw, pps, first = 11, 60, notes[0]["t"] - .5
    for pg in range(int((notes[-1]["t"] - first) // 20) + 1):
        ta = first + 20 * pg; ii = np.clip(((ta + np.arange(20 * pps) / pps - lo) / dt).astype(int), 0, N - 1)
        im = Image.fromarray(np.repeat(col[ii].clip(0, 255).astype(np.uint8), kw, axis=1)); d = ImageDraw.Draw(im)
        for s in range(20): d.text((2, s * pps), f"{ta + s:.1f}", fill=(255, 255, 0), font=font(12))
        for q in notes:
            a0, b0 = (q["t"] - ta) * pps, (q["t"] + q["d"] - ta) * pps
            if b0 < 0 or a0 > 20 * pps: continue
            x = P.index(q["p"]) * kw; dim = q["contrast"] < .35 * level[q["p"] % 12 in BLACKS]
            d.rectangle((x, a0, x + kw - 1, b0), outline=(255, 255, 0) if dim else (255, 60, 60) if q["hand"] == "R" else (60, 255, 255))
        im.save(out(f"roll_{pg + 1:02d}.png"))
    print(f"wrote notes.json, performance.mid, keyboard.png and roll images to {a.outdir}")

if __name__ == "__main__":
    main()
