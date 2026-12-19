"""Overview crops: each system (treble+bass pair) split into chunks, enlarged,
with dashed guide lines and pitch labels at the ledger-line positions above and
below each staff. Use these to read a whole system quickly.

Usage: python guides.py STAVES.json OUTDIR IMAGE [IMAGE ...] [--chunks 3] [--scale 5]
Output: OUTDIR/<image>_s<system>_c<chunk>.png, with the x range printed top-right.
"""
import argparse, os
from PIL import Image, ImageOps, ImageEnhance, ImageDraw, ImageFont
from common import load_staves, staves_for, pitch_name, TOP_STEP

def font(size):
    for f in ("arial.ttf", "DejaVuSans.ttf", "Arial.ttf"):
        try: return ImageFont.truetype(f, size)
        except OSError: pass
    return ImageFont.load_default()

def run(img, staves, out, chunks, S):
    im0 = Image.open(img).convert("L"); W, H = im0.size
    im = ImageEnhance.Contrast(ImageOps.autocontrast(im0, cutoff=1)).enhance(1.4)
    im = im.resize((W * S, H * S), Image.LANCZOS).convert("RGB")
    dr = ImageDraw.Draw(im); labels = []; F = font(14)
    for st in staves:
        t, s, clef = st["top"], st["space"], st["clef"]
        other = "B" if clef == "T" else "T"
        for p in (-10, -8, -6, -4, -2, 10, 12, 14):
            y = (t + p * s / 2) * S; col = (230, 0, 0) if p < 0 else (0, 120, 255)
            for x in range(0, im.width, 8): dr.line([(x, y), (x + 3, y)], fill=col)
            labels.append((y, f"{pitch_name(TOP_STEP[clef]-p)}/{pitch_name(TOP_STEP[other]-p)}", col))
    base = os.path.splitext(os.path.basename(img))[0]
    for k in range(0, len(staves), 2):
        a = staves[k]; b = staves[k + 1] if k + 1 < len(staves) else a
        t0 = max(0, a["top"] - 7 * a["space"]); t1 = min(H, b["top"] + 10 * b["space"])
        for c in range(chunks):
            x0 = max(0, int(W * c / chunks) - 15); x1 = min(W, int(W * (c + 1) / chunks) + 15)
            cr = im.crop((x0 * S, int(t0 * S), x1 * S, int(t1 * S))); d2 = ImageDraw.Draw(cr)
            for y, txt, col in labels:
                if 0 < y - t0 * S < cr.height: d2.text((2, y - t0 * S - 8), txt, fill=col, font=F)
            d2.text((cr.width - 90, 2), f"x={x0}-{x1}", fill=(0, 160, 0), font=F)
            cr.save(os.path.join(out, f"{base}_s{k//2+1}_c{c+1}.png"))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("staves"); ap.add_argument("out"); ap.add_argument("images", nargs="+")
    ap.add_argument("--chunks", type=int, default=3); ap.add_argument("--scale", type=int, default=5)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); st = load_staves(a.staves)
    for img in a.images: run(img, staves_for(st, img), a.out, a.chunks, a.scale)

if __name__ == "__main__":
    main()
