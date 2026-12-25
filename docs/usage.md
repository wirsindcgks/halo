# Set up and use Halo

## 1. Choose the camera

Camera > Choose camera. The camera must not move or zoom afterwards; if it does, calibrate again. The
address of a network camera looks like `rtsp://192.168.0.10:554/stream`; it is in the manual of the
camera. A user name and password go in front of the host: `rtsp://user:password@192.168.0.10:554/stream`.
Halo stores them in the configuration file as plain text.

## 2. Create the moving heads

Setup > Moving heads. For Lightkey, see [Set up Lightkey](lightkey.md).

## 3. Calibrate each moving head

Setup > Calibrate. Halo learns here which pan, tilt and zoom belong to a position in the picture.

1. Tick "Switch the wash on and move it live". From now on, the moving head is lit and moves.
2. Let a person stand on the stage and click them in the picture, at chest height. This sets a point.
3. Aim the wash at the upper body with the sliders or the arrow keys, and set the zoom so that it lights
   exactly one person. Take over the values for the point.
4. Repeat this for at least 4 points, better 6 to 9, the outer ones close to the edges of the stage.
5. Switch to the allowed area and click its corners. The wash never leaves this area. Without an area,
   the whole picture is allowed.

## 4. Operate

Each moving head has a card at the top:

- **Engage** (or its number key): Halo takes control of the moving head. It stays dark at first.
- **Position**, then click in the picture, at chest height of the person: the wash moves there in the
  dark, waits until it has arrived, fades in and stays.
- **Person**, then click a person with a box: the wash follows them.
- **✕**: the wash fades out. It stays engaged.
- **Engaged** again: the wash fades out and goes back to the lighting software.
- **The gear**: waiting time, maximum brightness, fade times, and whether the wash moves in the dark or
  lit. Changes apply at once, and until Halo is closed unless you store them.

When a person was not detected for longer than the loss time (1 s), or leaves the allowed area, the wash
fades out. Choose the person again to go on. When two people cross, the wash can end up on the wrong one:
click the right person to correct it.

A red bar in the picture says when the camera delivers no new pictures. Washes at a position stay where
they are; washes that follow a person fade out. Halo connects to the camera again by itself.

## 5. Adjust the detection

Setup > Advanced settings has the smoothing, the loss time, and the model, resolution and hardware of the
detection. 20 detections per second or more are good. Below 12, a warning appears at the top right: choose
a smaller model or a lower resolution then. A larger model mixes up fewer people, if the computer is fast
enough for it.

## Files

Halo saves every change at once in `halo.yaml`:

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\halo` |
| macOS | `~/Library/Preferences/halo` |
| Linux | `~/.config/halo` |

File > Save configuration as uses another file from then on, for example one for each stage. The folder
also has the models of the detection in `models`, and your own [OSC profiles](osc-profiles.md) in
`profiles`. The [example configuration](../examples/halo.yaml) explains the entries.
