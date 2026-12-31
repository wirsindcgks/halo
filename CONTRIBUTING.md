# Contributing

Bug reports, ideas and pull requests are welcome. Please report security problems privately, as described
in the [security policy](SECURITY.md).

## Set up

Install Python 3.12, Git and uv as described in [Installation](docs/installation.md), and clone the
repository. Then, in its folder:

```
uv sync
```

If `uv` does not run directly, write `python -m uv` instead, or `py -3.12 -m uv` on Windows.
[Installation](docs/installation.md#windows) says why this can be necessary on Windows. For the same reason,
the commands below use `python -m pytest` and not `pytest`: Windows can block the start programs in
`.venv/Scripts`.

You need no camera and no moving heads: the [simulated stage](docs/simulation.md) takes their place.

## Run

```
uv run python -m halo                     # Halo
uv run python -m halo.tools.stage         # simulated stage with camera and moving heads
uv run python -m halo.tools.osc_monitor   # shows the OSC messages Halo sends; --port for another port
```

`Halo.command` (macOS) and `Halo.bat` (Windows) start Halo with a double click, for operators. They install
only what Halo needs to run, not the tools for the checks. `Halo.app` starts Halo without the Terminal and
leaves installing to `Halo.command`. `Halo.bat` writes the shortcut `Halo.lnk`.

After a change of the icon in `app.svg` or `app_small.svg`, write its files for both again:
`uv run python -m halo.tools.icon_files`.

## Check

```
uv run python -m pytest                   # unit tests
uv run python -m pyright                  # type check
uv run ruff check                         # linter
uv run ruff format --check                # format; without --check, it changes the files
```

GitHub Actions runs the same checks on Linux, Windows and macOS for every pull request and for `develop`. For
now, a pull request against `develop` can be merged without the result of macOS, because GitHub sometimes has
too few macOS runners (#136). If the check on macOS fails because of your change, fix it before the merge.

Some tests are skipped when something is missing:

- The test of OpenVINO needs `uv sync --extra openvino`.
- The test of DirectML needs `uv sync --extra amd` and an AMD graphics card on Windows 11.
- The tests that draw the simulated stage need a screen. On Windows, they run when the environment variable
  `QT_QPA_PLATFORM` is `windows`.

## Change something

1. Find or open an [issue](https://github.com/wirsindcgks/halo/issues) first, so that we can agree on what
   to change.
2. Create a branch from `develop`, named `feature/<issue number>-<short name>`, for example
   `feature/12-login`. Without write access, do this in a fork. `main` is only for releases.
3. Read [Architecture](docs/architecture.md) and the project rules in [CLAUDE.md](CLAUDE.md#project-rules).
   They apply to everybody, not only to Claude.
4. Write the test first, then the code. Code, comments and documentation are in English. Texts of the user
   interface are in English and German.
5. When something changes for the user, change the guides in `docs/`, too.

## The debug branch

`debug/recording` adds a button that records the camera picture and everything Halo detected and sent, to
find problems with the tracking. The released Halo stores no recordings, so this branch is **never merged into
`develop` or `main`**. It gets no new functions, but it always needs the current `develop`; otherwise a
recording shows an old Halo.

After every merge into `develop`, whoever merged it does this, too:

```
git switch debug/recording
git merge origin/develop
```

Resolve conflicts, run all checks by hand, because GitHub Actions does not run for this branch, and try a
recording. Then push it. Change only what the merge makes necessary. The branch is not renamed to `archive/`
and not deleted.

Recordings show real people: never add them to an issue, a pull request or the repository.

## Commit messages

One line in English that says what has changed, with a type in front and the issue number at the end:

```
fix: keep the detection rate visible in small windows (#63)
```

The types are `feat`, `fix`, `test`, `refactor`, `docs` and `chore`.

## Open a pull request

1. Merge the current `develop` into your branch and run all checks again.
2. Open the pull request against `develop`. Write `Closes #<issue number>` in the description, and what you
   have tried by hand, for example with the simulated stage.
3. It is merged after a review, when all required checks are green.

[Rulesets](https://github.com/wirsindcgks/halo/rules) on GitHub enforce this:

- `main` and `develop` change only through pull requests with a merge commit. This also applies to releases
  (from `develop` to `main`) and to admins.
- The checks must be green on Linux and Windows, and for `main` also on macOS. For `develop`, your branch must
  also be up to date.
- Somebody else must approve the last state of the pull request. Only admins may merge without an approval.
- Branches in `archive/` and version tags such as `0.1.2` cannot be moved or deleted.
