"""Store verified offline archives in this repository's GitHub Releases.

Authentication is confined to GitHub's API and upload endpoints. Existing assets
are never overwritten: their server-provided SHA-256 and size must match.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPOSITORY = "copperfieldmedia/Retro-Atlas"
RELEASE_PATH = re.compile(
    r"/copperfieldmedia/Retro-Atlas/releases/download/"
    r"[A-Za-z0-9][A-Za-z0-9._-]{0,160}/[A-Za-z0-9][A-Za-z0-9._-]{0,160}\.zip"
)


class ReleaseError(ValueError):
    """A release could not be stored or verified safely."""


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Authenticated requests must never forward credentials to a redirect.
        return None


def owned_archive_url(url: str) -> bool:
    if not isinstance(url, str):
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    return bool(parsed.scheme == "https" and parsed.netloc == "github.com" and
                not parsed.query and not parsed.fragment and
                RELEASE_PATH.fullmatch(parsed.path))


def archive_url(tag: str, name: str) -> str:
    url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{name}"
    if not owned_archive_url(url):
        raise ReleaseError("The offline archive needs a simple version tag and ZIP filename.")
    return url


def archive_details(data: bytes | Path) -> tuple[int, str]:
    if isinstance(data, Path):
        digest = hashlib.sha256()
        size = 0
        with data.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        return size, digest.hexdigest()
    return len(data), hashlib.sha256(data).hexdigest()


class ReleaseAPI:
    def __init__(self, token: str):
        if not token:
            raise ReleaseError("The workflow's GitHub token is unavailable.")
        self.token = token

    def _headers(self, content_type="application/json"):
        return {
            "Authorization": "Bearer " + self.token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": content_type,
            "User-Agent": "RetroAtlasReleaseStorage/1.0",
        }

    def request(self, method, suffix, data=None, missing_ok=False):
        if not isinstance(suffix, str) or not suffix.startswith("/") or ".." in suffix:
            raise ReleaseError("Invalid GitHub API path.")
        url = "https://api.github.com/repos/" + REPOSITORY + suffix
        payload = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(url, data=payload, method=method, headers=self._headers())
        try:
            with urllib.request.build_opener(NoRedirects()).open(request, timeout=90) as response:
                body = response.read()
                return json.loads(body) if body else None
        except urllib.error.HTTPError as exc:
            if missing_ok and exc.code == 404:
                return None
            raise ReleaseError(f"GitHub API operation failed ({exc.code}). Check workflow permissions and retry.") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ReleaseError("GitHub could not complete the API request. Retry the workflow.") from exc

    def upload_release_asset(self, release_id: int, name: str, data: bytes | Path):
        if type(release_id) is not int or release_id <= 0:
            raise ReleaseError("Invalid release identifier.")
        archive_url("validation", name)
        size = data.stat().st_size if isinstance(data, Path) else len(data)
        headers = self._headers("application/zip")
        headers["Content-Length"] = str(size)
        url = (f"https://uploads.github.com/repos/{REPOSITORY}/releases/{release_id}/assets?"
               + urllib.parse.urlencode({"name": name}))
        stream = data.open("rb") if isinstance(data, Path) else None
        try:
            request = urllib.request.Request(url, data=stream if stream is not None else data,
                                             method="POST", headers=headers)
            with urllib.request.build_opener(NoRedirects()).open(request, timeout=600) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            raise ReleaseError(f"GitHub archive upload failed ({exc.code}). Retry the workflow; existing files are preserved.") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ReleaseError("The GitHub archive upload was interrupted. Retry the workflow to check and resume it.") from exc
        finally:
            if stream is not None:
                stream.close()


def _verify_asset(asset, *, name, size, digest, expected_url, draft=False):
    received_url=asset.get('browser_download_url')
    valid_url=received_url==expected_url
    if draft and owned_archive_url(received_url):
        # GitHub may use an untagged URL until a draft release is published.
        path=urllib.parse.urlsplit(received_url).path.split('/')
        valid_url=valid_url or (path[-1]==name and re.fullmatch(r'untagged-[A-Za-z0-9-]+',path[-2]) is not None)
    if (asset.get("name") != name or asset.get("state") != "uploaded" or
            type(asset.get("size")) is not int or asset["size"] != size or
            asset.get("digest") != "sha256:" + digest or
            not valid_url):
        raise ReleaseError("The release asset does not match the exact archive checksum and size. It was not overwritten.")


def stage_archive(api, *, tag: str, name: str, data: bytes | Path,
                  title: str, body: str = "") -> dict:
    """Upload/reuse one exact archive, retaining a newly created release as draft."""
    expected_url = archive_url(tag, name)
    size, digest = archive_details(data)
    if size <= 0 or size >= 2 * 1024 ** 3:
        raise ReleaseError("A release archive must be non-empty and smaller than 2 GiB.")
    release = api.request("GET", "/releases/tags/" + tag, missing_ok=True)
    if release is None:
        # Draft releases do not always resolve through the tag endpoint. Recover
        # a partially uploaded draft so a retry does not create duplicates.
        for page in range(1, 11):
            batch = api.request("GET", f"/releases?per_page=100&page={page}")
            release = next((item for item in batch if item.get("tag_name") == tag), None)
            if release is not None or len(batch) < 100:
                break
    if release is None:
        release = api.request("POST", "/releases", {
            "tag_name": tag, "target_commitish": "main", "name": title,
            "body": body, "draft": True, "prerelease": False, "make_latest": "false",
        })
    if release.get("tag_name") != tag or type(release.get("id")) is not int:
        raise ReleaseError("GitHub returned an unexpected archive release.")
    release_id = release["id"]
    assets = api.request("GET", f"/releases/{release_id}/assets?per_page=100")
    matches = [item for item in assets if item.get("name") == name]
    if len(matches) > 1:
        raise ReleaseError("The release contains duplicate archive names.")
    if (matches and release.get('draft') is True and matches[0].get('state') == 'starter'
            and matches[0].get('size') == 0 and type(matches[0].get('id')) is int):
        # GitHub can leave an empty starter after a failed upload. Only that
        # disposable draft placeholder is removed; uploaded bytes are preserved.
        api.request('DELETE', f"/releases/assets/{matches[0]['id']}")
        matches=[]
    asset = matches[0] if matches else api.upload_release_asset(release_id, name, data)
    _verify_asset(asset, name=name, size=size, digest=digest, expected_url=expected_url,
                  draft=release.get('draft') is True)
    return {"release_id": release_id, "draft": bool(release.get("draft")),
            "archive": {"url": expected_url, "sha256": digest, "sizeBytes": size}}


def publish_release(api, release_id: int) -> None:
    if type(release_id) is not int or release_id <= 0:
        raise ReleaseError("Invalid release identifier.")
    release = api.request("GET", f"/releases/{release_id}")
    if release.get("draft"):
        release = api.request("PATCH", f"/releases/{release_id}", {"draft": False, "make_latest": "false"})
    if release.get("draft") is not False:
        raise ReleaseError("GitHub did not confirm publication of the offline archive.")
    assets=api.request('GET',f'/releases/{release_id}/assets?per_page=100')
    archives=[asset for asset in assets if str(asset.get('name','')).endswith('.zip')]
    if not archives:
        raise ReleaseError('The published release contains no archive assets.')
    for asset in archives:
        if (asset.get('state')!='uploaded' or
                asset.get('browser_download_url')!=archive_url(release.get('tag_name',''),asset['name'])):
            raise ReleaseError('GitHub has not confirmed the final versioned archive download URL.')
