# Reviewing community guides

**Only `copperfieldmedia` can approve, decline or change the review status through the moderation commands.** A public button or a contributor's comment cannot grant publishing permission.

## Normal review

1. Open the website's review queue or the repository's [guide submissions](https://github.com/copperfieldmedia/Retro-Atlas/issues?q=is%3Aissue+label%3Aguide-submission).
2. Read the contributor's details, asset permissions and the automated review report.
3. Download and inspect the exact ZIP. Read the HTML as source first. For interactive testing, use an isolated preview that prevents the submitted page from accessing the library's origin; do not open unknown HTML as a trusted library page.
4. Check the walkthrough, edition, sources, completeness, maps, progress controls, audio switches and mobile layout.
5. To accept it, copy the full `/approve …` command from the latest bot report into a **new comment** on that issue. To request changes, leave feedback and post `/changes-requested`. To decline, post `/decline`.

The hash after `/approve` is deliberate: it identifies the exact archive bytes, attachment URL and catalogue details you reviewed. The action downloads and checks them again before publishing. If anything changed, the old command is refused. Wait for the updated report and review the revision.

## What acceptance does

Acceptance adds an inert text copy of the HTML, the original ZIP, an optional cover and a catalogue entry. Author credit stays attached. The action commits these files to `main` and invokes the Pages deployment directly. The issue closes as approved; GitHub Actions shows the deployment result.

Before creating any files or commit, approval also checks the library's remaining hosting capacity against the **current remote catalogue**. It reserves a conservative **670 MB** for the six original companions, their offline downloads and the website, then adds the existing and proposed community HTML, ZIP and cover sizes. Approval stops above **945 MB**, leaving 5 MB below the build's 950 MB guard for catalogue and metadata growth. A capacity refusal leaves the submission unpublished; free or move content before trying again.

The action does not depend on a second workflow being triggered by the bot's commit. This matters because commits made with GitHub's workflow token do not normally trigger another push workflow.

Publication can take a little time after the approval comment. If GitHub Pages deployment fails, the approved commit remains in the repository: fix the deployment problem and rerun **Deploy Retro Atlas**. You do not need to approve the same package again.

## Status meanings

| Status | Meaning |
| --- | --- |
| `pending` | Package checks passed; the owner's review is still needed |
| `changes-requested` | Package validation failed or the owner requested a revision |
| `approved` | The owner approved the exact package and it was committed for deployment |
| `rejected` | The owner declined and closed the submission |

All submissions also carry `guide-submission`. Other issue labels are preserved.

## Controls built into the workflow

- The workflow checks the repository and owner identity, then independently reads the moderation comment from GitHub before accepting its command.
- Submitted HTML is never executed during intake, approval or the site build.
- ZIP size, expanded size, compression ratio, file count, paths, duplicate names, special files and allowed file types are checked.
- Downloads begin only at GitHub issue attachment URLs. Every redirect is restricted to known GitHub file-storage hosts. The API token is never sent to attachment downloads.
- Approval fingerprints bind the exact ZIP and metadata. Editing the issue after review invalidates the older fingerprint.
- Publication writes community HTML as `guide.txt`, never as a directly executable `.html` page. The website's reader must keep it in a sandbox without same-origin access.
- A non-force Git update prevents a concurrent publication from overwriting another change. If two approvals collide, rerun the failed approval after confirming its report is still current.
- Existing community entries cannot be replaced by approving the same issue again.

These controls reduce common upload and publication risks. They do not establish the legal permission, quality or correctness of a guide. The isolated reader and human review are still necessary.

## Setup and maintenance

The repository must have Issues and GitHub Actions enabled. In **Settings → Pages → Build and deployment**, select **GitHub Actions**. This workflow uses the built-in `GITHUB_TOKEN`; there is no personal access token, third-party form account or paid upload service to configure. The workflow declares only the contents, issues, Pages and identity-token permissions required by each job.

The first valid submission creates the moderation labels if they do not exist. The issue form's labels may therefore be absent until that first check runs; the `[Guide]` title also identifies the submission.

If the repository moves to a different owner or name, update the explicit repository/owner constants in `scripts/submissions.py`, the workflow guards and links, and the site configuration together. Access is intentionally not broadened automatically.

When replacing the original collection, adding more original guides, or substantially expanding the website, reassess `BASE_COLLECTION_BYTES` in `scripts/submissions.py` against the built site's actual size. Its 670 MB allowance is intentionally conservative for the initial six-guide collection. Community entries record `hostedBytes`, `sizeBytes` and `coverBytes`; older entries without those fields reserve the maximum permitted sizes instead of being treated as empty. Do not lower size metadata without verifying the corresponding deployed files.

For deleting a published guide, changing an accepted author's credit, or replacing an edition, make a reviewed repository change. `/decline` and `/changes-requested` do not remove previously published content.

Run the meaningful offline checks with:

```sh
python3 -m unittest discover -s scripts -p 'test_submissions.py' -v
```

They cover forged approvals, changed metadata/archive fingerprints, stale issues, ZIP traversal and compression bombs, unsupported downloads, inert publication paths and preservation of the existing catalogue. No test issue is posted to the public repository.

## References

- [GitHub issue form schema and file uploads](https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema)
- [GitHub attachment visibility and limits](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/attaching-files)
- [Configuring the GitHub Pages publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
- [GitHub workflow token behaviour](https://docs.github.com/en/actions/concepts/security/github_token)
