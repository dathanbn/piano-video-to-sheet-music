"""Pull clean page images out of a video that shows sheet music on screen.

Usage: python video_pages.py VIDEO_OR_URL OUTDIR [--fps 2] [--change 0.3] [--min-seconds 1.5]
                             [--start 0:10 --end 3:20] [--every SEC]

Samples frames at full resolution, starts a new page whenever the ink on screen
changes, and saves the per-pixel MEDIAN of each page's frames. Anything that
moves (falling leaves, a playback cursor, highlights, a face cam's motion)
disappears from the median; the printed music stays. Pages with no staves
(titles, outros) are skipped.

Writes OUTDIR/1.png, 2.png, ... in time order, pages.json (time range, number of
staves, line spacing) and overview.jpg (contact sheet: look at this first).

--change  fraction of the ink that must change to start a new page. Lower it if
          two pages were blended together, raise it if one page was split.
--every   for scores that scroll continuously: skip page detection and save one
          frame every SEC seconds instead.
"""
import argparse, json, os
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from video_common import add_source_args, fetch, frames, parse_time, probe
from find_staves import detect
from guides import font

def ink(rgb, grid=96):
    """Coarse map of how much fine detail (ink) each cell holds."""
    g = rgb.mean(axis=2, dtype=np.float32)
    d = np.abs(g - ndi.uniform_filter(g, 15))
    d = (d > max(8, np.percentile(d, 97) * 0.4)).astype(np.float32)
    c = max(4, rgb.shape[1] // grid); H, W = (d.shape[0] // c) * c, (d.shape[1] // c) * c
    return d[:H, :W].reshape(H // c, c, W // c, c).mean(axis=(1, 3))

def changed(a, b):
    used = (a > 0.04) | (b > 0.04)
    return float((np.abs(a - b)[used] > 0.10).mean()) if used.any() else 0.0

def segments(maps, thr):
    segs = [[0]]
    for i in range(1, len(maps)):
        ref = np.median(np.stack([maps[j] for j in segs[-1][-12:]]), axis=0)
        if changed(ref, maps[i]) > thr: segs.append([i])
        else: segs[-1].append(i)
    return segs

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_source_args(ap)
    ap.add_argument("--fps", type=float, default=2); ap.add_argument("--change", type=float, default=0.3)
    ap.add_argument("--min-seconds", type=float, default=1.5); ap.add_argument("--every", type=float)
    a = ap.parse_args(); os.makedirs(a.outdir, exist_ok=True)
    src = fetch(a.source, a.outdir, a.cookies_from_browser); info = probe(src)
    t0, t1 = parse_time(a.start) or 0, parse_time(a.end)
    print(f"{info['w']}x{info['h']}, {info['duration']:.0f} s")
    if a.every:
        groups = [[i] for i in range(int(((t1 or info["duration"]) - t0) / a.every) + 1)]; fps = 1 / a.every
    else:
        fps = a.fps
        maps = [ink(f) for _, f in frames(src, fps, start=t0, end=t1)]
        if not maps: raise SystemExit("No frames decoded")
        groups = [s for s in segments(maps, a.change) if len(s) >= a.min_seconds * fps]
        # rejoin a page that a passing overlay split in two
        merged = []
        for s in groups:
            med = lambda q: np.median(np.stack([maps[i] for i in q[-40:]]), axis=0)
            if merged and changed(med(merged[-1]), med(s)) < a.change / 2: merged[-1] += s
            else: merged.append(list(s))
        groups = merged
        if sum(map(len, groups)) < len(maps) * 0.4:
            print("WARNING: most frames belong to no stable page. A continuously scrolling score? Try --every 3.")
    # second pass: only keep the frames needed, at most 41 per page
    want = {}
    for g, s in enumerate(groups):
        for i in {s[k] for k in np.linspace(0, len(s) - 1, min(41, len(s))).astype(int)}: want[i] = g
    left = {g: sum(v == g for v in want.values()) for g in range(len(groups))}
    buf, pages, thumbs = {}, [], []
    for i, (t, f) in enumerate(frames(src, fps, start=t0, end=t1)):
        if i not in want: continue
        g = want[i]; buf.setdefault(g, []).append(f); left[g] -= 1
        if left[g]: continue
        img = np.median(np.stack(buf.pop(g)), axis=0).astype(np.uint8)
        gray = img.mean(axis=2)
        (st, sc), (st2, sc2) = detect(gray), detect(255 - gray)
        inverted = sc2 > sc * 1.3   # white-on-black score: flip so the other scripts see dark ink
        if inverted: img, st = 255 - img, st2
        a0, b0 = t0 + groups[g][0] / fps, t0 + (groups[g][-1] + 1) / fps
        if not st:
            print(f"  {a0:6.1f}-{b0:6.1f} s  no staves, skipped"); continue
        n = len(pages) + 1; sp = float(np.median([s for _, s in st]))
        Image.fromarray(img).save(os.path.join(a.outdir, f"{n}.png"))
        pages.append({"page": n, "from": round(a0, 1), "to": round(b0, 1), "staves": len(st),
                      "line_spacing_px": round(sp, 1), "frames": len(groups[g]), "inverted": bool(inverted)})
        print(f"  {n}.png  {a0:6.1f}-{b0:6.1f} s  {len(st)} staves, {sp:.1f} px spacing"
              + ("   <- very small, reads will be unreliable" if sp < 4 else ""))
        th = Image.fromarray(img); th.thumbnail((480, 480)); ImageDraw.Draw(th).text((4, 2), f"{n}  {a0:.0f}s", fill=(255, 0, 0), font=font(18))
        thumbs.append(th)
    json.dump(pages, open(os.path.join(a.outdir, "pages.json"), "w"), indent=1)
    if not thumbs:
        raise SystemExit("No pages with staves found. Falling-notes video? Use falling_notes.py.")
    cols = 3; cw = max(t.width for t in thumbs) + 8; ch = max(t.height for t in thumbs) + 8
    sheet = Image.new("RGB", (cw * cols, ch * ((len(thumbs) + cols - 1) // cols)), "white")
    for k, th in enumerate(thumbs): sheet.paste(th, (k % cols * cw, k // cols * ch))
    sheet.save(os.path.join(a.outdir, "overview.jpg"), quality=85)
    print(f"{len(pages)} pages in {a.outdir}; check overview.jpg")

if __name__ == "__main__":
    main()
