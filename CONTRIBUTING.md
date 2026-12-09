# Share a guide with Retro Atlas

Retro Atlas is a collection of interactive companions for classic video games. Guides are free to explore. The repository owner, **copperfieldmedia**, decides which submissions enter the published catalogue.

## Create a guide with your own AI

Use the [Create with AI workbench](https://copperfieldmedia.github.io/Retro-Atlas/create.html) to enter your game and exact platform, then copy or download the **complete 13-section creation brief**. It covers research, walkthroughs, secrets, lore, interactive maps, progress, visuals, audio, accessibility and verification. You can download an existing companion from the workbench and attach its actual HTML/ZIP as a design reference for your AI.

The [complete brief](https://copperfieldmedia.github.io/Retro-Atlas/downloads/retro-atlas-ai-guide-brief.txt) preserves the original twelve sections and includes a new [ROM asset extraction workflow](https://copperfieldmedia.github.io/Retro-Atlas/create.html#rom-assets). Prefer source-accurate textured 3D maps, native 2D tilemaps, character models, sprites and useful original artwork when the correct game data, reliable tools and permissions are available. Record the source revision, tool and asset provenance, and verify the finished browser atlas as well as the offline guide. Personalised prompts fill in its opening fields and add a separately labelled Retro Atlas submission appendix. Use permitted assets and verify the finished guide yourself; the brief sets a quality standard, and model capabilities can vary. If a finished guide exceeds the upload limit, discuss packaging with the curator rather than silently reducing its useful content.

### Which AI level is suitable?

For a complete first build, our practical recommendation is the **strongest reasoning and coding model available to you**, with **high or extended thinking** where offered. Choose a workspace that can inspect research sources and your reference HTML/ZIP, create and run code, prepare media, export real files and open a browser to test them. A model name or paid subscription alone does not establish that those tools are available.

Fast or mini modes are useful for small, well-defined fixes. Free or basic access can still contribute through staged work, with you providing missing sources, assets or manual tests. Use one researched chapter as a capability check: a useful map, independent music/SFX controls, saved progress after a reload, and a successful backup export/import. Review that chapter before extending the same standard through the full game.

Expect research, implementation and review passes, potentially across several sessions. Keep the working files and coverage ledger so the work can continue. There is no fixed time, token allowance or price that guarantees an accepted guide. The AI should state which checks it actually performed and identify any remaining gaps. The [workbench's AI readiness section](https://copperfieldmedia.github.io/Retro-Atlas/create.html#ai-readiness) includes links to official provider documentation for checking your tools.

## Submit without editing code

1. Test your exported HTML offline and in the [local guide preview](https://copperfieldmedia.github.io/Retro-Atlas/play.html?preview=1). Select the HTML extracted from your final ZIP; the preview stays on your device.
2. Open the website's **Submit a guide** page and enter the game, platform, author credit and description.
3. Continue to GitHub and sign in to your GitHub account. Your details will be prefilled.
4. Share **one ZIP source**: attach a ZIP up to **25 MB** in **Guide ZIP** (or **Attachment fallback**), or provide a direct GitHub Release ZIP link in **Large guide ZIP link** for a package up to **250 MB**. If you supply a Release link, leave the attachment fields empty. The large-file steps are below.
5. Read and tick the three confirmations, then submit the issue.
6. Follow the review in that issue. A bot checks the package structure; the owner reviews its content and decides whether to publish it or request changes.

You can also go straight to [the guide submission form](https://github.com/copperfieldmedia/Retro-Atlas/issues/new?template=submit-guide.yml).

**Submissions, author names and shared files are public.** Pending guides do not appear in the published guide catalogue, but their issue attachments or public Release assets can be downloaded by others. Do not include an email address, private information or credentials.

### Share a ZIP larger than 25 MB

GitHub caps ordinary issue attachments at **25 MB**. Retro Atlas accepts a larger package through a public GitHub Release; a free GitHub account is sufficient, and you do not need write access to this repository.

1. Create a **public repository** in your own GitHub account, or use one you already own. Add a README when creating a new repository so it has a branch to release.
2. Open that repository’s **Releases** section, choose **Create a new release**, and create a simple version tag such as `v1.0`.
3. Attach the complete ZIP under the release’s assets and publish the release. Give the asset a simple filename such as `guide.zip`.
4. Under **Assets**, right-click the ZIP and copy its link address. It should look like `https://github.com/your-name/game-guide/releases/download/v1.0/guide.zip`.
5. Paste that exact link into **Large guide ZIP link** on the Retro Atlas submission form. Leave **Guide ZIP** and **Attachment fallback** empty.

Use a concrete version tag and filename made from letters, digits, hyphens, underscores or single dots. Spaces, encoded characters, double dots, slash-containing tags and a `latest` tag are not accepted. The ZIP must be publicly downloadable from a published release, not a draft. Ordinary repository pages, generated source-code archives, private assets and other file-hosting services are not accepted.

The website’s optional file picker checks only your local ZIP’s header and size. It does not upload it, attach it to the issue, or verify that it matches the Release link. Upload the same final ZIP yourself before submitting. A smaller ZIP can also use the Release route.

After approval, your guide gets a credited, download-only library card. If you submit a public versioned GitHub Release ZIP, the card links to that exact asset in your repository. Keep it available and unchanged; publish a new version and resubmit for updates. If you submit an issue attachment instead, Retro Atlas keeps the verified ZIP in its own GitHub Release. Neither option adds a hosted reader.

See GitHub’s [attachment limits](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/attaching-files) and [release creation instructions](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository).

## Package format

Upload a normal `.zip` containing one complete, self-contained UTF-8 HTML guide at the ZIP root. Embed its JavaScript, CSS, artwork, fonts, maps and audio inside that HTML. There is no build or installation step.

| File | Requirement |
| --- | --- |
| `index.html` or another simple `.html`/`.htm` filename | Required; exactly one HTML document |
| `cover.png`, `cover.jpg`, `cover.jpeg` or `cover.webp` | Optional; one image, up to 5 MiB (5,242,880 bytes) |
| `README.md`, `README.txt`, `READ_ME.md`, `READ_ME.txt`, `credits.md` or `credits.txt` | Optional; up to two text files, under 100 KB each |

The maximum archive size is **250 MB compressed (250,000,000 bytes)**. The HTML can expand to **384 MiB (402,653,184 bytes)**, and all expanded files together may be up to **400 MiB (419,430,400 bytes)**. GitHub issue attachments remain limited to **25 MB**; use the Release route above for larger packages. Do not use folders, symbolic links, password protection or unusually high compression.

If a guide exceeds the 250 MB package limit, discuss its packaging with the curator before submitting. Keep its useful maps, audio and content intact while agreeing a suitable approach.

The whole library also has a hosting-capacity limit. If there is not enough room for a valid package, approval pauses before publication so the curator can arrange space without removing useful content from your guide.

## What a useful guide contains

- The exact game, platform and edition, with meaningful differences explained.
- Original explanations for the main route, optional areas, secrets and collectibles.
- Useful maps and an interface that remains readable on desktop and mobile.
- Interactive checklists or progress tracking where they help the player.
- Clearly separated music and sound-effect controls if audio is included.
- Author credits, useful references, and permission to distribute included assets.
- Honest descriptions of unfinished content or unverified secrets.

Do not include game ROMs, installers, executable downloads, advertisements, trackers or secrets. Copyrighted music and artwork need appropriate permission; a source credit alone does not grant redistribution rights.

## Reviewing and revising

The automated report is a package check, not an editorial endorsement or a guarantee of script safety. It does not run the guide. The owner also checks accuracy, usefulness, presentation and permissions.

If changes are requested, edit the original issue and replace its ZIP attachment or Release link. For a Release update, publish a new version tag and link to that ZIP. Saving the issue triggers another check. A new package, link or changed catalogue detail creates a new review fingerprint, so an older approval cannot publish a changed submission.

Published guides retain the supplied author credit. A revised edition should be submitted as a new issue, with its relationship to the earlier edition explained in the description. Submission commands do not silently replace a previously accepted guide.

## Contribute through a pull request

Code improvements and experienced contributors can use a pull request. Explain the problem, the change and how it was checked. A pull request does not publish itself; the owner must review and merge it.

For community guides, use the submission workflow so the site publishes only a reviewed card and download link. Do not add untrusted `.html` files as directly executable public pages.
