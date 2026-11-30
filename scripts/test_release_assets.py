"""Release archives must be resumable without replacing previously stored bytes."""
import hashlib
import unittest

import release_assets as r

DATA=b'An exact, already reviewed archive'
TAG='community-8-'+'a'*64
URL=r.archive_url(TAG,'guide.zip')


class FakeAPI:
    def __init__(self, *, draft=True, assets=None, exists=True, hidden_draft=False):
        self.release={'id':42,'tag_name':TAG,'draft':draft}
        self.assets=assets or []
        self.exists=exists
        self.hidden_draft=hidden_draft
        self.calls=[]
        self.uploads=0

    def request(self,method,path,data=None,missing_ok=False):
        self.calls.append((method,path,data))
        if path.startswith('/releases/tags/'):
            return dict(self.release) if self.exists and not self.hidden_draft else None
        if path.startswith('/releases?'):
            return [dict(self.release)] if self.exists else []
        if method=='POST' and path=='/releases':
            self.exists=True
            self.release.update(data)
            return dict(self.release)
        if path=='/releases/42/assets?per_page=100':
            return list(self.assets)
        if method=='DELETE' and path=='/releases/assets/8':
            self.assets=[]
            return None
        if path=='/releases/42':
            if method=='PATCH':
                self.release.update(data)
                for asset in self.assets:asset['browser_download_url']=URL
            return dict(self.release)
        raise AssertionError((method,path))

    def upload_release_asset(self,release_id,name,data):
        self.uploads+=1
        asset={'id':8,'name':name,'state':'uploaded','size':len(data),
               'digest':'sha256:'+hashlib.sha256(data).hexdigest(),'browser_download_url':URL}
        self.assets.append(asset)
        return asset


class ReleaseTests(unittest.TestCase):
    def stage(self,api):
        return r.stage_archive(api,tag=TAG,name='guide.zip',data=DATA,title='Approved guide')

    def test_stage_new_release_is_draft_and_digest_verified(self):
        api=FakeAPI(exists=False)
        result=self.stage(api)
        self.assertTrue(result['draft'])
        self.assertEqual(result['archive'],{'url':URL,'sha256':hashlib.sha256(DATA).hexdigest(),'sizeBytes':len(DATA)})
        self.assertFalse(any(method=='PATCH' for method,_,_ in api.calls))
        r.publish_release(api,result['release_id'])
        self.assertFalse(api.release['draft'])

    def test_same_archive_is_reused_without_uploading_or_republishing(self):
        api=FakeAPI(draft=False)
        self.stage(api)
        self.stage(api)
        r.publish_release(api,42)
        self.assertEqual(api.uploads,1)
        self.assertFalse(any(method in {'PATCH','DELETE'} for method,_,_ in api.calls))

    def test_checksum_size_or_destination_mismatch_never_overwrites(self):
        for field,value in [('digest','sha256:'+'0'*64),('size',0),('browser_download_url','https://evil.test/guide.zip'),('state','starter')]:
            api=FakeAPI(draft=False)
            self.stage(api)
            api.assets[0][field]=value
            with self.subTest(field=field),self.assertRaises(r.ReleaseError):
                self.stage(api)
            self.assertEqual(api.uploads,1)
            self.assertFalse(any(method=='DELETE' for method,_,_ in api.calls))

    def test_interrupted_draft_is_found_and_resumed(self):
        api=FakeAPI(hidden_draft=True,assets=[{'id':8,'name':'guide.zip','state':'starter','size':0}])
        self.stage(api)
        self.assertEqual(api.uploads,1)
        self.assertEqual(sum(method=='DELETE' for method,_,_ in api.calls),1)
        self.assertFalse(any(method=='POST' and path=='/releases' for method,path,_ in api.calls))

    def test_draft_temporary_url_is_allowed_only_until_publication(self):
        api=FakeAPI()
        self.stage(api)
        api.assets[0]['browser_download_url']=URL.replace(TAG,'untagged-123abc')
        staged=self.stage(api)
        self.assertEqual(staged['archive']['url'],URL)
        r.publish_release(api,42)
        self.assertEqual(api.assets[0]['browser_download_url'],URL)
        api.assets[0]['browser_download_url']=URL.replace(TAG,'untagged-123abc')
        with self.assertRaises(r.ReleaseError):self.stage(api)

    def test_owned_download_urls_exclude_other_repositories_and_mutable_links(self):
        self.assertTrue(r.owned_archive_url(URL))
        for invalid in [URL.replace('copperfieldmedia','someone-else'),URL.replace('https:','http:'),
                        URL+'?x=y',URL+'#x',URL.replace('github.com','github.com.evil.test'),
                        URL.replace('/download/'+TAG,'/latest/download'),
                        URL.replace('/guide.zip','/%2e%2e.zip'),'https://[']:
            with self.subTest(url=invalid):self.assertFalse(r.owned_archive_url(invalid))


if __name__=='__main__':unittest.main()
