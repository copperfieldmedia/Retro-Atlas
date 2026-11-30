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
| Comix Zone | Mega Drive / Genesis |
| Earthworm Jim | SNES · Music Edition |

The browser guides load their maps, artwork and music as needed. Every guide also has a complete self-contained HTML download inside a ZIP. Extract the ZIP and open the HTML in a modern browser. Start audio using the guide’s visible music control; music and effects have independent controls.

## Community upload and approval

Anyone with a GitHub account can use the [submission form](https://github.com/copperfieldmedia/Retro-Atlas/issues/new?template=submit-guide.yml). The website prepares the details, then hands off to GitHub for the actual file upload.

1. The contributor enters the game, platform, author credit and description, uploads a ZIP, and confirms permission to share its contents.
2. GitHub Actions checks the package and posts a review fingerprint. It never executes the submitted HTML.
3. The owner reviews accuracy, presentation and permissions, and can test the HTML through the [local isolated preview](https://copperfieldmedia.github.io/Retro-Atlas/play.html?preview=1).
4. **Only `copperfieldmedia`** can approve it by posting the report’s `/approve <fingerprint>` command. `/changes-requested` asks for a revision; `/decline` closes it without publication.
5. Approval adds the exact reviewed guide to the catalogue and starts deployment. The Actions result confirms when the site is live.

Changing the ZIP or catalogue details invalidates the earlier approval fingerprint. Pending submissions and attachments are **public on GitHub**, but are not included in the published catalogue.

The normal upload accepts **25 MB compressed**, with one self-contained HTML file up to **96 MiB**, plus an optional cover and credits. See [contributor instructions](CONTRIBUTING.md) and the [curator handbook](docs/MODERATION.md).

## Use your own AI to create a guide

The [Create with AI page](https://copperfieldmedia.github.io/Retro-Atlas/create.html) contains the complete 12-section brief supplied by the creator of these companions. Enter the game, exact edition and optional details, then copy or download the entire prompt. Attach an existing companion as a reference when your AI tool supports it.

The [original contributor brief](site/downloads/retro-atlas-ai-guide-brief.txt) is preserved verbatim. Website packaging notes are a separate appendix in personalised prompts. The brief is an acceptance standard; generated guides still need factual, visual, interaction and offline checks before submission.

## First-time GitHub Pages setup

Select **Settings → Pages → Build and deployment → Source → GitHub Actions**. The `Publish Retro Atlas` workflow builds and publishes the site. If its initial run happened before Pages was enabled, open **Actions → Publish Retro Atlas → Run workflow**, choose `main`, and run it.

No API key, personal access token, paid upload service or form account is required. Review, approval and deployment jobs each declare their own workflow permissions. Contributors never receive repository write access.

## Progress and the guide player

Each companion runs in an iframe without `allow-same-origin`. Its HTML is stored as inert `.txt`, not as a directly executable page. The player supplies only that guide’s progress and, for the original collection, its own assets. External runtime requests, parent-page access, forms, nested frames and service workers are blocked. Community guides embed all their assets.

Progress stays in the current browser. **Save progress backup** exports it; **Restore backup** validates the guide ID and asks before replacing progress. The companions also retain their own journal tools—use those to move between the website and a downloaded copy.

The isolated player and archive checks reduce risk; they do not replace editorial review or establish distribution rights.

## Source layout

| Location | Purpose |
| --- | --- |
| `site/` | Library, contribution pages, player and catalogue |
| `site/data/guides.json` | Published catalogue and author credits |
| `site/guides/community/` | Approved community entries, stored as text |
| `content/` | Verified archive parts for the six original companions |
| `offline-templates/` | Small original HTML templates and asset manifests |
| `scripts/build_site.py` | Builds `dist/`, reconstructs offline ZIPs and validates output |
| `scripts/submissions.py` | Package validation and owner approval |
| `.github/workflows/` | Review and publication workflows |

The original companions are packed into numbered archive parts to avoid storing duplicate offline binaries. `content/manifest.json` records every part and extracted file with its size and SHA-256. The build verifies them. Community guides remain separate files.

Build with Python 3.11 or later; no third-party Python packages are required:

```bash
python3 -m unittest discover -s scripts -p 'test_submissions*.py' -v
python3 scripts/build_site.py
```

Serve `dist/` with a static web server. The build regenerates self-contained offline ZIPs, checks archive integrity and catalogue links, and refuses publication beyond its 950 MB size guard. The initial collection plus downloads is approximately 668 MB; review hosting capacity as the collection grows.

The six unpacked original guide folders are generated and ignored by Git. To update an original, materialise its assets, make and verify the changes, update its offline template/manifest, then run `python3 scripts/prepare_content.py` and rebuild. Do not edit archive parts by hand.

## Credits

Independent, unofficial fan-made companions. Original game artwork, audio and names belong to their respective rights holders. Each guide retains its research sources and asset credits. Catalogue thumbnail provenance is recorded in [cover credits](site/data/cover-credits.json). No game ROMs or emulators are distributed here.
