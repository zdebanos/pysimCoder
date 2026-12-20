# Wire drawing rework — design

Date: 2026-12-20 · Worktree `pysimCoder-gui-connection-rework`, branch `gui-connection-rework`

## Intent

Drawing wires in the block editor feels strange. Headless experiments (real mouse
events into an offscreen editor) found concrete causes: previews that rewrite the
stored route, shapes that flip while you drag, branches that change shape after
they are drawn, and an invisible 10 px grid on wire corners. The user wants these
fixed, wires freed from the grid, and a handful of small changes that make the
editor feel more like Simulink. These are meant as minor, targeted changes, not a
rewrite of the editor.

## Goals

1. **Wire drawing behaves predictably**
   - G1. The preview never changes the stored corners. Moving the mouse back over
     the wire must not delete a corner that was already clicked.
   - G2. The preview keeps one shape rule: the next bend continues from the
     direction of the last segment. The shape is the same in free space and when
     hovering the target port.
   - G3. One click adds one corner. A press followed by a release at the same spot
     must not add it twice.
   - G4. A wire always reaches an input port from the port's outer side: from the
     left, or from the right when the block is flipped. It never crosses the
     target block.
   - G5. A branch keeps exactly the shape the preview showed after redraw, save
     and reload. Hovering an existing wire while drawing from an input shows the
     branch preview.
   - G6. Every segment can be dragged, including the ones that touch a port; the
     port end gets a new short stub to stay orthogonal. Horizontal segments move
     fully (fixes the swallowed `NameError` in `Connection.move`).
2. **Wires don't snap to the grid** (approach A)
   - G7. Wire corners, dragged segments and branch points use exact mouse
     coordinates.
   - G8. The branch dot (`Node`) is placed exactly on the junction.
   - G9. Blocks keep snapping to the grid (move, resize, port spacing, paste).
3. **Simulink-like changes** (chosen: all small items, wires follow moved block,
   easier connecting)
   - G10. Hovering doesn't select. Only a click or a rubber band selects.
   - G11. A connected wire ends in a filled arrowhead at the input port.
   - G12. A wire highlights while the mouse is over it. Over a draggable segment
     the cursor shows its drag direction (↔ for vertical segments, ↕ for
     horizontal ones).
   - G13. A just-finished wire isn't left selected (dashed).
   - G14. Shortcuts: Ctrl+I flips the selected blocks, Space fits the diagram to
     the window, Ctrl+A selects all, and Save As moves to Ctrl+Shift+S.
   - G15. When a block moves, the wire ends attached to it are re-routed. Corners
     away from the moved block are kept. If the old end would go backwards through
     a block or the wrong side of a port, a fresh orthogonal end replaces it.
   - G16. Dropping a wire end anywhere on a block connects it to that block's
     nearest free port of the right kind (input when drawing from an output, and
     the reverse).
   - G17. With one block selected, Ctrl+click on a second block connects the
     first free output of the first block to the nearest free input of the second,
     with an automatic orthogonal route.

## Non-goals

- Rotating blocks (only flipping exists; rotation would put ports on top or
  bottom, which is a separate feature). Ctrl+R is not added.
- Redo, Ctrl+drag branching, automatic routing around obstacles, signal names on
  wires, alignment guides, and removing block snapping (approach B).
- Changes to the `.dgm` format. Connections keep `pos1`, `pos2` and `points`.

## Anti-goals

- Old diagrams look different on load. Existing files must open with the same
  wire shapes, since their points are already on the grid.
- Rewriting the editor state machine or restyling files. Per the project's
  minimal-edit rule, only the functions named here change.
- Routing logic tied up in Qt code that can only be tested by clicking.

## Constraints

- Logic lives in a Qt-free backend module; the GUI layer converts `QPointF` ↔
  tuples and calls it. Acceptance tests for the logic run without Qt:
  `python -m unittest discover -s Tests/unit -v`.
- GUI behaviour is checked by the headless harness pattern used in exploration:
  `QT_QPA_PLATFORM=offscreen`, `QMouseEvent`s sent to `view.viewport()`, with
  `PYSUPSICTRL` set to this worktree.
- PyQt6 / PySide6 / PyQt5 all go through `supsisim.qtvers`; use only names
  exported there.

## Approaches considered (grid)

- **A. Free wires, snapped blocks — chosen.** About 15 one-line call sites. The
  headless spike showed routes, segment drag, block move and save/reload all
  work with snapping off; only the branch dot broke (G8).
- B. No snapping anywhere. Blocks would rarely line up, leaving 1–3 px jogs in
  wires unless alignment guides are added. Too big for "minor".
- C. Keep the grid, show it or make it finer. Doesn't remove what the user
  dislikes.

## Design

### Backend: `toolbox/supsisim/supsisim/wiring.py` (new, Qt-free)

Points are `(x, y)` float tuples. A route is the full list
`[port1, corner…, port2]`. All functions are pure: they return new lists and
never change their inputs.

- `simplify(route)` drops repeated points and middle points of collinear runs.
  It keeps both ends.
- `preview(fixed, cursor, start_dir)` returns the fixed part plus up to two new
  points ending at the cursor. The bend continues in the direction of the last
  fixed segment (`start_dir` when there is only the port). This is G1 and G2.
- `route_to_port(fixed, port, side)` finishes a route into a port. `side` is +1
  for an input entered from the left, −1 for a flipped block. It adds a stub of
  `STUB` (20 px) outside the port and the bends needed to reach it (G4). The
  reverse direction (drawing from an input to an output) is the same function
  with the route reversed.
- `auto_route(src, dst, src_side, dst_side)` gives the default Z route, or a
  U-shaped route with stubs when the output is to the right of the input. Used by
  G17 and by G15's fallback.
- `branch(source_route, at, tail)` builds the route of a branch that leaves
  `source_route` at point `at` (projected exactly onto the nearest segment) and
  continues through the `tail` points (G5).
- `move_segment(route, i, pos)` moves segment `i`. For an end segment it inserts
  a stub so the port end stays orthogonal (G6).
- `reroute_end(route, which, new_port, side)` implements G15.
- `nearest_free_port(ports, pt)` takes `[(id, (x, y), free)]` and returns the id
  of the closest free port (G16, G17).
- `segment_at(route, pt, tol)` returns `(i, orientation)` for hit-testing and
  cursors (G12).

### GUI changes (targeted)

- `connection.py`: the `update_path_draw*` previews call `wiring.preview` or
  `wiring.route_to_port` and only call `setPath`, never touching `connPoints`.
  `move` becomes a wrapper around `wiring.move_segment`. `update_pos_from_ports`
  uses `wiring.reroute_end`. `get_direction` and `load` stop snapping. `paint`
  draws the arrowhead and the hover highlight. Hover events are enabled.
- `editor.py`: remove `gridPos` from the wire call sites (`connectInPort`,
  `connectOutPort`, `addConn`, `link2Connection`, P01, P08, P10, P12, P13, P14,
  P16). Commit points once per click by ignoring the release when it is at the
  press position (G3). `link2Connection` uses `wiring.branch` and calls
  `update_path`; `itemByDraw` returns wires again for the branch preview (G5).
  P00 stops selecting on hover (G10). Clear selection after connecting (G13).
  Port lookup on release falls back to block lookup plus
  `wiring.nearest_free_port` (G16). Ctrl+click handling for G17 goes in P01, and
  the new keys go in `eventFilter` (G14).
- `node.py`: `setPos` doesn't snap (G8).
- `pyEdit.py`: change the Save As shortcut and add a Select All action (G14).

## Left to the builder

- Exact stub length and arrowhead size (start at `STUB = 20` and a 6 px
  arrowhead, matching `PW`).
- Hover-highlight style (thicker pen or a colour). Keep it legible on white.
- Whether `clean`, `cleanXY` and `cleanPts` are replaced by `wiring.simplify` at
  their call sites or left as they are where they are harmless (the `save` path).
  Prefer the smaller change.

## My calls (for the user to check)

- Ctrl+R and redo were dropped (see Non-goals), although my earlier summary
  listed them under the small items.
- Ctrl+A becomes Select All, as in Simulink and most apps. Save As moves to
  Ctrl+Shift+S.
- The minimum stub length for a wire entering or leaving a port is 20 px.
