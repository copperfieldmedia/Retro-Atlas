#!/usr/bin/env python3
"""Build a static GitHub Pages site; never execute submitted guide code."""
import argparse
import hashlib
import json
import os
import re
import shutil
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

from pack_offline import pack_all
from owner_archives import materialise_owner
from midnight_archive import prepare_midnight_archive
from prepare_content import INITIAL_COLLECTION, ORIGINALS
from release_assets import ReleaseAPI, archive_details, archive_url, owned_archive_url, stage_archive, publish_release

ROOT=Path(__file__).resolve().parent.parent
MAX_SITE=950_000_000

def materialise_community(destination, catalogue):
    """Rebuild inert reader files only from owner-held, checksum-pinned ZIPs."""
    from submissions import MAX_ZIP, download_attachment, inspect_zip
    for guide in catalogue['guides']:
        archive=guide.get('archive')
        if archive is None:
            continue  # Existing local community entries remain supported.
        match=re.fullmatch(r'community-([1-9][0-9]*)',str(guide.get('id','')))
        if not match or guide.get('community') is not True or not isinstance(archive,dict):
            raise ValueError('Invalid approved community archive metadata')
        number=match.group(1)
        url=archive.get('url')
        if not owned_archive_url(url) or guide.get('download')!=url:
            raise ValueError('Approved archives must use this repository\'s Releases')
        if (type(archive.get('sizeBytes')) is not int or not 0<archive['sizeBytes']<=MAX_ZIP or
                not re.fullmatch(r'[a-f0-9]{64}',str(archive.get('sha256','')))):
            raise ValueError('Invalid approved archive checksum or size')
        if guide.get('entry')!=f'guides/community/{number}/guide.txt':
            raise ValueError('Invalid community reader path')
        raw=download_attachment(url)
        if len(raw)!=archive['sizeBytes'] or hashlib.sha256(raw).hexdigest()!=archive['sha256']:
            raise ValueError('The approved archive checksum or size changed')
        package=inspect_zip(raw)
        if (len(package.html)!=guide.get('hostedBytes') or
                hashlib.sha256(package.html).hexdigest()!=guide.get('htmlSha256')):
            raise ValueError('The approved HTML checksum or size changed')
        cover_path=f'guides/community/{number}/cover{package.cover_suffix}' if package.cover else 'assets/community-cover.svg'
        if guide.get('cover')!=cover_path or guide.get('coverBytes')!=(len(package.cover) if package.cover else 0):
            raise ValueError('The approved cover metadata changed')
        target=destination/guide['entry']
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(package.html)
        if package.cover:
            (destination/cover_path).write_bytes(package.cover)

def original_release_tags(records):
    """Retain the initial six-guide Release; version later guides independently."""
    initial_records={slug:records[slug] for slug in INITIAL_COLLECTION}
    collection_hash=hashlib.sha256(json.dumps(initial_records,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    initial_tag='original-companions-'+collection_hash[:24]
    return {slug:(initial_tag if slug in INITIAL_COLLECTION else
                  'original-'+slug+'-'+record['sha256'][:24])
            for slug,record in records.items()}

def prepare_original_downloads(destination, catalogue, output, publish=False, local=False, cache=None):
    if cache:
        output.mkdir(parents=True,exist_ok=True)
        for slug in ORIGINALS:
            shutil.copy2(cache/(slug+'.zip'),output/(slug+'.zip'))
        reports=[{'id':slug,'sizeBytes':(output/(slug+'.zip')).stat().st_size} for slug in sorted(ORIGINALS)]
    else:
        reports=pack_all(destination,ROOT/'offline-templates',output)
    records={}
    for report in reports:
        slug=report['id']
        size,digest=archive_details(output/(slug+'.zip'))
        records[slug]={'sizeBytes':size,'sha256':digest}
    tags=original_release_tags(records)
    api=None
    staged=[]
    if publish:
        if os.environ.get('GITHUB_REPOSITORY')!='copperfieldmedia/Retro-Atlas':
            raise ValueError('Offline publication requires the trusted repository workflow')
        api=ReleaseAPI(os.environ.get('GITHUB_TOKEN',''))
    for guide in catalogue['guides']:
        slug=guide['id']
        if slug not in records or guide.get('ownerArchive') is not None:
            continue  # Keep original release identity; a reviewed owner ZIP supersedes this entry.
        name=slug+'.zip'
        record=records[slug]
        tag=tags[slug]
        guide['sizeBytes']=record['sizeBytes']
        guide['downloadSha256']=record['sha256']
        guide['download']='downloads/'+name if local else archive_url(tag,name)
        if local:
            shutil.copy2(output/name,destination/'downloads'/name)
        if api:
            initial=slug in INITIAL_COLLECTION
            staged.append(stage_archive(api,tag=tag,name=name,data=output/name,
                title=('Original interactive companions · offline collection' if initial else
                       guide['title']+' · offline companion'),
                body=('Complete self-contained offline editions for the six original Retro Atlas companions. ' if initial else
                      'Complete self-contained offline edition of this Retro Atlas companion. ')+
                     'Extract a ZIP and open its HTML file. Artwork, maps, fonts and music are included. '+
                     'The website checks archive SHA-256 digests before linking these downloads.'))
            print(f'Offline archive verified: {slug} ({record["sizeBytes"]:,} bytes)',flush=True)
    if api:
        for release_id in sorted({item['release_id'] for item in staged}):
            publish_release(api,release_id)
    return records

def safe_path(value):
    path=PurePosixPath(value)
    if not value or '\\' in value or path.is_absolute() or '..' in path.parts or any(part.startswith('.') for part in path.parts):
        raise ValueError(f'Invalid content path: {value}')
    return path

def remove_reconstruction_assets(destination):
    """Keep exact offline source streams out of the public browser assets."""
    for slug in ORIGINALS:
        metadata=json.loads((ROOT/'offline-templates'/(slug+'.json')).read_text())
        assets=metadata['assets'].values()
        runtime_paths={asset['path'] for asset in assets}
        for asset in assets:
            encoded=asset.get('encodedPath')
            if encoded is None:
                continue
            path=safe_path(encoded)
            if path.parts[:2]!=('assets','offline') or encoded in runtime_paths:
                raise ValueError('Invalid reconstruction-only asset path')
            (destination/'guides'/slug/path).unlink()

def unpack_content(destination):
    content=ROOT/'content'
    manifest=json.loads((content/'manifest.json').read_text())
    expected={entry['path']:entry for entry in manifest['files']}
    for name in expected:
        parts=safe_path(name).parts
        if len(parts)<3 or parts[0]!='guides' or parts[1] not in ORIGINALS:
            raise ValueError('Original content pack contains an unexpected path')
    overall=hashlib.sha256()
    with tempfile.TemporaryFile() as archive:
        for part in manifest['parts']:
            if len(safe_path(part['path']).parts)!=1:
                raise ValueError('Invalid content part filename')
            data=(content/part['path']).read_bytes()
            if len(data)!=part['size'] or hashlib.sha256(data).hexdigest()!=part['sha256']:
                raise ValueError(f"Content part failed verification: {part['path']}")
            archive.write(data);overall.update(data)
        if overall.hexdigest()!=manifest['sha256']:
            raise ValueError('Original content pack checksum mismatch')
        archive.seek(0)
        seen=set()
        with tarfile.open(fileobj=archive,mode='r|gz') as tar:
            for member in tar:
                if member.name in seen or member.name not in expected or not member.isfile():
                    raise ValueError('Original content pack contains an unexpected member')
                seen.add(member.name)
                record=expected[member.name]
                if member.size!=record['size']:
                    raise ValueError('Original content asset size mismatch')
                raw=tar.extractfile(member).read()
                if hashlib.sha256(raw).hexdigest()!=record['sha256']:
                    raise ValueError('Original content asset checksum mismatch')
                output=destination/member.name
                output.parent.mkdir(parents=True,exist_ok=True)
                output.write_bytes(raw)
        if seen!=set(expected):
            raise ValueError('Original content pack is incomplete')

def apply_library_modes(destination, catalogue):
    """Emit the selected readers and card art only; leave source and ZIPs alone."""
    online_ids = catalogue.get('onlineGuideIds')
    if (not isinstance(online_ids, list) or not online_ids or
            any(not isinstance(slug, str) for slug in online_ids) or len(set(online_ids)) != len(online_ids)):
        raise ValueError('Configure unique online showcase IDs')
    by_id = {guide['id']: guide for guide in catalogue['guides']}
    if any(slug not in by_id or by_id[slug].get('community') is not False for slug in online_ids):
        raise ValueError('Showcases must name existing Retro Atlas guides')
    if catalogue.get('featuredGuideId') not in online_ids:
        raise ValueError('The Spotlight must be an online showcase')

    card_art = {safe_path(guide[field]) for guide in catalogue['guides']
                for field in ('cover', 'hero') if guide.get(field)}
    reader_dirs = set()
    for guide in catalogue['guides']:
        if guide['id'] in online_ids:
            guide['availability'] = 'showcase'
            entry = safe_path(guide['entry'])
            if entry.parts != ('guides', guide['id'], 'guide.txt'):
                raise ValueError('Showcase reader entry is outside its directory')
            reader_dirs.add(entry.parent)
        else:
            guide['availability'] = 'download'
            guide.pop('entry', None)
    guide_root = destination / 'guides'
    for file in sorted(guide_root.rglob('*'), key=lambda path: len(path.parts), reverse=True):
        if file.is_dir():
            if not any(file.iterdir()):
                file.rmdir()
            continue
        path = PurePosixPath(file.relative_to(destination).as_posix())
        if path not in card_art and not any(root in path.parents for root in reader_dirs):
            file.unlink()


def validate_site(destination):
    catalog=json.loads((destination/'data/guides.json').read_text())
    ids=set()
    for guide in catalog['guides']:
        if guide['id'] in ids: raise ValueError('Duplicate guide ID')
        ids.add(guide['id'])
        fields = ['cover'] + (['hero'] if guide.get('hero') else [])
        if guide.get('availability') != 'download':
            fields.append('entry')
        elif 'entry' in guide:
            raise ValueError('Download-only cards must not expose a reader')
        for field in fields:
            path=safe_path(guide[field])
            if not (destination/path).is_file():
                raise ValueError(f"Missing {field} for {guide['id']}: {path}")
        download=guide.get('download','')
        external = guide.get('downloadSource') == 'contributor'
        if external:
            from submissions import is_versioned_release
            if (guide.get('community') is not True or guide.get('availability') != 'download'
                    or not is_versioned_release(download) or guide.get('archive', {}).get('url') != download):
                raise ValueError('Invalid contributor release link')
        if owned_archive_url(download) or external:
            digest=guide.get('downloadSha256') or guide.get('archive',{}).get('sha256')
            if not re.fullmatch(r'[a-f0-9]{64}',str(digest or '')):
                raise ValueError('Release downloads require a SHA-256 checksum')
        else:
            path=safe_path(download)
            if not (destination/path).is_file():
                raise ValueError(f"Missing download for {guide['id']}: {path}")
        if 'entry' in fields and not guide['entry'].endswith('.txt'):
            raise ValueError('All browser guides must have inert .txt entry files')
    for path in (destination/'guides').rglob('*'):
        if path.suffix.lower() in ('.html','.htm','.svg','.js','.mjs') and 'community' in path.parts:
            raise ValueError('Community active content must remain in its inert entry file')
    size=sum(p.stat().st_size for p in destination.rglob('*') if p.is_file())
    if size>MAX_SITE:
        raise ValueError(f'Site is {size:,} bytes, beyond the 950 MB release guard. Move older downloads before publishing.')
    return {'guides':len(ids),'sizeBytes':size,'files':sum(p.is_file() for p in destination.rglob('*'))}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview',action='store_true')
    parser.add_argument('--offline-cache',type=Path)
    parser.add_argument('--publish-downloads',action='store_true',help='Verify/upload offline editions to GitHub Releases')
    parser.add_argument('--local-downloads',action='store_true',help='Include generated ZIPs in the local site instead of Release links')
    args=parser.parse_args()
    if args.publish_downloads and args.local_downloads:
        parser.error('Choose Release publication or local offline downloads, not both')
    destination=ROOT/'dist'
    if destination.exists():shutil.rmtree(destination)
    # The unpacked originals are a local editing convenience, not tracked source.
    def ignore(path,names):
        return set(names)&set(ORIGINALS) if Path(path)==ROOT/'site/guides' else set()
    shutil.copytree(ROOT/'site',destination,ignore=ignore)
    downloads=destination/'downloads'
    downloads.mkdir(exist_ok=True)
    path=destination/'data/guides.json'
    catalogue=json.loads(path.read_text())
    online_ids=catalogue.get('onlineGuideIds', [])
    selected={'guides': [guide for guide in catalogue['guides'] if guide['id'] in online_ids]}
    # Current downloads already have pinned Release URLs. The original bundle
    # is only unpacked for a legacy reader or an explicitly offline preview.
    legacy_reader = any(g['id'] in ORIGINALS and not g.get('ownerArchive') for g in selected['guides'])
    if legacy_reader or args.local_downloads:
        unpack_content(destination)
        if args.local_downloads:
            with tempfile.TemporaryDirectory(prefix='retro-atlas-offline-') as temporary:
                prepare_original_downloads(destination,catalogue,Path(temporary),
                    local=True,cache=args.offline_cache if args.preview else None)
        remove_reconstruction_assets(destination)
    materialise_owner(destination,selected,publish=args.publish_downloads,local=args.local_downloads)
    if args.local_downloads:
        prepare_midnight_archive(destination,catalogue,local=True)
    apply_library_modes(destination,catalogue)
    path.write_text(json.dumps(catalogue,ensure_ascii=False,indent=2)+'\n')
    (destination/'.nojekyll').touch()
    print(json.dumps(validate_site(destination)))

if __name__=='__main__':main()
