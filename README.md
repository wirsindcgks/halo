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
uv run python -m pytest
uv run python -m pyright
```

## License

[AGPL-3.0](LICENSE)
