# Try Halo with a simulated stage

The simulated stage takes the place of the camera, Lightkey and the moving heads. Halo works with it as
with the real ones.

## Start

[Install Halo](installation.md) first. The stage and Halo are two programs that run at the same time, so you
need two terminals, both in the folder of Halo. On Windows, write `py -3.12 -m uv` instead of `uv` if uv does
not run directly.

1. Quit Lightkey and the OSC monitor: the stage uses the same port.
2. Copy the [configuration for the stage](../examples/stage-simulation.yaml) into your user folder, because
   Halo writes changes into the opened file. In PowerShell, and in the terminal of macOS and Linux:

   ```
   cp examples/stage-simulation.yaml ~/my-stage.yaml
   ```

3. Start the stage in the first terminal, and leave it open:

   ```
   uv run python -m halo.tools.stage
   ```

4. Start Halo in the second terminal:

   ```
   uv run python -m halo
   ```

5. In Halo, click **Camera**, then "Open configuration" at the bottom of the page, and open
   `my-stage.yaml` in your user folder. Halo opens it again by itself at the next start.
6. The picture of the simulated camera appears. Click the card of W1 and then a position or a person, as described
   in [Set up and use Halo](usage.md#4-operate). The light shows in the window of the stage and in Halo.

Positions work at once. The person detection needs some time after each start, usually less than half a minute
on a laptop, but more than a minute when the computer is busy, and downloads its model the first time. Until
then, Halo says that it is starting.

If there is no picture, check that the window of the stage is still open. It says "Halo is watching" when
Halo is connected.

## The stage

- 12 x 5 m, 0.8 m high. The truss hangs 1.5 m in front of it, 7.5 m above the floor of the hall.
- Two Varytec Hero Wash 300 TW, W1 on the left and W2 on the right, 3 m from the middle. Pan 540°, tilt
  220° and zoom 6° to 50° are from the data sheet. The speed is an estimate.
- The camera hangs in the middle, 2.5 m in front of the stage at 7.5 m.

Drag in the picture to turn the view. "Through the camera" shows what Halo gets. Up to three persons stand,
walk on paths that cross, or follow the arrow keys while the window of the stage is active. With less work
light, the detection has a harder task.

The stage takes the place of the lighting software but has no dimmer controls of its own. So a moving head whose
dimmer the [lighting software controls](usage.md#only-aim) moves but stays dark.

The light has no shadows, and the brightness is only roughly right.

## Another position of the camera

For example 7 m in front of the stage and 6 m high:

```
uv run python -m halo.tools.stage --camera-distance 7 --camera-height 6
```

Halo needs other calibration points then. "Save configuration for Halo" writes a file that fits. You can
also calibrate by hand, as on a real stage.

`--osc-port` and `--rtsp-port` change the ports; `--help` shows all options.

## Detection from above

From the truss, persons at the front edge are seen at 65° from above. In tests with real videos and with
this simulation, the default resolution of 640 lost many persons, above all in the dark. The configuration
of the simulation therefore uses 1280, which needs about three to four times the computing time.

Without a graphics card, this can be too slow: Halo warns below 12 detections per second. Measured on a
laptop without one:

| Resolution | CPU | OpenVINO |
|---|---|---|
| 1280 | 4 | 10 |
| 640 | 10 | 33 |

So [install OpenVINO](installation.md#faster-person-detection) first. If that is not enough, choose a lower
resolution under **Camera**, which loses more persons.
