# Retro Atlas

**Interactive companions for adventures worth returning to.**

[Open the library](https://copperfieldmedia.github.io/Retro-Atlas/) · [Create with AI](https://copperfieldmedia.github.io/Retro-Atlas/create.html) · [Submit a guide](https://copperfieldmedia.github.io/Retro-Atlas/submit.html) · [Curator desk](https://copperfieldmedia.github.io/Retro-Atlas/review.html)

## The first collection

| Companion | Edition |
| --- | --- |
| Ocarina of Time | Nintendo 64 · Music Edition |
| Majora’s Mask | Nintendo 64 · Music Edition |
| Super Mario World | SNES · Music Edition |
| Pugsley’s Scavenger Hunt | SNES |
| Comix Zone | Mega Drive / Genesis · ROM Research Edition |
| Earthworm Jim | SNES · Music Edition |

The browser guides load their maps, artwork and music as needed. Every guide also has a complete self-contained HTML download inside a ZIP, served from an owner-controlled GitHub Release. Extract the ZIP and open the HTML in a modern browser. Start audio using the guide’s visible music control; music and effects have independent controls.

Earthworm Jim 2 joins the collection in its original SNES Cartridge Secrets Edition, with native level backgrounds, item and enemy sprite markers, 54 original animations and the complete play-along guide.

Comix Zone's ROM Research Edition rebuilds all six comic-page maps from the original cartridge and adds 416 native object placements, exact locations for the twelve Roadkill pickups, restored developer controls and an animated sprite cabinet. It preserves the branching walkthrough, original music and saved route progress. The complete offline edition is available in the [Comix Zone release](https://github.com/copperfieldmedia/Retro-Atlas/releases/tag/comix-zone-rom-research-2026-12-06).

Pokémon Ruby joins the collection in its Game Boy Advance Cartridge Research Edition, with a working handheld-style Pokédex for all 386 Pokémon, 396 original map views, 41 secret and code discovery files, Gym and League strategies, original sprites and cries, and an actual cartridge-powered Battle Lab. The Battle Lab runs a locally selected English Ruby AXVE revision-0 ROM using the included mGBA runtime. The cartridge stays on the visitor's device. Its complete research and extraction toolkit is available beside the offline guide in the [Ruby release](https://github.com/copperfieldmedia/Retro-Atlas/releases/tag/pokemon-ruby-2026-12-06).

A Link to the Past joins the collection as **The Hyrule Field Journal**, a SNES ROM Research Edition tied to the supplied European English PAL revision 0. It includes both original worlds, 348 native area and room maps, 58 assembled dungeon floors, 14 adventure chapters with 266 detailed route instructions, all 24 Pieces of Heart and four bottles, and 28 credited cartridge-research dossiers. Its expanded travelling companion, progress backups, original character artwork and independent music/effect controls work in the offline edition. The music is presented as recorded excerpts. Download the complete guide and its separate research toolkit from the [A Link to the Past release](https://github.com/copperfieldmedia/Retro-Atlas/releases/tag/a-link-to-the-past-rom-research-2026-12-07).

The Addams Family joins the collection as the **Mansion Field Guide — Haunted Mansion Edition 1.1**, tied to the original SNES Europe/PAL revision 0. Original mansion scenery, native characters and an animated atmosphere give its pages the game’s haunted-house setting; the library card uses Gomez’s original ending portrait. Its nine chapters cover the four independent family rescues, three optional heart guardians and Morticia’s finale, with 107 checkpoints and 46 documented discoveries. The atlas includes 136 named world rooms plus the two original Continue-screen layouts, native passages and identified object spawn pins. An original-rule password composer, 28 checked password cases, six native animations, 22 music cues, 12 effects and Thing’s expandable journal are included offline. Download the reader and its separate research toolkit from the [The Addams Family release](https://github.com/copperfieldmedia/Retro-Atlas/releases/tag/the-addams-family-haunted-mansion-2026-12-07).

## Guide update dates

Every catalogue card displays **Last updated** from its `updated` date in `site/data/guides.json`, using `added` for a guide's first publication when no later update is recorded. Store dates as `YYYY-MM-DD`; cards display them in UK day-month-year order. Set `updated` when publishing a substantive guide revision, including corrected downloads, maps or artwork. A catalogue styling change or routine rebuild must not change these dates.

## Community upload and approval

Anyone with a GitHub account can use the [submission form](https://github.com/copperfieldmedia/Retro-Atlas/issues/new?template=submit-guide.yml). The website prepares the details, then hands off to GitHub for the review request. Attach ZIPs up to 25 MB directly to the issue, or share a published GitHub Release ZIP link for larger guides.

1. The contributor enters the game, platform, author credit and description, shares one ZIP through an attachment or public GitHub Release link, and confirms permission to share its contents.
2. GitHub Actions checks the package and posts a review fingerprint. It never executes the submitted HTML.
3. The owner reviews accuracy, presentation and permissions, and can test the HTML through the [local isolated preview](https://copperfieldmedia.github.io/Retro-Atlas/play.html?preview=1).
4. **Only `copperfieldmedia`** can approve it by posting the report’s `/approve <fingerprint>` command. `/changes-requested` asks for a revision; `/decline` closes it without publication.
5. Approval copies the exact reviewed ZIP into a Retro Atlas GitHub Release, records its checksum in the catalogue and starts deployment. The build verifies that package and publishes its HTML through the isolated reader. The Actions result confirms when the site is live.

Changing the ZIP or catalogue details invalidates the earlier approval fingerprint. Pending submissions and attachments are **public on GitHub**, but are not included in the published catalogue.

Submissions accept **250 MB compressed**, with one self-contained HTML file up to **384 MiB** and all expanded files up to **400 MiB**, plus an optional cover and credits. GitHub’s direct issue attachment route remains limited to **25 MB**; larger ZIPs use a direct, version-specific asset link from a published Release in the contributor’s own public repository. See [contributor instructions](CONTRIBUTING.md) and the [curator handbook](docs/MODERATION.md).

## Use your own AI to create a guide

The [Create with AI page](https://copperfieldmedia.github.io/Retro-Atlas/create.html) contains the complete thirteen-section creation brief. Enter the exact game edition and optional focus, then copy or download the full prompt. Attach an existing companion's actual HTML/ZIP as a design reference when your AI workspace supports it.

The [complete contributor brief](site/downloads/retro-atlas-ai-guide-brief.txt) integrates evidence-led research, original maps/art/audio extraction, useful 3D cutaways, complete routes and secrets, authentic visual identity, persistent progress, browser WebGL and offline QA, publication and the post-guide retrOS collection. It requires reproducible code effects, representative landmark/orientation checks across every decoded facility and honest disclosure of the rendering environment. Website submission packaging remains a separate appendix in personalised prompts; source/toolkit and sprite collections stay outside the constrained reader ZIP. Generated guides still require factual, visual, interaction and offline checks before publication.

## First-time GitHub Pages setup

Select **Settings → Pages → Build and deployment → Source → GitHub Actions**. The `Publish Retro Atlas` workflow builds and publishes the site. If its initial run happened before Pages was enabled, open **Actions → Publish Retro Atlas → Run workflow**, choose `main`, and run it.

No API key, personal access token, paid upload service or form account is required. Review, approval and deployment jobs each declare their own workflow permissions. Contributors never receive repository write access.

## Progress and the guide player

Each companion runs in an iframe without `allow-same-origin`. Its HTML is stored as inert `.txt`, not as a directly executable page. The player supplies only that guide’s progress and, for the original collection, its own assets. External runtime requests, parent-page access, forms, nested frames and service workers are blocked. Community guides embed all their assets.

Progress stays in the current browser. **Save progress backup** exports it; **Restore backup** validates the guide ID and asks before replacing progress. The companions also retain their own journal tools—use those to move between the website and a downloaded copy.

The checksum-pinned owner edition of Pokémon Ruby can compile its bundled WebAssembly battle runtime. This exception does not enable JavaScript eval, workers, external requests or same-origin access, and is not granted to community submissions or local previews. Its JavaScript, WebAssembly and fonts remain inside the inert guide entry; only validated passive artwork and audio are externalised.

The isolated player and archive checks reduce risk; they do not replace editorial review or establish distribution rights.

## Source layout

| Location | Purpose |
| --- | --- |
| `site/` | Library, contribution pages, player and catalogue |
| `site/data/guides.json` | Published catalogue and author credits |
| `site/guides/community/` | Optional community covers and earlier local entries |
| `content/` | Verified archive parts for the six original companions |
| `offline-templates/` | Small original HTML templates and asset manifests |
| `scripts/build_site.py` | Builds `dist/`, verifies approved Release archives and validates output |
| `scripts/release_assets.py` | Stores verified offline ZIPs in owner-controlled GitHub Releases |
| `scripts/submissions.py` | Package validation and owner approval |
| `.github/workflows/` | Review and publication workflows |

The original companions are packed into numbered archive parts to avoid storing duplicate offline binaries. `content/manifest.json` records every part and extracted file with its size and SHA-256. The build verifies them. New community entries record their owner-controlled Release archive, archive checksum and HTML checksum in the catalogue. The build verifies those bytes before generating the inert `guide.txt` entry; large ZIPs and HTML are not committed as oversized Git files.

Build with Python 3.11 or later; no third-party Python packages are required:

```bash
python3 -m unittest discover -s scripts -p 'test_*.py' -v
python3 scripts/build_site.py
```

The Pages workflow runs the build with `--publish-downloads` to upload or verify the original offline Release assets before linking them. A normal local build produces the same Release links without publishing. Add `--local-downloads` when you want the original ZIPs included in a local preview.

Serve `dist/` with a static web server. Offline ZIPs are served from GitHub Releases, keeping their duplicate bytes outside GitHub Pages. The initial browser collection and website are approximately 344 MB. The build verifies archive integrity and catalogue links, and refuses publication beyond its 950 MB size guard. Approval uses a conservative 350 MB allowance for the original collection and stops before a proposed guide would exceed available hosting capacity. See the [curator handbook](docs/MODERATION.md) for the checks and release workflow.

The six unpacked original guide folders are generated and ignored by Git. To update an original, materialise its assets, make and verify the changes, update its offline template/manifest, then run `python3 scripts/prepare_content.py` and rebuild. Do not edit archive parts by hand.

## Credits

Independent, unofficial fan-made companions. Original game artwork, audio and names belong to their respective rights holders. Each guide retains its research sources and asset credits. Catalogue thumbnail provenance is recorded in [cover credits](site/data/cover-credits.json). No game ROMs are distributed here. Pokémon Ruby includes the credited open-source mGBA runtime and requires the visitor's own local cartridge file for its Battle Lab.
