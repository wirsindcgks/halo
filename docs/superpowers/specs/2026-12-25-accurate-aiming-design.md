# More accurate aiming between the calibration points (#66)

## Why

Between the calibration points, a wash missed the target by up to 1.4 m with 9 exact points on the
simulated stage. The light on a person has a radius of about 0.95 m. The spline knew nothing about how a
camera and a moving head see a stage.

## Goals

- With 6 to 9 points, the largest error on the simulated stage is clearly below 0.95 m, also when the points
  are aimed with an error of 1°.
- At a calibration point, the wash does exactly what the operator has set.
- Existing configurations work unchanged: no new setting and no new entry in the file.

Not goals: finding the place of the camera or of the moving head, targets at different heights, a comparison
with a real stage (nobody has calibrated one yet).

## Approaches

Mean / largest error in meters, both moving heads, 240 places:

| Case | Points | Spline | Projective | Projective, corrected |
|---|---|---|---|---|
| Exact values | 4 | 1.92 / 3.80 | 0.00 / 0.00 | 0.00 / 0.00 |
| Exact values | 9 | 0.43 / 1.37 | 0.00 / 0.00 | 0.00 / 0.00 |
| Aimed with 1° random error | 4 | 1.92 / 3.92 | 0.21 / 0.65 | 0.21 / 0.65 |
| Aimed with 1° random error | 6 | 0.57 / 1.55 | 0.12 / 0.45 | 0.13 / 0.50 |
| Aimed with 1° random error | 9 | 0.46 / 1.49 | 0.10 / 0.33 | 0.13 / 0.52 |
| Lens distortion of 15 % | 9 | 0.39 / 1.33 | 0.10 / 0.21 | 0.09 / 0.19 |
| Target 0.4 m lower | 9 | 0.55 / 1.53 | 0.21 / 0.23 | 0.21 / 0.23 |
| Tilt 0 is 10° beside the axis | 9 | 0.43 / 1.37 | 0.10 / 0.34 | 0.06 / 0.36 |
| Tilt 0 is 45° beside the axis | 9 | 0.43 / 1.37 | 0.74 / 1.58 | 0.29 / 0.80 |

- **Projective, corrected (chosen).** Exact at the points, and it takes up what the model does not know, such
  as lens distortion.
- Projective only: evens out errors of aiming a little better, but misses points the operator has set.
- Spline with more points: needs about 21 points for a similar result with exact values.

## How it works

- **Direction:** for targets at about the same height, the direction of the beam is `M * (x, y, 1)`, with a
  3 x 3 matrix `M` that is fitted to all points. How the moving head hangs does not matter.
- **Zoom:** the distance to the target follows from the same model, so `tan(zoom / 2) * |M * (x, y, 1)|` is a
  linear function of the position, fitted to all points. The same zoom at all points is used everywhere.
- **Correction:** a thin-plate spline adds what is left at the points, to the direction and to the zoom.
- **Pan and tilt:** a direction belongs to several pairs of pan and tilt. The tilt gets the sign it has at the
  points; when they have both signs, it may change. Of the pairs in the range of the device, a new target gets
  the pan nearest to the middle of the pan values of the points. While the wash follows a person, it gets the
  pan nearest to the last one, so that a lit wash turns back only at the end of its range.

At a point, a new target gets the stored values. Only a point straight below the moving head (tilt 0) can get
another pan, which is the same light. While following, the pan can be a full turn away, also the same light.

The old spline for pan, tilt and zoom is still used when the points do not fit the model:

- the matrix is not clear, for example because all points but one are on one line,
- different positions have nearly the same direction,
- a point is more than 10° beside the model,
- the pan values are too far apart to choose pan and tilt as described.

The operator does not notice which of the two is used.

## Limits

- A moving head far away, such as 15 m in front of the stage, sees all points in nearly the same direction. With
  only 4 points, aimed with 1° error, it can miss by up to 2 m, more than with the spline. With 6 points, the
  largest error is about 0.9 m, the same as with the spline.
- A person who walks straight below a moving head makes the pan turn quickly, unless the points have both signs
  of the tilt.

## Simulated stage

Its configuration for Halo gets 9 (3 x 3) points instead of 21.
