# Piano video to sheet music

Turn any video into sheet music you can print. A free [Claude Code](https://claude.com/claude-code) skill.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/piano-video-to-sheet-music-dark.svg">
  <img alt="A piano video with falling notes on the left becomes printed sheet music of the same notes on the right" src="assets/piano-video-to-sheet-music-light.svg" width="100%">
</picture>

## What you can put in

| Input | Examples | Needs Claude? |
|---|---|---|
| **A video link** | YouTube, TikTok and most other sites | No |
| **A video file** | MP4, MOV, MKV, WebM | No |
| **A piano recording** | MP3, WAV, M4A | No |
| **A MIDI file** | MID | No |
| **A video that shows sheet music** | Score videos with pages on screen | Yes |
| **Pictures of a score** | Screenshots, photos | Yes |

Piano only. A Synthesia-style video with falling notes gives the best result.

## What you get out

| Output | What it's for | Example |
|---|---|---|
| **PDF** | Printing and playing from | [Open](examples/mozart-k545.pdf) |
| **MIDI** | Listening, or opening in MuseScore or a music app | [Download](examples/mozart-k545.mid) |
| **LilyPond file** | Editing the score | [Open](examples/mozart-k545.ly) |

The score has both hands, the rhythm, the key and the time signature. It doesn't have pedal, dynamics, fingering or lyrics.

## Install

You need Python, [ffmpeg](https://ffmpeg.org) and [LilyPond](https://lilypond.org). On Windows, use PowerShell.

```
git clone https://github.com/dathanbn/piano-video-to-sheet-music ~/.claude/skills/sheet-music-reconstruction
pip install numpy scipy pillow yt-dlp uv
python ~/.claude/skills/sheet-music-reconstruction/scripts/audio_setup.py --yes
```

The last line downloads the part that listens to the piano (about 400 MB).

## How to use it

> [!TIP]
> Open Claude Code, paste a link and say **"make sheet music from this"**.

1. **Open Claude Code** in the folder where you want the files.
2. **Give it your music and say what you want.** For example:
   ```
   make sheet music from this: https://www.youtube.com/watch?v=...
   ```
   ```
   turn the screenshots in this folder into one clean PDF
   ```
   ```
   just give me the MIDI of recording.mp3
   ```
3. **Open the PDF.** Claude tells you where it is and which parts it had to guess.
4. **Ask for changes in plain words**, such as "check bar 12 again", "this is in 3/4" or "move that note to the left hand".

## How to use it without Claude

**Windows**

1. Double-click `Video to MIDI.bat` and paste a link, or drag a video or recording onto it. The MIDI is saved in `Music\Sheet Music`.
2. Drag that MIDI onto `MIDI to Sheet Music.bat`. The PDF appears next to it.

**Any system**, from the skill's folder:

```
python scripts/video_to_midi.py "LINK OR FILE" song.mid
python scripts/midi_to_sheet.py song.mid --title "Song" --composer "Name"
```

**If something looks wrong**, run the command again with one of these at the end:

| Problem | Command | Add |
|---|---|---|
| Wrong number of beats in a bar | second | `--meter 3/4` |
| Barlines in the wrong place | second | `--downbeat 6.4` (a second where a bar starts) |
| Notes twice as long or short as they should be | second | `--bpm 76` |
| Wrong key | second | `--key "Eb major"` |
| Intro or ending you don't want | first | `--start 0:10 --end 3:00` |

## Good to know

- From sound alone it heard 99.8% of the notes in a clean 4-minute Chopin video. Old or noisy recordings do worse.
- Check the rhythm where the player speeds up or slows down, and which hand plays what.

MIT license. Listening by [Transkun](https://github.com/Yujia-Yan/Transkun).
