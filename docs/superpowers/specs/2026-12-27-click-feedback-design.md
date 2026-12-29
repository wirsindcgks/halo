# Feedback for clicks in the picture (#76)

Adds to the [bar for the selected moving head](2026-12-27-control-bar-design.md) (#74). What a click chooses
stays the same.

## Why

On the simulated stage, a click without a selected moving head, before taking control or outside the allowed
area did nothing, and nothing said so. In a hurry, the operator cannot tell this from a broken program. A
click on the name tag of W1 while W2 was selected sent W2 away from its person.

## What the operator sees

- **A click that cannot be used** gets a red cross and a short reason beside it for 2 s: take control first,
  outside the allowed area, this person cannot be followed here, not calibrated, or finish arranging first.
- **Before the click:** while Halo controls the selected moving head, the mouse pointer is a cross in its
  colour. In "Automatic", the person under the mouse is highlighted in this colour. Without a highlight, the
  click lights the position. With touch, there is no preview.
- **Name tags** stand for the target below them: a click on the tag of another moving head aims the selected
  one at the same person or position. Only cards select, because selecting with a tag kept two moving heads
  from lighting the same place. The name at the pointer says which one moves. The box of a person always means
  the person, also where a tag covers it. A click on the tag of the selected moving head aims at the place of
  the click, so that its position can be corrected by a small distance.

## Approaches

- **A reason at the place of the click (chosen):** the operator is looking there.
- Only the line below the picture: already says what to do next, but was easy to miss in the test.
- Take control with the click in the picture: one click less, but Lightkey could lose a moving head by
  accident, which #74 rules out.

## Not part of this

A click just beside a person still lights the position, as decided in #74.
