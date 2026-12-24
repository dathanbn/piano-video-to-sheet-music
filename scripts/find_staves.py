"""Find the five-line staves in each screenshot and write them to staves.json.

Usage: python find_staves.py OUT.json IMAGE [IMAGE ...] [--min 0.3]

Each staff is stored as {"top": y of top line, "space": line spacing in px,
"clef": "T" or "B"}. Clefs default to alternating treble/bass (piano grand
staff); edit the JSON by hand for other layouts or mid-system clef changes.
Existing entries for other images in OUT.json are kept. Always check the
result (guides.py shows it); dark or busy frames sometimes need a manual fix.
"""
import argparse, json, os
import numpy as np
from PIL import Image, ImageOps

def profile_array(gray, bands=8):
    """Per row: how much it looks like a staff line (darker than the pixels
    3 px above and below). The larger of the whole-row fraction and an upper
    percentile over vertical bands, so a line partly hidden by an overlay (a
    logo, a leaf, a face cam) still scores."""
    im = ImageOps.autocontrast(Image.fromarray(np.uint8(gray)), cutoff=1)
    a = np.asarray(im).astype(float)
    up, dn = np.roll(a, 3, 0), np.roll(a, -3, 0)
    hit = (np.minimum(up, dn) - a) > 12
    hit[:3] = hit[-3:] = False
    W = a.shape[1]
    per_band = np.stack([hit[:, W * k // bands: W * (k + 1) // bands].mean(axis=1) for k in range(bands)], 1)
    return np.maximum(hit.mean(axis=1), np.percentile(per_band, 70, axis=1))

def find(d, min_frac, scored=False):
    """Best non-overlapping sets of 5 evenly spaced line rows.

    A candidate (top y, spacing s) scores the line strength at its 5 lines
    minus the strength halfway between them (where a real staff has blank
    space), which stops it from locking onto a wrong spacing."""
    thr = min(min_frac, d.max() * 0.6)
    ds = np.convolve(d, np.ones(3) / 3, mode="same")
    idx = np.arange(len(d)); ys = np.arange(0, len(d), 0.5)
    at = lambda y: np.interp(y, idx, ds, left=0, right=0)
    cands = []
    for s in np.arange(3, 30, 0.05):
        lines = np.stack([at(ys + k * s) for k in range(5)])
        mids = np.stack([at(ys + (k + 0.5) * s) for k in range(4)])
        ok = (lines.min(0) >= thr * 0.5) & (ys + 4 * s < len(d))
        score = lines.sum(0) - mids.sum(0)
        for y in ys[ok]:
            cands.append((score[int(y * 2)], float(y), float(s)))
    cands.sort(reverse=True); chosen = []
    for sc, y, s in cands:
        if sc <= 0: break
        if all(y + 5 * s < y2 or y2 + 5 * s2 < y for _, y2, s2 in chosen):
            chosen.append((sc, y, s))
    out = sorted((round(y, 1), round(s, 2)) for _, y, s in chosen)
    return (out, sum(sc for sc, _, _ in chosen)) if scored else out

def detect(gray, min_frac=0.3):
    """Staves in a dark-on-light grayscale array at any size: line thickness
    varies with resolution, so try shrunken copies too and keep the scale whose
    staves score best. Returns ([(top, space)], score)."""
    gray = np.asarray(gray, float); best = ([], 0.0)
    for f in (1.0, 0.7, 0.5, 0.35, 0.25):
        if gray.shape[1] * f < 300: break
        g = gray if f == 1 else np.asarray(Image.fromarray(np.uint8(gray)).resize(
            (round(gray.shape[1] * f), round(gray.shape[0] * f)), Image.BOX)).astype(float)
        st, sc = find(profile_array(g), min_frac, scored=True)
        if sc > best[1] * 1.1:  # full size wins near-ties: finer positions
            k = gray.shape[0] / g.shape[0]
            best = ([(round((t + .5) * k - .5, 1), round(s * k, 2)) for t, s in st], sc)
    return best

def clefs(st):
    """Grand-staff guess: pair each staff with the next when the gap between
    them is the small (within-system) gap, treble on top. An unpaired staff
    (a system cut off by the screenshot edge, or a staff hidden by an overlay)
    is guessed as treble: check it and fix the JSON by hand if wrong."""
    if len(st) < 2: return ["T"] * len(st)
    gaps = np.diff([t for t, _ in st])
    small = np.median(gaps) if len(st) % 2 == 0 else np.min(gaps)
    out = [None] * len(st); i = 0
    while i < len(st):
        if i + 1 < len(st) and gaps[i] <= small * 1.35:
            out[i], out[i + 1] = "T", "B"; i += 2
        else:
            out[i] = "T"; i += 1  # partner (bass) cut off or missed: check by eye
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("images", nargs="+")
    ap.add_argument("--min", type=float, default=0.3, help="min fraction of a row that must be line pixels")
    a = ap.parse_args()
    data = json.load(open(a.out, encoding="utf-8")) if os.path.exists(a.out) else {}
    for img in a.images:
        st, _ = detect(np.asarray(Image.open(img).convert("L")), a.min)
        data[os.path.basename(img)] = [
            {"top": t, "space": s, "clef": c} for (t, s), c in zip(st, clefs(st))]
        print(f"{os.path.basename(img)}: {len(st)} staves " + " ".join(f"({t:.0f},{s})" for t, s in st)
              + "  clefs " + "".join(clefs(st)) + ("   <- odd count: a staff is cut off or missed, check" if len(st) % 2 else ""))
    json.dump(data, open(a.out, "w", encoding="utf-8"), indent=1)

if __name__ == "__main__":
    main()
