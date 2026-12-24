"""Tool 2: a MIDI file in, printable piano sheet music (PDF) out.

Usage: python midi_to_sheet.py [FILE.mid] [OUT.pdf] [--title "..."] [--composer "..."] [--lilypond PATH]
         [--meter 3/4] [--key "d minor"] [--keychange "33:Eb major"] [--downbeat 6.4] [--bpm 76]
         [--grid 16|32] [--no-triplets] [--rubato] [--pulse L|R]      (explained in notes_to_score.py)

With no file it asks for one. Next to the PDF it leaves a .ly file, the editable source.
Written MIDIs keep their own beat, meter and key. Played ones (or MIDIs read off a
video) have to be guessed: read the report, and rerun with an option if a guess is wrong.
"""
import argparse, contextlib, glob, io, os, re, shutil, subprocess, sys, tempfile
import compare_notes, midi_io, notes_to_score

def find_lilypond(given=None):
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); exe = "lilypond.exe" if os.name == "nt" else "lilypond"
    if given and not os.path.exists(given): raise SystemExit(f"No LilyPond at {given}")
    spots = [q for r in (here, os.path.dirname(here), os.path.join(os.path.dirname(here), "*")) for q in sorted(glob.glob(os.path.join(r, "tools", "lilypond*", "bin", exe)), reverse=True)]
    return given or os.environ.get("LILYPOND") or shutil.which("lilypond") or (spots[0] if spots else None)

def plain(report):
    """The score writer's report without file paths, and with everyday key names."""
    key = lambda m: m[1][0].upper() + {"is": "#", "es": "b", "s": "b"}.get(m[1][1:], "") + " " + m[2]
    return "\n".join(re.sub(r"\b([a-g](?:is|es|s)?) (major|minor)\b", key, l) for l in report.splitlines() if not l.startswith("wrote "))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("midi", nargs="?"); ap.add_argument("out", nargs="?"); ap.add_argument("--title"); ap.add_argument("--composer", default=""); ap.add_argument("--lilypond")
    for k in ("bpm", "meter", "downbeat", "key", "grid", "pulse"): ap.add_argument("--" + k)
    ap.add_argument("--keychange", action="append", default=[]); ap.add_argument("--rubato", action="store_true"); ap.add_argument("--no-triplets", action="store_true")
    a = ap.parse_args(); more = [f"--{k}={getattr(a, k)}" for k in ("bpm", "meter", "downbeat", "key", "grid", "pulse") if getattr(a, k) is not None]
    more += [f"--keychange={k}" for k in a.keychange] + ["--rubato"] * a.rubato + ["--no-triplets"] * a.no_triplets; src = (a.midi or input("Drag a MIDI file here and press Enter: ")).strip().strip('"')
    if not os.path.isfile(src): raise SystemExit(f"No such file: {src}")
    ly = find_lilypond(a.lilypond)
    if not ly: raise SystemExit("LilyPond, the free program that draws the score, was not found. Get it from https://lilypond.org/download.html, "
                                "unzip it into a folder called tools next to this one, or pass --lilypond PATH.")
    song = midi_io.load(src)
    if not song["notes"]: raise SystemExit("There are no piano notes in this MIDI file.")
    base = os.path.splitext(a.out or src)[0]; name = os.path.splitext(os.path.basename(src))[0]; title = a.title or name
    os.makedirs(os.path.dirname(os.path.abspath(base)), exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sheet-") as d:
        t = lambda e: os.path.join(d, "score" + e); argv = sys.argv
        sys.argv = ["notes_to_score.py", src, t(".ly"), "--title", title, "--composer", a.composer, *more]
        said = io.StringIO()
        try:
            with contextlib.redirect_stdout(said): notes_to_score.main()
        finally: sys.argv = argv; print(plain(said.getvalue()))
        r = subprocess.run([ly, "-s", "-dno-point-and-click", "-o", t(""), t(".ly")], capture_output=True, stdin=subprocess.DEVNULL)
        if not os.path.exists(t(".pdf")): raise SystemExit("LilyPond could not draw the score:\n" + r.stderr.decode("utf-8", "replace")[-1500:])
        f, c, lost, extra = compare_notes.summary(src, t(".mid"), t(".beats.json"))
        for e in (".ly", ".pdf"):
            try: shutil.copyfile(t(e), base + e)
            except PermissionError: raise SystemExit(f"{base + e} is open in another program. Close it and try again.")
    print(f"\nDone: {os.path.abspath(base)}.pdf")
    print("Check: every note of the MIDI is in the score, and nothing else." if not lost and not extra else
          f"Check: {f:.1%} of the MIDI's notes are in the score; {lost} missing, {extra} extra (fast ornaments and repeated notes are the usual reason).")

if __name__ == "__main__":
    main()
