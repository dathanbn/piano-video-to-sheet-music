"""Small MIDI reader/writer with no dependencies. Notes are dicts:
{"t": onset s, "d": length s, "p": MIDI pitch, "hand": "R"/"L"/None}."""
import struct

def _vr(b, i):
    v = 0
    while True:
        c = b[i]; i += 1; v = (v << 7) | (c & 127)
        if c < 128: return v, i

def _vw(v):
    out = [v & 127]; v >>= 7
    while v: out.append((v & 127) | 128); v >>= 7
    return bytes(reversed(out))

def read(path): return load(path)["notes"]

def load(path):
    """Everything a score needs: notes in seconds, sorted ('track' is the track they came from,
    'q'/'qe' start and end in quarter notes; drums are left out), 'meters' [(quarter, num, den)],
    'keys' [(quarter, sharps or -flats, is_minor)], 'pedal' [(down, up) in seconds], 'name', and 'sec', quarter -> seconds."""
    data = open(path, "rb").read()
    if data[:4] != b"MThd": raise SystemExit(f"{path} is not a MIDI file")
    div = struct.unpack(">H", data[12:14])[0]; pos = 8 + struct.unpack(">I", data[4:8])[0]
    if div & 0x8000: raise SystemExit("SMPTE-timed MIDI is not supported")
    raw, tempos, trk = [], [(0, 500000)], 0; meters, keys, title = [], [], ""; feet, down = set(), {}
    while pos + 8 <= len(data):
        n = struct.unpack(">I", data[pos+4:pos+8])[0]; b = data[pos+8:pos+8+n]; pos += 8 + n
        i = t = 0; st = None; on = {}
        while i < len(b):
            d, i = _vr(b, i); t += d
            if b[i] == 0xFF:
                kind = b[i+1]; ln, j = _vr(b, i + 2)
                if kind == 0x51: tempos.append((t, int.from_bytes(b[j:j+ln], "big")))
                elif kind == 0x58 and ln >= 2: meters.append((t / div, b[j], 1 << b[j+1]))
                elif kind == 0x59 and ln >= 2: keys.append((t / div, b[j] - 256 if b[j] > 127 else b[j], bool(b[j+1])))
                elif kind == 3 and not title and trk == 0:
                    try: title = b[j:j+ln].decode("utf-8").strip()
                    except UnicodeDecodeError: title = b[j:j+ln].decode("latin-1").strip()
                i = j + ln; continue
            if b[i] in (0xF0, 0xF7): ln, j = _vr(b, i + 1); i = j + ln; continue
            if b[i] & 128: st = b[i]; i += 1
            k = 1 if st & 0xF0 in (0xC0, 0xD0) else 2; a = b[i:i+k]; i += k
            if st & 0xF0 == 0x90 and a[1]: on.setdefault((st & 15, a[0]), []).append(t)
            elif st & 0xF0 == 0xB0 and a[0] == 64:
                if a[1] >= 64: down.setdefault(st & 15, t)
                elif st & 15 in down: feet.add((down.pop(st & 15), t))
            elif st & 0xF0 in (0x80, 0x90):
                q = on.get((st & 15, a[0]))
                if q and st & 15 != 9: raw.append((q.pop(0), t, a[0], trk))
        trk += 1
    tempos.sort(key=lambda q: q[0]); pts = []; sec = 0; lt, lus = 0, 500000
    for t, us in tempos: sec += (t - lt) * lus / 1e6 / div; pts.append((t, sec, us)); lt, lus = t, us
    def s(t):
        a = ([q for q in pts if q[0] <= t] or pts[:1])[-1]; return a[1] + (t - a[0]) * a[2] / 1e6 / div
    notes = sorted(({"t": s(a), "d": s(b) - s(a), "p": p, "hand": None, "track": k, "q": a / div, "qe": b / div} for a, b, p, k in raw),
                   key=lambda n: (n["t"], n["p"]))
    return {"notes": notes, "meters": sorted(meters), "keys": sorted(keys), "pedal": sorted((s(a), s(b)) for a, b in feet), "name": title, "sec": lambda q: s(q * div)}

def write(path, notes, bpm=120, title="", pedal=()):
    """Performance MIDI: exact times, right hand on track 1, left on track 2.
    Notes may carry a loudness 'v'; pedal is a list of (down, up) times."""
    div = 480; tick = lambda s: max(0, round(s * bpm / 60 * div))
    nm = title.encode("utf-8")[:120]; trks = [(b"\x00\xff\x03" + _vw(len(nm)) + nm if nm else b"") + b"\x00\xff\x51\x03" + round(6e7 / bpm).to_bytes(3, "big")]
    for ch, hands in enumerate((("R", None), ("L",))):
        ev = []
        for n in notes:
            if n.get("hand") in hands:
                a = tick(n["t"]); ev += [(a, 1, n["p"], n.get("v", 80)), (max(a + 1, tick(n["t"] + n["d"])), 0, n["p"], 0)]
        for x, y in pedal if ev else (): ev += [(tick(x), 2, 64, 127), (max(tick(x) + 1, tick(y)), 2, 64, 0)]
        ev.sort(); last = 0; b = b""
        for t, k, p, v in ev: b += _vw(t - last) + bytes([(0x80, 0x90, 0xB0)[k] | ch, p, max(1, min(127, v)) if k == 1 else v]); last = t
        trks.append(b)
    out = b"MThd" + struct.pack(">IHHH", 6, 1, len(trks), div)
    for b in trks: b += b"\x00\xff\x2f\x00"; out += b"MTrk" + struct.pack(">I", len(b)) + b
    open(path, "wb").write(out)
