"""Turn a per-bar chord list into LilyPond `harmony` (chord symbols) and
`pedals` (sustain pedal changing on every chord) variables.

Usage: python chords_pedals.py CHORDS.txt LAST_BAR OUT.ly

CHORDS.txt, one bar per line, chords in LilyPond chordmode spelling with a
duration after each, comma separated. Bars left out get no chord and no pedal
(the pedal is released when one is reached):
    3: c 1
    5: d:m 2, g 2
    10: c:sus2 2, g:aug 2
    39: e:m/g 1
    42: g:sus2 2., g:sus2 4
The last bar's pedal is released just before the end.
"""
import re, sys

def parse(path):
    bars = {}
    for line in open(path, encoding="utf-8"):
        line = line.split("#")[0].strip()
        if not line: continue
        b, rest = line.split(":", 1)
        bars[int(b)] = [tuple(c.split()) for c in rest.split(",") if c.strip()]
    return bars

def chord_token(name, dur):
    # c:sus2 + 2 -> c2:sus2 ; g/b + 1 -> g1/b ; e:m/g -> e1:m/g
    m = re.match(r"([a-g](?:is|es|s)*)(.*)", name)
    return f"{m.group(1)}{dur}{m.group(2)}"

def main():
    path, last, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    bars = parse(path); ch = []; pd = []; on = False
    for b in range(1, last + 1):
        if b not in bars:
            ch.append(f"s1 % {b}")
            pd.append(f"s1\\sustainOff % {b}" if on else f"s1 % {b}"); on = False
            continue
        cs, ps = [], []
        for name, dur in bars[b]:
            cs.append(chord_token(name, dur))
            ps.append(f"s{dur}" + ("\\sustainOff\\sustainOn" if on else "\\sustainOn")); on = True
        ch.append(" ".join(cs) + f" % {b}"); pd.append(" ".join(ps) + f" % {b}")
    if on:  # release on the last 16th of the final bar
        pd[-1] = f"s2.. s16\\sustainOff % {last}"  # assumes a final whole-bar chord
    with open(out, "w", encoding="utf-8") as f:
        f.write("harmony = \\chordmode {\n  " + "\n  ".join(ch) + "\n}\n\npedals = {\n  " + "\n  ".join(pd) + "\n}\n")
    print(f"wrote {out}")

if __name__ == "__main__":
    main()
