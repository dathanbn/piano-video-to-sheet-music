"""End-to-end check with a small made-up waltz (no copyrighted music):
notes -> rendered falling-notes video -> falling_notes.py -> notes_to_score.py
-> LilyPond (if found) -> compare with the notes we started from.

Usage: python tests/selftest.py [--lilypond PATH] [--keep DIR]      (a minute or two)
"""
import argparse, json, os, shutil, subprocess, sys, tempfile, wave
here = os.path.dirname(os.path.abspath(__file__)); scripts = os.path.join(here, "..", "scripts"); sys.path.insert(0, scripts)
import numpy as np
import audio_setup, barlines
from compare_notes import align, load, match

def play(notes, path, fs=44100):
    """A plain synthetic piano, enough for the audio reader to recognise."""
    x = np.zeros(int((max(n["t"] + n["d"] for n in notes) + 1.5) * fs))
    for n in notes:
        t = np.arange(int((n["d"] + .25) * fs)) / fs; f = 440 * 2 ** ((n["p"] - 69) / 12); i = int(n["t"] * fs)
        s = sum(np.sin(2 * np.pi * f * k * (1 + 4e-4 * k * k) ** .5 * t) / k ** 1.3 * np.exp(-t * (1.2 + .5 * k) * (f / 262) ** .5) for k in range(1, 11) if f * k < fs / 2.2)
        x[i:i + len(t)] += s * np.minimum(1, t / .003) * np.exp(-np.maximum(0, t - n["d"]) * 25)
    with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(fs); w.writeframes((x / abs(x).max() * 20000).astype(np.int16).tobytes())

def piece(beat=60 / 132):
    out = []; add = lambda b, d, p, h: out.append({"t": .5 + b * beat, "d": d * beat * .96, "p": p, "hand": h})
    chords = [(46, 62, 65, 70), (43, 58, 62, 67), (48, 58, 63, 67), (41, 57, 63, 65)]
    tune = [(74, 2), (72, 1), (70, 3), (67, 1.5), (69, .5), (70, 1), (72, 3), (75, 2), (74, 1), (70, 2), (67, 1), (63, 1), (65, 1), (67, 1), (65, 3)]
    for rep in range(2):                                   # second time: held melody over moving inner notes
        b = 24 * rep
        for p, d in tune: add(b, d, p + 12 * rep, "R"); b += d
        for k in range(8):
            c = chords[k % 4]; add(24 * rep + 3 * k, 1, c[0], "L")
            for q in (1, 2): [add(24 * rep + 3 * k + q, 1, y - 12, "L") for y in c[1:3]]
            if rep: [add(24 * rep + 3 * k + q / 2, .5, c[1 + q % 3] + (12 if c[1 + q % 3] < 62 else 0), "R") for q in range(6)]
    return sorted(out, key=lambda n: (n["t"], n["p"]))

def syncopated():
    """Four chords, one a bar, over a 3+3+2 bass at a drifting tempo. Returns notes and true beats."""
    n = 24; T = .66 * np.exp(.05 * np.sin(np.arange(4 * n + 4) / 9)); beats = 1 + np.r_[0, np.cumsum(T)]; at = lambda q: float(np.interp(q, np.arange(len(beats)), beats)); out = []
    for b in range(n):
        r = (44, 39, 46, 37)[b % 4]; add = lambda q, d, p, h: out.append({"t": at(4 * b + q), "d": at(4 * b + q + d) - at(4 * b + q), "p": p, "hand": h})
        for q, d, p in ((0, 1.5, r - 12), (0, 1.5, r), (1.5, 1.5, r), (1.5, 1.5, r + 12), (3, 1, r + 7)): add(q, d, p, "L")
        for q, p in ((.5, 24), (1, 28), (2, 31), (2.5, 28), (3.5, 31)): add(q, .5, r + p, "R")
    return sorted(out, key=lambda n: (n["t"], n["p"])), beats

def run(*c):
    print(">", os.path.basename(c[1]) if c[0] == sys.executable else os.path.basename(c[0])); subprocess.run(c, check=True)

def score(a, b, need, what):
    A, B = load(a), load(b); B = align(A, B, .08, False); m = match(A, B, .08); f, c = len(m) / len(A), len(m) / len(B)
    hands = [A[i]["hand"] == B[j]["hand"] for i, j in m if B[j].get("hand")]
    print(f"  {what}: found {f:.1%}, correct {c:.1%}" + (f", hands {sum(hands) / len(hands):.1%}" if hands else "")); return min(f, c) >= need

ap = argparse.ArgumentParser(); ap.add_argument("--lilypond", default=shutil.which("lilypond")); ap.add_argument("--keep"); a = ap.parse_args()
d = a.keep or tempfile.mkdtemp(prefix="sheetmusic-"); os.makedirs(d, exist_ok=True); p = lambda f: os.path.join(d, f); ok = True
json.dump({"notes": piece()}, open(p("truth.json"), "w"))
run(sys.executable, os.path.join(here, "make_falling_video.py"), p("truth.json"), p("video.mp4"), "--style", "busy")
run(sys.executable, os.path.join(scripts, "falling_notes.py"), p("video.mp4"), p("read")); ok &= score(p("truth.json"), p("read/notes.json"), .99, "video -> notes")
run(sys.executable, os.path.join(here, "make_falling_video.py"), p("truth.json"), p("glow.mp4"), "--style", "glow")
run(sys.executable, os.path.join(scripts, "video_to_midi.py"), p("glow.mp4"), p("glow.mid")); ok &= score(p("truth.json"), p("glow.mid"), .99, "video with glow -> MIDI")
if a.lilypond: run(sys.executable, os.path.join(scripts, "midi_to_sheet.py"), p("glow.mid"), p("glow.pdf"), "--lilypond", a.lilypond); ok &= os.path.getsize(p("glow.pdf")) > 10000
N, B = syncopated(); half = (B[1:] + B[:-1]) / 2; r = barlines.improve(N, half, 4, 2, [4, 3])      # a beat tracker that slipped by half a beat
hit = np.mean([abs(r[0][r[2]::r[1]] - x).min() < .06 for x in B[4:-8:4]]) if r else 0; print(f"  barlines from chord changes: {hit:.0%} right"); ok &= hit > .9
r = barlines.improve(N, B, 4, 0, [4, 3]); print("  right barlines left alone:", r is None); ok &= r is None
if audio_setup.ready():
    play(piece(), p("piano.wav")); run(sys.executable, os.path.join(scripts, "video_to_midi.py"), p("piano.wav"), p("heard.mid"), "--from", "sound"); ok &= score(p("truth.json"), p("heard.mid"), .85, "sound -> MIDI")   # octaves struck together melt into one in so plain a tone
else: print("  audio reader not installed (scripts/audio_setup.py): listening not tested")
run(sys.executable, os.path.join(scripts, "notes_to_score.py"), p("read/notes.json"), p("score.ly"), "--title", "Self-test Waltz")
if a.lilypond:
    run(a.lilypond, "-s", "-dno-point-and-click", "-o", p("score"), p("score.ly")); ok &= score(p("truth.json"), p("score.mid"), .99, "video -> printed score")
else: print("  LilyPond not found (pass --lilypond PATH): engraving not tested")
if not a.keep: shutil.rmtree(d, ignore_errors=True)
print("PASS" if ok else "FAIL"); sys.exit(not ok)
