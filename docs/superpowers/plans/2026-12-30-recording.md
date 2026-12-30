# Recording Implementation Plan

**Goal:** record camera, detections, operations and light values on `debug/recording`.
**Architecture:** see the spec. **Spec:** `docs/superpowers/specs/2026-12-30-recording-design.md`

## Review Focus

- slow disk: `add_picture` returns at once, left-out pictures are in the log
- process killed: video and log are readable
- password with `/` or `@`, or in the path of the address: not in any file
- a slowly opening old camera after a change of the source: new pictures are recorded
- narrow window: "Release all" stays visible while the time is shown

## Tasks (each test-first, native execution)

- [ ] 1. `recording/information.py`, `recording/settings.py`: address without credentials, `RecordingSettings`
- [ ] 2. `recording/session.py`: `Session.add`, `add_picture`, `stop`, `join`, `problem`
- [ ] 3. `recording/recorder.py`: `Recorder`, `RecordedInput`, `RecordedOutput`
- [ ] 4. `recording/engine.py`: `RecordedEngine`
- [ ] 5. `recording/button.py`, `recording/form.py`, connections in `MainWindow`, texts in English and German
- [ ] 6. README of the format, measurements with a real picture size, all checks
