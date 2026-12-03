import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from owner_archives import OOT_FIXED_ZIP, checked_html, update_oot_download
from release_assets import archive_url


class OcarinaDownloadTests(unittest.TestCase):
    def test_fixed_package_has_patched_html_and_keeps_only_ocarina_history(self):
        name = 'Adventure.html'
        original = b'<!doctype html><p>Original</p>'
        patched = b'<!doctype html><p>Patched</p>'
        notes = b'Original credits.'
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as package:
            package.writestr(name, original)
            package.writestr('credits.txt', notes)
        raw = data.getvalue()
        old = archive_url('shared', 'Ocarina.zip')
        earlier = archive_url('originals', 'Ocarina.zip')
        perfect_dark = archive_url('shared', 'Perfect_Dark.zip')
        source = {'url': old, 'sizeBytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                  'htmlName': name, 'htmlBytes': len(original), 'htmlSha256': hashlib.sha256(original).hexdigest()}
        oot = {'download': old, 'previousDownloads': [earlier, old], 'ownerArchive': source}
        pd = {'download': perfect_dark}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            update_oot_download(root, oot, source, raw, patched, publish=False, local=True)
            new = (root / 'downloads' / OOT_FIXED_ZIP).read_bytes()
            self.assertEqual(checked_html(new, oot['ownerArchive']), patched)
            with zipfile.ZipFile(io.BytesIO(new)) as archive:
                self.assertEqual(archive.read('credits.txt'), notes)
            self.assertEqual(oot['download'], f'downloads/{OOT_FIXED_ZIP}')
            self.assertEqual(oot['downloadSha256'], hashlib.sha256(new).hexdigest())
            self.assertEqual(oot['previousDownloads'], [old, earlier])
            self.assertNotEqual(oot['ownerArchive']['url'], old)
            self.assertNotIn(pd['download'], oot['previousDownloads'])


if __name__ == '__main__':
    unittest.main()
