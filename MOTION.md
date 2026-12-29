# Motion rules for Ollie Checks

Taken from the code and the episode "The Unasked Credit Card" (2026-12-29).
Code: `shorts_agent/motion.py` (fact card), `shorts_agent/captions.py` (captions).

## Colours
- Paper #FFF6E0: cards. Ink #1D1408: the big line. Rust #8A3B12: the small line.
- Marker yellow #FFD400: one accent per card, and Ollie's spoken words.
- Light blue: Buddy's spoken words only.

## Type
DejaVu Sans Bold. Card: big line up to 104 px, small line up to 44 px, both shrink to fit.
Captions 60 px, 210 px from the bottom.

## Timing (30 fps, 1080x1920)
- In: card 0-0.42 s, letters 0.12-0.8 s, marker 0.4-0.8 s, small line 0.5-0.85 s.
- Hold: a card is on screen for 2.6 s in total. On a shorter line it goes on into the next scene.
- Out: 0.22 s when it was carried over, otherwise it is cut with the scene.

## How things move
Ease out, one small settle. Text rises from behind an edge. One thing moves at a time.
Every frame is worked out from the time alone, no unseeded randomness.

## Place
Cards at the top (200 px from the edge), captions at the bottom, faces stay free.

## Never
1. Typewriter text, glow, gradients on text.
2. A number that counts through wrong values: show the true number only.
3. A figure that is not in the fact-checked script.
4. More than two cards in an episode.
5. Text over eyes or mouth.

## Done right
Ollie says "Look." The paper card settles above the heroes, "1958, FRESNO" rises letter by letter,
the yellow line draws under it, "The first mass card drop" follows. The scene cuts to the street
of 1958, the card is still there long enough to read, then lifts away.
