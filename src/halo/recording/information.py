"""What is stored once at the start of a recording."""

import platform
import re
import subprocess
from dataclasses import replace
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import cv2

import halo
from halo.config.model import Config
from halo.core.settings import SourceKind, VideoSource


def without_login(source: VideoSource) -> VideoSource:
    """Only the host of a network address is kept. `shown_address` is not enough here: some cameras
    expect the password behind the host, and one that contains a slash would stay."""
    found = re.match(r"(\w+://)(.*)", source.address, re.DOTALL)
    if found is None:
        # An RTSP address without its beginning can still have a password.
        return replace(source, address="") if source.kind is SourceKind.RTSP else source
    scheme, rest = found.groups()
    host = re.split(r"[/?#]", rest.rpartition("@")[2])[0]
    return replace(source, address=scheme + host)


def safe_config(config: Config) -> Config:
    return replace(config, video=without_login(config.video))


def describe_system() -> dict[str, object]:
    """Takes a moment, because it asks Git."""
    try:
        number = version("halo")
    except PackageNotFoundError:
        number = ""
    return {
        "halo": number,
        "commit": _commit(),
        "system": platform.platform(),
        "processor": platform.processor(),
        "opencv": cv2.__version__,
    }


def _commit() -> str:
    """The commit, with `-dirty` when files were changed. Empty when Halo came without Git."""
    root = Path(halo.__file__).parents[2]
    if not (root / ".git").exists():
        return ""
    command = ["git", "describe", "--always", "--dirty", "--exclude=*", "--abbrev=40"]
    try:
        done = subprocess.run(
            command,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip()
