# Set up and use Halo

## 1. Choose the camera

On the first start, Halo leads you through steps 1 to 3. Later, all of them are in the toolbar.

Click **Camera**. The camera must not move or zoom afterwards; if it does, calibrate again. The
address of a network camera looks like `rtsp://192.168.0.10:554/stream`; it is in the manual of the
camera. A user name and password go in front of the host: `rtsp://user:password@192.168.0.10:554/stream`.
Halo stores them in the configuration file as plain text.

## 2. Create the moving heads

Click **Moving heads** and then **Add**. A click on a moving head in the list opens it. Nothing changes before
you click **Save**. For Lightkey, see [Set up Lightkey](lightkey.md).

## 3. Calibrate each moving head

Click **Calibrate** and choose the moving head. Halo learns here which pan, tilt and zoom belong to a
position in the picture. The calibration takes the place of the picture until you click "Done". "Release all"
also switches its wash off.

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
another point right there then. Aim at all points at the same height above the stage. For a moving head far
away from the stage, 4 points are not enough.

To change the area later, drag its corners, click an edge to add a corner, or draw it anew. The old area
stays valid until the new one is closed.

## 4. Operate

Each moving head has a card on the picture, which says what it does. Two clicks light someone: "Take
control" on the card, then the person or the position in the picture.

The bar below the picture belongs to the selected moving head. Taking control selects it; to select another
one, click its name. The number keys take and release control. The last line of the bar says what to do next.

> **Always click people on the chest, not on the feet or the floor.** Halo is calibrated for the upper
> body: a click on the chest makes the wash light the person at exactly this place. A click on the floor
> counts as the chest of someone who stands closer to the camera, so the light misses the person. This
> applies to positions and to calibration points. When a wash follows a person, Halo finds the right
> height itself, and a click anywhere on the person is enough.

- **Take control:** Halo takes control of the moving head. It stays dark until you choose a target.
- **Automatic** is chosen at first. Click a person with a box: the wash follows them. Click beside the
  persons, at chest height: the wash moves there in the dark, waits until it has arrived, fades in and
  stays. If you miss a person, just click them again.
- **Position** always lights the position you click, also on a person, and does not follow. It stays chosen
  until you release the moving head.
- **The bulb** on the card switches the light off: the wash fades out, but keeps its target and goes on
  following in the dark. Another click lights it again. The bulb is yellow while the light is on.
- **Maximum brightness** applies at once, and until Halo is closed unless you store it in the settings.
- **The gear** opens and closes the settings beside the picture: waiting time or reserve
  ([see below](#waiting-time)), fade times, and whether the wash moves in the dark or lit. They belong to the
  selected moving head. Changes apply at once, and until Halo is closed unless you store them, together with
  the maximum brightness.
- **Release:** the wash fades out, following ends, and the lighting software controls the moving head again.
  **Release all** at the top right does this for all moving heads.

Every person who is detected has a white box. It has the colour of the moving head and its name while it
follows the person; a lit position has a square. A cone of light leads from the card of the selected moving
head to its target. All of this is grey while the light is off.

While Halo controls the selected moving head, its name is shown at the mouse pointer in its colour.
Without a name, a click aims no moving head. In "Automatic", the person whom a click would choose is highlighted. A click on the name of another moving head in the picture
selects it. When a click cannot be used, a note beside it says why, for example outside the allowed area.

To place the cards, for example where the moving heads hang, choose **Arrange** in the menu at the top left,
drag them, and click **Done** below the picture. Near a line of the grid, a card snaps to it, also at the
height of another card and opposite it: a blue line then shows that the two are symmetric. Halo stores the
places. People behind a card cannot be
clicked, so keep the cards away from the stage. While you arrange, clicks in the picture choose no target.

The window can also be small, for example beside the lighting software. Then the buttons at the top show only
their icons, and the settings of a moving head open below the picture. In a very narrow window, the cards are
a list below the picture; to arrange them, make the window wider. "Release all" is always visible.

At the top right, Halo says whether the detection is good or too slow. Point at it to see the detections
per second and the hardware. A small window shows only the coloured dot, and the rate when it is too slow.

When a person was not detected for longer than the loss time (1 s), or leaves the allowed area, the wash
fades out. Choose the person again to go on. When two people cross, the wash can end up on the wrong one:
click the right person to correct it.

A red bar in the picture says when the camera delivers no new pictures. Washes at a position stay where
they are; washes that follow a person fade out. Halo connects to the camera again by itself.

### Waiting time

At a new position, a wash stays dark until it has arrived. Moving heads do not report their position, so
Halo waits for a fixed time, 2 s by default. It is better to let Halo calculate the time: after short moves
the light comes on sooner, and after long ones not too early.

1. Find out how long the moving head needs for its full pan range and for its full tilt range. Some manuals
   say so. Otherwise move it from one end to the other in the lighting software, without a fade, and
   measure the time with a stopwatch. Measure three times and use the longest time.
2. Enter both times under **Moving heads**. Without them, the fixed waiting time applies.
3. Try short and long moves. If the light comes on too early, raise the **reserve** in the settings of the
   moving head. It covers accelerating, braking and zooming, 0.5 s by default.

After Halo has taken control, it does not know the position yet. The first move takes as long as the way
from the farther end of the range.

## 5. Adjust the detection

**Camera** also has the settings of the detection: the model, the resolution, the hardware, the smoothing,
the loss time and the warning. **Settings** in the menu at the top left opens the same page.
The settings take the place of the picture; the arrow at the top left leads back. "Release all" stays visible.
20 detections per second or more are good. Below 12, a warning appears at the top right: choose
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
