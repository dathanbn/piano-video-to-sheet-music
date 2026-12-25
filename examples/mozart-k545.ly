\version "2.24.0"
% Written by notes_to_score.py. One line per bar; edit freely.
\header {
  title = "Sonata in C, K. 545"
  composer = "W. A. Mozart"
  tagline = ##f
}
\paper {
  #(set-paper-size "letter")
  indent = 0
  top-margin = 12\mm
  bottom-margin = 12\mm
  left-margin = 13\mm
  right-margin = 13\mm
  ragged-last-bottom = ##t
}

global = { \numericTimeSignature \time 4/4 \tempo 4 = 120 }

rightOne = {
  \key c \major \clef treble \oneVoice c''2 e''4 g''4 | % 1
  b'4. c''16 d''16 c''4 r4 | % 2
  a''2 g''4 c'''4 | % 3
  g''4 f''8 e''16 f''16 e''4 r4 | % 4
  \bar "|."
}

rightTwo = {
  \oneVoice s1*96/96 | % 1
  s1*96/96 | % 2
  s1*96/96 | % 3
  s1*96/96 | % 4
}

leftOne = {
  \key c \major \clef treble \oneVoice c'8 g'8 e'8 g'8 c'8 g'8 e'8 g'8 | % 1
  d'8 g'8 f'8 g'8 c'8 g'8 e'8 g'8 | % 2
  c'8 a'8 f'8 a'8 c'8 g'8 e'8 g'8 | % 3
  b8 g'8 d'8 g'8 c'8 g'8 e'8 g'8 | % 4
  \bar "|."
}

leftTwo = {
  \oneVoice s1*96/96 | % 1
  s1*96/96 | % 2
  s1*96/96 | % 3
  s1*96/96 | % 4
}

music = \new PianoStaff <<
      \new Staff = "right" <<
        \global
        \new Voice = "right1" { \rightOne }
        \new Voice = "right2" { \rightTwo }
      >>
      \new Staff = "left" <<
        \global
        \new Voice = "left1" { \leftOne }
        \new Voice = "left2" { \leftTwo }
      >>
>>

\score {
  << \music >>
  \layout {
    \context { \Score \override BarNumber.break-visibility = ##(#f #f #t) }
  }
}
\score {
  \unfoldRepeats << \music >>
  \midi { }
}
