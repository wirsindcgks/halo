# Select several moving heads and aim them together (#109)

Builds on [a click in the picture takes control](2026-12-30-click-takes-control-design.md) (#100) and is
built after it, because both change the same selection and clicks.

## Why

Two moving heads can already light the same person or position, but the operator has to aim them one after
the other. In a running show, one click should be enough.

## What the operator sees

- **Select:** Shift and a click on a card add the moving head to the selection or remove it. A click without
  Shift, "Take control" on a card and the number keys select only this one, as before. Any number can be
  selected.
- **Aim:** a click in the picture aims all selected moving heads at the position, or lets all follow the
  person. Free ones are taken over by it, as in #100. Shift is not needed for this click, and the selection
  stays.
- **Mode:** the mode of the moving head selected first applies to all of them.
- **Bar:** belongs to all selected ones. The mode and the brightness are set for all; changing the brightness
  gives all the same value. The control button takes over those that are still free; when none is free, it
  releases all of them.
- **Names:** all selected cards are highlighted. The bar and the mouse pointer show all names: "W1 + W2".
- **Not possible for all:** the others still move. The note beside the click says who cannot and why.
- **Settings:** belong to one moving head. The gear in the bar is disabled while several are selected, and
  open settings close when a second one is added. The gear on a card selects only this moving head and opens
  its settings.
- **Release:** a released moving head leaves the selection, the others stay selected.

## Approaches

- **The bar belongs to all selected moving heads (chosen by the owner):** what is highlighted is what changes.
- The bar belongs to the one selected last: less to change, but it is easy to mix up who is being adjusted.

## Details

- A moving head that is added takes over the mode of the first one, so that the mode does not change when the
  first one leaves.
- While the brightness values differ, the bar shows the range, for example "40–100 %".
  A click on the slider gives all of them the value it shows.
- The brightness leaves out those whose dimmer the lighting software controls (#103). It is only disabled when
  that applies to all.
- Every moving head has its cone of light, selected or not (#115). The picture is dark only where none of them may go. One that
  cannot be used does not count for this, and its name is not shown at the mouse pointer.
- A click on the name tag of a selected moving head sends the others there; it keeps its light and goes on
  following. When all are already there, it
  counts as the place of the click, as with a single one.
- The engine aims each moving head separately, so that one refused target does not stop the others.

## Not part of this

- Fixed groups that are stored, and selecting several by touch, which has no Shift key.
