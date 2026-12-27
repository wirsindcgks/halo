"""The main window."""

import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QToolBar,
    QToolButton,
    QWidget,
)

from halo.config.model import Config
from halo.config.schema import ConfigError
from halo.config.store import BrokenFileError, ConfigStore
from halo.core.devices import MovingHead
from halo.core.engine import ControlLoop, Engine
from halo.core.interfaces import Detection, Frame, LightOutput, Person, PersonDetector
from halo.core.settings import AdvancedSettings, SourceKind, VideoSource
from halo.detection.worker import DetectionWorker, WorkerState
from halo.detection.yolo import YoloDetector
from halo.inputs.opencv import OpenCvInput
from halo.inputs.reader import FrameReader, ReaderState
from halo.outputs.osc import OscOutput
from halo.outputs.profile import OscProfile, load_profiles
from halo.tracking.tracker import Tracker
from halo.ui.advanced_dialog import AdvancedDialog
from halo.ui.calibration_window import CalibrationWindow
from halo.ui.guide import Guide
from halo.ui.heads_dialog import HeadsDialog
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.operation_view import OperationView
from halo.ui.source_dialog import SourceDialog
from halo.ui.video_view import VideoView
from halo.ui.wash_dialog import WashDialog

SHOW_PERSONS = 1.0
"""How long the marks of the last detection stay in the picture, in seconds."""
REFRESH_MS = 15
"""Fast enough to show each camera frame soon after it arrives."""


def _osc_output(profiles: Mapping[str, OscProfile]) -> LightOutput:
    return OscOutput(profiles, ())


class MainWindow(QMainWindow):
    def __init__(
        self,
        translator: Translator,
        store: ConfigStore,
        make_output: Callable[[Mapping[str, OscProfile]], LightOutput] = _osc_output,
        make_detector: Callable[[AdvancedSettings, Path], PersonDetector] = YoloDetector,
    ) -> None:
        super().__init__()
        self._translator = translator
        self._text = translator.text
        self._store = store
        self.setWindowTitle(self._text("main.title"))
        self.resize(1280, 720)
        self._source = VideoSource()
        self._reader: FrameReader | None = None

        notices: list[str] = []
        problem = store.open_last()
        if problem is not None:
            notices.append(self._text("config.broken_at_start", problem=problem))
        self._profiles, problems = load_profiles(store.profile_directory)
        if problems:
            notices.append(self._text("config.broken_profiles", problem="\n".join(problems)))
        if notices:
            self.show_notice("\n\n".join(notices))
        self._output = make_output(self._profiles)
        self.engine = Engine(self._output)
        self._operation = OperationView(translator, self.engine)
        self._operation.settings_wanted.connect(self._show_wash_settings)
        self._operation.brightness_changed.connect(self._show_brightness)
        self.wash_dialog: WashDialog | None = None
        self._wash_name = ""
        self._operation.card_moved.connect(self._move_card)
        self.cards = self._operation.layer
        self.bar = self._operation.bar
        self.video = self._operation.video
        self.guide = Guide(translator, self.video)
        self.guide.camera_clicked.connect(self._choose_source)
        self.guide.heads_clicked.connect(self._edit_heads)
        self.guide.calibrate_clicked.connect(self._calibrate_next)
        self._make_toolbar()
        self.setCentralWidget(self._operation)
        self._control = ControlLoop(self.engine.update)
        self._closing = False
        self._make_detector = make_detector
        self._detected: tuple[float, list[Person]] = (0.0, [])
        self._tracker = Tracker()
        self._advanced: AdvancedSettings = self.config.advanced
        self._slow_since: float | None = None
        self._worker = DetectionWorker(self._load_detector, self._take_persons)
        self._calibration: CalibrationWindow | None = None
        self._apply_config()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(REFRESH_MS)
        self.refresh()

    def _make_toolbar(self) -> None:
        bar = QToolBar()
        bar.setMovable(False)
        bar.setIconSize(QSize(20, 20))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(bar)
        # Its context menu could hide the toolbar for good.
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        menu = QMenu(self)
        self._locked_note = menu.addAction(self._text("menu.locked"))
        self._locked_note.setEnabled(False)
        self.open_action = menu.addAction(icon("folder"), self._text("menu.open"), self._open)
        self.save_as_action = menu.addAction(
            icon("save"), self._text("menu.save_as"), self._save_as
        )
        menu.addSeparator()
        self.arrange_action = menu.addAction(icon("arrange"), self._text("menu.arrange"))
        self.arrange_action.setCheckable(True)
        self.arrange_action.toggled.connect(self._operation.set_arranging)
        self.arrange_done_button = self._operation.done_button
        self._operation.arranging_done.connect(partial(self.arrange_action.setChecked, False))
        menu.addAction(icon("settings"), self._text("menu.advanced"), self._edit_advanced)
        self.calibration_menu = QMenu(self)

        def add_menu(shape: str, text: str, menu: QMenu) -> QToolButton:
            button = QToolButton()
            button.setIcon(icon(shape))
            button.setText(text)
            button.setToolTip(text)
            button.setAccessibleName(text)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setMenu(menu)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            bar.addWidget(button)
            return button

        button = add_menu("menu", self._text("menu.main"), menu)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.source_action = bar.addAction(
            icon("camera"), self._text("menu.camera"), self._choose_source
        )
        self.heads_action = bar.addAction(icon("head"), self._text("menu.heads"), self._edit_heads)
        self._calibrate_button = add_menu(
            "calibrate", self._text("menu.calibration"), self.calibration_menu
        )
        space = QWidget()
        space.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(space)
        self.release_all_button = QPushButton(icon("released"), self._text("menu.release_all"))
        self.release_all_button.setMinimumHeight(44)
        self.release_all_button.setToolTip(self._text("menu.release_all_tip"))
        self.release_all_button.clicked.connect(self._operation.release_all)
        bar.addWidget(self.release_all_button)
        # A toolbar hides what does not fit. "Release all" must always be there.
        bar.setMinimumWidth(bar.sizeHint().width())

    @property
    def config(self) -> Config:
        return self._store.config

    def change_config(self, config: Config) -> None:
        """Use the new configuration and save it. Asks before it replaces a broken file."""
        self._store.config = config
        self._apply_config()
        try:
            try:
                self._store.save()
            except BrokenFileError as error:
                question = self._text("config.overwrite_broken", problem=str(error))
                answer = QMessageBox.question(self, self._text("main.title"), question)
                if answer == QMessageBox.StandardButton.Yes:
                    self._store.save(overwrite_broken=True)
        except OSError as error:
            self.show_notice(self._text("config.not_saved", problem=str(error)))

    def refresh(self) -> None:
        """Show the newest picture and the state of the camera."""
        if self._closing and self.engine.all_released:
            self.close()
            return
        self._operation.refresh()
        self._lock_setup(not self.engine.all_released)
        self.release_all_button.setEnabled(
            any(self.engine.status(head.name).engaged for head in self.config.heads)
        )
        self._show_detection()
        views: list[VideoView] = [self.video]
        if self._calibration is not None:
            views.append(self._calibration.view)
        for view in views:
            view.show_frame(None if self._reader is None else self._reader.latest)
            view.show_message(self._camera_message())
        usable = any(not self.engine.status(head.name).problem for head in self.config.heads)
        self.guide.show_progress(self._reader is not None, bool(self.config.heads), usable)
        if self.guide.isVisible():
            self.video.show_message("")  # The guide says what is missing.

    def _camera_message(self) -> str:
        address = self._source.shown_address
        match None if self._reader is None else self._reader.state:
            case None:
                return self._text("main.no_camera")
            case ReaderState.OPENING:
                return self._text("main.opening", address=address)
            case ReaderState.FAILED:
                return self._text("main.camera_failed", address=address)
            case ReaderState.FROZEN:
                return self._text("main.camera_frozen")
            case ReaderState.LIVE | ReaderState.ENDED:
                return ""

    def _lock_setup(self, locked: bool) -> None:
        """Moving heads must not change while Halo controls them."""
        self._locked_note.setVisible(locked)
        self.open_action.setEnabled(not locked)
        self.heads_action.setEnabled(not locked)
        can_calibrate = not locked and bool(self.config.heads)
        self.calibration_menu.setEnabled(can_calibrate)
        self._calibrate_button.setEnabled(can_calibrate)
        note = self._text("menu.locked")
        self.heads_action.setToolTip(note if locked else self._text("menu.heads"))
        self._calibrate_button.setToolTip(note if locked else self._text("menu.calibration"))

    def closeEvent(self, event: QCloseEvent) -> None:
        """Release all moving heads first; `refresh` closes the window when that is done."""
        self.engine.disengage_all()
        if not self.engine.all_released:
            self._closing = True
            self.setEnabled(False)
            event.ignore()
            return
        self._timer.stop()
        self._control.close()
        if self._reader is not None:
            self._reader.close()
        self._worker.close()
        self._output.close()
        super().closeEvent(event)

    def _apply_config(self) -> None:
        """Bring the running parts in line with the configuration."""
        # The engine first: it still releases moving heads that are gone.
        self.engine.set_heads(self.config.heads)
        self._output.set_heads(self.config.heads)
        self._operation.set_heads(self.config.heads, self._profiles)
        self.calibration_menu.clear()
        for head in self.config.heads:
            action = self.calibration_menu.addAction(f"{head.name}…")
            action.triggered.connect(partial(self.calibrate, head.name))
        self.engine.set_advanced(self.config.advanced)
        old, self._advanced = self._advanced, self.config.advanced
        new = self._advanced
        if (old.model, old.resolution, old.acceleration) != (
            *(new.model, new.resolution, new.acceleration),
        ):
            self._worker.set_detector(partial(self._load_detector))
        source = self.config.video
        if source == self._source:
            return
        self._source = source
        if self._reader is not None:
            self._reader.close()
        no_camera = source.kind is SourceKind.NONE
        is_live = source.kind is not SourceKind.FILE
        self._reader = None if no_camera else FrameReader(lambda: OpenCvInput(source), is_live)
        self._worker.set_reader(self._reader)
        self._detected = (0.0, [])
        self._tracker = Tracker()

    def _load_detector(self) -> PersonDetector:
        """Runs in the thread of the worker."""
        return self._make_detector(self._advanced, self._store.model_directory)

    def _take_persons(self, frame: Frame, found: list[Detection]) -> None:
        """Runs in the thread of the worker."""
        # A person who comes back within the loss time must keep the number.
        self._tracker.keep_lost = self._advanced.loss_time + 1
        persons = self._tracker.update(found, frame.timestamp)
        self._detected = (frame.timestamp, persons)
        self.engine.see(persons, frame.timestamp)

    @property
    def detection_message(self) -> str:
        return self._operation.message.text()

    @property
    def detection_status(self) -> QLabel:
        return self._operation.detection_status

    def _show_detection(self) -> None:
        timestamp, persons = self._detected
        is_fresh = time.perf_counter() - timestamp < SHOW_PERSONS
        self.video.show_persons(persons if is_fresh and self._reader is not None else [])
        text = ""
        detector = self._worker.detector
        if self._reader is not None:
            if self._worker.state is WorkerState.LOADING:
                text = self._text("detection.loading")
            elif self._worker.state is WorkerState.FAILED:
                text = self._text("detection.failed", problem=self._worker.problem)
            elif detector is not None and detector.fallback:
                text = self._text("detection.fallback", problem=detector.fallback)
        is_live = self._reader is not None and self._reader.state is ReaderState.LIVE
        is_running = is_live and self._worker.state is WorkerState.RUNNING
        rate = self._worker.rate
        # Right after the start there is no full second to count yet.
        self._slow_since = (
            (self._slow_since or time.perf_counter())
            if is_running and rate < self._advanced.min_rate
            else None
        )
        is_slow = self._slow_since is not None and time.perf_counter() - self._slow_since > 1
        hardware = detector.hardware if is_running and detector is not None else ""
        self._operation.show_detection(rate, is_running and rate > 0, is_slow, hardware)
        self._operation.message.setText(text)
        self._operation.message.setVisible(bool(text))

    def _choose_source(self) -> None:
        dialog = SourceDialog(self._translator, self.config.video, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.change_config(replace(self.config, video=dialog.source()))
        dialog.deleteLater()

    def _edit_advanced(self) -> None:
        dialog = AdvancedDialog(self._translator, self.config.advanced, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.change_config(replace(self.config, advanced=dialog.settings()))
        dialog.deleteLater()

    def _edit_heads(self) -> None:
        dialog = HeadsDialog(self._translator, self._profiles, self.config.heads, self)
        dialog.changed.connect(self._change_heads)
        dialog.exec()
        dialog.deleteLater()

    def calibrate(self, name: str) -> CalibrationWindow:
        """Open the calibration mode for the moving head. It blocks the main window."""
        [head] = [head for head in self.config.heads if head.name == name]
        window = CalibrationWindow(self._translator, head, self._output, self)
        window.changed.connect(self._change_head)
        window.finished.connect(self._end_calibration)
        self._calibration = window
        window.open()
        self.refresh()
        return window

    def _calibrate_next(self) -> None:
        """Calibrate the first moving head that needs it."""
        for head in self.config.heads:
            if self.engine.status(head.name).problem:
                self.calibrate(head.name)
                return

    def _move_card(self, name: str, place: tuple[float, float]) -> None:
        [head] = [head for head in self.config.heads if head.name == name]
        self._change_head(replace(head, card=place))

    def _show_wash_settings(self, name: str) -> None:
        """Does not block the main window, so that the operation can go on."""
        if self.wash_dialog is not None:
            self.wash_dialog.close()
            self.wash_dialog.deleteLater()
        [head] = [head for head in self.config.heads if head.name == name]
        settings = self.engine.settings(name)
        dialog = WashDialog(self._translator, name, settings, self, calculated=head.is_timed)
        dialog.changed.connect(partial(self.engine.change_settings, name))
        dialog.save_clicked.connect(partial(self._store_wash_settings, name))
        self.wash_dialog = dialog
        self._wash_name = name
        dialog.show()

    def _show_brightness(self, name: str, value: float) -> None:
        """The open settings menu reports all its values, so it must have the current one."""
        if self.wash_dialog is not None and self._wash_name == name:
            self.wash_dialog.max_brightness.setValue(value * 100)

    def _store_wash_settings(self, name: str) -> None:
        [head] = [head for head in self.config.heads if head.name == name]
        self._change_head(replace(head, settings=self.engine.settings(name)))

    def _end_calibration(self) -> None:
        if self._calibration is not None:
            self._calibration.deleteLater()
        self._calibration = None

    def _change_head(self, head: MovingHead) -> None:
        heads = tuple(head if old.name == head.name else old for old in self.config.heads)
        self._change_heads(heads)

    def _change_heads(self, heads: tuple[MovingHead, ...]) -> None:
        self.change_config(replace(self.config, heads=heads))

    def show_notice(self, text: str) -> None:
        """Show a message without stopping the program."""
        box = QMessageBox(self)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(self._text("main.title"))
        box.setText(text)
        box.open()

    def _open(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, self._text("menu.open"), str(self._store.path.parent), self._filter()
        )
        if not name:
            return
        try:
            self._store.open(Path(name))
        except (ConfigError, OSError) as error:
            self.show_notice(self._text("config.not_opened", problem=str(error)))
            return
        self._apply_config()

    def _save_as(self) -> None:
        name, _ = QFileDialog.getSaveFileName(
            self, self._text("menu.save_as"), str(self._store.path), self._filter()
        )
        if not name:
            return
        path = Path(name)
        if not path.suffix:
            path = path.with_suffix(".yaml")
        try:
            self._store.save_as(path)
        except OSError as error:
            self.show_notice(self._text("config.not_saved", problem=str(error)))

    def _filter(self) -> str:
        return f"{self._text('config.files')} (*.yaml *.yml)"
