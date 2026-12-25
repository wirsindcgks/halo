"""Shows a simulated stage, to test Halo without a camera, Lightkey and moving heads.

Start: `python -m halo.tools.stage`
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QLocale
from PySide6.QtWidgets import QApplication, QMessageBox

from halo.tools.osc_monitor import OscReceiver
from halo.tools.stage.configuration import halo_configuration, write_configuration
from halo.tools.stage.geometry import CAMERA_DISTANCE, TRUSS_HEIGHT, Camera
from halo.tools.stage.renderer import use_opengl
from halo.tools.stage.rtsp import PORT, RtspServer
from halo.tools.stage.window import StageWindow
from halo.ui.i18n import Translator, choose_language
from halo.ui.theme import apply_theme


def parse_arguments(arguments: Sequence[str]) -> tuple[argparse.Namespace, Camera]:
    parser = argparse.ArgumentParser(description="Shows a simulated stage to test Halo.")
    add = parser.add_argument
    add("--osc-port", type=int, default=21600, help="UDP port for Halo's messages (21600)")
    add("--rtsp-port", type=int, default=PORT, help=f"TCP port of the camera ({PORT})")
    add("--camera-distance", type=float, default=CAMERA_DISTANCE, metavar="METERS",
        help=f"from the camera to the front edge of the stage ({CAMERA_DISTANCE})")  # fmt: skip
    add("--camera-height", type=float, default=TRUSS_HEIGHT, metavar="METERS",
        help=f"of the camera above the floor of the hall ({TRUSS_HEIGHT})")  # fmt: skip
    add("--write-config", type=Path, metavar="FILE",
        help="write the configuration for Halo that fits these options, and end")  # fmt: skip
    parsed = parser.parse_args(arguments)
    try:
        return parsed, Camera(parsed.camera_distance, parsed.camera_height)
    except ValueError as error:
        parser.error(str(error))


def main() -> int:
    arguments, camera = parse_arguments(sys.argv[1:])
    if arguments.write_config is not None:
        write_configuration(halo_configuration(camera, arguments.rtsp_port), arguments.write_config)
        return 0
    use_opengl()
    app = QApplication(sys.argv)
    apply_theme(app)
    translator = Translator(choose_language(QLocale.system().uiLanguages()))
    port = arguments.osc_port
    try:
        receiver = OscReceiver(port)
        port = arguments.rtsp_port
        server = RtspServer(port)
    except (OSError, OverflowError) as error:
        text = translator.text("stage.port_used", port=port, problem=str(error))
        QMessageBox.critical(None, translator.text("stage.title"), text)
        return 1
    window = StageWindow(translator, receiver, server, camera)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
