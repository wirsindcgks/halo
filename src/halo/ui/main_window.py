"""The main window."""

import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QFontMetrics, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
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
from halo.recording.button import RecordButton
from halo.recording.engine import RecordedEngine
from halo.recording.form import RecordingForm
from halo.recording.recorder import RecordedOutput, Recorder
from halo.recording.session import Session
from halo.tracking.tracker import Tracker
from halo.ui.calibration_view import CalibrationView
from halo.ui.guide import Guide
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.operation_view import OperationView
from halo.ui.settings_view import Page, SettingsView
from halo.ui.theme import MARGIN
from halo.ui.video_view import VideoView
from halo.ui.wash_panel import WashPanel
from halo.ui.widgets import set_property

SHOW_PERSONS = 1.0
"""How long the marks of the last detection stay in the picture, in seconds."""
REFRESH_MS = 15
"""Fast enough to show each camera frame soon after it arrives."""


def _osc_output(profiles: Mapping[str, OscProfile]) -> LightOutput:
    return OscOutput(profiles, ())


def _recordings() -> Path:
    videos = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
    return Path(videos) / "Halo"


TOOLBAR_SPACE = 4
"""Between the parts of the toolbar, as in the style sheet."""


class MainWindow(QMainWindow):
    def __init__(
        self,
        translator: Translator,
        store: ConfigStore,
        make_output: Callable[[Mapping[str, OscProfile]], LightOutput] = _osc_output,
        make_detector: Callable[[AdvancedSettings, Path], PersonDetector] = YoloDetector,
        prepare_detection: Callable[[], None] = lambda: None,
        recordings: Path | None = None,
    ) -> None:
        """`prepare_detection` runs in the thread of the detection, before there is a picture."""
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
        settings_path = store.model_directory.parent / "recording.yaml"
        self.recorder = Recorder(recordings or _recordings(), settings_path)
        self.engine: Engine = RecordedEngine(self._output, self.recorder)
        self._operation = OperationView(translator, self.engine)
        self._operation.settings_saved.connect(self._store_wash_settings)
        self._operation.card_moved.connect(self._move_card)
        self._operation.click_done.connect(self.recorder.click)
        self.cards = self._operation.layer
        self.bar = self._operation.bar
        self.video = self._operation.video
        self.guide = Guide(translator, self.video)
        self.guide.camera_clicked.connect(partial(self.open_settings, Page.CAMERA))
        self.guide.heads_clicked.connect(partial(self.open_settings, Page.HEADS))
        self.guide.calibrate_clicked.connect(self._calibrate_next)
        self._make_toolbar()
        self._pages = QStackedWidget()
        """The operation, or the settings or the calibration in its place. The toolbar stays."""
        self._pages.addWidget(self._operation)
        self.setCentralWidget(self._pages)
        self._operation.setFocus()  # Otherwise a button starts with a frame.
        self._control = ControlLoop(self.engine.update)
        self._closing = False
        self._make_detector = make_detector
        self._detected: tuple[float, list[Person]] = (0.0, [])
        self._tracker = Tracker()
        self._advanced: AdvancedSettings = self.config.advanced
        self._slow_since: float | None = None
        self._worker = DetectionWorker(
            self._load_detector, self._take_persons, self._find_missing, prepare_detection
        )
        self._calibration: CalibrationView | None = None
        self._choose_after = False
        """The calibration was started on the page for it, and leads back there."""
        self._waiting: tuple[str, bool] | None = None
        """The moving head whose calibration opens when all are released, and `_choose_after`."""
        self._settings: SettingsView | None = None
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

        self.arrange_action = QAction(icon("arrange"), self._text("menu.arrange"), self)
        self.arrange_action.setCheckable(True)
        self.arrange_action.toggled.connect(self._arrange)
        self.arrange_button = self._operation.arrange_button
        self.arrange_button.setDefaultAction(self.arrange_action)
        self.arrange_done_button = self._operation.done_button
        self._operation.arranging_done.connect(partial(self.arrange_action.setChecked, False))
        self.live_action = bar.addAction(icon("live"), self._text("menu.live"), self._show_live)
        self.source_action = bar.addAction(
            icon("camera"), self._text("menu.camera"), partial(self.open_settings, Page.CAMERA)
        )
        self.heads_action = bar.addAction(
            icon("head"), self._text("menu.heads"), partial(self.open_settings, Page.HEADS)
        )
        self.calibrate_action = bar.addAction(
            icon("calibrate"),
            self._text("menu.calibration"),
            partial(self.open_settings, Page.CALIBRATE),
        )
        pages = self.live_action, self.source_action, self.heads_action, self.calibrate_action
        for action in pages:
            action.setCheckable(True)  # The one of the current page is checked.
        space = QWidget()
        space.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(space)
        detection = QWidget()
        row = QHBoxLayout(detection)
        row.setContentsMargins(0, 0, 12, 0)
        row.addStretch()
        row.addWidget(self._operation.detection_dot)
        row.addWidget(self.detection_status)
        row.addWidget(self._operation.detection_short)
        # Room for the longest text: a toolbar hides what does not fit, but never the warning.
        self._widest = {
            False: self._text("detection.slow", rate=100),
            True: self._text("detection.short", rate=100),
        }
        self._operation.show_detection(100, is_running=True, is_slow=True, hardware="")
        bar.addWidget(detection)
        self.record_button = RecordButton(self._translator)
        self.record_button.clicked.connect(self._switch_recording)
        bar.addWidget(self.record_button)
        self.release_all_button = QPushButton(icon("released"), self._text("menu.release_all"))
        self.release_all_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.release_all_button.setMinimumHeight(44)
        self.release_all_button.setToolTip(self._text("menu.release_all_tip"))
        self.release_all_button.clicked.connect(self._release_all)
        bar.addWidget(self.release_all_button)
        self._toolbar = bar
        self._detection = detection
        self._compact: bool | None = None
        self._widths: dict[bool, int] = {}
        """What the toolbar needs, compact or with its texts."""
        self._measure_toolbar()

    def _measure_toolbar(self) -> None:
        """A toolbar hides what does not fit. "Release all" must always be there."""
        for compact in (True, False):
            self._show_compact(compact)
            self._widths[compact] = self._toolbar_width()
        self._toolbar.setMinimumWidth(self._widths[True])
        self.setMinimumWidth(self._widths[True])
        self._show_compact(self.width() < self._widths[False])
        self._arrange_toolbar()

    def _toolbar_width(self) -> int:
        """What the toolbar needs as it is now."""
        widgets = [self._toolbar.widgetForAction(a) for a in self._toolbar.actions()]
        for widget in widgets:
            widget.ensurePolished()  # Its size depends on the style sheet.
        hints = [max(w.sizeHint().width(), w.minimumWidth()) for w in widgets]
        parts = sum(hints) + TOOLBAR_SPACE * len(hints) + 2 * MARGIN
        return max(parts, self._toolbar.sizeHint().width())

    def _check_toolbar(self) -> None:
        """Only after the window has opened, the fonts of this screen are certain. Without this, the
        window could get some pixels too narrow for "Release all"."""
        if self._compact is not None and self._toolbar_width() != self._widths[self._compact]:
            self._measure_toolbar()

    def _arrange_toolbar(self) -> None:
        """At once: until Qt does it, "Release all" could be hidden for a moment."""
        layout = self._toolbar.layout()
        if layout is not None:
            layout.invalidate()
            layout.activate()

    def showEvent(self, event: QShowEvent) -> None:
        self._measure_toolbar()
        super().showEvent(event)
        QTimer.singleShot(0, self, self._check_toolbar)

    def _show_compact(self, compact: bool) -> None:
        """Without the texts of the toolbar, for a narrow window."""
        if compact == self._compact:
            return
        self._compact = compact
        style = Qt.ToolButtonStyle
        shown = style.ToolButtonIconOnly if compact else style.ToolButtonTextBesideIcon
        self._toolbar.setToolButtonStyle(shown)
        for button in self._toolbar.findChildren(QToolButton):
            set_property(button, "texted", not compact)
        self.record_button.set_compact(compact)
        self.detection_status.setHidden(compact)
        self._operation.detection_short.setHidden(not compact)
        dot = self._operation.detection_dot
        text = self._operation.detection_short if compact else self.detection_status
        for label in (dot, text):
            label.ensurePolished()
        room = QFontMetrics(text.font()).horizontalAdvance(self._widest[compact])
        self._detection.setFixedWidth(dot.sizeHint().width() + room + 28)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        compact = self.width() < self._widths[False]
        if compact != self._compact:
            self._show_compact(compact)
            self._arrange_toolbar()

    @property
    def config(self) -> Config:
        return self._store.config

    def change_config(self, config: Config) -> bool:
        """Use the new configuration and save it. Asks before it replaces a broken file.
        Returns whether it is saved."""
        self._store.config = config
        self._apply_config()
        try:
            try:
                self._store.save()
            except BrokenFileError as error:
                question = self._text("config.overwrite_broken", problem=str(error))
                answer = QMessageBox.question(self, self._text("main.title"), question)
                if answer != QMessageBox.StandardButton.Yes:
                    return False
                self._store.save(overwrite_broken=True)
        except OSError as error:
            self.show_notice(self._text("config.not_saved", problem=str(error)))
            return False
        return True

    def refresh(self) -> None:
        """Show the newest picture and the state of the camera."""
        if self._closing and self.engine.all_released:
            self.close()
            return
        if self._waiting is not None and self.engine.all_released:
            self._open_calibration(*self._waiting)
        done = (
            self._reader is not None,
            bool(self.config.heads),
            any(not self.engine.status(head.name).problem for head in self.config.heads),
        )
        self._operation.needs_setup = not all(done)
        self._operation.refresh()
        self._show_current()
        self._lock_setup(not self.engine.all_released)
        self.release_all_button.setEnabled(
            any(self.engine.status(head.name).engaged for head in self.config.heads)
            or self._calibration is not None
            or self._waiting is not None
        )
        self._show_detection()
        self._show_recording()
        views: list[VideoView] = [self.video]
        if self._calibration is not None:
            views.append(self._calibration.view)
        for view in views:
            view.show_frame(None if self._reader is None else self._reader.latest)
            view.show_message(self._camera_message())
        heads = self.config.heads
        names = self._text("guide.heads", count=len(heads)) if len(heads) > 1 else ""
        self.guide.show_progress(
            done,
            (
                self._text(f"source.{self.config.video.kind}"),
                names or "".join(head.name for head in heads),
                "",
            ),
        )
        self.video.show_dimmed(not all(done))
        if self.guide.isVisible():
            self.video.show_message("")  # The guide says what is missing.

    def _show_current(self) -> None:
        """Highlight the button of the current page. A click changes it only for a moment."""
        page = None if self._settings is None else self._settings.page
        in_calibration = self._calibration is not None
        self.live_action.setChecked(page is None and not in_calibration)
        self.source_action.setChecked(page is Page.CAMERA)
        self.heads_action.setChecked(page in (Page.HEADS, Page.HEAD, Page.ADDRESSES))
        self.calibrate_action.setChecked(in_calibration or page is Page.CALIBRATE)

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
        if self._settings is not None:
            self._settings.set_locked(locked)
        self.heads_action.setEnabled(not locked)
        self.heads_action.setToolTip(self._text("menu.locked" if locked else "menu.heads"))

    def closeEvent(self, event: QCloseEvent) -> None:
        """Release all moving heads first; `refresh` closes the window when that is done."""
        if not self._leave_page():
            event.ignore()
            return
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
        self.recorder.close()
        self._output.close()
        super().closeEvent(event)

    def _apply_config(self) -> None:
        """Bring the running parts in line with the configuration."""
        self.recorder.change_config(self.config)
        # The engine first: it still releases moving heads that are gone.
        self.engine.set_heads(self.config.heads)
        self._output.set_heads(self.config.heads)
        self._operation.set_heads(self.config.heads, self._profiles)
        self.calibrate_action.setEnabled(bool(self.config.heads))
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
        open_input = self.recorder.watch(lambda: OpenCvInput(source))
        self._reader = None if no_camera else FrameReader(open_input, is_live)
        self._worker.set_reader(self._reader)
        self._detected = (0.0, [])
        self._tracker = Tracker()

    def _load_detector(self) -> PersonDetector:
        """Runs in the thread of the worker."""
        return self._make_detector(self._advanced, self._store.model_directory)

    def _find_missing(self, found: list[Detection], now: float) -> list[Detection]:
        """Runs in the thread of the worker."""
        places = self._tracker.missing(found, now)
        self.recorder.look_closer(now, found, places)
        return places

    def _take_persons(self, frame: Frame, found: list[Detection]) -> None:
        """Runs in the thread of the worker."""
        # A person who comes back within the loss time must keep the number.
        self._tracker.keep_lost = self._advanced.loss_time + 1
        persons = self._tracker.update(found, frame.timestamp)
        self._detected = (frame.timestamp, persons)
        self.engine.see(persons, frame.timestamp)
        self.recorder.take_detection(frame.timestamp, found, persons)

    def _switch_recording(self) -> None:
        if self.recorder.is_recording:
            self.recorder.stop()
        else:
            self.recorder.start()
        self._show_recording()

    def _show_recording(self) -> None:
        detector = self._worker.detector
        self.recorder.observe(
            camera="none" if self._reader is None else self._reader.state.name.lower(),
            detection={
                "state": self._worker.state.name.lower(),
                "hardware": "" if detector is None else detector.hardware,
                "fallback": "" if detector is None else detector.fallback,
                "problem": self._worker.problem,
            },
        )
        is_recording = self.recorder.is_recording
        self.record_button.show_elapsed(self.recorder.elapsed if is_recording else None)
        failed = self.recorder.take_failed()
        if failed is not None:
            self._show_failed_recording(failed)

    def _show_failed_recording(self, session: Session) -> None:
        """Unlike other notices, this one can come in the middle of a service."""
        text = self._text(
            f"record.{session.problem}",
            problem=session.detail,
            limit=f"{self.recorder.min_free_gb:g}",
            folder=self.recorder.folder,
        )
        box = QMessageBox(QMessageBox.Icon.Warning, self._text("main.title"), text, parent=self)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setModal(False)
        box.show()

    @property
    def detection_message(self) -> str:
        return self._operation.message.text()

    @property
    def wash_panel(self) -> WashPanel | None:
        return self._operation.panel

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

    def open_settings(self, page: Page) -> None:
        """In the place of the picture. The moving heads are locked until all are released."""
        if self._settings is not None:
            self._settings.go(page)
            return
        self._leave_page()
        self.arrange_action.setChecked(False)
        locked = not self.engine.all_released
        view = SettingsView(self._translator, self.config, self._profiles, page, locked=locked)
        view.camera_saved.connect(self._change_camera)
        view.heads_changed.connect(self._change_heads)
        view.calibrate_wanted.connect(partial(self._start_calibration, choose_after=True))
        view.closed.connect(self._close_settings)
        view.open_wanted.connect(self._open)
        view.save_as_wanted.connect(self._save_as)
        form = RecordingForm(self._translator, self.recorder.min_free_gb, self.recorder.folder)
        form.changed.connect(self.recorder.change_limit)
        view.add_to_camera_page(form)
        self._settings = view
        self._show_page(view)

    def _show_live(self) -> None:
        if self._settings is not None or self._calibration is not None:
            self._leave_page()

    def _show_page(self, page: QWidget) -> None:
        self._pages.addWidget(page)
        self._pages.setCurrentWidget(page)
        page.setFocus()

    def _remove_page(self, page: QWidget) -> None:
        """Back to the operation."""
        self._pages.setCurrentWidget(self._operation)
        self._pages.removeWidget(page)
        page.deleteLater()
        self._operation.setFocus()

    def _close_settings(self) -> None:
        if self._settings is not None:
            view, self._settings = self._settings, None
            self._remove_page(view)

    def _leave_page(self) -> bool:
        """Returns `False` when the operator wants to stay there because of values that
        cannot be used."""
        self._choose_after = False
        self._wait_for_release(None)
        if self._calibration is not None:
            self._calibration.finish()
        return self._settings is None or self._settings.leave()

    def _arrange(self, on: bool) -> None:
        if on:
            self._wait_for_release(None)
        self._operation.set_arranging(on)

    def _release_all(self) -> None:
        self._wait_for_release(None)
        # The calibration moves the wash itself, without the engine.
        if self._calibration is not None:
            self._calibration.finish()
        self._operation.release_all()

    def _start_calibration(self, name: str, choose_after: bool = False) -> None:
        """Release all moving heads first; `refresh` opens the calibration when that is done."""
        # Open settings would later overwrite the new points.
        if not self._leave_page():
            return
        self._operation.release_all()
        if self.engine.all_released:
            self._open_calibration(name, choose_after)
        else:
            self.arrange_action.setChecked(False)
            self._wait_for_release((name, choose_after))
            self.refresh()

    def _open_calibration(self, name: str, choose_after: bool) -> None:
        self._wait_for_release(None)
        self.calibrate(name)
        self._choose_after = choose_after

    def _wait_for_release(self, waiting: tuple[str, bool] | None) -> None:
        self._waiting = waiting
        self._operation.set_waiting(None if waiting is None else waiting[0])

    def _change_camera(self, video: VideoSource, advanced: AdvancedSettings) -> None:
        self.change_config(replace(self.config, video=video, advanced=advanced))

    def calibrate(self, name: str) -> CalibrationView:
        """Open the calibration mode for the moving head, in the place of the operation.
        All moving heads must be released."""
        self.arrange_action.setChecked(False)
        [head] = [head for head in self.config.heads if head.name == name]
        colour = self._operation.layer.colours[name]
        output = RecordedOutput(self._output, self.recorder)
        view = CalibrationView(self._translator, head, output, colour)
        view.changed.connect(self._change_calibration)
        view.closed.connect(self._end_calibration)
        self._calibration = view
        self._show_page(view)
        self.refresh()
        return view

    def _calibrate_next(self) -> None:
        """Calibrate the first moving head that needs it."""
        for head in self.config.heads:
            if self.engine.status(head.name).problem:
                self._start_calibration(head.name)
                return

    def _move_card(self, name: str, place: tuple[float, float]) -> None:
        [head] = [head for head in self.config.heads if head.name == name]
        self._change_head(replace(head, card=place))

    def _store_wash_settings(self, name: str) -> None:
        [head] = [head for head in self.config.heads if head.name == name]
        self._change_head(replace(head, settings=self.engine.settings(name)))

    def _end_calibration(self) -> None:
        if self._calibration is None:
            return
        view, self._calibration = self._calibration, None
        self._remove_page(view)
        if self._choose_after:
            self.open_settings(Page.CALIBRATE)

    def _change_calibration(self, head: MovingHead) -> None:
        if self._change_head(head) and self._calibration is not None:
            self._calibration.show_saved()

    def _change_head(self, head: MovingHead) -> bool:
        heads = tuple(head if old.name == head.name else old for old in self.config.heads)
        return self._change_heads(heads)

    def _change_heads(self, heads: tuple[MovingHead, ...]) -> bool:
        return self.change_config(replace(self.config, heads=heads))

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
        self._close_settings()  # They show the old configuration.
        self.open_settings(Page.CAMERA)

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
