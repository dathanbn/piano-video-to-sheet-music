"""List detected noteheads with their pitch, per staff.

Usage: python heads.py STAVES.json IMAGE [--staves 0,1] [--x0 N --x1 N] [--thr 25]

Each line: x position, staff position in half-spaces below the top line
(near-integer = trustworthy, x.5 = ambiguous, zoom in), pitch in the staff's
clef, and the pitch if the clef were the other one (for clef changes).
This is a first pass to compare against, not ground truth: it misses hollow
heads under leaves/overlays, merges chord clusters, and picks up text. Always
confirm by eye with zoom.py.
"""
import argparse
import numpy as np
from scipy import ndimage as ndi
from common import load_gray, load_staves, staves_for, local_fit, pitch_name, TOP_STEP

def analyze(a, staves, thr):
    d = ndi.uniform_filter(a, 25) - a
    H = a.shape[0]; res = []
    for n, st in enumerate(staves):
        t, s, clef = st["top"], st["space"], st["clef"]
        y0 = int(max(0, t - 6 * s)); y1 = int(min(H, t + 10 * s))
        mask = ndi.binary_fill_holes(d[y0:y1] > thr)
        k = max(2, int(round(s * 0.6)))
        op = ndi.binary_opening(mask, structure=np.ones((k, k + 1), bool))
        lab, _ = ndi.label(op); out = []
        for j, sl in enumerate(ndi.find_objects(lab), 1):
            ys, xs = np.nonzero(lab[sl] == j)
            if len(ys) < s * s * 0.5: continue
            cy = ys.mean() + sl[0].start + y0; cx = xs.mean() + sl[1].start
            tt, ss = local_fit(a, t, s, cx - 40, cx + 40)
            pos = (cy - tt) / (ss / 2); p = round(pos)
            other = "B" if clef == "T" else "T"
            out.append((int(cx), round(pos, 2), pitch_name(TOP_STEP[clef] - p),
                        pitch_name(TOP_STEP[other] - p), len(ys)))
        res.append((n, clef, sorted(out)))
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("staves"); ap.add_argument("image")
    ap.add_argument("--staves", dest="only", default="")
    ap.add_argument("--x0", type=int, default=0); ap.add_argument("--x1", type=int, default=10**6)
    ap.add_argument("--thr", type=float, default=25, help="darkness threshold; lower for faint frames")
    a = ap.parse_args()
    only = {int(x) for x in a.only.split(",") if x}
    for n, clef, out in analyze(load_gray(a.image), staves_for(load_staves(a.staves), a.image), a.thr):
        if only and n not in only: continue
        print(f"--- staff {n} ({clef})")
        print("  " + "  ".join(f"x{x} {pos:+.2f} {nm}/{alt}" for x, pos, nm, alt, area in out if a.x0 <= x <= a.x1))

if __name__ == "__main__":
    main()
