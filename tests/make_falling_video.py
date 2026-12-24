"""Render notes (.mid or notes.json) as a falling-notes video, to test falling_notes.py
or to compare a transcription side by side with the original.

Usage: python make_falling_video.py NOTES OUT.mp4 [--size 1280x720] [--fps 30] [--lookahead 2.5]
         [--style plain|busy|glow|onecolor|rising|light] [--low 21 --high 108] [--intro 2] [--crf 28] [--seconds N]
"""
import argparse, os, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from compare_notes import load
from PIL import Image, ImageDraw
BLACK = {1: .92, 3: 2.08, 6: 3.9 + .0, 8: 5.0, 10: 6.1}; WHITE = {0: 0, 2: 1, 4: 2, 5: 3, 7: 4, 9: 5, 11: 6}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("notes"); ap.add_argument("out")
    ap.add_argument("--size", default="1280x720"); ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--lookahead", type=float, default=2.5); ap.add_argument("--style", default="plain")
    ap.add_argument("--low", type=int, default=21); ap.add_argument("--high", type=int, default=108)
    ap.add_argument("--intro", type=float, default=2); ap.add_argument("--crf", type=int, default=28); ap.add_argument("--seconds", type=float)
    a = ap.parse_args(); W, H = map(int, a.size.split("x")); notes = load(a.notes); rng = np.random.default_rng(1)
    pos = lambda p: (p // 12) * 7 + (WHITE[p % 12] if p % 12 in WHITE else BLACK[p % 12])
    x0 = pos(a.low); ww = W / (pos(a.high) + 1 - x0)
    def span(p):
        c = (pos(p) - x0) * ww
        return (c, c + ww) if p % 12 in WHITE else (c - .29 * ww, c + .29 * ww)
    kb = int(H * .78); bl = kb + int((H - kb) * .62); v = kb / a.lookahead
    light = a.style == "light"; rising = a.style == "rising"
    col = {"R": (110, 215, 60), "L": (60, 140, 240)} if a.style != "onecolor" else {"R": (240, 150, 40), "L": (240, 150, 40)}
    bg = Image.new("RGB", (W, H), (235, 235, 238) if light else (38, 38, 42)); d = ImageDraw.Draw(bg)
    if a.style == "busy":
        g = np.linspace(20, 90, H)[:, None, None] * np.array([.5, .6, 1.]) + rng.normal(0, 6, (H, W, 1)); bg = Image.fromarray(g.clip(0, 255).astype(np.uint8).repeat(1, 1)); d = ImageDraw.Draw(bg)
    for p in range(a.low, a.high + 1):
        if p % 12 == 0: d.line((span(p)[0], 0, span(p)[0], kb), fill=(70, 70, 76) if not light else (200, 200, 205))
    def keyboard(d, down):
        d.rectangle((0, kb, W, H), fill=(245, 245, 245)); d.rectangle((0, kb - 4, W, kb), fill=(120, 20, 25))
        for p in range(a.low, a.high + 1):
            if p % 12 in WHITE:
                x, y = span(p)
                if p in down: d.rectangle((x, kb, y, H), fill=down[p])
                d.line((x, kb, x, H), fill=(90, 90, 90))
        for p in range(a.low, a.high + 1):
            if p % 12 not in WHITE: x, y = span(p); d.rectangle((x, kb, y, bl), fill=down.get(p, (22, 22, 24)))
    end = min(a.seconds or 1e9, a.intro + max(n["t"] + n["d"] for n in notes) + 1)
    pr = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(a.fps), "-i", "-",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p", a.out], stdin=subprocess.PIPE)
    for f in range(int(end * a.fps)):
        t = f / a.fps - a.intro; im = bg.copy(); d = ImageDraw.Draw(im); down = {}
        near = [n for n in notes if n["t"] - a.lookahead - .1 < t < n["t"] + n["d"] + a.lookahead + .1]
        for black in (False, True):
            for n in near:
                if (n["p"] % 12 not in WHITE) != black or not a.low <= n["p"] <= a.high: continue
                dy = lambda s: kb - (s - t) * v if not rising else kb + (s - t) * v
                y1, y0 = sorted((dy(n["t"]), dy(n["t"] + n["d"])), reverse=True); y0 += 3
                c = col[n.get("hand") or ("R" if n["p"] >= 60 else "L")]
                if black: c = tuple(int(q * .68) for q in c)
                if y1 >= 0 and y0 <= kb:
                    x, y = span(n["p"]); d.rounded_rectangle((x + 1, max(y0, -20), y - 1, max(y1, y0 + 1)), 3, fill=c, outline=tuple(int(q * .6) for q in c))
                    if a.style == "busy" and y1 - y0 > 14: d.text(((x + y) / 2 - 5, y1 - 13), "C#D#EF#G#A#B"[n["p"] % 12], fill="white")
                if n["t"] <= t < n["t"] + n["d"] - .01: down[n["p"]] = c
        if a.style == "busy":
            for p in down:
                x, y = span(p); cx = (x + y) / 2
                for _ in range(8): q = rng.normal(0, 14, 2); d.ellipse((cx + q[0], kb - 6 - abs(q[1]), cx + q[0] + 3, kb - 3 - abs(q[1])), fill="white")
            d.text((W / 2 - 60, 20), "Tutorial by Someone", fill="white")
        if a.style == "glow" and down:            # soft white halo where each held bar meets the keys
            yy, xx = np.mgrid[kb - int(4 * ww):kb, 0:W]; h = np.zeros(yy.shape)
            for p in down: h = np.maximum(h, .95 * np.exp(-((xx - sum(span(p)) / 2) ** 2 + (yy - kb) ** 2) / (1.1 * ww) ** 2))
            z = np.array(im); q = z[kb - int(4 * ww):kb]; q[:] = q + (255 - q) * h[..., None]; im = Image.fromarray(z); d = ImageDraw.Draw(im)
        keyboard(d, down); pr.stdin.write(np.asarray(im).tobytes())
    pr.stdin.close(); pr.wait()

if __name__ == "__main__":
    main()
