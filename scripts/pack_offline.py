"""Recreate self-contained guide ZIPs from hosted assets without duplicate binaries in Git.

Example: python3 scripts/pack_offline.py --site site --templates offline-templates --out dist/downloads
"""
from pathlib import Path
import argparse, base64, hashlib, json, re, zipfile, zlib

MARKER=re.compile(r'@@RETRO_ASSET__([\w-]+)@@')

def pack_guide(site, templates, out, slug):
    meta=json.loads((templates/(slug+'.json')).read_text())
    template=(templates/(slug+'.html.tpl')).read_text()
    archive=out/(slug+'.zip')
    out.mkdir(parents=True,exist_ok=True)
    html_hash=hashlib.sha256()
    html_size=0
    def write_part(stream,data):
        nonlocal html_size
        stream.write(data)
        html_hash.update(data)
        html_size+=len(data)
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        with z.open(meta['filename'],'w',force_zip64=True) as stream:
            pos=0
            for match in MARKER.finditer(template):
                write_part(stream,template[pos:match.start()].encode())
                asset=meta['assets'][match.group(1)]
                raw=(site/'guides'/slug/asset['path']).read_bytes()
                if len(raw)!=asset['size']:
                    raise ValueError(f"Asset size changed: {slug}/{asset['path']}")
                if 'encodedPath' in asset:
                    # Preserve supplied deflate bytes when another compressor
                    # produced them, while proving they represent this asset.
                    encoded=(site/'guides'/slug/asset['encodedPath']).read_bytes()
                    if (len(encoded)!=asset['encodedSize'] or
                            hashlib.sha256(encoded).hexdigest()!=asset['encodedSha256']):
                        raise ValueError(f"Preserved asset checksum changed: {slug}/{asset['path']}")
                    decoded=zlib.decompress(encoded,-15) if asset['compressed'] else encoded
                    if decoded!=raw:
                        raise ValueError(f"Preserved asset content changed: {slug}/{asset['path']}")
                    raw=encoded
                elif asset['compressed']:
                    compressor=zlib.compressobj(9,zlib.DEFLATED,-15)
                    raw=compressor.compress(raw)+compressor.flush()
                write_part(stream,base64.b64encode(raw))
                pos=match.end()
            write_part(stream,template[pos:].encode())
        if meta.get('preserveSourceBytes') and html_hash.hexdigest()!=meta['sourceSha256']:
            raise ValueError(f"The reconstructed offline HTML differs from the supplied source: {slug}")
        readme=(f"{meta['filename']}\n\nExtract this ZIP, then open the HTML file in your browser. "
                "All guide artwork, maps, fonts and audio are included in that one file. "
                "Use the guide's visible Start/Resume control to enable audio. "
                "Music and menu effects have separate controls.\n\n"
                "Progress is stored in the browser. Export a progress backup from your old copy "
                "and import it here when changing copies, websites or browsers. Research links require internet access.\n\n"
                "Unofficial fan-made guide. Original game assets belong to their respective rights holders. "
                "See Sources/Credits inside the guide.\n")
        # Fixed metadata makes identical guide contents produce identical ZIPs,
        # allowing verified Release assets to be reused on later deployments.
        info=zipfile.ZipInfo('READ_ME.txt',date_time=(1980,1,1,0,0,0))
        info.compress_type=zipfile.ZIP_DEFLATED
        info.external_attr=0o100644 << 16
        z.writestr(info,readme,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(archive) as z:
        bad=z.testzip()
        if bad:raise ValueError('Corrupt ZIP member: '+bad)
    return {'id':slug,'download':'downloads/'+slug+'.zip','sizeBytes':archive.stat().st_size,
            'htmlSizeBytes':html_size,'htmlSha256':html_hash.hexdigest()}

def pack_all(site,templates,out):
    return [pack_guide(site,templates,out,p.stem) for p in sorted(templates.glob('*.json'))]

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site',type=Path,required=True)
    parser.add_argument('--templates',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--guide',action='append')
    args=parser.parse_args()
    slugs=args.guide or [p.stem for p in sorted(args.templates.glob('*.json'))]
    reports=[]
    for slug in slugs:
        report=pack_guide(args.site,args.templates,args.out,slug)
        reports.append(report)
        print(json.dumps(report),flush=True)
    (args.out/'download-sizes.json').write_text(json.dumps(reports,indent=2))
