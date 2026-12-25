"""Shows the OSC messages it receives, to test the output without lighting software.

Start: `python -m halo.tools.osc_monitor --port 21600`
"""

import argparse
import socket
import sys
import time
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from PySide6.QtCore import QLocale, Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QHeaderView,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
)
from pythonosc.osc_packet import OscPacket, ParseError

from halo.ui.i18n import Translator, choose_language
from halo.ui.theme import apply_theme

LOG_LINES = 5000


@dataclass(frozen=True)
class Message:
    address: str
    values: tuple[object, ...]


class OscReceiver:
    """Receives by UDP on all network interfaces. Port 0 chooses a free port."""

    def __init__(self, port: int) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._socket.bind(("", port))
        except OSError:
            self._socket.close()
            raise
        self._socket.setblocking(False)
        self.port: int = self._socket.getsockname()[1]

    def receive(self) -> list[Message]:
        """Return what has arrived since the last call, without waiting."""
        messages: list[Message] = []
        while True:
            try:
                data = self._socket.recv(65535)
            except OSError:
                return messages
            try:
                found = [timed.message for timed in OscPacket(data).messages]
                messages += [Message(m.address, tuple(m.params)) for m in found]
            except ParseError:
                messages.append(Message("?", (data,)))

    def close(self) -> None:
        self._socket.close()


class RateCounter:
    """Messages per second for each address."""

    def __init__(self) -> None:
        self._times: dict[str, deque[float]] = {}

    def add(self, address: str, now: float) -> None:
        self._times.setdefault(address, deque()).append(now)

    def rate(self, address: str, now: float) -> int:
        times = self._times[address]
        while times and times[0] <= now - 1:
            times.popleft()
        return len(times)


class MonitorWindow(QMainWindow):
    def __init__(self, translator: Translator, receiver: OscReceiver) -> None:
        super().__init__()
        self._receiver = receiver
        self._rates = RateCounter()
        self._rows: dict[str, int] = {}
        self._counts: dict[str, int] = {}
        self.setWindowTitle(translator.text("monitor.title", port=receiver.port))
        self.resize(900, 700)

        columns = ("address", "values", "count", "rate")
        self._table = QTableWidget(0, len(columns))
        self._table.setHorizontalHeaderLabels([translator.text(f"monitor.{c}") for c in columns])
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().hide()
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(LOG_LINES)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self._table)
        splitter.addWidget(self.log)
        self.setCentralWidget(splitter)

        receive = QTimer(self)
        receive.timeout.connect(self._receive)
        receive.start(20)
        rates = QTimer(self)
        rates.timeout.connect(self._show_rates)
        rates.start(250)

    def cell(self, row: int, column: int) -> str:
        item = self._table.item(row, column)
        return item.text() if item is not None else ""

    def closeEvent(self, event: QCloseEvent) -> None:
        self._receiver.close()
        super().closeEvent(event)

    def _receive(self) -> None:
        messages = self._receiver.receive()
        if not messages:
            return
        time_text = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        now = time.perf_counter()
        lines: list[str] = []
        for message in messages:
            address = message.address
            values = " ".join(_text(value) for value in message.values)
            lines.append(f"{time_text}  {address}  {values}")
            self._rates.add(address, now)
            if address not in self._rows:
                self._add_row(address)
            self._counts[address] += 1
            self._set(address, 1, values)
            self._set(address, 2, str(self._counts[address]))
        self.log.appendPlainText("\n".join(lines))
        self._show_rates()

    def _add_row(self, address: str) -> None:
        row = self._table.rowCount()
        self._table.insertRow(row)
        for column in range(4):
            self._table.setItem(row, column, QTableWidgetItem())
        self._rows[address] = row
        self._counts[address] = 0
        self._set(address, 0, address)

    def _show_rates(self) -> None:
        now = time.perf_counter()
        for address in self._rows:
            self._set(address, 3, str(self._rates.rate(address, now)))

    def _set(self, address: str, column: int, text: str) -> None:
        item = self._table.item(self._rows[address], column)
        if item is not None:
            item.setText(text)


def _text(value: object) -> str:
    return f"{value:.6g}" if isinstance(value, float) else str(value)


def parse_arguments(arguments: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Shows the OSC messages it receives.")
    parser.add_argument("--port", type=int, default=21600, help="UDP port (default: 21600)")
    return parser.parse_args(arguments)


def main() -> int:
    arguments = parse_arguments(sys.argv[1:])
    app = QApplication(sys.argv)
    apply_theme(app)
    translator = Translator(choose_language(QLocale.system().uiLanguages()))
    try:
        receiver = OscReceiver(arguments.port)
    except (OSError, OverflowError) as error:
        text = translator.text("monitor.port_used", port=arguments.port, problem=str(error))
        QMessageBox.critical(None, translator.text("monitor.name"), text)
        return 1
    window = MonitorWindow(translator, receiver)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
