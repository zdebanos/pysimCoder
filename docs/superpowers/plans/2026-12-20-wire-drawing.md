# Wire Drawing Rework Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make wire drawing in the block editor predictable and grid-free, and add
the chosen Simulink-like touches (G1–G17 of the spec).

**Architecture:** Every routing decision moves into a new Qt-free module,
`supsisim/wiring.py`, made of pure functions on `(x, y)` tuples and covered by
`unittest` without Qt. The GUI files (`connection.py`, `editor.py`, `node.py`,
`pyEdit.py`) get targeted edits: they convert `QPointF` ↔ tuples, call
`wiring`, and draw. GUI behaviour is verified by an offscreen harness that sends
real `QMouseEvent`s to the view.

**Tech Stack:** Python 3, PyQt6 through `supsisim.qtvers`, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-20-wire-drawing-design.md`

## Global Constraints

- Work only in worktree `/Users/zdebanos/Documents/work/pysimCoder-gui-connection-rework`, branch `gui-connection-rework`. Before the first edit, check `git branch --show-current` prints `gui-connection-rework`.
- Environment for every command (this worktree has no `.venv` of its own):
  ```bash
  export PYSUPSICTRL=$PWD
  export PYTHONPATH=$PWD/toolbox/supsisim:$PWD/toolbox/supsictrl:$PWD/resources/blocks/rcpBlk
  PY=/Users/zdebanos/Documents/work/pysimCoder/.venv/bin/python3
  ```
- Backend tests: `$PY -m unittest discover -s Tests/unit -v`. GUI tests: `QT_QPA_PLATFORM=offscreen $PY -m unittest discover -s Tests/gui -v`.
- Minimal edits: change only the functions named in a task, using Edit and never whole-file rewrites. Other bugs you notice are reported, not fixed.
- `wiring.py` imports nothing from Qt or `supsisim.qtvers`.
- GUI code uses only names exported by `supsisim.qtvers`.
- Blocks keep snapping to the grid (`Block.setPos`, resize, port spacing, paste stay untouched).
- No `.dgm` format change: connections keep `pos1`, `pos2`, `points`.
- `STUB = 20` (px), the minimum straight run next to a port. Arrowhead size is `PW` (6 px).

## Review Focus

- **Old diagrams must open unchanged.** Every `Tests/diagrams/*.dgm` and `Tests/ControlDesign/**/*.dgm` must load with the same connection points as on `master`. Test goes in Task 4: `test_old_diagrams_load_unchanged`.
- **Flipped blocks.** An input on a flipped block is entered from the right, and an output on a flipped block is left to the left. Tests go in Task 2 (`test_route_to_flipped_input`) and Task 4 (`test_draw_into_flipped_block`).
- **Zoomed views give fractional coordinates.** Routes must stay exactly orthogonal, with equal x or y on every segment. Test goes in Task 1: `test_preview_fractional_cursor_orthogonal`.
- **Cancelling a wire mid-draw** (Esc or right-click) must leave no wire and no stray points. Test goes in Task 4: `test_escape_cancels`.
- **Dropping onto a block with no free port** must not connect anything; drawing continues. Test goes in Task 9: `test_drop_on_block_without_free_port`.

---

## File Structure

- Create `toolbox/supsisim/supsisim/wiring.py`: all routing logic, Qt-free.
- Create `Tests/unit/test_wiring.py`: backend tests (same header pattern as `Tests/unit/test_dgmformat.py`).
- Create `Tests/gui/harness.py`: offscreen editor driver (`make`, `blk`, `Driver.move/press/release/click/glide/snap`, `ports`). Port it from the exploration harness: `QMouseEvent(type, viewportPos, globalPos, button, buttons, NoModifier)` sent with `QApplication.sendEvent(view.viewport(), ev)`, then `app.processEvents()`. Add a `ctrl=False` argument to `press` and `click`, and a `key(qt_key, modifiers)` method that sends a `QKeyEvent` to the view.
- Create `Tests/gui/test_wiring_gui.py`: GUI behaviour tests. Skip the whole module if `PyQt6` can't be imported.
- Modify `connection.py`, `editor.py`, `node.py`, `pyEdit.py`: only the functions each task names.

Shared types in `wiring.py`: `Pt = tuple[float, float]`, `Route = list[Pt]`. A route always includes both ends: `[port1, corner…, port2]`. No function changes its arguments.

---

### Task 1: `wiring.simplify` and `wiring.preview`

**Files:**
- Create: `toolbox/supsisim/supsisim/wiring.py`
- Test: `Tests/unit/test_wiring.py`

**Interfaces:**
- Produces: `STUB = 20`; `simplify(route: Route) -> Route`; `preview(fixed: Route, cursor: Pt, start_dir: str) -> Route` where `start_dir` is `'h'` or `'v'`; `orientation(a: Pt, b: Pt) -> str | None` (`'h'`, `'v'`, or `None` when the points are equal or diagonal).

- [ ] **Step 1: Write the failing tests**

```python
def test_simplify_drops_duplicates_and_collinear(self):
    r = [(0,0),(10,0),(10,0),(30,0),(30,50),(60,50)]
    self.assertEqual(w.simplify(r), [(0,0),(30,0),(30,50),(60,50)])
def test_simplify_drops_reversal_spike(self):
    self.assertEqual(w.simplify([(0,0),(0,-100),(0,40),(50,40)]), [(0,0),(0,40),(50,40)])
def test_simplify_keeps_ends(self):
    self.assertEqual(w.simplify([(0,0),(0,0)]), [(0,0),(0,0)])
def test_preview_from_port_is_horizontal_first(self):
    self.assertEqual(w.preview([(-260,0)], (-120,90), 'h'), [(-260,0),(-120,0),(-120,90)])
def test_preview_continues_last_direction(self):
    fixed = [(-260,0),(-150,0),(-150,-80)]          # last segment vertical
    self.assertEqual(w.preview(fixed, (100,60), 'h'), fixed + [(-150,60),(100,60)])
def test_preview_shape_does_not_flip_at_45_degrees(self):
    fixed = [(-260,0),(-150,0),(-150,-80)]
    a = w.preview(fixed, (-100,-30), 'h'); b = w.preview(fixed, (-50,-30), 'h')
    self.assertEqual(w.orientation(a[3], a[4]), w.orientation(b[3], b[4]))
def test_preview_does_not_mutate_fixed(self):
    fixed = [(-260,0),(-100,0),(-100,-100)]; copy = list(fixed)
    w.preview(fixed, (-100,-40), 'h'); self.assertEqual(fixed, copy)
def test_preview_fractional_cursor_orthogonal(self):
    r = w.preview([(-260,0),(-147.3,0),(-147.3,-83.6)], (103.71,61.29), 'h')
    for a, b in zip(r, r[1:]):
        self.assertTrue(a[0] == b[0] or a[1] == b[1])
```

- [ ] **Step 2: Run to verify they fail**

Run: `$PY -m unittest Tests.unit.test_wiring -v` (or `discover`). Expected: `ModuleNotFoundError: supsisim.wiring`.

- [ ] **Step 3: Implement in `wiring.py`**

`preview` takes the direction `d` of the last fixed segment, or `start_dir` when `len(fixed) == 1`. It appends the corner that continues `d` (`(cursor.x, last.y)` for `'h'`, `(last.x, cursor.y)` for `'v'`) and then the cursor. It does not simplify; the caller simplifies on commit. `simplify` removes consecutive duplicates, then repeatedly removes any middle point whose neighbours share its x or share its y.

- [ ] **Step 4: Run tests, expect PASS**
- [ ] **Step 5: Commit** — `git add` the spec, this plan, `wiring.py` and `test_wiring.py`; message `wiring: add Qt-free simplify and preview`.

---

### Task 2: `route_to_port`, `auto_route`, `port_side`

**Files:** Modify `wiring.py`; Test `Tests/unit/test_wiring.py`

**Interfaces:**
- Consumes: `simplify`, `orientation`, `STUB` (Task 1).
- Produces:
  - `port_side(is_input: bool, flipped: bool) -> int`: +1 means the wire reaches the port from the left (stub at `port.x - STUB`), −1 means from the right. Normal input +1, normal output −1, flipped input −1, flipped output +1.
  - `route_to_port(fixed: Route, port: Pt, side: int, avoid: tuple[float,float,float,float] | None = None, last_dir: str | None = None) -> Route`: a simplified route from `fixed` ending at `port`. `avoid` is the target block's `(x0, y0, x1, y1)`. `last_dir` overrides the orientation of the last fixed segment; `None` means use the actual one, or `'h'` when `fixed` is a single point.
  - `auto_route(src: Pt, src_side: int, dst: Pt, dst_side: int, avoid=None) -> Route`.

- [ ] **Step 1: Write failing tests**

```python
def test_route_fresh_wire_is_z_with_midpoint(self):
    self.assertEqual(w.route_to_port([(-260,0)], (-40,150), 1),
                     [(-260,0),(-150,0),(-150,150),(-40,150)])
def test_route_after_vertical_segment_turns_once(self):
    self.assertEqual(w.route_to_port([(-260,0),(-100,0),(-100,-100)], (-40,150), 1),
                     [(-260,0),(-100,0),(-100,150),(-40,150)])
def test_route_from_wrong_side_detours_around_block(self):
    # last corner right of the input; block B spans x -40..40, y 120..180
    r = w.route_to_port([(-260,0),(100,0),(100,150)], (-40,150), 1, avoid=(-40,120,40,180))
    self.assertEqual(r[-2], (-60,150))               # enters from the left via the stub
    for a, b in zip(r, r[1:]):                         # never crosses the block
        self.assertFalse(_segment_hits_rect(a, b, (-40,120,40,180)))
def test_route_to_flipped_input(self):
    r = w.route_to_port([(400,0)], (440,100), -1)
    self.assertEqual(r[-2][0], 460)                   # enters from the right
def test_route_straight_when_level(self):
    self.assertEqual(w.route_to_port([(-260,0)], (260,0), 1), [(-260,0),(260,0)])
def test_auto_route_backwards_uses_stubs(self):
    r = w.auto_route((340,-20), -1, (260,-40), 1, avoid=(260,-70,340,30))
    self.assertEqual(r[1], (360,-20)); self.assertEqual(r[-2], (240,-40))
def test_port_side(self):
    self.assertEqual([w.port_side(True,False), w.port_side(False,False),
                      w.port_side(True,True), w.port_side(False,True)], [1,-1,-1,1])
```

`_segment_hits_rect` is a small helper in the test file. Treat a segment that only touches the rectangle's edge at the port as not hitting it.

- [ ] **Step 2: Run, expect FAIL** (`AttributeError`).
- [ ] **Step 3: Implement.** Stub point `s = (port.x - side*STUB, port.y)`. If `last` is on the correct side of `s` (`side*(s.x - last.x) >= 0`): when the last fixed segment is vertical, add `(last.x, port.y)`; otherwise add `(mx, last.y), (mx, port.y)` with `mx = (last.x + port.x)/2`. Otherwise detour: choose `dy` = `avoid.y0 - STUB` or `avoid.y1 + STUB`, whichever is closer to `last.y`, preferring the upper one on a tie (with no `avoid`, use `port.y - 2*STUB` or `port.y + 2*STUB` by the same rule), then add `(last.x, dy), (s.x, dy), (s.x, port.y)`. Append `port`, then `simplify`. `auto_route` starts from `[src]`, or from `[src, (src.x - src_side*STUB, src.y)]` when the destination stub is not beyond the source stub, and calls `route_to_port`.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `wiring: add route_to_port, auto_route, port_side`.

---

### Task 3: `branch`, `move_segment`, `segment_at`, `reroute_end`, `nearest_free_port`

**Files:** Modify `wiring.py`; Test `Tests/unit/test_wiring.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces:
  - `segment_at(route: Route, pt: Pt, tol: float) -> tuple[int, str] | None`: the index `i` of segment `route[i]→route[i+1]` and its orientation.
  - `branch(source: Route, at: Pt, tail: Route, side: int) -> Route`: `at` is projected onto the nearest segment of `source`; `tail` runs from the first point after the branch to the destination port; `side` is the destination port's side.
  - `move_segment(route: Route, i: int, pos: Pt, side1: int, side2: int) -> Route`.
  - `reroute_end(route: Route, which: int, new_port: Pt, side: int, avoid=None) -> Route`, where `which` is `0` (`port1` moved) or `-1` (`port2` moved).
  - `nearest_free_port(ports: list[tuple[object, Pt, bool]], pt: Pt) -> object | None`.

- [ ] **Step 1: Write failing tests**

```python
SRC = [(-260,0),(-150,0),(-150,150),(-40,150)]
def test_segment_at(self):
    self.assertEqual(w.segment_at(SRC, (-148,70), 4), (1,'v'))
    self.assertIsNone(w.segment_at(SRC, (0,70), 4))
def test_branch_starts_on_source_exactly(self):
    r = w.branch(SRC, (-148.6, 93.7), [(260,200)], 1)
    self.assertEqual(r[:3], [(-260,0),(-150,0),(-150,93.7)])
    self.assertEqual(r[3], (55,93.7))                 # leaves the vertical wire sideways, no overlap
    self.assertEqual(r[-1], (260,200)); self.assertLess(r[-2][0], 260)
    for a, b in zip(r, r[1:]): self.assertTrue(a[0]==b[0] or a[1]==b[1])
def test_move_inner_vertical_segment(self):
    self.assertEqual(w.move_segment(SRC, 1, (-80,70), -1, 1),
                     [(-260,0),(-80,0),(-80,150),(-40,150)])
def test_move_inner_horizontal_segment_fully(self):
    r = [(-260,0),(-150,0),(-150,-80),(100,-80),(100,200),(260,200)]
    self.assertEqual(w.move_segment(r, 2, (0,-120), -1, 1)[2:4], [(-150,-120),(100,-120)])
def test_move_end_segment_inserts_stub(self):
    r = w.move_segment(SRC, 0, (-200,-60), -1, 1)
    self.assertEqual(r[:3], [(-260,0),(-240,0),(-240,-60)])
def test_reroute_end_keeps_far_corners(self):     # B moved down 40: same shape
    self.assertEqual(w.reroute_end(SRC, -1, (-40,190), 1),
                     [(-260,0),(-150,0),(-150,190),(-40,190)])
def test_reroute_end_replaces_backwards_end(self): # B moved behind the vertical run
    r = w.reroute_end(SRC, -1, (-190,270), 1, avoid=(-190,240,-110,300))
    self.assertLessEqual(r[-2][0], -210); self.assertEqual(r[-2][1], 270)
    self.assertEqual(r[0], (-260,0))
def test_nearest_free_port(self):
    ports = [('a',(0,-20),False), ('b',(0,20),True), ('c',(0,60),True)]
    self.assertEqual(w.nearest_free_port(ports, (5,-15)), 'b')
    self.assertIsNone(w.nearest_free_port([('a',(0,0),False)], (0,0)))
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
  - `branch` sets `p` = `at` projected onto the nearest segment, `prefix = source[:i+1] + [p]`, and `perp` = the direction perpendicular to that segment. If `tail` is only the port, it returns `route_to_port(prefix, port, side, last_dir=perp)`. Otherwise it adds one corner that leaves `p` along `perp` toward `tail[0]`, then the rest of `tail`, and finishes with `simplify`. The branch never runs along the source wire.
  - `move_segment` sets x (vertical segment) or y (horizontal segment) on both endpoints. When `i == 0` or `i == len(route)-2`, the port point stays fixed and a stub at `port.x - side*STUB` is inserted.
  - `reroute_end(which=-1)` first does what `update_pos_from_ports` did: set the y of the last corner to `new_port.y`. If the result is valid (the last corner is on the correct side of the stub and every segment is orthogonal), return it simplified. Otherwise drop the two corners next to the port and call `route_to_port(rest, new_port, side, avoid)`.
  - `which=0` reverses the route, applies the same logic, and reverses back.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `wiring: add branch, move_segment, reroute_end, port lookup`.

---

### Task 4: Drawing a wire (G1–G4, G7) with the GUI harness

**Files:**
- Create: `Tests/gui/harness.py`, `Tests/gui/test_wiring_gui.py`
- Modify: `connection.py` (`update_path_draw2InPort`, `update_path_draw2Pt_fw`, `update_path_draw2OutPort`, `update_path_draw2Pt_bk`, `load`, `get_direction`; add `route()`, `set_route(route)`, `show_route(route)`)
- Modify: `editor.py` (`connectInPort`, `connectOutPort`, P01, P08, P09, P10, P14, P15, P16, the `self.Fun` row for state `DRAWFROMOUTPORT`/`DRAWFROMINPORT` on `MOUSERELEASED`)

**Interfaces:**
- Consumes: `wiring.preview`, `route_to_port`, `port_side`, `simplify`.
- Produces on `Connection`: `route() -> Route` (`[pos1] + connPoints + [pos2]` as tuples); `set_route(route: Route) -> None` (sets `pos1`, `connPoints`, `pos2`, calls `update_path`); `show_route(route: Route) -> None` (only `setPath`). On `Editor`: `block_rect(block) -> tuple` (`(cx-w/2, cy-h/2, cx+w/2, cy+h/2)` from the block's `scenePos`, `w`, `h`).

- [ ] **Step 1: Write the failing GUI tests.** Blocks as in the exploration: A(0 in, 1 out) at (-300,0), B(1,1) at (0,150), C(2,1) at (300,-20), D(1,0) at (300,200).

```python
def test_moves_never_change_stored_corners(self):   # G1
    d.click(-260,0); d.click(-100,-100); before = d.conn_in_progress().connPoints[:]
    d.glide(-100,-100,-100,-40); d.glide(-100,-40,300,300)
    self.assertEqual(d.conn_in_progress().connPoints, before)
def test_corner_is_not_snapped(self):                # G7
    d.click(-260,0); d.click(-147,-83)
    self.assertIn((-147.0,-83.0), d.route_in_progress())
def test_one_click_one_corner(self):                 # G3
    d.click(-260,0); d.click(-100,-100)
    self.assertEqual(d.route_in_progress(), [(-260,0),(-100,0),(-100,-100)])
def test_hover_preview_equals_final(self):           # G2
    d.click(-260,0); d.glide(-260,0,-40,150); shown = d.shown_path_in_progress()
    d.click(-40,150); self.assertEqual(d.routes()[0], shown)
def test_enters_input_from_left(self):               # G4, p5 scenario
    d.click(-260,0); d.click(100,0); d.click(100,150); d.click(-40,150)
    r = d.routes()[0]; self.assertLess(r[-2][0], -40)
def test_draw_from_input_to_output(self):
    d.click(260,-40); d.glide(260,-40,40,150); d.click(40,150)
    r = d.routes()[0]; self.assertEqual((r[0], r[-1]), ((40,150),(260,-40)))
def test_draw_into_flipped_block(self): ...           # B flipped: last corner x > B.in x
def test_escape_cancels(self):
    d.click(-260,0); d.click(-100,-100); d.key(Qt.Key.Key_Escape)
    self.assertEqual(d.routes(), [])
def test_old_diagrams_load_unchanged(self): ...
```

For `test_old_diagrams_load_unchanged`: before changing any code, run a one-off script on this branch that loads every `Tests/diagrams/*.dgm` and `Tests/ControlDesign/**/*.dgm` and writes `{file: [route, …]}` to `Tests/gui/fixtures/routes_baseline.json`. Commit that file. The test loads each diagram and compares its routes with the baseline. `Driver` gets helpers: `routes()` returns the routes of finished connections, `conn_in_progress()` returns `editor.conn`, `route_in_progress()` returns `editor.conn.route()`, and `shown_path_in_progress()` returns the path elements as tuples.

- [ ] **Step 2: Run, expect the G1/G2/G3/G4/G7 tests to FAIL** with the behaviours seen in exploration. The baseline test passes.
- [ ] **Step 3: Implement.**
  - The previews call `wiring.preview` or `wiring.route_to_port` with `avoid=block_rect(port.parent)` and `show_route`. They never touch `connPoints`.
  - P08/P16 press on free space: `set_route(simplify(preview(fixed, cursor, 'h')))`, keeping the cursor point as `pos2` the way the code does today.
  - Pressing or releasing over an input: `set_route(route_to_port(...))`, then wire up the ports as `connectInPort` does today.
  - Release on free space does nothing (new handler in the `Fun` table), which removes the need for `firstTime` in states 3 and 4.
  - Drawing from an input uses the reversed route and `port_side(False, flipped)`.
  - Remove `gridPos` from the wire call sites listed in the spec and from `Connection.load`/`get_direction`.
- [ ] **Step 4: Run backend and GUI tests, expect PASS.**
- [ ] **Step 5: Commit** `editor: predictable, grid-free wire drawing`.

---

### Task 5: Branches (G5, G8)

**Files:** Modify `editor.py` (`itemByDraw`, `link2Connection`, `addConn`, P14, P15), `connection.py` (`update_path_draw2Conn`), `node.py` (`setPos`); Test `Tests/gui/test_wiring_gui.py`

**Interfaces:** Consumes `wiring.branch`, `segment_at`, `Connection.route/set_route/show_route`.

- [ ] **Step 1: Failing tests**

```python
# Mouse events land on whole pixels, so GUI tests use integer off-grid points such as 94.
def test_branch_keeps_preview_shape(self):           # G5
    wire_a_to_b(d); d.click(260,200); d.glide(260,200,-150,94)
    shown = d.shown_path_in_progress(); d.click(-150,94)
    for c in d.connections(): c.update_path()
    self.assertIn(shown, d.paths()); self.assertIn(shown, d.routes())
def test_branch_dot_on_junction(self):               # G8
    wire_a_to_b(d); d.click(260,200); d.click(-150,94)
    self.assertEqual(d.node_positions(), [(-150,94)])
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** `itemByDraw` returns a `Connection` again (uncomment it, excluding `self.conn`). The preview and `link2Connection` both call `wiring.branch(source.route(), cursor, tail, side)`, where `tail` is the in-progress route from its first corner to the input. `link2Connection` then calls `set_route` (that call was missing before). `addConn` (the right-click "Add connection" menu item) seeds the new connection from the same `branch` prefix. `Node.setPos` uses the exact point.
- [ ] **Step 4: PASS.** **Step 5: Commit** `editor: branches keep their shape, dot on junction`.

---

### Task 6: Dragging segments, hover highlight and cursor (G6, G12)

**Files:** Modify `connection.py` (`move`, `paint`, `__init__` with `setAcceptHoverEvents(True)`, new `hoverEnterEvent`/`hoverLeaveEvent`), `editor.py` (P12, P13, `setMouseInitDraw`); Test GUI

**Interfaces:** Consumes `wiring.move_segment`, `segment_at`, `port_side`. `Connection.hovered: bool` is read by `paint`.

- [ ] **Step 1: Failing tests**

```python
def test_drag_end_segment(self):                     # G6
    wire_a_to_b(d); d.drag(-200,0,-200,-60)
    self.assertEqual(d.routes()[0][:3], [(-260,0),(-240,0),(-240,-60)])
def test_drag_inner_horizontal_segment(self): ...    # route with middle horizontal, whole segment moves
def test_drag_is_not_snapped(self):
    wire_a_to_b(d); d.drag(-150,70,-83,70); self.assertEqual(d.routes()[0][1], (-83,0))
def test_hover_highlight_and_cursor(self):           # G12
    wire_a_to_b(d); d.move(-150,70)
    self.assertTrue(d.connections()[0].hovered)
    self.assertEqual(d.w.view.cursor().shape(), Qt.CursorShape.SizeHorCursor)
```

`Driver.drag(x0,y0,x1,y1)` = move, press, glide, release.

- [ ] **Step 2: FAIL.**
- [ ] **Step 3: Implement.** `Connection.move(npos, destPos)` becomes `set_route(move_segment(route(), i, pos, side1, side2))`, with `i` from `segment_at` and the sides from the port types and the blocks' `flip`. P12/P13 drop the `npos != 0 and npos != N` guard. In `paint`, a hovered wire uses pen width `LW + 1`, or a highlight colour if you prefer; the spec leaves the style open as long as it stays readable on white. `setMouseInitDraw` uses `SizeHorCursor` for vertical segments and `SizeVerCursor` for horizontal ones.
- [ ] **Step 4: PASS.** **Step 5: Commit** `connection: draggable segments, hover feedback`.

---

### Task 7: Wires follow a moved block (G15)

**Files:** Modify `connection.py` (`update_pos_from_ports`); Test GUI

**Interfaces:** Consumes `wiring.reroute_end`, `Editor.block_rect` (Task 4). For a single moved block, `update_pos_from_ports(moveFlag=False)` decides which end moved by comparing each port's `scenePos()` with the stored `pos1`/`pos2`. With `moveFlag=True` (several blocks moving together) it keeps today's translate-everything behaviour.

- [ ] **Step 1: Failing tests** (the p3 scenarios from exploration)

```python
def test_block_moved_down_keeps_shape(self):
    wire_a_to_b(d); d.drag(0,140,0,180)
    self.assertEqual(d.routes()[0], [(-260,0),(-150,0),(-150,190),(-40,190)])
def test_block_moved_behind_source_does_not_cross(self):
    wire_a_to_b(d); d.drag(0,140,-150,260)
    r = d.routes()[0]; self.assertLess(r[-2][0], r[-1][0])
    for a, b in zip(r, r[1:]): self.assertFalse(hits(a, b, d.block_rect('A')))
```

- [ ] **Step 2: FAIL** (the second test). **Step 3: Implement.** **Step 4: PASS.**
- [ ] **Step 5: Commit** `connection: re-route wire ends when a block moves`.

---

### Task 8: Selection and look (G10, G11, G13)

**Files:** Modify `editor.py` (P00, `connectInPort`, `connectOutPort`, `link2Connection`), `connection.py` (`paint`); Test GUI

- [ ] **Step 1: Failing tests**

```python
def test_hover_does_not_select(self):                # G10
    d.move(-300,0); self.assertEqual(d.w.scene.selectedItems(), [])
def test_new_wire_not_selected(self):                # G13
    wire_a_to_b(d); self.assertFalse(d.connections()[0].isSelected())
def test_arrowhead_drawn(self):                      # G11
    wire_a_to_b(d); img = d.grab_image()
    self.assertTrue(d.is_dark(img, -45, 152))       # inside the triangle, off the wire line and the port chevron
```

`Driver.is_dark(img, x, y)` maps the scene point to viewport pixels and checks for lightness < 100.

- [ ] **Step 2: FAIL.** **Step 3: Implement.** In P00, delete only the select/deselect lines and keep the cursor update. Call `setSelected(False)` on the finished connection. `paint` draws a filled triangle of size `PW` with its tip at `pos2`, pointing along the last segment, but only when `port2` is set.
- [ ] **Step 4: PASS.** Check by hand that right-click menus on blocks and wires still open, since they select explicitly. **Step 5: Commit** `editor: click-to-select, arrowheads, clean finish`.

---

### Task 9: Easier connecting (G16, G17)

**Files:** Modify `editor.py` (P01, P08, P14, `eventFilter` passes modifiers); Test GUI

**Interfaces:** Consumes `wiring.nearest_free_port`, `auto_route`, `port_side`, `Editor.block_rect`, `findBlockAt`.

- [ ] **Step 1: Failing tests**

```python
def test_drop_on_block_body_connects_nearest_free_input(self):   # G16
    d.click(-260,0); d.click(300,-30)                              # C's body, near in1 (y=-40)
    self.assertEqual(d.routes()[0][-1], (260,-40))
def test_drop_on_block_without_free_port(self):
    d.click(-260,0); d.click(-40,150)                               # A → B
    d.click(340,-20); d.click(0,150)                                # C.out onto B's body, B.in taken
    self.assertEqual(len(d.routes()), 1); self.assertEqual(d.w.editor.state, 3)
def test_ctrl_click_connects(self):                                 # G17
    d.click(-300,0); d.click(0,150, ctrl=True)
    r = d.routes()[0]; self.assertEqual((r[0], r[-1]), ((-260,0),(-40,150)))
def test_ctrl_click_is_undoable(self):
    d.click(-300,0); d.click(0,150, ctrl=True); d.key(Qt.Key.Key_Z, ctrl=True)
    self.assertEqual(d.routes(), [])
```

- [ ] **Step 2: FAIL.**
- [ ] **Step 3: Implement.**
  - When pressing or releasing while drawing, if there is no port under the cursor, look for a block under it. Pick the nearest free port of the needed kind with `nearest_free_port`. If one exists, finish the wire to it; otherwise treat the click as a corner.
  - Ctrl+click in P01: if exactly one block is selected, it has a free output, and a different block is under the cursor with a free input, call `scene.DgmToUndo()`, then create a `Connection` routed with `auto_route` and register it on both ports the way `connectInPort` does.
- [ ] **Step 4: PASS.** **Step 5: Commit** `editor: drop-on-block and ctrl+click connecting`.

---

### Task 10: Shortcuts (G14)

**Files:** Modify `pyEdit.py` (Save As shortcut, new `selectAllAction` in the Edit menu), `editor.py` (`eventFilter` key handling); Test GUI

- [ ] **Step 1: Failing tests**

```python
def test_save_as_shortcut(self):
    self.assertEqual(d.w.saveFileAsAction.shortcut().toString(), 'Ctrl+Shift+S')
def test_ctrl_a_selects_all(self):
    d.key(Qt.Key.Key_A, ctrl=True); self.assertEqual(len(d.selected_blocks()), 4)
def test_ctrl_i_flips_selected(self):
    d.click(0,150); d.key(Qt.Key.Key_I, ctrl=True); self.assertTrue(d.block('B').flip)
def test_space_fits_view(self):
    d.w.view.scale(0.2,0.2); d.key(Qt.Key.Key_Space)
    vis = d.w.view.mapToScene(d.w.view.viewport().rect()).boundingRect()
    self.assertTrue(vis.contains(d.w.scene.itemsBoundingRect()))
```

- [ ] **Step 2: FAIL.**
- [ ] **Step 3: Implement.**
  - Change Save As to `shortcut='Ctrl+Shift+S'`.
  - Select All selects every `Block` in the scene.
  - Ctrl+I calls `scene.DgmToUndo()` once, then toggles `flip` and calls `setFlip()` on each selected block, as `Editor.flipBlock` does. Then it calls `redrawSelectedItems()` and `redrawNodes()`.
  - Space calls `view.fitInView(scene.itemsBoundingRect().adjusted(-20,-20,20,20), Qt.AspectRatioMode.KeepAspectRatio)`.
  - Keys go through `eventFilter` and are ignored while a wire is being drawn.
- [ ] **Step 4: PASS.** Run the full backend and GUI suites. Then open the app once with `./pysim-run.sh` and draw a few wires by hand.
- [ ] **Step 5: Commit** `editor: Simulink-style shortcuts`.
