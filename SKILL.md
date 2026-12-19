---
name: sheet-music-reconstruction
description: Rebuild a clean, printable sheet-music PDF (plus MIDI and LilyPond source) from screenshots of sheet music, such as frames grabbed from a piano tutorial or cover video whose PDF link is missing. Use when the user has screenshots or photos of a score and wants it transcribed, reconstructed, engraved or turned into a PDF, or wants an existing reconstruction re-checked bar by bar. Piano grand staff is the main case; single-staff parts work too.
---

# Sheet music reconstruction from screenshots

You turn a pile of screenshots of a score into a properly engraved score with
LilyPond, then prove it against the screenshots. Accuracy beats speed: every
note in the output must be one you actually saw, or be flagged as a guess.

Scripts are in `scripts/` next to this file (Python 3 with numpy, scipy,
pillow). Templates are in `templates/`. Run scripts with their full path;
every one prints usage with `-h` or in its docstring.

## 0. Set up the project folder

```
<Piece Name>/
  screenshots/1.png 2.png ...   (renamed in bar order)
  work/                          (staves.json, crops, previews: scratch)
  <piece>.ly  <piece>.pdf  <piece>.mid
```

LilyPond needs no account. If `lilypond --version` fails, install it locally:
- Windows: download the `mingw` zip from the official download page
  (lilypond.org links to gitlab), unzip into `tools/`, use
  `tools/lilypond-<ver>/bin/lilypond.exe`.
- macOS: `brew install lilypond`. Linux: the distro package, or the official
  tarball.

Install Python deps if missing: `pip install numpy scipy pillow`.

## 1. Order the screenshots and find the gaps

1. Read every screenshot. Find the bar number printed at the start of each
   system (zoom in: small numbers are easy to misread, e.g. 48 vs 42).
2. Copy them into `screenshots/` named `1.png`, `2.png`, ... in bar order.
   Don't modify the originals.
3. Write down the bar range each screenshot covers, then check the ranges
   join up. **A gap means bars no screenshot shows.** Tell the user the
   exact missing bars and which screenshots they fall between, and ask for
   that frame. Until it arrives, put `R1` placeholders there with a boxed
   markup saying the bars weren't visible; never invent them.
4. Note anything covering the music (logos, watermarks, decorations,
   cursors) and ask for a cleaner frame if it hides notes. If the user sends
   one in chat, it may not exist on disk: save it into `screenshots/` (or
   ask them to) before relying on it later.

## 2. Measure the staves

```
python scripts/find_staves.py work/staves.json screenshots/*.png
python scripts/guides.py work/staves.json work/guides screenshots/*.png
```

`find_staves.py` records each staff's top-line y, line spacing and a clef
guess (grand staff pairs: treble over bass). Open a few guide crops and
check the dashed guide lines sit on the staff lines. Fix `staves.json` by
hand when:
- the count is odd (a staff hidden by an overlay or cut off at the edge):
  add it from the guide crops, with the same spacing as its partner;
- a staff changes clef. The JSON clef is just the default; pass `--clef`
  to `zoom.py` where the left hand moves into treble, and read the
  `name/alt` pair `heads.py` prints.

## 3. Read the music, system by system

For each system, in this order:

1. **Overview.** Read the guide crops (`work/guides/<n>_s<system>_c<chunk>.png`).
   Write down, per bar: chord symbol, right hand, left hand, rhythm,
   articulations (arpeggio, trill, fermata, tie, triplet, glissando), pedal,
   clef changes, accidentals.
2. **Machine cross-check.** `python scripts/heads.py work/staves.json screenshots/N.png`
   lists filled noteheads with staff position and pitch. Compare with what
   you read. It misses hollow (half/whole) notes, notes under overlays and
   some chord clusters, and picks up lyrics text: it is a second opinion,
   not ground truth.
3. **Settle every doubt with a zoom.**
   `python scripts/zoom.py work/staves.json screenshots/N.png STAFF X0 X1 work/zoom [--clef T]`
   labels every line and space after refitting the staff to that spot
   (screenshots are often slightly tilted, so a staff measured across the
   page can be half a space off at one end). Use `--scale 10-12` and a
   narrow x range for chords.

Rules that catch most errors:
- **Dots tell you line vs space.** A dotted note's dot always sits in a
  space: a note on a line has its dot in the space just above, a note in a
  space has its dot level with it. Use this whenever a notehead looks
  "between" two positions.
- **Check every bar adds up** to the time signature in both hands.
- **Accidentals carry through the bar.** Watch the key signature.
- **Compare like with like.** When something is hard to read, measure it
  against a clear note of known pitch in the same screenshot (e.g. a pickup
  that looks like C–E next to an identical one that is: if this one sits
  one step higher, it's D–F).
- **Use repeats to read hidden notes.** Songs repeat sections; a note under
  an overlay can usually be read from the same bar elsewhere. Say when you
  did this.
- **But never assume repeats are identical.** Arrangers drop arpeggios,
  change a left-hand note, or add a fill in the second verse. Read every
  occurrence; make a variant variable when one differs.
- Read chord symbols too and check your notes agree with them; a clash
  usually means a misread note.

## 4. Write the LilyPond file

Start from `templates/piano-score.ly`.
- Absolute pitch (`c'` = middle C). One bar per line with `% <bar>`
  comments, so bars can be found and fixed later.
- Recurring bars go in variables (`rhA = { ... }`), with comments listing
  the bars that use them.
- Chord symbols and pedal marks: write a `chords.txt` (format in the
  script's docstring) and run
  `python scripts/chords_pedals.py chords.txt <last bar> chords.ly`.
- Header: title and composer only, unless the user wants more.
- **Lyrics: leave them out.** Song lyrics are copyrighted and must not be
  reproduced, even if they're in the screenshots. Keep notes and chord
  symbols. Tell the user lyrics were omitted.
- Mark ends of sections with `\bar "||"` where the original does, and the
  end with `\bar "|."`.

## 5. Engrave and look at it

Compile to a scratch folder, then copy the PDF/MIDI into place (on Windows a
MIDI open in a player is locked and the copy fails; say so instead of
silently leaving an old file):

```
lilypond -dno-point-and-click -o work/out <piece>.ly
lilypond -dno-point-and-click -fpng -dresolution=110 -o work/preview <piece>.ly
```

View every preview page. Known problems:
- **Everything after some bar squeezed onto one page**: a `\glissando`
  from a chord to a single note. Fix with
  `\set glissandoMap = #'((1 . 0))` at the start of that voice (already in
  the template).
- **Last page holds 2–3 bars**: lower `set-global-staff-size` by 0.5–1
  rather than forcing `page-count` (which overcrowds pages).
- Bar numbers must match the original's (check the first bar of a few
  systems).
- Collisions between chord symbols, trills and high ledger-line notes.

## 6. Verify against the screenshots before delivering

Go back through **every bar** and compare the engraved preview to the
screenshot, by eye and with zooms where it matters. When the user asks for
a re-check, do the same and report **every difference**: bar, hand, what
the score has, what the screenshot shows. Keep it to a table; no essays.

For any disputed note, make A/B listening clips so the user can decide by
ear: copy `templates/ab-clip.ly` twice (`barN_A_current.ly`,
`barN_B_screenshot.ly`) holding the bar before, the bar, and the bar after,
compile both. LilyPond's MIDI ignores `\arpeggio`; when the difference is
about rolled chords, run
`python scripts/roll.py in.mid out.mid <beats>` (beats counted from 0 in
quarter notes) to make them audible. Apply changes only after the user
picks.

## 7. Deliver

Send the PDF and say where the `.ly`, `.mid` and screenshots are. In the
message, list:
- missing bars (and that you're waiting on that frame), if any;
- every spot that is a best guess (covered by an overlay, blurry, inferred
  from a repeat), by bar number;
- that lyrics were omitted.

Keep the `.ly` tidy: it's how later corrections get made quickly.
