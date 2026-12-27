"""
Headless use (pysimCoder -g): check problems go to stderr instead of dialogs,
and the command exits 1 with the reasons.

Run from the repository root:
    QT_QPA_PLATFORM=offscreen python -m unittest discover -s Tests/gui -v
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

try:
    import PyQt6  # noqa: F401
except ImportError:  # pragma: no cover
    raise unittest.SkipTest('PyQt6 not available')

sys.path.insert(0, os.path.dirname(__file__))
import harness as h  # noqa: E402
import supsisim.pyEdit as pe  # noqa: E402

CLI = os.path.join(h.ROOT, 'BlockEditor', 'pysimCoder.py')


def frm(name, tag, pos):
    return dict(h.blk(name, 0, 1, pos), params=f'fromBlk|Tag: {tag}: str', icon='FROM')


def cli_env():
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYSUPSICTRL=h.ROOT)
    env['PYTHONPATH'] = os.pathsep.join(
        os.path.join(h.ROOT, p) for p in
        ('toolbox/supsisim', 'toolbox/supsictrl', 'resources/blocks/rcpBlk'))
    return env


class HeadlessCase(unittest.TestCase):
    _keep = []     # windows stay referenced: Qt must never reach a collected editor

    def setUp(self):
        self.wins = []
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def tearDown(self):
        for w in self.wins:
            w.modified = False
            w.hide()

    def make(self, blocks):
        w = h.make(blocks)
        self.wins.append(w)
        HeadlessCase._keep.append(w)
        return w

    def lonely_from(self):
        """A From block whose tag has no Goto."""
        return self.make([frm('F', 'A', (0, 0))])

    def save(self, w, name='bad'):
        d = {}
        w.scene.DgmToDict(d)
        path = os.path.join(self.tmp, name + '.dgm')
        with open(path, 'w') as f:
            json.dump(d, f)
        return path

    def run_cli(self, *args):
        return subprocess.run([sys.executable, CLI, *args], cwd=self.tmp, env=cli_env(),
                              stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=120)


class HeadlessCheckTests(HeadlessCase):
    def test_headless_tag_problem_goes_to_stderr(self):
        w = self.lonely_from()
        w.headless = True
        err = io.StringIO()
        with mock.patch.object(pe.QMessageBox, 'warning', side_effect=AssertionError), \
                contextlib.redirect_stderr(err):
            self.assertFalse(w.checkDiagram())
        self.assertIn('Goto/From tags: ', err.getvalue())
        self.assertIn("has no Goto with the tag 'A'", err.getvalue())

    def test_dialog_when_not_headless(self):
        w = self.lonely_from()
        with mock.patch.object(pe.QMessageBox, 'warning') as warn:
            self.assertFalse(w.checkDiagram())
        warn.assert_called_once()
        self.assertEqual(warn.call_args[0][1], 'Goto/From tags')

    def test_cli_generate_reports_and_exits_1(self):
        path = self.save(self.lonely_from())
        r = self.run_cli('-g', path)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("has no Goto with the tag 'A'", r.stderr)
        self.assertIn('Failed to generate C code', r.stderr)
        self.assertNotIn('Traceback', r.stderr)
        self.assertNotIn('Ready', r.stderr)    # idle status text is not a reason

    def test_cli_run_dir_printed_and_created(self):
        path = self.save(self.lonely_from())
        r = self.run_cli('-g', '--run-dir', 'rd', path)
        self.assertEqual(r.returncode, 1, r.stderr)
        first = r.stdout.splitlines()[0]
        self.assertEqual(os.path.realpath(first),
                         os.path.realpath(os.path.join(self.tmp, 'rd')))
        self.assertTrue(os.path.isabs(first))
        self.assertTrue(os.path.isdir(first))

    def test_cli_bare_run_dir_before_diagram(self):
        """`-g --run-dir x.dgm` would take the diagram as DIR: a usage error."""
        path = self.save(self.lonely_from())
        r = self.run_cli('-g', '--run-dir', path)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn('-g x.dgm --run-dir', r.stderr)
        self.assertFalse(os.path.isdir(path))

    def test_cli_bare_run_dir_after_diagram(self):
        path = self.save(self.lonely_from())
        base = os.path.join(self.tmp, 'tmpdir')
        os.makedirs(base)
        env = dict(cli_env(), TMPDIR=base)
        r = subprocess.run([sys.executable, CLI, '-g', path, '--run-dir'], cwd=self.tmp,
                           env=env, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=120)
        self.assertEqual(r.returncode, 1, r.stderr)
        first = r.stdout.splitlines()[0]
        self.assertEqual(os.path.dirname(os.path.realpath(first)),
                         os.path.join(os.path.realpath(base), 'pysimCoder'))
        self.assertTrue(os.path.basename(first).startswith('bad_'), first)

    def test_cli_run_dir_needs_generate(self):
        r = self.run_cli('--run-dir', 'rd', 'x.dgm')
        self.assertEqual(r.returncode, 2)
        self.assertIn('--run-dir needs -g', r.stderr)


class WiringCheckTests(HeadlessCase):
    """Wires that miss a port and unconnected inputs block Simulate / Generate."""

    def off_port(self):
        """A -> B, the wire ends 10 px left of B's input port (-40, 0)."""
        w = self.make([])
        w.scene.DictToDgm({'blocks': [h.blk('A', 0, 1, (-300, 0)), h.blk('B', 1, 0, (0, 0))],
                           'connections': [{'pos1': (-260, 0), 'pos2': (-50, 0), 'points': []}],
                           'subsystems': []})
        h.app.processEvents()
        return w

    def test_wire_end_off_port_reported(self):
        w = self.off_port()
        w.headless = True
        err = io.StringIO()
        with mock.patch.object(pe.QMessageBox, 'warning', side_effect=AssertionError), \
                contextlib.redirect_stderr(err):
            self.assertFalse(w.checkDiagram())
        self.assertIn('Wiring: ', err.getvalue())
        self.assertIn('wire to (-50, 0) does not end on an input port', err.getvalue())
        self.assertIn("input 0 of block 'B' at (-40, 0) is not connected", err.getvalue())

    def test_wire_check_dialog_in_gui(self):
        w = self.off_port()
        with mock.patch.object(pe.QMessageBox, 'warning') as warn:
            self.assertFalse(w.checkDiagram())
        warn.assert_called_once()
        self.assertEqual(warn.call_args[0][1], 'Wiring')

    def test_wired_diagram_passes(self):
        w = self.make([])
        w.scene.DictToDgm({'blocks': [h.blk('A', 0, 1, (-300, 0)), h.blk('B', 1, 0, (0, 0))],
                           'connections': [{'pos1': (-260, 0), 'pos2': (-40, 0), 'points': []}],
                           'subsystems': []})
        with mock.patch.object(pe.QMessageBox, 'warning', side_effect=AssertionError):
            self.assertTrue(w.checkDiagram())

    def test_open_does_not_check(self):
        path = self.save(self.off_port(), 'off')
        with mock.patch.object(pe.QMessageBox, 'warning', side_effect=AssertionError):
            w = h.load_window(path)
        self.wins.append(w)
        HeadlessCase._keep.append(w)

    def test_examples_wire_clean(self):
        from supsisim.wirecheck import validate_tree
        for path in h.old_diagrams():
            with self.subTest(os.path.relpath(path, h.ROOT)):
                w = h.load_window(path)
                self.wins.append(w)
                HeadlessCase._keep.append(w)
                self.assertEqual(validate_tree(w.scene.wireTree()), [])


if __name__ == '__main__':
    unittest.main()
