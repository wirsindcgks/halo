# Set up Lightkey

This guide follows the
[Lightkey User Guide](https://lightkeyapp.com/media/pages/help/manual/0def2c007d-1797414920/Lightkey%20User%20Guide.pdf)
for version 6.2.1, chapter 16. It has not been tried with Lightkey itself yet.

## 1. Switch OSC on

In Lightkey, choose Lightkey > Settings, click External Control and make sure that Enable OSC is
selected. Lightkey then receives OSC messages on port 21600.

## 2. Look up the short names

Halo addresses a fixture by its short name, which Lightkey shows in the Preview, for example `W1`. Upper
and lower case matter. Give each moving head its own short name.

## 3. Create the moving heads in Halo

Click **Moving heads** in the toolbar and add each moving head:

- **Name:** the short name from Lightkey. The addresses are filled in from it.
- **Pan range**, **Tilt range** and **Zoom range:** as in the manual of the moving head. A pan range of 540°
  goes from -270° to 270°.
- **Travel time over the full range:** optional, see [waiting time](usage.md#waiting-time).
- **Invert pan** and **Invert tilt:** usually off, see [what they do](usage.md#2-create-the-moving-heads).
- **Target program:** Lightkey.
- **Dimmer:** Halo, or "Lighting software" if Lightkey controls the light and Halo
  [only aims](usage.md#only-aim).

Halo sends these values:

| Value | Address | Unit |
|---|---|---|
| Pan | `/fixture/W1/overrides/panAngle` | degrees, 0 is the middle |
| Tilt | `/fixture/W1/overrides/tiltAngle` | degrees, 0 is the middle |
| Zoom | `/fixture/W1/overrides/zoomAngle` | beam angle in degrees |
| Dimmer | `/fixture/W1/overrides/dimmer` | 0 to 1 |
| Release | `/fixture/W1/overrides/clear` | – |

The values are overrides: in Lightkey they have priority over presets, sequences and cues. When you
give a moving head back, Halo fades it out and sends `clear`, which gives it back to the cues. `clear`
also removes overrides of this fixture that you have set in Lightkey by hand.

If Lightkey controls the dimmer, Halo sends no dimmer value and does not fade out before `clear`. Control the
light with a cue then, not with an override: `clear` would remove a dimmer override, too. To keep it, empty
the address for the release under **Addresses**. Pan, tilt and zoom then stay overridden until you clear them
in Lightkey.

## 4. Halo on another computer

The included profile sends to the computer Halo runs on. If Lightkey runs on another one, copy
[lightkey.yaml](../src/halo/outputs/profiles/lightkey.yaml) into the folder `profiles` next to your
[configuration file](usage.md#files), and change `host` to the IP address of the Mac with Lightkey. Then
start Halo again.

## If nothing moves

- In Lightkey, choose Window > External Control Log and click OSC. It shows the messages that arrive.
- Compare an address: Control-click a slider of the fixture in the Design view and choose External
  Control > Copy OSC Address.
- Quit Lightkey and start `uv run python -m halo.tools.osc_monitor`. It shows what Halo sends.
