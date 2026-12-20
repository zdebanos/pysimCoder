# Plotting System Rework Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace pysimCoder's ad-hoc plotting paths with one Run mechanism (block `preRun` hooks start listeners that log to per-run text files), one tailing plotter opened by a block's `onDoubleClick` hook, a framed wire format for the three TCP/UDP sender blocks, and a Scope Sim block.

**Architecture:** A new Qt-free package `supsisim.runtime` holds the frame parser, data-file writer/tailer, block context, run directory, hook registry, listeners, launchers and the run session. The code generator (`RCPgen.genCode`) writes a resolved `context.json` into the run directory. The editor stays thin: it writes `tmp.py` as today, hands a `RunConfig` to `RunSession` on a worker thread, and dispatches double-clicks to `onDoubleClick` hooks. The plotter is a standalone pyqtgraph program started as a subprocess.

**Tech Stack:** Python 3 (stdlib `socket`, `threading`, `subprocess`, `json`, `struct`, `unittest`), PyQt via `supsisim.qtvers`, pyqtgraph, C (gcc, POSIX sockets, pthreads).

**Spec:** `docs/superpowers/specs/2026-12-20-plotting-system-rework-design.md`

## Global Constraints

- Hook names are exactly `preRun(ctx)` and `onDoubleClick(ctx)`, defined at module level in `resources/blocks/rcpBlk/<lib>/<file>.py`. Existing block functions, their names and parameter strings are not changed.
- Run and double-click code must not contain any block name; they find hooks only by function-name lookup and `getattr`.
- Frame: 5 bytes ASCII `pysim`, 8 bytes `double` time from `get_run_time()`, then `nin` doubles; native byte order (little-endian on every supported target); no padding; size `13 + 8*nin`. Applies only to UDPsocketTx, TCPsocketTXRX, TCPsocketAsync (outgoing direction).
- Data file: `<TMPDIR>/pysimCoder/<diagram>_<timestamp>/<blockCodeName>.txt`; first line `# time <name0> <name1> …`, then one line per sample `time v0 v1 …`, single-space separated, numbers formatted `%.12g`.
- Sim templates are exactly `sim.tmf` and `fmusim.tmf`; every other template is listen-only.
- Listeners bind `0.0.0.0` on the block's `Port` parameter.
- `PYSIM_RUN_DIR` is the environment variable carrying the run directory to the build and to the model.
- Core logic is Qt-free and tested with `unittest`, run from the repo root as `python -m unittest discover -s Tests/unit -v` (the existing style in `Tests/unit/test_dgmformat.py`: set `PYSUPSICTRL`, insert `toolbox/supsisim` into `sys.path`).
- Block bugs listed as non-goals in the spec are not fixed.

## Review Focus

- **Two blocks on the same port, or a port already in use:** the second `preRun` raises `OSError`; Run reports it naming the block and carries on with the rest. Pinned in Task 10 (`test_hook_error_does_not_abort_run`).
- **Double-click before any run, or before data arrives:** the plotter opens, says "no data yet" and keeps polling until the file appears. Pinned in Task 2 (`test_tail_missing_file_returns_nothing`) and Task 8 (`test_open_plotter_with_missing_file_still_launches`).
- **The model dies at start (connect refused, crash):** Run stops all listeners and reports the exit code; nothing is left listening. Pinned in Task 10 (`test_model_failure_stops_handles_and_reports`).
- **The plotter reads while the listener is mid-line:** a partial last line is never returned as a row. Pinned in Task 2 (`test_tail_holds_back_partial_line`).
- **Listen-only mode, user restarts the model:** the TCP listener accepts the new connection and appends to the same file. Pinned in Task 5 (`test_tcp_listener_accepts_reconnect`).

---

## File Structure

Create:
- `toolbox/supsisim/supsisim/runtime/__init__.py` — empty package marker.
- `toolbox/supsisim/supsisim/runtime/frame.py` — frame constants, `packFrame`, `FrameParser`, `parseDatagram`.
- `toolbox/supsisim/supsisim/runtime/datafile.py` — `headerLine`, `formatRow`, `DataFileWriter`, `DataFileTail`.
- `toolbox/supsisim/supsisim/runtime/context.py` — `BlockContext`, `inputNames`, `ctxString`, `resolveCtxPlaceholders`, `writeContextFile`, `loadContexts`, `contextForBlock`.
- `toolbox/supsisim/supsisim/runtime/rundir.py` — `RUNS_BASE`, `newRunDir`, `newestRunDir`.
- `toolbox/supsisim/supsisim/runtime/hooks.py` — `PRE_RUN`, `ON_DOUBLE_CLICK`, `HookRegistry`.
- `toolbox/supsisim/supsisim/runtime/listeners.py` — `TcpFrameListener`, `UdpFrameListener`, `startTcpListener`, `startUdpListener`.
- `toolbox/supsisim/supsisim/runtime/viewers.py` — `plotterArgv`, `openPlotter`.
- `toolbox/supsisim/supsisim/runtime/launcher.py` — `LocalProcessLauncher`, `NoLauncher`.
- `toolbox/supsisim/supsisim/runtime/session.py` — `SIM_TEMPLATES`, `isSimTemplate`, `RunConfig`, `RunSession`.
- `toolbox/supsisim/supsisim/plotter.py` — the plotter GUI (`python -m supsisim.plotter`).
- `toolbox/supsisim/supsisim/runui.py` — `RunController(QObject)`, the thin Qt bridge to `RunSession`.
- `CodeGen/Common/include/pysim_frame.h` — C frame helpers.
- `CodeGen/Common/os_compatible_dev/scopeSim.c` — Scope Sim block.
- `resources/blocks/blocks/output/ScopeSim.xblk`, `resources/blocks/rcpBlk/output/scopeSimBlk.py`.
- `Tests/unit/test_runtime_frame.py`, `test_runtime_datafile.py`, `test_runtime_context.py`, `test_runtime_hooks.py`, `test_runtime_listeners.py`, `test_runtime_session.py`, `test_runtime_viewers.py`, `test_c_blocks.py`.
- `Tests/unit/c_drivers/udp_driver.c`, `tcp_txrx_driver.c`, `tcp_async_driver.c`, `scope_sim_driver.c`.
- `Tests/unit/rcpblk_fixture/fakelib/fakeBlk.py` (hook registry fixture).
- `Tests/unit/migrate_rt_plot.py` — one-off migration script, deleted after use (Task 13).

Modify:
- `toolbox/supsisim/supsisim/RCPgen.py` (`genCode` start).
- `CodeGen/Common/os_compatible_dev/posix/UDPsocketTx.c`, `TCPsocketTxRx.c`, `TCPsocketAsync.c`.
- `resources/blocks/rcpBlk/Communication/UDPsocketTxBlk.py`, `TCPsocketTxBlk.py`, `TCPsocketAsyncBlk.py` (hooks appended).
- `BlockEditor/PlotJugglerInterface.py` (TCP/UDP receivers).
- `toolbox/supsisim/supsisim/scene.py` (`codegen`, `simrun`, new `openBlock`), `editor.py` (`P03`, `paramsBlock`, SHV variant), `pyEdit.py` (`runAct`).
- `CodeGen/sim/devices/Makefile`, `CodeGen/LinuxRT/devices/Makefile`, `BlockEditor/README.md`.
- 12 diagrams under `Tests/ControlDesign/` (Task 13).

---

### Task 1: Frame format (Python)

**Files:**
- Create: `toolbox/supsisim/supsisim/runtime/__init__.py`, `toolbox/supsisim/supsisim/runtime/frame.py`
- Test: `Tests/unit/test_runtime_frame.py`

**Interfaces:**
- Produces:
  - `FRAME_MAGIC: bytes = b"pysim"`, `FRAME_HEADER_LEN: int = 13`
  - `frameSize(nin: int) -> int`
  - `packFrame(t: float, values: Sequence[float]) -> bytes` (`'<5sd' + 'd'*nin`)
  - `class FrameParser: __init__(self, nin: int); feed(self, data: bytes) -> list[tuple[float, tuple[float, ...]]]`
  - `parseDatagram(data: bytes, nin: int) -> tuple[float, tuple[float, ...]] | None`

- [ ] **Step 1: Write the failing tests** (header as in `test_dgmformat.py`: set `PYSUPSICTRL`, `sys.path.insert(0, <root>/toolbox/supsisim)`)

```python
class FrameTest(unittest.TestCase):
    def test_frame_size(self):
        self.assertEqual(frameSize(3), 13 + 24)

    def test_pack_layout(self):
        b = packFrame(1.5, [2.0, -3.0])
        self.assertEqual(b[:5], b"pysim")
        self.assertEqual(struct.unpack('<d', b[5:13])[0], 1.5)
        self.assertEqual(len(b), frameSize(2))

    def test_single_frame(self):
        p = FrameParser(2)
        self.assertEqual(p.feed(packFrame(0.1, [1.0, 2.0])), [(0.1, (1.0, 2.0))])

    def test_split_byte_by_byte(self):
        p, out = FrameParser(1), []
        for byte in packFrame(0.0, [7.0]) + packFrame(0.5, [8.0]):
            out += p.feed(bytes([byte]))
        self.assertEqual(out, [(0.0, (7.0,)), (0.5, (8.0,))])

    def test_resync_after_garbage(self):
        p = FrameParser(1)
        out = p.feed(b"xx" + packFrame(1.0, [1.0]) + packFrame(2.0, [2.0]))
        self.assertEqual([t for t, _ in out], [1.0, 2.0])

    def test_false_magic_in_garbage_is_skipped(self):
        p = FrameParser(1)
        data = b"pysimjunkjunk" + packFrame(1.0, [1.0]) + packFrame(2.0, [2.0])
        self.assertEqual([t for t, _ in p.feed(data)], [1.0, 2.0])

    def test_datagram(self):
        self.assertEqual(parseDatagram(packFrame(3.0, [4.0]), 1), (3.0, (4.0,)))
        self.assertIsNone(parseDatagram(packFrame(3.0, [4.0]), 2))   # wrong length
        self.assertIsNone(parseDatagram(b"x" * frameSize(1), 1))     # no magic
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m unittest Tests.unit.test_runtime_frame -v` (from repo root; if `Tests` is not a package, use `python -m unittest discover -s Tests/unit -p 'test_runtime_frame.py' -v`)
Expected: FAIL, `ModuleNotFoundError: No module named 'supsisim.runtime'`

- [ ] **Step 3: Implement `frame.py`**

`FrameParser` keeps a `bytearray`. Algorithm for `feed`:
```
append data; loop:
  i = buf.find(MAGIC); if i < 0: keep last 4 bytes, return
  drop buf[:i]
  if len(buf) < fs: return
  if len(buf) >= fs + 5 and buf[fs:fs+5] != MAGIC: drop 1 byte; continue   # false magic
  unpack buf[:fs], append, drop fs bytes
```

- [ ] **Step 4: Run tests, expect PASS** (same command)

- [ ] **Step 5: Commit**

```bash
git add toolbox/supsisim/supsisim/runtime/__init__.py toolbox/supsisim/supsisim/runtime/frame.py Tests/unit/test_runtime_frame.py
git commit -m "runtime: pysim stream frame parser"
```

---

### Task 2: Data file writer and tailer

**Files:**
- Create: `toolbox/supsisim/supsisim/runtime/datafile.py`
- Test: `Tests/unit/test_runtime_datafile.py`

**Interfaces:**
- Produces:
  - `headerLine(names: Sequence[str]) -> str` returns `"# time n0 n1\n"`
  - `formatRow(t: float, values: Sequence[float]) -> str` uses `%.12g`, single spaces, trailing `\n`
  - `class DataFileWriter: __init__(self, path: str, names: Sequence[str])` (creates parent dirs, writes header); `write(self, t, values)`; `flush(self)`; `close(self)`
  - `class DataFileTail: __init__(self, path: str)`; `header(self) -> list[str] | None` (channel names, once read); `readRows(self) -> list[tuple[float, ...]]` (new complete rows since last call; `[]` if the file does not exist)

- [ ] **Step 1: Write the failing tests**

```python
def test_header_and_row_format(self):
    self.assertEqual(headerLine(["a", "b"]), "# time a b\n")
    self.assertEqual(formatRow(0.1, [1, 2.5]), "0.1 1 2.5\n")

def test_writer_output_loads_with_numpy(self):
    path = os.path.join(self.tmp, "x", "blk.txt")
    w = DataFileWriter(path, ["a"]); w.write(0.0, [1.0]); w.write(0.1, [2.0]); w.close()
    self.assertEqual(numpy.loadtxt(path).tolist(), [[0.0, 1.0], [0.1, 2.0]])

def test_tail_incremental(self):
    # write header + 1 row, readRows -> 1 row; append 1 row, readRows -> only the new row
    ...
    self.assertEqual(tail.header(), ["a"])

def test_tail_holds_back_partial_line(self):
    # file contains header, "0 1\n", then "0.1 2" without newline
    self.assertEqual(tail.readRows(), [(0.0, 1.0)])
    # append "\n" -> next readRows returns [(0.1, 2.0)]

def test_tail_missing_file_returns_nothing(self):
    tail = DataFileTail(os.path.join(self.tmp, "nope.txt"))
    self.assertEqual(tail.readRows(), [])
    self.assertIsNone(tail.header())
```

- [ ] **Step 2: Run, expect FAIL** (`python -m unittest discover -s Tests/unit -p 'test_runtime_datafile.py' -v`)
- [ ] **Step 3: Implement `datafile.py`.** `DataFileTail` keeps a byte offset, opens/reads/closes on each call, and keeps an unterminated remainder until a newline arrives.
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `git commit -m "runtime: data file writer and tailer"` (add both files)

---

### Task 3: Block context and code-generator integration

**Files:**
- Create: `toolbox/supsisim/supsisim/runtime/context.py`
- Modify: `toolbox/supsisim/supsisim/RCPgen.py` (first lines of `genCode`)
- Test: `Tests/unit/test_runtime_context.py`

**Interfaces:**
- Consumes: `RCPblk` (`.name`, `.pin`, `.pout`, `.params_list` of `RcpParam(name, value, type)`).
- Produces:
  - `CTX_PLACEHOLDER = "$pysimctx$"`, `CONTEXT_FILE = "context.json"`
  - `@dataclass class BlockContext: name: str; nin: int; nout: int; inputNames: list[str]; Ts: float; params: list[dict]; runDir: str` with property `dataFile -> os.path.join(runDir, name + ".txt")` and `param(self, name: str)` (matches `p["name"].strip()` against `name.strip()`, returns its `value`, raises `KeyError`)
  - `inputNames(blocks: list[RCPblk]) -> dict[str, list[str]]`: for each input node, find the source block whose `pout` contains it. Name = the source's `name`, plus `":<k>"` (1-based output index) when the source has more than one output. Fallback `"u<i>"` when no source is found.
  - `ctxString(name: str, names: list[str]) -> str`: `" ".join([name, *names])`
  - `resolveCtxPlaceholders(blocks) -> None`: every STR param whose value equals `CTX_PLACEHOLDER` gets `ctxString(blk.name, inputNames(blocks)[blk.name])`
  - `writeContextFile(runDir: str, blocks, Ts: float) -> str` writes `{"Ts": Ts, "blocks": {name: {"nin", "nout", "inputNames", "params": [{"name","value","type"}]}}}`. Values are JSON-converted with numpy arrays → lists, other unknown objects → `str`.
  - `loadContexts(runDir: str) -> dict[str, BlockContext]` (`{}` if the file is missing)
  - `contextForBlock(runDir: str, name: str) -> BlockContext` (from the file, or an empty context with `nin=nout=0`, `inputNames=[]`, `Ts=0.0`, `params=[]` when absent)
- `genCode` change: as its first statements call `resolveCtxPlaceholders(blocks)`, then, when `environ.get("PYSIM_RUN_DIR")` is set, `writeContextFile(environ["PYSIM_RUN_DIR"], blocks, Tsamp)`.

- [ ] **Step 1: Write the failing tests** using real `RCPblk` objects:

```python
def blk(name, fcn, pin, pout, params=()):
    b = RCPblk(fcn, pin, pout, [0, 0], 1, list(params)); b.name = name; return b

def test_input_names_single_and_multi_output(self):
    src1 = blk("Gain_3", "matmult", [], [1])
    src2 = blk("Sys_0", "css", [], [2, 3])
    sink = blk("Scope_Sim_5", "scopeSim", [1, 3], [])
    self.assertEqual(inputNames([src1, src2, sink])["Scope_Sim_5"], ["Gain_3", "Sys_0:2"])

def test_placeholder_resolved(self):
    p = RcpParam("Context", CTX_PLACEHOLDER, RcpParam.Type.STR)
    sink = blk("Scope_Sim_5", "scopeSim", [1], [], [p])
    resolveCtxPlaceholders([blk("Gain_3", "matmult", [], [1]), sink])
    self.assertEqual(p.value, "Scope_Sim_5 Gain_3")

def test_context_roundtrip(self):
    params = [RcpParam("IP Addr", "127.0.0.1", RcpParam.Type.STR), RcpParam(" Port", 5005, RcpParam.Type.INT)]
    udp = blk("UDPsocketTx_1", "UDPsocketTx", [1], [], params)
    writeContextFile(self.tmp, [blk("Gain_3", "matmult", [], [1]), udp], 0.01)
    ctx = loadContexts(self.tmp)["UDPsocketTx_1"]
    self.assertEqual((ctx.nin, ctx.Ts, ctx.param("Port"), ctx.inputNames), (1, 0.01, 5005, ["Gain_3"]))
    self.assertEqual(ctx.dataFile, os.path.join(self.tmp, "UDPsocketTx_1.txt"))

def test_numpy_values_serialised(self):
    # param value numpy.array([1.0, 2.0]) round-trips as [1.0, 2.0]

def test_context_for_missing_run(self):
    ctx = contextForBlock(os.path.join(self.tmp, "none"), "X_1")
    self.assertEqual((ctx.nin, ctx.inputNames), (0, []))
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement `context.py` and the two lines in `genCode`** (import from `supsisim.runtime.context`).
- [ ] **Step 4: Run, expect PASS**; also run `python -m unittest discover -s Tests/unit -v` to confirm `test_dgmformat` still passes.
- [ ] **Step 5: Commit** `git commit -m "runtime: block context file written by genCode"`

---

### Task 4: Run directories and hook registry

**Files:**
- Create: `toolbox/supsisim/supsisim/runtime/rundir.py`, `toolbox/supsisim/supsisim/runtime/hooks.py`, `Tests/unit/rcpblk_fixture/fakelib/fakeBlk.py`, `Tests/unit/rcpblk_fixture/brokenlib/brokenBlk.py`
- Test: `Tests/unit/test_runtime_hooks.py`

**Interfaces:**
- Produces:
  - `RUNS_BASE = os.path.join(supsisim.const.TMPDIR, "pysimCoder")`
  - `newRunDir(diagram: str, base: str = RUNS_BASE, now: datetime | None = None) -> str`: creates `<base>/<diagram>_<YYYYmmdd-HHMMSS>`, adding a `-2`, `-3`, … suffix on collision
  - `newestRunDir(diagram: str, base: str = RUNS_BASE) -> str | None`: the newest by mtime among directories named `<diagram>_*`
  - `PRE_RUN = "preRun"`, `ON_DOUBLE_CLICK = "onDoubleClick"`
  - `class HookRegistry: __init__(self, rcpBlkDir: str)`; `load(self) -> None` (lazy, idempotent); `has(self, funcName: str) -> bool`; `get(self, funcName: str, hook: str) -> Callable | None`; `errors: list[str]`
- Registry rule: import every `<rcpBlkDir>/<folder>/<file>.py` as module `<folder>.<file>`, the same way the generated `tmp.py` does, with `rcpBlkDir` on `sys.path`. Map each callable attribute whose `__module__` equals that module's name to the module. Imported helpers are therefore excluded. An import failure appends `"<module>: <exception>"` to `errors` and is skipped.

- [ ] **Step 1: Write the failing tests.** `fakelib/fakeBlk.py` defines `fakeBlk()`, `preRun(ctx)` returning `"pre"`, and `from os.path import join` (an imported helper). It has no `onDoubleClick`. `brokenlib/brokenBlk.py` contains `raise ImportError("boom")`.

```python
def test_hook_found_by_function_name(self):
    r = HookRegistry(FIXTURE); r.load()
    self.assertEqual(r.get("fakeBlk", PRE_RUN)(None), "pre")
    self.assertIsNone(r.get("fakeBlk", ON_DOUBLE_CLICK))
    self.assertIsNone(r.get("join", PRE_RUN))          # imported helper not mapped
    self.assertIsNone(r.get("unknownBlk", PRE_RUN))

def test_broken_module_reported_not_fatal(self):
    r = HookRegistry(FIXTURE); r.load()
    self.assertTrue(any("brokenBlk" in e for e in r.errors))

def test_real_rcpblk_tree_loads(self):
    r = HookRegistry(os.path.join(ROOT, "resources", "blocks", "rcpBlk")); r.load()
    self.assertTrue(r.has("printBlk"))
    self.assertTrue(r.has("TCPsocketTxRxBlk"))   # defined in TCPsocketTxBlk.py: name != file
    self.assertTrue(r.has("scopeStream") or not os.path.exists(
        os.path.join(ROOT, "resources", "blocks", "rcpBlk", "output", "scopeStream.py")))

def test_new_run_dir_unique_and_newest(self):
    now = datetime(2026, 12, 20, 10, 0, 0)
    a = newRunDir("dgm", self.tmp, now); b = newRunDir("dgm", self.tmp, now)
    self.assertNotEqual(a, b); self.assertTrue(os.path.basename(a).startswith("dgm_20261220-100000"))
    os.utime(a, (1e9 + 10, 1e9 + 10)); os.utime(b, (1e9, 1e9))
    self.assertEqual(newestRunDir("dgm", self.tmp), a)
    self.assertIsNone(newestRunDir("other", self.tmp))
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement both modules**
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `git commit -m "runtime: run directories and generic hook registry"`

---

### Task 5: TCP and UDP frame listeners

**Files:**
- Create: `toolbox/supsisim/supsisim/runtime/listeners.py`
- Test: `Tests/unit/test_runtime_listeners.py`

**Interfaces:**
- Consumes: `FrameParser`, `parseDatagram` (Task 1); `DataFileWriter` (Task 2); `BlockContext` (Task 3).
- Produces:
  - `class TcpFrameListener: __init__(self, path: str, names: list[str], nin: int, port: int, host: str = "0.0.0.0")`. The socket is bound and listening when the constructor returns (bind errors raise `OSError`). A daemon thread accepts one connection at a time and returns to accepting after a disconnect, appending to the same file. `port` (property) is the bound port, so tests can pass `0`. `stop(self)` closes the sockets, joins the thread and closes the file.
  - `class UdpFrameListener` with the same signature; one datagram is one frame; invalid datagrams are dropped.
  - `startTcpListener(ctx: BlockContext) -> TcpFrameListener | None`: returns `None` when `ctx.nout > 0`. Otherwise path `ctx.dataFile`, names `ctx.inputNames` (fallback `u0…` when empty), `ctx.nin`, `int(ctx.param("Port"))`.
  - `startUdpListener(ctx: BlockContext) -> UdpFrameListener`
- The writer is flushed after each processed `recv` batch. Threads use socket timeouts (≤ 0.2 s) so `stop()` returns promptly.

- [ ] **Step 1: Write the failing tests**

```python
def test_tcp_listener_writes_rows(self):
    l = TcpFrameListener(self.path, ["a", "b"], 2, 0)
    with socket.create_connection(("127.0.0.1", l.port)) as s:
        s.sendall(packFrame(0.0, [1, 2]) + packFrame(0.1, [3, 4]))
    wait_for_rows(self.path, 2); l.stop()
    self.assertEqual(open(self.path).read().splitlines(), ["# time a b", "0 1 2", "0.1 3 4"])

def test_tcp_listener_accepts_reconnect(self):
    # two consecutive connections, one frame each -> file has 2 rows

def test_udp_listener_writes_rows_and_drops_bad(self):
    # send valid datagram, then b"garbage", then valid -> 2 rows

def test_port_in_use_raises(self):
    a = TcpFrameListener(self.path, ["a"], 1, 0)
    with self.assertRaises(OSError):
        TcpFrameListener(self.path + "2", ["a"], 1, a.port)
    a.stop()

def test_start_tcp_listener_skips_blocks_with_outputs(self):
    ctx = BlockContext("T_1", 1, 1, ["a"], 0.01, [{"name": "Port", "value": 0, "type": 1}], self.tmp)
    self.assertIsNone(startTcpListener(ctx))

def test_stop_is_prompt(self):
    # stop() with no client connected returns in < 1 s
```

(`wait_for_rows` is a small polling helper in the test file, 2 s timeout.)

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement `listeners.py`.** Set `SO_REUSEADDR` on TCP only, so a genuinely busy port still fails on Linux/macOS.
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `git commit -m "runtime: framed TCP/UDP listeners logging to data files"`

---

### Task 6: Frame the three C sender blocks

**Files:**
- Create: `CodeGen/Common/include/pysim_frame.h`, `Tests/unit/c_drivers/udp_driver.c`, `Tests/unit/c_drivers/tcp_txrx_driver.c`, `Tests/unit/c_drivers/tcp_async_driver.c`
- Modify: `CodeGen/Common/os_compatible_dev/posix/UDPsocketTx.c`, `TCPsocketTxRx.c`, `TCPsocketAsync.c`
- Test: `Tests/unit/test_c_blocks.py`

**Interfaces:**
- Consumes: Python `TcpFrameListener`/`UdpFrameListener` (Task 5) as the receivers in the tests.
- Produces (`pysim_frame.h`, header-only, `static inline`):
  - `#define PYSIM_FRAME_MAGIC "pysim"`, `#define PYSIM_FRAME_MAGIC_LEN 5`, `#define PYSIM_FRAME_HEADER_LEN 13`
  - `size_t pysim_frame_size(int nin)`
  - `size_t pysim_frame_pack(char *buf, double t, const double *values, int nin)` (`memcpy` magic, time, values; returns the frame size)
- Block changes:
  - UDPsocketTx: one `sendto` of one frame per `CG_OUT`.
  - TCPsocketTxRx: send one full frame per `CG_OUT` (loop until all bytes are sent). The read-back of `nout` raw doubles is unchanged.
  - TCPsocketAsync: the ring buffer stores records of `nin + 1` doubles (time first). `inout` needs `tcp_dqf_free >= nin + 1`, otherwise it bumps `lostcount`. The sender thread pops whole records with `tcp_dqf_get`, packs one frame each, and writes it fully. Ensure the ring holds at least two records: raise the rounded buffer size to `≥ 2*(nin+1)`.
- Drivers: `main(argc, argv)` takes the port as `argv[1]` and fills a `python_block` with `nin = 2` (the async driver also sets `intPar = {port, buffsize 0, fd 0, downsampling 1, history 0}` per `TCPsocketAsyncBlk.py`) and `str = "127.0.0.1"`. It runs `CG_INIT`, then 5 × `CG_OUT` with `t = k*0.1`, `u = {k, -k}`, then `CG_END`. Each driver defines `double get_run_time(void)` returning the current `t`, and the async driver also defines `int get_priority_for_com(void) { return -1; }`.

- [ ] **Step 1: Write the failing tests.** `test_c_blocks.py` skips the class if `shutil.which("gcc")` is `None` or `os.name == "nt"`. It compiles `gcc -I CodeGen/Common/include <driver> <block.c> -o <tmp>/drv -lpthread -lm`, starts the matching listener on port 0, runs the binary with the port, stops the listener and reads the data file.

```python
def test_udp_block_sends_frames(self):
    rows = self.run_driver("udp_driver.c", "posix/UDPsocketTx.c", UdpFrameListener)
    self.assertEqual(rows, [(k * 0.1, float(k), float(-k)) for k in range(5)])

def test_tcp_txrx_block_sends_frames(self): ...   # same expectation, TcpFrameListener
def test_tcp_async_block_sends_frames(self): ...  # same expectation, TcpFrameListener
```

(Compare times with `assertAlmostEqual`, or build the expectation from `formatRow` round-trips.)

- [ ] **Step 2: Run, expect FAIL** (rows empty: the blocks still send raw doubles)
- [ ] **Step 3: Implement the header and the three block changes**
- [ ] **Step 4: Run, expect PASS**; also run `make -C CodeGen/sim/devices` to confirm the sim library still builds.
- [ ] **Step 5: Commit** `git commit -m "CodeGen: pysim frame (marker + time) for UDP/TCP sender blocks"`

---

### Task 7: Scope Sim block

**Files:**
- Create: `CodeGen/Common/os_compatible_dev/scopeSim.c`, `resources/blocks/blocks/output/ScopeSim.xblk`, `resources/blocks/rcpBlk/output/scopeSimBlk.py`, `Tests/unit/c_drivers/scope_sim_driver.c`
- Test: `Tests/unit/test_c_blocks.py` (new test), `Tests/unit/test_runtime_context.py` (new test)

**Interfaces:**
- Consumes: `CTX_PLACEHOLDER` (Task 3); `openPlotter` (Task 8; until Task 8 lands, `onDoubleClick` imports it lazily inside the function).
- Produces:
  - C `void scopeSim(int flag, python_block *blk)`. `blk->str` is `"<codeName> <name0> <name1> …"` (space separated). It opens `<dir>/<codeName>.txt`, where `dir = getenv("PYSIM_RUN_DIR")` or `"."`, writes `"# time <names>\n"`, then per `CG_OUT` one `"%.12g"` row of `get_run_time()` and the inputs, followed by `fflush`. `fclose` at `CG_END`. If the file can't be opened, it prints an error and `exit(1)`, as `toFile` does.
  - `ScopeSim.xblk`: `"lib": "output"`, `"name": "Scope Sim"`, `"ip": 1`, `"op": 0`, `"stin": 1`, `"stout": 0`, `"icon": "PLOT"`, `"params": "scopeSimBlk"`. Help text: it stores the inputs with time into the run's data file, double-click opens the plotter, and on non-sim targets the file is written in the program's working directory on the device and is not reachable by double-click.
  - `scopeSimBlk(pin: list[int]) -> RCPblk` returning `RCPblk("scopeSim", pin, [], [0, 0], 1, [RcpParam("Context", CTX_PLACEHOLDER, RcpParam.Type.STR)])`; `onDoubleClick(ctx)` calls `openPlotter(ctx)`.
- `scopeSim.c` sits in `os_compatible_dev/` (not `posix/`), so sim on all hosts and LinuxRT pick it up through the existing wildcards. Use `/` as the path separator, which works on Windows too.

- [ ] **Step 1: Write the failing tests**

```python
# test_c_blocks.py
def test_scope_sim_writes_data_file(self):
    # compile scope_sim_driver.c + os_compatible_dev/scopeSim.c; driver sets str = "Scope_Sim_0 a b",
    # nin 2, 3 steps t=k*0.5, u={k, 2k}; run with env PYSIM_RUN_DIR=self.tmp
    lines = open(os.path.join(self.tmp, "Scope_Sim_0.txt")).read().splitlines()
    self.assertEqual(lines, ["# time a b", "0 0 0", "0.5 1 2", "1 2 4"])

def test_scope_sim_without_run_dir_writes_cwd(self):
    # run with PYSIM_RUN_DIR unset and cwd=self.tmp -> same file appears in cwd

# test_runtime_context.py
def test_scope_sim_block_gets_resolved_context(self):
    sys.path.insert(0, os.path.join(ROOT, "resources", "blocks", "rcpBlk"))
    from output.scopeSimBlk import scopeSimBlk
    s = scopeSimBlk([1]); s.name = "Scope_Sim_2"
    resolveCtxPlaceholders([blk("Gain_3", "matmult", [], [1]), s])
    self.assertEqual(s.params_list[0].value, "Scope_Sim_2 Gain_3")
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement the C file, the xblk and the rcpBlk module**
- [ ] **Step 4: Run, expect PASS**; `make -C CodeGen/sim/devices` builds `scopeSim.o`.
- [ ] **Step 5: Commit** `git commit -m "output: Scope Sim block writing run data files"`

---

### Task 8: Plotter and `openPlotter`

**Files:**
- Create: `toolbox/supsisim/supsisim/runtime/viewers.py`, `toolbox/supsisim/supsisim/plotter.py`
- Test: `Tests/unit/test_runtime_viewers.py`

**Interfaces:**
- Consumes: `DataFileTail` (Task 2), `BlockContext` (Task 3).
- Produces:
  - `plotterArgv(ctx: BlockContext) -> list[str]` = `[sys.executable, "-m", "supsisim.plotter", ctx.dataFile, *names]`, where names are `ctx.inputNames` or `u0…u{nin-1}` (none if `nin == 0`)
  - `openPlotter(ctx: BlockContext, popen=subprocess.Popen) -> None`: starts it non-blocking and never waits. It launches even when the data file does not exist yet.
  - `supsisim.plotter` program: `python -m supsisim.plotter <dataFile> [name …]`. Names on the command line take precedence over the header. If none are given, it uses the header names once the header appears.
- Plotter behaviour: pyqtgraph via `supsisim.qtvers`, one `PlotWidget` with grid, legend and one curve per channel (cycle through a fixed colour list). The x axis is labelled "time [s]". A `QTimer` (100 ms) calls `DataFileTail.readRows()` and appends to growing numpy arrays. A status label shows "No data yet: <path>" until the first row. A "Save as…" button `shutil.copyfile`s the data file. The window title is the data file's basename. It keeps polling forever (no end-of-run signal is needed: a finished file simply stops growing).

- [ ] **Step 1: Write the failing tests**

```python
def test_plotter_argv(self):
    ctx = BlockContext("UDP_1", 2, 0, ["a", "b"], 0.01, [], "/r")
    self.assertEqual(plotterArgv(ctx)[1:], ["-m", "supsisim.plotter", os.path.join("/r", "UDP_1.txt"), "a", "b"])

def test_plotter_argv_default_names(self):
    ctx = BlockContext("UDP_1", 2, 0, [], 0.01, [], "/r")
    self.assertEqual(plotterArgv(ctx)[-2:], ["u0", "u1"])

def test_open_plotter_with_missing_file_still_launches(self):
    calls = []
    openPlotter(BlockContext("X_1", 0, 0, [], 0.0, [], "/missing"), popen=lambda argv, **kw: calls.append(argv))
    self.assertEqual(len(calls), 1)
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement `viewers.py` and `plotter.py`**
- [ ] **Step 4: Run, expect PASS.** Manual check: write a data file with `DataFileWriter` in a Python shell, run `python -m supsisim.plotter <file> a b`, append rows and watch them appear; also start it on a missing path, then create the file.
- [ ] **Step 5: Commit** `git commit -m "plotter: unified tailing plotter and openPlotter helper"`

---

### Task 9: Hooks on the network blocks, PlotJuggler bridge

**Files:**
- Modify: `resources/blocks/rcpBlk/Communication/UDPsocketTxBlk.py`, `TCPsocketTxBlk.py`, `TCPsocketAsyncBlk.py`, `resources/blocks/blocks/Communication/UDPsocketTX.xblk`, `TCPsocketTXRX.xblk`, `TCPsocketAsyncBlk.xblk` (help text only), `BlockEditor/PlotJugglerInterface.py`
- Test: `Tests/unit/test_runtime_hooks.py` (new test)

**Interfaces:**
- Consumes: `startUdpListener`, `startTcpListener` (Task 5), `openPlotter` (Task 8), `HookRegistry` (Task 4), `FrameParser`/`parseDatagram` (Task 1).
- Produces: in each of the three files, appended without touching the existing function:
  ```python
  def preRun(ctx):        return start{Udp|Tcp}Listener(ctx)
  def onDoubleClick(ctx): openPlotter(ctx)
  ```
  with module-level imports from `supsisim.runtime.listeners` / `supsisim.runtime.viewers`.
- `resources/blocks/blocks/Communication/UDPsocketTX.xblk` help: append that the block sends `pysim` frames (marker + time + inputs), that Run logs them and double-click plots them, and that in sim runs samples can be lost because the simulation is unpaced, so TCPsocketAsync or Scope Sim should be used instead. Append the frame note to the `TCPsocketTXRX.xblk` and `TCPsocketAsyncBlk.xblk` help too.
- PlotJugglerInterface: `tcp_rcvServer` feeds received bytes to a `FrameParser(N)` and calls `setData` per frame. `udp_rcvServer` uses `parseDatagram`. When "time enabled" is on, the frame time becomes the `ts` value; otherwise only the values are sent. Serial receivers are unchanged.

- [ ] **Step 1: Write the failing test**

```python
def test_network_blocks_expose_hooks(self):
    r = HookRegistry(os.path.join(ROOT, "resources", "blocks", "rcpBlk")); r.load()
    for fn in ("UDPsocketTxBlk", "TCPsocketTxRxBlk", "TCPsocketAsyncBlk"):
        self.assertIsNotNone(r.get(fn, PRE_RUN), fn)
        self.assertIsNotNone(r.get(fn, ON_DOUBLE_CLICK), fn)
    self.assertIsNotNone(r.get("scopeSimBlk", ON_DOUBLE_CLICK))
    self.assertIsNone(r.get("scopeSimBlk", PRE_RUN))
    self.assertIsNone(r.get("printBlk", PRE_RUN))
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Append the hooks and update PlotJugglerInterface**
- [ ] **Step 4: Run, expect PASS.** Manual: start PlotJuggler's UDP JSON server, run PlotJugglerInterface in TCP mode, run the Task 6 TCP driver against it, and check that the values arrive.
- [ ] **Step 5: Commit** `git commit -m "blocks: preRun/onDoubleClick hooks on UDP/TCP senders; PlotJuggler bridge reads frames"`

---

### Task 10: Launchers and RunSession

**Files:**
- Create: `toolbox/supsisim/supsisim/runtime/launcher.py`, `toolbox/supsisim/supsisim/runtime/session.py`
- Test: `Tests/unit/test_runtime_session.py`

**Interfaces:**
- Consumes: `newRunDir` (Task 4), `HookRegistry`/`PRE_RUN` (Task 4), `contextForBlock` (Task 3).
- Produces:
  - `class LocalProcessLauncher: __init__(self, argv: list[str], stopTimeout: float = 2.0)`; `start(self, env: dict) -> None`; `wait(self) -> int`; `stop(self) -> None`. On POSIX, stop sends `SIGINT`, waits `stopTimeout`, then kills. On Windows it calls `terminate()`.
  - `class NoLauncher`: same methods; `wait()` blocks until `stop()` and returns 0.
  - `SIM_TEMPLATES = ("sim.tmf", "fmusim.tmf")`; `isSimTemplate(template: str) -> bool`
  - `@dataclass class RunConfig: diagram: str; template: str; buildCmd: list[str]; modelArgv: list[str]; blocks: list[tuple[str, str]]  # (codeName, funcName); cleanupPaths: list[str]; baseDir: str = RUNS_BASE`
  - `class RunSession: __init__(self, config: RunConfig, registry, onStatus: Callable[[str], None] = print, launcherFactory: Callable[[RunConfig, bool], Launcher] | None = None)`. The default factory gives `LocalProcessLauncher(config.modelArgv)` in sim mode and `NoLauncher()` otherwise. Attributes: `runDir: str | None`, `sim: bool`. Methods: `run(self) -> bool` (blocking; `True` = clean finish) and `stop(self)` (thread-safe, also terminates a running build).
- `run()` sequence, exactly the spec's §7:
  1. `runDir = newRunDir(diagram, baseDir)`.
  2. Run `buildCmd` with env `PYSIM_RUN_DIR=runDir`. A non-zero exit → status, return `False` (no listeners started).
  3. For each `(codeName, funcName)`: `hook = registry.get(funcName, PRE_RUN)`. If it exists, call it with `contextForBlock(runDir, codeName)` and keep a non-`None` result. Any exception → status `"<codeName>: <exc>"`, continue.
  4. `launcher.start(env)`, `code = launcher.wait()`.
  5. `finally`: `stop()` every handle (errors reported, not raised). In sim mode only, delete `cleanupPaths` (files or trees, missing ignored). Report status including a non-zero exit code. Return `code == 0` (a Stop counts as clean).

- [ ] **Step 1: Write the failing tests.** The build command is `[sys.executable, "-c", <script>]`, where the script writes a `context.json` with blocks `A_0` and `B_1` into `os.environ["PYSIM_RUN_DIR"]`. The registry is a fake with `get()` returning recording hooks. The model is `[sys.executable, "-c", ...]`.

```python
def test_is_sim_template(self):
    self.assertTrue(isSimTemplate("sim.tmf")); self.assertTrue(isSimTemplate("fmusim.tmf"))
    self.assertFalse(isSimTemplate("rt.tmf"))

def test_sim_run_order_and_cleanup(self):
    # model script asserts PYSIM_RUN_DIR is set, sleeps 0.1 s, exits 0
    # assert: preRun called for both blocks with ctx.runDir == session.runDir and ctx.nin from context.json,
    #         handles stopped after the model exited, cleanup path deleted, run() is True

def test_build_failure_starts_nothing(self):
    # buildCmd exits 1 -> run() False, no hook called

def test_hook_error_does_not_abort_run(self):
    # A_0's preRun raises OSError("port in use"); B_1's still called; a status message contains "A_0"

def test_model_failure_stops_handles_and_reports(self):
    # model exits 3 -> run() False, handles stopped, a status message contains "3"

def test_stop_ends_model_gracefully(self):   # skip on Windows
    # model traps SIGINT and writes <runDir>/got_sigint before exiting; stop() from a Timer(0.3)
    # -> file exists, handles stopped

def test_listen_only_waits_for_stop_and_keeps_build(self):
    # template "rt.tmf": run() in a thread, stop() after 0.3 s -> thread ends, hooks stopped,
    # cleanup path NOT deleted, model never started
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement `launcher.py` and `session.py`**
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `git commit -m "runtime: RunSession with sim and listen-only modes"`

---

### Task 11: Editor integration (Run/Stop, double-click, parameters on right-click only)

**Files:**
- Create: `toolbox/supsisim/supsisim/runui.py`
- Modify: `toolbox/supsisim/supsisim/scene.py`, `toolbox/supsisim/supsisim/editor.py`, `toolbox/supsisim/supsisim/pyEdit.py`

**Interfaces:**
- Consumes: `RunConfig`, `RunSession`, `isSimTemplate` (Task 10); `HookRegistry`, `ON_DOUBLE_CLICK`, `newestRunDir` (Task 4); `contextForBlock` (Task 3).
- Produces:
  - `class RunController(QObject)` with signals `status(str)` and `finished(bool)`. `start(self, config: RunConfig, registry) -> None` runs `RunSession.run` on a `threading.Thread` and emits through the signals (queued into the GUI thread). Also `stop(self)`, `active -> bool` and `runDir -> str | None` (the last session's run dir).
  - `Scene.hooks: HookRegistry` (one per editor, created lazily with `os.path.join(respath, "blocks", "rcpBlk")`).
  - `Scene.codegen` records `self.runBlocks = [(item.getCodeName().replace(" ", "_"), item.params.split("|")[0]) for item in dgmBlocks]` right after `cleanBlkList`.
  - `Scene.simrun()` rewritten. It calls `self.codegen(False)` (writes `tmp.py`, which builds), then builds a `RunConfig`:
    - `diagram = self.mainw.filename`, `template = self.template`, `buildCmd = [pyrun, "tmp.py"]`.
    - `modelArgv = [abs exe] + (["-p", prio] if prio else []) + ["-f", Tf]`, as today.
    - `blocks = self.runBlocks`, `cleanupPaths = [abs exe, abs <diagram>_gen]`.
    - Then it starts `RunController`. Status goes to `self.mainw.statusLabel`.
    - `tmp.py` must no longer contain the run and cleanup lines the old `simrun` appended.
  - `Scene.openBlock(item)`:
    - `self.findAllItems(self)` (assigns idents deterministically if unset).
    - `runDir = controller.runDir or newestRunDir(diagram)`, then `ctx = contextForBlock(runDir or os.path.join(RUNS_BASE, "<none>"), codeName)`.
    - `hook = self.hooks.get(funcName, ON_DOUBLE_CLICK)`, called if present. Exceptions go to the status label.
  - `editor.P03`: subsystem branch unchanged; `Block` branch calls `self.scene.openBlock(item)` and **not** `paramsBlock()`.
  - `editor.paramsBlock` and the SHV variant (around line 270): delete the `dialogs.<X>Dlg` import attempt and keep only the generic-dialog path.
  - `pyEdit.runAct`: if `controller.active` → `controller.stop()`, otherwise `scene.simrun()`. While active, the action text/tooltip is "Stop", restored on `finished`. Use the existing `run.png` icon; a stop icon is optional.

- [ ] **Step 1: Implement the changes above** (GUI glue; the behaviour underneath is covered by Tasks 3–10).
- [ ] **Step 2: Run the unit suite** `python -m unittest discover -s Tests/unit -v`. Expected: all PASS.
- [ ] **Step 3: Manual verification with `./pysim-run.sh`:**
  1. A new sim diagram: Sine → Scope Sim plus Sine → TCPsocketAsync (`127.0.0.1`, port 9000), `Tf = 5`. Press Run: the button reads Stop during the run, the editor stays responsive, and the status reports completion.
  2. Double-click Scope Sim, then TCPsocketAsync: each opens the plotter with a sine over 0–5 s, and the files exist under `<TMPDIR>/pysimCoder/<diagram>_<ts>/`.
  3. Set `Tf = inf`, Run, double-click while running (the curve grows), press Stop (the model ends and the button returns to Run).
  4. Double-click a Gain block: nothing happens. Right-click → Block Parameters opens the dialog.
  5. Switch the template to `rt.tmf`, Run: it builds, the status shows "listening", the program in the diagram directory is kept, and Stop ends the run.
  6. Restart the editor, open the diagram, double-click Scope Sim: it shows the newest run.
- [ ] **Step 4: Commit** `git commit -m "editor: threaded Run/Stop via RunSession, double-click dispatches onDoubleClick"`

---

### Task 12: Removals

**Files:**
- Delete: `resources/blocks/blocks/output/streamPlot.xblk`, `resources/blocks/blocks/output/streamLed.xblk`, `resources/blocks/rcpBlk/output/scopeStream.py`, `resources/blocks/rcpBlk/output/ledStream.py`, `CodeGen/Common/os_compatible_dev/scope.c`, `scope.py`, `led.c`, `led.py`, `BlockEditor/qtgRTScope.py`, `BlockEditor/RTScope.py`, `BlockEditor/pyplt.ui`, `BlockEditor/dataplot.py`, `toolbox/supsictrl/supsictrl/skComm.py`, `resources/blocks/rcpBlk/dialogs/` (whole directory)
- Modify: `CodeGen/sim/devices/Makefile`, `CodeGen/LinuxRT/devices/Makefile` (remove `DEFINES_SCP`, `DEFINES_LED`, `CC_FLAGS_SCP`, `CC_FLAGS_LED`, and the `scope.o`/`led.o` rules); `BlockEditor/README.md` (drop the RTScope/qtRTScope lines; describe the plotter and Run)

- [ ] **Step 1: Delete and edit as listed**
- [ ] **Step 2: Verify that no references remain**

Run: `git grep -n "scopeStream\|ledStream\|PLOTTER_SCRIPT\|LED_SCRIPT\|qtgRTScope\|RTScope\|dataplot\|skComm\|pyplt.ui\|dialogs\." -- ':!docs' ':!Tests/ControlDesign' ':!Tests/unit/fixtures'`
Expected: no output. The `Tests/ControlDesign` hits are handled in Task 13; the fixture stays by design.

- [ ] **Step 3: Build and test.** `make -C CodeGen/sim/devices clean all` succeeds; `python -m unittest discover -s Tests/unit -v` passes.
- [ ] **Step 4: Commit** `git commit -m "remove RT Plot, RT LED, standalone scopes, dataplot, skComm, block dialogs"`

---

### Task 13: Migrate the test diagrams

**Files:**
- Modify: `Tests/ControlDesign/BallOnWheel/BoWsim.dgm`, `Tests/ControlDesign/Disks/disk_sim.dgm`, `Tests/ControlDesign/Disks/disk_simSub.dgm`, `Tests/ControlDesign/InvertedPendulum/invPSim.dgm`, `Tests/ControlDesign/DisksAndSpring/disks_fmu.dgm`, `Tests/ControlDesign/DisksAndSpring/disks_sim.dgm` → Scope Sim; `Tests/ControlDesign/BallOnWheel/BoWRT.dgm`, `BoWRTfix.dgm`, `Tests/ControlDesign/Disks/diskRT1.dgm`, `Tests/ControlDesign/DisksAndSpring/disksRT.dgm`, `Tests/ControlDesign/InvertedPendulum/invP.dgm`, `invpend.dgm` → TCPsocketAsync
- Not modified: `Tests/unit/fixtures/disk_simSub_v0.dgm`
- Create, then delete: `Tests/unit/migrate_rt_plot.py`

**Interfaces:**
- The script walks every block dict (top level and inside `subsystems[*].subitems.blocks`, recursively) whose `params` starts with `scopeStream`. It keeps `pos`, `inp`, `flip`, `dims` and the connections, and replaces:
  - when the file's `simulate.template` is `sim.tmf`/`fmusim.tmf`: `name` "Scope Sim", `params` "scopeSimBlk", `icon` "PLOT", `help` from `ScopeSim.xblk`, `outp` 0, `outset` false
  - otherwise: `name` "TCPsocketAsync", `params` "TCPsocketAsyncBlk|IP Addr:'127.0.0.1':str|Port:<p>:int|Buffer Size:32:int|Downsampling factor:<d>:int", where `<p>` = 9000 + index of the replaced block within the file and `<d>` = the old Decimation value, plus `icon` "TCPSOCKET", `help` from `TCPsocketAsyncBlk.xblk`, `outp` 0, `outset` false
- It writes JSON back with the same `indent` the files currently use (check one file and match it), so diffs stay minimal.

- [ ] **Step 1: Write and run the script on the 12 files**
- [ ] **Step 2: Verify**

Run: `git grep -l "scopeStream" -- '*.dgm'`
Expected: only `Tests/unit/fixtures/disk_simSub_v0.dgm`

Manual: open `disk_sim.dgm` in the editor → Run → double-click Scope Sim shows the disk response. Open `diskRT1.dgm` → it loads, and Run builds and listens (no hardware needed to see "listening").

- [ ] **Step 3: Delete the script, run the unit suite, commit**

```bash
rm Tests/unit/migrate_rt_plot.py   # never committed
python -m unittest discover -s Tests/unit -v
git add Tests/ControlDesign
git commit -m "Tests: migrate RT Plot diagrams to Scope Sim / TCPsocketAsync"
```
