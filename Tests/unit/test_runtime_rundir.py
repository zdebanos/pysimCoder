"""
Qt-free tests of the run directory used by `pysimCoder -g --run-dir`.

Run from the repository root:
    python -m unittest discover -s Tests/unit -v
"""

import os
import re
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
os.environ.setdefault('PYSUPSICTRL', ROOT)
sys.path.insert(0, os.path.join(ROOT, 'toolbox', 'supsisim'))

from supsisim.runtime.rundir import newestRunDir, prepareRunDir  # noqa: E402


class RunDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.base = os.path.join(self.tmp, 'runs')
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.tmp)

    def test_explicit_relative_dir_is_created_absolute(self):
        path = prepareRunDir(os.path.join('out', 'r'), 'dgm', self.base)
        self.assertEqual(os.path.realpath(path), os.path.join(self.tmp, 'out', 'r'))
        self.assertTrue(os.path.isabs(path))
        self.assertTrue(os.path.isdir(path))

    def test_existing_dir_is_reused(self):
        first = prepareRunDir('r', 'dgm', self.base)
        self.assertEqual(prepareRunDir('r', 'dgm', self.base), first)

    def test_empty_arg_makes_new_run_dir(self):
        path = prepareRunDir('', 'dgm', self.base)
        self.assertEqual(os.path.dirname(path), self.base)
        self.assertRegex(os.path.basename(path), re.compile(r'dgm_\d{8}-\d{6}(-\d+)?$'))
        self.assertEqual(newestRunDir('dgm', self.base), path)


if __name__ == '__main__':
    unittest.main()
