\version "2.26.0"
% Piano score template. Fill in right/left (and chords.ly from chords_pedals.py).
% Absolute pitch: c = C3, c' = C4 (middle C), c'' = C5.

#(set-global-staff-size 18)   % shrink (17, 17.5) if the last page holds only a few bars

\header {
  title = "TITLE"
  composer = "COMPOSER"
  tagline = ##f
}

\paper {
  #(set-paper-size "letter")
  top-margin = 12\mm  bottom-margin = 12\mm
  left-margin = 15\mm right-margin = 15\mm
  system-system-spacing.basic-distance = #14
}

global = { \key c \major \time 4/4 }

% Put a bar that repeats in a variable and reuse it: rhA = { ... }  then \rhA

right = {
  \global
  R1 |                                   % 1
  % ... one bar per line, with the bar number as a comment
  \bar "|."
}

left = {
  \global \clef bass
  % REQUIRED if any \glissando starts on a chord and ends on one note:
  % without it LilyPond crams every system after it onto one page.
  \set glissandoMap = #'((1 . 0))
  R1 |                                   % 1
  \bar "|."
}

\include "chords.ly"   % defines harmony and pedals; delete with the two lines below if unused

\score {
  <<
    \new ChordNames { \set chordChanges = ##t \harmony }
    \new PianoStaff \with { instrumentName = "Piano" connectArpeggios = ##f } <<
      \new Staff = "up" \right
      \new Staff = "down" \left
      \new Dynamics \with { pedalSustainStyle = #'mixed } \pedals
    >>
  >>
  \layout {
    \context { \Score \override BarNumber.break-visibility = ##(#f #f #t) }
  }
}

\score {
  \unfoldRepeats <<
    \new Staff \with { midiInstrument = "acoustic grand" } \right
    \new Staff \with { midiInstrument = "acoustic grand" } \left
  >>
  \midi { \tempo 4 = 76 }
}
