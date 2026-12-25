"""The core must stay free of Qt, camera, detection and network code."""

import ast
from pathlib import Path

import halo.core

FORBIDDEN = {"PySide6", "cv2", "pythonosc", "ultralytics", "socket"}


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
            for name in names:
                parts = name.split(".")
                if parts[0] in FORBIDDEN or (parts[0] == "halo" and parts[1:2] != ["core"]):
                    found.append(f"{path.name}: {name}")
    return found


def test_core_has_no_forbidden_imports() -> None:
    assert forbidden_imports(Path(halo.core.__file__).parent) == []


def test_check_finds_forbidden_imports(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text(
        "import cv2\n"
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
        "bad.py: PySide6.QtCore.QObject",
        "bad.py: halo.ui.main_window",
        "bad.py: halo.outputs.osc",
    ]
