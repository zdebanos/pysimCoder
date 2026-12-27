# Port labels on multiport blocks — design (short)

## Intent
Like Simulink, show a small text label next to each port of blocks that
have more than one input or more than one output, so the user sees which
signal goes where without opening the help.

## Rules (approved)
- A side gets labels only if it has more than one port. Sum (2 in, 1 out):
  only the inputs are labelled. Blocks with 1 in / 1 out: nothing.
- Text: optional `"inNames"` / `"outNames"` lists in the block's `.xblk`.
  If a block has no list, or its port count (changed via parameters) differs
  from the list length, the labels are `1, 2, 3, ...`.
- Subsystems: input k / output k is labelled with the name of the IO block
  `in_k` / `out_k` inside it (same name→port rule codegen uses); unparsable
  or missing → the number.
- Look: small font (~7 pt), gray, inside the block next to the port.
  When a block shows labels, the icon is drawn scaled down so it does not
  overlap them. Block size and port positions do not change.
- Flipped block: labels move with their ports to the other side, text stays
  readable (not mirrored).
- No `.dgm` format change; names are looked up from the library at draw time.

## Approaches considered
1. **Numbers only** — no data needed, but little value for Park/motor blocks.
2. **Names in `.xblk` + number fallback** (chosen) — meaningful where it
   matters, safe default everywhere else.
3. Names stored per block in the `.dgm` — format change, stale names in old
   files. Rejected.

Placement alternatives: outside the block next to the wire (collides with
wires/arrowheads) or widening blocks (moves ports of existing diagrams).
Rejected in favour of inside + smaller icon.

## How (decided)
- Qt-free `supsisim/portlabels.py`: library lookup keyed by
  (function name, icon) because `sumBlk` is shared by Sum and Sub; decides
  which sides are labelled and the texts; subsystem IO-name mapping.
  Unit-tested without Qt.
- `block.py` `paint()` draws labels with `drawText` (no child items), and
  computes the icon rect. Subsystem labels are computed at paint time from
  the sub-scene so renames show up on next repaint.
- Names filled from the C sources / help texts for: Park/Clarke forward and
  inverse, hall3ph2sec, pmsm_align, Switch, SwitchOut, compFilt,
  Raspberry ACCEL/Gyro, SAMD21 IMUAcc/IMUGyro, brikiRGB, nuttx_DHTXX,
  P3Motor (RPi, NuttX), mz_apo_3pmdrv1, tos1a. Sum/Sub/Prod/Div/Rel/mod and
  embExtData keep numbers.

## Non-goals
Editing names in the GUI, labels on single-port sides, changing block sizes,
fixing subsystem IO handling (separate work).
