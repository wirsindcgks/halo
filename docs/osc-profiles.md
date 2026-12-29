# OSC profiles

A profile describes how a lighting program wants to receive the values: one YAML file per program. The
profile for Lightkey is included. For another program, or to change the one for Lightkey, put a file into
the folder `profiles` next to the [configuration file](usage.md#files) and start Halo again. A profile
with the name of an included one replaces it.

```yaml
name: My lighting program # Shown in the settings of a moving head
host: 192.168.0.20 # IP address, not a host name; 127.0.0.1 is this computer
port: 9000

# {name} stands for the name of the moving head in Halo, with underscores instead of spaces.
pan:
  address: /head/{name}/pan
  range: [0, 1] # Values for the lowest and the highest angle of the moving head
tilt:
  address: /head/{name}/tilt
  range: [0, 1]
zoom:
  address: /head/{name}/zoom
  # Without a range, the value is sent in degrees.
dimmer:
  address: /head/{name}/dimmer
  range: [0, 255]
  type: int # float (default) or int
release: /head/{name}/release # Gives the moving head back to the program; leave it out if there is none
```

- Without a `range`, pan, tilt and zoom are sent in degrees and the dimmer from 0 to 1. `scale` is a
  factor for these values.
- For pan and tilt, 0° is the middle of the range.
- A value without an address is not sent. If the lighting software is to control the dimmer, choose that in the
  settings of the moving head instead, see [Only aim](usage.md#only-aim): Halo then also leaves out the fades.
- The addresses are filled in when you create a moving head. You can change them for each one.

The OSC monitor shows what Halo sends, without any lighting program:

```
uv run python -m halo.tools.osc_monitor --port 9000
```
