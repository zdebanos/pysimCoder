"""
Goto/From blocks: a From with tag x behaves exactly as if wired to whatever
feeds the Goto with tag x in the same diagram level. Every convergence test
builds a diagram twice, with Goto/From and with the wire drawn, and requires
the generated tmp.py to be identical.

Run from the repository root:
    QT_QPA_PLATFORM=offscreen python -m unittest discover -s Tests/gui -v
"""

import json
import os
import sys
import unittest
from unittest import mock

try:
    import PyQt6  # noqa: F401
except ImportError:  # pragma: no cover
    raise unittest.SkipTest('PyQt6 not available')

sys.path.insert(0, os.path.dirname(__file__))
import harness as h  # noqa: E402
import codegen_cases as cc  # noqa: E402
from harness import QPointF  # noqa: E402
from supsisim.block import Block  # noqa: E402
from supsisim.tagblock import GotoBlock, FromBlock, matching_goto  # noqa: E402

BLOCKS = os.path.join(h.ROOT, 'resources', 'blocks', 'blocks')


def goto(name, tag, pos):
    return dict(h.blk(name, 1, 0, pos), params=f'gotoBlk|Tag: {tag}: str', icon='GOTO')


def frm(name, tag, pos):
    return dict(h.blk(name, 0, 1, pos), params=f'fromBlk|Tag: {tag}: str', icon='FROM')


def out(w, name, k=0):
    return cc.ports(cc.find(w.scene, name))[1][k]


def inp(w, name, k=0):
    return cc.ports(cc.find(w.scene, name))[0][k]


def wire(w, a, b, k=0):
    """Out port 0 of block a to in port k of block b."""
    return cc.wire(w.scene, out(w, a), inp(w, b, k))


class TagCase(unittest.TestCase):
    _keep = []     # windows stay referenced: Qt must never reach a collected editor

    def setUp(self):
        self.wins = []

    def tearDown(self):
        for w in self.wins:
            w.modified = False
            w.hide()

    def make(self, blocks):
        w = h.make(blocks)
        self.wins.append(w)
        TagCase._keep.append(w)
        return w

    def assertConverges(self, tagged, drawn):
        d = cc.generate(drawn.scene)
        self.assertIsNotNone(d)
        self.assertEqual(cc.generate(tagged.scene), d)


class ConvergenceTests(TagCase):
    def test_converges_simple(self):
        t = self.make([h.blk('A', 0, 1, (-300, 0)), goto('G', 'x', (-100, 0)),
                       frm('F', 'x', (-100, 150)), h.blk('B', 1, 1, (100, 150)),
                       h.blk('D', 1, 0, (300, 150))])
        wire(t, 'A', 'G')
        wire(t, 'F', 'B')
        wire(t, 'B', 'D')
        d = self.make([h.blk('A', 0, 1, (-300, 0)), h.blk('B', 1, 1, (100, 150)),
                       h.blk('D', 1, 0, (300, 150))])
        wire(d, 'A', 'B')
        wire(d, 'B', 'D')
        self.assertConverges(t, d)

    def test_converges_fanout(self):
        t = self.make([h.blk('A', 0, 1, (-300, 0)), goto('G', 'x', (-100, 0)),
                       frm('F1', 'x', (-100, 100)), frm('F2', 'x', (-100, 200)),
                       h.blk('C', 2, 1, (100, 150)), h.blk('D', 1, 0, (300, 150))])
        wire(t, 'A', 'G')
        wire(t, 'F1', 'C', 0)
        wire(t, 'F2', 'C', 1)
        wire(t, 'C', 'D')
        d = self.make([h.blk('A', 0, 1, (-300, 0)), h.blk('C', 2, 1, (100, 150)),
                       h.blk('D', 1, 0, (300, 150))])
        wire(d, 'A', 'C', 0)
        wire(d, 'A', 'C', 1)
        wire(d, 'C', 'D')
        self.assertConverges(t, d)

    def test_converges_inside_subsystem(self):
        t = self.make([h.blk('A', 0, 1, (-300, 0)), goto('G', 'x', (-100, 0)),
                       frm('F', 'x', (-100, 150)), h.blk('B', 1, 1, (100, 150)),
                       h.blk('D', 1, 0, (300, 150))])
        wire(t, 'A', 'G')
        wire(t, 'F', 'B')
        wire(t, 'B', 'D')
        cc.make_subsystem(t, [cc.find(t.scene, n) for n in ('G', 'F', 'B')])
        d = self.make([h.blk('A', 0, 1, (-300, 0)), h.blk('B', 1, 1, (100, 150)),
                       h.blk('D', 1, 0, (300, 150))])
        wire(d, 'A', 'B')
        wire(d, 'B', 'D')
        cc.make_subsystem(d, [cc.find(d.scene, 'B')])
        self.assertConverges(t, d)

    def test_converges_across_subsystem_ports(self):
        # A -> [S1: B] -> Goto x ; From x -> [S2: C] -> D   ==   A -> [S1: B] -> [S2: C] -> D
        t = self.make([h.blk('A', 0, 1, (-400, 0)), h.blk('B', 1, 1, (-200, 0)),
                       goto('G', 'x', (0, 0)), frm('F', 'x', (0, 150)),
                       h.blk('C', 1, 1, (200, 150)), h.blk('D', 1, 0, (400, 150))])
        wire(t, 'A', 'B')
        wire(t, 'B', 'G')
        wire(t, 'F', 'C')
        wire(t, 'C', 'D')
        cc.make_subsystem(t, [cc.find(t.scene, 'B')])
        cc.make_subsystem(t, [cc.find(t.scene, 'C')])
        self.assertConverges(t, cc.build_subsys_to_subsys())

    def test_goto_fed_through_branch(self):
        # A -> B drawn with the mouse, then a branch from the Goto's input to
        # that wire; From x -> E
        t = self.make([h.blk('A', 0, 1, (-300, 0)), h.blk('B', 1, 0, (0, 150)),
                       goto('G', 'x', (300, 200)), frm('F', 'x', (-300, -200)),
                       h.blk('E', 1, 0, (0, -200))])
        dr = h.Driver(t)
        dr.click(-260, 0)
        dr.glide(-260, 0, -40, 150)
        dr.click(-40, 150)
        dr.click(260, 200)
        dr.click(-150, 94)
        self.assertEqual(dr.node_positions(), [(-150, 94)])
        wire(t, 'F', 'E')
        d = self.make([h.blk('A', 0, 1, (-300, 0)), h.blk('B', 1, 0, (0, 150)),
                       h.blk('E', 1, 0, (0, -200))])
        wire(d, 'A', 'B')
        wire(d, 'A', 'E')
        self.assertConverges(t, d)


class TagBlockTests(TagCase):
    def test_one_level_only(self):
        t = self.make([h.blk('A', 0, 1, (-300, 0)), goto('G', 'x', (-100, 0)),
                       frm('F', 'x', (-100, 150)), h.blk('B', 1, 1, (100, 150)),
                       h.blk('D', 1, 0, (300, 150))])
        wire(t, 'A', 'G')
        wire(t, 'F', 'B')
        wire(t, 'B', 'D')
        sub = cc.make_subsystem(t, [cc.find(t.scene, n) for n in ('F', 'B')])
        self.assertIsNone(matching_goto(sub.sceneSubs, 'x'))
        f = cc.find(sub.sceneSubs, 'F')
        self.assertEqual(f.getPorts()[1][0].nodeID, '0')

    def test_save_has_standard_keys(self):
        t = self.make([h.blk('A', 0, 1, (-300, 0)), goto('G', 'x', (-100, 0)),
                       frm('F', 'x', (-100, 150)), h.blk('B', 1, 0, (100, 150))])
        plain = set(cc.find(t.scene, 'A').save())
        self.assertEqual(set(cc.find(t.scene, 'G').save()), plain)
        self.assertEqual(set(cc.find(t.scene, 'F').save()), plain)
        data = {}
        t.scene.DgmToDict(data)
        r = self.make([])
        r.scene.DictToDgm(data)
        g, f = cc.find(r.scene, 'G'), cc.find(r.scene, 'F')
        self.assertIsInstance(g, GotoBlock)
        self.assertIsInstance(f, FromBlock)
        self.assertEqual((g.tag, f.tag), ('x', 'x'))

    def test_clone_keeps_kind_and_tag(self):
        t = self.make([frm('F', 'x', (0, 0))])
        c = cc.find(t.scene, 'F').clone(QPointF(20, 20))
        self.assertIs(type(c), FromBlock)
        self.assertEqual(c.tag, 'x')

    def test_library_xblk_loads(self):
        with open(os.path.join(BLOCKS, 'folders'), encoding='utf-8') as f:
            self.assertIn('routing', [l.strip() for l in f])
        t = self.make([])
        for fn, cls in (('Goto.xblk', GotoBlock), ('From.xblk', FromBlock)):
            with open(os.path.join(BLOCKS, 'routing', fn), encoding='utf-8') as f:
                el = json.load(f)
            self.assertEqual(el['lib'], 'routing')
            lib_block = Block(None, t.scene, el['name'], el['ip'], el['op'],
                              el['stin'] == 1, el['stout'] == 1, el['icon'],
                              el['params'], el['help'], 60, False)
            d = lib_block.save()
            lib_block.remove()
            t.scene.loadBlock(d)
            b = [x for x in t.scene.items() if isinstance(x, cls)]
            self.assertEqual(len(b), 1)
            self.assertEqual(b[0].tag, 'A')

    def test_params_edit_changes_tag(self):
        t = self.make([frm('F', 'x', (0, 0))])
        f = cc.find(t.scene, 'F')
        f.params = 'fromBlk|Tag: y: str'
        self.assertEqual(f.tag, 'y')

    def test_paints_normal_and_flipped(self):
        t = self.make([goto('G', 'x', (-100, 0)), frm('F', 'x', (100, 0))])
        f = cc.find(t.scene, 'F')
        f.flip = True
        f.setFlip()
        img = h.Driver(t).grab_image()
        self.assertFalse(img.isNull())

    def test_undo_keeps_kind_and_tag(self):
        t = self.make([frm('F', 'x', (0, 0))])
        t.scene.DgmToUndo()
        cc.find(t.scene, 'F').params = 'fromBlk|Tag: y: str'
        t.scene.undoDgm()
        f = cc.find(t.scene, 'F')
        self.assertIsInstance(f, FromBlock)
        self.assertEqual(f.tag, 'x')


class TagCheckTests(TagCase):
    """Tags are checked before Simulate and Generate C-code."""

    def act(self, w, act='codegenAct', target='codegen'):
        import supsisim.pyEdit as pe
        with mock.patch.object(pe.QMessageBox, 'warning') as warn, \
                mock.patch.object(w.scene, target, return_value=True) as spy:
            res = getattr(w, act)()
        return res, warn, spy

    def assertBlocked(self, res, warn, spy, *texts):
        self.assertFalse(res)
        spy.assert_not_called()
        self.assertEqual(warn.call_count, 1)
        self.assertEqual(warn.call_args[0][1], 'Goto/From tags')
        for t in texts:
            self.assertIn(t, warn.call_args[0][2])

    def simple(self):
        w = self.make([h.blk('A', 0, 1, (-300, 0)), goto('G', 'x', (-100, 0)),
                       frm('F', 'x', (-100, 150)), h.blk('B', 1, 0, (100, 150))])
        wire(w, 'A', 'G')
        wire(w, 'F', 'B')
        return w

    def test_valid_tags_pass(self):
        w = self.simple()
        self.assertTrue(w.checkDiagram())
        res, warn, spy = self.act(w)
        warn.assert_not_called()
        spy.assert_called_once_with(True)

    def test_duplicate_goto_blocks_codegen(self):
        w = self.simple()
        w.scene.clearSelection()
        cc.find(w.scene, 'G').setSelected(True)
        w.copyAct()
        w.scene.evpos = QPointF(-100, 300)
        w.editor.pasteBlock()
        self.assertEqual(len([b for b in w.scene.items() if isinstance(b, GotoBlock)]), 2)
        self.assertBlocked(*self.act(w), "share the tag 'x'")

    def test_deleted_goto_reported(self):
        w = self.simple()
        cc.find(w.scene, 'G').remove()
        self.assertBlocked(*self.act(w), "untitled: From block F has no Goto with the tag 'x'")

    def test_goto_moved_into_subsystem_reported(self):
        w = self.simple()
        cc.make_subsystem(w, [cc.find(w.scene, 'A'), cc.find(w.scene, 'G')])
        self.assertBlocked(*self.act(w), "untitled: From block F has no Goto with the tag 'x'")

    def test_tag_loop_reported(self):
        w = self.make([frm('Fa', 'a', (-300, 0)), goto('Gb', 'b', (-100, 0)),
                       frm('Fb', 'b', (-300, 150)), goto('Ga', 'a', (-100, 150)),
                       h.blk('B', 1, 0, (100, 300)), frm('Fc', 'a', (-100, 300))])
        wire(w, 'Fa', 'Gb')
        wire(w, 'Fb', 'Ga')
        wire(w, 'Fc', 'B')
        self.assertBlocked(*self.act(w), "untitled: the tags a, b feed each other in a loop")

    def test_unfed_goto_reported(self):
        # drawn equivalent (an unconnected input) is rejected by codegen too
        w = self.make([goto('G', 'x', (-100, 0)), frm('F', 'x', (-100, 150)),
                       h.blk('B', 1, 0, (100, 150))])
        wire(w, 'F', 'B')
        self.assertBlocked(*self.act(w), "untitled: Goto block G has no input, but From blocks use the tag 'x'")

    def test_run_checks_tags(self):
        w = self.simple()
        cc.find(w.scene, 'G').remove()
        self.assertBlocked(*self.act(w, 'runAct', 'simrun'), "has no Goto with the tag 'x'")


if __name__ == '__main__':
    unittest.main()
