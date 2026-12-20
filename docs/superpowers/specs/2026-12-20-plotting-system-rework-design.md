# Plotting system rework — design

Date: 2026-12-20 · Branch: `plotting-system-rework`

## Intent

pysimCoder has accumulated many unrelated ways to look at the data of a
running model: RT Plot (`scope.c` + `scope.py`), RT LED (`led.c` + `led.py`),
two standalone receiver GUIs (`qtgRTScope.py`, `RTScope.py`), `dataplot.py`,
an orphaned `dialogs/plotDlg.py`, plus the TCP/UDP blocks whose receiver the
user must start by hand *before* the model, or the model fails to connect.

The rework replaces the ad-hoc plotting paths with one system:

1. **Run** in pysimCoder does everything needed to run the model: builds it,
   starts any receivers the diagram's blocks need, starts the model, and stops
   everything when the model ends or the user presses Stop.
2. Blocks opt in through **two optional hook functions** added to their
   existing `rcpBlk/*.py` file. pysimCoder discovers them generically; it never
   knows which blocks have them.
3. Receivers write each block's stream to a **per-run text file**. Double-clicking
   such a block opens **one unified plotter** (a GUI subprocess) that tails that
   file and plots all channels.
4. A new **Scope Sim** block writes simulation data straight to the same kind of
   file, for plotting and later inspection.

For simulation templates Run starts the model locally; for every other
template Run builds and starts only the listeners, and the user starts the
model. The run sequence must allow a future remote launcher (Simulink-like:
start the model on the target device too).

## Goals

- One plotter application, opened by double-clicking a block, given the data
  file and channel names as arguments.
- A Run mechanism that, before the model starts, calls every block's pre-run
  hook (e.g. starting TCP/UDP listeners that log to a temp file).
- Generic hook discovery: Run and double-click iterate over the diagram's blocks
  and call optional, named functions from the block's `.py` module. No
  per-block knowledge in pysimCoder core.
- A time stamp travels with every sample of the TCP/UDP streams.
- Scope Sim: a generic simulation sink that writes time + inputs to the run's
  data file.
- Remove the non-systematic files listed under *Removals*.

## Non-goals

- Fixing the existing block bugs found during mapping (shared `static
  sockaddr_in` in UDPsocketTx/PlotJuggler, PlotJuggler packet length,
  USB_OTG_Out decimation param type, NuttX serialOut decimation, toFile missing
  `fclose`, TCPsocketAsync not linking on sim, RT Plot/LED on RPi/mz_apo).
  Deferred.
- Remote targets: deploying/starting the model on a device. Only the extension
  point is designed now.
- Adding the stream frame to any block other than UDPsocketTx, TCPsocketTXRX,
  TCPsocketAsync (serialOut, UnixSkClient, SHMEMout, SHVOutput and all
  target-specific sinks stay as they are).
- Changing Print, toFile, Logger, PlotJuggler, NULL, SHMEMout, SHVOutput,
  UnixSkClient, serialOut, target-specific blocks. They stay untouched.

## Anti-goals

- **No rewrite of block files.** Hooks are *added* to existing `rcpBlk/*.py`
  files; existing block functions, names and parameter strings do not change.
  Existing diagrams must load unchanged (apart from the removed RT Plot / RT LED
  blocks).
- **No block knowledge in core.** If Run or the double-click handler contains a
  block name, the design has failed.
- **No double-click-to-edit-parameters.** Parameters are edited only from the
  right-click menu.
- Run must not freeze the editor.

## Constraints

- Keep logic Qt-free and testable without Qt; the GUI layer stays thin
  (project rule).
- `PYSUPSICTRL` is always set by `pysim-run.sh`; `rcpBlk` is on `PYTHONPATH`
  (`pysim-run.sh:29`), so block modules are importable as `<folder>.<file>`.
- macOS, Linux and Windows hosts are supported by the sim target; the run
  mechanism, listeners and plotter must work on all three. (The TCP/UDP C blocks
  themselves are POSIX-only today — `os_compatible_dev/posix` is not built on
  Windows; that limitation stays.)
- pyqtgraph is already a dependency.

## Approaches considered (where the listeners run)

- **A. Threads inside the editor process — chosen.** Each `preRun` returns a
  handle with `stop()`; the run session keeps the handles. Least machinery;
  errors surface directly in the editor; data rates are tiny (1 kHz × 10 ch ≈
  93 kB/s). Downside: listeners die with the editor.
- **B. One subprocess per listener.** Isolation, but more process lifecycle
  (awkward on Windows) and errors only via stderr; buys nothing locally.
- **C. A separate run-session process** (external-mode style). Most future-proof
  for remote targets, but needs a control channel; nothing pays off until remote
  targets exist.

A was chosen. Listener code is plain socket code, so it can later move into B/C
unchanged.

## Design

### 1. Block hooks

Two optional module-level functions, camelCase to match the existing block
functions, may be added to any `resources/blocks/rcpBlk/<lib>/<file>.py`:

```python
def preRun(ctx):        # called before the model starts
    ...                 # returns None, or an object with a stop() method

def onDoubleClick(ctx): # called when the block is double-clicked in the editor
    ...
```

- Run calls `stop()` on every returned handle after the model exits or the user
  presses Stop.
- A block without `onDoubleClick` does nothing on double-click.
- Shared helpers live in the `supsisim` package so hook bodies stay one or two
  lines (e.g. a framed TCP listener, a framed UDP listener, "open plotter on
  this ctx").

**Module resolution.** A diagram block stores its block function name as the
first field of `params` (e.g. `UDPsocketTxBlk`). File names do not always match
function names (`TCPsocketTxBlk.py` defines `TCPsocketTxRxBlk`;
`scopeStream.py` defines `scopeStream`). Resolution therefore mirrors what the
generated `tmp.py` already does (`scene.py` `generateCCode`): import every module
under `rcpBlk/<folder>/*.py`, build a map *function name → module*, look up the
block's function name, then `getattr(module, "preRun"/"onDoubleClick", None)`.
Import failures of individual modules are reported and skipped, not fatal.

**Context object** (plain data, same shape for both hooks):

| Field | Meaning |
|---|---|
| `name` | block code name, `Block.getCodeName()` (`<name>_<ident>`, spaces → `_`) |
| `params` | the block's parameter list as parsed for codegen (names, values, types) |
| `nin`, `nout` | number of inputs / outputs |
| `inputNames` | one name per input: the source block's name, with `:<port>` appended when the source has more than one output (e.g. `Gain_3`, `Sys:1`) |
| `Ts` | diagram sample time |
| `runDir` | this run's directory (see §4) |
| `dataFile` | `runDir/<name>.txt` |

For `onDoubleClick`, `runDir` is the newest run of the diagram (see §4); it may
not exist if the diagram has never been run.

**Where the values come from (design call).** Block parameters and `Ts` are
stored as source text and may reference variables from the diagram's parameter
script; they are evaluated only in the codegen subprocess (`tmp.py`). Therefore:
the run directory is created *before* the build, and the codegen subprocess
writes a resolved per-block context file (e.g. `runDir/context.json`, evaluated
`params`, `nin`/`nout`, `inputNames`, `Ts`, code name) for every block. The run
session builds `ctx` objects from that file for `preRun`; `onDoubleClick` builds
them from the newest run's file. The editor never evaluates the user's script.
If no run exists, `onDoubleClick` still gets a `ctx` (with `runDir`/`dataFile`
pointing at non-existent paths) and its helper reports "no run data yet".

### 2. Stream frame (UDPsocketTx, TCPsocketTXRX, TCPsocketAsync only)

Every sample the model sends is one frame:

```
offset 0    5 bytes      "pysim"   ASCII sync marker
offset 5    8 bytes      time      double, get_run_time()
offset 13   8 × nin      inputs    doubles, input order
```

- Byte order: native, as all existing pysimCoder blocks write doubles today
  (little-endian on every supported target). No padding; C fills the frame with
  `memcpy`, Python reads it with `struct` `'<5sd' + 'd'*nin`.
- Fixed frame size `13 + 8·nin`. Receivers know `nin` from the diagram. Resync:
  scan for `pysim`; accept a frame when the next frame also begins with `pysim`
  (or the stream is at its current end).
- One UDP datagram = one frame.
- TCPsocketTXRX's return direction (model reads `nout` raw doubles) is
  unchanged. TCPsocketAsync: each queued sample includes its time; the sender
  thread emits the marker. Its downsampling stays as is.
- The frame applies always, including TCPsocketTXRX with `nout > 0` (user's
  own server as peer). Breaking existing external receivers of these three
  blocks is accepted by the user.
- Define the frame layout once in a shared C header used by the three blocks.
- `PlotJugglerInterface.py`'s TCP and UDP receivers are updated to parse the
  frame (its serial receivers are unchanged).

### 3. Listeners (preRun of the three network blocks)

- Listeners bind on **all interfaces** (`0.0.0.0`) at the block's `Port`. The
  block's `IP Addr` is the destination as seen from the model; in listen-only
  mode the model may run on another machine and send to this PC's address.
- **UDPsocketTx**: bind UDP, parse frames, write lines.
- **TCPsocketTXRX** (only when `nout == 0`) and **TCPsocketAsync** (only when
  `nout == 0`): listen, accept one connection, parse frames, write lines. With
  `nout > 0` the block expects replies; no listener is started.
- Known limitation, documented, not fixed: in sim mode the model runs as fast as
  the CPU allows (`sim_main.c` has no pacing), so UDP datagrams overflow the
  receive buffer and samples are lost. TCP is unaffected (blocking `send`
  throttles the model); Scope Sim is the recommended sim sink.
- Always on. If binding fails (port in use), Run prints a warning naming the
  block and continues without that listener.
- Must be listening before `preRun` returns, because the model connects at
  `CG_INIT`.
- Each listener is a thread; `stop()` closes the socket, joins the thread,
  flushes and closes the file.

### 4. Data files and run directory

- Run directory: `<tempdir>/pysimCoder/<diagram>_<timestamp>/`, created at the
  start of each Run. `<tempdir>` is `supsisim.const.TMPDIR`.
- One file per participating block: `<runDir>/<blockCodeName>.txt`.
- Format: one header line `# time <inputName0> <inputName1> …`, then one line
  per sample: `time data1 data2 …`, whitespace/column separated (readable by
  `np.loadtxt`). Lines are flushed often enough for the plotter to follow live.
- Files stay after the run; old run directories are never deleted by
  pysimCoder.
- "Newest run" for double-click: the run directory of the last Run in this
  editor session; after an editor restart, the newest `<diagram>_*` directory.

### 5. Scope Sim block

- New block in the `output` library: editor name **Scope Sim**, any number of
  inputs, no outputs, no user parameters required.
- C implementation writes the same text format (header + `time data…` lines,
  time from `get_run_time()`) to `$PYSIM_RUN_DIR/<blockCodeName>.txt`; if
  `PYSIM_RUN_DIR` is unset (binary started by hand) it writes to the current
  directory. Closes the file at `CG_END`. Flushes after every line (sim
  only, cost irrelevant), so a hard-killed run still leaves a complete file.
- Built for the sim target on all hosts (place it with the non-POSIX
  `os_compatible_dev` sources, which Windows sim also builds). It also builds
  for LinuxRT-style targets, where it writes into the device's current
  directory; double-click cannot reach that file. Its help text says so.
- No `preRun`; `onDoubleClick` opens the plotter.
- The C side needs the block's code name and the input names for the header;
  how the generator passes them (e.g. a string parameter filled in by the block
  function) is the builder's choice, as long as existing block functions are not
  rewritten.

### 6. Plotter

- Standalone GUI program (pyqtgraph), started by `onDoubleClick` helpers as a
  subprocess, non-blocking.
- Arguments: data file path and channel names (also present in the file header,
  but passed explicitly per the requirement).
- One plot, one curve per channel, legend, x axis in seconds from the time
  column. Tails the file while it grows; when the run has ended it shows the
  complete data.
- "Save as…" copies the data file elsewhere.
- If the data file does not exist yet, it reports that clearly instead of
  failing silently.

### 7. Run / Stop

`scene.simrun` is rewritten. Run has two modes, chosen by the diagram's
template:

- **Sim mode**: templates whose main is `sim_main` — `sim.tmf` and
  `fmusim.tmf`. (Side note: `templates.txt` swaps the descriptions of `fmusim`
  and `fmurt`.)
- **Listen-only mode**: every other template. pysimCoder does not start the
  model; the user starts it (on this PC or on a target device).

Run sequence (one Qt-free run-session object, driven from a worker thread so the
editor stays responsive):

1. Create the run directory.
2. Build: full code generation + `make` with the selected template, in both
   modes (same as the Codegen button); the codegen subprocess also writes the
   resolved context file into the run directory (§1). A build failure aborts
   the run before any listener starts.
3. For each block of the flattened diagram (subsystems expanded, as codegen
   does): resolve hooks, call `preRun(ctx)`, keep returned handles. A hook
   exception is reported with the block name; the run continues.
4. Launch via a **launcher** interface (`start(argv, env)`, `wait()`, `stop()`).
   - Sim mode: local-process launcher with today's arguments (`-p prio`,
     `-f Tf`) and `PYSIM_RUN_DIR=<runDir>` in the environment.
   - Listen-only mode: a no-op launcher; status shows "listening" until Stop.
   - Later: remote launchers (Simulink-like start on the target) plug in here.
5. End:
   - Sim mode: when the model exits or on Stop — stop the model, stop all
     handles, delete the executable and `<diagram>_gen` as today, report status.
   - Listen-only mode: on Stop — stop all handles. The built program and
     `<diagram>_gen` are **kept** (the user deploys them).

- The Run toolbar action becomes **Stop** while a run is active. Stop ends the
  model (sim mode) and stops all listeners.
- **Clean stop (design call).** `sim_main.c` already runs `_end()` (all
  `CG_END`) on SIGINT/SIGTERM, and `linux_main_rt.c` on SIGINT. The launcher's
  stop therefore sends SIGINT first, waits a short timeout, then kills. On
  Windows there is no equivalent for a detached process: it terminates hard,
  which Scope Sim's per-line flush tolerates. The launcher interface is
  `start(argv, env)`, `wait()`, `stop()` (graceful then hard).
- Only one run at a time.

### 8. Double-click

- `editor.py` `P03` (double-click on a block): subsystems still open as today;
  for a plain block, resolve `onDoubleClick` and call it; otherwise nothing.
  It no longer opens the parameter dialog.
- Parameters: right-click → "Block Parameters" (already exists).
- The `dialogs.<X>Dlg` lookup in `editor.py` (`paramsBlock` and the SHV variant
  around line 270) is removed; the generic parameter dialog is used directly.

### 9. Removals

- RT Plot: `resources/blocks/blocks/output/streamPlot.xblk`,
  `resources/blocks/rcpBlk/output/scopeStream.py`,
  `CodeGen/Common/os_compatible_dev/scope.c`, `scope.py`.
- RT LED: `resources/blocks/blocks/output/streamLed.xblk`,
  `resources/blocks/rcpBlk/output/ledStream.py`,
  `CodeGen/Common/os_compatible_dev/led.c`, `led.py`.
- `PLOTTER_SCRIPT` / `LED_SCRIPT` defines and the `scope.o` / `led.o` rules in
  `CodeGen/sim/devices/Makefile` and `CodeGen/LinuxRT/devices/Makefile`.
- `BlockEditor/qtgRTScope.py`, `BlockEditor/RTScope.py`, `BlockEditor/pyplt.ui`
  (used only by those two), `BlockEditor/dataplot.py`; update
  `BlockEditor/README.md` accordingly.
- `toolbox/supsictrl/supsictrl/skComm.py` (unused; `unixsocket.py` stays — used
  by `pyParams.py`).
- `resources/blocks/rcpBlk/dialogs/` (`plotDlg.py`) and the dialog lookup in
  `editor.py`.
- Icons stay (`LED` is still used by `brikiRGB` and `mz_apo_LED`; `PLOT` by
  PlotJuggler).

### 10. Migration

The 13 diagrams under `Tests/` that use RT Plot or RT LED (including the unit
fixture `Tests/unit/fixtures/disk_simSub_v0.dgm`) are migrated:

- sim / fmusim diagrams (`BoWsim`, `disk_sim`, `disk_simSub`, `invPSim`,
  `disks_fmu`, `disks_sim`) → Scope Sim.
- `Tests/unit/fixtures/disk_simSub_v0.dgm` is **not** migrated: it is a frozen
  v0-format sample loaded by `test_dgmformat.py`, never run.
- `rt_nrt_iopl` diagrams (`diskRT1`, `invP`, `invpend`, `disksRT`, `BoWRT`,
  `BoWRTfix`) → TCPsocketAsync to `127.0.0.1`, giving a live plot through the
  listen-only Run when the user starts the model.

(Builder: verify each diagram's template when migrating; the list above was
taken from the files' `template` field.)

## Left to the builder

- Module/package layout inside `supsisim` for the run session, hook resolution,
  frame parser, listeners and plotter.
- Line-flush policy and plotter refresh rate.
- How Scope Sim receives its code name and input names (see §5).
- How hook errors and listener warnings are shown (status bar, console, both).
- C helper structure for building frames.
- Test strategy, within the project rule that core logic is testable without
  Qt.
