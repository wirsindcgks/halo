import os
from collections.abc import Iterator
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from operation import Make, Operator  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from halo.core.devices import MovingHead  # noqa: E402


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


@pytest.fixture
def make(qapp: QApplication, tmp_path: Path) -> Iterator[Make]:
    operators: list[Operator] = []

    def create(*heads: MovingHead) -> Operator:
        operators.append(Operator(tmp_path, *heads))
        return operators[-1]

    yield create
    for operator in operators:
        operator.window.engine.disengage_all()
        operator.wait_for(lambda o=operator: o.window.engine.all_released)
        operator.window.close()
