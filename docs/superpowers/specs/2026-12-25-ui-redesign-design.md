# Redesign of the user interface (#63)

Partly replaced by the [bar for the selected moving head](2026-12-27-control-bar-design.md) (#74).

## Why

The operator sits at the lighting desk in a dark hall and operates Halo on the side, possibly by touch. The
light windows dazzled, the camera picture filled only 40 % of the window, the cards did not say what a wash
does, and the X did not say whether it switches off the light, the following or the whole moving head.

## What the operator sees

**Look:** all windows are dark, whatever the system uses. Buttons have icons. Red is only for warnings.

**Main window:** a toolbar (configuration, camera, moving heads, calibrate, arrange), the camera picture in
the whole rest, and below it one line with a hint and the detection rate.

**Cards** lie on the picture. A small one has the name, the state as icon and text, and quick buttons: take
control, or position, person and the light. Choosing a target there does not open the card.
Taking control also chooses "Position", so that two clicks light a position. An open one has
all buttons with their names: position, person, release control, and settings as a gear at the bottom right.
The light is always the bulb at the top right, yellow while it is on. Clicking the name opens the card or
makes it small again. The picture belongs to the moving head used last, whether its card is open or not.

| State | Text |
|---|---|
| released | Not controlled |
| fading out before the release | Releasing… |
| engaged, no target | Choose a target / Click a position / Click a person |
| on the way | Moving… |
| lit | Follows a person / At the position |
| light off | Follows in the dark / Position, light off |
| person not found or out of the area | Person lost |
| not usable | Not calibrated / OSC profile missing |

**Arranging:** only while "Arrange" is on, cards can be dragged and all other clicks in the picture are
ignored. The place is stored for each moving head (`card`), relative to the picture, so that it stays at the
same part of the truss when the window changes. Cards are always kept inside the window.

**Light off** fades out and keeps the target; the wash goes on following. **Light on** lights it again
without the waiting time, because it is already there. Clicking a target always switches the light on. A
person lost in the dark ends the target. **Release control** fades out, ends the target and releases.

**In the picture:** each moving head has its own colour for the card, the circle at the target and a cone of
light from the card to it. Circle, cone and the box of the person are grey while the light is off.

**First start:** a panel with three steps (camera, moving head, calibration) while one of them is missing.

**Calibration:** the picture on the left, on the right the tabs "Points" and "Area". Points are numbered and
free; only the selected one shows its values. The area is drawn by clicking the corners in order and closed
by clicking the first one. The old area stays valid until then. Afterwards corners can be dragged and
deleted, and a click on an edge inserts one. Crossing edges give a warning.

## Not part of this

The calculated waiting time (#61), other places for the calibration controls, other settings.

## Approaches

- **Cards as Qt widgets on top of the picture (chosen):** keeps the tested buttons, shortcuts and dialogs.
- Everything painted into the picture: free in its look, but buttons, touch and accessibility by hand.
- A new interface with QML: more animation, but a rewrite of every window without a gain for the operator.

## Technical decisions

- `HeadControl` gets a wish for light. "Light off" keeps the phase in which the wash follows its target and
  only takes the level to 0; Halo goes on sending, so that the wash moves along in the dark.
- `MovingHead.card` is optional, so that existing configuration files stay valid. Storing it does not reset
  the temporary settings of a wash.
- Icons are small SVG texts in the code, drawn by QtSvg, which is part of `pyside6-essentials`.
