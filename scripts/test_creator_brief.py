"""Keep the complete contributor brief and both copy/download paths in sync."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
SOURCE=ROOT/'site/downloads/retro-atlas-ai-guide-brief.txt'
BUILDER=ROOT/'site/assets/create.js'
PAGE=ROOT/'site/create.html'


class CreatorBriefTests(unittest.TestCase):
    def test_complete_download_contains_the_rom_workflow(self):
        text=SOURCE.read_text(encoding='utf-8')
        self.assertEqual([int(n) for n in re.findall(r'^## (\d+)\. ',text,re.M)],list(range(1,14)))
        workflow=text.split('## 13. ',1)[1]
        for expected in ('ROM', '3D games', '2D games', 'Characters, sprites', 'asset manifest',
                         'https://github.com/zeldaret/oot', 'https://github.com/n64decomp/perfect_dark',
                         'make setup VERSION=ntsc-1.2', 'make extract', 'WebGL',
                         'redistribution permissions', 'Keep ROMs, decompressed ROM images'):
            self.assertIn(expected,workflow)
        page=PAGE.read_text(encoding='utf-8')
        for expected in ('13 complete sections','All 13 sections','id="rom-assets"','href="#rom-extraction-workflow"'):
            self.assertIn(expected,page)
        self.assertIn('create.js?v=20261201-rom',page)
        self.assertIn('retro-atlas-ai-guide-brief.txt?v=20261201-rom',page)

    @unittest.skipUnless(shutil.which('node'),'Node is required for JavaScript prompt verification')
    def test_personalised_prompt_includes_complete_source_and_appendices(self):
        js=r"""
const fs=require('node:fs'), assert=require('node:assert/strict');
const builder=require(process.argv[1]);
const text=fs.readFileSync(process.argv[2],'utf8');
const parts=builder.parseBrief(text);
assert.equal(parts.sections.length,13);
assert.equal(parts.sections[12].number,13);
const prompt=builder.personaliseBrief(text,{game:'Example game',platform:'SNES',details:'PAL revision',reference:''});
assert.match(prompt,/Example game/);
assert.match(prompt,/PAL revision/);
assert.ok(prompt.includes(parts.sections[12].body));
assert.ok(prompt.includes(builder.AI_NOTES));
assert.ok(prompt.includes(builder.APPENDIX));
assert.equal((prompt.match(/^## 13\. /gm)||[]).length,1);
assert.throws(()=>builder.parseBrief(text.split('## 13. ')[0]));
console.log(JSON.stringify({sections:parts.sections.length,romWorkflow:true,appendices:true}));
"""
        result=subprocess.run(['node','-e',js,str(BUILDER),str(SOURCE)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(result.stdout),{'sections':13,'romWorkflow':True,'appendices':True})


if __name__=='__main__':
    unittest.main()
