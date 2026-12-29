# Halo Light

Camera-based follow spot for moving heads: turns positions in the picture of a fixed stage camera into
pan, tilt, zoom and dimmer values and sends them via OSC to Lightkey or other lighting software.

## Project settings

- Issue tracker: GitHub issues (https://github.com/wirsindcgks/halo/issues)
- Merge mode: pull request
- Pushing: only when the owner says so; an approved merge includes the push, also of the
  archived branch, without asking again
- CI: GitHub Actions
- Review gates: none
- Security policy: SECURITY.md
- Languages: Python

## Commands

Run them in the worktree, after `uv sync` (`python -m uv` if `uv` is not on the PATH):

- Start: `uv run python -m halo`
- Start with a double click, for operators: `Halo.command` (macOS) and `Halo.bat` (Windows)
- OSC monitor (test output without Lightkey): `uv run python -m halo.tools.osc_monitor --port 21600`
- Simulated stage (takes the place of camera, Lightkey and moving heads):
  `uv run python -m halo.tools.stage`
- Unit tests: `uv run python -m pytest`; the test of OpenVINO needs `uv sync --extra openvino`,
  the one of DirectML `--extra amd` and an AMD graphics card on Windows 11.
  The tests that draw the simulated stage are skipped without a screen; `QT_QPA_PLATFORM=windows` runs
  them on Windows.
- Type check: `uv run python -m pyright`
- Linter: `uv run ruff check` and `uv run ruff format --check`

Windows with Smart App Control blocks unsigned programs, such as the Python builds uv downloads and the
start programs in `.venv/Scripts`. Install Python 3.12 from python.org and use the `python -m` forms.

## Package layout (`src/halo/`)

- `core/`: interfaces and control logic (calibration, allowed area, smoothing, fades). No Qt, camera,
  detection or network code, and NumPy as the only third-party package; `tests/test_architecture.py`
  checks this. `interfaces.py` has the interfaces of the input, detection and output modules.
- `inputs/`: video input modules
- `detection/`: person detection. Only this package may depend on Ultralytics (AGPL-3.0), so that the
  model can be replaced later.
- `tracking/`: identity of persons across frames
- `outputs/`: light output modules and OSC profiles
- `config/`: YAML configuration
- `ui/`: PySide6 user interface; all texts in `ui/translations/en.json` and `de.json`
- `tools/`: helper programs; `tools/stage/` is the simulated stage. `geometry.py` and `simulation.py` there
  work without a window and are the base for automatic end-to-end tests.

## Project rules

- Units: lengths in meters, times in seconds, pan and tilt in degrees with 0 in the middle of
  the range, zoom as the beam angle in degrees, dimmer from 0 to 1. Lightkey uses the same units.
- Positions in the picture, also those of the calibration points, are relative: 0, 0 is the top left
  corner and 1, 1 the bottom right one.
- A calibration point stores pan, tilt and zoom; all three are interpolated between the points.
- Add a dependency only in the issue that needs it.
- Tests with Qt that wait for another thread: in this PySide version `QTest.qWait` keeps the Python lock,
  so other threads hardly run. Use `QEventLoop` or short `time.sleep` calls.
- What the user sees is described in `docs/`; `tests/test_example.py` checks the example files there.
- The program sends nothing to the lighting software until the operator activates a moving head.
