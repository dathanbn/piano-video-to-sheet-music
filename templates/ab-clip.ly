\version "2.26.0"
% A/B listening clip: the bar in question plus one bar either side.
% Make two copies (..._A_current.ly / ..._B_alternative.ly) that differ only in
% the disputed notes, compile both, and let the user pick by ear.
% Run scripts/roll.py on the MIDI afterwards if arpeggios matter (LilyPond's
% MIDI ignores \arpeggio).
\score {
  \new PianoStaff <<
    \new Staff \with { midiInstrument = "acoustic grand" } { \time 4/4 \clef treble
      % bar before | disputed bar | bar after
    }
    \new Staff \with { midiInstrument = "acoustic grand" } { \time 4/4 \clef bass
    }
  >>
  \midi { \tempo 4 = 76 }
}
