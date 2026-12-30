# Pages without a bar at the bottom (#111)

Since #102, the toolbar switches between the pages. "Close", "Done", "Cancel" and "Save" at the bottom of
Camera, Moving heads and Calibrate are not needed any more.

## What the operator sees

- **No bar** on Camera, Moving heads, a single moving head, its OSC addresses and Calibrate. The path at the
  top, the toolbar and Esc lead back.
- **Changes are saved by themselves:** choices and switches at once, sliders and numbers when they rest for a
  moment, texts with Enter or when leaving the field. So the camera does not connect again with every letter.
  Leaving the page saves what is still open.
- **A new kind of camera** without an address or a file does not replace the current camera; the page says so.
- **The mouse wheel** scrolls Camera and Moving heads and changes no values there, because a change by accident
  would now apply at once.
- **A new moving head** is created as soon as its name can be used.
- **Values that cannot be used**, such as a name that is taken, are not saved, and the top of the page says
  why. Leaving the page then asks: discard or stay.
- **A calibration started in the list** leads back there with "Moving heads" or Esc.

## Approaches

- **Save while editing (chosen):** the effect is visible at once.
- Save when leaving the page: simpler, but the operator does not see what a value does.
- Keep the bar for a single moving head only: changes could be discarded, but the page would work differently
  from all others.

## Not part of this

In the calibration, the mouse wheel still changes the values.
