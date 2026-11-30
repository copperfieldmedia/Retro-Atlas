#!/usr/bin/env python3
"""Offline regression tests for security boundaries in community publishing."""
import base64
import copy
import hashlib
import io
import json
import stat
import struct
import unittest
from unittest import mock
import zipfile

import submissions as s

HTML = b'<!doctype html><html lang="en"><head><title>Example</title></head><body><h1>A complete guide</h1></body></html>'
URL = "https://github.com/user-attachments/files/1234567/example-guide.zip"
RELEASE_URL = "https://github.com/contributor/example-guide/releases/download/v1.0/example-guide.zip"


def archive_record(data, tag="community-8-v1", name="guide.zip"):
    return {
        "url": f"https://github.com/{s.REPOSITORY}/releases/download/{tag}/{name}",
        "sha256": hashlib.sha256(data).hexdigest(), "sizeBytes": len(data),
    }


def fake_stage_archive(api, *, tag, name, data, title, body=""):
    return {"release_id": 123, "draft": True, "archive": archive_record(data, tag, name)}


def body(**updates):
    sections = {
        "Game title": "Example Adventure",
        "Platform": "SNES",
        "Genre": "Platformer",
        "Author / display name": "Example author",
        "Short description": "A complete walkthrough with secrets, maps and optional routes.",
        "Edition": "Complete edition 1.0",
        "Guide ZIP": f"[example-guide.zip]({URL})",
        "Attachment fallback": "_No response_",
        "Content and permissions": "\n".join("- [x] " + item for item in s.CONFIRMATIONS),
    }
    sections.update(updates)
    return "\n\n".join("### " + key + "\n\n" + value for key, value in sections.items())


def zipped(entries=None, compression=zipfile.ZIP_DEFLATED):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=compression) as archive:
        for name, content in entries or [("index.html", HTML)]:
            archive.writestr(name, content)
    return output.getvalue()


def approval_event(command=None):
    person = {"login": s.OWNER, "type": "User"}
    return {
        "action": "created", "repository": {"full_name": s.REPOSITORY},
        "sender": copy.deepcopy(person),
        "issue": {"number": 8, "title": "[Guide] Example Adventure", "labels": []},
        "comment": {"id": 12, "user": copy.deepcopy(person), "body": command or "/approve " + "a" * 64},
    }


class PublicationAPI:
    """A small repository fake for publication ordering and race regressions."""
    def __init__(self):
        self.calls = []
        self.changed = False

    def request(self, method, path, data=None, **kwargs):
        self.calls.append((method, path, data))
        if path == "/issues/8":
            return {"state": "open", "body": body(**{"Game title": "Changed edition"}) if self.changed else body()}
        if path == "/git/ref/heads/main":
            return {"object": {"sha": "parent"}}
        if path == "/git/commits/parent":
            return {"tree": {"sha": "base-tree"}}
        if path.startswith("/contents/"):
            return {"encoding": "base64", "content": base64.b64encode(b'{"version":1,"guides":[]}').decode()}
        if path in {"/git/blobs", "/git/trees", "/git/commits"}:
            return {"sha": "new-object"}
        if path == "/git/refs/heads/main":
            return {"object": {"sha": data["sha"]}}
        raise AssertionError(path)


class FormTests(unittest.TestCase):
    def test_valid_upload_and_fallback(self):
        parsed = s.parse_submission(body())
        self.assertEqual(parsed.metadata["platform"], "SNES")
        self.assertEqual(parsed.url, URL)
        fallback = body(**{"Guide ZIP": "_No response_", "Attachment fallback": URL})
        self.assertEqual(s.parse_submission(fallback).url, URL)

    def test_large_release_link_and_one_source_rule(self):
        release_body = body(**{"Guide ZIP": "_No response_", "Large guide ZIP link": RELEASE_URL})
        self.assertEqual(s.parse_submission(release_body).url, RELEASE_URL)
        with self.assertRaisesRegex(s.SubmissionError, "exactly one"):
            s.parse_submission(body(**{"Large guide ZIP link": RELEASE_URL}))

    def test_api_submission_cannot_skip_confirmations(self):
        with self.assertRaisesRegex(s.SubmissionError, "tick all three"):
            s.parse_submission(body(**{"Content and permissions": "- [ ] " + s.CONFIRMATIONS[0]}))

    def test_duplicate_headings_and_extra_urls_rejected(self):
        with self.assertRaisesRegex(s.SubmissionError, "duplicate"):
            s.parse_submission(body() + "\n\n### Game title\nMalicious replacement")
        with self.assertRaisesRegex(s.SubmissionError, "exactly one"):
            s.parse_submission(body(**{"Attachment fallback": URL.replace("1234567", "9999999")}))

    def test_metadata_has_bounded_length_and_no_bidi(self):
        for value in ["a" * 121, "A\u202eelpmaxE", "x\x00y"]:
            with self.assertRaises(s.SubmissionError):
                s.parse_submission(body(**{"Game title": value}))

    def test_no_url_or_shell_interpretation_in_metadata(self):
        malicious = '$(echo nope) `code` <img onerror="bad()">'
        parsed = s.parse_submission(body(**{"Game title": malicious}))
        package = s.inspect_zip(zipped())
        result = s.catalogue_entry(8, parsed, package, archive_record(package.archive))
        self.assertEqual(json.loads(json.dumps(result))["title"], malicious)
        self.assertEqual(result["entry"], "guides/community/8/guide.txt")


class DownloadTests(unittest.TestCase):
    def test_only_exact_github_attachments_or_versioned_releases_are_initial_urls(self):
        s.validate_attachment_url(URL)
        s.validate_attachment_url(RELEASE_URL)
        s.validate_attachment_url(RELEASE_URL.replace("example-guide.zip", "Example_Guide.ZIP"))
        invalid = [
            "http://github.com/user-attachments/files/1/x.zip", "https://evil.com/x.zip",
            "https://[broken",
            "https://github.com.evil.com/user-attachments/files/1/x.zip",
            "https://github.com@evil.com/user-attachments/files/1/x.zip",
            "https://github.com:443/user-attachments/files/1/x.zip",
            "https://github.com/user-attachments/files/1/../../x.zip",
            "https://github.com/user-attachments/files/1/%2e%2e.zip",
            URL + "?redirect=http://127.0.0.1", URL + "#fragment",
            "https://github.com/owner/repo/releases/latest/download/x.zip",
            "https://github.com/owner/repo/releases/download/latest/x.zip",
            "https://github.com/owner/repo/releases/download/../x.zip",
            "https://github.com/owner/repo/releases/download/v1%2Fstable/x.zip",
            "https://github.com/owner/repo/releases/download/v1/a%20guide.zip",
            "https://github.com/owner/repo/releases/download/v1/a.zip/more.zip",
            "https://github.com/owner/repo/releases/download/v1/setup.exe",
            RELEASE_URL + "?download=1", RELEASE_URL + "#asset",
        ]
        for url in invalid:
            with self.subTest(url=url), self.assertRaises(s.SubmissionError):
                s.validate_attachment_url(url)

    def test_redirect_allowlist(self):
        for url in [URL, RELEASE_URL, "https://objects.githubusercontent.com/github-production-repository-file-abc/asset?sig=x", "https://github-production-repository-file-5c1aeb.s3.amazonaws.com/path?signature=x", "https://release-assets.githubusercontent.com/github-production-release-asset/asset?signature=x", "https://github-production-release-asset-2e65be.s3.amazonaws.com/path?signature=x"]:
            s.validate_download_destination(url)
        invalid = [
            "http://objects.githubusercontent.com/a", "https://127.0.0.1/a",
            "https://[broken",
            "https://169.254.169.254/latest/meta-data", "https://objects.githubusercontent.com.evil.com/a",
            "https://github-production-repository-file-abc.s3.amazonaws.com.evil.com/a",
            "https://random-bucket.s3.amazonaws.com/a", "https://github.com/login",
            "https://token@objects.githubusercontent.com/a", "https://objects.githubusercontent.com:444/a",
            "https://release-assets.githubusercontent.com.evil.com/a",
            "https://raw.githubusercontent.com/owner/repo/main/guide.zip",
            "https://objects.githubusercontent.com:invalid/a",
        ]
        for url in invalid:
            with self.subTest(url=url), self.assertRaises(s.SubmissionError):
                s.validate_download_destination(url)

    def test_download_limits_streamed_and_declared_bytes_without_sending_credentials(self):
        class Response(io.BytesIO):
            url = "https://release-assets.githubusercontent.com/asset?signature=x"
            def __init__(self, data, headers):
                super().__init__(data)
                self.headers = headers

        with mock.patch.object(s, "MAX_ZIP", 5):
            for data, headers, accepted in [(b"abcde", {"Content-Length": "5"}, True),
                                            (b"abcdef", {}, False),
                                            (b"x", {"Content-Length": "6"}, False)]:
                opener = mock.Mock()
                opener.open.return_value = Response(data, headers)
                with mock.patch.object(s.urllib.request, "build_opener", return_value=opener):
                    if accepted:
                        self.assertEqual(s.download_attachment(RELEASE_URL), data)
                    else:
                        with self.assertRaisesRegex(s.SubmissionError, "250 MB"):
                            s.download_attachment(RELEASE_URL)
                request = opener.open.call_args.args[0]
                self.assertIsNone(request.get_header("Authorization"))


class ArchiveTests(unittest.TestCase):
    def test_valid_single_html_and_optional_readme(self):
        package = s.inspect_zip(zipped([("example.html", HTML), ("README.txt", b"Credits and sources")]))
        self.assertEqual(package.html, HTML)
        self.assertEqual(package.html_name, "example.html")
        self.assertIsNone(package.cover)
        self.assertEqual(s.inspect_zip(zipped([("example.html", HTML), ("READ_ME.txt", b"Credits")])).html, HTML)

    def test_paths_and_malformed_names(self):
        for name in ["../index.html", "/index.html", "folder/index.html", "folder\\index.html", ".index.html", "index..html", "index.html.", "C:index.html", "index.html\x00.exe"]:
            with self.subTest(name=name), self.assertRaises(s.SubmissionError):
                # zipfile truncates NUL names on writing; use a raw crafted name
                # with the same byte length to check the reader's orig_filename.
                if "\x00" in name:
                    data = zipped([("index.htmlX.exe", HTML)], zipfile.ZIP_STORED).replace(b"index.htmlX.exe", b"index.html\x00.exe")
                else:
                    data = zipped([(name, HTML)])
                s.inspect_zip(data)

    def test_duplicate_and_two_html_files(self):
        for entries in [[("index.html", HTML), ("INDEX.HTML", HTML)], [("a.html", HTML), ("b.html", HTML)]]:
            with self.assertRaises(s.SubmissionError):
                s.inspect_zip(zipped(entries))

    def test_no_symlinks_scripts_or_nested_assets(self):
        link = zipfile.ZipInfo("index.html")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for entries in [[(link, b"/etc/passwd")], [("index.html", HTML), ("setup.sh", b"bad")], [("index.html", HTML), ("assets/image.png", b"bad")]]:
            with self.assertRaises(s.SubmissionError):
                s.inspect_zip(zipped(entries))

    def test_compression_bomb_and_limit(self):
        with self.assertRaisesRegex(s.SubmissionError, "compression ratio"):
            s.inspect_zip(zipped([("index.html", HTML + b"A" * 1_000_000)]))
        with mock.patch.object(s, "MAX_ZIP", 1024), self.assertRaises(s.SubmissionError):
            s.inspect_zip(b"x" * 1025)

    def test_archive_over_previous_25mb_limit_is_accepted(self):
        content = HTML + b" " * (26_000_000 - len(HTML))
        archive = zipped([("large-guide.html", content)], zipfile.ZIP_STORED)
        self.assertGreater(len(archive), 25_000_000)
        self.assertEqual(s.inspect_zip(archive).html, content)

    def test_compressed_html_and_expanded_boundaries_are_inclusive(self):
        archive = zipped()
        self.assertEqual((s.MAX_ZIP, s.MAX_HTML, s.MAX_TOTAL),
                         (250_000_000, 384 * 1024 * 1024, 400 * 1024 * 1024))
        for field, limit in [("MAX_ZIP", len(archive)), ("MAX_HTML", len(HTML)), ("MAX_TOTAL", len(HTML))]:
            with self.subTest(field=field), mock.patch.object(s, field, limit):
                self.assertEqual(s.inspect_zip(archive).html, HTML)
            with self.subTest(field=field), mock.patch.object(s, field, limit - 1), self.assertRaises(s.SubmissionError):
                s.inspect_zip(archive)

    def test_corruption_and_encoding(self):
        for data in [b"Not a ZIP", zipped([("index.html", b"\xff\xfe<html>bad</html>")]), zipped([("index.html", b"no html")])]:
            with self.assertRaises(s.SubmissionError):
                s.inspect_zip(data)

    def test_damaged_deflate_is_a_validation_error(self):
        data = bytearray(zipped())
        local_header = struct.unpack('<IHHHHHIIIHH', data[:30])
        compressed_start = 30 + local_header[-2] + local_header[-1]
        data[compressed_start:compressed_start + 6] = b'\xff' * 6
        with self.assertRaisesRegex(s.SubmissionError, "damaged"):
            s.inspect_zip(bytes(data))

    def test_at_most_two_optional_text_files(self):
        with self.assertRaisesRegex(s.SubmissionError, "at most two"):
            s.inspect_zip(zipped([
                ("index.html", HTML), ("README.txt", b"readme"),
                ("credits.txt", b"credits"), ("credits.md", b"more credits"),
            ]))

    def test_fake_cover_rejected(self):
        with self.assertRaisesRegex(s.SubmissionError, "PNG"):
            s.inspect_zip(zipped([("index.html", HTML), ("cover.png", b"<html>script</html>")]))


class ApprovalTests(unittest.TestCase):
    def test_owner_command_exactly(self):
        event = approval_event()
        self.assertEqual(s.authorize_comment(event, event["comment"]), ("approve", "a" * 64))
        for command in ["/decline", "/changes-requested"]:
            event = approval_event(command)
            self.assertEqual(s.authorize_comment(event, event["comment"]), (command[1:], None))

    def test_nonowner_or_forged_owner_identity_denied(self):
        for path in ["sender", "event_comment", "current_comment"]:
            event = approval_event()
            fresh = copy.deepcopy(event["comment"])
            target = event["sender"] if path == "sender" else (event["comment"]["user"] if path == "event_comment" else fresh["user"])
            target["login"] = "contributor"
            with self.subTest(path=path), self.assertRaisesRegex(s.SubmissionError, "Only the repository owner"):
                s.authorize_comment(event, fresh)

    def test_forks_prs_edited_comments_and_commands_rejected(self):
        event = approval_event()
        event["repository"]["full_name"] = "contributor/Retro-Atlas"
        with self.assertRaises(s.SubmissionError):
            s.authorize_comment(event, event["comment"])
        event = approval_event()
        event["issue"]["pull_request"] = {"url": "https://example.com/pr"}
        with self.assertRaises(s.SubmissionError):
            s.authorize_comment(event, event["comment"])
        event = approval_event()
        fresh = copy.deepcopy(event["comment"])
        fresh["body"] = "/approve " + "b" * 64
        with self.assertRaisesRegex(s.SubmissionError, "changed"):
            s.authorize_comment(event, fresh)
        for command in ["/approve", "/approve " + "A" * 64, "/approve " + "a" * 64 + "\nrm -rf", "hello /decline"]:
            event = approval_event(command)
            with self.subTest(command=command), self.assertRaises(s.SubmissionError):
                s.authorize_comment(event, event["comment"])

    def test_archive_metadata_and_url_changes_invalidate_fingerprint(self):
        submission = s.parse_submission(body())
        archive = zipped()
        old = s.fingerprint(submission, archive)
        self.assertNotEqual(old, s.fingerprint(s.parse_submission(body(**{"Game title": "Changed title"})), archive))
        self.assertNotEqual(old, s.fingerprint(submission, archive + b"different"))
        changed_url = s.Submission(submission.metadata, URL.replace("1234567", "99"))
        self.assertNotEqual(old, s.fingerprint(changed_url, archive))

    def test_publication_refuses_stale_fingerprint_before_api_writes(self):
        class NoCalls:
            def request(self, *args, **kwargs):
                raise AssertionError("No network or writes should occur")
        submission = s.parse_submission(body())
        with self.assertRaisesRegex(s.SubmissionError, "changed"):
            s.publish(NoCalls(), 8, submission, s.inspect_zip(zipped()), "a" * 64)

    def test_issue_edit_during_approval_is_rejected(self):
        class ChangedIssue:
            def request(self, method, path, *args, **kwargs):
                self_test.assertEqual((method, path), ("GET", "/issues/8"))
                return {"state": "open", "body": body(**{"Game title": "Changed mid-review"})}
        self_test = self
        submission, package = s.parse_submission(body()), s.inspect_zip(zipped())
        with self.assertRaisesRegex(s.SubmissionError, "changed or closed"):
            s.publish(ChangedIssue(), 8, submission, package, s.fingerprint(submission, package.archive))

    def test_publication_is_inert_and_preserves_existing_catalogue(self):
        submission, package = s.parse_submission(body()), s.inspect_zip(zipped())
        calls = []
        initial_catalogue = {"version": 1, "guides": [{"id": "oot", "title": "Existing guide"}]}

        class FakeGitHub:
            def request(self, method, path, data=None, **kwargs):
                calls.append((method, path, data))
                if path == "/issues/8":
                    return {"state": "open", "body": body()}
                if path == "/git/ref/heads/main":
                    return {"object": {"sha": "parent"}}
                if path == "/git/commits/parent":
                    return {"tree": {"sha": "base-tree"}}
                if path.startswith("/contents/"):
                    return {"encoding": "base64", "content": base64.b64encode(json.dumps(initial_catalogue).encode()).decode()}
                if path == "/git/blobs":
                    return {"sha": "blob" + str(len(calls))}
                if path == "/git/trees":
                    return {"sha": "new-tree"}
                if path == "/git/commits":
                    return {"sha": "published-commit"}
                if path == "/git/refs/heads/main":
                    return {"object": {"sha": data["sha"]}}
                raise AssertionError(path)

        with mock.patch.object(s, "stage_archive", side_effect=fake_stage_archive) as stage, mock.patch.object(s, "publish_release") as publish_release:
            self.assertEqual(s.publish(FakeGitHub(), 8, submission, package, s.fingerprint(submission, package.archive)), "published-commit")
        self.assertEqual(stage.call_args.kwargs["tag"], "community-8-" + s.fingerprint(submission, package.archive))
        self.assertEqual(stage.call_args.kwargs["data"], package.archive)
        publish_release.assert_called_once()
        tree = next(data for method, path, data in calls if path == "/git/trees")
        paths = [item["path"] for item in tree["tree"]]
        self.assertEqual(paths, ["site/data/guides.json"])
        self.assertFalse(any(path.endswith(".html") for path in paths))
        blobs = [base64.b64decode(data["content"]) for method, path, data in calls if path == "/git/blobs"]
        catalogue = json.loads(blobs[-1])
        self.assertEqual(catalogue["guides"][0]["id"], "oot")
        self.assertEqual(catalogue["guides"][1]["id"], "community-8")
        self.assertEqual(catalogue["guides"][1]["hostedBytes"], len(package.html))
        self.assertEqual(catalogue["guides"][1]["coverBytes"], 0)
        self.assertEqual(catalogue["guides"][1]["entry"], "guides/community/8/guide.txt")
        self.assertEqual(catalogue["guides"][1]["archive"]["sha256"], hashlib.sha256(package.archive).hexdigest())
        self.assertEqual(catalogue["guides"][1]["archive"]["sizeBytes"], len(package.archive))
        self.assertEqual(catalogue["guides"][1]["download"], catalogue["guides"][1]["archive"]["url"])
        self.assertEqual(catalogue["guides"][1]["htmlSha256"], hashlib.sha256(package.html).hexdigest())
        patch = next(data for method, path, data in calls if path == "/git/refs/heads/main")
        self.assertFalse(patch["force"])

    def test_issue_edit_during_blob_uploads_does_not_publish(self):
        submission, package = s.parse_submission(body()), s.inspect_zip(zipped())
        calls = []

        class EditedDuringUpload:
            def request(self, method, path, data=None, **kwargs):
                calls.append((method, path))
                if path == "/issues/8":
                    changed = any(item == ("POST", "/git/blobs") for item in calls)
                    return {"state": "open", "body": body(**{"Game title": "New edition"}) if changed else body()}
                if path == "/git/ref/heads/main":
                    return {"object": {"sha": "parent"}}
                if path == "/git/commits/parent":
                    return {"tree": {"sha": "base-tree"}}
                if path.startswith("/contents/"):
                    return {"encoding": "base64", "content": base64.b64encode(b'{"version":1,"guides":[]}').decode()}
                if path in {"/git/blobs", "/git/trees", "/git/commits"}:
                    return {"sha": "new-object"}
                raise AssertionError("The publishing ref must never be updated after the issue changed")

        with mock.patch.object(s, "stage_archive", side_effect=fake_stage_archive), mock.patch.object(s, "publish_release") as publish_release:
            with self.assertRaisesRegex(s.SubmissionError, "changed or closed"):
                s.publish(EditedDuringUpload(), 8, submission, package, s.fingerprint(submission, package.archive))
        self.assertEqual(calls.count(("GET", "/issues/8")), 3)
        publish_release.assert_not_called()
        self.assertNotIn(("PATCH", "/git/refs/heads/main"), calls)

    def test_issue_edit_during_archive_staging_leaves_draft_unpublished(self):
        submission, package = s.parse_submission(body()), s.inspect_zip(zipped())
        api = PublicationAPI()
        def edit_during_staging(*args, **kwargs):
            api.changed = True
            return fake_stage_archive(*args, **kwargs)
        with mock.patch.object(s, "stage_archive", side_effect=edit_during_staging), mock.patch.object(s, "publish_release") as publish_release:
            with self.assertRaisesRegex(s.SubmissionError, "changed or closed"):
                s.publish(api, 8, submission, package, s.fingerprint(submission, package.archive))
        publish_release.assert_not_called()
        self.assertTrue(all(method == "GET" for method, _, _ in api.calls))

    def test_issue_edit_during_release_publication_prevents_catalogue_update(self):
        submission, package = s.parse_submission(body()), s.inspect_zip(zipped())
        api = PublicationAPI()
        def edit_during_publication(*args):
            api.changed = True
        with mock.patch.object(s, "stage_archive", side_effect=fake_stage_archive), mock.patch.object(s, "publish_release", side_effect=edit_during_publication):
            with self.assertRaisesRegex(s.SubmissionError, "changed or closed"):
                s.publish(api, 8, submission, package, s.fingerprint(submission, package.archive))
        self.assertFalse(any(path == "/git/refs/heads/main" for _, path, _ in api.calls))

    def test_release_errors_are_readable_and_do_not_advance_main(self):
        submission, package = s.parse_submission(body()), s.inspect_zip(zipped())
        for failing_helper in ("stage_archive", "publish_release"):
            api = PublicationAPI()
            with self.subTest(helper=failing_helper), mock.patch.object(s, "stage_archive", side_effect=fake_stage_archive), mock.patch.object(s, "publish_release"):
                with mock.patch.object(s, failing_helper, side_effect=s.ReleaseError("Archive verification failed")):
                    with self.assertRaisesRegex(s.SubmissionError, "Archive verification failed"):
                        s.publish(api, 8, submission, package, s.fingerprint(submission, package.archive))
            self.assertFalse(any(path == "/git/refs/heads/main" for _, path, _ in api.calls))

    def test_hosting_capacity_is_checked_before_any_blob_or_commit_write(self):
        submission, package = s.parse_submission(body()), s.inspect_zip(zipped())
        calls = []
        # Old entries without size metadata use their original permitted maxima.
        remote_catalogue = {"version": 1, "guides": [
            {"id": f"community-{number}", "community": True} for number in [1, 2, 3, 4, 5]
        ]}

        class FullGitHub:
            def request(self, method, path, data=None, **kwargs):
                calls.append((method, path))
                if method != "GET":
                    raise AssertionError("No POST, blob creation, commit or ref update may happen at capacity")
                if path == "/issues/8":
                    return {"state": "open", "body": body()}
                if path == "/git/ref/heads/main":
                    return {"object": {"sha": "latest-main"}}
                if path == "/git/commits/latest-main":
                    return {"tree": {"sha": "tree"}}
                if path == "/contents/site/data/guides.json?ref=latest-main":
                    return {"encoding": "base64", "content": base64.b64encode(json.dumps(remote_catalogue).encode()).decode()}
                raise AssertionError(path)

        with mock.patch.object(s, "stage_archive") as stage:
            with self.assertRaisesRegex(s.SubmissionError, "hosting capacity"):
                s.publish(FullGitHub(), 8, submission, package, s.fingerprint(submission, package.archive))
        stage.assert_not_called()
        self.assertEqual(len(calls), 4)
        self.assertTrue(all(method == "GET" for method, _ in calls))

    def test_capacity_uses_recorded_sizes_and_conservative_legacy_defaults(self):
        package = s.inspect_zip(zipped())
        recorded = {"version": 1, "guides": [{"id": "community-1", "community": True, "hostedBytes": 100, "sizeBytes": 50, "coverBytes": 25}]}
        self.assertEqual(s.check_publication_capacity(recorded, package), s.BASE_COLLECTION_BYTES + 175 + len(package.html))
        legacy = {"version": 1, "guides": [{"id": "community-1", "community": True}]}
        self.assertEqual(s.check_publication_capacity(legacy, package), s.BASE_COLLECTION_BYTES + s.LEGACY_MAX_HTML + s.LEGACY_MAX_ZIP + s.MAX_COVER + len(package.html))

    def test_release_downloads_do_not_count_against_pages_capacity(self):
        package = s.inspect_zip(zipped())
        archive = archive_record(b"x" * 50, "community-1-v1")
        catalogue = {"version": 1, "guides": [{
            "id": "community-1", "community": True, "hostedBytes": 100,
            "sizeBytes": 50, "coverBytes": 25, "download": archive["url"], "archive": archive,
        }]}
        self.assertEqual(s.check_publication_capacity(catalogue, package), s.BASE_COLLECTION_BYTES + 125 + len(package.html))

    def test_invalid_release_metadata_cannot_hide_hosted_bytes(self):
        package = s.inspect_zip(zipped())
        archive = archive_record(b"archive")
        for field, value in [("url", "https://evil.com/guide.zip"), ("sha256", "not-a-hash"), ("sizeBytes", False)]:
            broken = {**archive, field: value}
            catalogue = {"version": 1, "guides": [{"id": "community-1", "community": True, "download": broken["url"], "archive": broken}]}
            with self.subTest(field=field), self.assertRaisesRegex(s.SubmissionError, "invalid archive metadata"):
                s.check_publication_capacity(catalogue, package)

    def test_invalid_capacity_metadata_cannot_reduce_the_estimate(self):
        package = s.inspect_zip(zipped())
        for value in [-1, "-1", None, False]:
            catalogue = {"version": 1, "guides": [{"id": "community-1", "community": True, "hostedBytes": value}]}
            with self.subTest(value=value), self.assertRaisesRegex(s.SubmissionError, "invalid hosting-size"):
                s.check_publication_capacity(catalogue, package)


if __name__ == "__main__":
    unittest.main(verbosity=2)
