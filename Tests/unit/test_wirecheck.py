"""
Qt-free tests of the wiring check (supsisim.wirecheck).

Run from the repository root:
    python -m unittest discover -s Tests/unit -v
"""

import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'toolbox', 'supsisim'))

from supsisim.wirecheck import validate_level, validate_tree  # noqa: E402


def wire(start, end, from_ok=True, to_ok=True):
    return {'start': start, 'end': end, 'from_ok': from_ok, 'to_ok': to_ok}


def inp(block, k, pos, n):
    return {'block': block, 'k': k, 'pos': pos, 'n': n}


class WireCheckTest(unittest.TestCase):
    def test_clean_level(self):
        level = {'name': 'd', 'wires': [wire((40, 0), (160, 0))],
                 'inputs': [inp('B', 0, (160, 0), 1)]}
        self.assertEqual(validate_level(level), [])

    def test_each_message(self):
        level = {'name': 'd',
                 'wires': [wire((35, 0), (160, 0), from_ok=False),
                           wire((40, 0), (150.5, 20), to_ok=False)],
                 'inputs': [inp('B', 0, (160, 0), 2), inp('C', 1, (160, 20), 0)]}
        self.assertEqual(validate_level(level), [
            "d: wire from (35, 0) does not start on an output port",
            "d: wire to (150.5, 20) does not end on an input port",
            "d: input 0 of block 'B' at (160, 0) has 2 wires",
            "d: input 1 of block 'C' at (160, 20) is not connected",
        ])

    def test_tree_concatenates_levels(self):
        a = {'name': 'd', 'wires': [], 'inputs': [inp('B', 0, (0, 0), 0)]}
        b = {'name': 'd/S', 'wires': [], 'inputs': [inp('C', 0, (0, 0), 0)]}
        self.assertEqual(validate_tree([a, b]), [
            "d: input 0 of block 'B' at (0, 0) is not connected",
            "d/S: input 0 of block 'C' at (0, 0) is not connected",
        ])


if __name__ == '__main__':
    unittest.main()
