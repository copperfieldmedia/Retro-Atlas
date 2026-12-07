"""Check the reviewed cartridge editions' passive-media adapters."""
import base64
import hashlib
import json
import re
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from owner_archives import split_embedded


def packed(data):
    encoder = zlib.compressobj(wbits=-15)
    return encoder.compress(data) + encoder.flush()


def native_document(prefix, records):
    metadata, blocks = [], []
    for index, record in enumerate(records):
        name, mime, data, compressed = record
        identifier = f'{prefix}-embedded-{index:04}'
        for alias in name if isinstance(name, list) else [name]:
            metadata.append(json.dumps(alias) + ':{id:' + json.dumps(identifier)
                            + ',m:' + json.dumps(mime)
                            + f',n:{len(data)},z:{int(compressed)}' + '}')
        encoded = base64.b64encode(packed(data) if compressed else data).decode()
        blocks.append(f'<script type="application/octet-stream" id="{identifier}">{encoded}</script>')
    loader = ('(()=>{const metadata={' + ','.join(metadata)
              + '};globalThis.__' + prefix.upper()
              + '_ASSETS__=new Proxy(Object.create(null),{get(t,p){return "embedded:"+String(p)}});})();')
    source = ('<!doctype html><html><body>' + ''.join(blocks)
              + f'<script id="{prefix}-offline-loader">{loader}</script>'
              + '<script id="original-app">window.originalApplication = true;</script></body></html>')
    return source.encode(), loader.encode()


def pugsley_document(assets):
    table = json.dumps(assets, separators=(',', ':'))
    return ('<!doctype html><html><body><script type="application/json" id="guide-assets">'
            + table + '</script><script>const A=JSON.parse(document.getElementById("guide-assets").textContent);'
            'const src=k=>A[k][0]==="@"?A[A[k].slice(1)]:A[k];</script></body></html>').encode()


class CartridgeArchives(unittest.TestCase):
    def test_cartridges_preserve_native_bytes_aliases_and_embedded_active_types(self):
        records = [
            (['assets/rom/map.png', 'assets/rom/map-copy.png'], 'image/png', b'PNG pixels' * 30, True),
            ('assets/rom/skip.gif', 'image/gif', b'GIF89a animation', False),
            ('assets/audio/theme.ogg', 'audio/ogg', b'OggS recording', False),
            ('assets/art/portrait.jpeg', 'image/jpeg', b'JPEG original', True),
            ('assets/icon.svg', 'image/svg+xml', b'<svg></svg>', True),
            ('assets/font.ttf', 'font/ttf', b'original font', False),
            ('assets/notices.txt', 'text/plain;charset=utf-8', b'credits', False),
        ]
        for prefix in ('ewj', 'smw', 'comix', 'pitfall', 'pond', 'blues', 'dkc2', 'alttp', 'duke'):
            with self.subTest(prefix=prefix), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source, loader = native_document(prefix, records)
                count, total, reader = split_embedded(source, root, prefix + '-cartridge')
                self.assertEqual(count, 5)
                self.assertEqual(total, len(records[0][2]) * 2 + sum(len(r[2]) for r in records[1:4]))
                hosted = (root / 'guide.txt').read_bytes()
                self.assertEqual(reader, len(hosted))
                self.assertIn(loader, hosted)
                self.assertIn(b'<script id="original-app">window.originalApplication = true;</script>', hosted)
                self.assertEqual(hosted.count(b'application/octet-stream'), 3)
                for name, _, data, _ in records[:4]:
                    for alias in name if isinstance(name, list) else [name]:
                        self.assertEqual((root / alias).read_bytes(), data)
                self.assertFalse((root / 'assets/icon.svg').exists())
                self.assertFalse((root / 'assets/font.ttf').exists())
                self.assertFalse((root / 'assets/notices.txt').exists())
                self.assertIn(('old=globalThis.__' + prefix.upper() + '_ASSETS__').encode(), hosted)

    def test_dkc2_preserves_native_webp_audio_aliases_and_original_application(self):
        records = [
            ('assets/art/diddy-dixie-cover.png', 'image/png', b'native RGBA cover', True),
            (['assets/sprites/diddy/animation.webp', 'assets/sprites/diddy-copy.webp'],
             'image/webp', b'RIFF native lossless animation', False),
            ('assets/audio/music-09.ogg', 'audio/ogg', b'OggS native soundtrack', False),
            ('assets/icons/retained.svg', 'image/svg+xml', b'<svg></svg>', True),
        ]
        source, loader = native_document('dkc2', records)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            count, total, reader = split_embedded(source, root, 'dkc2-cartridge')
            self.assertEqual(count, 4)
            self.assertEqual(total, len(records[0][2]) + len(records[1][2]) * 2 + len(records[2][2]))
            hosted = (root / 'guide.txt').read_bytes()
            self.assertEqual(reader, len(hosted))
            self.assertIn(loader, hosted)
            self.assertIn(b'<script id="original-app">window.originalApplication = true;</script>', hosted)
            self.assertIn(b'old=globalThis.__DKC2_ASSETS__', hosted)
            for names, _, data, _ in records[:3]:
                for name in names if isinstance(names, list) else [names]:
                    self.assertEqual((root / name).read_bytes(), data)
            self.assertFalse((root / 'assets/icons/retained.svg').exists())
            self.assertEqual(hosted.count(b'application/octet-stream'), 1)

    def test_pond_retains_sprite_json_inert_without_enabling_other_formats(self):
        metadata = b'{"id":"james-running","frameCount":6}'
        records = [
            ('assets/sprites/james-running/poster.png', 'image/png', b'native pixels', False),
            ('assets/sprites/james-running/metadata.json', 'application/json', metadata, True),
        ]
        source, loader = native_document('pond', records)
        json_block = re.search(rb'<script type="application/octet-stream" id="pond-embedded-0001">.*?</script>', source).group(0)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            count, total, _ = split_embedded(source, root, 'pond-cartridge')
            self.assertEqual((count, total), (1, len(b'native pixels')))
            self.assertFalse((root / records[1][0]).exists())
            hosted = (root / 'guide.txt').read_bytes()
            self.assertIn(json_block, hosted)
            self.assertIn(loader, hosted)
        for prefix in ('ewj', 'smw', 'comix', 'pitfall', 'blues', 'dkc2', 'alttp'):
            legacy, _ = native_document(prefix, [records[1]])
            with self.subTest(prefix=prefix), tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(ValueError, 'Unknown embedded asset type'):
                    split_embedded(legacy, Path(directory), prefix + '-cartridge')
        for mime in ('text/html', 'application/javascript'):
            changed, _ = native_document('pond', [(records[1][0], mime, metadata, True)])
            with self.subTest(mime=mime), tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(ValueError, 'Unknown embedded asset type'):
                    split_embedded(changed, Path(directory), 'pond-cartridge')
                self.assertFalse(list(Path(directory).rglob('*')))

    def test_duke_retains_research_and_animation_json_without_externalising_it(self):
        records = [
            ('assets/maps/textures/wall-033.png', 'image/png', b'native wall pixels', False),
            ('assets/evidence/maps-coverage.json', 'application/json', b'{"status":"passed","levels":9}', True),
            ('assets/sprites/animations/pistol-fire.json', 'application/json', b'{"nativeFrames":8}', False),
        ]
        source, loader = native_document('duke', records)
        blocks = re.findall(rb'<script type="application/octet-stream" id="duke-embedded-000[12]">.*?</script>', source)
        self.assertEqual(len(blocks), 2)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            count, total, reader = split_embedded(source, root, 'duke-cartridge')
            hosted = (root / 'guide.txt').read_bytes()
            self.assertEqual((count, total, reader), (1, len(records[0][2]), len(hosted)))
            self.assertEqual((root / records[0][0]).read_bytes(), records[0][2])
            for name, _, _, _ in records[1:]:
                self.assertFalse((root / name).exists())
            for block in blocks:
                self.assertIn(block, hosted)
            self.assertIn(loader, hosted)
            self.assertIn(b'<script id="original-app">window.originalApplication = true;</script>', hosted)
            self.assertIn(b'old=globalThis.__DUKE_ASSETS__', hosted)
        for mime in ('text/html', 'application/javascript', 'text/plain'):
            changed, _ = native_document('duke', [(records[1][0], mime, records[1][2], True)])
            with self.subTest(mime=mime), tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(ValueError, 'Unknown embedded asset type'):
                    split_embedded(changed, Path(directory), 'duke-cartridge')
                self.assertFalse(list(Path(directory).rglob('*')))

    def test_cartridge_rejects_changed_lengths_truncated_streams_and_mime(self):
        source, _ = native_document('ewj', [('assets/a.png', 'image/png', b'P' * 80, True)])
        bad_sources = [
            source.replace(b'n:80', b'n:79'),
            source.replace(b'n:80', b'n:81'),
            source.replace(b'm:"image/png"', b'm:"text/html"'),
            source.replace(b'assets/a.png', b'assets/../a.png'),
            source.replace(b'assets/a.png', b'assets/a.js'),
            source.replace(b'ewj-embedded-0000">', b'ewj-embedded-0001">'),
        ]
        encoded = base64.b64encode(packed(b'P' * 80))
        bad_sources.append(source.replace(encoded, base64.b64encode(packed(b'P' * 80)[:-1])))
        for candidate in bad_sources:
            with self.subTest(candidate=candidate[:80]), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises((ValueError, zlib.error)):
                    split_embedded(candidate, Path(directory), 'ewj-cartridge')

    def test_cartridge_retains_strict_manifest_identity(self):
        for prefix in ('smw', 'comix', 'pitfall', 'pond', 'blues', 'dkc2', 'alttp', 'duke'):
            source, _ = native_document(prefix, [('assets/a.png', 'image/png', b'pixels', False)])
            global_name = ('__' + prefix.upper() + '_ASSETS__').encode()
            loader_tag = ('<script id="' + prefix + '-offline-loader">').encode()
            for candidate in [source.replace(global_name, b'__OTHER_ASSETS__'),
                              source.replace(loader_tag, b'<script id="unexpected-loader">')]:
                with self.subTest(prefix=prefix), tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
                    split_embedded(candidate, Path(directory), prefix + '-cartridge')

    def test_cartridge_accepts_minified_integer_lengths_without_relaxing_limits(self):
        data = b'native pixels' * 1846 + b'xx'
        self.assertEqual(len(data), 24000)
        source, _ = native_document('ewj', [('assets/rom/room-20-scene.png', 'image/png', data, True)])
        minified = source.replace(b'n:24000,', b'n:24e3,')
        self.assertNotEqual(source, minified)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            count, total, _ = split_embedded(minified, root, 'ewj-cartridge')
            self.assertEqual((count, total), (1, 24000))
            self.assertEqual((root / 'assets/rom/room-20-scene.png').read_bytes(), data)
        with tempfile.TemporaryDirectory() as directory, patch('owner_archives.MAX_ASSET', 23999):
            with self.assertRaises(ValueError):
                split_embedded(minified, Path(directory), 'ewj-cartridge')
            self.assertFalse(list(Path(directory).rglob('*')))
        for length in (b'24e2', b'24e4', b'1e999999999', b'2.4e4', b'-24e3', b'NaN', b'Infinity', b'0x5dc0'):
            with self.subTest(length=length), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises((ValueError, zlib.error)):
                    split_embedded(source.replace(b'n:24000,', b'n:' + length + b','), Path(directory), 'ewj-cartridge')

    def test_pugsley_preserves_aliases_deduplicates_and_changes_only_json(self):
        image = b'native PNG pixels'
        music = b'original MPEG recording'
        uri = 'data:image/png;base64,' + base64.b64encode(image).decode()
        assets = {'image': uri, 'duplicate': uri, 'jim': '@image',
                  'music': 'data:audio/mpeg;base64,' + base64.b64encode(music).decode()}
        source = pugsley_document(assets)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            count, total, reader = split_embedded(source, root, 'pugsley-rom')
            self.assertEqual((count, total), (2, len(image) + len(music)))
            hosted = (root / 'guide.txt').read_bytes()
            self.assertEqual(reader, len(hosted))
            table_re = rb'(<script type="application/json" id="guide-assets">)(.*?)(</script>)'
            table = json.loads(re.search(table_re, hosted, re.S)[2])
            self.assertEqual(table['jim'], '@image')
            self.assertEqual(table['image'], table['duplicate'])
            self.assertEqual((root / table['image']).read_bytes(), image)
            self.assertEqual((root / table['music']).read_bytes(), music)
            self.assertIn(hashlib.sha256(image).hexdigest(), table['image'])
            self.assertEqual(re.sub(table_re, rb'\1TABLE\3', hosted, flags=re.S),
                             re.sub(table_re, rb'\1TABLE\3', source, flags=re.S))

    def test_pugsley_rejects_active_types_external_urls_and_broken_aliases(self):
        for value in ['data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=',
                      'data:text/html;base64,PGgxPmhpPC9oMT4=',
                      'data:application/javascript;base64,YWxlcnQoMSk=',
                      'https://example.com/pixel.png', 'assets/unverified.png',
                      '@missing', '@a', 'data:image/png;base64,!!!!']:
            with self.subTest(value=value), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises(ValueError):
                    split_embedded(pugsley_document({'a': value}), Path(directory), 'pugsley-rom')
                self.assertFalse(list(Path(directory).rglob('*')))

    def test_pugsley_rejects_duplicate_json_keys_and_limits(self):
        source = pugsley_document({'a': 'data:image/png;base64,eA=='})
        duplicate = source.replace(b'{"a":', b'{"a":"@missing","a":')
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            split_embedded(duplicate, Path(directory), 'pugsley-rom')
        with tempfile.TemporaryDirectory() as directory, patch('owner_archives.MAX_ASSET', 1):
            oversized = pugsley_document({'a': 'data:image/png;base64,eHg='})
            with self.assertRaises(ValueError):
                split_embedded(oversized, Path(directory), 'pugsley-rom')


if __name__ == '__main__':
    unittest.main()
