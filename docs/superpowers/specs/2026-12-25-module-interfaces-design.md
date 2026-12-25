# Module interfaces (#11)

**Goal:** camera input, person detection and light output can be exchanged without changing the core.

**Design:** `src/halo/core/interfaces.py` holds three abstract classes and the data they pass.

- `VideoInput`: `read() -> Frame | None` waits for the next frame, `None` = the video has ended,
  `VideoInputError` = source missing or lost; `close()`.
- `PersonDetector`: `detect(frame) -> list[Detection]`, boxes in pixels of the frame, confidence 0 to 1.
- `LightOutput`: `send(device, values)` with pan, tilt, zoom in degrees and dimmer 0 to 1; `close()`.
- `Frame`: NumPy BGR image and a timestamp in seconds of the monotonic clock.

**Approaches:** abstract classes (picked: a module that misses a method fails at once, with a clear
error) or `typing.Protocol` (no inheritance, but only the type checker notices a missing method).
Blocking `read()` (picked: simple, runs in a worker thread) or callbacks (threading leaks into each module).

**Non-goals:** real modules (#13, #14, #24), threading, a registry of modules.

**Steps, each test-first:** 1. interfaces and fakes in `tests/fakes.py`; 2. the architecture test
accepts only NumPy as a third-party package in the core.
