"""
Special block kinds come from supsisim.blockkinds: 'IOBlk' builds an
IOBlock, anything unknown a plain Block; blocks say if they generate code.

Run from the repository root:
    QT_QPA_PLATFORM=offscreen python -m unittest discover -s Tests/gui -v
"""

import os
import sys
import unittest

try:
    import PyQt6  # noqa: F401
except ImportError:  # pragma: no cover
    raise unittest.SkipTest('PyQt6 not available')

sys.path.insert(0, os.path.dirname(__file__))
import harness as h  # noqa: E402
from supsisim import blockkinds  # noqa: E402
from supsisim.block import Block  # noqa: E402
from supsisim.ioblock import IOBlock  # noqa: E402


def io_dict(name='in_1', pos=(0, 0)):
    return {"name": name, "inp": 0, "outp": 1, "inset": False, "outset": False,
            "icon": "IO", "params": "IOBlk", "help": "IO for subsystem",
            "dims": [60, 40], "flip": False, "pos": list(pos)}


_KEEP = []    # windows stay referenced so Qt never delivers events to a collected editor


class BlockKindsTests(unittest.TestCase):
    def setUp(self):
        self.w = h.make([])
        _KEEP.append(self.w)

    def tearDown(self):
        self.w.modified = False
        self.w.hide()

    def test_ioblk_dict_gives_ioblock(self):
        b = blockkinds.make_block(self.w.scene, io_dict())
        self.assertIsInstance(b, IOBlock)
        self.assertFalse(b.generatesCode)

    def test_other_dict_gives_block(self):
        b = blockkinds.make_block(self.w.scene, h.blk('A', 0, 1, (0, 0)))
        self.assertIs(type(b), Block)
        self.assertTrue(b.generatesCode)

    def test_scene_load_uses_registry(self):
        self.w.scene.loadBlock(io_dict('in_1', (100, 0)))
        self.assertEqual(len([b for b in self.w.scene.items() if isinstance(b, IOBlock)]), 1)


if __name__ == '__main__':
    unittest.main()
