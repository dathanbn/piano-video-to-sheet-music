"""Tool 1: a piano video or recording in, a MIDI file out.

Usage: python video_to_midi.py [LINK_OR_FILE] [OUT.mid] [--folder DIR] [--start 0:05 --end 3:10]
         [--from auto|picture|sound]
         [--calibrate C4=640 ...] [--octave N] [--hands auto|color|pitch] [--sensitivity .25]

With no link it asks for one. Two ways to get the notes:
  picture  bars falling onto (or rising from) a keyboard, Synthesia-style. Nearly exact, and
           shows which hand plays what.
  sound    listens to the piano, whatever the video shows (needs audio_setup.py once).
auto does both when it can. If the sound confirms the picture, it uses the picture. If not
(other music, a misread picture, no falling notes) it uses the sound: what is really played.
The MIDI keeps the video's own timing, right hand on one track and left on the other. Turn it
into sheet music with midi_to_sheet.py. Check pictures are kept in "<name> (check)".
"""
import argparse, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import audio_setup, falling_notes, midi_io
from compare_notes import align, match
from video_common import fetch, has_picture, parse_time

def clean(name):
    return re.sub(r'\s+', " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name)).strip(" .")[:90] or "piano"

def title_of(link):
    r = subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "--skip-download", "--no-warnings", "-j", "--", link],
                       capture_output=True, stdin=subprocess.DEVNULL)
    try: return json.loads(r.stdout.decode("utf-8", "replace").strip().splitlines()[0]).get("title") or ""
    except (IndexError, ValueError): return ""

def read_picture(video, check, a):
    """Notes from falling bars, or None with the reason printed."""
    argv = sys.argv; sys.argv = ["falling_notes.py", video, check]
    for k in ("start", "end", "keyboard_top", "octave", "hands", "sensitivity"):
        if getattr(a, k) is not None: sys.argv += [f"--{k.replace('_', '-')}={getattr(a, k)}"]
    for c in a.calibrate or []: sys.argv += ["--calibrate", c]
    try: falling_notes.main()
    except SystemExit as e:
        if e.code in (None, 0): raise
        print(f"No falling notes read: {e.code}" if a.source_kind == "picture" else "No falling notes in this video."); return None
    finally: sys.argv = argv
    os.remove(os.path.join(check, "performance.mid"))
    return json.load(open(os.path.join(check, "notes.json"), encoding="utf-8"))["notes"]

def agreement(seen, heard):
    """Share of the notes seen that are also heard."""
    return len(match(seen, align(seen, heard, .1, False), .1)) / len(seen) if seen and heard else 0.

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?"); ap.add_argument("out", nargs="?"); ap.add_argument("--folder", default=".")
    ap.add_argument("--from", dest="source_kind", choices=("auto", "picture", "sound"), default="auto")
    ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--calibrate", action="append"); ap.add_argument("--keyboard-top"); ap.add_argument("--octave")
    ap.add_argument("--hands"); ap.add_argument("--sensitivity"); ap.add_argument("--cookies-from-browser")
    a = ap.parse_args(); src = (a.source or input("Paste the video link (or drag a video file here) and press Enter: ")).strip().strip('"')
    if not src: raise SystemExit("No video given.")
    online = "://" in src
    if not online and not os.path.exists(src): raise SystemExit(f"No such file: {src}")
    title = title_of(src) if online else os.path.splitext(os.path.basename(src))[0]
    out = a.out or os.path.join(a.folder, clean(title) + ".mid"); check = os.path.splitext(out)[0] + " (check)"
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True); os.makedirs(check, exist_ok=True)
    print(f"\n{title or src}\n"); kind = a.source_kind; span = parse_time(a.start) or 0, parse_time(a.end)
    if kind != "picture" and not audio_setup.install() and kind == "sound": raise SystemExit(1)
    video = fetch(src, check, a.cookies_from_browser, sound_only=kind == "sound")
    if kind != "sound" and not has_picture(video):
        if kind == "picture": raise SystemExit("This file has sound but no picture, so there are no falling notes to read.")
        kind = "sound"
        if not audio_setup.ready(): raise SystemExit("This is a sound file, and it can only be read with the audio reader (see above).")
    seen = heard = why = None; both = kind == "auto" and audio_setup.ready()
    with ThreadPoolExecutor(1) as ex:                       # listen while the picture is being read
        job = ex.submit(audio_setup.listen, video, *span) if both or kind == "sound" else None
        if kind != "sound": seen = read_picture(video, check, a)
        if job:
            print("Listening (roughly a third of the video's length on a fast computer)...", flush=True)
            try: heard = job.result()
            except RuntimeError as e: print(f"Could not listen: {e}")
    if online: os.remove(video)
    pedal = []; notes = seen
    if heard and len(heard["notes"]) >= 8:
        share = agreement(seen, heard["notes"]) if seen else 0
        if seen and share >= .75: why = f"the falling notes; the sound confirms {share:.0%} of them"
        else:
            notes, pedal = heard["notes"], heard["pedal"]; falling_notes.pitch_hands(notes)
            why = "the sound; hands are a guess" + (f".\nThe picture was not used: only {share:.0%} of what was read from it can be heard, so it was\nmisread or shows other music. To use it anyway: --from picture" if seen else "")
            json.dump({"source": src if online else os.path.basename(src), "from": "sound", "notes": notes, "pedal": pedal}, open(os.path.join(check, "notes.json"), "w"), indent=0)
    elif seen: why = "the falling notes" + ("" if kind == "picture" else "; not checked against the sound, so look them over")
    if not notes:
        if not os.listdir(check): os.rmdir(check)
        raise SystemExit("\nNo piano notes found." + ("" if audio_setup.ready() or kind == "picture" else " Without falling notes it has to be read from the sound: install the audio reader (audio_setup.py) and try again."))
    midi_io.write(out, notes, title=title, pedal=pedal)
    print(f"\nDone: {os.path.abspath(out)}\n{len(notes)} notes, from {why}.")
    if notes is seen: print(f"To check them, look at keyboard.png and the roll pictures in \"{os.path.basename(check)}\".")

if __name__ == "__main__":
    main()
