# Calibrate as a page like the others (#129)

Completes the toolbar of #102 and the [pages without a bar at the bottom](2026-12-30-save-automatically-design.md)
(#111).

## Why

"Live", "Camera" and "Moving heads" open a page. "Calibrate" opened a menu instead, with "W1…" and "W2…". It
looked different from everything else, and the current page stayed highlighted beside it.

## What the operator sees

- **"Calibrate" opens a page** with a title and one row for each moving head, as on "Moving heads": its colour,
  its name and the number of its points. A click on a row starts the calibration.
- **The icon at the end of a row** says what a click does: the one of "Calibrate" here, a pencil on "Moving
  heads". Two lists with the same arrow would be easy to mix up.
- **Opening the page releases nothing** and switches no light on. The description says that choosing a moving head
  releases all of them.
- **A short description below the title** of "Camera", "Moving heads" and "Calibrate" says what the page is for.
  It takes the same height on every page, so that nothing moves when the operator changes between them.
- **During a calibration,** "Calibrate" stays highlighted. A click on it or Esc ends the calibration and shows
  the page again, to go on with the next moving head.
- **The list on "Moving heads"** has no button "Calibrate" any more, because the page does the same. It still
  says when a moving head is not calibrated, but not the number of points.
- **The same margins everywhere:** 24 px between the window and everything in it, on all pages and in every
  size of the window. The picture has the same distance to the controls below and beside it. A scroll bar
  appears in the margin and moves nothing. The pages use the full width, now that no side navigation is beside
  them. "Arrange" is as high as the controls beside it.
- **Buttons are clearly lighter** than the panels, and the frames of the panels are darker than before. Both
  used to have the same frame, so a button looked like one more panel.
- **"Restore the start values" asks first,** because it overwrites all values of the detection at once.

## Approaches

- **A page (chosen):** all four buttons work the same, and it shows which moving heads still need a calibration.
- Start with the first moving head at once: one click less, but it would release all and switch a light on.
- Only change the look of the menu: it would still be the only button that opens one.
