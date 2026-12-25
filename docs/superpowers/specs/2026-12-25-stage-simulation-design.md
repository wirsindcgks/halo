# Simulated 3D stage (#62)

## Why

Halo has not been tried with a camera, Lightkey or moving heads. A simulated stage closes the loop on one
computer: the operator uses Halo by hand and watches the light. Later, automatic tests use the same
simulation.

## Goals

- `python -m halo.tools.stage` opens a window with a 3D view that can be turned.
- Halo is not changed and not aware of the simulation: it opens an RTSP camera and sends OSC to Lightkey's
  port.
- The simulation (movement, geometry) works without a window and with a given time step.

Not goals: automatic end-to-end tests, shadows, colours of the light, lens distortion, a physical model of
the brightness.

## Stage

Origin: middle of the front edge, on the floor of the hall. x to the right as seen from the hall, y to the
back of the stage, z up. Meters.

| What | Value |
|---|---|
| Stage | 12 x 5 m, 0.8 m high |
| Truss, moving heads | y = -1.5, z = 7.5 (above the hall floor) |
| Moving heads | `W1` at x = -3, `W2` at x = 3 |
| Camera | x = 0, y = -2.5, z = 7.5, both changeable; 1920 x 1080, 25 pictures per second |

The camera aims itself and chooses its angle of view so that persons everywhere on the stage are in the
picture.

## Moving heads

Varytec Hero Wash 300 TW: pan 540°, tilt 220°, zoom 6° to 50°, 7000 lux at 5 m with 6°
([Thomann](https://www.thomann.de/be/varytec_hero_wash_300_tw.htm)). They hang; tilt 0 points straight
down, and a positive tilt at pan 0 points to the back of the stage. A positive pan turns to the right.
Speeds are estimates: pan 180°/s, tilt 150°/s, zoom 45°/s. The dimmer follows at once. `clear` switches
the light off, because there is no cue that could take over.

## Persons

One to three. Each stands, walks on a fixed path (the paths cross) or is controlled with the arrow keys.
The figures are from the [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) library
(MIT): the detection is trained with real people, so simple shapes are not enough.

## Approaches

- **A, chosen by the owner: Python program in the repo.** One simulation for the window and for tests.
- B: page in the browser. Cannot receive OSC or be an RTSP camera, so it needs a second program.
- C: game engine. Best light, but another installation and another language.

Drawn with the OpenGL functions of Qt, which Halo has already. No new dependency.

## Camera for Halo

A small RTSP server on 127.0.0.1 with JPEG over RTP (RFC 2435) in the RTSP connection, the way Halo asks
for it. The picture has noise like a real camera; Halo reports a picture that never changes as frozen.

## Configuration

`examples/stage-simulation.yaml`: both moving heads with 21 (7 x 3) calculated calibration points for a target
1.1 m above the stage, the stage as the allowed area, and model nano with resolution 1280, which found
clearly more persons from above than 640. A test compares the file with the calculated values.
`--write-config` writes one for another camera position.
