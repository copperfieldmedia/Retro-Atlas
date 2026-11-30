#!/usr/bin/env python3
"""Pack the owner-created companions without duplicate media in Git.

Run only when changing an original companion. Community submissions remain
ordinary reviewed files in site/guides/community/.
"""
import argparse
import gzip
import hashlib
import json
import tarfile
from pathlib import Path

# Keep the initial collection stable so adding a new guide can retain its
# existing offline Release instead of duplicating all six archives.
INITIAL_COLLECTION = ('ocarina-of-time','majoras-mask','super-mario-world',
                      'pugsleys-scavenger-hunt','comix-zone','earthworm-jim')
ORIGINALS = INITIAL_COLLECTION + ('pitfall-the-mayan-adventure',)

def prepare(site: Path, destination: Path, chunk_size=4 * 1024 * 1024):
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / '.companions.tar.gz'
    manifest = {'version': 1, 'format': 'tar.gz', 'parts': [], 'files': []}
    with archive.open('wb') as raw, gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0,compresslevel=6) as compressed:
        with tarfile.open(fileobj=compressed,mode='w|') as tar:
            for slug in ORIGINALS:
                directory = site / 'guides' / slug
                if not (directory / 'guide.txt').is_file():
                    raise ValueError(f'Missing companion: {slug}')
                for path in sorted(directory.rglob('*')):
                    if not path.is_file() or path.is_symlink():
                        continue
                    name = path.relative_to(site).as_posix()
                    data = path.read_bytes()
                    manifest['files'].append({'path':name,'size':len(data),'sha256':hashlib.sha256(data).hexdigest()})
                    info = tar.gettarinfo(str(path),arcname=name)
                    info.uid=info.gid=info.mtime=0
                    info.uname=info.gname=''
                    info.mode=0o644
                    with path.open('rb') as handle: tar.addfile(info,handle)
    overall = hashlib.sha256()
    with archive.open('rb') as handle:
        index=0
        while block:=handle.read(chunk_size):
            name=f'companions.part-{index:03}'
            (destination/name).write_bytes(block)
            digest=hashlib.sha256(block).hexdigest()
            manifest['parts'].append({'path':name,'size':len(block),'sha256':digest})
            overall.update(block); index+=1
    manifest['sha256']=overall.hexdigest()
    (destination/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    archive.unlink()
    keep={part['path'] for part in manifest['parts']}
    for path in destination.glob('companions.part-*'):
        if path.name not in keep: path.unlink()
    print(json.dumps({'parts':len(keep),'files':len(manifest['files']),'compressedBytes':sum(p['size'] for p in manifest['parts'])}))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site',type=Path,default=Path('site'))
    parser.add_argument('--out',type=Path,default=Path('content'))
    args=parser.parse_args()
    prepare(args.site,args.out)
