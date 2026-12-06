"""Focused validation for Jim 2's original JSON-media hosting transform."""
from pathlib import Path
import sys
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT.parent / 'repo/scripts'))
import base64, json, os, shutil, subprocess, tempfile, unittest
from unittest.mock import patch
import owner_archives as o

TEMP = ROOT / 'test-tmp'
TEMP.mkdir(exist_ok=True)
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jf2sAAAAASUVORK5CYII=')
WEBP = b'RIFF\x08\x00\x00\x00WEBPnative-sprite'
OGG = b'OggSnative-recording'
RESOLVER = "function asset(path){if(!path)return'';if(!embedded[path])return path;return 'native';}"

def record(mime, data):
    return {'mime': mime, 'b64': base64.b64encode(data).decode()}

def document(records, raw_table=None):
    table = raw_table if raw_table is not None else json.dumps(records)
    return ('<!doctype html><html><head><style>@font-face{font-family:Bangers;src:url(data:font/ttf;base64,Zm9udA==)}</style></head><body>'
        '<script id="guide-data" type="application/json">{"route":"keep exactly"}</script>'
        '<script id="embedded-assets" type="application/json">' + table + '</script>'
        '<script>const embedded=JSON.parse(document.getElementById("embedded-assets").textContent);' + RESOLVER + '</script>'
        '</body></html>').encode()

class Jim2Archives(unittest.TestCase):
    def test_original_media_paths_and_every_other_html_byte_are_preserved(self):
        entries = {'assets/sprite.webp': record('image/webp', WEBP),
                   'maps/room-00.png': record('image/png', PNG),
                   'assets/audio/theme.ogg': record('audio/ogg', OGG)}
        html = document(entries); block = o.script(html, 'embedded-assets')
        with tempfile.TemporaryDirectory(dir=TEMP) as directory:
            root = Path(directory)
            count, total, reader = o.split_embedded(html, root, 'ewj2-cartridge')
            self.assertEqual((count, total), (3, len(PNG) + len(WEBP) + len(OGG)))
            hosted = (root / 'guide.txt').read_bytes()
            self.assertEqual(hosted, html[:block.start(1)] + b'{}' + html[block.end(1):])
            self.assertEqual(len(hosted), reader)
            for path, item in entries.items():
                self.assertEqual((root / path).read_bytes(), base64.b64decode(item['b64']))
            self.assertFalse(list(root.rglob('*.html')))

    def rejected(self, html):
        with tempfile.TemporaryDirectory(dir=TEMP) as directory:
            root = Path(directory)
            with self.assertRaises(ValueError): o.split_embedded(html, root, 'ewj2-cartridge')
            self.assertEqual(list(root.iterdir()), [])

    def test_paths_cannot_escape_the_native_media_roots(self):
        for name in ('../x.png', 'assets/../x.png', 'maps/.hidden.png', '/maps/x.png',
                     'maps//x.png', 'maps/%2e%2e/x.png', 'https://example.com/x.png', 'other/x.png'):
            with self.subTest(name=name): self.rejected(document({name: record('image/png', PNG)}))

    def test_duplicate_keys_and_case_collisions_are_rejected(self):
        item = json.dumps(record('image/png', PNG))
        self.rejected(document({}, '{"maps/a.png":' + item + ',"maps/a.png":' + item + '}'))
        self.rejected(document({'maps/a.png': record('image/png', PNG), 'maps/A.png': record('image/png', PNG)}))

    def test_active_media_invalid_base64_and_mismatched_headers_are_rejected(self):
        for entries in ({'assets/a.svg': record('image/svg+xml', b'<svg/>')},
                        {'assets/a.png': record('text/html', b'<html/>')},
                        {'maps/a.png': record('image/png', b'OggSnot-a-png')},
                        {'maps/a.png': {'mime': 'image/png', 'b64': '%%%'}},
                        {'maps/a.png': {'mime': 'image/png', 'b64': '', 'url': 'x'}}):
            with self.subTest(entries=entries): self.rejected(document(entries))

    def test_asset_and_total_budgets_are_checked_before_output(self):
        html = document({'maps/a.png': record('image/png', PNG), 'maps/b.png': record('image/png', PNG)})
        with patch.object(o, 'MAX_ASSET', len(PNG) - 1): self.rejected(html)
        with patch.object(o, 'MAX_TOTAL', len(PNG) * 2 - 1): self.rejected(html)

    def test_unexpected_resolver_or_table_identity_fails_closed(self):
        html = document({'maps/a.png': record('image/png', PNG)})
        self.rejected(html.replace(b'if(!embedded[path])return path;', b'if(!embedded[path])return "missing";'))
        self.rejected(html.replace(b'id="embedded-assets" type="application/json"', b'id="embedded-assets"'))
        self.rejected(html.replace(b'id="guide-data"', b'id="unexpected-data"'))
        self.rejected(html.replace(b'</body>', b'<script id="embedded-assets" type="application/json">{}</script></body>'))

    def test_original_fallback_resolves_every_real_hosted_path_without_a_browser(self):
        configured = os.environ.get('EWJ2_TEST_HTML')
        candidates = ([Path(configured)] if configured else []) + [
            ancestor / 'ewj2/output/Earthworm_Jim_2_Cartridge_Secrets_Edition.html'
            for ancestor in ROOT.parents]
        source_path = next((path for path in candidates if path.is_file()), None)
        if source_path is None or shutil.which('node') is None:
            self.skipTest('Optional original-edition resolver check requires EWJ2_TEST_HTML and Node; fixture tests remain self-contained.')
        source = source_path.read_bytes()
        paths = list(json.loads(o.script(source, 'embedded-assets')[1]))
        app = source[source.index(b'function asset(path)'):]
        function = app[:app.index(b'\nconst C=')].decode()
        program = ('const vm=require("node:vm");const assert=require("node:assert/strict");'
            'const paths=' + json.dumps(paths) + ';const code=' + json.dumps('const embedded={},blobCache=new Map();' + function + ';paths.map(asset)')
            + ';assert.deepEqual(Array.from(vm.runInNewContext(code,{paths})),paths);process.stdout.write(String(paths.length));')
        result = subprocess.run(['node', '-e', program], capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout, '299')

if __name__ == '__main__': unittest.main()
