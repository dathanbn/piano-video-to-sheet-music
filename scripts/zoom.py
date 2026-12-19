"""Close-up of one staff between two x positions, with a labelled guide line at
EVERY staff position (lines red, spaces green) after refitting the staff
locally. This is the tool for settling a pitch.

Usage: python zoom.py STAVES.json IMAGE STAFF X0 X1 OUTDIR [--clef T|B] [--scale 8] [--shift 0]

--clef overrides the staff's clef (for a clef change mid-staff).
--shift nudges the top line by N px if the refit locked onto the wrong line.
"""
import argparse, os
from PIL import Image, ImageOps, ImageEnhance, ImageDraw
from common import load_gray, load_staves, staves_for, local_fit, pitch_name, TOP_STEP
from guides import font

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("staves"); ap.add_argument("image"); ap.add_argument("staff", type=int)
    ap.add_argument("x0", type=int); ap.add_argument("x1", type=int); ap.add_argument("out")
    ap.add_argument("--clef"); ap.add_argument("--scale", type=int, default=8)
    ap.add_argument("--shift", type=float, default=0)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    st = staves_for(load_staves(a.staves), a.image)[a.staff]
    clef = a.clef or st["clef"]; S = a.scale
    g = load_gray(a.image)
    t, s = local_fit(g, st["top"] + a.shift, st["space"], a.x0, a.x1)
    y0 = int(t - 6 * s); y1 = int(t + 10 * s)
    im = Image.open(a.image).convert("L").crop((a.x0, max(0, y0), a.x1, y1))
    im = ImageEnhance.Contrast(ImageOps.autocontrast(im, cutoff=1)).enhance(1.3)
    im = im.resize((im.width * S, im.height * S), Image.LANCZOS).convert("RGB")
    dr = ImageDraw.Draw(im); F = font(13)
    for p in range(-11, 20):
        y = (t + p * s / 2 - max(0, y0)) * S
        if not 0 <= y <= im.height: continue
        col = (220, 0, 0) if p % 2 == 0 else (0, 170, 0)
        for x in range(40, im.width, 10): dr.line([(x, y), (x + 2, y)], fill=col)
        dr.text((1, y - 7), pitch_name(TOP_STEP[clef] - p), fill=col, font=F)
    for xx in range(a.x0 - a.x0 % 10 + 10, a.x1, 10):
        X = (xx - a.x0) * S; dr.line([(X, 0), (X, 6)], fill=(0, 0, 255)); dr.text((X + 1, 6), str(xx), fill=(0, 0, 255), font=F)
    name = f"{os.path.splitext(os.path.basename(a.image))[0]}_st{a.staff}_{a.x0}-{a.x1}.png"
    im.save(os.path.join(a.out, name)); print(os.path.join(a.out, name))

if __name__ == "__main__":
    main()
