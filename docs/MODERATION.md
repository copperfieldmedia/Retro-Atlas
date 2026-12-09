# Reviewing community guides

**Only `copperfieldmedia` can approve, decline or change the review status through the moderation commands.** A public button or a contributor's comment cannot grant publishing permission.

## Normal review

1. Open the website's review queue or the repository's [guide submissions](https://github.com/copperfieldmedia/Retro-Atlas/issues?q=is%3Aissue+label%3Aguide-submission).
2. Read the contributor's details, asset permissions and the automated review report.
3. Download and inspect the exact ZIP. Read the HTML as source first. For interactive testing, use an isolated preview that prevents the submitted page from accessing the library's origin; do not open unknown HTML as a trusted library page.
4. Check the walkthrough, edition, sources, completeness, maps, progress controls, audio switches and mobile layout.
5. To accept it, copy the full `/approve …` command from the latest bot report into a **new comment** on that issue. To request changes, leave feedback and post `/changes-requested`. To decline, post `/decline`.

The hash after `/approve` is deliberate: it identifies the exact archive bytes, attachment or Release URL and catalogue details you reviewed. The action downloads and checks them again before publishing. If anything changed, the old command is refused. Wait for the updated report and review the revision.

## What acceptance does

Approval publishes a credited download-only card and optional cover. Version-specific contributor Release ZIPs are linked directly after exact-package review; other submissions (issue attachments) retain a verified copy in a fingerprint-specific Retro Atlas Release. Both record the reviewed ZIP size and SHA-256. A contributor may later remove or replace their external asset; check the reviewed digest and require a new version for updates.

The Pages build does not fetch or publish community readers. It publishes the card and cover only. The issue closes as approved; GitHub Actions shows the deployment result.

Uploads are staged before the last issue checks, and existing assets are reused only when their checksum and size match. A failed or interrupted publication may leave a draft or a previously approved asset without a catalogue entry; it does not add an unreviewed guide to the library. Resolve the failure and rerun the owner’s decision without replacing existing release assets.

Approval estimates Pages usage from the current catalogue: a conservative shared-site and card-art reserve, the configured owner showcase readers, and community cards and covers. It does not add the community ZIP or expanded guide HTML to Pages usage. Approval stops above 945 MB; the final build still enforces 950 MB.

The action does not depend on a second workflow being triggered by the bot's commit. This matters because commits made with GitHub's workflow token do not normally trigger another push workflow.

Publication can take a little time after the approval comment. If GitHub Pages deployment fails, the approved commit remains in the repository: fix the deployment problem and rerun **Publish Retro Atlas**. You do not need to approve the same package again.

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
- ZIP size (250 MB), HTML size (384 MiB), total expanded size (400 MiB), compression ratio, file count, paths, duplicate names, special files and allowed file types are checked.
- Submission downloads begin only at exact GitHub issue attachment URLs or version-specific GitHub Release ZIP asset URLs. Every redirect is restricted to known GitHub file-storage hosts. The API token is never sent to contributor downloads or storage redirects.
- Approval fingerprints bind the exact ZIP and metadata. Editing the issue after review invalidates the older fingerprint.
- Community HTML is never written to the public Pages build. For review, the local preview keeps it in an isolated browser sandbox. Large local previews accept the same 384 MiB HTML limit.
- A non-force Git update prevents a concurrent publication from overwriting another change. If two approvals collide, rerun the failed approval after confirming its report is still current.
- Existing community entries cannot be replaced by approving the same issue again.

These controls reduce common upload and publication risks. They do not establish the legal permission, quality or correctness of a guide. The isolated reader and human review are still necessary.

## Setup and maintenance

The repository must have Issues and GitHub Actions enabled. In **Settings → Pages → Build and deployment**, select **GitHub Actions**. This workflow uses the built-in `GITHUB_TOKEN`; there is no personal access token, third-party form account or paid upload service to configure. The workflow declares only the contents, issues, Pages and identity-token permissions required by each job.

The first valid submission creates the moderation labels if they do not exist. The issue form's labels may therefore be absent until that first check runs; the `[Guide]` title also identifies the submission.

If the repository moves to a different owner or name, update the explicit repository/owner constants in `scripts/submissions.py`, the workflow guards and links, and the site configuration together. Access is intentionally not broadened automatically.

Reassess the shared reserve and declared showcase budgets when changing the showcase selection or expanding the site. The actual build is the final size check. Keeping a guide in the catalogue does not require hosting its reader files.

For deleting a published guide, changing an accepted author's credit, or replacing an edition, make a reviewed repository change. `/decline` and `/changes-requested` do not remove previously published content.

Run the meaningful offline checks with:

```sh
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

They cover forged approvals, changed metadata/archive fingerprints, stale issues, ZIP traversal and compression bombs, unsupported downloads, inert publication paths and preservation of the existing catalogue. No test issue is posted to the public repository.

## References

- [GitHub issue form schema and file uploads](https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema)
- [GitHub attachment visibility and limits](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/attaching-files)
- [GitHub Releases storage and asset limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)
- [GitHub Pages size and usage limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)
- [Configuring the GitHub Pages publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
- [GitHub workflow token behaviour](https://docs.github.com/en/actions/concepts/security/github_token)
