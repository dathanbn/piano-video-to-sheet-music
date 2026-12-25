"""The listening half of video_to_midi.py. Runs inside the audio reader's own Python
(see audio_setup.py), not the normal one:  python listen.py IN.wav OUT.json

Uses Transkun (MIT licence, github.com/Yujia-Yan/Transkun), a piano transcription model.
"""
import argparse, json, os, sys, wave
import numpy as np, torch, moduleconf, transkun

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("wav"); ap.add_argument("out"); a = ap.parse_args()
    with wave.open(a.wav) as w: fs, ch = w.getframerate(), w.getnchannels(); x = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, ch).astype(np.float32) / 32768
    here = os.path.join(os.path.dirname(transkun.__file__), "pretrained"); dev = "cuda" if torch.cuda.is_available() else "cpu"
    c = moduleconf.parseFromFile(os.path.join(here, "2.0.conf"))["Model"]; model = c.module.TransKun(conf=c.config).to(dev)
    w = torch.load(os.path.join(here, "2.0.pt"), map_location=dev); model.load_state_dict(w.get("best_state_dict") or w["state_dict"], strict=False); model.eval(); torch.set_grad_enabled(False)
    if fs != model.fs:
        import soxr
        x = soxr.resample(x, fs, model.fs)
    N = model.transcribe(torch.from_numpy(x).to(dev), discardSecondHalf=False)
    notes = [{"t": round(float(n.start), 4), "d": round(float(n.end - n.start), 4), "p": int(n.pitch), "v": int(n.velocity)} for n in N if n.pitch > 0]
    pedal = [[round(float(n.start), 3), round(float(n.end), 3)] for n in N if n.pitch == -64]
    json.dump({"notes": sorted(notes, key=lambda n: (n["t"], n["p"])), "pedal": sorted(pedal)}, open(a.out, "w"))

if __name__ == "__main__":
    main()
