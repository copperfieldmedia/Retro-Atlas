"""Validate checksum-pinned community materialisation without executing HTML."""
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import build_site as b
import release_assets as r
from pack_offline import pack_guide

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


if __name__=='__main__':unittest.main()
