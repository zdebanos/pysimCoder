"""
Checks of the Qt-free Goto/From tag rules (supsisim.goto_from).

Run from the repository root:
    python -m unittest discover -s Tests/unit -v
"""

import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'toolbox', 'supsisim'))

from supsisim.goto_from import parse_tag, validate_level, validate_tree  # noqa: E402


class ParseTagTests(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(parse_tag('gotoBlk|Tag: A: str'), 'A')
        self.assertEqual(parse_tag("fromBlk|Tag:'we':str"), 'we')
        self.assertEqual(parse_tag('fromBlk|Tag:  "x1" : str'), 'x1')
        self.assertEqual(parse_tag('fromBlk|Tag: : str'), '')
        self.assertEqual(parse_tag('fromBlk'), '')


def lvl(gotos=(), froms=(), feeds=None, name='top'):
    return {'name': name, 'gotos': list(gotos), 'froms': list(froms),
            'feeds': feeds if feeds is not None else {t: None for _, t in gotos}}


class ValidateTests(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(validate_level(lvl([('Goto', 'a')], [('From', 'a'), ('From1', 'a')])), [])

    def test_goto_without_from_ok(self):
        self.assertEqual(validate_level(lvl([('Goto', 'a')])), [])

    def test_duplicate_goto(self):
        self.assertEqual(validate_level(lvl([('Goto', 'a'), ('Goto1', 'a')])),
                         ["top: Goto blocks Goto, Goto1 share the tag 'a'"])

    def test_from_without_goto(self):
        self.assertEqual(validate_level(lvl([], [('From', 'b')])),
                         ["top: From block From has no Goto with the tag 'b'"])

    def test_empty_tag(self):
        self.assertEqual(validate_level(lvl([('Goto', '')], [('From', '')], {'': None})),
                         ["top: Goto block Goto has an empty tag",
                          "top: From block From has an empty tag"])

    def test_loop(self):
        m = validate_level(lvl([('G1', 'a'), ('G2', 'b')], [('F1', 'a'), ('F2', 'b')],
                               {'a': 'b', 'b': 'a'}))
        self.assertEqual(m, ["top: the tags a, b feed each other in a loop"])

    def test_unfed_goto_with_froms(self):
        level = lvl([('Goto', 'a')], [('From', 'a')])
        level['unfed'] = [('Goto', 'a')]
        self.assertEqual(validate_level(level),
                         ["top: Goto block Goto has no input, but From blocks use the tag 'a'"])

    def test_unfed_goto_without_froms_ok(self):
        level = lvl([('Goto', 'a')])
        level['unfed'] = [('Goto', 'a')]
        self.assertEqual(validate_level(level), [])

    def test_tree_prefixes_levels(self):
        self.assertEqual(validate_tree([lvl(), lvl([], [('From', 'z')], name='top/Sub')]),
                         ["top/Sub: From block From has no Goto with the tag 'z'"])


if __name__ == '__main__':
    unittest.main()
