# Set up and use Halo

## 1. Choose the camera

On the first start, Halo leads you through steps 1 to 3. Later, all of them are in the toolbar.

Click **Camera**. The camera must not move or zoom afterwards; if it does, calibrate again. The
address of a network camera looks like `rtsp://192.168.0.10:554/stream`; it is in the manual of the
camera. A user name and password go in front of the host: `rtsp://user:password@192.168.0.10:554/stream`.
Halo stores them in the configuration file as plain text.

## 2. Create the moving heads

Click **Moving heads**. For Lightkey, see [Set up Lightkey](lightkey.md).

## 3. Calibrate each moving head

Click **Calibrate** and choose the moving head. Halo learns here which pan, tilt and zoom belong to a
position in the picture.

1. In **Points**, click "Switch the wash on". From now on, the moving head is lit and moves.
2. Let a person stand on the stage and click them in the picture, at chest height. This sets a point.
3. Aim the wash at the upper body with the sliders or the arrow keys, and set the zoom so that it lights
   exactly one person. Click "Take over for this point".
4. Repeat this for 6 points; 4 are the minimum. Spread them freely over the stage, the outer ones close to
   its edges and never all but one on a line.
5. In **Area**, click the corners of the allowed area in order, and the first one again to close it. Any
   shape is possible. The wash never leaves this area. Without an area, the whole picture is allowed.

Halo calculates the perspective of the stage from the points, and at each point the wash does exactly what
you have set. So aim carefully rather than often: more points only help when the wash misses somewhere. Set
another point right there then. Aim at all points at the same height above the stage, and do not turn the
moving head over between them: keep its pan values within half a turn if you can.

To change the area later, drag its corners, click an edge to add a corner, or draw it anew. The old area
stays valid until the new one is closed.

## 4. Operate

Each moving head has a card on the picture, which says what it does. Click its name to open it, and once
more to make it small again. The number keys engage and release the moving heads.

- **Engage:** Halo takes control of the moving head. It stays dark at first.
- **Position**, then click in the picture, at chest height of the person: the wash moves there in the
  dark, waits until it has arrived, fades in and stays.
- **Person**, then click a person with a box: the wash follows them.
- **Light off:** the wash fades out, but keeps its target and goes on following in the dark. **Light on**
  lights it again. On a small card, the bulb does the same.
- **Back to Lightkey:** the wash fades out, following ends, and the lighting software controls the moving
  head again.
- **The sliders:** waiting time, maximum brightness, fade times, and whether the wash moves in the dark or
  lit. Changes apply at once, and until Halo is closed unless you store them.

A cone of light in the colour of the card shows where each wash is aimed at. It is grey while the light is
off.

Switch **Arrange** on to drag the cards, for example to where the moving heads hang. Halo stores their
places. People behind a card cannot be clicked, so keep the cards away from the stage. Switch it off
afterwards: until then, clicks in the picture do nothing.

When a person was not detected for longer than the loss time (1 s), or leaves the allowed area, the wash
fades out. Choose the person again to go on. When two people cross, the wash can end up on the wrong one:
click the right person to correct it.

A red bar in the picture says when the camera delivers no new pictures. Washes at a position stay where
they are; washes that follow a person fade out. Halo connects to the camera again by itself.

## 5. Adjust the detection

**Advanced settings** in the menu at the top left has the smoothing, the loss time, and the model, resolution and hardware of the
detection. 20 detections per second or more are good. Below 12, a warning appears at the bottom right: choose
a smaller model or a lower resolution then. A larger model mixes up fewer people, if the computer is fast
enough for it.

## Files

Halo saves every change at once in `halo.yaml`:

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\halo` |
| macOS | `~/Library/Preferences/halo` |
| Linux | `~/.config/halo` |

**Save configuration as** in the menu at the top left uses another file from then on, for example one for each stage. The folder
also has the models of the detection in `models`, and your own [OSC profiles](osc-profiles.md) in
`profiles`. The [example configuration](../examples/halo.yaml) explains the entries.
