# Start Halo with its own icon (#92)

`Halo.bat` and `Halo.command` cannot have an icon, so operators hardly find them next to other programs.

## What the operator sees

- **macOS:** `Halo.app` in the folder of Halo, with the icon, and with the name "Halo" in the Dock instead of
  "Python". Without anything to install, no Terminal opens.
- **Windows:** `Halo.bat` writes the shortcut `Halo.lnk` with the icon next to itself.
- `Halo.bat` and `Halo.command` stay as they are and can still be used.

## Decisions

- **`Halo.app` is a script in a folder**, not a compiled program: everybody can read it in the repository, and
  it always starts the current code. It only starts what is installed. Everything else stays in `Halo.command`,
  so there is one place that installs.
- **The app stays in the folder of Halo**, because it finds the program from there. If it was moved, it says so.
- **The shortcut is written at every start**, because it contains absolute paths and the folder can be moved or
  copied. It is written by Python: Smart App Control does not let PowerShell do it.
- **The icon files are part of the repository.** `halo.tools.icon_files` writes them from the drawings, and a
  test fails when they no longer match.

## Not part of this

- The name in the Dock with Python from python.org or Homebrew: that Python starts as an app of its own, so the
  Dock shows "Python". With the Python that uv installs, it shows "Halo".
- A signed app that can be moved to the applications, and an installer (#6).
- Updating Halo (#128). It can run before the start in the same files.
