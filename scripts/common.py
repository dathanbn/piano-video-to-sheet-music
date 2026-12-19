"""Shared helpers: staff geometry file, pitch names, local staff refit."""
import json, os
import numpy as np
from PIL import Image

NOTE = "C D E F G A B".split()

def pitch_name(step):
    """Diatonic step, 0 = C4 (middle C), to a name like 'E5'."""
    return NOTE[step % 7] + str(4 + step // 7)

# Diatonic step of the TOP staff line: treble F5 = 10, bass A3 = -2.
TOP_STEP = {"T": 10, "B": -2}

def load_gray(path):
    return np.asarray(Image.open(path).convert("L")).astype(float)

def load_staves(path):
    """staves.json: {"<image file name>": [{"top": y, "space": s, "clef": "T"|"B"}, ...]}"""
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def staves_for(staves, img):
    key = os.path.basename(img)
    if key not in staves:
        raise SystemExit(f"{key} is not in the staves file; run find_staves.py on it first")
    return staves[key]

def local_fit(a, top, space, x0, x1):
    """Refit top line and spacing using only columns x0..x1.

    Screenshots of videos are often slightly tilted or curved, so a staff
    measured across the whole width can be half a space off at one end.
    Refitting near the note fixes that."""
    x0 = max(0, int(x0)); x1 = min(a.shape[1], int(x1))
    w = a[:, x0:x1]
    dark = np.percentile(w, 90) - np.median(w, axis=1)
    idx = np.arange(len(dark))
    best = max(
        (sum(np.interp(tt + k * ss, idx, dark) for k in range(5)), tt, ss)
        for tt in np.arange(top - 3, top + 3, 0.1)
        for ss in np.arange(space - 0.4, space + 0.4, 0.05)
    )
    return best[1], best[2]
