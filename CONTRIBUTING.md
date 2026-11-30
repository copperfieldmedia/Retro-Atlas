# Share a guide with Retro Atlas

Retro Atlas is a collection of interactive companions for classic video games. Guides are free to explore. The repository owner, **copperfieldmedia**, decides which submissions enter the published catalogue.

## Create a guide with your own AI

Use the [Create with AI workbench](https://copperfieldmedia.github.io/Retro-Atlas/create.html) to enter your game and exact platform, then copy or download the **complete 12-section creation brief**. It covers research, walkthroughs, secrets, lore, interactive maps, progress, visuals, audio, accessibility and verification. You can download an existing companion from the workbench and attach its actual HTML/ZIP as a design reference for your AI.

The [original brief](https://copperfieldmedia.github.io/Retro-Atlas/downloads/retro-atlas-ai-guide-brief.txt) preserves the supplied wording. Personalised prompts fill in its opening fields and add a separately labelled Retro Atlas submission appendix. Use permitted assets and verify the finished guide yourself; the brief sets a quality standard, and model capabilities can vary. If a finished guide exceeds the upload limit, discuss packaging with the curator rather than silently reducing its useful content.

### Which AI level is suitable?

For a complete first build, our practical recommendation is the **strongest reasoning and coding model available to you**, with **high or extended thinking** where offered. Choose a workspace that can inspect research sources and your reference HTML/ZIP, create and run code, prepare media, export real files and open a browser to test them. A model name or paid subscription alone does not establish that those tools are available.

Fast or mini modes are useful for small, well-defined fixes. Free or basic access can still contribute through staged work, with you providing missing sources, assets or manual tests. Use one researched chapter as a capability check: a useful map, independent music/SFX controls, saved progress after a reload, and a successful backup export/import. Review that chapter before extending the same standard through the full game.

Expect research, implementation and review passes, potentially across several sessions. Keep the working files and coverage ledger so the work can continue. There is no fixed time, token allowance or price that guarantees an accepted guide. The AI should state which checks it actually performed and identify any remaining gaps. The [workbench's AI readiness section](https://copperfieldmedia.github.io/Retro-Atlas/create.html#ai-readiness) includes links to official provider documentation for checking your tools.

## Submit without editing code

1. Test your exported HTML offline and in the [local guide preview](https://copperfieldmedia.github.io/Retro-Atlas/play.html?preview=1). Select the HTML extracted from your final ZIP; the preview stays on your device.
2. Open the website's **Submit a guide** page and enter the game, platform, author credit and description.
3. Continue to GitHub and sign in to your GitHub account. Your details will be prefilled.
4. Attach your ZIP in **Guide ZIP**, or drag it into **Attachment fallback** if the upload control is unavailable. Wait for the upload to finish.
5. Read and tick the three confirmations, then submit the issue.
6. Follow the review in that issue. A bot checks the package structure; the owner reviews its content and decides whether to publish it or request changes.

You can also go straight to [the guide submission form](https://github.com/copperfieldmedia/Retro-Atlas/issues/new?template=submit-guide.yml).

**Submissions, author names and uploaded files are public.** Pending guides do not appear in the published guide catalogue, but their issue attachments can be downloaded by others. Do not include an email address, private information or credentials.

## Package format

Upload a normal `.zip` containing one complete, self-contained UTF-8 HTML guide at the ZIP root. Embed its JavaScript, CSS, artwork, fonts, maps and audio inside that HTML. There is no build or installation step.

| File | Requirement |
| --- | --- |
| `index.html` or another simple `.html`/`.htm` filename | Required; exactly one HTML document |
| `cover.png`, `cover.jpg`, `cover.jpeg` or `cover.webp` | Optional; one image, up to 5 MiB (5,242,880 bytes) |
| `README.md`, `README.txt`, `credits.md` or `credits.txt` | Optional; up to two text files, under 100 KB each |

Keep the archive under **25 MB compressed**. The HTML can expand to **96 MiB**, and all expanded files together must stay under **100 MiB**. Do not use folders, symbolic links, password protection or unusually high compression. A large guide that exceeds these limits needs a separately agreed packaging approach; posting an external file-hosting link will not bypass the limits.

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

If changes are requested, edit the original issue and replace its ZIP attachment. The report updates automatically. A new package or changed catalogue detail creates a new review fingerprint, so an older approval cannot publish a changed submission.

Published guides retain the supplied author credit. A revised edition should be submitted as a new issue, with its relationship to the earlier edition explained in the description. Submission commands do not silently replace a previously accepted guide.

## Contribute through a pull request

Code improvements and experienced contributors can use a pull request. Explain the problem, the change and how it was checked. A pull request does not publish itself; the owner must review and merge it.

For community HTML, use the submission workflow so the guide is stored and served through the isolated reader. Do not add untrusted `.html` files as directly executable public pages.
