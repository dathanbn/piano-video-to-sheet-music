# sheet-music-reconstruction

A [Claude Code](https://claude.com/claude-code) skill that makes clean,
printable piano sheet music (PDF, MIDI and LilyPond source) from:

- **any piano video**: it listens to what is played, whatever the video shows,
- **falling-notes videos** (Synthesia-style tutorials), read from the picture and
  checked against the sound,
- **videos that show sheet music on screen**, or
- **screenshots** of a score.

Give Claude a link, a video file or a folder of screenshots and ask for the
sheet music.

## Install

```
git clone https://github.com/dathanbn/sheet-music-reconstruction ~/.claude/skills/sheet-music-reconstruction
pip install numpy scipy pillow yt-dlp uv
```

On Windows, run that in PowerShell. Also needed: [ffmpeg](https://ffmpeg.org) for
videos, and [LilyPond](https://lilypond.org) (the skill installs it locally if it's
missing).

To let it listen, run this once. It downloads about 400 MB into its own folder,
`~/.sheet-music-reconstruction`:

```
python ~/.claude/skills/sheet-music-reconstruction/scripts/audio_setup.py --yes
```

Then start Claude Code and paste a link: "make sheet music from this".

## Two tools you can use without Claude

**1. Video to MIDI.** Double-click `Video to MIDI.bat` and paste a link, or drag a
video file onto it. The MIDI lands in `Music\Sheet Music`. It says
whether the notes came from the picture or the sound; when the two don't match, it
goes with the sound, because that is what is really played.

**2. MIDI to sheet music.** Drag any piano MIDI onto `MIDI to Sheet Music.bat`. The
PDF appears next to it, with an editable `.ly` file. It prints what it decided
(tempo, meter, key) and checks that every note made it into the score.

The `.bat` files are for Windows. Anywhere, on the command line:

```
python scripts/video_to_midi.py "LINK OR FILE" song.mid
python scripts/midi_to_sheet.py song.mid --title "Song" --composer "Name"
```

If a guess is wrong, rerun the second one with `--meter 3/4`, `--key "Eb major"`,
`--downbeat 6.4` (seconds) or `--bpm 76`. A MIDI made by notation software already
holds these, and they are used as they are. Expect a clean draft: ornaments and
free cadenzas are where a person (or Claude, with the skill) still improves it.

## How it works

**Sound.** `listen.py` runs [Transkun](https://github.com/Yujia-Yan/Transkun), a piano
transcription model, on your own computer. It hears each note's pitch, start,
length and loudness, and the pedal. Which hand plays what is worked out from what
two hands can reach.

**Falling notes.** `falling_notes.py` finds the on-screen keyboard, measures how
fast the notes move, and unrolls the whole video into one long piano roll,
averaging every frame along the motion so sparks and compression noise wash
out. It reads each note's pitch, start, length and hand (by colour, or by
position when there is only one colour). `notes_to_score.py` then finds the
beat (steady, or drifting with a human player), meter, key, triplets, held
voices and clefs, and writes LilyPond. If the chords clearly change somewhere
other than on its barlines, it moves the barlines there. `compare_notes.py` checks the engraved
result against the video, note by note.

**Sheet music on screen.** `video_pages.py` splits the video into pages and takes
the per-pixel median of each, which removes cursors, highlights and anything
else that moves. The pages then go through the screenshot path.

**Screenshots.** Claude puts them in bar order, catches missing bars, measures
the staves, reads the notes with labelled guide lines and zooms, engraves the
score and checks it bar by bar, with A/B MIDI clips for disputed notes.

[SKILL.md](SKILL.md) has the full workflow.

## Tested so far

**Sound only**, compared with the true notes:

| Test | Notes found | Notes correct |
|---|---|---|
| Chopin Nocturne Op. 9 No. 2, the 4-minute video below (1,298 notes) | 99.8% | 100% |
| Its first minute with added echo, hiss and heavy compression | 100% | 99.7% |
| Its first minute with an artificial voice and drum beat on top | 99.4% | 100% |

That video has a clean digital piano, so expect less from an old or distant
recording. On a real pop cover whose smoke and glow defeated the picture reader, it
heard 1,207 notes. There was no true score to compare with, but its own draft now puts
85% of the barlines where a careful hand edit put them (none, before it looked at chord
changes); the rest are mostly in the sparse opening and where the player slows down.

**Falling notes.** One real video in full: a 4-minute Synthesia recording of Chopin's Nocturne Op. 9
No. 2 (720p, glow effects, very free tempo). All 1,298 notes were read, checked
against the keys lighting up on the on-screen keyboard, and the 34-bar score
matches them. The two tools alone get the meter, key and first bar right and
1,297 of the 1,298 notes into the score; the ornaments and cadenza were then
tidied by hand.

The rest are generated videos with known notes:

| Test | Notes found | Notes correct |
|---|---|---|
| 720p, dark or light background, falling or rising | 100% | 100% |
| 1080p60, one colour | 100% (bar one hidden overlap) | 100% |
| 720p with sparks, note labels, noisy background | 100% | 100% |
| 720p with glow around struck notes | 100% | 99.5% |
| 360p, same effects, heavy compression | 97% | about 90% |
| Drifting-tempo performance to score (1,047 notes) | 100% | 100% |
| 10-page score video with moving overlays | 10 of 10 pages, 50 of 50 staves | |

Real videos vary more than this. The skill has Claude check the detected
keyboard and notes by eye, and there are manual overrides for everything.

## Limits

- Piano only. Other instruments in the background are mostly ignored, but a full band
  or a song without a piano won't work.
- From sound, hands are a guess (about 95% right on the Nocturne), and octaves struck
  together can lose a note.
- Falling notes: use 720p or better.
- Repeated notes drawn with no visible gap merge into one.
- One-colour videos: hands are guessed from pitch (91-100% right in tests).
- Pedal, dynamics and fingering aren't written in the score.
- Lyrics are intentionally never reproduced.

## Check the install

```
python tests/selftest.py --lilypond PATH_TO_LILYPOND
```

Only use videos you're allowed to download, and respect the arranger's rights
in what you make from them.

## License

MIT
