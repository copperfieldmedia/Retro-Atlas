#!/usr/bin/env python3
"""Review ZIP submissions as data, and publish only owner-approved fingerprints.

Submitted HTML is never executed here. Community catalogue cards link to
the approved offline edition instead of publishing a browser reader.
Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import stat
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from release_assets import ReleaseAPI, ReleaseError, stage_archive, publish_release

REPOSITORY = "copperfieldmedia/Retro-Atlas"
OWNER = "copperfieldmedia"
MAX_ZIP = 250_000_000
MAX_HTML = 384 * 1024 * 1024
MAX_TOTAL = 400 * 1024 * 1024
MAX_COVER = 5 * 1024 * 1024
MAX_RATIO = 250
# Entries without archive metadata predate release-backed community downloads.
LEGACY_MAX_HTML = 96 * 1024 * 1024
LEGACY_MAX_ZIP = 25_000_000
# Conservative allowance for the seven owner-created browser companions and library
# UI. Offline ZIPs are served from owned Releases, outside the Pages build.
# Reassess this when replacing/adding original content.
# Keep 5 MB below build_site.py's 950 MB guard for catalogue/metadata growth.
BASE_COLLECTION_BYTES = 390_000_000
MAX_APPROVAL_SITE_BYTES = 945_000_000
RELEASE_PATH = re.compile(
    r"/[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9._-]{0,99}"
    r"/releases/download/[A-Za-z0-9][A-Za-z0-9._-]{0,119}"
    r"/[A-Za-z0-9][A-Za-z0-9._-]{0,160}\.zip", re.IGNORECASE,
)
REPORT_MARKER = "<!-- retro-atlas-submission-review:v1 -->"
STATE_LABELS = {"pending", "approved", "rejected", "changes-requested"}
LABELS = {
    "guide-submission": ("7057ff", "Community guide submitted for editorial review"),
    "pending": ("d4a42c", "Waiting for the owner's review"),
    "approved": ("28885f", "Approved and published in the catalogue"),
    "rejected": ("c94355", "Declined by the owner"),
    "changes-requested": ("c9732f", "A revision is needed before another review"),
}
HEADINGS = {
    "Game title": "title",
    "Platform": "platform",
    "Genre": "genre",
    "Author / display name": "author",
    "Short description": "description",
    "Edition": "edition",
    "Guide ZIP": "upload",
    "Attachment fallback": "fallback",
    "Large guide ZIP link": "release",
    "Content and permissions": "confirmations",
}
PLATFORMS = {
    "Nintendo 64", "SNES", "Mega Drive / Genesis", "NES", "Game Boy / Game Boy Color",
    "Game Boy Advance", "PlayStation", "PlayStation 2", "Dreamcast", "PC", "Other",
}
CONFIRMATIONS = (
    "I have permission to share the guide and its included artwork, audio and other assets.",
    "The ZIP contains one self-contained HTML guide and no executable installers or game ROMs.",
    "I understand this submission and its uploaded file are public, and the guide is published only after approval.",
)


class SubmissionError(ValueError):
    """A safe, user-readable validation failure."""


@dataclass(frozen=True)
class Submission:
    metadata: dict[str, str]
    url: str


@dataclass(frozen=True)
class Package:
    html: bytes
    html_name: str
    cover: bytes | None
    cover_suffix: str | None
    archive: bytes


def clean_text(value: str, field: str, minimum: int, maximum: int) -> str:
    value = value.strip()
    if value in {"_No response_", "No response"}:
        value = ""
    if any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise SubmissionError(f"{field} contains unsupported control characters.")
    if any(char in value for char in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"):
        raise SubmissionError(f"{field} contains unsupported directional controls.")
    value = " ".join(value.split())
    if not minimum <= len(value) <= maximum:
        raise SubmissionError(f"{field} must contain {minimum}–{maximum} characters.")
    return value


def parse_submission(body: str) -> Submission:
    if not isinstance(body, str) or len(body) > 30_000:
        raise SubmissionError("The submission form is missing or too long.")
    matches = list(re.finditer(r"^### ([^\r\n]+)\r?$", body, re.MULTILINE))
    sections: dict[str, str] = {}
    for pos, match in enumerate(matches):
        title = match.group(1).strip()
        key = HEADINGS.get(title)
        if key is None:
            raise SubmissionError("Please use the guide submission form without adding section headings.")
        if key in sections:
            raise SubmissionError(f"The form contains a duplicate {title} section.")
        end = matches[pos + 1].start() if pos + 1 < len(matches) else len(body)
        sections[key] = body[match.end():end].strip()
    metadata = {
        "title": clean_text(sections.get("title", ""), "Game title", 2, 120),
        "platform": clean_text(sections.get("platform", ""), "Platform", 2, 60),
        "genre": clean_text(sections.get("genre", ""), "Genre", 2, 60),
        "author": clean_text(sections.get("author", ""), "Author", 1, 80),
        "description": clean_text(sections.get("description", ""), "Description", 20, 1000),
        "edition": clean_text(sections.get("edition", "") or "Community edition", "Edition", 0, 80) or "Community edition",
    }
    if metadata["platform"] not in PLATFORMS:
        raise SubmissionError("Choose a platform from the submission form.")
    confirmations = sections.get("confirmations", "")
    for statement in CONFIRMATIONS:
        if not re.search(r"^\s*- \[[xX]\] " + re.escape(statement) + r"\s*$", confirmations, re.MULTILINE):
            raise SubmissionError("Please tick all three content and permissions confirmations.")
    attachment_text = "\n".join(sections.get(field, "") for field in ("upload", "fallback", "release"))
    urls = re.findall(r"https://[^\s<>\]\)\"']+", attachment_text)
    urls = list(dict.fromkeys(urls))
    if len(urls) != 1:
        raise SubmissionError("Provide exactly one ZIP: an issue attachment or a direct GitHub Release ZIP link.")
    validate_attachment_url(urls[0])
    return Submission(metadata, urls[0])


def validate_attachment_url(url: str) -> None:
    """Accept an issue upload or a concrete public GitHub Release ZIP asset."""
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError as exc:
        raise SubmissionError("The ZIP link is not a valid GitHub URL.") from exc
    if (parsed.scheme != "https" or parsed.netloc != "github.com" or
            parsed.query or parsed.fragment or parsed.username or parsed.password):
        raise SubmissionError("Use a GitHub issue attachment or a direct HTTPS GitHub Release ZIP link, without query strings or fragments.")
    if re.fullmatch(r"/user-attachments/files/[0-9]+/[A-Za-z0-9][A-Za-z0-9._-]{0,160}\.zip", parsed.path, re.IGNORECASE):
        return
    if (RELEASE_PATH.fullmatch(parsed.path) and
            all(".." not in part for part in parsed.path.split("/")) and
            parsed.path.split("/")[5].lower() != "latest"):
        return
    raise SubmissionError("The ZIP must be a GitHub issue attachment or a versioned Release asset such as https://github.com/your-name/your-guide/releases/download/v1.0/guide.zip. Use simple names without spaces, encoded characters or '..'; latest-release links are not accepted.")


def is_versioned_release(url: str) -> bool:
    if not isinstance(url, str):
        return False
    try:
        validate_attachment_url(url)
    except SubmissionError:
        return False
    return bool(RELEASE_PATH.fullmatch(urllib.parse.urlsplit(url).path))


def validate_download_destination(url: str) -> None:
    try:
        parsed = urllib.parse.urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise SubmissionError("The ZIP redirected to an unsupported destination.") from exc
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.fragment or port not in {None, 443}:
        raise SubmissionError("The attachment redirected to an unsupported destination.")
    host = parsed.hostname or ""
    allowed = host in {"github.com", "objects.githubusercontent.com", "user-images.githubusercontent.com", "release-assets.githubusercontent.com"}
    allowed = allowed or bool(re.fullmatch(r"github-production-(?:repository-file|user-asset|release-asset)-[a-z0-9]+\.s3\.amazonaws\.com", host))
    if not allowed:
        raise SubmissionError("The attachment redirected outside GitHub's file storage.")
    if host == "github.com":
        validate_attachment_url(url)


class AttachmentRedirectHandler(urllib.request.HTTPRedirectHandler):
    max_redirections = 4
    max_repeats = 2

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_download_destination(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_attachment(url: str) -> bytes:
    validate_attachment_url(url)
    opener = urllib.request.build_opener(AttachmentRedirectHandler())
    request = urllib.request.Request(url, headers={"User-Agent": "RetroAtlasSubmissionReview/1.0", "Accept": "application/octet-stream"})
    # No GitHub API token is ever sent to an attachment or redirect target.
    started = time.monotonic()
    try:
        with opener.open(request, timeout=30) as response:
            validate_download_destination(response.url)
            length = response.headers.get("Content-Length")
            if length and int(length) > MAX_ZIP:
                raise SubmissionError("The compressed ZIP is larger than 250 MB.")
            chunks, size = [], 0
            while True:
                chunk = response.read(min(128 * 1024, MAX_ZIP + 1 - size))
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size > MAX_ZIP:
                    raise SubmissionError("The compressed ZIP is larger than 250 MB.")
                if time.monotonic() - started > 300:
                    raise SubmissionError("The ZIP download timed out. Please try again later.")
            return b"".join(chunks)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        if isinstance(exc, SubmissionError):
            raise
        raise SubmissionError("GitHub could not download the ZIP. Check that its attachment or Release asset is public and resubmit.") from exc


def validate_cover(data: bytes, suffix: str) -> None:
    if not data or len(data) > MAX_COVER:
        raise SubmissionError("The optional cover must be non-empty and no larger than 5 MiB.")
    if suffix == ".png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33 or data[12:16] != b"IHDR":
            raise SubmissionError("The cover is not a valid PNG image.")
        width, height = struct.unpack(">II", data[16:24])
        if not 1 <= width <= 8192 or not 1 <= height <= 8192:
            raise SubmissionError("Cover image dimensions must be between 1 and 8192 pixels.")
    elif suffix in {".jpg", ".jpeg"}:
        if not data.startswith(b"\xff\xd8\xff") or not data.endswith(b"\xff\xd9"):
            raise SubmissionError("The cover is not a valid JPEG image.")
    elif suffix == ".webp":
        if len(data) < 20 or data[:4] != b"RIFF" or data[8:12] != b"WEBP" or struct.unpack("<I", data[4:8])[0] + 8 != len(data):
            raise SubmissionError("The cover is not a valid WebP image.")
    else:
        raise SubmissionError("The cover must be PNG, JPEG or WebP.")


def inspect_zip(archive: bytes) -> Package:
    if not archive or len(archive) > MAX_ZIP:
        raise SubmissionError("Provide a non-empty ZIP no larger than 250 MB.")
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            entries = zipped.infolist()
            if not 1 <= len(entries) <= 4:
                raise SubmissionError("The ZIP must contain one HTML file, an optional cover, and optional README/credits text.")
            seen, total, text_files = set(), 0, 0
            html, html_name, cover, cover_suffix = None, None, None, None
            for entry in entries:
                name = entry.filename
                if (entry.is_dir() or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,119}", name) or
                        ".." in name or name.endswith((".", " ")) or entry.orig_filename != name):
                    raise SubmissionError("Keep files at the ZIP root, with simple filenames and no folders or traversal paths.")
                key = name.casefold()
                if key in seen:
                    raise SubmissionError("The ZIP contains duplicate filenames.")
                seen.add(key)
                mode = (entry.external_attr >> 16) & 0xFFFF
                if mode and stat.S_IFMT(mode) not in {0, stat.S_IFREG}:
                    raise SubmissionError("Links and special files are not allowed in the ZIP.")
                if entry.flag_bits & 1:
                    raise SubmissionError("Password-protected ZIP files are not supported.")
                if entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                    raise SubmissionError("Use a standard ZIP with store or deflate compression.")
                total += entry.file_size
                if total > MAX_TOTAL or entry.file_size > MAX_HTML:
                    raise SubmissionError("The expanded ZIP is too large: HTML limit 384 MiB, total limit 400 MiB.")
                if entry.file_size > max(1, entry.compress_size) * MAX_RATIO:
                    raise SubmissionError("The ZIP's compression ratio is unusually high.")
                suffix = Path(name).suffix.casefold()
                if suffix in {".html", ".htm"}:
                    if html is not None:
                        raise SubmissionError("Include exactly one self-contained HTML guide.")
                    data = zipped.read(entry)
                    if len(data) != entry.file_size:
                        raise SubmissionError("The ZIP's recorded and actual file sizes disagree.")
                    try:
                        text = data.decode("utf-8-sig")
                    except UnicodeDecodeError as exc:
                        raise SubmissionError("Save the HTML guide using UTF-8 text encoding.") from exc
                    if "\x00" in text or not re.search(r"<html(?:\s|>)", text, re.IGNORECASE):
                        raise SubmissionError("The HTML file must be a complete UTF-8 HTML document.")
                    html, html_name = data, name
                elif key in {"cover.png", "cover.jpg", "cover.jpeg", "cover.webp"}:
                    if cover is not None or entry.file_size > MAX_COVER:
                        raise SubmissionError("Include at most one cover image, no larger than 5 MiB.")
                    cover = zipped.read(entry)
                    cover_suffix = suffix
                    validate_cover(cover, suffix)
                elif key in {"readme.md", "readme.txt", "read_me.md", "read_me.txt", "credits.txt", "credits.md"}:
                    text_files += 1
                    if text_files > 2:
                        raise SubmissionError("Include at most two README/credits text files.")
                    if entry.file_size > 100_000:
                        raise SubmissionError("README and credits files must be smaller than 100 KB.")
                    zipped.read(entry).decode("utf-8-sig")
                else:
                    raise SubmissionError("Only one HTML, optional cover.png/jpg/webp, and optional README/credits text are accepted. Embed other assets inside the HTML.")
            if html is None:
                raise SubmissionError("The ZIP does not contain an HTML guide.")
            return Package(html, html_name, cover, cover_suffix, archive)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, UnicodeDecodeError, RuntimeError, NotImplementedError,
            zlib.error, EOFError, struct.error) as exc:
        raise SubmissionError("The ZIP is damaged, unsupported or contains invalid text.") from exc


def fingerprint(submission: Submission, archive: bytes) -> str:
    # Bind metadata AND exact bytes, not just the changeable issue title or URL.
    payload = {
        "format": "retro-atlas-submission-v1",
        "metadata": submission.metadata,
        "archive_sha256": hashlib.sha256(archive).hexdigest(),
        "attachment_url": submission.url,
    }
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def is_submission(issue: dict) -> bool:
    return not issue.get("pull_request") and (str(issue.get("title", "")).startswith("[Guide]") or
        any(label.get("name") == "guide-submission" for label in issue.get("labels", [])))


def authorize_comment(event: dict, current_comment: dict) -> tuple[str, str | None]:
    if event.get("action") != "created" or event.get("issue", {}).get("pull_request"):
        raise SubmissionError("Only a new owner comment on a guide issue can publish a guide.")
    if event.get("repository", {}).get("full_name") != REPOSITORY:
        raise SubmissionError("This workflow only publishes to the configured Retro Atlas repository.")
    original = event.get("comment", {})
    for identity in (event.get("sender", {}), original.get("user", {}), current_comment.get("user", {})):
        if identity.get("login") != OWNER or identity.get("type") != "User":
            raise SubmissionError("Only the repository owner may approve or decline a submission.")
    if original.get("id") != current_comment.get("id") or original.get("body") != current_comment.get("body"):
        raise SubmissionError("The moderation comment changed. Post a new approval comment.")
    body = current_comment.get("body", "").strip()
    match = re.fullmatch(r"/approve ([a-f0-9]{64})", body)
    if match:
        return "approve", match.group(1)
    if body == "/decline":
        return "decline", None
    if body == "/changes-requested":
        return "changes-requested", None
    raise SubmissionError("Use the exact approval command shown in the review report, /decline, or /changes-requested.")


class GitHub(ReleaseAPI):
    def request(self, method: str, suffix: str, data=None, missing_ok=False):
        # Preserve the submission workflow's user-readable error path while
        # sharing the authenticated repository/release client.
        try:
            return super().request(method, suffix, data, missing_ok=missing_ok)
        except ReleaseError as exc:
            raise SubmissionError(str(exc)) from exc

    def ensure_labels(self):
        for name, (colour, description) in LABELS.items():
            existing = self.request("GET", "/labels/" + urllib.parse.quote(name), missing_ok=True)
            if existing is None:
                self.request("POST", "/labels", {"name": name, "color": colour, "description": description})

    def set_status(self, number: int, status: str):
        # Add/remove only our own state labels; preserve all unrelated labels.
        self.request("POST", f"/issues/{number}/labels", {"labels": ["guide-submission", status]})
        issue = self.request("GET", f"/issues/{number}")
        for label in issue.get("labels", []):
            if label.get("name") in STATE_LABELS - {status}:
                self.request("DELETE", f"/issues/{number}/labels/" + urllib.parse.quote(label["name"]))

    def comment(self, number: int, body: str):
        return self.request("POST", f"/issues/{number}/comments", {"body": body})

    def upsert_report(self, number: int, body: str):
        # Never modify an author-provided comment that imitates our report marker.
        for page in range(1, 6):
            comments = self.request("GET", f"/issues/{number}/comments?per_page=100&page={page}")
            for comment in comments:
                if (comment.get("user", {}).get("login") == "github-actions[bot]" and
                        comment.get("user", {}).get("type") == "Bot" and
                        str(comment.get("body", "")).startswith(REPORT_MARKER)):
                    self.request("PATCH", f"/issues/comments/{int(comment['id'])}", {"body": body})
                    return
            if len(comments) < 100:
                break
        self.comment(number, body)


def review_report(package: Package, digest: str) -> str:
    return (f"{REPORT_MARKER}\n## Ready for the owner's review\n\n"
        f"Package checks passed: one UTF-8 HTML guide, {len(package.archive) / 1_000_000:.2f} MB ZIP, "
        f"{len(package.html) / 1_000_000:.2f} MB HTML.\n\n"
        "The guide has **not** been published. These checks do not establish gameplay accuracy, asset permissions, "
        "or that every interaction works. Submitted scripts are never executed by this workflow.\n\n"
        "After reviewing this exact package, **copperfieldmedia** can publish it by posting:\n\n"
        f"```text\n/approve {digest}\n```\n\n"
        "The approval binds this ZIP and all catalogue details. Editing either requires a new review fingerprint. "
        "Use `/changes-requested` to ask for a revision, or `/decline` to close the submission.\n")


def load_catalogue(api: GitHub, head: str) -> dict:
    result = api.request("GET", "/contents/site/data/guides.json?ref=" + head)
    if result.get("encoding") != "base64":
        raise SubmissionError("The guide catalogue cannot be read safely.")
    catalogue = json.loads(base64.b64decode(result["content"]))
    if catalogue.get("version") != 1 or not isinstance(catalogue.get("guides"), list):
        raise SubmissionError("The guide catalogue format is not supported.")
    return catalogue


def catalogue_entry(number: int, submission: Submission, package: Package, archive: dict) -> dict:
    return {
        "id": f"community-{number}",
        "title": submission.metadata["title"],
        "subtitle": "A community-made interactive companion",
        "platform": submission.metadata["platform"],
        "genre": submission.metadata["genre"],
        "description": submission.metadata["description"],
        "author": submission.metadata["author"],
        "cover": (f"guides/community/{number}/cover{package.cover_suffix}" if package.cover else "assets/community-cover.svg"),
        "entry": f"guides/community/{number}/guide.txt",
        "download": archive["url"],
        "archive": dict(archive),
        "htmlSha256": hashlib.sha256(package.html).hexdigest(),
        "edition": submission.metadata["edition"],
        "features": ["Interactive guide", "Offline download"],
        "sizeBytes": len(package.archive),
        "hostedBytes": len(package.html),
        "coverBytes": len(package.cover) if package.cover else 0,
        "community": True,
        "added": datetime.now(timezone.utc).date().isoformat(),
        "submission": f"https://github.com/{REPOSITORY}/issues/{number}",
    }


def check_publication_capacity(catalogue: dict, package: Package) -> int:
    """Estimate from the current remote catalogue without downloading assets."""
    def recorded_size(guide: dict, field: str, fallback: int) -> int:
        value = guide.get(field, fallback)
        if type(value) is not int or value < 0:
            raise SubmissionError("An existing guide has invalid hosting-size metadata. Correct the catalogue before publishing another submission.")
        return value

    if 'onlineGuideIds' in catalogue:
        online = catalogue['onlineGuideIds']
        if not isinstance(online, list) or any(not isinstance(slug, str) for slug in online):
            raise SubmissionError('The published showcase selection is invalid.')
        selected = set(online)
        # The shared shell and owner card art use the existing conservative
        # reserve. Only selected owner readers contribute expanded guide bytes.
        projected = BASE_COLLECTION_BYTES
        for guide in catalogue['guides']:
            if guide.get('community') is True:
                default_cover = 0 if guide.get('cover') == 'assets/community-cover.svg' else MAX_COVER
                projected += recorded_size(guide, 'coverBytes', default_cover) + 4096
            elif guide.get('id') in selected:
                projected += recorded_size(guide, 'hostedBytes', MAX_HTML)
        projected += (len(package.cover) if package.cover else 0) + 4096
        if projected > MAX_APPROVAL_SITE_BYTES:
            raise SubmissionError(
                f'This card would exceed the library hosting capacity estimate ({projected / 1_000_000:.1f} MB). '
                'No files or catalogue changes have been committed.')
        return projected

    projected = BASE_COLLECTION_BYTES
    for guide in catalogue["guides"]:
        # Owner Release editions add hosted media; reserve their full declared
        # budget. The baseline still includes the old Ocarina, conservatively.
        if guide.get("ownerArchive") is not None and guide.get("community") is False:
            projected += recorded_size(guide, "hostedBytes", MAX_HTML)
            continue
        if not guide.get("community") and not str(guide.get("id", "")).startswith("community-"):
            continue
        # Older community entries may predate these explicit accounting fields.
        # Reserve the full permitted size rather than assuming missing means 0.
        archived = guide.get("archive")
        if archived is not None:
            if (not isinstance(archived, dict) or archived.get("url") != guide.get("download") or
                    not isinstance(archived.get("url"), str) or
                    not archived["url"].startswith(f"https://github.com/{REPOSITORY}/releases/download/") or
                    not isinstance(archived.get("sha256"), str) or
                    not re.fullmatch(r"[a-f0-9]{64}", archived["sha256"]) or
                    type(archived.get("sizeBytes")) is not int or archived["sizeBytes"] <= 0):
                raise SubmissionError("An existing guide has invalid archive metadata. Correct the catalogue before publishing another submission.")
            validate_attachment_url(archived["url"])
            projected += recorded_size(guide, "hostedBytes", MAX_HTML)
        else:
            # Legacy community editions kept their ZIP inside the Pages site.
            projected += recorded_size(guide, "hostedBytes", LEGACY_MAX_HTML)
            projected += recorded_size(guide, "sizeBytes", LEGACY_MAX_ZIP)
        default_cover = 0 if guide.get("cover") == "assets/community-cover.svg" else MAX_COVER
        projected += recorded_size(guide, "coverBytes", default_cover)
    projected += len(package.html) + (len(package.cover) if package.cover else 0)
    if projected > MAX_APPROVAL_SITE_BYTES:
        raise SubmissionError(
            f"This package would exceed the library's hosting capacity (conservative estimate {projected / 1_000_000:.1f} MB; "
            f"approval limit {MAX_APPROVAL_SITE_BYTES / 1_000_000:.0f} MB). The curator needs to free or move hosted content "
            "before approving it. No files or catalogue changes have been committed."
        )
    return projected


def require_current_submission(api: GitHub, number: int, submission: Submission) -> None:
    latest = api.request("GET", f"/issues/{number}")
    if latest.get("state") != "open" or parse_submission(latest.get("body", "")) != submission:
        raise SubmissionError("The submission changed or closed during review. Review the latest version and approve again.")


def publish(api: GitHub, number: int, submission: Submission, package: Package, expected: str) -> str:
    if fingerprint(submission, package.archive) != expected:
        raise SubmissionError("The ZIP or catalogue details have changed since this approval fingerprint. Review the updated report and post its new command.")
    # Re-read after download and before creating a commit. Never publish stale
    # metadata if a contributor edits the issue while an approval is running.
    require_current_submission(api, number, submission)
    head = api.request("GET", "/git/ref/heads/main")["object"]["sha"]
    commit = api.request("GET", "/git/commits/" + head)
    catalogue = load_catalogue(api, head)
    if any(guide.get("id") == f"community-{number}" for guide in catalogue["guides"]):
        raise SubmissionError("This submission is already published. Submit a new issue for a revised edition.")
    check_publication_capacity(catalogue, package)
    cards_only = 'onlineGuideIds' in catalogue
    contributor_release = cards_only and is_versioned_release(submission.url)
    staged = None
    if contributor_release:
        # The exact versioned URL and reviewed bytes are bound by the fingerprint.
        # Approval never asks the contributor host to change or copy the asset.
        archive = {'url': submission.url, 'sizeBytes': len(package.archive),
                   'sha256': hashlib.sha256(package.archive).hexdigest()}
    else:
        # Issue attachments retain an exact checked copy in our Release assets.
        try:
            staged = stage_archive(
                api, tag=f"community-{number}-{expected}", name="guide.zip",
                data=package.archive, title=f"Owner-approved Retro Atlas submission #{number}: {submission.metadata['title']}",
                body=f"Owner-approved Retro Atlas submission #{number}.\n\nReview fingerprint: `{expected}`.\n",
            )
            archive = staged['archive']
        except ReleaseError as exc:
            raise SubmissionError(str(exc)) from exc
    require_current_submission(api, number, submission)
    record = catalogue_entry(number, submission, package, archive)
    if cards_only:
        record.pop('entry')
        record['hostedBytes'] = 0
    if contributor_release:
        record['downloadSource'] = 'contributor'
    catalogue['guides'].append(record)
    files = {
        "site/data/guides.json": (json.dumps(catalogue, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
    }
    if package.cover:
        files[f"site/guides/community/{number}/cover{package.cover_suffix}"] = package.cover
    tree_entries = []
    for path, content in files.items():
        blob = api.request("POST", "/git/blobs", {"content": base64.b64encode(content).decode("ascii"), "encoding": "base64"})
        tree_entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    tree = api.request("POST", "/git/trees", {"base_tree": commit["tree"]["sha"], "tree": tree_entries})
    new_commit = api.request("POST", "/git/commits", {
        "message": f"Publish owner-approved community guide #{number}\n\nReview fingerprint: {expected}",
        "tree": tree["sha"], "parents": [head],
    })
    # Revalidate after staging and metadata writes, before exposing the release.
    # Unreferenced Git objects and an unpublished draft never reach Pages.
    require_current_submission(api, number, submission)
    if staged:
        try:
            publish_release(api, staged["release_id"])
        except ReleaseError as exc:
            raise SubmissionError(str(exc)) from exc
    # A source issue can change while GitHub publishes the release. It may then
    # retain a mirror of already-public reviewed bytes, but no catalogue entry.
    require_current_submission(api, number, submission)
    # force=false rejects a concurrent branch advance; no existing work is lost.
    api.request("PATCH", "/git/refs/heads/main", {"sha": new_commit["sha"], "force": False})
    return new_commit["sha"]


def write_outputs(**values):
    destination = os.environ.get("GITHUB_OUTPUT")
    if destination:
        with open(destination, "a", encoding="utf-8") as output:
            for key, value in values.items():
                if not re.fullmatch(r"[a-z_]+", key) or "\n" in str(value):
                    raise SubmissionError("Invalid workflow output.")
                output.write(f"{key}={value}\n")


def intake(api: GitHub, event: dict):
    original = event.get("issue", {})
    if not is_submission(original):
        print("This is not a guide submission; no changes made.")
        return
    number = int(original["number"])
    api.ensure_labels()
    issue = api.request("GET", f"/issues/{number}")
    if issue.get("state") != "open" or any(label.get("name") == "approved" for label in issue.get("labels", [])):
        print("This issue is closed or already published; no review started.")
        return
    try:
        submission = parse_submission(issue.get("body", ""))
        package = inspect_zip(download_attachment(submission.url))
        digest = fingerprint(submission, package.archive)
        api.set_status(number, "pending")
        api.upsert_report(number, review_report(package, digest))
        print(f"Submission #{number} checked; waiting for owner approval.")
    except SubmissionError as exc:
        api.set_status(number, "changes-requested")
        api.upsert_report(number, REPORT_MARKER + "\n## A change is needed\n\n" + str(exc) +
            "\n\nEdit the issue with the corrected details or attachment. The review will run again automatically. Nothing has been published.")
        print(f"Submission #{number} requires changes: {exc}")


def moderate(api: GitHub, event: dict):
    original = event.get("issue", {})
    if not is_submission(original):
        raise SubmissionError("This is not a guide submission issue.")
    number = int(original["number"])
    current_comment = api.request("GET", f"/issues/comments/{int(event['comment']['id'])}")
    command, digest = authorize_comment(event, current_comment)
    api.ensure_labels()
    issue = api.request("GET", f"/issues/{number}")
    if any(label.get("name") == "approved" for label in issue.get("labels", [])):
        raise SubmissionError("This guide is already published. These submission commands do not unpublish or replace an existing guide.")
    if issue.get("state") != "open":
        raise SubmissionError("Reopen the submission before moderating it.")
    if command == "decline":
        api.set_status(number, "rejected")
        api.request("PATCH", f"/issues/{number}", {"state": "closed", "state_reason": "not_planned"})
        api.comment(number, "This guide submission was declined by the owner and has not been added to the catalogue.")
        return
    if command == "changes-requested":
        api.set_status(number, "changes-requested")
        api.comment(number, "The owner has requested a revision. Please update this issue and its ZIP as discussed; it will be checked again automatically.")
        return
    submission = parse_submission(issue.get("body", ""))
    package = inspect_zip(download_attachment(submission.url))
    commit = publish(api, number, submission, package, digest)
    # Ensure deploy still runs if a nonessential issue annotation fails after
    # the content commit. Output only nonsecret status and immutable commit SHA.
    write_outputs(published="true", commit=commit, issue=number)
    print(f"Approved content committed as {commit}; the Pages deployment is next.")
    try:
        api.set_status(number, "approved")
        api.request("PATCH", f"/issues/{number}", {"state": "closed", "state_reason": "completed"})
        api.comment(number, "The owner approved this exact submission and it has been committed to the catalogue. "
            "GitHub Pages is deploying it now. The workflow's deployment result confirms when it is live.\n\n"
            f"[Open the guide](https://copperfieldmedia.github.io/Retro-Atlas/play.html?guide=community-{number})")
    except SubmissionError as exc:
        print(f"Content was committed; the issue status could not be updated: {exc}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["intake", "moderate"])
    args = parser.parse_args()
    if os.environ.get("GITHUB_REPOSITORY") != REPOSITORY:
        raise SubmissionError("Unexpected repository context.")
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    api = GitHub(os.environ.get("GITHUB_TOKEN", ""))
    write_outputs(published="false")
    try:
        if args.mode == "intake":
            intake(api, event)
        else:
            moderate(api, event)
    except SubmissionError as exc:
        if args.mode == "moderate":
            number = event.get("issue", {}).get("number")
            if isinstance(number, int) and event.get("comment", {}).get("user", {}).get("login") == OWNER:
                try:
                    api.comment(number, "The moderation action was not completed: " + str(exc) + "\n\nNo new guide was confirmed added to the website catalogue by this attempt.")
                except SubmissionError:
                    pass
        raise


if __name__ == "__main__":
    try:
        main()
    except (SubmissionError, ReleaseError, KeyError, json.JSONDecodeError) as error:
        print("Submission workflow stopped: " + str(error), file=sys.stderr)
        sys.exit(1)
