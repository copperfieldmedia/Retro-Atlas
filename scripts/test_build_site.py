"""Validate checksum-pinned community materialisation without executing HTML."""
import base64
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch

import build_site as b
import release_assets as r
from pack_offline import pack_guide
from prepare_content import INITIAL_COLLECTION, ORIGINALS

HTML=b'<!doctype html><html><head><title>Example</title></head><body>A complete guide</body></html>'


class CommunityBuildTests(unittest.TestCase):
    def setUp(self):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('guide.html',HTML)
        self.archive=stream.getvalue()
        url=r.archive_url('community-8-'+'a'*64,'guide.zip')
        self.guide={'id':'community-8','community':True,'entry':'guides/community/8/guide.txt',
            'cover':'assets/community-cover.svg','coverBytes':0,'download':url,'hostedBytes':len(HTML),
            'htmlSha256':hashlib.sha256(HTML).hexdigest(),
            'archive':{'url':url,'sizeBytes':len(self.archive),'sha256':hashlib.sha256(self.archive).hexdigest()}}

    def test_verified_archive_emits_only_inert_html(self):
        with tempfile.TemporaryDirectory() as directory,patch('submissions.download_attachment',return_value=self.archive):
            root=Path(directory)
            b.materialise_community(root,{'guides':[self.guide]})
            self.assertEqual((root/self.guide['entry']).read_bytes(),HTML)
            self.assertFalse(list(root.rglob('*.html')))
            self.assertFalse(list(root.rglob('*.zip')))

    def test_changed_archive_or_html_does_not_reach_the_site(self):
        for target in ['archive','html']:
            with self.subTest(target=target),tempfile.TemporaryDirectory() as directory:
                if target=='archive':self.guide['archive']['sha256']='0'*64
                else:
                    self.guide['archive']['sha256']=hashlib.sha256(self.archive).hexdigest()
                    self.guide['htmlSha256']='0'*64
                with patch('submissions.download_attachment',return_value=self.archive),self.assertRaisesRegex(ValueError,'checksum'):
                    b.materialise_community(Path(directory),{'guides':[self.guide]})
                self.assertFalse((Path(directory)/self.guide['entry']).exists())

    def test_contributor_host_or_bad_entry_is_rejected_before_download(self):
        for field,value in [('download',self.guide['download'].replace('copperfieldmedia','other')),
                            ('entry','../guide.txt')]:
            before=self.guide[field]
            self.guide[field]=value
            with self.subTest(field=field),tempfile.TemporaryDirectory() as directory,patch('submissions.download_attachment') as download:
                with self.assertRaises(ValueError):b.materialise_community(Path(directory),{'guides':[self.guide]})
                download.assert_not_called()
            self.guide[field]=before


class OfflinePackagingTests(unittest.TestCase):
    def test_identical_content_has_stable_archive_bytes_across_build_times(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            site=root/'site'
            assets=site/'guides/example'
            assets.mkdir(parents=True)
            (assets/'art.bin').write_bytes(b'example asset')
            templates=root/'templates'
            templates.mkdir()
            (templates/'example.html.tpl').write_text('<!doctype html><html><body>@@RETRO_ASSET__art@@</body></html>')
            (templates/'example.json').write_text(json.dumps({'filename':'example.html','assets':{
                'art':{'path':'art.bin','size':13,'compressed':False}}}))
            with patch('zipfile.time.localtime',return_value=(2025,1,2,3,4,5,0,0,0)):
                pack_guide(site,templates,root/'first','example')
            with patch('zipfile.time.localtime',return_value=(2026,11,30,20,30,40,0,0,0)):
                pack_guide(site,templates,root/'second','example')
            self.assertEqual((root/'first/example.zip').read_bytes(),(root/'second/example.zip').read_bytes())

    def test_preserved_stream_reconstructs_exact_source_and_rejects_mismatches(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            site=root/'site'
            assets=site/'guides/example/assets'
            (assets/'offline').mkdir(parents=True)
            raw=b'Artwork bytes with repeated detail. '*200
            compressor=zlib.compressobj(0,zlib.DEFLATED,-15)
            encoded=compressor.compress(raw)+compressor.flush()
            (assets/'art.bin').write_bytes(raw)
            (assets/'offline/art.deflate').write_bytes(encoded)
            templates=root/'templates'
            templates.mkdir()
            template='<!doctype html><html><body>@@RETRO_ASSET__art@@</body></html>'
            expected=template.replace('@@RETRO_ASSET__art@@',base64.b64encode(encoded).decode()).encode()
            metadata={'filename':'example.html','preserveSourceBytes':True,
                'sourceSha256':hashlib.sha256(expected).hexdigest(),'assets':{'art':{
                    'path':'assets/art.bin','size':len(raw),'compressed':True,
                    'encodedPath':'assets/offline/art.deflate','encodedSize':len(encoded),
                    'encodedSha256':hashlib.sha256(encoded).hexdigest()}}}
            (templates/'example.html.tpl').write_text(template)
            (templates/'example.json').write_text(json.dumps(metadata))
            report=pack_guide(site,templates,root/'output','example')
            with zipfile.ZipFile(root/'output/example.zip') as archive:
                self.assertEqual(archive.read('example.html'),expected)
            self.assertEqual(report['htmlSha256'],metadata['sourceSha256'])
            # A corrupted preserved stream, changed runtime asset of the same
            # length, or changed source identity must all stop publication.
            (assets/'offline/art.deflate').write_bytes(encoded[:-1]+bytes([encoded[-1]^1]))
            with self.assertRaisesRegex(ValueError,'Preserved asset checksum changed'):
                pack_guide(site,templates,root/'output','example')
            (assets/'offline/art.deflate').write_bytes(encoded)
            (assets/'art.bin').write_bytes(raw[:-1]+b'X')
            with self.assertRaisesRegex(ValueError,'Preserved asset content changed'):
                pack_guide(site,templates,root/'output','example')
            (assets/'art.bin').write_bytes(raw)
            metadata['sourceSha256']='0'*64
            (templates/'example.json').write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError,'differs from the supplied source'):
                pack_guide(site,templates,root/'output','example')

    def test_reconstruction_cleanup_preserves_playable_and_unlisted_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            destination=root/'site'
            guide=destination/'guides/example'
            (guide/'assets/offline').mkdir(parents=True)
            (guide/'guide.txt').write_bytes(HTML)
            (guide/'assets/art.bin').write_bytes(b'artwork')
            (guide/'assets/offline/art.deflate').write_bytes(b'reconstruction stream')
            (guide/'assets/offline/playable.bin').write_bytes(b'playable media')
            (guide/'assets/offline/unlisted.bin').write_bytes(b'leave this alone')
            templates=root/'offline-templates'
            templates.mkdir()
            metadata={'assets':{
                'art':{'path':'assets/art.bin','encodedPath':'assets/offline/art.deflate'},
                'playable':{'path':'assets/offline/playable.bin'}}}
            (templates/'example.json').write_text(json.dumps(metadata))
            with patch.object(b,'ROOT',root),patch.object(b,'ORIGINALS',('example',)):
                b.remove_reconstruction_assets(destination)
                self.assertFalse((guide/'assets/offline/art.deflate').exists())
                self.assertEqual((guide/'guide.txt').read_bytes(),HTML)
                self.assertEqual((guide/'assets/art.bin').read_bytes(),b'artwork')
                self.assertEqual((guide/'assets/offline/playable.bin').read_bytes(),b'playable media')
                self.assertEqual((guide/'assets/offline/unlisted.bin').read_bytes(),b'leave this alone')
                metadata['assets']['art']['encodedPath']='assets/offline/playable.bin'
                (templates/'example.json').write_text(json.dumps(metadata))
                with self.assertRaisesRegex(ValueError,'Invalid reconstruction-only asset path'):
                    b.remove_reconstruction_assets(destination)
                self.assertEqual((guide/'assets/offline/playable.bin').read_bytes(),b'playable media')


class OriginalReleaseTests(unittest.TestCase):
    def test_initial_six_retain_the_existing_release_when_pitfall_is_added(self):
        # These are the verified archive sizes/digests already published. This
        # guards their literal URLs, not just two copies of the tag algorithm.
        existing={
            'ocarina-of-time':(150757848,'43ac3a69da2d02ef23f7a27a0f42fc1fc07d2cfc7d86fbc589b21955873a8dcb'),
            'majoras-mask':(55770483,'88f263d69ad68d0ceab88b801853d39030573865158fe0b5a03ca7d9e9a2acf4'),
            'super-mario-world':(59875403,'bdb1aa1910895b65657decd436d04ec62881075467bf5e6a652a77b971824c46'),
            'pugsleys-scavenger-hunt':(15029271,'1b0a3d3c52285e2454fb7670d0de2b54d18cba767fc9d0feef912b2e13f4a75c'),
            'comix-zone':(17799419,'63968d95671c533f960c6fabc086afa9f787560aa95a998a634f6024b7d89abb'),
            'earthworm-jim':(25083679,'6e7761366f28b2dc6f3436fd81454e201c5114b834f56c4d63fbb9bc7c76ac6c'),
        }
        records={slug:{'sizeBytes':size,'sha256':digest} for slug,(size,digest) in existing.items()}
        expected='original-companions-a6f5c35a861a4486cfce12f3'
        self.assertEqual(set(b.original_release_tags(records).values()),{expected})
        records['pitfall-the-mayan-adventure']={'sizeBytes':22_400_000,'sha256':'a'*64}
        tags=b.original_release_tags(records)
        self.assertTrue(all(tags[slug]==expected for slug in INITIAL_COLLECTION))
        self.assertEqual(tags['pitfall-the-mayan-adventure'],
                         'original-pitfall-the-mayan-adventure-'+'a'*24)
        records['pitfall-the-mayan-adventure']['sha256']='b'*64
        revised=b.original_release_tags(records)
        self.assertTrue(all(revised[slug]==tags[slug] for slug in INITIAL_COLLECTION))
        self.assertNotEqual(revised['pitfall-the-mayan-adventure'],tags['pitfall-the-mayan-adventure'])

    def test_all_owner_downloads_are_verified_in_their_separate_releases(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            cache=root/'cache'
            cache.mkdir()
            for slug in ORIGINALS:
                (cache/(slug+'.zip')).write_bytes(('archive '+slug).encode())
            catalogue={'guides':[{'id':slug,'title':slug} for slug in ORIGINALS]}
            def staged(api,**kwargs):
                return {'release_id':1 if kwargs['name'][:-4] in INITIAL_COLLECTION else 2}
            with patch.dict('os.environ',{'GITHUB_REPOSITORY':'copperfieldmedia/Retro-Atlas','GITHUB_TOKEN':'test-token'}), \
                    patch.object(b,'ReleaseAPI'),patch.object(b,'stage_archive',side_effect=staged) as stage, \
                    patch.object(b,'publish_release') as publish:
                records=b.prepare_original_downloads(root,catalogue,root/'output',publish=True,cache=cache)
            tags=b.original_release_tags(records)
            self.assertEqual(stage.call_count,len(ORIGINALS))
            self.assertEqual({call.args[1] for call in publish.call_args_list},{1,2})
            for guide,call in zip(catalogue['guides'],stage.call_args_list):
                slug=guide['id']
                self.assertEqual(call.kwargs['tag'],tags[slug])
                self.assertEqual(call.kwargs['data'].read_bytes(),(cache/(slug+'.zip')).read_bytes())
                self.assertEqual(guide['download'],r.archive_url(tags[slug],slug+'.zip'))
                self.assertEqual(guide['downloadSha256'],records[slug]['sha256'])
            self.assertFalse((root/'downloads').exists())


if __name__=='__main__':unittest.main()
