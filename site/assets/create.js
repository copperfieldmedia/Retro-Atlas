/* Preserve the original 12 sections and the new ROM asset workflow in the
   source brief; personalise the opening fields and add publishing guidance. */
(() => {
  'use strict';
  const SOURCE = 'downloads/retro-atlas-ai-guide-brief.txt?v=20261201-rom';
  const AI_NOTES = `## Retro Atlas AI readiness — additional working guidance

Retro Atlas recommends the strongest reasoning/coding model available to the contributor, with high or extended thinking where offered, for the initial architecture and full companion. Fast or mini modes can help with small, clearly scoped fixes. This is a practical recommendation, not a universal minimum model or subscription requirement.

Before implementation, check which tools are actually available in this workspace: opening and inspecting source pages/manuals/maps; inspecting the attached reference HTML/ZIP; creating, editing and executing code; preparing permitted image/audio/font assets; exporting real HTML/ZIP files; and opening a browser to test the interface and saved progress. Confirm that project files and the coverage ledger can be retained across sessions. Do not assume a model or paid plan automatically supplies these capabilities.

If a capability is missing, identify the precise gap and how the contributor can supply the source material or perform the missing step. Continue useful work in explicit stages. Never claim to have researched, opened, executed, listened to or browser-tested anything you could not actually inspect or run. A free/basic account can still contribute through staged work and manual support; a paid plan is useful only if it adds the required tools or usage allowance.

Begin with one real researched chapter, a useful map, independent music/SFX controls, and working save/reload/export/import. Review this pilot before extending the same implementation and quality standard through the full scope. The pilot is a verification stage, not a replacement for the complete guide. Plan for several research, build and review passes, potentially across multiple sessions. Preserve checkpoints and report actual progress; do not promise a fixed duration, token allowance or cost will guarantee the result.

Official capability references checked 2026-11-30:
- OpenAI Codex environments and testing: https://help.openai.com/en/articles/20001545-using-codex-cloud
- Claude Code tools: https://code.claude.com/docs/en/how-claude-code-works
- Claude Code model/effort controls: https://code.claude.com/docs/en/model-config
- Gemini Canvas editing and preview: https://support.google.com/gemini/answer/16047321?hl=en-GB
- Gemini Deep Research: https://support.google.com/gemini/answer/15719111?hl=en-GB
`;
  const APPENDIX = `## Retro Atlas submission packaging — additional publishing requirements

The 13 sections above are the complete creation brief, including the ROM asset workflow. Apply the following additional requirements when preparing a contribution for the public Retro Atlas library.

- Package one complete self-contained UTF-8 HTML guide at the root of a standard ZIP. The ZIP must be no larger than 250 MB (250,000,000 bytes); the HTML must be no larger than 384 MiB. All expanded files together must remain within 400 MiB.
- ZIPs up to 25 MB can be attached directly to the GitHub submission issue. For larger ZIPs, upload the ZIP as an asset on a published Release in your own public GitHub repository, then provide its direct version-specific link in Large guide ZIP link. Use a simple tag such as v1.0 and filename such as guide.zip; no spaces, encoded characters, double dots or latest tag. Example: https://github.com/your-name/game-guide/releases/download/v1.0/guide.zip. Submit one ZIP source only. The website checks a selected file locally; it does not upload the file for you.
- After approval, Retro Atlas copies the exact reviewed ZIP to its own GitHub Release. The catalogue and offline download use that verified copy. Replacing a source ZIP or changing its link requires a fresh approval fingerprint.
- Embed all required code, styles, fonts, artwork, maps and audio in the HTML. Do not depend on external CDNs, remote runtime services, API keys, an account, credentials or an installation step. Research/source links may point to external websites.
- You may also include one cover.png, cover.jpg, cover.jpeg or cover.webp up to 5 MiB (5,242,880 bytes), and up to two README/credits text files of at most 100 KB (100,000 bytes) each. Keep everything at the ZIP root with simple filenames. Do not include game ROMs, installers, executable downloads, tracking or private information.
- Include only assets you have permission to distribute. Verify this for artwork, maps, fonts, recordings and other media; a citation or fan-made label does not supply permission. Where permission is unavailable, use permitted alternatives and accurately explain their provenance. This publishing requirement is separate from the creation standard above.
- Test the complete guide inside Retro Atlas's isolated browser reader as well as in the actual offline HTML. Open https://copperfieldmedia.github.io/Retro-Atlas/play.html?preview=1 and select the HTML extracted from the final ZIP; this preview stays on the contributor's device. Community code runs without access to the library page or its origin. Use ordinary localStorage calls for progress so the player can bridge them into the guide's own storage namespace. Do not require parent-document access, cookies, service workers, external network requests, or unsandboxed navigation to work.
- Keep the independent music/SFX controls, progress backups, accurate maps and full verified content. If you cannot meet the size limit without damaging the guide, preserve its quality and discuss packaging with the curator in a GitHub issue or a pull request. Do not silently remove useful content or claim an oversized file has been uploaded.
- Verify the exported HTML and ZIP, disclose specific remaining limitations, and leave publication to the curator's approval. AI generation alone is not editorial approval.

Submission: https://copperfieldmedia.github.io/Retro-Atlas/submit.html
Packaging discussion: https://github.com/copperfieldmedia/Retro-Atlas/issues/new
`;

  function parseBrief(text) {
    const matches = [...text.matchAll(/^## (\d+)\. ([^\r\n]+)\r?$/gm)];
    if (matches.length !== 13 || matches.some((match, index) => Number(match[1]) !== index + 1)) throw new Error('The complete 13-section brief could not be verified. Please use the complete download.');
    return {
      introduction: text.slice(0, matches[0].index),
      sections: matches.map((match, index) => ({number:Number(match[1]), title:match[2], body:text.slice(match.index + match[0].length, matches[index + 1]?.index ?? text.length).trim()}))
    };
  }

  function personaliseBrief(source, fields) {
    parseBrief(source);
    const replacements = new Map([
      ['[Insert game title]', fields.game.trim() || '[Insert game title]'],
      ['[Insert exact platform, release or remake]', fields.platform.trim() || '[Insert exact platform, release or remake]'],
      ['[Region, revision, difficulty, preferred route or special focus]', fields.details.trim() || 'None specified.'],
      ['[Attach a finished interactive guide HTML/ZIP if available]', fields.reference || '[Attach a finished interactive guide HTML/ZIP if available]']
    ]);
    const tokenPattern = new RegExp([...replacements.keys()].map((token) => token.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|'),'g');
    const prompt = source.replace(tokenPattern, (token) => replacements.get(token));
    return prompt.replace(/\s*$/, '') + '\n\n---\n\n' + AI_NOTES + '\n---\n\n' + APPENDIX;
  }

  if (typeof module !== 'undefined' && module.exports) module.exports = {parseBrief, personaliseBrief, AI_NOTES, APPENDIX};
  if (typeof document === 'undefined') return;
  const $ = (id) => document.getElementById(id);
  const form = $('brief-form');
  let original = '', references = [];

  function setStatus(message, error = false) {
    $('brief-status').textContent = message;
    $('brief-status').classList.toggle('error', error);
  }
  function localURL(path) {
    if (typeof path !== 'string' || path.startsWith('/') || path.includes('\\')) throw new Error('Invalid reference file path.');
    const root = new URL('./', location.href), url = new URL(path, root);
    if (url.origin !== root.origin || !url.pathname.startsWith(root.pathname) || url.username || url.password) throw new Error('Invalid reference file path.');
    return url;
  }
  function releaseZIPURL(value, ownerOnly = false) {
    if (typeof value !== 'string' || !value.startsWith('https://github.com/')) return null;
    const match = /^https:\/\/github\.com\/([A-Za-z0-9][A-Za-z0-9-]{0,38})\/([A-Za-z0-9][A-Za-z0-9._-]{0,99})\/releases\/download\/([A-Za-z0-9][A-Za-z0-9._-]{0,119})\/([A-Za-z0-9][A-Za-z0-9._-]{0,160}\.zip)$/i.exec(value);
    if (!match || match.slice(1).some(segment => segment.includes('..')) || match[3].toLowerCase() === 'latest') return null;
    if (ownerOnly && (match[1] !== 'copperfieldmedia' || match[2] !== 'Retro-Atlas')) return null;
    return value;
  }

  function referenceDownloadURL(value) {
    const release = releaseZIPURL(value, true);
    return release ? new URL(release) : localURL(value);
  }

  function fields() {
    const chosen = references.find((guide) => guide.id === $('brief-reference').value);
    return {
      game: $('brief-game').value, platform: $('brief-platform').value, details: $('brief-details').value,
      reference: chosen ? `Attach the actual HTML or ZIP for "${chosen.title}" (${chosen.platform}${chosen.edition ? '; ' + chosen.edition : ''}). Reference ZIP: ${referenceDownloadURL(chosen.download).href}. This link does not attach the file; download it and attach it to this conversation.` : ''
    };
  }
  function refresh() {
    if (!original) return;
    $('brief-preview').value = personaliseBrief(original, fields());
  }
  function inlineText(element, text) {
    for (const part of text.split(/(\*\*[^*]+\*\*)/g)) {
      if (part.startsWith('**') && part.endsWith('**')) { const strong = document.createElement('strong'); strong.textContent = part.slice(2, -2); element.append(strong); }
      else element.append(document.createTextNode(part));
    }
  }
  function prose(container, text) {
    for (const block of text.trim().split(/\n\s*\n/)) {
      if (!block.trim()) continue;
      if (block.split('\n').every((line) => line.startsWith('- '))) {
        const list = document.createElement('ul');
        for (const line of block.split('\n')) { const item = document.createElement('li'); inlineText(item,line.slice(2)); list.append(item); }
        container.append(list);
      } else { const paragraph = document.createElement('p'); inlineText(paragraph,block); container.append(paragraph); }
    }
  }
  function showSpecification(source) {
    const parsed = parseBrief(source);
    const introduction = parsed.introduction.replace(/^\*\*(?:GAME|PLATFORM \/ EDITION|OPTIONAL DETAILS|APPROVED REFERENCE):\*\*[^\n]*\n?/gm,'').trim();
    prose($('spec-introduction'), introduction);
    for (const section of parsed.sections) {
      const details = document.createElement('details'); details.className = 'spec-section'; details.dataset.section = String(section.number);
      if (section.number === 13) { details.id = 'rom-extraction-workflow'; details.open = location.hash === '#rom-extraction-workflow'; }
      const summary = document.createElement('summary'), number = document.createElement('span'), title = document.createElement('span');
      number.className = 'spec-number'; number.textContent = String(section.number).padStart(2,'0'); title.textContent = section.title;
      summary.append(number,title); const content = document.createElement('div'); content.className = 'spec-body'; prose(content,section.body);
      details.append(summary,content); $('spec-sections').append(details);
    }
    const words = source.trim().split(/\s+/).length;
    $('spec-count').textContent = `${parsed.sections.length} complete sections · ${words.toLocaleString('en-GB')} words in the complete brief`;
    $('expand-spec').disabled = false; $('collapse-spec').disabled = false;
  }

  async function loadReferences() {
    try {
      const response = await fetch('data/guides.json', {credentials:'omit'});
      if (!response.ok) throw new Error('Reference catalogue is unavailable.');
      const catalogue = await response.json();
      references = catalogue.guides.filter((guide) => guide.download && guide.title && guide.id && !guide.community);
      for (const guide of references) { referenceDownloadURL(guide.download); const option = document.createElement('option'); option.value = guide.id; option.textContent = `${guide.title} · ${guide.platform}`; $('brief-reference').append(option); }
    } catch { $('brief-reference').options[0].textContent = 'Attach your own reference, or browse the library'; }
  }
  $('brief-reference').addEventListener('change', () => {
    const chosen = references.find((guide) => guide.id === $('brief-reference').value);
    $('reference-card').hidden = !chosen;
    if (chosen) {
      $('reference-title').textContent = chosen.title;
      $('reference-description').textContent = `${chosen.platform}${chosen.edition ? ' · ' + chosen.edition : ''}${chosen.sizeBytes ? ' · ' + (chosen.sizeBytes/1_000_000).toFixed(1) + ' MB' : ''}`;
      $('reference-download').href = referenceDownloadURL(chosen.download).href;
      $('reference-cover').src = localURL(chosen.cover).href;
    }
    refresh();
  });
  form.addEventListener('input', refresh);
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!original || !form.reportValidity()) return;
    refresh();
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable');
      await navigator.clipboard.writeText($('brief-preview').value);
      setStatus('Copied all 13 sections, including the ROM asset workflow, your game details, AI readiness notes and publishing appendix. Paste it into your AI conversation, then attach your reference file.');
    } catch {
      document.querySelector('.generated-preview').open = true;
      $('brief-preview').focus(); $('brief-preview').select();
      setStatus('Clipboard access is unavailable. The complete prompt is selected below—copy it manually, or use Download personalised .txt.', true);
    }
  });
  $('download-brief').addEventListener('click', () => {
    if (!original || !form.reportValidity()) return;
    refresh();
    const slug = $('brief-game').value.normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,70) || 'my-game';
    const url = URL.createObjectURL(new Blob([$('brief-preview').value], {type:'text/plain;charset=utf-8'}));
    const link = document.createElement('a'); link.href = url; link.download = `${slug}-retro-atlas-ai-brief.txt`; link.click();
    setTimeout(() => URL.revokeObjectURL(url),5000);
    setStatus('Your complete personalised brief has been downloaded. Attach it to your AI conversation together with your chosen reference HTML or ZIP.');
  });
  $('expand-spec').addEventListener('click', () => document.querySelectorAll('.spec-section').forEach((details) => { details.open = true; }));
  $('collapse-spec').addEventListener('click', () => document.querySelectorAll('.spec-section').forEach((details) => { details.open = false; }));
  async function boot() {
    try {
      const response = await fetch(SOURCE, {credentials:'omit'});
      if (!response.ok) throw new Error('The creation brief could not be loaded. Use the complete download link or reload this page.');
      original = await response.text(); showSpecification(original); refresh();
      $('copy-brief').disabled = false; $('download-brief').disabled = false;
      setStatus('The complete brief is ready. Enter your game and its exact platform to copy or download it.');
    } catch (error) { original = ''; setStatus(error.message,true); }
  }
  addEventListener('hashchange', () => { if (location.hash === '#rom-extraction-workflow') { const section = $('rom-extraction-workflow'); if (section) { section.open = true; section.scrollIntoView({block:'start'}); } } });
  void boot(); void loadReferences();
})();
