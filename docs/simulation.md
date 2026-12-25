# Try Halo with a simulated stage

The simulated stage takes the place of the camera, Lightkey and the moving heads. Halo works with it as
with the real ones.

1. Quit Lightkey and the OSC monitor: the stage uses the same port.
2. Start the stage: `uv run python -m halo.tools.stage`
3. Make a copy of [stage-simulation.yaml](../examples/stage-simulation.yaml), because Halo writes changes
   into the opened file. Start Halo, choose "Open configuration" in the menu at the top left and open the copy.
4. The picture of the simulated camera appears. Take control of W1 and choose a position or a person, as described
   in [Set up and use Halo](usage.md#4-operate). The light shows in the window of the stage and in Halo.

## The stage

- 12 x 5 m, 0.8 m high. The truss hangs 1.5 m in front of it, 7.5 m above the floor of the hall.
- Two Varytec Hero Wash 300 TW, W1 on the left and W2 on the right, 3 m from the middle. Pan 540°, tilt
  220° and zoom 6° to 50° are from the data sheet. The speed is an estimate.
- The camera hangs in the middle, 2.5 m in front of the stage at 7.5 m.

Drag in the picture to turn the view. "Through the camera" shows what Halo gets. Up to three persons stand,
walk on paths that cross, or follow the arrow keys while the window of the stage is active. With less work
light, the detection has a harder task.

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
