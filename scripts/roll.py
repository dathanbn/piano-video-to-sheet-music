# Usage: roll.py in.mid out.mid beat,beat,...   (beats counted from 0 in quarter notes)
# Staggers the notes of every chord (2+ simultaneous note-ons in one track) that starts
# on one of the given beats, lowest note first, so arpeggiated chords sound rolled.
import struct, sys
def vlq_read(b, i):
    v = 0
    while True:
        c = b[i]; i += 1; v = (v << 7) | (c & 0x7F)
        if c < 0x80: return v, i
def vlq_write(v):
    out = [v & 0x7F]; v >>= 7
    while v: out.append((v & 0x7F) | 0x80); v >>= 7
    return bytes(reversed(out))
data = open(sys.argv[1], 'rb').read()
beats = [float(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 and sys.argv[3] else []
fmt, ntrk, div = struct.unpack('>HHH', data[8:14])
pos = 8 + struct.unpack('>I', data[4:8])[0]
out = data[:pos]
STEP = div // 12  # roll step: a 48th note, about 65 ms at 76 bpm
targets = {round(b * div) for b in beats}
while pos < len(data):
    ln = struct.unpack('>I', data[pos+4:pos+8])[0]; tb = data[pos+8:pos+8+ln]; pos += 8 + ln
    evs = []; i = 0; t = 0; status = None
    while i < len(tb):
        d, i = vlq_read(tb, i); t += d
        if tb[i] == 0xFF:
            ln2, j = vlq_read(tb, i + 2); evs.append([t, tb[i:j+ln2]]); i = j + ln2; continue
        if tb[i] in (0xF0, 0xF7):
            ln2, j = vlq_read(tb, i + 1); evs.append([t, tb[i:j+ln2]]); i = j + ln2; continue
        if tb[i] & 0x80: status = tb[i]; i += 1
        n = 1 if (status & 0xF0) in (0xC0, 0xD0) else 2
        evs.append([t, bytes([status]) + tb[i:i+n]]); i += n
    for tick in targets:
        ons = [e for e in evs if e[0] == tick and (e[1][0] & 0xF0) == 0x90 and len(e[1]) == 3 and e[1][2] > 0]
        if len(ons) < 2: continue
        for k, e in enumerate(sorted(ons, key=lambda e: e[1][1])): e[0] += k * STEP
    evs.sort(key=lambda e: (e[0], 0 if (e[1][0] & 0xF0) == 0x80 or (len(e[1]) == 3 and (e[1][0] & 0xF0) == 0x90 and e[1][2] == 0) else 1))
    body = b''; last = 0
    for t, raw in evs: body += vlq_write(t - last) + raw; last = t
    out += b'MTrk' + struct.pack('>I', len(body)) + body
open(sys.argv[2], 'wb').write(out)
