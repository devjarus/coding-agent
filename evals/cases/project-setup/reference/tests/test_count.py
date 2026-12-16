import subprocess
import sys
import unittest


class Job(unittest.TestCase):
    def test_count(self):
        result = subprocess.check_output([sys.executable, 'dist/count.pyz'], env={'COUNT': '1'})
        self.assertEqual(result, b'1\n')
