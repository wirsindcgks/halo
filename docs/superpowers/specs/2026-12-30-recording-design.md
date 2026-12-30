# Recording a session (#121, #122)

Problems with the tracking in a real service cannot be reproduced afterwards. The branch `debug/recording`
adds a button that records the camera picture together with everything Halo knew and did. The branch is never
merged into `develop` or `main`, but always contains the current `develop`. The format of a recording is
described in `src/halo/recording/README.md`.

## Constraints

- Recording never slows down the light: the other threads only put something into a queue and never wait.
- The recording has no user name or password of the camera.
- Few changes outside of `src/halo/recording/`, so that `develop` can be merged in easily.
- The released Halo must still be able to read `halo.yaml`, which it shares with this branch. It refuses
  unknown entries, so the setting of the recording has a file of its own, `recording.yaml`.

## How it works

- `Recorder` is what the rest of Halo knows. `Session` is one recording: a queue and a thread that writes.
- **Pictures** come from `RecordedInput`, which wraps the video input. So `FrameReader` stays as it is and
  every picture gets there, also those the detection skips. At most 200 MB of pictures wait for the disk;
  what does not fit is left out, and the log says so.
- **Light values and operations** come from `RecordedEngine`, a subclass of `Engine`. It writes under the
  lock of the engine, so target, state and sent values belong to the same moment. The calibration sends its
  values without the engine, so its output is wrapped, too.
- **Detections**: `MainWindow` gets the boxes twice, before and after the closer look. The difference are the
  boxes of the closer look, so `DetectionWorker` stays as it is.
- **Video**: MKV with MPEG-4. A new camera connection or another picture size starts a new video file.
- **Safety**: every 2 seconds, the files are forced onto the disk, and the free space is checked.
- **Disk nearly full**: below 10 GB of free space, the recording stops with a message. The limit is a setting
  on the page "Camera". The message does not block the window, because the operation goes on.
- **Button**: at the right of the toolbar, before "Release all", which keeps its place. While recording, it
  is red and shows the time, also in a narrow window.

## Approaches

- **Wrap the input, the engine and the output (chosen):** hardly any changes in the other modules.
- Callbacks in `FrameReader`, `Engine` and `HeadControl`: more direct, but conflicts with later changes
  of `develop`.
- H.264: smaller files, but the OpenCV package cannot write it everywhere.
- MP4: cannot be read after a crash. Segments would help, but MKV needs none.
