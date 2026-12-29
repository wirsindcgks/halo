# Halo Light

Open-source, camera-based follow spot for moving heads. Click a spot or a person on stage and your
washes follow smoothly.

Halo turns positions in the picture of a fixed stage camera into pan, tilt, zoom and dimmer values and
sends them via OSC to Lightkey or other lighting software. The lighting software stays in charge and
decides whether and how the values are used.

**Status:** in early development. All parts work with test videos, but Halo has not been tried yet with
real moving heads, with Lightkey or on a stage.

## What it does

- **Position mode:** choose a wash and click a position in the picture. The wash moves there in the
  dark, fades in and stays.
- **Person mode:** click a person. The wash follows them and fades out when the person is lost or leaves
  the allowed area.
- Several washes at the same time, each with its own calibration, allowed area and fade times.
- Nothing is sent to the lighting software until you take control of a moving head.
- User interface in English and German, depending on the language of the system.

## What you need

- A computer with Linux, Windows or macOS. Position mode runs on every one. Person mode needs a
  reasonably fast computer; a graphics card helps but is not required.
- A camera that does not move and sees the whole stage: a network camera with RTSP, or a camera on the
  computer. A video file works for trying things out.
- Moving heads with zoom, controlled by a lighting program that receives OSC, such as Lightkey.

## Start

Double-click `Halo.command` on macOS or `Halo.bat` on Windows; the first start installs everything. See
[Installation](docs/installation.md) for what you need and for Linux.

Or in a terminal, with Python 3.12 and
[uv](https://docs.astral.sh/uv/), in the folder of Halo:

```
uv sync
uv run python -m halo
```

No camera or moving heads at hand? [Try Halo with a simulated stage](docs/simulation.md).

## Documentation

- [Installation on Linux, Windows and macOS](docs/installation.md)
- [Set up and use Halo](docs/usage.md)
- [Set up Lightkey](docs/lightkey.md)
- [OSC profiles for other lighting programs](docs/osc-profiles.md)
- [Example configuration](examples/halo.yaml)
- [Try Halo with a simulated stage](docs/simulation.md)

## Privacy

The camera pictures stay on your computer, and Halo stores none of them. It knows persons only by a
number while they are in the picture; it does not recognise who they are. The only thing it downloads is
the model of the person detection, once. The usage statistics of the libraries it uses are switched off.

## Development

```
uv sync
uv run python -m halo
uv run python -m halo.tools.osc_monitor   # shows the OSC messages Halo sends
uv run python -m halo.tools.stage         # simulated stage with camera and moving heads
uv run python -m pytest
uv run python -m pyright
uv run ruff check
uv run ruff format --check
```

GitHub Actions runs the tests, the type check and the linter on Linux, Windows and macOS for every pull
request and for `develop`. The structure of the code is described in [CLAUDE.md](CLAUDE.md).

## License

[AGPL-3.0](LICENSE). The figures of the simulated stage are from Microsoft Rocketbox
([MIT](src/halo/tools/stage/figures/README.md)).
