# Piano video to sheet music

Turn any video into sheet music you can print.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/what-it-is-dark.svg">
  <img alt="A piano video with falling notes becomes printed sheet music of the same notes" src="assets/what-it-is-light.svg" width="100%">
</picture>

Heard a piano cover you love, but can't find the sheet music anywhere? Paste the link and get a score you can actually sit down and play. It's a free [Claude Code](https://claude.com/claude-code) skill, and you don't need to know any music software to use it.

## Get started

**1. Grab the basics.** You need [Python](https://www.python.org/downloads/) 3.12 or newer, plus two free helpers: ffmpeg reads the video, and LilyPond draws the score.

```
# Windows (PowerShell)
winget install Gyan.FFmpeg
winget install LilyPond.LilyPond

# Mac
brew install ffmpeg lilypond
```

**2. Add the skill.** Open a new terminal window and paste this in. The last line downloads the part that listens to the piano (about 400 MB, just this once).

```
git clone https://github.com/dathanbn/piano-video-to-sheet-music "$HOME/.claude/skills/sheet-music-reconstruction"
pip install numpy scipy pillow yt-dlp uv
python "$HOME/.claude/skills/sheet-music-reconstruction/scripts/audio_setup.py" --yes
```

**3. Open Claude Code and ask.**

```
make sheet music from this: https://www.youtube.com/watch?v=...
```

That's it! Claude listens, works out the rhythm and the hands, checks its work, and tells you where your PDF is. Want something changed? Just say so: "check bar 12 again", "this is in 3/4", "move that note to the left hand".

## What you can give it

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/inputs-outputs-dark.svg">
  <img align="right" width="400" alt="Inputs: video link, video file, recording, MIDI, screenshots. Outputs: PDF sheet music, MIDI, editable score" src="assets/inputs-outputs-light.svg">
</picture>

Pretty much anything with a piano in it:

- **Links** from YouTube, TikTok and most other sites
- **Videos:** MP4, MOV, MKV, WebM
- **Recordings:** MP3, WAV, M4A
- **MIDI files**
- **Screenshots or photos** of a score

You get back a PDF to print, a MIDI to listen to or open in MuseScore, and a LilyPond file if you like to tinker. Here's a bit of Mozart it made: [PDF](examples/mozart-k545.pdf), [MIDI](examples/mozart-k545.mid), [LilyPond](examples/mozart-k545.ly).

## Getting the best results

- Falling-notes videos (Synthesia style) come out cleanest, ideally in 720p or better.
- Any other piano video works from its sound. It caught 99.8% of the notes in a clean 4-minute Chopin video. Old or noisy recordings are harder.
- It's piano only, so skip the guitar solos and full bands.
- Give the rhythm a quick look where the player speeds up or slows down, and check which hand plays what.
- Pedal, dynamics, fingering and lyrics aren't written in, so that part is yours.

## No Claude? You can still use it

Two small tools do the job on their own, for everything except screenshots.

On Windows, open the skill's folder and double-click `Video to MIDI.bat`, then paste a link. The MIDI lands in `Music\Sheet Music`. Drag it onto `MIDI to Sheet Music.bat` and your PDF shows up right next to it.

On any system, from the skill's folder:

```
python scripts/video_to_midi.py "LINK OR FILE" song.mid
python scripts/midi_to_sheet.py song.mid --title "Song"
```

Something look off? Run it again with a little hint:

| What's wrong | Add this |
|---|---|
| Wrong number of beats in a bar | `--meter 3/4` to the second command |
| Barlines in the wrong place | `--downbeat 6.4` to the second (a time, in seconds, where a bar starts) |
| Notes twice too long or short | `--bpm 76` to the second |
| Wrong key | `--key "Eb major"` to the second |
| Intro or ending you don't want | `--start 0:10 --end 3:00` to the first |
| A link won't download | Run `pip install -U yt-dlp`, then try again |

## Give it a go

Pick a song you've always wanted to play and see what comes out. If it gets something wrong, [open an issue](https://github.com/dathanbn/piano-video-to-sheet-music/issues) with the link. That's how it gets better.

MIT license. The listening is done by [Transkun](https://github.com/Yujia-Yan/Transkun).
