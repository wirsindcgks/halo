# Halo Light

Camera-based follow spot for moving heads: turns positions in the picture of a fixed stage camera into
pan, tilt, zoom and dimmer values and sends them via OSC to Lightkey or other lighting software.

## Project settings

- Issue tracker: GitHub issues (https://github.com/wirsindcgks/halo/issues)
- Merge mode: pull request
- Pushing: only when the owner says so; an approved merge includes the push, also of the
  archived branch, without asking again
- CI: GitHub Actions; the check names (`ubuntu-latest`, `windows-latest`, `macos-latest`) are required by the
  rulesets on GitHub, so change them in both places. For now, `macos-latest` also runs for
  `develop`, but only `main` requires it (#136)
- Rulesets: `main` and `develop` accept only pull requests, also for releases and hotfixes; never merge
  locally and push. After the owner's approval, `gh pr merge --merge --admin` skips the missing review
- Debug branch: `debug/recording` records a session (#121). Never merge it into `develop` or `main`, never
  archive or delete it, and add no new functions. After every merge into `develop`, merge `develop` into it, as
  described in CONTRIBUTING.md, and push it
- Review gates: none
- Security policy: SECURITY.md
- Protection: branches, tags
- Languages: Python

## Development

These files are for all developers and are not repeated here:

- Setup, commands and checks: @CONTRIBUTING.md
- Data flow, threads, packages and interfaces: @docs/architecture.md

In a new worktree, run `uv sync` first.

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
- The program sends nothing to the lighting software until the operator activates a moving head or
  opens its calibration, which switches its wash on.
- Never send a dimmer value for a moving head with `external_dimmer`: the lighting software controls it.
