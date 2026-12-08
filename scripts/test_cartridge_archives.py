"""Check the reviewed cartridge editions' passive-media adapters."""
import base64
import hashlib
import json
import re
import shutil
import subprocess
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
        for prefix in ('ewj', 'smw', 'comix', 'pitfall', 'pond', 'blues', 'dkc2', 'alttp', 'duke', 'draculax', 'addams', 'smb3'):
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
                if prefix != 'draculax':
                    self.assertNotIn(b'__DRACULAX_OFFLINE__', hosted)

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

    def test_draculax_retains_json_and_original_code_with_hosted_display_flag(self):
        records = [
            ('assets/maps/stage-1-room-1.png', 'image/png', b'native SNES terrain', True),
            (['assets/sprites/animations/richter-idle.webp', 'assets/art/richter-copy.webp'],
             'image/webp', b'RIFF original animation', False),
            ('assets/audio/divine-bloodlines.ogg', 'audio/ogg', b'OggS original recording', False),
            ('assets/audio/divine-bloodlines.mp3', 'audio/mpeg', b'original MPEG fallback', False),
            ('assets/evidence/native-water.json', 'application/json', b'{"status":"passed"}', True),
            ('assets/sprites/animations/richter-idle.json', 'application/json', b'{"frames":3}', False),
        ]
        source, original_loader = native_document('draculax', records)
        loader = original_loader.replace(b'globalThis.__DRACULAX_ASSETS__',
            b'globalThis.__DRACULAX_OFFLINE__=true;globalThis.__DRACULAX_ASSETS__')
        source = source.replace(original_loader, loader)
        blocks = re.findall(rb'<script type="application/octet-stream" id="draculax-embedded-000[45]">.*?</script>', source)
        self.assertEqual(len(blocks), 2)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            count, total, reader = split_embedded(source, root, 'draculax-cartridge')
            hosted = (root / 'guide.txt').read_bytes()
            expected_total = len(records[0][2]) + 2 * len(records[1][2]) + sum(len(r[2]) for r in records[2:4])
            self.assertEqual((count, total, reader), (5, expected_total, len(hosted)))
            for names, _, data, _ in records[:4]:
                for name in names if isinstance(names, list) else [names]:
                    self.assertEqual((root / name).read_bytes(), data)
            for name, _, _, _ in records[4:]:
                self.assertFalse((root / name).exists())
            for block in blocks:
                self.assertIn(block, hosted)
            self.assertIn(loader, hosted)
            application = b'<script id="original-app">window.originalApplication = true;</script>'
            self.assertIn(application, hosted)
            self.assertIn(b'old=globalThis.__DRACULAX_ASSETS__', hosted)
            flag = b'globalThis.__DRACULAX_OFFLINE__=false;'
            self.assertEqual(hosted.count(flag), 1)
            self.assertGreater(hosted.index(flag), hosted.index(loader) + len(loader))
            self.assertLess(hosted.index(flag), hosted.index(application))
            self.assertNotIn(flag, source)

    def test_addams_preserves_native_media_json_named_downloads_and_original_application(self):
        records = [
            ('assets/maps/room-00-00.png', 'image/png', b'native PAL terrain', True),
            (['assets/sprites/gomez.png', 'assets/art/gomez-copy.png'], 'image/png', b'native Gomez', False),
            ('assets/audio/music-12.ogg', 'audio/ogg', b'OggS original title music', False),
            ('assets/audio/music-12.mp3', 'audio/mpeg', b'original MPEG fallback', False),
            ('assets/evidence/rom-password-audit.json', 'application/json', b'{"code":"11K#S","raw":"0A","note":"<script>inert text</script>"}', True),
            ('assets/sprites/animations/gomez-walk.json', 'application/json', b'{"frames":8}', False),
        ]
        source, original_loader = native_document('addams', records)
        loader = original_loader.replace(b'globalThis.__ADDAMS_ASSETS__', b'globalThis.__ADDAMS_OFFLINE__=true;globalThis.__ADDAMS_ASSETS__')
        source = source.replace(original_loader, loader)
        named_link = b'<a href="blob:original-evidence" download="rom-password-audit.json">Download evidence</a>'
        source = source.replace(b'</body>', named_link + b'</body>')
        blocks = re.findall(rb'<script type="application/octet-stream" id="addams-embedded-000[45]">.*?</script>', source)
        self.assertEqual(len(blocks), 2)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            count, total, reader = split_embedded(source, root, 'addams-cartridge')
            hosted = (root / 'guide.txt').read_bytes()
            expected_total = len(records[0][2]) + 2 * len(records[1][2]) + sum(len(r[2]) for r in records[2:4])
            self.assertEqual((count, total, reader), (5, expected_total, len(hosted)))
            for names, _, data, _ in records[:4]:
                for name in names if isinstance(names, list) else [names]:
                    self.assertEqual((root / name).read_bytes(), data)
            for name, _, _, _ in records[4:]:
                self.assertFalse((root / name).exists())
            for block in blocks:
                self.assertIn(block, hosted)
            self.assertIn(loader, hosted)
            self.assertIn(named_link, hosted)
            application = b'<script id="original-app">window.originalApplication = true;</script>'
            self.assertIn(application, hosted)
            flag = b'globalThis.__ADDAMS_OFFLINE__=false;'
            self.assertEqual(hosted.count(flag), 1)
            self.assertGreater(hosted.index(flag), hosted.index(loader) + len(loader))
            self.assertLess(hosted.index(flag), hosted.index(application))
            self.assertNotIn(b'MutationObserver', hosted)
            self.assertNotIn(b'__DRACULAX_', hosted)
            self.assertNotIn(flag, source)

    def test_addams_rejects_unreviewed_json_mime_and_active_extensions(self):
        for name, mime in [
            ('assets/evidence/passwords.json', 'text/html'),
            ('assets/evidence/passwords.json', 'application/javascript'),
            ('assets/evidence/passwords.json', 'application/octet-stream'),
            ('assets/evidence/passwords.js', 'application/json'),
            ('assets/evidence/passwords.html', 'application/json'),
        ]:
            source, _ = native_document('addams', [(name, mime, b'{"accepted":true}', True)])
            with self.subTest(name=name, mime=mime), tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(ValueError, 'Unknown embedded asset type'):
                    split_embedded(source, Path(directory), 'addams-cartridge')
                self.assertFalse(list(Path(directory).rglob('*')))

    def test_draculax_rejects_json_with_unreviewed_mime_or_active_extension(self):
        for name, mime in [
            ('assets/evidence/native-water.json', 'text/html'),
            ('assets/evidence/native-water.json', 'application/javascript'),
            ('assets/evidence/native-water.json', 'text/plain'),
            ('assets/evidence/native-water.json', 'application/octet-stream'),
            ('assets/evidence/native-water.js', 'application/json'),
            ('assets/evidence/native-water.html', 'application/json'),
        ]:
            source, _ = native_document('draculax', [(name, mime, b'{"status":"passed"}', True)])
            with self.subTest(name=name, mime=mime), tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(ValueError, 'Unknown embedded asset type'):
                    split_embedded(source, Path(directory), 'draculax-cartridge')
                self.assertFalse(list(Path(directory).rglob('*')))

    @unittest.skipUnless(shutil.which('node'), 'Node is required for the hosted evidence-link behavior test')
    def test_draculax_evidence_downloads_remain_passive_and_do_not_change_external_links(self):
        # HTML-looking text must remain inert JSON bytes, including after the
        # hosted adapter gives the original Blob a download filename.
        evidence = b'{"status":"passed","text":"<script>unexpected()</script>"}'
        records = [
            ('assets/evidence/native-water.json', 'application/json', evidence, True),
            ('assets/sprites/richter.json', 'application/json', b'{"frames":3}', False),
            ('assets/evidence/proof.png', 'image/png', b'original evidence pixels', False),
        ]
        source, loader = native_document('draculax', records)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            split_embedded(source, root, 'draculax-cartridge')
            hosted = (root / 'guide.txt').read_bytes()
            hook = re.search(rb'<script>(.*?)</script>', hosted, re.S)[1].decode()
            self.assertIn(loader, hosted)
            self.assertIn(b'<script id="original-app">window.originalApplication = true;</script>', hosted)
            for block in re.findall(rb'<script type="application/octet-stream" id="draculax-embedded-000[01]">.*?</script>', source):
                self.assertIn(block, hosted)
            self.assertFalse(list(root.rglob('*.json')))
            self.assertNotIn(b'allow-popups', hosted)
            result = subprocess.run(['node', '-e', r'''
const vm=require('node:vm'),assert=require('node:assert/strict'),fs=require('node:fs');
const {hook,evidence}=JSON.parse(fs.readFileSync(0,'utf8'));
const expected=Buffer.from(evidence,'base64'),blob=new Blob([expected],{type:'application/json'});
const assets=new Map([
 ['assets/evidence/native-water.json','blob:original-evidence'],
 ['assets/sprites/richter.json','blob:original-animation'],
]);
let observer,observed;
const document={documentElement:{},querySelectorAll(){return[]}};
const context=vm.createContext({document,
 __DRACULAX_ASSETS__:new Proxy({}, {get:(_,path)=>assets.get(path.replace(/^\.\//,'').split(/[?#]/)[0])}),
 MutationObserver:class{constructor(fn){observer=fn}observe(node,options){observed={node,options}}}
});
vm.runInContext(hook,context,{timeout:1000});
function link(href){return {nodeType:1,attrs:{href,target:'_blank',rel:'noopener'},textContent:'Open included evidence',
 matches:s=>s==='a[href]',querySelectorAll:()=>[],
 getAttribute(n){return this.attrs[n]??null},setAttribute(n,v){this.attrs[n]=v},removeAttribute(n){delete this.attrs[n]}}}
context.key='./assets/evidence/native-water.json?source=water';
const url=vm.runInContext('__DRACULAX_ASSETS__[key]',context);
assert.equal(url,'blob:original-evidence');
const included=link(url),external=link('https://example.com/native-evidence.json'),unknown=link('blob:unknown');
context.key='assets/sprites/richter.json';
const animation=link(vm.runInContext('__DRACULAX_ASSETS__[key]',context));
const picture=link('assets/evidence/proof.png');
observer([{addedNodes:[{nodeType:1,matches:()=>false,querySelectorAll:()=>[included,external,unknown,animation,picture]}]}]);
assert.equal(included.attrs.download,'native-water.json');
assert.equal(included.textContent,'Download evidence JSON - native-water.json');
assert.equal(included.attrs.target,undefined);
assert.equal(included.attrs.rel,'noopener');
assert.equal(included.attrs.href,'blob:original-evidence');
for(const item of [external,unknown,animation,picture]){
 assert.equal(item.attrs.download,undefined);assert.equal(item.attrs.target,'_blank');
 assert.equal(item.textContent,'Open included evidence');
}
// Modal links inserted later receive the same safe handling; repeated observer
// delivery is harmless and does not navigate, fetch, evaluate or rewrite JSON.
const modal=link(url);observer([{addedNodes:[modal,{nodeType:3}]}]);
observer([{addedNodes:[modal]}]);assert.deepEqual(modal.attrs,included.attrs);
assert.equal(observed.node,document.documentElement);assert.equal(observed.options.subtree,true);
assert.equal(blob.type,'application/json');
blob.arrayBuffer().then(bytes=>{assert.deepEqual(Buffer.from(bytes),expected);console.log('passive JSON downloads passed')});
'''], input=json.dumps({'hook': hook, 'evidence': base64.b64encode(evidence).decode()}),
                capture_output=True, text=True, check=True)
            self.assertIn('passive JSON downloads passed', result.stdout)

    def test_cartridge_retains_strict_manifest_identity(self):
        for prefix in ('smw', 'comix', 'pitfall', 'pond', 'blues', 'dkc2', 'alttp', 'duke', 'draculax', 'addams'):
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
