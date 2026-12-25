# Plan: redesign of the user interface (#63)

Spec: `../specs/2026-12-25-ui-redesign-design.md`. Each task test-first, with its own commit.

1. **Core:** `HeadControl.set_light(on)`, `is_light_on`, `is_moving`; `Engine.set_light(name, on)` replaces
   `switch_off`; `HeadStatus.light`, `.moving`, `.lost`; `area.closest_edge`, `area.crosses_itself`
   replace `add_corner`; `MovingHead.card`.
2. **Look:** `ui/theme.py` (`apply_theme(app)`), `ui/icons.py` (`icon(name)`); icons in all dialogs.
3. **Main window:** `ui/head_card.py` (one card), `ui/card_layer.py` (places and dragging) replace
   `ui/device_bar.py`; cones in `ui/operation_view.py`; toolbar and `ui/guide.py` for the first start.
4. **Calibration:** tabs, numbered points, drawing the polygon.
5. **Documentation**, then screenshots of the real windows.

Review focus: clicks on a card must not reach the picture; a card outside a smaller window; a person lost in
the dark; closing the calibration while an area is half drawn; long names of moving heads and programs.
