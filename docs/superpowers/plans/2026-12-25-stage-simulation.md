# Simulated stage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** A 3D stage that replaces camera, Lightkey and moving heads for Halo.

**Architecture:** `halo.tools.stage` has a pure NumPy part (geometry, simulation, configuration), an RTSP
server, an OpenGL renderer and a window that connects them.

**Tech Stack:** NumPy, OpenCV (JPEG), PySide6 OpenGL, python-osc. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-25-stage-simulation-design.md`

## Global Constraints

- Units and dimensions as in the spec; texts only in `ui/translations`; pyright strict; no change of Halo.

## Review Focus

- A client that disconnects or sends garbage must not stop the RTSP server (task 3).
- OSC messages with wrong values or unknown addresses are ignored (task 2).
- OSC or RTSP port in use: a clear message (task 5).
- Values outside the range of the device are limited (task 2).
- A computer without OpenGL 4.1: a clear message; tests are skipped (tasks 4, 5).

### Task 1: Geometry (`geometry.py`, `tests/test_stage_geometry.py`)
- [ ] `beam_direction(pan, tilt)`, `aim(position, target) -> (pan, tilt)`, `Camera(distance, height)` with
  `project(points)`, `view`, `projection(aspect)`. Tests: round trip of aim, tilt 0 is down, all persons
  on the stage are in the picture, the right of the stage is right in the picture, matrices match `project`.

### Task 2: Simulation (`simulation.py`, `tests/test_stage_simulation.py`)
- [ ] `Head.receive(field, value)`, `Head.step(dt)`, `Person.step(dt)`, `Simulation.handle(address, values)`,
  `Simulation.step(dt)`, `beam_distance(head, point)`. Tests: speed limit, `OscOutput` moves the head,
  wrong messages, persons stay on the stage, paths cross.

### Task 3: RTSP server (`rtsp.py`, `tests/test_stage_rtsp.py`)
- [ ] `RtspServer(port)`, `publish(image)`, `has_viewers`, `close()`. Tests: Halo's `OpenCvInput` reads the
  picture in 1920 x 1080, reconnecting, garbage, used port.

### Task 4: Configuration and picture (`configuration.py`, `figures.py`, `renderer.py`, tests)
- [ ] `halo_configuration(camera, port)`, example file. Tests: the interpolated aim passes within 0.25 m
  of targets between the points; the example equals the calculated values; the lit place is bright.

### Task 5: Window (`window.py`, `__main__.py`, texts, `docs/simulation.md`, `SECURITY.md`, `CLAUDE.md`)
- [ ] Tests: arguments, keys control the chosen person, OSC reaches the simulation, all texts exist.
