"""Tool 1: a falling-notes (Synthesia-style) piano video in, a MIDI file out.

Usage: python video_to_midi.py [LINK_OR_FILE] [OUT.mid] [--folder DIR] [--start 0:05 --end 3:10]
         [--calibrate C4=640 ...] [--octave N] [--hands auto|color|pitch] [--sensitivity .25]

With no link it asks for one. The MIDI keeps the video's own timing, right hand on
one track and left on the other. Turn it into sheet music with midi_to_sheet.py.
Pictures to check the reading by eye are kept in "<name> (check)".
"""
import argparse, json, os, re, shutil, subprocess, sys
import falling_notes, midi_io
from video_common import fetch

def clean(name):
    return re.sub(r'\s+', " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name)).strip(" .")[:90] or "piano"

def about(link):
    """Title and description of an online video."""
    r = subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "--skip-download", "--no-warnings", "-j", "--", link],
                       capture_output=True, stdin=subprocess.DEVNULL)
    try: j = json.loads(r.stdout.decode("utf-8", "replace").strip().splitlines()[0]); return j.get("title") or "", j.get("description") or ""
    except (IndexError, ValueError): return "", ""

def for_sale(text):
    """Lines of a description that seem to offer the score."""
    return [l.strip() for l in text.splitlines() if re.search(r"https?://", l) and re.search(r"sheet|score|midi|noten|partitur|\bnhạc\b|musescore|musicnotes|mymusic", l, re.I)][:4]

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?"); ap.add_argument("out", nargs="?"); ap.add_argument("--folder", default=".")
    ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--calibrate", action="append"); ap.add_argument("--keyboard-top"); ap.add_argument("--octave")
    ap.add_argument("--hands"); ap.add_argument("--sensitivity"); ap.add_argument("--cookies-from-browser")
    a = ap.parse_args(); src = (a.source or input("Paste the video link (or drag a video file here) and press Enter: ")).strip().strip('"')
    if not src: raise SystemExit("No video given.")
    online = "://" in src
    if not online and not os.path.exists(src): raise SystemExit(f"No such file: {src}")
    title, text = about(src) if online else (os.path.splitext(os.path.basename(src))[0], "")
    out = a.out or os.path.join(a.folder, clean(title) + ".mid"); name = os.path.splitext(out)[0]; check = name + " (check)"
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True); os.makedirs(check, exist_ok=True)
    print(f"\n{title or src}\n")
    shop = for_sale(text)
    if shop: print("The description seems to offer the score. If it is for sale, please buy it there instead of rebuilding it:\n  " + "\n  ".join(shop) + "\n")
    video = fetch(src, check, a.cookies_from_browser); argv = sys.argv
    sys.argv = ["falling_notes.py", video, check]
    for k in ("start", "end", "keyboard_top", "octave", "hands", "sensitivity"):
        if getattr(a, k) is not None: sys.argv += [f"--{k.replace('_', '-')}={getattr(a, k)}"]
    for c in a.calibrate or []: sys.argv += ["--calibrate", c]
    try: falling_notes.main()
    except SystemExit as e:
        if e.code in (None, 0): raise
        raise SystemExit(f"\nCould not read notes from this video: {e.code}\nThis tool needs a video where bars fall onto (or rise from) a piano keyboard. A filmed pianist or sound alone will not work.")
    finally: sys.argv = argv
    notes = json.load(open(os.path.join(check, "notes.json"), encoding="utf-8"))["notes"]
    midi_io.write(out, notes, title=title); os.remove(os.path.join(check, "performance.mid"))
    if online: os.remove(video)
    print(f"\nDone: {os.path.abspath(out)}\n{len(notes)} notes. To check them, look at keyboard.png and the roll pictures in \"{os.path.basename(check)}\".")

if __name__ == "__main__":
    main()
