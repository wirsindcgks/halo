# Architecture

How Halo works inside, for developers. [CONTRIBUTING.md](../CONTRIBUTING.md) explains how to set up the project
and run the checks; the project rules, such as the units, are in [CLAUDE.md](../CLAUDE.md#project-rules).

## From the picture to the light

```mermaid
flowchart LR
    camera([Camera]) --> input[VideoInput]
    input --> reader[FrameReader]
    reader -->|newest frame| detector[PersonDetector]
    detector -->|boxes| tracker[Tracker]
    tracker -->|persons| engine[Engine]
    reader -->|newest frame| ui[User interface]
    ui -->|clicks| engine
    engine -->|pan, tilt, zoom, dimmer| output[LightOutput]
    output -->|OSC| lights([Lighting software])
```

1. A `VideoInput` reads the camera. `FrameReader` keeps only the newest frame and opens a lost camera again.
2. `DetectionWorker` gives the newest frame to the `PersonDetector`, which returns a box for each person.
   Frames that arrive meanwhile are skipped, so a slow detection never falls behind. Where `Tracker` expects
   a known person but the detector found none, it looks closer: it searches the enlarged part of the picture.
3. `Tracker` gives each person a number that stays the same across frames.
4. `Engine` knows the target of every moving head: a position or a person. For a person, `MotionFilter`
   predicts where they are now. This bridges the time between two detections. It hardly moves while the
   person stands, follows quickly when they start or stop, and aims ahead of them by the lead time. After a
   stop, it moves back slowly, and hardly while the beam still lights the person well. When the person is
   missing, a new one can take their place: `Engine` compares where both are, once for all moving heads.
   After the loss time, the wash becomes one at a position.
5. `Interpolator` turns the position in the picture into pan, tilt and zoom, with the calibration points of
   the moving head. Outside the allowed area, a click is refused. A wash that follows a person waits at
   the edge, and fades out when the person was detected outside for a moment.
6. `HeadControl` adds the dimmer and the sequence: move in the dark, wait, fade in, fade out, release.
   `Travel` calculates how long to wait. If the lighting software controls the dimmer
   (`MovingHead.external_dimmer`), it sends only the aim, at once, with `None` as the dimmer.
7. A `LightOutput` sends the values. `OscOutput` converts them as the OSC profile of the target program says.

Steps 1 to 3 only bring in the persons. Without them, the light at a position still works.

During the calibration, the user interface sends the values to the `LightOutput` itself, without the
`Engine`. This is only possible while all moving heads are released. So starting the calibration releases
them all, and `MainWindow.refresh` opens it as soon as they have faded out.

## Threads

| Thread | Runs | What it does |
|---|---|---|
| Main thread | Qt, `MainWindow` | Shows the newest frame and the state every 15 ms, and passes clicks on |
| `video` | `FrameReader` | Waits for the camera; a new one for each source |
| `detection` | `DetectionWorker` | Loads the libraries at once and the model with the first picture, finds the persons, runs the `Tracker` and tells the `Engine` |
| `control` | `ControlLoop` | Calls `Engine.update` 40 times per second, which sends the values |

- The light moves evenly because the `control` thread waits neither for the detection nor for the user
  interface.
- The threads meet in `Engine`. Its methods can be called from any thread, are protected by one lock and
  return at once. So nothing that takes long may run in them, also not in `LightOutput.send`.
- Only the main thread may touch Qt objects. It asks the other parts for their state regularly, instead of
  being called by them. `MainWindow._take_persons` runs in the `detection` thread and therefore uses no Qt.
- When the window closes, Halo first releases all moving heads and waits until they have faded out.

## Packages

All of them are in `src/halo/`:

- `core/`: interfaces and control logic (calibration, allowed area, smoothing, fades). No Qt, camera,
  detection or network code, and NumPy as the only third-party package; `tests/test_architecture.py`
  checks this.
- `inputs/`: video input modules
- `detection/`: person detection. Only this package may depend on Ultralytics (AGPL-3.0), so that the
  model can be replaced later.
- `tracking/`: identity of persons across frames
- `outputs/`: light output modules and OSC profiles
- `config/`: YAML configuration
- `ui/`: PySide6 user interface; all texts in `ui/translations/en.json` and `de.json`
- `tools/`: helper programs; `tools/stage/` is the simulated stage. `geometry.py` and `simulation.py` there
  work without a window and are the base for automatic end-to-end tests.

`MainWindow` in `ui/main_window.py` creates all parts and connects them.

## Other inputs, detections and outputs

The interfaces are in `core/interfaces.py`, and their docstrings say what a module must do.
`tests/fakes.py` has a minimal module for each one.

- **Input:** implement `VideoInput`. `read` may block until the next frame arrives. Add a `SourceKind` in
  `core/settings.py`, its fields in `ui/source_form.py`, and create the module in `MainWindow._apply_config`.
- **Detection:** implement `PersonDetector`. The constructor loads the model and may take long. `MainWindow`
  gets it as `make_detector`, which receives the settings of the detection and the folder for the models.
  `look_closer` is optional; without it, persons are lost more often in difficult light.
- **Output:** for a program that understands OSC, an [OSC profile](osc-profiles.md) is enough. For another
  protocol, implement `LightOutput`. `MainWindow` gets it as `make_output`. It must not send anything before
  `send` or `release` is called.
