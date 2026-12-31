# Installation

On Windows and macOS, a [double click](#start-with-a-double-click) installs and starts Halo.

Halo runs from its source code; there is no installer yet. You need Python 3.12,
[Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/), which
installs everything else into the folder of Halo.

The repository is private: you need a GitHub account with access to it, and Git asks you to log in when you
clone. `-b develop` in the commands below gets the current state, because there is no release yet.

These steps follow from the automatic tests on all three systems and from use on Windows 11. They have
not been tried on freshly installed systems yet.

## Start with a double click

Get the folder of Halo onto the computer, either with `git clone` as below or by copying it. When you copy it
from another computer, leave out the folders `.venv` and `.worktrees`. Then double-click in the folder:

- **macOS:** `Halo.app`. You need an Apple chip and macOS 15 or newer. Python and uv are installed
  automatically.
- **Windows:** `Halo.bat`. Install Python 3.12 from [python.org](https://www.python.org/downloads/) first.
  From the first start on, the shortcut `Halo` with the icon of Halo is next to it.

The first start needs internet and takes several minutes. Later starts only install what has changed, and
also work without internet.

**On macOS**, the Terminal opens when something has to be installed, and shows the progress. Halo then starts
from there, and closing the Terminal ends it. At all other starts, only Halo itself opens; its messages are in
`Library/Logs/Halo.log` in your home folder. `Halo.command` starts Halo in the Terminal every time.

`Halo.app` has to stay in the folder of Halo: to start it from another place, drag it from there into the Dock.
If Python was already installed from python.org or with Homebrew, the Dock calls Halo "Python".

macOS asks whether the camera may be used: once for the Terminal, if Halo starts from there, and once for
`python3.12`, which stands for `Halo.app`. After an update of Python, it can ask again. It may also ask about
devices in the local network, which Halo needs for a network camera.

**On Windows**, the window with the messages stays open while Halo runs; closing it ends Halo. You can copy the
shortcut to the desktop. After you move the folder of Halo, start `Halo.bat` once and copy the new shortcut.

If macOS blocks `Halo.app` or `Halo.command`, open System Settings > Privacy & Security and click "Open Anyway".
If macOS says that you do not have the access privileges, or that `Halo.app` cannot be opened, type `chmod +x `
in the Terminal, drag `Halo.command` into the window, add `Halo.app/Contents/MacOS/Halo` in the same way, and
press Enter. To find the second file, right-click `Halo.app` and choose "Show Package Contents".

With PyTorch for an NVIDIA card on Windows, use the command [below](#faster-person-detection) instead: the
start file would install the usual version again.

## Windows

1. Install Python 3.12 from [python.org](https://www.python.org/downloads/), and Git.
2. In PowerShell:

   ```
   py -3.12 -m pip install uv
   git clone -b develop https://github.com/wirsindcgks/halo.git
   cd halo
   py -3.12 -m uv sync
   py -3.12 -m uv run python -m halo
   ```

Windows 11 with Smart App Control blocks unsigned programs, among them the Python builds that uv
downloads and `uv.exe`. That is why Python comes from python.org here and uv is started with
`py -3.12 -m uv`. If uv runs directly on your computer, `uv` is enough.

All other commands in these guides start with `uv`. If it does not run directly, write `py -3.12 -m uv`
instead, for example `py -3.12 -m uv sync`.

## macOS

1. Install Python 3.12 from [python.org](https://www.python.org/downloads/) or with
   `brew install python@3.12`, and uv with `brew install uv`.
2. In the Terminal:

   ```
   git clone -b develop https://github.com/wirsindcgks/halo.git
   cd halo
   uv sync
   uv run python -m halo
   ```

macOS may ask whether the Terminal is allowed to use the camera or to find devices in the local network.
Halo needs the first one for a camera on the Mac, and the second one for a network camera.

## Linux

1. Install Python 3.12, Git and uv. Qt needs some system libraries; on Debian and Ubuntu:

   ```
   sudo apt install git libegl1 libgl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libxcb-cursor0
   ```

2. In a terminal:

   ```
   git clone -b develop https://github.com/wirsindcgks/halo.git
   cd halo
   uv sync
   uv run python -m halo
   ```

uv downloads Python 3.12 if your distribution has another version. On Linux, the download is several
gigabytes, because PyTorch comes with the libraries for NVIDIA graphics cards.

## Try it without a camera

[The simulated stage](simulation.md) takes the place of the camera, the lighting software and the moving
heads.

## Faster person detection

Halo chooses the best hardware it finds. The detection status at the top right shows which one is in use, and
**Camera** in the toolbar changes it.

- **Without a graphics card:** install OpenVINO. It is made for Intel, but also makes other processors
  faster: 49 instead of 28 detections per second on a laptop with an AMD Ryzen 7 7730U.

  ```
  uv sync --extra openvino
  ```

  The next start converts the model once, which takes about half a minute. Use `--extra openvino` with
  every later `uv sync`, too, because it is removed otherwise.

- **AMD graphics cards**, also those built into the processor, need Windows 11 24H2 or newer:

  ```
  uv sync --extra amd
  ```

  The next start converts the model once. On a laptop with an AMD Ryzen 7 7730U, the built-in graphics chip
  is about as fast as OpenVINO, but leaves most of the processor free: at a resolution of 1280 it needs 80
  instead of 460 ms of processor time per picture. To have both, use `uv sync --extra amd --extra openvino`.

- **Apple chips** are used without further steps.

- **NVIDIA graphics cards** work without further steps on Linux. On Windows, replace PyTorch by the
  version for your card, and start Halo with `--no-sync` from then on, so that uv does not change it back:

  ```
  uv pip install --python .venv --reinstall-package torch --reinstall-package torchvision torch torchvision --torch-backend=auto
  uv run --no-sync python -m halo
  ```

Apple chips, NVIDIA and Intel graphics chips have not been tried with Halo yet. If the hardware does not
work, Halo uses the CPU and says so.

## Update

```
git pull
uv sync
```

## Without internet at the stage

The first start of the person detection downloads its model, about 5 MB for the smallest one. Start Halo
once with a camera or video while you have internet. After that, Halo needs none.
