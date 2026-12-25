---
name: sheet-music-reconstruction
description: Make clean, printable sheet music (PDF, MIDI and LilyPond source) from any piano video, or from screenshots of a score. Takes a YouTube/TikTok/other video link or file (falling notes, sheet music on screen, a filmed pianist or anything else with piano sound), an audio recording, screenshots, photos, or a MIDI file. Use when the user wants sheet music or a MIDI from a video, tutorial, cover or piano recording, wants screenshots of a score transcribed, reconstructed or engraved as a PDF, wants a Synthesia video or MIDI turned into notation, or wants an existing reconstruction re-checked bar by bar. Piano grand staff is the main case; single-staff parts work for screenshots.
---

# Sheet music from videos and screenshots

You turn a video or a pile of screenshots into a properly engraved score with
LilyPond, then prove it against the source. Accuracy beats speed: every note
in the output must be one the source shows, or be flagged as a guess.

Scripts are in `scripts/` next to this file (Python 3 with numpy, scipy,
pillow; videos also need ffmpeg, and links need yt-dlp). Templates are in
`templates/`. Run scripts with their full path; each explains itself with `-h`
or in its docstring.

## Pick the path

| The user has | Path |
|---|---|
| Screenshots or photos of a score | Sections 0-7 |
| Video that shows sheet music on screen | **A**, then sections 0-7 |
| Video with bars falling onto (or rising from) a keyboard | **B**, then 5-7 |
| Video with both | **A** for the printed notes, **B** as an independent check |
| A MIDI file | **B** from step 4 |
| Any other piano video (filmed pianist, visualizer, still picture), or a sound file | **C**, then B from step 4 |

If you can't tell which kind it is, grab one frame from the middle
(`ffmpeg -ss 60 -i video -frames:v 1 frame.png`) and look. If a video-watching
skill such as claude-video (`/watch`) is installed, it is handy for finding the
right section of a long video. Don't read notes from its frames: they are
scaled down too far.

Links: only fetch a video the user gave you or approved. If a site refuses the
download or wants a login, don't work around it; ask the user for the file.
Use `--cookies-from-browser` only if the user says yes to it. The result is for
the user's own practice: mention once that the arrangement belongs to its
arranger if they plan to share or sell it.

**Just a MIDI, or a quick draft?** Two one-step tools wrap path B:
`scripts/video_to_midi.py LINK_OR_FILE out.mid` and
`scripts/midi_to_sheet.py in.mid out.pdf --title ... [--lilypond PATH]`.
Use them when the user asks for exactly that; for a finished score follow B,
which adds the checks and the hand-tidying.

## A. Video showing sheet music -> page images

```
python scripts/video_pages.py VIDEO_OR_URL work/pages [--start 0:10 --end 3:20]
```

It splits the video wherever the page changes and saves the per-pixel median
of each page, so cursors, highlights, falling leaves and compression noise
vanish while the print stays. Then:

1. Look at `overview.jpg`. Two pages blended: lower `--change` (0.2). One page
   split in two: raise it (0.45). A score that scrolls smoothly: use
   `--every SEC` with overlapping frames.
2. Copy the pages to `screenshots/` and carry on from section 1. Repeats in
   the video show up as repeated pages: use the best copy, and keep the
   repeat structure in mind.
3. Something that never moves (logo, face cam) is still there. Look for the
   same bars elsewhere in the video before asking the user.

## B. Falling-notes video -> score

**1. Read the notes.**

```
python scripts/falling_notes.py VIDEO_OR_URL work/notes [--start 0:05 --end 3:10]
```

Cut off intros, outros and end cards with `--start/--end`; 720p or better
matters a lot (at 360p about one note in five was a phantom in testing).

**2. Check the keyboard.** Open `keyboard.png`. The pink ticks must sit on
white-key centres, the blue ones on black keys, `C4` on a real C, and the red
line where notes meet the keys. If not, read two C positions off that picture
and rerun with `--calibrate C2=212 --calibrate C6=980 --keyboard-top 560`.
When it says the octave is a guess (keyboard partly off screen), check it: key
labels in the video, the lowest bass note making sense, or ask the user to
compare the first note with a piano. Fix with `--octave 1` or `-1`.

**3. Check the notes.** Open a few `roll_NN.png` (time runs down; red outline =
right hand, blue = left, yellow = faint). Look for:
- bars without an outline: missed, lower `--sensitivity` (0.15);
- outlines on nothing or doubled one key over: phantoms, raise it (0.35);
- one outline over two bars: a repeated note whose gap was too thin to see.
  Fix by editing `notes.json`, or leave it and flag it;
- "hands GUESSED from pitch": the video uses one colour. Expect 5-10% of
  notes in the wrong hand where the hands are close together; fix the `hand`
  fields, or the staff in the `.ly`, by asking what one hand can reach.

**4. Write the score.**

```
python scripts/notes_to_score.py work/notes/notes.json <piece>.ly --title "..." --composer "..."
```

Read every line of its report. Tempo, meter, first downbeat and key are
guesses, each with an override (`--bpm`, `--meter`, `--downbeat`, `--key`,
`--keychange`). Signs of a wrong guess:
- most notes tied over barlines, or chords changing mid-bar: wrong
  `--downbeat` or `--meter`;
- everything in 16ths, or everything in halves: double or half the `--bpm`;
- triplets everywhere: try `--meter 6/8` or `12/8`;
- strange accidentals: wrong `--key`, or a key change;
- a wash of odd syncopation: free playing, add `--rubato`;
- bass notes that keep landing half a beat before or after the barline: the beat
  slipped. "Barlines moved to where the chords change" means the script saw
  this and fixed it. It lists the seconds where a bar came out odd: check those
  bars first. If it is still wrong, list the bass notes with their times, find
  the spacing of the chord changes, and rebuild the beats from those times;
- far too many bars in very free playing (Chopin and the like), even when the
  report says the fit is good: if one hand keeps a steady pattern such as
  bass-chord-chord, use `--pulse L` (or `R`) with the right `--meter` and a
  `--downbeat`. It takes the beat from that hand and is exact however much the
  player stretches time. It is chosen by itself when the pattern is clear; a
  waltz pattern needs `--meter 3/4`. Cut `notes.json` before a cadenza or any place the
  pattern stops, and write that part by hand.

**5. Prove it.** Compile (section 5), then compare the engraved MIDI with what
the video showed:

```
python scripts/compare_notes.py work/notes/notes.json <piece>.mid --beats <piece>.beats.json
```

It lists every missing and extra note by time. Aim for 100%; explain anything
left. (`tests/make_falling_video.py` can render `notes.json` back into a
falling-notes video to hold next to the original.)

**6. Make it readable.** The script gets the notes and rhythm down; you make it
music. View every page and edit the `.ly` like an engraver: simplify fussy
rests and ties, move notes between staves where one hand clearly takes them,
add section barlines and chord symbols if wanted. After edits, rerun step 5.
Trills, turns and runs come out as clusters or odd ties: list that bar's notes
with their positions and write them properly (`\trill`, grace notes, tuplets,
small notes for a cadenza). A trill sign or a grace note over a barline then
shows as a difference in step 5; anything else is a mistake.
If keys light up when played, that is a second, independent reading: sample one
spot per key over time and compare the onsets with `notes.json`.
A falling-notes video never shows pedal, dynamics, fingering or slurs: don't
invent them, and tell the user they aren't there.

## C. Any piano video, from its sound

```
python scripts/video_to_midi.py VIDEO_OR_URL work/piece.mid [--from sound]
```

Needs a one-time install, `python scripts/audio_setup.py --yes` (about 400 MB
to download, 1 GB on disk, in `~/.sheet-music-reconstruction`). Ask the user first.

Without `--from` it reads falling notes if there are any, listens as well, and
says which it used. **Trust the sound over the picture** when they disagree:
the notes or the score on screen are sometimes not what is being played, and
smoke, sparks or fancy effects can make the picture unreadable. Use this to
check path A or B too.

Then go to B step 4 with the MIDI, or with `notes.json` in the "(check)"
folder. What to watch for, compared with falling notes:
- **Hands are always a guess**, about 90-95% right in tests. Look for bars
  where one hand would have to reach more than a tenth and move those notes.
- Octaves struck together, and long-held or very soft notes, are the ones that
  go missing. Add an octave only where the pattern around it has one.
- It hears piano. A quiet voice or beat over a piano is fine; a full band, or a
  song without a piano, gives nonsense. Say so instead of engraving it.
- There is no picture to check against. Compare doubtful bars with their repeats
  and let the user judge by ear (A/B clips, section 6).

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

Install Python deps if missing: `pip install numpy scipy pillow`. For video
links also `pip install -U yt-dlp` (sites change often: update it first when a
download fails). ffmpeg: `winget install Gyan.FFmpeg`, `brew install ffmpeg`,
or the distro package.

`python tests/selftest.py --lilypond PATH` checks the whole falling-notes
chain in about a minute with a made-up piece.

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

## 6. Verify against the source before delivering

(For falling-notes videos this is B step 5, plus the roll images for doubtful spots.)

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
- that lyrics were omitted, if the source had any;
- for videos: whether the notes came from the picture or the sound, which of tempo, meter, key and hands you guessed,
  and that pedal and dynamics aren't in the source.

Keep the `.ly` tidy: it's how later corrections get made quickly.
