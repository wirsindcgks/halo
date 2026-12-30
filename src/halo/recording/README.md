# Recording a session

A tool for debugging, only on the branch `debug/recording`. It is never merged into `develop` or `main`.

"Record" at the top right starts and stops it; closing Halo also ends it. Each recording gets a folder in
"Halo" in the videos folder of the user. Halo never deletes them. **Recordings show real people:** they need to
agree, and nothing of it belongs in this public repository.

With less than 10 GB of free space, the recording stops with a message. Change the limit under "Camera",
"Recording". It is stored in `recording.yaml` beside `halo.yaml`, so that the released Halo can still read
`halo.yaml`.

## Files

| File | Content |
|---|---|
| `video-1.mkv` | The camera picture without drawings. A new connection to the camera or another picture size starts the next file |
| `log.jsonl` | One JSON object per line, see below |
| `configuration.yaml` | The configuration at the start. Halo can open it. The camera address has only the host |
| `information.json` | Version and commit of Halo, computer, model and hardware of the detection |

Open a video in Halo as "Video file". It plays at an even rate; the exact times of the pictures are in the log.

## Log

`time` is in seconds since the start of the recording. For a picture, it is when Halo received it, so the delay
of the camera is not in it. Positions are relative to the picture, boxes are left, top, right, bottom. The lines
are nearly, but not exactly, in the order of their times.

| `event` | Content |
|---|---|
| `start` | `date`, and `clock`: the time on the internal clock of Halo |
| `video` | A new video file: `name`, `width`, `height`, `rate` |
| `picture` | `video` and `picture`: the file and the number in it, from 0 |
| `picture_left_out` | The computer or the disk was too slow for this picture |
| `events_left_out` | The same for `count` lines of the log |
| `detection` | `time`: when the result was ready. `picture_time`, `video`, `picture`: its picture (`null`: from before the recording). `boxes` with `confidence`, also unsure ones; `closer`: from the closer look. `looked_at`: where it looked closer. `persons` with their numbers |
| `light` | 40 times per second, for each moving head: `state`, `person`, `target` (from the motion filter for a person), and `pan`, `tilt`, `zoom`, `dimmer` as sent; `null` when nothing was sent |
| `person_lost` | `reason`: `not_seen` or `outside_area`; `target`: the last one; `last_seen` |
| `click` | Place, selected `heads`, `mode`, and in `refused` what the operator was told. The lines before it say what it did for each moving head |
| `follow`, `go_to` | What a click did: `person` or position, and whether it was `accepted` |
| `set_light`, `engage`, `release`, `release_all`, `change_settings` | Other operations |
| `configuration` | The new configuration after a change |
| `camera`, `detection_state` | Changes of the state, for example `failed` or `frozen` |
| `calibration`, `calibration_release` | Values the calibration sends |
| `end` | `reason`: `stopped`, `disk_full` or `failed`; number of `pictures` and of those `left_out`. Missing after a crash |

The `state` of a moving head: `released`, `ready` (no target), `moving` (dark, on the way), `lit` (also while
fading in), `dark` (light switched off), `lost` (still lit after `not_seen`,
see `dimmer`) and `releasing` (fading out).

After a crash or a power cut, about the last 7 seconds are missing.
