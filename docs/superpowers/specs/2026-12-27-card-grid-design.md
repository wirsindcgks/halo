# Grid for arranging the cards (#77)

Adds to the [bar for the selected moving head](2026-12-27-control-bar-design.md) (#74).

## Why

The cards show where the moving heads hang, which is often symmetric. Placed by eye, they end up slightly
askew, and what is symmetric in one window is not in another one.

## What the operator sees

- While the cards are arranged, faint lines lie over the picture: 24 columns, with a slightly brighter line in
  the middle, and rows at the same distance.
- A dragged card follows the mouse. Within 10 pixels of a line, its middle snaps to it.
- It also snaps to the height of another card and to the place opposite it. These go before the grid. A thin blue
  line between the two shows that they are symmetric.

## Approaches

- **A magnet near the lines (chosen):** moves smoothly, and every other place is still possible.
- Jumping from line to line: always tidy, but it feels jerky and needs a key for the places between.
- Only the snapping between cards, without lines: nothing helps with the first card.

## Technical decisions

- `MovingHead.card` stays the top left corner in the configuration file. The middle of the card is what keeps
  its place in the picture; half a card of the usual size lies between the two. Cards placed before can move
  slightly in windows that are much larger or smaller.
