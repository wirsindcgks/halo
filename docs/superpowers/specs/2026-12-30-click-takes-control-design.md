# A click in the picture takes control (#100)

Changes the [control bar](2026-12-27-control-bar-design.md) (#74) and the
[feedback for clicks](2026-12-27-click-feedback-design.md) (#76), which both kept a click from taking control.

## Why

Lighting someone with a free moving head took a click on "Take control" first. Clicking the moving head and
then the target is enough to say what the operator wants.

## What the operator sees

- A click on the card of a free moving head selects it, and nothing is sent. If it can be used, the picture
  and the bar show the same as for a controlled one: its name at the mouse pointer, the highlighted person,
  the hint. "Automatic" and "Position" can already be chosen.
- The next click in the picture takes control and lights the target. A click that cannot be used changes
  nothing, and the note says why.
- Releasing a moving head ends its selection, so an accidental click does not take control again. If another
  one is selected, that one stays selected. "Release all" and the start of a calibration end every selection.
  Open settings belong to the selected moving head and close with it.
- "Position" stays chosen until the release, also when it was chosen before taking control.
- "Take control" and the number keys work as before.

## Approaches

- **`Engine.go_to` and `Engine.follow` take control when the target is allowed (chosen):** checking the target
  and taking control happen under one lock, so a refused click never takes control, not even for a moment.
- The user interface takes control first and gives it back after a refused click: the `control` thread could
  run in between.
- The user interface checks the target before: the checks of the engine would exist twice.
