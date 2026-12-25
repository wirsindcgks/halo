"""The core must stay free of Qt, camera, detection and network code."""

import ast
import re
import sys
from pathlib import Path

import halo.core

NETWORK = {"asyncio", "ftplib", "http", "smtplib", "socket", "socketserver", "ssl", "urllib"}
ALLOWED = (sys.stdlib_module_names - NETWORK) | {"numpy"}


def is_allowed(name: str) -> bool:
    top, *rest = name.split(".")
    return rest[:1] == ["core"] if top == "halo" else top in ALLOWED


def forbidden_imports(core: Path) -> list[str]:
    found: list[str] = []
    for path in sorted(core.rglob("*.py")):
        # Package the file lives in, e.g. ["halo", "core", "sub"].
        package = ["halo", "core", *path.relative_to(core).parts[:-1]]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = package[: len(package) - node.level + 1] if node.level else []
                module = ".".join([*base, *([node.module] if node.module else [])])
                names = [f"{module}.{alias.name}" for alias in node.names]
            else:
                continue
            found += [f"{path.name}: {name}" for name in names if not is_allowed(name)]
    return found


def test_core_has_no_forbidden_imports() -> None:
    assert forbidden_imports(Path(halo.core.__file__).parent) == []


def test_only_the_detection_depends_on_ultralytics() -> None:
    package = Path(halo.core.__file__).parent.parent
    users = {
        path.relative_to(package).parts[0]
        for path in package.rglob("*.py")
        if re.search(r"^\s*(import|from) (ultralytics|torch)", path.read_text("utf-8"), re.M)
    }
    assert users == {"detection"}


def test_check_finds_forbidden_imports(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text(
        "import cv2\n"
        "import onnxruntime\n"
        "import socket\n"
        "import numpy as np\n"
        "from PySide6.QtCore import QObject\n"
        "from halo.ui import main_window\n"
        "from ..outputs import osc\n"
        "import math\n"
        "from halo.core import area\n"
        "from . import fades\n",
        encoding="utf-8",
    )
    assert forbidden_imports(tmp_path) == [
        "bad.py: cv2",
        "bad.py: onnxruntime",
        "bad.py: socket",
        "bad.py: PySide6.QtCore.QObject",
        "bad.py: halo.ui.main_window",
        "bad.py: halo.outputs.osc",
    ]
