# Halo Light

Open-source, camera-based follow spot for moving heads. Click a spot or a person on stage and your
washes follow smoothly.

Halo turns positions in the picture of a fixed stage camera into pan, tilt, zoom and dimmer values and
sends them via OSC to Lightkey or other lighting software. The lighting software stays in charge and
decides whether and how the values are used.

Halo is in early development and not usable yet. Target platforms are Linux, Windows and macOS.

## Development

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run python -m halo
uv run python -m halo.tools.osc_monitor   # shows the OSC messages Halo sends
uv run python -m pytest
uv run python -m pyright
uv run ruff check
uv run ruff format --check
```

GitHub Actions runs the tests, the type check and the linter on Linux, Windows and macOS for every pull
request and for `develop`.

## License

[AGPL-3.0](LICENSE)
