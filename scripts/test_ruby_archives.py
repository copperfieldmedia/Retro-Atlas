"""Check Ruby's passive-media split and preservation of its embedded runtime."""
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import owner_archives as o


PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jf2sAAAAASUVORK5CYII=')
WEBP = b'RIFF\x08\x00\x00\x00WEBPnative-sprite'
WAV = b'RIFF\x08\x00\x00\x00WAVEnative-cry'
OGG = b'OggSnative-recording'
WASM = b'\x00asm\x01\x00\x00\x00'
RESOLVER = "function asset(path){if(!path)return'';if(!E[path])return path;return 'native';}"


def record(mime, data):
    return {'mime': mime, 'b64': base64.b64encode(data).decode()}


def runtime():
    return {'assets/battle/mgba.js': record('text/javascript', b'window.mGBA=function(){};'),
            'assets/battle/ruby-battle.js': record('text/javascript', b'window.RubyBattle={};'),
            'assets/battle/mgba.wasm': record('application/wasm', WASM)}


def document(records=None, raw_table=None):
    values = runtime()
    values.update(records or {})
    table = raw_table if raw_table is not None else json.dumps(values)
    return ('<!doctype html><html><head><style>body{color:#532}</style></head><body>'
            '<script id="guide-data" type="application/json">{"route":"keep exactly"}</script>'
            '<script id="embedded-assets" type="application/json">' + table + '</script>'
            '<script>const E=JSON.parse(document.getElementById("embedded-assets").textContent);'
            + RESOLVER + '</script></body></html>').encode()


class RubyArchives(unittest.TestCase):
    def rejected(self, html):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                o.split_embedded(html, root, 'ruby-cartridge')
            self.assertEqual(list(root.iterdir()), [])

    def test_passive_media_externalizes_while_runtime_fonts_notices_and_source_survive(self):
        passive = {'assets/pokemon/groudon.png': record('image/png', PNG),
                   'assets/maps/littleroot.webp': record('image/webp', WEBP),
                   'assets/audio/cry.wav': record('audio/x-wav', WAV),
                   'assets/audio/theme.ogg': record('audio/ogg', OGG)}
        retained = {**runtime(),
                    'assets/fonts/ChakraPetch-Bold.ttf': record('font/ttf', b'\x00\x01\x00\x00native-font'),
                    'assets/battle/NOTICE.txt': record('text/plain', b'Original engine credits')}
        source = document({**passive, **retained})
        table = o.script(source, 'embedded-assets')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            count, total, reader = o.split_embedded(source, root, 'ruby-cartridge')
            hosted = (root / 'guide.txt').read_bytes()
            hosted_table = o.script(hosted, 'embedded-assets')
            self.assertEqual((count, total), (4, len(PNG) + len(WEBP) + len(WAV) + len(OGG)))
            self.assertEqual(reader, len(hosted))
            self.assertEqual(json.loads(hosted_table[1]), retained)
            self.assertEqual(hosted[:hosted_table.start(1)], source[:table.start(1)])
            self.assertEqual(hosted[hosted_table.end(1):], source[table.end(1):])
            for name, value in passive.items():
                self.assertEqual((root / name).read_bytes(), base64.b64decode(value['b64']))
            for name in retained:
                self.assertFalse((root / name).exists())
            self.assertEqual({path.suffix for path in root.rglob('*') if path.is_file()},
                             {'.txt', '.png', '.webp', '.wav', '.ogg'})

    def test_paths_duplicates_and_case_collisions_are_rejected_before_output(self):
        for name in ('../x.png', 'assets/../x.png', 'assets/.hidden.png', '/assets/x.png',
                     'assets//x.png', 'assets/%2e%2e/x.png', 'https://example.com/x.png',
                     'other/x.png', 'assets/a\\b.png'):
            with self.subTest(name=name):
                self.rejected(document({name: record('image/png', PNG)}))
        item = json.dumps(record('image/png', PNG))
        self.rejected(document(raw_table='{"assets/a.png":' + item + ',"assets/a.png":' + item + '}'))
        self.rejected(document({'assets/a.png': record('image/png', PNG),
                                'assets/A.png': record('image/png', PNG)}))
        self.rejected(document(raw_table='{"assets/a.png":{"mime":"image/png","mime":"image/png","b64":"eA=="}}'))

    def test_only_known_runtime_is_retained_and_passive_types_cannot_hide_active_content(self):
        for entries in ({'assets/a.svg': record('image/svg+xml', b'<svg/>')},
                        {'assets/a.js': record('text/javascript', b'alert(1)')},
                        {'assets/another.wasm': record('application/wasm', WASM)},
                        {'assets/a.png': record('text/html', b'<html/>')},
                        {'assets/a.png': record('image/png', OGG)},
                        {'assets/a.webp': record('image/webp', WAV)},
                        {'assets/a.wav': record('audio/x-wav', WEBP)},
                        {'assets/a.ogg': record('audio/ogg', PNG)},
                        {'assets/a.png': {'mime': 'image/png', 'b64': '%%%'}},
                        {'assets/a.png': {'mime': 'image/png', 'b64': '', 'url': 'x'}},
                        {'assets/battle/mgba.wasm': record('application/wasm', b'not a module')},
                        {'assets/battle/mgba.js': record('text/plain', b'wrong MIME')},
                        {'assets/battle/mgba.js': record('text/javascript', b'\x00invalid')},
                        {'assets/fonts/ChakraPetch-Bold.ttf': record('font/ttf', PNG)}):
            with self.subTest(entries=entries):
                self.rejected(document(entries))

    def test_limits_and_missing_runtime_fail_before_emitting_partial_assets(self):
        source = document({'assets/a.png': record('image/png', PNG)})
        with patch.object(o, 'MAX_ASSET', len(PNG) - 1):
            self.rejected(source)
        with patch.object(o, 'MAX_TOTAL', len(PNG)):
            self.rejected(source)
        for missing in runtime():
            values = {key: value for key, value in runtime().items() if key != missing}
            values['assets/a.png'] = record('image/png', PNG)
            self.rejected(document(raw_table=json.dumps(values)))

    def test_wrong_resolver_duplicate_table_or_missing_data_is_rejected(self):
        source = document({'assets/a.png': record('image/png', PNG)})
        for modified in (source.replace(b'if(!E[path])return path;', b'if(!E[path])return "missing";'),
                         source.replace(b'id="embedded-assets" type="application/json"', b'id="embedded-assets"'),
                         source.replace(b'id="guide-data"', b'id="missing-data"'),
                         source.replace(b'</body>', b'<script id="embedded-assets" type="application/json">{}</script></body>')):
            self.rejected(modified)

    def test_actual_reviewed_edition_preserves_every_asset_and_other_html_byte(self):
        configured = os.environ.get('RUBY_TEST_HTML')
        if not configured:
            self.skipTest('Optional complete-edition check requires RUBY_TEST_HTML; fixture boundary tests are self-contained.')
        source = Path(configured).read_bytes()
        table = o.script(source, 'embedded-assets')
        original = json.loads(table[1])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            count, total, reader = o.split_embedded(source, root, 'ruby-cartridge')
            hosted = (root / 'guide.txt').read_bytes()
            hosted_table = o.script(hosted, 'embedded-assets')
            retained = json.loads(hosted_table[1])
            self.assertEqual(hosted[:hosted_table.start(1)], source[:table.start(1)])
            self.assertEqual(hosted[hosted_table.end(1):], source[table.end(1):])
            external = [name for name in original if name not in retained]
            self.assertEqual(count, len(external))
            self.assertEqual(reader, len(hosted))
            self.assertEqual(total, sum((root / name).stat().st_size for name in external))
            for name, value in original.items():
                if name in retained:
                    self.assertEqual(retained[name], value)
                    self.assertFalse((root / name).exists())
                else:
                    expected = base64.b64decode(value['b64'])
                    actual = (root / name).read_bytes()
                    self.assertEqual(hashlib.sha256(actual).digest(), hashlib.sha256(expected).digest())
                    self.assertIn(Path(name).suffix, ('.png', '.webp', '.wav', '.ogg'))
            self.assertEqual({path.relative_to(root).as_posix() for path in root.rglob('*') if path.is_file()},
                             {'guide.txt', *external})


if __name__ == '__main__':
    unittest.main()
