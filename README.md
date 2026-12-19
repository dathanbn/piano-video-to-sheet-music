# sheet-music-reconstruction

A [Claude Code](https://claude.com/claude-code) skill that rebuilds a clean,
printable score (PDF, MIDI and LilyPond source) from screenshots of sheet
music, for example frames grabbed from a piano tutorial video whose PDF link
is missing.

It covers the whole job:

- putting screenshots in bar order and catching missing bars;
- measuring the staves (`find_staves.py`) and drawing labelled guide lines
  so pitches can be read reliably, even on tilted or dark video frames
  (`guides.py`, `zoom.py`);
- a notehead detector as a second opinion (`heads.py`);
- chord symbols and pedal marks from a simple per-bar list (`chords_pedals.py`);
- engraving with [LilyPond](https://lilypond.org) from a piano template, with
  fixes for the layout problems that come up;
- a bar-by-bar verification pass, and A/B MIDI clips for disputed notes,
  with arpeggios rendered as rolled chords (`roll.py`).

Lyrics are intentionally never reproduced.

## Install

Copy this folder into your skills directory:

```
git clone https://github.com/dathanbn/sheet-music-reconstruction ~/.claude/skills/sheet-music-reconstruction
```

Requirements: Python 3 with `numpy`, `scipy` and `pillow`, and LilyPond
(the skill installs it locally if it's missing; no account needed).

## Use

Give Claude your screenshots and ask for the sheet music, e.g. *"rebuild this
sheet music from these screenshots as a PDF"*. See [SKILL.md](SKILL.md) for
the full workflow.

## License

MIT
