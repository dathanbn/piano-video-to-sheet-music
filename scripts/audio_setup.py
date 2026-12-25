"""Install the audio reader that lets video_to_midi.py listen (needed once, optional).

Usage: python audio_setup.py [--yes]

About 400 MB to download and 1 GB on disk. It goes in its own folder,
~/.sheet-music-reconstruction (or $SHEET_MUSIC_HOME), and touches nothing else:
delete that folder to remove it. Contains PyTorch and Transkun, a piano
transcription model (MIT licence, github.com/Yujia-Yan/Transkun).
"""
import json, os, shutil, subprocess, sys, tempfile

HOME = os.environ.get("SHEET_MUSIC_HOME") or os.path.join(os.path.expanduser("~"), ".sheet-music-reconstruction")
ENV = os.path.join(HOME, "audio-env"); READY = os.path.join(ENV, "ready.txt")
PY = os.path.join(ENV, "Scripts", "python.exe") if os.name == "nt" else os.path.join(ENV, "bin", "python")
# Newer PyTorch dropped a feature the model needs, so versions are fixed. transkun goes in on its
# own: its full list includes training tools, one of which needs a C compiler on Windows.
WANT = ["torch==2.8.0", "torchaudio==2.8.0", "numpy<3", "scipy", "soxr", "pretty_midi==0.2.11.post0", "mir_eval==0.8.2", "moduleconf==0.1.4", "setuptools<81"]
MODEL = "transkun==2.0.1"
CPU = ["--torch-backend", "cpu"] if sys.platform.startswith("linux") else []    # the Linux default brings gigabytes of GPU files

def ready(): return os.path.exists(READY) and os.path.exists(PY)

def install(ask=True):
    if ready(): return True
    if ask:
        if not sys.stdin or not sys.stdin.isatty(): print(f'The audio reader is not installed. Run: python "{os.path.abspath(__file__)}" --yes'); return False
        print("\nListening needs a one-time install: about 400 MB to download, 1 GB on disk,\nin " + HOME)
        try: yes = input("Install it now? [y/n] ").strip().lower() in ("y", "yes")
        except EOFError: yes = False; print()
        if not yes: print("Skipped: carrying on without listening."); return False
    uv = [shutil.which("uv")] if shutil.which("uv") else [sys.executable, "-m", "uv"]
    if subprocess.run(uv + ["--version"], capture_output=True).returncode:
        print("This needs uv, a small installer for Python packages. Run  pip install uv  and try again."); return False
    os.makedirs(HOME, exist_ok=True)
    for c in (["venv", "--clear", "--python", "3.12", ENV], ["pip", "install", "--no-cache", "--python", PY] + CPU + WANT, ["pip", "install", "--no-cache", "--python", PY, "--no-deps", MODEL]):
        if subprocess.run(uv + c).returncode: print("The install did not finish. Check the internet connection and try again."); return False
    for d, _, fs in os.walk(os.path.join(ENV, "Lib", "site-packages", "torch", "lib")):    # Windows: 2 GB only needed to build software
        for f in fs:
            if f.endswith(".lib"): os.remove(os.path.join(d, f))
    open(READY, "w").write("\n".join(WANT + [MODEL])); print("Audio reader installed."); return True

def listen(media, start=0, end=None):
    """Piano notes and pedal heard in a video or sound file: {'notes': [...], 'pedal': [[on, off], ...]}."""
    from video_common import need
    d = tempfile.mkdtemp(prefix="listen-"); wav, out = os.path.join(d, "a.wav"), os.path.join(d, "a.json")
    try:
        r = subprocess.run([need("ffmpeg"), "-v", "error", "-y", "-ss", str(start or 0)] + (["-t", str(end - (start or 0))] if end else []) +
                           ["-i", media, "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", wav], capture_output=True, stdin=subprocess.DEVNULL)
        if r.returncode or not os.path.exists(wav): raise RuntimeError("this file has no sound")
        here = os.path.dirname(os.path.abspath(__file__))
        r = subprocess.run([PY, "-I", "-W", "ignore", os.path.join(here, "listen.py"), wav, out], capture_output=True, stdin=subprocess.DEVNULL)
        if r.returncode: raise RuntimeError("the audio reader stopped: " + (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["no message"])[-1])
        got = json.load(open(out))
    finally: shutil.rmtree(d, ignore_errors=True)
    for n in got["notes"]: n["t"] = round(n["t"] + (start or 0), 4)
    got["pedal"] = [[a + (start or 0), b + (start or 0)] for a, b in got["pedal"]]
    return got

if __name__ == "__main__":
    if "-h" in sys.argv or "--help" in sys.argv: print(__doc__)
    else: sys.exit(not install("--yes" not in sys.argv))
