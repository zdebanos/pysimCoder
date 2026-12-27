# Port Labels Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Draw small port labels inside blocks that have more than one input or output.

**Architecture:** A Qt-free module `portlabels.py` decides the texts (library names from `.xblk`, number fallback, subsystem IO names). `Block.paint()` asks it for texts, lays them out next to the ports with `drawText`, and draws the icon scaled into the remaining space.

**Tech Stack:** Python 3, PyQt6 via `supsisim/qtvers.py`, unittest.

**Spec:** `docs/superpowers/specs/2026-12-24-port-labels-design.md`

## Global Constraints

- Env: `export PYSUPSICTRL=$PWD; export PYTHONPATH=$PWD/toolbox/supsisim:$PWD/toolbox/supsictrl:$PWD/resources/blocks/rcpBlk; PY=/Users/zdebanos/Documents/work/pysimCoder/.venv/bin/python3`
- Unit tests: `$PY -m unittest discover -s Tests/unit -v`; GUI: `QT_QPA_PLATFORM=offscreen $PY -m unittest discover -s Tests/gui -v`
- `portlabels.py` must not import Qt.
- No `.dgm` format change; block size and port positions unchanged.
- A side is labelled only if it has > 1 port. Font ~7 pt, gray.
- Library key is `(function, icon)` where function = `params.split('|')[0].strip()`.
- Qt names only via `supsisim.qtvers` (add exports there if missing).

## Review Focus

- Block whose port count was changed via parameters (Sum with 3 inputs, names list of 2) → numbers, no crash/IndexError.
- Malformed `.xblk` (`inNames` not a list, missing file) → ignored, numbers.
- Flipped block → labels next to the flipped ports, text not mirrored.
- Subsystem with renamed/garbled IO block (`in_`, `foo`) → number for that port, no ValueError.
- Very small block (minimum 80×60 with 7 outputs on a 6×7 motor block) → labels inside block bounds, icon not drawn with negative size.

---

### Task 1: `portlabels` backend + names in `.xblk`

**Files:**
- Create: `toolbox/supsisim/supsisim/portlabels.py`
- Modify: the 17 `.xblk` files listed below
- Test: `Tests/unit/test_portlabels.py`

**Interfaces:**
- Produces:
  - `library_names() -> dict[tuple[str, str], tuple[list[str] | None, list[str] | None]]` — cached scan of `dgmformat.library_dirs()`; bad entries skipped.
  - `labels(n: int, names: list[str] | None) -> list[str] | None` — `None` if `n <= 1`; `names` if `len(names) == n`; else `['1'..str(n)]`.
  - `block_labels(params: str, icon: str, inp: int, outp: int) -> tuple[list[str] | None, list[str] | None]`
  - `subsystem_labels(io_names: list[str], prefix: str, n: int) -> list[str] | None` — port k (0-based) gets the name `f'{prefix}{k+1}'` if present among `io_names`, else `str(k+1)`; `None` if `n <= 1`.

- [ ] **Step 1: Write failing tests** in `Tests/unit/test_portlabels.py`:
  - `labels(1, None) is None`, `labels(2, None) == ['1','2']`, `labels(3, ['a','b']) == ['1','2','3']`, `labels(2, ['a','b']) == ['a','b']`.
  - `block_labels('park_forwardBlk', 'FORWARD_PARK', 3, 2) == (['α','β','θ'], ['d','q'])`.
  - `block_labels('sumBlk|Gains: [1,1]:double', 'SUM', 2, 1) == (['1','2'], None)`.
  - `block_labels('sumBlk', 'SUM', 3, 1) == (['1','2','3'], None)`.
  - `block_labels('unknownBlk', 'X', 1, 1) == (None, None)`.
  - `subsystem_labels(['in_1','in_2'], 'in_', 2) == ['in_1','in_2']`; `subsystem_labels(['in_', 'in_2'], 'in_', 2) == ['1','in_2']`; `subsystem_labels([], 'out_', 1) is None`.
  - Malformed library: point `library_dirs` (monkeypatch `dgmformat.library_dirs` and reset the cache) at a temp dir with an `.xblk` whose `inNames` is `"ab"` → `block_labels` returns numbers.
  - Every `.xblk` in the real library with `inNames`/`outNames` has list length equal to `ip`/`op` (guards the data).
- [ ] **Step 2: Run** `$PY -m unittest Tests/unit/test_portlabels.py -v` → FAIL (ModuleNotFoundError).
- [ ] **Step 3: Implement `portlabels.py`** (module-level cache like `dgmformat._library_param_types`; names accepted only if list of str).
- [ ] **Step 4: Add names to `.xblk`** (`"inNames"`, `"outNames"` keys after `"op"`):

| file (resources/blocks/blocks/) | inNames | outNames |
|---|---|---|
| Math/park_forward | α, β, θ | d, q |
| Math/park_inverse | d, q, θ | α, β |
| Math/clarke_forward | a, b, c | α, β |
| Math/clarke_inverse | α, β | a, b, c |
| Math/hall3ph2sec | A, B, C | sec, err |
| Math/pmsm_align | hall, enc, idx pos, idx cnt, reset | — |
| nonlin/Switch | u1, u2, ctrl | — |
| nonlin/SwitchOut | u, ctrl | y1, y2 |
| Raspberry/compFilt | Ax, Ay, Az, Gy | — |
| Raspberry/ACCEL, SAMD21/IMUAcc | — | Ax, Ay, Az |
| Raspberry/Gyro, SAMD21/IMUGyro | — | Gx, Gy, Gz |
| SAMD21/brikiRGB | bright, R, G, B | — |
| NuttX_sensors/nuttx_DHTXX | — | hum, temp |
| Raspberry/P3Motor, NuttX/P3MotorNuttx, linux_mz_apo/mz_apo_3pmdrv1 | pwm A, pwm B, pwm C, en A, en B, en C | I A, I B, I C, irc, idx, idx occ, hall |
| tos1a/tos1a | temp, vent, lamp | (15, from help: T pcb, T int, dT int, T ext, dT ext, L lin, dL lin, L log, dL log, lamp I, lamp U, vent I, vent U, rpm, d rpm) |

  Edit with a JSON-preserving script (`json.load` → insert keys → `json.dump(indent=2, ensure_ascii=False)`), then `git diff` must show only added lines.
- [ ] **Step 5: Run** unit tests → PASS (all of `Tests/unit`).
- [ ] **Step 6: Commit** `portlabels: Qt-free port label texts, names for multiport library blocks`.

### Task 2: Draw labels in `Block.paint`

**Files:**
- Modify: `toolbox/supsisim/supsisim/block.py`, `toolbox/supsisim/supsisim/subsblock.py`, `toolbox/supsisim/supsisim/qtvers.py` (if `QFont`/`QFontMetricsF` missing)
- Test: `Tests/gui/test_port_labels_gui.py`

**Interfaces:**
- Consumes: `portlabels.block_labels`, `portlabels.subsystem_labels`.
- Produces:
  - `Block.portLabels(self) -> tuple[list[str] | None, list[str] | None]` — calls `block_labels(self.params, self.icon, self.inp, self.outp)`; `subsBlock` overrides it using IO block names in `self.sceneSubs` (`params == 'IOBlk'`, prefixes `in_` / `out_`).
  - `Block.labelLayout(self) -> tuple[list[tuple[str, QRectF]], QRectF]` — label rects in **unflipped item coordinates** (input labels left-aligned at `-w/2 + 3`, output labels right-aligned at `w/2 - 3`, vertically centred on each port's `pos().y()`), plus the icon rect: the SVG default size scaled (aspect kept, never upscaled, never < 1 px) to fit between the widest left label and the widest right label, centred.

- [ ] **Step 1: Write failing GUI tests** (use `harness.make` with blocks built via `harness.blk`-style dicts but with real `params`/`icon`, e.g. park_forward 3/2 icon `FORWARD_PARK`, Sum 2/1, Gain-like 1/1, motor 6/7 at minimum size; and a subsystem via `editor.createSubsystem` on two selected blocks):
  - `test_texts`: park block `portLabels() == (['α','β','θ'], ['d','q'])`; 1/1 block `(None, None)`.
  - `test_labels_inside_block_and_off_icon`: for each block, every label rect is inside `boundingRect()` and does not intersect the icon rect; icon rect width ≥ 1.
  - `test_only_multi_side`: Sum has 2 label rects, all on the left half.
  - `test_drawn`: grab the viewport (as in `harness.grab_image`); a dark/gray pixel exists inside the first input label rect (mapped to viewport) of the park block, and none for the 1/1 block at the same relative place.
  - `test_flipped_text_not_mirrored`: render the flipped park block's first input label region and the unflipped one to images; the flipped crop equals the unflipped crop (not its mirror), and it is on the block's right side in scene coordinates.
  - `test_subsystem`: a subsystem with 2 inputs shows `['in_1','in_2']`; after renaming the IO block `in_1` to `in_` its `portLabels()[0] == ['1','in_2']`.
- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen $PY -m unittest Tests/gui/test_port_labels_gui.py -v` → FAIL (AttributeError portLabels).
- [ ] **Step 3: Implement** `portLabels`, `labelLayout`, and in `paint()`: render the icon into the layout's icon rect (keep the existing flip handling for the icon); draw labels with a 7 pt font, gray pen. When `self.flip`, draw labels inside `painter.save()` with the same horizontal mirror as the icon so text reads normally, swapping which side input/output labels sit on so they stay next to their ports.
- [ ] **Step 4: Run** the new GUI tests, then the full GUI suite and unit suite → all PASS (existing wiring tests, incl. old-diagram baseline, unchanged).
- [ ] **Step 5: Commit** `block: draw port labels on multiport blocks`.
