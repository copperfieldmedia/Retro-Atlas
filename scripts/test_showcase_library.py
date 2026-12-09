"""Regression checks for showcase-only builds and reviewed contributor cards."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import build_site as build
import submissions as sub
from test_submissions import body, zipped


class ShowcaseLibraryTests(unittest.TestCase):
    def test_keep_reader_and_archive_links_but_remove_other_readers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            files = ['guides/selected/guide.txt', 'guides/selected/map.webp',
                     'guides/offline/guide.txt', 'guides/offline/sound.mp3',
                     'guides/offline/cover.webp', 'guides/community/3/guide.txt',
                     'guides/community/3/cover.png', 'assets/cover.png', 'downloads/test.zip']
            for name in files:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('fixture')
            catalogue = {
                'onlineGuideIds': ['selected'], 'featuredGuideId': 'selected',
                'guides': [
                    {'id': 'selected', 'community': False, 'entry': files[0], 'cover': files[7], 'download': files[8]},
                    {'id': 'offline', 'community': False, 'entry': files[2], 'cover': files[4], 'download': files[8],
                     'downloadBaseline': 874, 'previousDownloads': ['historical.zip']},
                    {'id': 'community-3', 'community': True, 'entry': files[5], 'cover': files[6],
                     'download': 'https://github.com/example/companion/releases/download/v1/guide.zip',
                     'archive': {'url': 'https://github.com/example/companion/releases/download/v1/guide.zip',
                                 'sha256': 'a'*64},
                     'downloadSource': 'contributor'},
                ],
            }
            build.apply_library_modes(root, catalogue)
            for index in (0, 1, 4, 6, 7, 8):
                self.assertTrue((root / files[index]).is_file())
            for index in (2, 3, 5):
                self.assertFalse((root / files[index]).exists())
            self.assertEqual([g['availability'] for g in catalogue['guides']], ['showcase', 'download', 'download'])
            self.assertNotIn('entry', catalogue['guides'][1])
            self.assertEqual(catalogue['guides'][1]['downloadBaseline'], 874)
            self.assertEqual(catalogue['guides'][1]['previousDownloads'], ['historical.zip'])
            published = root/'data/guides.json'
            published.parent.mkdir()
            published.write_text(json.dumps(catalogue))
            self.assertEqual(build.validate_site(root)['guides'], 3)

    def test_actual_catalogue_no_longer_counts_download_only_reader_budgets(self):
        catalogue = json.loads((build.ROOT/'site/data/guides.json').read_text())
        package = sub.inspect_zip(zipped())
        size = sub.check_publication_capacity(catalogue, package)
        selected = [g for g in catalogue['guides'] if g['id'] in catalogue['onlineGuideIds']]
        self.assertEqual(size, sub.BASE_COLLECTION_BYTES + sum(g['hostedBytes'] for g in selected) + 4096)
        selected[0]['hostedBytes'] = sub.MAX_APPROVAL_SITE_BYTES
        with self.assertRaisesRegex(sub.SubmissionError, 'hosting capacity'):
            sub.check_publication_capacity(catalogue, package)

    def test_approved_contributor_release_publishes_card_without_mirroring(self):
        url = 'https://github.com/example/companion/releases/download/v1/guide.zip'
        issue = body()
        submission = sub.Submission(sub.parse_submission(issue).metadata, url)
        package = sub.inspect_zip(zipped())
        api = Mock()
        api.request.side_effect = [
            {'object': {'sha': 'parent'}}, {'tree': {'sha': 'tree'}},
            {'sha': 'blob'}, {'sha': 'new-tree'}, {'sha': 'new-commit'}, {},
        ]
        catalogue = {'onlineGuideIds': ['owner'], 'guides': [{'id': 'owner', 'hostedBytes': 100}]}
        with patch.object(sub, 'load_catalogue', return_value=catalogue), \
                patch.object(sub, 'require_current_submission'), \
                patch.object(sub, 'stage_archive') as stage, patch.object(sub, 'publish_release') as release:
            self.assertEqual(sub.publish(api, 8, submission, package, sub.fingerprint(submission, package.archive)),
                             'new-commit')
        stage.assert_not_called()
        release.assert_not_called()
        card = catalogue['guides'][-1]
        self.assertEqual(card['download'], url)
        self.assertEqual(card['downloadSource'], 'contributor')
        self.assertEqual(card['archive']['sha256'], hashlib.sha256(package.archive).hexdigest())
        self.assertEqual(card['hostedBytes'], 0)
        self.assertNotIn('entry', card)
        self.assertEqual(api.request.call_args.args, ('PATCH', '/git/refs/heads/main', {'sha':'new-commit', 'force':False}))
