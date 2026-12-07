import base64
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from midnight_archive import ENTRY, HTML_NAME, MEDIA, ZIP_NAME, make_archive, prepare_midnight_archive

ROOT = Path(__file__).resolve().parent.parent / 'site'


class MidnightArchiveTests(unittest.TestCase):
    def test_deterministic_and_offline(self):
        data = make_archive(ROOT)
        self.assertEqual(data, make_archive(ROOT))
        with ZipFile(io.BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            html = archive.read(HTML_NAME).decode()
            for path, mime in MEDIA.items():
                match = re.search(r'src="data:' + re.escape(mime) + r';base64,([^"]+)"', html)
                self.assertIsNotNone(match)
                self.assertEqual(base64.b64decode(match[1]), (ROOT / ENTRY).parent.joinpath(path).read_bytes())
        prepare_midnight_archive(ROOT, json.loads((ROOT/'data/guides.json').read_text()))

    def test_rejects_metadata_mismatch_before_publication(self):
        catalogue = json.loads((ROOT/'data/guides.json').read_text())
        next(g for g in catalogue['guides'] if g['id'] == 'polybius')['downloadSha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'does not match'):
            prepare_midnight_archive(ROOT, catalogue, publish=True)
