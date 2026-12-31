"""Runs the start file of this system with a tiny Halo, a real environment and a fake uv."""

import os
import plistlib
import shutil
import subprocess
import sys
import venv
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
WINDOWS = sys.platform == "win32"

# Takes the place of uv, and on Windows of the Python launcher that runs uv.
FAKE_UV = """
import os, sys, venv
from pathlib import Path

here = Path(__file__).parent
arguments = sys.argv[1:]
if arguments[:3] == ["-3.12", "-m", "pip"]:
    if (here / "offline").exists():
        sys.exit(1)
    (here / "uv-installed").touch()
    sys.exit(0)
if arguments[:1] == ["-3.12"]:
    if (here / "no-python").exists():
        sys.exit(1)
    if arguments[1] == "-c":
        sys.exit(0)
    if not (here / "uv-installed").exists():
        sys.exit(1)
    arguments = arguments[3:]
if arguments[:2] == ["sync", "--check"]:
    sys.exit(0 if Path(".venv").exists() and not (here / "outdated").exists() else 1)
if arguments[0] == "sync":
    with (here / "log").open("a") as log:
        log.write(" ".join(arguments) + "\\n")
    if (here / "offline").exists():
        sys.exit(1)
    venv.create(".venv")
"""

# Takes the place of curl: prints an installer that puts uv where the real one does.
FAKE_CURL = """#!/bin/sh
[ -e "{tools}/offline" ] && exit 6
echo 'mkdir -p "$HOME/.local/bin" && cp "{tools}/uv-program" "$HOME/.local/bin/uv"'
"""


# Takes the place of open and osascript: notes what the app opens or says.
FAKE_MAC_PROGRAM = """#!/bin/sh
echo "$(basename "$0") $*" >> "{tools}/shown"
"""

APP_PROGRAM = "Halo.app/Contents/MacOS/Halo"


class Computer:
    def __init__(self, directory: Path) -> None:
        self.halo = directory / "Halo Light"
        self.tools = directory / "tools"
        self.home = directory / "home"
        package = self.halo / "halo"
        for path in (package, self.tools, self.home):
            path.mkdir(parents=True)
        (package / "__init__.py").touch()
        (package / "app.py").touch()
        (package / "__main__.py").write_text("print('Halo runs')", encoding="utf-8")
        name = "Halo.bat" if WINDOWS else "Halo.command"
        self.start_file = self.halo / name
        shutil.copy(ROOT / name, self.start_file)
        fake = self.tools / "fake_uv.py"
        fake.write_text(FAKE_UV, encoding="utf-8")
        if WINDOWS:
            (self.tools / "py.bat").write_text(
                f'@"{sys.executable}" "{fake}" %*\n', encoding="utf-8"
            )
        else:
            self._program("uv-program", f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n')
            self._program("curl", FAKE_CURL.format(tools=self.tools))
            for program in ("open", "osascript"):
                self._program(program, FAKE_MAC_PROGRAM.format(tools=self.tools))
            shutil.copytree(ROOT / "Halo.app", self.halo / "Halo.app")

    def _program(self, name: str, text: str) -> None:
        path = self.tools / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def have_uv(self) -> None:
        if WINDOWS:
            self.mark("uv-installed")
        else:
            shutil.copy(self.tools / "uv-program", self.tools / "uv")

    def mark(self, name: str) -> None:
        (self.tools / name).touch()

    def synced(self) -> str:
        log = self.tools / "log"
        return log.read_text(encoding="utf-8") if log.exists() else ""

    def shown(self) -> str:
        shown = self.tools / "shown"
        return shown.read_text(encoding="utf-8") if shown.exists() else ""

    def app_log(self) -> str:
        log = self.home / "Library" / "Logs" / "Halo.log"
        return log.read_text(encoding="utf-8") if log.exists() else ""

    def start(self, file: Path | None = None) -> subprocess.CompletedProcess[str]:
        file = file or self.start_file
        system = [os.environ["SYSTEMROOT"] + "\\System32"] if WINDOWS else ["/usr/bin", "/bin"]
        environment = {
            **os.environ,
            "PATH": os.pathsep.join([str(self.tools), *system]),
            "HOME": str(self.home),
        }
        # Started like by a double click: from another folder.
        return subprocess.run(
            ["cmd", "/c", str(file)] if WINDOWS else [str(file)],
            cwd=self.home,
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",  # "pause" writes in the code page of the console
            timeout=60,
        )


@pytest.fixture
def computer(tmp_path: Path) -> Computer:
    return Computer(tmp_path)


def test_installs_the_packages_and_starts(computer: Computer) -> None:
    computer.have_uv()
    result = computer.start()
    assert "Halo runs" in result.stdout, result.stdout + result.stderr
    assert result.returncode == 0


def test_keeps_optional_packages_and_the_versions_of_the_lock_file(computer: Computer) -> None:
    computer.have_uv()
    computer.start()
    assert computer.synced().split() == ["sync", "--frozen", "--inexact", "--no-dev"]


def test_installs_uv_if_it_is_missing(computer: Computer) -> None:
    result = computer.start()
    assert "Halo runs" in result.stdout, result.stdout + result.stderr


@pytest.mark.parametrize("uv", [True, False])
def test_starts_without_internet_what_is_installed(computer: Computer, uv: bool) -> None:
    if uv:
        computer.have_uv()
    venv.create(computer.halo / ".venv")
    computer.mark("offline")
    result = computer.start()
    assert "Halo runs" in result.stdout, result.stdout + result.stderr


@pytest.mark.parametrize("uv", [True, False])
def test_says_that_the_first_start_needs_internet(computer: Computer, uv: bool) -> None:
    if uv:
        computer.have_uv()
    computer.mark("offline")
    result = computer.start()
    assert "internet" in result.stdout
    assert "Halo runs" not in result.stdout
    assert result.returncode != 0


def test_does_not_start_an_incomplete_installation(computer: Computer) -> None:
    computer.have_uv()
    venv.create(computer.halo / ".venv")
    (computer.halo / "halo" / "app.py").write_text("import missing_package", encoding="utf-8")
    computer.mark("offline")
    result = computer.start()
    assert "internet" in result.stdout
    assert "Halo runs" not in result.stdout
    assert result.returncode != 0


@pytest.mark.skipif(not WINDOWS, reason="uv installs Python on the other systems")
def test_says_that_python_is_missing(computer: Computer) -> None:
    computer.mark("no-python")
    result = computer.start()
    assert "python.org" in result.stdout
    assert result.returncode != 0


def test_mac_file_has_line_endings_the_mac_can_read() -> None:
    assert b"\r" not in (ROOT / "Halo.command").read_bytes()


@pytest.mark.skipif(not WINDOWS, reason="only Windows has shortcuts")
def test_writes_the_shortcut_at_every_start(computer: Computer) -> None:
    computer.have_uv()
    tools = computer.halo / "halo" / "tools"
    tools.mkdir()
    (tools / "__init__.py").touch()
    (tools / "shortcut.py").write_text("open('written', 'a').write('x')", encoding="utf-8")
    computer.start()
    result = computer.start()
    assert (computer.halo / "written").read_text() == "xx"
    assert "Halo runs" in result.stdout, result.stdout + result.stderr


@pytest.mark.skipif(WINDOWS, reason="the app is for macOS")
class TestApp:
    def test_starts_without_the_terminal_what_is_installed(self, computer: Computer) -> None:
        computer.have_uv()
        venv.create(computer.halo / ".venv")
        result = computer.start(computer.halo / APP_PROGRAM)
        assert "Halo runs" in computer.app_log(), result.stdout + result.stderr
        assert computer.shown() == ""

    @pytest.mark.parametrize("missing", ["uv", "packages", "changes"])
    def test_installs_in_the_terminal(self, computer: Computer, missing: str) -> None:
        if missing != "uv":
            computer.have_uv()
        if missing != "packages":
            venv.create(computer.halo / ".venv")
        if missing == "changes":
            computer.mark("outdated")
        computer.start(computer.halo / APP_PROGRAM)
        assert computer.shown() == f"open -a Terminal {computer.start_file}\n"
        assert computer.app_log() == ""

    def test_says_that_it_has_to_stay_in_the_folder(self, computer: Computer) -> None:
        computer.have_uv()
        moved = computer.home / "Halo.app"
        shutil.move(computer.halo / "Halo.app", moved)
        result = computer.start(moved.parent / APP_PROGRAM)
        assert "folder of Halo" in computer.shown()
        assert result.returncode != 0

    def test_has_line_endings_the_mac_can_read(self) -> None:
        assert b"\r" not in (ROOT / APP_PROGRAM).read_bytes()

    def test_description_names_the_program_and_its_icon(self) -> None:
        contents = ROOT / "Halo.app" / "Contents"
        info = plistlib.loads((contents / "Info.plist").read_bytes())
        assert (contents / "MacOS" / info["CFBundleExecutable"]).is_file()
        assert (contents / "Resources" / info["CFBundleIconFile"]).is_file()
        # Without these, macOS ends the program as soon as it uses a camera.
        assert info["NSCameraUsageDescription"]
        assert info["NSLocalNetworkUsageDescription"]
