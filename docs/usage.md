# Set up and use Halo

## 1. Choose the camera

On the first start, Halo leads you through steps 1 to 3. Later, all of them are in the toolbar at the top:
**Live** shows the picture, where you operate the moving heads, and **Camera**, **Moving heads** and
**Calibrate** take its place. The button of the current page is highlighted. Halo saves
your changes by itself: choices and switches at once, numbers when they rest for a moment, and texts when you
press Enter or leave the field. The Esc key leads one page back.

Click **Camera**. The camera must not move or zoom afterwards; if it does, calibrate again. The
address of a network camera looks like `rtsp://192.168.0.10:554/stream`; it is in the manual of the
camera. A user name and password go in front of the host: `rtsp://user:password@192.168.0.10:554/stream`.
Halo stores them in the configuration file as plain text. Until you have entered an address or a file, Halo
keeps the camera it had before.

## 2. Create the moving heads

Click **Moving heads** and then **Add**. Halo creates the moving head as soon as you have entered its name.
A click on a moving head in the list opens it. Values that cannot be used, such as a name that is already
taken, are not saved; the reason is at the top of the page. For Lightkey, see [Set up Lightkey](lightkey.md).

![The settings of the moving head W1](images/moving-head.png)

**Invert pan** and **Invert tilt** turn the direction of the movement around: Halo then sends -30° instead of
30°. Leave both off at first. Switch one on when the moving head turns the other way than in your lighting
software for the same angle, or when you want the arrow keys to move the wash the other way while you
calibrate. The wash hits its target either way, if you calibrate with the setting you keep. After a change,
the old calibration points are wrong: calibrate the moving head again.

**Dimmer** says who controls the brightness: Halo, or the lighting software, see
[Only aim](#only-aim).

## 3. Calibrate each moving head

Click **Calibrate** and choose the moving head on this page. Halo learns here which pan, tilt and zoom belong
to a position in the picture. The calibration takes the place of the picture until you click **Live** or
another page in the toolbar. **Calibrate** and the Esc key end it, too, and show the moving heads again, to go
on with the next one.

If Halo controls moving heads, choosing one here releases all of them, as "Release all" does. The calibration
starts by itself as soon as all washes have faded out; until then, no moving head can be taken over. After
the calibration, all of them stay released, so that no light comes on unexpectedly.

**The wash goes on at once** and moves to the middle of its pan and tilt range, so that you see where it
points. It stays on during the whole calibration. Leaving the page, the Esc key and "Release all" end the
calibration and switch the wash off. If the lighting software controls the dimmer, switch the light on there
instead.

![Calibration: the wash lights the person at point 2](images/calibrate-points.png)

1. Let a person stand on the stage and click them in the picture, at chest height. This sets a point.
2. Aim the wash at the upper body with the sliders or the arrow keys, and set the zoom so that it lights
   exactly one person. For small steps, drag in a number, or type it: right or up makes it larger, left
   or down smaller, and the mouse pointer stays in place. Halo takes the values over by itself and shows
   "Saved" for a moment.
3. Repeat this for 6 points; 4 are the minimum. Spread them freely over the stage, the outer ones close to
   its edges and never all but one on a line. Always click first and aim then: as long as a point is
   selected, every movement of the wash changes it. As soon as the points are enough, the wash moves to each
   new point by itself, with the values calculated from the others, and you only correct them.
4. In **Area**, click the corners of the allowed area in order, and the first one again to close it. Any
   shape is possible. The wash never leaves this area. Without an area, the whole picture is allowed.

![Calibration: the allowed area with its corners](images/calibrate-area.png)

Halo calculates the perspective of the stage from the points, and at each point the wash does exactly what
you have set. So aim carefully rather than often: more points only help when the wash misses somewhere. Set
another point right there then. Aim at all points at the same height above the stage. For a moving head far
away from the stage, 4 points are not enough.

To change the area later, drag its corners, click an edge to add a corner, or draw it anew. The old area
stays valid until the new one is closed.

## 4. Operate

> **Start Halo at least five minutes before the show.** Positions work at once, but following a person only
> works when the person detection runs. That usually takes less than half a minute, but can take more than a
> minute when the computer is busy. It is ready when its FPS appear at the top right.

Each moving head has a card on the picture, which says what it does. Two clicks light someone: first the
card, then the person or the position in the picture.

![W1 follows a person, W2 lights a position](images/operate.png)

A click on a card selects the moving head, and the bar below the picture belongs to it. As long as it is free,
Halo sends nothing for it: only the click in the picture takes control. A click that cannot be used, for
example outside the allowed area, does not take control. The number keys take and release control. The last
line of the bar says what to do next.

To aim several moving heads together, hold **Shift** and click their cards; another click with Shift removes one
again. The next click in the picture, without Shift, aims all of them at the person or position, and they stay
selected. The bar then belongs to all of them, and "Automatic" or "Position" applies as chosen for the first one.
When some of them cannot light the target, the others still do, and a note says which ones cannot and why. A
click on a card without Shift selects only this moving head again.

> **Always click people on the chest, not on the feet or the floor.** Halo is calibrated for the upper
> body: a click on the chest makes the wash light the person at exactly this place. A click on the floor
> counts as the chest of someone who stands closer to the camera, so the light misses the person. This
> applies to positions and to calibration points. When a wash follows a person, Halo lights
> their chest by itself, and a click anywhere on the person is enough.

- **Take control** is only needed to take a moving head from the lighting software before you choose a target.
  It stays dark until then.
- **Automatic** is chosen at first. Click a person with a box: the wash follows them. Click beside the
  persons, at chest height: the wash moves there in the dark, waits until it has arrived, fades in and
  stays. If you miss a person, just click them again.
- **Position** always lights the position you click, also on a person, and does not follow. It stays chosen
  until you release the moving head.
- **The bulb** on the card switches the light off: the wash fades out, but keeps its target and goes on
  following in the dark. Another click lights it again. The bulb is yellow while the light is on.
- **Maximum brightness** applies at once, and until Halo is closed unless you store it in the settings. With
  several selected moving heads, a change gives all of them the same value, except those whose dimmer the
  lighting software controls.
- **The gear** opens and closes the settings beside the picture: waiting time or reserve
  ([see below](#waiting-time)), fade times, and whether the wash moves in the dark or lit. They belong to one
  moving head, so the gear is disabled while several are selected. Changes apply at once, and until Halo is
  closed unless you store them, together with the maximum brightness.
- **Release:** the wash fades out, following ends, and the lighting software controls the moving head again.
  **Release all** at the top right does this for all moving heads. A released moving head is no longer
  selected, so an accidental click in the picture does not take control again: click its card first.

Every person who is detected has a white box. It has the colour of the moving head and its name while it
follows the person; a lit position has a square. When several moving heads follow the same person, all their
names are above the box. If the person is not detected for a moment, a square with these names takes its place.
A cone of light leads from the card of each moving head to its target. All of this is grey while the light is
off.

The name of the selected moving head is shown at the mouse pointer in its colour, also while it is still free.
With several, all names are shown in the colour of the first one.
Without a name, a click aims no moving head. In "Automatic", the person whom a click would choose is
highlighted. A click on the name of another moving head in the picture aims the selected one at the same
person or position. With several selected, a click on the name of one of them sends the others there. To
select another moving head, click its card. When a click cannot be used, a note beside
it says why, for example outside the allowed area.

To place the cards, for example where the moving heads hang, click **Arrange** at the bottom right, drag
them, and click **Done** below the picture. Near a line of the grid, a card snaps to it, also at the
height of another card and opposite it: a blue line then shows that the two are symmetric. Halo stores the
places. People behind a card cannot be
clicked, so keep the cards away from the stage. While you arrange, clicks in the picture choose no target.

The window can also be small, for example beside the lighting software. Then the buttons at the top show only
their icons, and the settings of a moving head open below the picture. In a very narrow window, the cards are
a list below the picture; to arrange them, make the window wider. "Release all" is always visible.

At the top right, Halo says whether the person detection is fast enough: its FPS are the detections per
second. Point at it to see their number and the hardware. A small window shows only the coloured dot, and the rate when it is too slow.

When a person is not detected for a moment, the wash goes on where they should be. If somebody new appears
there within the loss time (1.5 s), the wash takes them for the same person and follows them. If nobody does,
the wash stays there, still lit, and its card says "Person lost". Click the person to go on, or switch off
the light. This also happens when somebody leaves the stage unseen, for example behind a curtain. When two
people cross or one of them was not detected, the wash can end up on the wrong one: click the right person to
correct it.

When a person leaves the allowed area, the wash waits at its edge for a moment (0.3 s) and then fades out.
Choose the person again when they are back.

A red bar in the picture says when the camera delivers no new pictures. Washes at a position stay where
they are; washes that follow a person stay lit where the person should be, after the loss time as washes at a
position. Halo connects to the camera again by itself.

### Waiting time

At a new position, a wash stays dark until it has arrived. Moving heads do not report their position, so
Halo waits for a fixed time, 2 s by default. It is better to let Halo calculate the time: after short moves
the light comes on sooner, and after long ones not too early.

1. Find out how long the moving head needs for its full pan range and for its full tilt range. Some manuals
   say so. Otherwise move it from one end to the other in the lighting software, without a fade, and
   measure the time with a stopwatch. Measure three times and use the longest time.
2. Enter both under **Moving heads** as **Travel time over the full range**. Without them, the fixed waiting
   time applies.
3. Try short and long moves. If the light comes on too early, raise the **reserve** in the settings of the
   moving head. It covers accelerating, braking and zooming, 0.5 s by default.

After Halo has taken control, it does not know the position yet. The first move takes as long as the way
from the farther end of the range.

### Only aim

The lighting software can control the light of a moving head while Halo only aims it: choose "Lighting
software" as its **Dimmer** under **Moving heads**. Halo then sends pan, tilt and zoom, but never a dimmer
value, also not during the calibration or for the release. The bar below the picture says "Dimmer: lighting
software", and the bulb, the maximum brightness and the settings with the fades cannot be used. This changes
the operation:

- **New target:** the wash moves there at once, without a waiting time. If its light is on in the lighting
  software, the audience sees the move. Make it dark there first if you do not want that.
- **A person outside the allowed area:** Halo cannot fade out. The wash stays at the edge, still lit, and the
  card says "Person lost". Choose a new target or release the moving head.
- **Release:** the lighting software takes over at once, without a fade. In Lightkey, this also removes a
  dimmer override that you have set by hand, see [Set up Lightkey](lightkey.md#3-create-the-moving-heads-in-halo).

## 5. Adjust the detection

**Camera** also has the settings of the detection: the model, the resolution, the hardware, the smoothing,
the lead time, the loss time and the warning. **Live** leads back to the picture. "Release all" stays visible.
20 FPS (detections per second) or more are good. Below 12, a warning appears at the top right: choose
a smaller model or a lower resolution then. A larger model mixes up fewer people, if the computer is fast
enough for it.

The camera, the network and the moving head all need a moment, so the light would always be a little behind a
walking person. The **lead time** makes up for that. Let somebody walk evenly across the stage: raise it if the
light is behind them, and lower it if the light is ahead. A long lead time makes the light overshoot more when
the person stops. The light then moves back slowly, and stays where it is while the person is still well lit. A change applies to persons you click from then on.

## If something does not work

If the camera and the calibration are fine but the moving head does not react, see
[If nothing moves](lightkey.md#if-nothing-moves).

### Camera

- **"No picture from …":** Halo keeps trying to connect. Check the address under **Camera**, and that the
  computer is in the same network as the camera. If another program, such as VLC, does not show the address
  either, the cause is not Halo. On a Mac, Halo needs the
  [permission of the system](installation.md#macos).
- **A camera on the computer does not work:** close other programs that use it, and try another **Number of
  the camera**. The first one is 0.
- **"The picture is frozen":** the camera is connected but delivers nothing new. Check its cable and its
  network; Halo goes on by itself when pictures arrive again.

### Person detection

Positions can always be used, also while the detection does not work.

- **"The person detection is starting…":** this usually takes less than half a minute, but can take more than a
  minute when the computer is busy, and longer the first time. Halo reads more than a thousand small files for
  it, and the virus scanner checks each one. So close programs you do not need, wait until an update or a virus
  scan is over, and leave Halo open until the show. Halo starts with this as soon as it is open, also
  without a camera.
- **"The person detection does not work":** the message says why. The first start needs internet to download
  the model, and so does every model you choose for the first time. Start Halo again after that.
- **"The person detection runs on the CPU":** the chosen hardware does not work. See
  [Faster person detection](installation.md#faster-person-detection).
- **"Person detection: FPS too low":** see [Adjust the detection](#5-adjust-the-detection).
- **A person has no box:** choose a higher resolution or a larger model, and more light on the stage if
  possible. A camera high above the stage makes it harder, see
  [Detection from above](simulation.md#detection-from-above).
- **The wash trembles:** more **Smoothing** makes it calmer, but slower.
- **The wash lags behind a walking person:** raise the **Lead time**, see
  [Adjust the detection](#5-adjust-the-detection).
- **The wash loses a person in bright light:** if they are plain white in the picture, lower the exposure of the
  camera. The detection needs to see some details.

### Calibration

- **"Moving heads" or "Open configuration" is grey:** click "Release all" first.
- **"Calibrate" is grey:** there is no moving head yet. Add one under **Moving heads**.
- **"Not calibrated" on the card:** the points cannot be used yet. The calibration says why, for example
  because there are fewer than 4 or all are on one line.
- **The pan values are more than 360° apart:** the moving head reached some points by turning the other way
  round. Aim at these points again, so that all pan values are within one turn.
- **The wash misses everywhere:** the camera or the moving head was moved, or the pan or tilt was inverted.
  Calibrate again.
- **The wash misses only in one place:** set another point there.
- **The wash hits positions but misses persons:** the points were set at the feet or the floor. Click and aim
  at chest height.
- **"Outside the allowed area":** change the area in **Area**.

## Files

Halo saves every change at once in `halo.yaml`:

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\halo` |
| macOS | `~/Library/Preferences/halo` |
| Linux | `~/.config/halo` |

**Save configuration as** at the bottom of the page **Camera** uses another file from then on, for example one
for each stage. **Open configuration** beside it opens such a file; while Halo controls moving heads, it is
grey. The folder
also has the models of the detection in `models`, and your own [OSC profiles](osc-profiles.md) in
`profiles`. The [example configuration](../examples/halo.yaml) explains the entries.
