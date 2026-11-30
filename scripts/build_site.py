#!/usr/bin/env python3
"""Build a static GitHub Pages site; never execute submitted guide code."""
import argparse
import hashlib
import json
import shutil
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

from pack_offline import pack_all
from prepare_content import ORIGINALS

ROOT=Path(__file__).resolve().parent.parent
MAX_SITE=950_000_000

def safe_path(value):
    path=PurePosixPath(value)
    if not value or '\\' in value or path.is_absolute() or '..' in path.parts or any(part.startswith('.') for part in path.parts):
        raise ValueError(f'Invalid content path: {value}')
    return path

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

def validate_site(destination):
    catalog=json.loads((destination/'data/guides.json').read_text())
    ids=set()
    for guide in catalog['guides']:
        if guide['id'] in ids: raise ValueError('Duplicate guide ID')
        ids.add(guide['id'])
        for field in ('entry','cover','download'):
            path=safe_path(guide[field])
            if not (destination/path).is_file():
                raise ValueError(f"Missing {field} for {guide['id']}: {path}")
        if not guide['entry'].endswith('.txt'):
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
    args=parser.parse_args()
    destination=ROOT/'dist'
    if destination.exists():shutil.rmtree(destination)
    # The unpacked originals are a local editing convenience, not tracked source.
    def ignore(path,names):
        return set(names)&set(ORIGINALS) if Path(path)==ROOT/'site/guides' else set()
    shutil.copytree(ROOT/'site',destination,ignore=ignore)
    unpack_content(destination)
    downloads=destination/'downloads'
    downloads.mkdir(exist_ok=True)
    if args.preview and args.offline_cache:
        for slug in ORIGINALS:shutil.copy2(args.offline_cache/(slug+'.zip'),downloads/(slug+'.zip'))
    else:
        reports=pack_all(destination,ROOT/'offline-templates',downloads)
        sizes={entry['id']:entry['sizeBytes'] for entry in reports}
        path=destination/'data/guides.json'
        catalogue=json.loads(path.read_text())
        for guide in catalogue['guides']:
            if guide['id'] in sizes:guide['sizeBytes']=sizes[guide['id']]
        path.write_text(json.dumps(catalogue,ensure_ascii=False,indent=2)+'\n')
    (destination/'.nojekyll').touch()
    print(json.dumps(validate_site(destination)))

if __name__=='__main__':main()
