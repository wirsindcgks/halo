"""Writes the shortcut Halo.lnk next to Halo.bat, which runs this at every start.

A shortcut contains absolute paths, so it cannot be part of the repository. PowerShell could write
it in one line, but not on computers with Smart App Control.
"""

import ctypes
import sys
from pathlib import Path
from uuid import UUID

FOLDER = Path(__file__).parents[3]
ICON = Path(__file__).parent.parent / "ui" / "images" / "app.ico"

_SHELL_LINK = "00021401-0000-0000-C000-000000000046"
_I_SHELL_LINK = "000214F9-0000-0000-C000-000000000046"
_I_PERSIST_FILE = "0000010B-0000-0000-C000-000000000046"
_IN_THIS_PROCESS = 1


def write(link: Path, target: Path, icon: Path) -> None:
    """Let the shortcut `link` open `target`. Replaces an existing one."""
    if sys.platform != "win32":
        raise OSError("Only Windows has shortcuts.")

    text, number, pointer = ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p

    def call(
        thing: ctypes.c_void_p, position: int, kinds: tuple[type, ...], *values: object
    ) -> None:
        """Call the method at `position` of an object of Windows. Raises OSError if it fails."""
        ctypes.WINFUNCTYPE(ctypes.HRESULT, *kinds)(position, "method")(thing, *values)

    def release(thing: ctypes.c_void_p) -> None:
        ctypes.WINFUNCTYPE(ctypes.c_ulong)(2, "Release")(thing)

    ole32 = ctypes.OleDLL("ole32")
    ole32.CoInitialize(None)
    try:
        shell_link, file = pointer(), pointer()
        ole32.CoCreateInstance(
            UUID(_SHELL_LINK).bytes_le,
            None,
            _IN_THIS_PROCESS,
            UUID(_I_SHELL_LINK).bytes_le,
            ctypes.byref(shell_link),
        )
        try:
            call(shell_link, 20, (text,), str(target))  # SetPath
            call(shell_link, 9, (text,), str(target.parent))  # SetWorkingDirectory
            call(shell_link, 17, (text, number), str(icon), 0)  # SetIconLocation
            interface = UUID(_I_PERSIST_FILE).bytes_le
            call(shell_link, 0, (ctypes.c_char_p, pointer), interface, ctypes.byref(file))
            try:
                call(file, 6, (text, number), str(link), 1)  # Save
            finally:
                release(file)
        finally:
            release(shell_link)
    finally:
        ole32.CoUninitialize()


if __name__ == "__main__":
    write(FOLDER / "Halo.lnk", FOLDER / "Halo.bat", ICON)
