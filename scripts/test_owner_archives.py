"""Owner editions preserve the exact original ZIP and isolate active markup."""
import base64
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import owner_archives as o
import build_site as b
import submissions as s

def archive(html, extra=None):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('guide.html',html)
        if extra:
            z.writestr(extra,b'notes')
    return stream.getvalue()

def metadata(raw,html):
    return dict(sizeBytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),htmlName='guide.html',
                htmlBytes=len(html),htmlSha256=hashlib.sha256(html).hexdigest())

def pd_html(path='assets/art/test.png'):
    data=b'example image bytes'
    records=[dict(path=path,id='pd-bin-000',mime='image/png',codec='raw',bytes=len(data),
                  packedBytes=len(data),sha256=hashlib.sha256(data).hexdigest())]
    return (b'<!doctype html><html><head></head><body><script type="application/octet-stream" id="pd-bin-000">'
            +base64.b64encode(data)+b'</script><script id="pd-asset-manifest" type="application/json">'
            +json.dumps(records).encode()+b'</script><script id="pd-asset-loader">window.__PD_ASSETS__={get:p=>p};</script>'
            +b'</body></html>')

class OwnerArchivesTests(unittest.TestCase):
    def test_exact_html_and_known_notes(self):
        html=pd_html()
        raw=archive(html,'START_HERE.txt')
        self.assertEqual(o.checked_html(raw,metadata(raw,html)),html)
        with self.assertRaisesRegex(ValueError,'checksum'):
            o.checked_html(raw,{**metadata(raw,html),'sha256':'0'*64})
        with self.assertRaisesRegex(ValueError,'verified edition'):
            o.checked_html(raw,{**metadata(raw,html),'htmlSha256':'0'*64})

    def test_no_unexpected_or_traversing_zip_entries(self):
        html=pd_html()
        for name in ('../evil.html','other.html','program.exe'):
            raw=archive(html,name)
            with self.subTest(name=name),self.assertRaises(ValueError):
                o.checked_html(raw,metadata(raw,html))

    def test_split_inert_reader_and_asset(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            count,total,reader=o.split_embedded(pd_html(),root,'pd-3d')
            self.assertEqual(count,1)
            self.assertEqual(total,len(b'example image bytes'))
            self.assertEqual((root/'assets/art/test.png').read_bytes(),b'example image bytes')
            output=(root/'guide.txt').read_bytes()
            self.assertEqual(reader,len(output))
            self.assertNotIn(base64.b64encode(b'example image bytes'),output)
            self.assertIn(b'paths.has(p)?p:get(p)',output)
            self.assertFalse(list(root.rglob('*.html')))

    def test_oot_preserves_original_atlas_images_and_externalizes_other_media(self):
        # A tiny original-format PNG block plus an alias; the original
        # resolver must own both. Non-atlas media should remain external.
        png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jf2sAAAAASUVORK5CYII=')
        audio=b'example audio'
        texture='assets/maps/rom/textures/example.png'
        alias='assets/maps/rom/textures/alias.png'
        backdrop='assets/maps/rom/backdrops/example.png'
        music='assets/music/test.mp3'
        def block(id,data):
            return (b'<script type="application/octet-stream" id="'+id.encode()+b'">'
                    +base64.b64encode(data)+b'</script>')
        image_block=block('oot-embedded-0001',png)
        backdrop_block=block('oot-embedded-0002',png)
        audio_block=block('oot-embedded-0003',audio)
        entries=','.join(f'"{path}":{{id:"{id}",m:"{mime}",n:{len(data)},z:0}}'
                         for path,id,mime,data in [
                             (texture,'oot-embedded-0001','image/png',png),
                             (alias,'oot-embedded-0001','image/png',png),
                             (backdrop,'oot-embedded-0002','image/png',png),
                             (music,'oot-embedded-0003','audio/mpeg',audio)])
        html=(b'<!doctype html><html><body>'+image_block+backdrop_block+audio_block
              +b'<script id="oot-offline-loader">const k={'+entries.encode()
              +b'};globalThis.__OOT_ASSETS__=new Proxy({},{get:(t,p)=>p});</script></body></html>')
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            count,total,reader=o.split_embedded(html,root,'oot-3d')
            self.assertEqual((count,total),(1,len(audio)))
            output=(root/'guide.txt').read_bytes()
            self.assertEqual(reader,len(output))
            self.assertIn(image_block,output)
            self.assertIn(backdrop_block,output)
            self.assertNotIn(audio_block,output)
            self.assertIn(b'const paths=new Set(["assets/music/test.mp3"])',output)
            self.assertEqual((root/music).read_bytes(),audio)
            self.assertFalse((root/texture).exists())
            self.assertFalse((root/alias).exists())
            self.assertFalse((root/backdrop).exists())

    def test_reject_unsafe_media_path(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError,'Unsafe'):
                o.split_embedded(pd_html('assets/../outside.png'),Path(directory),'pd-3d')

    def test_replacement_rejects_community_and_preserves_originals(self):
        html=pd_html()
        raw=archive(html)
        url='https://github.com/copperfieldmedia/Retro-Atlas/releases/download/v3/guide.zip'
        meta={**metadata(raw,html),'url':url,'format':'pd-3d'}
        guide=dict(id='perfect-dark',entry='guides/perfect-dark/guide.txt',community=False,
                   download=url,downloadSha256=meta['sha256'],sizeBytes=len(raw),ownerArchive=meta,
                   hostedBytes=100000)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            old=root/'guides/perfect-dark';old.mkdir(parents=True)
            (old/'stale.txt').write_text('old')
            with patch('submissions.download_attachment',return_value=raw):
                o.materialise_owner(root,{'guides':[guide]})
            self.assertFalse((old/'stale.txt').exists())
            self.assertTrue((old/'guide.txt').exists())
            with patch('submissions.download_attachment') as download:
                with self.assertRaisesRegex(ValueError,'Invalid owner'):
                    o.materialise_owner(root,{'guides':[{**guide,'community':True}]})
                download.assert_not_called()

    def test_owner_capacity_is_reserved(self):
        class Package:
            html=b'guide'
            cover=None
        guide={'id':'perfect-dark','community':False,'ownerArchive':{},'hostedBytes':45_000_000}
        self.assertEqual(s.check_publication_capacity({'guides':[guide]},Package()),
                         s.BASE_COLLECTION_BYTES+45_000_000+len(Package.html))

if __name__=='__main__':
    unittest.main()
