"""Keep the complete creation standard and its copy/download contract in sync."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import submissions

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'site/downloads/retro-atlas-ai-guide-brief.txt'
BUILDER = ROOT / 'site/assets/create.js'
PAGE = ROOT / 'site/create.html'
VERSION = '20261207-standard'
TITLES = [
    'Establish the edition, scope and approved standard',
    'Research with evidence and maintain a coverage ledger',
    'Write complete routes, secrets and recovery instructions',
    'Build a connected lore and reference library',
    'Recover original game data, art and sound reproducibly',
    'Build an accurate atlas with useful 3D cutaways',
    'Create a distinctive, authentic visual identity',
    'Make the next-move guide and journal dependable',
    'Use authentic audio with independent, reliable controls',
    'Build a comfortable, portable application',
    'Perform real content, visual and interaction QA',
    'Deliver the tested guide and complete authorised publication',
    'Finish the reusable retrOS collection and maintenance record',
]
TOKENS = [
    '[Insert game title]',
    '[Insert exact platform, release or remake]',
    '[Region, revision, difficulty, preferred route or special focus]',
    '[Attach a finished interactive guide HTML/ZIP if available]',
]


class CreatorBriefTests(unittest.TestCase):
    def node_result(self, javascript):
        result = subprocess.run(
            ['node', '-e', javascript, str(BUILDER), str(SOURCE)],
            capture_output=True, text=True, check=True,
        )
        return json.loads(result.stdout)

    def test_complete_download_contains_the_current_standard(self):
        text = SOURCE.read_text(encoding='utf-8')
        matches = list(re.finditer(r'^## (\d+)\. ([^\r\n]+)\r?$', text, re.M))
        self.assertEqual([int(m[1]) for m in matches], list(range(1, 14)))
        self.assertEqual([m[2] for m in matches], TITLES)
        for token in TOKENS:
            self.assertEqual(text.count(token), 1)
        sections = {
            int(m[1]): text[m.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            for i, m in enumerate(matches)
        }
        requirements = {
            2: ('coverage ledger', 'paused/running state', 'press/release sequence',
                'confirmation message alone is insufficient'),
            5: ('normalised hashes', 'every decoded facility or level', 'transparency',
                'common canvas', 'asset manifest', 'Keep ROMs, decompressed ROM images'),
            6: ('3D/isometric cutaway', 'actual browser WebGL rendering path',
                'hardware acceleration or software rendering', 'WebGL view remains untested',
                '2D/text fallback'),
            8: ('import preview', 'versioned save schema', 'Finishing a route'),
            9: ('complete first pass', 'independent music and effect switches',
                'pending playback'),
            11: ('network access disabled', 'ordinary gameplay verification'),
            12: ('verify the live links and download bytes', 'source/toolkit'),
            13: ('After the guide is complete and checked', 'native timing',
                 'all previous game files, IDs, hashes and user additions'),
        }
        for number, phrases in requirements.items():
            for phrase in phrases:
                with self.subTest(section=number, requirement=phrase):
                    self.assertIn(phrase, sections[number])

    @unittest.skipUnless(shutil.which('node'), 'Node is required for JavaScript prompt verification')
    def test_page_source_version_and_extraction_anchor_agree(self):
        settings = self.node_result(r"""
const b=require(process.argv[1]);
console.log(JSON.stringify({source:b.SOURCE,sectionIds:b.SECTION_IDS}));
""")
        self.assertEqual(settings['source'], f'downloads/retro-atlas-ai-guide-brief.txt?v={VERSION}')
        self.assertEqual(settings['sectionIds'], {'5': 'rom-extraction-workflow'})
        page = PAGE.read_text(encoding='utf-8')
        for expected in ('13 complete sections', 'All 13 sections', 'id="rom-assets"',
                         'href="#rom-extraction-workflow"', 'Integrated · Sections 5–7'):
            self.assertIn(expected, page)
        urls = re.findall(r'(?:src|href)="(\./(?:assets/create\.js|downloads/retro-atlas-ai-guide-brief\.txt)\?v=[^"]+)"', page)
        self.assertEqual(len(urls), 3)
        self.assertTrue(all(url.endswith('?v=' + VERSION) for url in urls))
        self.assertIn('Your entries stay in this page.', page)
        self.assertIn('The prompt builder needs JavaScript.', page)
        self.assertIn('This is the full text copied or downloaded by the buttons above.', page)
        for path in (PAGE, BUILDER, ROOT / 'README.md'):
            self.assertNotRegex(path.read_text(encoding='utf-8'),
                                r'(?i)original (?:12|twelve) sections|new thirteenth section|20261201-rom')

    @unittest.skipUnless(shutil.which('node'), 'Node is required for JavaScript prompt verification')
    def test_personalisation_preserves_exact_source_and_appendices(self):
        result = self.node_result(r"""
const fs=require('node:fs'), assert=require('node:assert/strict');
const b=require(process.argv[1]), source=fs.readFileSync(process.argv[2],'utf8');
const fields={game:'  Duke $& $$ $1 3D  ',platform:'Mega Drive / [Insert game title]',
  details:"Paused, six-button pad.\nLiteral $` and $' stay unchanged.",
  reference:'Attach "A & B" at https://example.invalid/reference.zip?name=$&'};
const prompt=b.personaliseBrief(source,fields);
const header=[`**GAME:** ${fields.game.trim()}  `,
  `**PLATFORM / EDITION:** ${fields.platform}  `,
  `**OPTIONAL DETAILS:** ${fields.details}  `,
  `**APPROVED REFERENCE:** ${fields.reference}`].join('\n');
const expected=header+source.slice(source.indexOf('\n\n')).trimEnd()
  +'\n\n---\n\n'+b.AI_NOTES+'\n---\n\n'+b.APPENDIX;
assert.equal(prompt,expected);
for(const section of b.parseBrief(source).sections){
  assert.equal(prompt.split(section.body).length-1,1);
}
assert.equal(prompt.split(b.AI_NOTES).length-1,1);
assert.equal(prompt.split(b.APPENDIX).length-1,1);
const empty=b.personaliseBrief(source,{game:'',platform:'',details:'',reference:''});
assert.ok(empty.startsWith('**GAME:** [Insert game title]'));
assert.ok(empty.includes('**OPTIONAL DETAILS:** None specified.'));
assert.ok(empty.includes('**APPROVED REFERENCE:** [Attach a finished interactive guide HTML/ZIP if available]'));
console.log(JSON.stringify({sections:13,exactSource:true,literalInputs:true,appendicesOnce:true,emptyDefaults:true}));
""")
        self.assertEqual(result, dict(sections=13, exactSource=True, literalInputs=True,
                                      appendicesOnce=True, emptyDefaults=True))

    @unittest.skipUnless(shutil.which('node'), 'Node is required for JavaScript prompt verification')
    def test_parser_accepts_line_endings_and_rejects_incomplete_sequences(self):
        result = self.node_result(r"""
const fs=require('node:fs'), assert=require('node:assert/strict');
const b=require(process.argv[1]), source=fs.readFileSync(process.argv[2],'utf8');
assert.equal(b.parseBrief(source).sections.length,13);
assert.equal(b.parseBrief(source.replaceAll('\n','\r\n')).sections.length,13);
for(const bad of ['',source.slice(0,source.indexOf('## 13. ')),
  source.replace('## 5. ','## 6. '),source+'\n## 14. Unexpected extra section\n',
  source.replace(/^## ([45])\. /gm,(_,n)=>`## ${n==='4'?'5':'4'}. `)]){
  assert.throws(()=>b.parseBrief(bad));
}
console.log(JSON.stringify({lf:true,crlf:true,invalidSequencesRejected:5}));
""")
        self.assertEqual(result, dict(lf=True, crlf=True, invalidSequencesRejected=5))

    @unittest.skipUnless(shutil.which('node'), 'Node is required for JavaScript prompt verification')
    def test_appendices_keep_current_submission_and_workspace_contracts(self):
        result = self.node_result(r"""
const b=require(process.argv[1]);
console.log(JSON.stringify({readiness:b.AI_NOTES,submission:b.APPENDIX}));
""")
        appendix = result['submission']
        for limit in (f'{submissions.MAX_ZIP:,} bytes',
                      f'{submissions.MAX_HTML // 1024**2} MiB',
                      f'{submissions.MAX_TOTAL // 1024**2} MiB',
                      f'{submissions.MAX_COVER:,} bytes'):
            self.assertIn(limit, appendix)
        for phrase in ('100,000 bytes', 'up to two README/credits', '25 MB',
                       'one ZIP source only', 'fresh approval fingerprint',
                       'ordinary localStorage calls', 'parent-document access',
                       'cookies, service workers, external network requests',
                       'assets you have permission to distribute',
                       'source/toolkit archives, retrOS sprite packs',
                       'https://copperfieldmedia.github.io/Retro-Atlas/play.html?preview=1'):
            self.assertIn(phrase, appendix)
        self.assertIn('actual capabilities', result['readiness'])
        self.assertIn('not the final deliverable', result['readiness'])
        self.assertNotIn('genuinely', result['readiness'])
        self.assertNotIn('Official capability references checked', result['readiness'])


if __name__ == '__main__':
    unittest.main()
