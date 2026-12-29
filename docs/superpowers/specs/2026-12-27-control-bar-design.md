# Bar for the selected moving head (#74)

Replaces the parts of the [redesign](2026-12-25-ui-redesign-design.md) about open cards, the choice of the
target, the cones of light and the detection rate.

## Why

In a hurry, two clicks must be enough to take over a moving head and light a position or a person.
Following a person took three. An open card covered the stage. A colleague's proposal had a list on the
left and all controls in a bar below the picture. Its bar and its straight look are taken over. The list is
not: cards on the picture show where the moving heads hang, as in Lightkey.

## What the operator sees

- **Cards** on the picture are small and never open: colour bar, name, state, and on the right "Take
  control" or, while Halo controls it, the light bulb. Clicking the name only selects; taking control is
  always its own button, so that Lightkey does not lose a moving head by accident.
- **The bar** below the picture belongs to the selected moving head: name and state, what a click in the
  picture chooses, maximum brightness, settings, and take or release control. Its height and the places of
  its controls never change; what cannot be used is disabled.
- **Automatic** is chosen whenever a moving head is taken over: a click on a detected person follows them,
  any other click lights the position. **Position** always lights the position, also on a person. The choice
  stays until the moving head is released, also when a person is lost.
- **Maximum brightness** in the bar is the same value as in the settings: it applies at once and until Halo
  is closed, unless it is stored there.
- **Release all** at the top right, never hidden in a small window. **Arrange** is beside
  the bar (since #102); "Done" below the picture ends it.
- **In the picture:** a person who is followed has a box in the colour of the moving head with its name on
  it, a position a square. Only the selected moving head has a faint cone of light. Without light, all of
  it is grey.
- **Detection:** "Detection good", or a red warning with the rate when it is too slow. The rate and the
  hardware are in the tooltip.
- **Look:** straight edges and colour bars instead of round corners.

## Approaches

- **The click decides (chosen):** two clicks for both kinds of target. A click just beside a person lights
  the position; another click corrects it.
- Two buttons on each free card, "Position" and "Person", that also take control: unambiguous, but larger
  cards.
- The proposal unchanged, with a switch between position and person: three clicks whenever the other one is
  chosen.
