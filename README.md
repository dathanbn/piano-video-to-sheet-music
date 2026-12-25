# Piano video to sheet music

Turn any video into sheet music you can print. A free [Claude Code](https://claude.com/claude-code) skill.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/what-it-is-dark.svg">
  <img alt="A piano video with falling notes becomes printed sheet music of the same notes" src="assets/what-it-is-light.svg" width="100%">
</picture>

## What it can do

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/inputs-outputs-dark.svg">
  <img alt="Inputs: video link, video file, recording, MIDI, screenshots. Outputs: PDF sheet music, MIDI, editable score" src="assets/inputs-outputs-light.svg" width="100%">
</picture>

## How to use it

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/how-to-use-dark.svg">
  <img alt="1. Paste a link. 2. Claude writes it out. 3. Print the PDF." src="assets/how-to-use-light.svg" width="100%">
</picture>

**First, install it once.** You need Python, [ffmpeg](https://ffmpeg.org) and [LilyPond](https://lilypond.org). On Windows, use PowerShell.

```
git clone https://github.com/dathanbn/piano-video-to-sheet-music ~/.claude/skills/sheet-music-reconstruction
pip install numpy scipy pillow yt-dlp uv
python ~/.claude/skills/sheet-music-reconstruction/scripts/audio_setup.py --yes
```

**Then open Claude Code and say what you want.**

```
make sheet music from this: https://www.youtube.com/watch?v=...
```

**Want something changed? Just say so.** For example, "check bar 12 again" or "this is in 3/4".

## Formats

| In | |
|---|---|
| **Video link** | YouTube, TikTok and most other sites |
| **Video file** | MP4, MOV, MKV, WebM |
| **Recording** | MP3, WAV, M4A |
| **MIDI** | MID |
| **Screenshots** | PNG, JPG |

| Out | |
|---|---|
| **PDF sheet music** | To print and play from ([example](examples/mozart-k545.pdf)) |
| **MIDI** | To listen to, or open in MuseScore ([example](examples/mozart-k545.mid)) |
| **Editable score** | LilyPond file ([example](examples/mozart-k545.ly)) |

Piano only. Falling-notes videos (Synthesia) come out best. Check the rhythm where the player speeds up or slows down.

<details>
<summary><b>Use it without Claude</b></summary>

Works with everything above except screenshots.

**Windows:** double-click `Video to MIDI.bat` and paste a link, or drag a file onto it. Then drag the MIDI it makes (in `Music\Sheet Music`) onto `MIDI to Sheet Music.bat`.

**Any system**, from the skill's folder:

```
python scripts/video_to_midi.py "LINK OR FILE" song.mid
python scripts/midi_to_sheet.py song.mid --title "Song"
```

If the score looks wrong, add one of these to the second command:

| Problem | Add |
|---|---|
| Wrong number of beats in a bar | `--meter 3/4` |
| Barlines in the wrong place | `--downbeat 6.4` (a second where a bar starts) |
| Notes twice too long or short | `--bpm 76` |
| Wrong key | `--key "Eb major"` |

</details>

MIT license. Listening by [Transkun](https://github.com/Yujia-Yan/Transkun).
