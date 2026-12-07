"""Regression for source changes in the opaque guide reader's media broker."""
import shutil
import subprocess
import unittest
from pathlib import Path


class AssetAdapter(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is required for the iframe adapter regression')
    def test_latest_source_survives_markup_and_broker_races(self):
        result = subprocess.run(
            ['node', str(Path(__file__).with_suffix('.mjs'))],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"status": "passed"', result.stdout)


if __name__ == '__main__':
    unittest.main()
