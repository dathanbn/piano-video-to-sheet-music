"""Shared video helpers: fetch a URL with yt-dlp, probe it, stream frames.

Needs ffmpeg/ffprobe on PATH, and yt-dlp (`pip install -U yt-dlp`) for URLs.
"""
import glob, json, os, shutil, subprocess, sys, time
import numpy as np

def need(tool):
    p = shutil.which(tool)
    if not p:
        raise SystemExit(f"{tool} not found. Install ffmpeg (Windows: winget install Gyan.FFmpeg, "
                         "macOS: brew install ffmpeg, Linux: your package manager) and reopen the terminal.")
    return p

def fetch(src, outdir, cookies_from_browser=None, sound_only=False):
    """Return a local path: src itself if it is a file, else download it."""
    if os.path.exists(src): return src
    if "://" not in src: raise SystemExit(f"No such file: {src}")
    os.makedirs(outdir, exist_ok=True)
    old = glob.glob(os.path.join(outdir, "source.*"))
    for f in old: os.remove(f)
    cmd = [sys.executable, "-m", "yt_dlp", "--no-playlist", "-f", "ba/b" if sound_only else "bv*[height<=1440]+ba/b",
           "-o", os.path.join(outdir, "source.%(ext)s")]
    if cookies_from_browser: cmd += ["--cookies-from-browser", cookies_from_browser]
    if subprocess.run(cmd + ["--", src]).returncode and (print("Download failed, trying once more..."), time.sleep(5), subprocess.run(cmd + ["--", src]).returncode)[-1]:
        raise SystemExit("Download failed. Update yt-dlp (pip install -U yt-dlp) and try again. "
                         "If the site wants a login, ask the user to download the video and give you the file.")
    got = [f for f in glob.glob(os.path.join(outdir, "source.*")) if not f.endswith(".part")]
    if not got: raise SystemExit("yt-dlp finished but no file was found")
    return got[0]

def has_picture(path):
    """False for a sound file, also one with cover art (V skips still pictures)."""
    return bool(subprocess.run([need("ffprobe"), "-v", "error", "-select_streams", "V", "-show_entries", "stream=index", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip())

def probe(path):
    out = subprocess.run([need("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,avg_frame_rate:stream_side_data=rotation:format=duration",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    j = json.loads(out); s = j["streams"][0]
    n, d = s["avg_frame_rate"].split("/")
    w, h = s["width"], s["height"]
    if any(abs(int(x.get("rotation", 0))) == 90 for x in s.get("side_data_list", [])): w, h = h, w
    return {"w": w, "h": h, "fps": float(n) / float(d or 1), "duration": float(j["format"]["duration"])}

def frames(path, fps, size=None, start=0, end=None, rows=None):
    """Yield (time in seconds, HxWx3 uint8 RGB) at a fixed rate, in order.
    size scales the whole frame; rows=(y0, y1) then keeps only those rows."""
    if size is None: info = probe(path); size = info["w"], info["h"]
    w, h = size; crop = ""
    if rows: crop = f",crop={w}:{rows[1] - rows[0]}:0:{rows[0]}:exact=1"
    cmd = [need("ffmpeg"), "-v", "error"]
    if start: cmd += ["-ss", str(start)]
    cmd += ["-i", path]
    if end: cmd += ["-t", str(end - start)]
    cmd += ["-an", "-vf", f"fps={fps},scale={w}:{h}:flags=area,format=rgb24{crop}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    if rows: h = rows[1] - rows[0]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE); n = w * h * 3; i = 0
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n: break
            yield start + i / fps, np.frombuffer(b, np.uint8).reshape(h, w, 3); i += 1
    finally:
        p.stdout.close(); p.kill(); p.wait()

def parse_time(s):
    """'83', '1:23' or '1:02:03' to seconds."""
    if s is None: return None
    t = 0.0
    for part in str(s).split(":"): t = t * 60 + float(part)
    return t

def add_source_args(ap):
    ap.add_argument("source", help="video file or URL"); ap.add_argument("outdir")
    ap.add_argument("--start", help="seconds or m:ss"); ap.add_argument("--end", help="seconds or m:ss")
    ap.add_argument("--cookies-from-browser", help="only with the user's OK: lets yt-dlp use that browser's login")

def still(path, t, size):
    """One frame at time t as HxWx3 uint8, or None past the end."""
    w, h = size
    b = subprocess.run([need("ffmpeg"), "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-an",
                        "-vf", f"scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True, stdin=subprocess.DEVNULL).stdout
    return np.frombuffer(b, np.uint8).reshape(h, w, 3) if len(b) == w * h * 3 else None

def stills(path, times, size, workers=4):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(workers) as ex:
        return [f for f in ex.map(lambda t: still(path, t, size), times) if f is not None]
