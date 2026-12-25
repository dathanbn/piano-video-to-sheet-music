# Piano video to sheet music

Turn a YouTube piano video into sheet music you can print.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/piano-video-to-sheet-music-dark.svg">
  <img alt="A piano video with falling notes on the left becomes printed sheet music of the same notes on the right" src="assets/piano-video-to-sheet-music-light.svg" width="100%">
</picture>

A free [Claude Code](https://claude.com/claude-code) skill. Give it a piano video, a Synthesia tutorial, a recording, a MIDI file or screenshots of a score. You get a PDF, a MIDI and an editable [LilyPond](https://lilypond.org) file.

## Install

You need Python, [ffmpeg](https://ffmpeg.org) and [LilyPond](https://lilypond.org). On Windows, use PowerShell.

```
git clone https://github.com/dathanbn/piano-video-to-sheet-music ~/.claude/skills/sheet-music-reconstruction
pip install numpy scipy pillow yt-dlp uv
python ~/.claude/skills/sheet-music-reconstruction/scripts/audio_setup.py --yes
```

The last line downloads the piano listener (about 400 MB). Then open Claude Code, paste a link and say "make sheet music from this".

## Without Claude

On Windows, double-click `Video to MIDI.bat`, then drag the MIDI onto `MIDI to Sheet Music.bat`. On any system:

```
python scripts/video_to_midi.py "LINK OR FILE" song.mid
python scripts/midi_to_sheet.py song.mid --title "Song"
```

If the rhythm looks wrong, add `--meter 3/4`, `--bpm 76` or `--downbeat 6.4` (seconds) to the second command.

## Good to know

- Piano only.
- From sound alone it heard 99.8% of the notes in a clean 4-minute Chopin video. Old or noisy recordings do worse.
- Check the rhythm where the player speeds up or slows down, and which hand plays what.
- Pedal, dynamics, fingering and lyrics aren't included.
- Only use videos you're allowed to download, and respect the arranger's rights.

MIT license. Listening by [Transkun](https://github.com/Yujia-Yan/Transkun).
