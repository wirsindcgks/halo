# Select Several Moving Heads Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Shift and a click on a card select several moving heads; one click in the picture aims all of them.

**Architecture:** Only `ui/` changes. `OperationView._selected` becomes an ordered tuple of names; the first
one gives the mode and the colour. `Engine.go_to` and `Engine.follow` are called once per moving head.

**Tech Stack:** Python 3.12, PySide6, pytest

**Spec:** `docs/superpowers/specs/2026-12-30-select-several-design.md`

## Global Constraints

- Texts of the user interface in English and German; the code has no fixed texts.
- With one selected moving head, everything stays as it is.
- The program sends nothing until a moving head is taken over.

## Review Focus

- A click on the name tag of a selected moving head while another selected one is elsewhere: both light it.
- The first selected one is released with its key: the others keep the mode.
- One selected moving head cannot be used at all (not calibrated): the others still move, the note names it.
- The configuration loses a selected moving head: the others stay selected.
- Brightness values differ: the bar shows the range and changes nothing by itself.

### Task 1: Selection, clicks and bar

**Files:** Modify `src/halo/ui/operation_view.py`, `head_bar.py`, `video_view.py`; test
`tests/test_operation_several.py`

**Interfaces:**
- `OperationVideo.show_next(selected: tuple[str, ...], colour: str | None, mode: Mode)`
- `VideoView.show_area(area: Area, *others: Area)`: darkens only what is outside all of them
- `Shown.several: bool`, `Shown.brightness_range: tuple[float, float] | None`

- [ ] Write the tests for each point of the spec and the review focus; run them, they fail
- [ ] Implement; run them, they pass
- [ ] Commit `feat: select several moving heads with Shift and aim them together (#109)`

### Task 2: Guide

**Files:** Modify `docs/usage.md`, section "Operate"

- [ ] Describe Shift, the bar and the note; commit `docs: ...`
