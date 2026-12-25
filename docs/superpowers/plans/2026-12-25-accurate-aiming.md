# More accurate aiming Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Hit persons between 4 to 9 calibration points.

**Architecture:** `Interpolator` in `core/calibration.py` keeps its interface. It fits a projective model,
corrects it with a spline, and falls back to the spline alone.

**Tech Stack:** Python, NumPy

**Spec:** docs/superpowers/specs/2026-12-25-accurate-aiming-design.md

## Global Constraints

- `core/` uses NumPy only; `CalibrationError` and its keys stay the same.
- Exact at the points; no change of the configuration file.

## Review Focus

- Pan values beyond 180°: no jump by a full turn.
- Points aimed with negative tilt, or with both signs: pan and tilt stay on the side the operator uses.
- All points but one on one line: old method instead of a wild matrix.
- Values that are no angles of a real stage (made up, equal): old method.
- One point aimed badly: still exact there, usable elsewhere.

### Task 1: Projective model in `Interpolator`

**Files:** `src/halo/core/calibration.py`, `tests/test_calibration.py`, `tests/test_stage_simulation.py`

- [ ] Failing tests: largest error on the stage for 4, 6, 9 points, exact (< 0.01 m) and aimed with 1° error
  (< 0.8 m); one test for each line of the review focus.
- [ ] `_Spline(places, values)` from the old code; `_Perspective(points)` with direction, zoom and the choice
  of pan and tilt; `Interpolator` chooses. All tests pass.
- [ ] Commit `feat: aim with the perspective of the stage between the calibration points (#66)`

### Task 2: 9 points for the simulated stage, documentation

**Files:** `src/halo/tools/stage/configuration.py`, `examples/stage-simulation.yaml`, `docs/usage.md`,
`en.json`, `de.json` (`calibration.tip_points`), spec of #62

- [ ] 3 x 3 points, tighten the test of the configuration to 0.05 m, write the example again.
- [ ] Recommend 6 points, 4 at least; explain when more help.
- [ ] Commit `docs: recommend 6 calibration points (#66)`
