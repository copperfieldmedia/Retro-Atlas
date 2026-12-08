"""Build reviewed owner editions from checksum-pinned GitHub Release ZIPs."""
import base64
import hashlib
import io
import json
import re
import shutil
import stat
import tempfile
import zipfile
import zlib
from oot_3d_patch import patch_oot_3d_for_site
from pathlib import Path, PurePosixPath

# Only the December 1 source release needs the compatibility patch. An
# independently updated owner archive must not receive this old patch again.
OOT_PATCH_SOURCE = '34e9fe3f9ecddf57dc973ff728b58ea82676be13721aefaac423150138112fc0'
OOT_FIXED_ZIP = 'Ocarina_of_Time_3D_World_Atlas_Edition_Fixes.zip'

MAX_ZIP = 250_000_000
MAX_HTML = 384 * 1024 * 1024
MAX_TOTAL = 400 * 1024 * 1024
MAX_ASSET = 16 * 1024 * 1024
NOTES = {'start_here.txt', 'source_notices.txt', 'third_party_notices.txt',
         'world_assembly_notes.md', 'atlas_objective_ledger.md', 'atlas_validation.json',
         'read_me.txt', 'readme.txt', 'credits.txt'}
BLOCK = re.compile(rb'<script type="application/octet-stream" id="([\w-]+)">\s*([A-Za-z0-9+/=]+)\s*</script>')
OOT_ENTRY = re.compile(rb'"([^"\r\n]+)":\{id:"(oot-embedded-\d+)",m:"([^"\r\n]+)",n:(\d+),z:([01])\}')
CARTRIDGE_FORMATS = {
    'ewj-cartridge': ('ewj', '__EWJ_ASSETS__'),
    'smw-cartridge': ('smw', '__SMW_ASSETS__'),
    'comix-cartridge': ('comix', '__COMIX_ASSETS__'),
    'pitfall-cartridge': ('pitfall', '__PITFALL_ASSETS__'),
    'pond-cartridge': ('pond', '__POND_ASSETS__'),
    'blues-cartridge': ('blues', '__BLUES_ASSETS__'),
    'dkc2-cartridge': ('dkc2', '__DKC2_ASSETS__'),
    'alttp-cartridge': ('alttp', '__ALTTP_ASSETS__'),
    'duke-cartridge': ('duke', '__DUKE_ASSETS__'),
    'draculax-cartridge': ('draculax', '__DRACULAX_ASSETS__'),
    'addams-cartridge': ('addams', '__ADDAMS_ASSETS__'),
    'smb3-cartridge': ('smb3', '__SMB3_ASSETS__'),
}
MIME = {'.webp': 'image/webp', '.png': 'image/png', '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.ogg': 'audio/ogg',
        '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.gz': 'application/octet-stream'}
PUGSLEY_MEDIA = {'image/png': '.png', 'image/webp': '.webp', 'audio/mpeg': '.mp3'}


def cartridge_asset_length(token):
    """Read esbuild's integer lengths (for example 24e3) without floats."""
    parts = token.split(b'e')
    # A valid media length cannot need more than eight decimal digits or a
    # positive exponent above seven. Bound both before integer arithmetic.
    if (len(parts) > 2 or not 1 <= len(parts[0]) <= 8 or not parts[0].isdigit()
            or (len(parts) == 2 and (len(parts[1]) != 1 or not parts[1].isdigit()
                                    or parts[1] > b'7'))):
        raise ValueError('Invalid or oversized cartridge asset length')
    size = int(parts[0]) * (10 ** int(parts[1]) if len(parts) == 2 else 1)
    if not 0 < size <= MAX_ASSET:
        raise ValueError('Invalid or oversized cartridge asset length')
    return size


def checked_html(raw, meta):
    if len(raw) != meta['sizeBytes'] or hashlib.sha256(raw).hexdigest() != meta['sha256']:
        raise ValueError('Owner ZIP checksum or size changed')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries = z.infolist()
        if not 1 <= len(entries) <= 12:
            raise ValueError('Owner ZIP has an unexpected file count')
        names, total, html = set(), 0, None
        for item in entries:
            name = item.filename
            if (item.is_dir() or item.orig_filename != name or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._ -]{0,159}', name)
                    or '..' in name or name.endswith(('.', ' ')) or name.casefold() in names
                    or stat.S_IFMT(item.external_attr >> 16) not in (0, stat.S_IFREG)
                    or item.flag_bits & 1 or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                raise ValueError('Owner ZIP contains an unsafe entry')
            names.add(name.casefold())
            total += item.file_size
            if total > MAX_TOTAL or item.file_size > MAX_HTML or item.file_size > max(1, item.compress_size)*250:
                raise ValueError('Owner ZIP exceeds expansion limits')
            if name == meta['htmlName']:
                html = z.read(item)
            elif name.casefold() in NOTES and item.file_size <= 2_000_000:
                z.read(item).decode('utf-8-sig')
            else:
                raise ValueError('Unexpected owner ZIP entry: '+name)
        if (html is None or len(html) != meta['htmlBytes'] or hashlib.sha256(html).hexdigest() != meta['htmlSha256']):
            raise ValueError('Owner HTML does not match the verified edition')
        if not re.match(rb'\s*<!doctype html>',html,re.I) or b'\x00' in html:
            raise ValueError('Owner HTML is not a complete document')
        html.decode('utf-8-sig')
        return html


def script(source, id):
    tag = re.compile(rb'<script id="'+id.encode()+rb'"(?: type="application/json")?>(.*?)</script>', re.S)
    matches = list(tag.finditer(source))
    if len(matches)!=1:
        raise ValueError('Unexpected owner loader: '+id)
    return matches[0]


def split_pugsley_assets(html, root):
    """Replace passive data URIs, retaining the original JSON keys and aliases."""
    # The Pugsley edition puts type before id; require that exact inert JSON tag.
    matches = list(re.finditer(rb'<script type="application/json" id="guide-assets">(.*?)</script>', html, re.S))
    if len(matches) != 1:
        raise ValueError('Unexpected Pugsley asset table')
    match = matches[0]

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate Pugsley asset key')
            result[key] = value
        return result

    assets = json.loads(match[1], object_pairs_hook=unique_object)
    if not isinstance(assets, dict) or not 1 <= len(assets) <= 5000:
        raise ValueError('Unexpected Pugsley asset manifest')
    updated, files, total = {}, {}, 0
    for key, value in assets.items():
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,160}', key) or not isinstance(value, str):
            raise ValueError('Invalid Pugsley asset entry')
        if value.startswith('@'):
            target = assets.get(value[1:])
            if not isinstance(target, str) or not target.startswith('data:'):
                raise ValueError('Invalid Pugsley asset alias')
            updated[key] = value
            continue
        data_uri = re.fullmatch(r'data:([^;,]+);base64,([A-Za-z0-9+/=]+)', value)
        if not data_uri or data_uri[1] not in PUGSLEY_MEDIA:
            raise ValueError('Unsupported Pugsley embedded media')
        # Bound the encoded allocation before decoding an individual asset.
        if len(data_uri[2]) > ((MAX_ASSET + 2) // 3) * 4:
            raise ValueError('Oversized Pugsley asset')
        data = base64.b64decode(data_uri[2], validate=True)
        if not 0 < len(data) <= MAX_ASSET:
            raise ValueError('Invalid Pugsley asset length')
        digest = hashlib.sha256(data).hexdigest()
        path = 'assets/rom-embedded/' + digest + PUGSLEY_MEDIA[data_uri[1]]
        updated[key] = path
        if path in files:
            continue
        total += len(data)
        if total > MAX_TOTAL:
            raise ValueError('Expanded Pugsley media exceeds limit')
        files[path] = data

    # All records and aliases are checked before emitting anything. Original
    # application code still resolves @aliases and keeps its loading="lazy".
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    table = json.dumps(updated, separators=(',', ':'), ensure_ascii=True).encode()
    source = html[:match.start(1)] + table + html[match.end(1):]
    (root / 'guide.txt').write_bytes(source)
    return len(files), total, len(source)


def split_ewj2_assets(html, root):
    """Externalize Jim 2's passive JSON media without changing guide code/data.

    This edition's original asset(path) returns path when the embedded record
    is absent. Emptying only its checked media table therefore uses the reader's
    existing image/media broker, including canvas images, with no JS rewrite.
    """
    table = script(html, 'embedded-assets')
    if not table[0].startswith(b'<script id="embedded-assets" type="application/json">'):
        raise ValueError('Unexpected Jim 2 passive asset table')
    resolver = b"function asset(path){if(!path)return'';if(!embedded[path])return path;"
    if html.count(resolver) != 1:
        raise ValueError('Unexpected Jim 2 asset resolver')
    script(html, 'guide-data')  # Require exactly one original guide data block.

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate Jim 2 asset key')
            result[key] = value
        return result

    assets = json.loads(table[1], object_pairs_hook=unique_object)
    if not isinstance(assets, dict) or not 1 <= len(assets) <= 5000:
        raise ValueError('Unexpected Jim 2 asset manifest')
    media = {'.png': 'image/png', '.webp': 'image/webp', '.ogg': 'audio/ogg'}
    files, total, names = {}, 0, set()
    for name, record in assets.items():
        if not isinstance(name, str):
            raise ValueError('Invalid Jim 2 asset path')
        path = PurePosixPath(name)
        if (not re.fullmatch(r'(?:assets|maps)/[A-Za-z0-9_./-]+', name)
                or any(part in ('.', '..') or part.startswith('.') for part in path.parts)
                or str(path) != name or name.casefold() in names):
            raise ValueError('Unsafe or duplicate Jim 2 asset path')
        names.add(name.casefold())
        if (not isinstance(record, dict) or set(record) != {'mime', 'b64'}
                or media.get(path.suffix) != record['mime']
                or not isinstance(record['b64'], str)):
            raise ValueError('Unsupported Jim 2 passive media')
        if len(record['b64']) > ((MAX_ASSET + 2) // 3) * 4:
            raise ValueError('Oversized Jim 2 asset')
        data = base64.b64decode(record['b64'], validate=True)
        if not 0 < len(data) <= MAX_ASSET:
            raise ValueError('Invalid Jim 2 asset length')
        valid_header = (
            path.suffix == '.png' and data.startswith(b'\x89PNG\r\n\x1a\n')
            or path.suffix == '.webp' and data.startswith(b'RIFF') and data[8:12] == b'WEBP'
            or path.suffix == '.ogg' and data.startswith(b'OggS')
        )
        if not valid_header:
            raise ValueError('Jim 2 media does not match its declared type')
        total += len(data)
        if total > MAX_TOTAL:
            raise ValueError('Expanded Jim 2 media exceeds limit')
        files[name] = data

    # Validate the entire table before any files are emitted. Keep all guide
    # JSON, application JS, inline font bytes, style and markup byte-identical.
    source = html[:table.start(1)] + b'{}' + html[table.end(1):]
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (root / 'guide.txt').write_bytes(source)
    return len(files), total, len(source)


def split_ruby_assets(html, root):
    """Externalize Ruby's passive media; retain its runtime in the inert HTML.

    The native battle scripts, WebAssembly, fonts and notices stay in the
    checksum-pinned embedded table. The original asset() resolver produces
    Blob URLs for those entries and relative paths for the extracted media.
    No application code or guide data is rewritten.
    """
    table = script(html, 'embedded-assets')
    if not table[0].startswith(b'<script id="embedded-assets" type="application/json">'):
        raise ValueError('Unexpected Ruby passive asset table')
    resolver = b"function asset(path){if(!path)return'';if(!E[path])return path;"
    if html.count(resolver) != 1:
        raise ValueError('Unexpected Ruby asset resolver')
    script(html, 'guide-data')

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate Ruby asset key')
            result[key] = value
        return result

    assets = json.loads(table[1], object_pairs_hook=unique_object)
    if not isinstance(assets, dict) or not 1 <= len(assets) <= 5000:
        raise ValueError('Unexpected Ruby asset manifest')
    media = {'.png': 'image/png', '.webp': 'image/webp',
             '.ogg': 'audio/ogg', '.wav': 'audio/x-wav'}
    retained_types = {
        'assets/battle/mgba.js': 'text/javascript',
        'assets/battle/ruby-battle.js': 'text/javascript',
        'assets/battle/mgba.wasm': 'application/wasm',
        'assets/battle/LICENSE-adapter.txt': 'text/plain',
        'assets/battle/LICENSE-mGBA.txt': 'text/plain',
        'assets/battle/NOTICE.txt': 'text/plain',
        'assets/fonts/AtkinsonHyperlegibleNext-Variable.ttf': 'font/ttf',
        'assets/fonts/ChakraPetch-Bold.ttf': 'font/ttf',
        'assets/fonts/ChakraPetch-SemiBold.ttf': 'font/ttf',
        'assets/fonts/atkinsonhyperlegiblenext-OFL.txt': 'text/plain',
        'assets/fonts/chakra-OFL.txt': 'text/plain',
    }
    required_runtime = {'assets/battle/mgba.js', 'assets/battle/ruby-battle.js',
                        'assets/battle/mgba.wasm'}
    files, retained, names, expanded = {}, {}, set(), 0
    for name, record in assets.items():
        if not isinstance(name, str):
            raise ValueError('Invalid Ruby asset path')
        path = PurePosixPath(name)
        if (not re.fullmatch(r'assets/[A-Za-z0-9_./-]+', name)
                or any(part in ('.', '..') or part.startswith('.') for part in path.parts)
                or str(path) != name or name.casefold() in names):
            raise ValueError('Unsafe or duplicate Ruby asset path')
        names.add(name.casefold())
        keep = name in retained_types
        expected = retained_types[name] if keep else media.get(path.suffix)
        if (expected is None or not isinstance(record, dict)
                or set(record) != {'mime', 'b64'} or record['mime'] != expected
                or not isinstance(record['b64'], str)):
            raise ValueError('Unsupported Ruby embedded asset')
        if len(record['b64']) > ((MAX_ASSET + 2) // 3) * 4:
            raise ValueError('Oversized Ruby asset')
        data = base64.b64decode(record['b64'], validate=True)
        if not 0 < len(data) <= MAX_ASSET:
            raise ValueError('Invalid Ruby asset length')
        expanded += len(data)
        if expanded > MAX_TOTAL:
            raise ValueError('Expanded Ruby assets exceed limit')
        if keep:
            if expected == 'application/wasm' and not data.startswith(b'\x00asm\x01\x00\x00\x00'):
                raise ValueError('Ruby runtime is not a WebAssembly module')
            if expected == 'font/ttf' and not data.startswith((b'\x00\x01\x00\x00', b'OTTO')):
                raise ValueError('Ruby font does not match its declared type')
            if expected in ('text/javascript', 'text/plain'):
                data.decode('utf-8')
                if b'\x00' in data:
                    raise ValueError('Ruby text asset contains a null byte')
            retained[name] = record
            continue
        valid_header = (
            path.suffix == '.png' and data.startswith(b'\x89PNG\r\n\x1a\n')
            or path.suffix == '.webp' and data.startswith(b'RIFF') and data[8:12] == b'WEBP'
            or path.suffix == '.wav' and data.startswith(b'RIFF') and data[8:12] == b'WAVE'
            or path.suffix == '.ogg' and data.startswith(b'OggS')
        )
        if not valid_header:
            raise ValueError('Ruby media does not match its declared type')
        files[name] = data
    if not required_runtime.issubset(retained):
        raise ValueError('Ruby battle runtime is incomplete')

    # All records are checked before publishing any output. Only this JSON
    # table changes; the rest of the exact reviewed HTML remains byte-identical.
    replacement = json.dumps(retained, separators=(',', ':'), ensure_ascii=True).encode()
    source = html[:table.start(1)] + replacement + html[table.end(1):]
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (root / 'guide.txt').write_bytes(source)
    return len(files), sum(len(data) for data in files.values()), len(source)


def split_embedded(html, root, kind):
    """Externalize only data/media. Keep SVG and fonts in the isolated HTML."""
    if kind == 'pugsley-rom':
        return split_pugsley_assets(html, root)
    if kind == 'ewj2-cartridge':
        return split_ewj2_assets(html, root)
    if kind == 'ruby-cartridge':
        return split_ruby_assets(html, root)
    if kind == 'oot-3d':
        loader_id = 'oot-offline-loader'
        loader = script(html,loader_id)
        records = [{'path':m[1].decode(),'id':m[2].decode(),'mime':m[3].decode(),
                    'bytes':int(m[4]),'codec':'deflate' if m[5]==b'1' else 'raw'}
                   for m in OOT_ENTRY.finditer(loader[1])]
    elif kind == 'pd-3d':
        loader_id = 'pd-asset-loader'
        records = json.loads(script(html,'pd-asset-manifest')[1])
    elif kind in CARTRIDGE_FORMATS:
        prefix, proxy_name = CARTRIDGE_FORMATS[kind]
        loader_id = prefix + '-offline-loader'
        loader = script(html, loader_id)
        entry = re.compile(rb'"([^"\r\n]+)":\{id:"(' + prefix.encode() + rb'-embedded-\d+)",m:"([^"\r\n]+)",n:(\d+(?:e\d+)?),z:([01])\}')
        records = [{'path':m[1].decode(),'id':m[2].decode(),'mime':m[3].decode(),
                    'bytes':cartridge_asset_length(m[4]),'codec':'deflate' if m[5]==b'1' else 'raw'}
                   for m in entry.finditer(loader[1])]
        if ('globalThis.' + proxy_name + '=new Proxy').encode() not in loader[1]:
            raise ValueError('Unexpected cartridge asset resolver')
    else:
        raise ValueError('Unknown owner atlas format')
    if not records or len(records)>5000:
        raise ValueError('Unexpected owner asset manifest')
    entries = {}
    for rec in records:
        entries.setdefault(rec['id'], []).append(rec)
    if len({r['path'] for r in records})!=len(records):
        raise ValueError('Duplicate owner asset')
    seen, paths, output, pos, total = set(), [], [], 0, 0
    for m in BLOCK.finditer(html):
        key=m[1].decode()
        if key not in entries:
            # This exact Ocarina edition has two unreferenced replaced blocks.
            if kind=='oot-3d' and key in {'oot-embedded-0745','oot-embedded-0165'}:
                output.extend((html[pos:m.start()],b'\n')); pos=m.end(); continue
            raise ValueError('Unexpected owner embedded asset')
        if key in seen:
            raise ValueError('Duplicate owner embedded asset')
        seen.add(key)
        group=entries[key]; rec=group[0]; name=rec['path']; path=PurePosixPath(name)
        if any({k:v for k,v in item.items() if k!='path'}!={k:v for k,v in rec.items() if k!='path'} for item in group):
            raise ValueError('Inconsistent owner asset aliases')
        if (not re.fullmatch(r'assets/[A-Za-z0-9_./-]+',name) or any(p in ('.','..') or p.startswith('.') for p in path.parts)
                or str(path)!=name or not 0<rec['bytes']<=MAX_ASSET):
            raise ValueError('Unsafe or oversized owner asset: '+name)
        if path.suffix not in MIME:
            # Reviewed Pond/Duke/Dracula X/Addams metadata stays inside
            # the checksum-pinned inert HTML. Only passive image/audio bytes
            # become public files; JSON is not externalised by this adapter.
            if kind in {'pond-cartridge', 'duke-cartridge', 'draculax-cartridge', 'addams-cartridge'} and path.suffix == '.json' and rec['mime'] == 'application/json':
                continue
            if path.suffix not in {'.svg','.txt','.ttf'}:
                raise ValueError('Unknown embedded asset type: '+name)
            continue
        expected=MIME[path.suffix]
        if rec['mime']!=expected and not (path.suffix=='.gz' and rec['mime']=='application/gzip'):
            raise ValueError('Unexpected media type: '+name)
        packed=base64.b64decode(m[2],validate=True)
        if rec.get('packedBytes',len(packed))!=len(packed):
            raise ValueError('Embedded packed size mismatch: '+name)
        if rec['codec']=='raw':
            data=packed
        elif rec['codec'] in ('deflate','zlib'):
            d=zlib.decompressobj(-15 if rec['codec']=='deflate' else 15)
            data=d.decompress(packed,rec['bytes']+1)
            if not d.eof or d.unused_data or d.unconsumed_tail:
                raise ValueError('Invalid embedded compression: '+name)
        else:
            raise ValueError('Unknown embedded compression: '+name)
        if len(data)!=rec['bytes'] or ('sha256' in rec and hashlib.sha256(data).hexdigest()!=rec['sha256']):
            raise ValueError('Embedded asset checksum or length mismatch: '+name)
        # The Ocarina 3D atlas was designed to decode its original PNGs from
        # embedded blocks. Externalizing each of them makes a world load
        # depend on hundreds of HTTP requests; a single rejected request
        # aborts the texture pass. Keep every terrain and backdrop PNG (and
        # all aliases for that block) in the exact original loader format.
        # They were length/codec checked above. Do NOT add their paths to
        # the hosted resolver: the original loader must return Blob URLs.
        if (kind == 'oot-3d' and rec['mime'] == 'image/png' and
                all(item['path'].startswith(('assets/maps/rom/textures/',
                                             'assets/maps/rom/backdrops/'))
                    for item in group)):
            if not data.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError('Invalid original atlas PNG: '+name)
            continue

        # Never publish active HTML, JS or SVG as same-origin files. Asset bytes
        # are pinned by the whole source HTML hash, not by an editable manifest.
        for item in group:
            alias=item['path']; ap=PurePosixPath(alias)
            if (not re.fullmatch(r'assets/[A-Za-z0-9_./-]+',alias) or any(p in ('.','..') or p.startswith('.') for p in ap.parts)
                    or str(ap)!=alias or ap.suffix!=path.suffix):
                raise ValueError('Unsafe owner asset alias: '+alias)
            total+=len(data)
            if total>MAX_TOTAL:
                raise ValueError('Expanded owner media exceeds limit')
            target=root/ap
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
            paths.append(alias)
        output.extend((html[pos:m.start()],b'\n'))
        pos=m.end()
    if seen!=set(entries):
        raise ValueError('Owner asset manifest is incomplete')
    output.append(html[pos:]); source=b''.join(output)
    loader=script(source,loader_id)
    keys=json.dumps(paths,separators=(',',':')).encode()
    if kind=='oot-3d' or kind in CARTRIDGE_FORMATS:
        variable = b'__OOT_ASSETS__' if kind=='oot-3d' else CARTRIDGE_FORMATS[kind][1].encode()
        hook=b'(()=>{const paths=new Set('+keys+b'),old=globalThis.'+variable+b';globalThis.'+variable+b'=new Proxy(old,{get(t,p,r){if(typeof p==="string"){const key=p.replace(/^\\.\\//,"").replace(/^\\//,"").split(/[?#]/)[0];if(paths.has(key))return key}return Reflect.get(t,p,r)}})})();'
    else:
        hook=b'(()=>{const paths=new Set('+keys+b'),api=window.__PD_ASSETS__,get=api.get.bind(api);api.get=p=>paths.has(p)?p:get(p)})();'
    if kind == 'addams-cartridge':
        # Addams already gives included evidence a named download in source.
        # Only the hosted delivery label changes; its application stays exact.
        hook += b'globalThis.__ADDAMS_OFFLINE__=false;'
    if kind == 'draculax-cartridge':
        # Its source screen uses this display flag to distinguish the complete
        # downloaded HTML from the hosted reader with externalised media.
        hook += b'globalThis.__DRACULAX_OFFLINE__=false;'
        # The reader sandbox permits downloads, not popup windows. Keep the
        # exact included JSON in its original loader and turn only links to
        # those resolved evidence blobs into clearly named downloads. External
        # citations continue to use the existing reader reference broker.
        evidence = {r['path']: PurePosixPath(r['path']).name for r in records
                    if re.fullmatch(r'assets/evidence/[A-Za-z0-9_/-]+\.json', r['path'])
                    and r['mime'] == 'application/json'}
        hook += (b'(()=>{const evidence=' + json.dumps(evidence, separators=(',', ':')).encode()
                 + b',urls=new Map(),assets=globalThis.__DRACULAX_ASSETS__;'
                   b'globalThis.__DRACULAX_ASSETS__=new Proxy(assets,{get(t,p,r){const value=Reflect.get(t,p,r);'
                   b'if(typeof p==="string"){const key=p.replace(/^\\.\\//,"").replace(/^\\//,"").split(/[?#]/)[0];'
                   b'if(Object.hasOwn(evidence,key)&&typeof value==="string"&&value.startsWith("blob:"))urls.set(value,evidence[key])}'
                   b'return value}});'
                   b'function adapt(root){const links=root.matches?.("a[href]")?[root]:[];'
                   b'links.push(...(root.querySelectorAll?.("a[href]")||[]));'
                   b'for(const link of links){const name=urls.get(link.getAttribute("href"));'
                   b'if(!name||link.getAttribute("download")===name)continue;'
                   b'link.setAttribute("download",name);link.removeAttribute("target");'
                   b'link.textContent="Download evidence JSON - "+name}}'
                   b'new MutationObserver(records=>{for(const record of records)for(const node of record.addedNodes)'
                   b'if(node.nodeType===1)adapt(node)}).observe(document.documentElement,{childList:true,subtree:true});'
                   b'adapt(document)})();')
    source=source[:loader.end()]+b'\n<script>'+hook+b'</script>\n'+source[loader.end():]
    (root/'guide.txt').write_bytes(source)
    return len(paths),total,len(source)


def pack_patched_owner(raw, source_meta, html, target):
    """Keep the verified self-contained HTML and any original text notes."""
    with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(target, 'w') as package:
        for item in source.infolist():
            data = html if item.filename == source_meta['htmlName'] else source.read(item)
            package.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)


def update_oot_download(destination, guide, source_meta, raw, html, *, publish, local):
    import os
    from release_assets import ReleaseAPI, REPOSITORY, archive_details, archive_url, stage_archive, publish_release

    with tempfile.TemporaryDirectory(prefix='retro-atlas-oot-') as temporary:
        target = Path(temporary) / OOT_FIXED_ZIP
        pack_patched_owner(raw, source_meta, html, target)
        size, digest = archive_details(target)
        if not 0 < size <= MAX_ZIP or len(html) > MAX_HTML:
            raise ValueError('Updated Ocarina archive exceeds the owner archive limits')
        tag = 'ocarina-of-time-fixes-' + digest[:24]
        url = archive_url(tag, target.name)
        if publish:
            if os.environ.get('GITHUB_REPOSITORY') != REPOSITORY:
                raise ValueError('Offline publication requires the trusted repository workflow')
            api = ReleaseAPI(os.environ.get('GITHUB_TOKEN', ''))
            staged = stage_archive(api, tag=tag, name=target.name, data=target,
                title='Ocarina of Time: 3D World Atlas fixes',
                body='Updated self-contained offline edition. Includes the Hyrule 3D atlas waypoint filters and corrected walkthrough ordering. Extract the ZIP and open the HTML file.')
            publish_release(api, staged['release_id'])
        if local:
            downloads = destination / 'downloads'
            downloads.mkdir(exist_ok=True)
            shutil.copy2(target, downloads / target.name)
        guide['previousDownloads'] = list(dict.fromkeys([guide['download'], *guide.get('previousDownloads', [])]))
        guide.update(download=('downloads/' + target.name if local else url), sizeBytes=size, downloadSha256=digest)
        guide['ownerArchive'] = {**source_meta, 'url': url, 'sizeBytes':size, 'sha256':digest,
                                 'htmlBytes':len(html), 'htmlSha256':hashlib.sha256(html).hexdigest()}
        print(f'Updated Ocarina offline archive verified: {size:,} bytes', flush=True)


def materialise_owner(destination,catalogue, *, publish=False, local=False):
    from release_assets import owned_archive_url
    from submissions import download_attachment
    for guide in catalogue['guides']:
        meta=guide.get('ownerArchive')
        if meta is None:
            continue
        slug=guide['id']
        if (guide.get('community') is not False or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,100}',slug)
                or slug.startswith('community-') or guide['entry']!=f'guides/{slug}/guide.txt'
                or not owned_archive_url(meta['url']) or guide['download']!=meta['url']
                or guide['sizeBytes']!=meta['sizeBytes'] or guide['downloadSha256']!=meta['sha256']
                or not re.fullmatch(r'[a-f0-9]{64}',meta['sha256']) or not re.fullmatch(r'[a-f0-9]{64}',meta['htmlSha256'])
                or not 0<meta['sizeBytes']<=MAX_ZIP or not 0<meta['htmlBytes']<=MAX_HTML):
            raise ValueError('Invalid owner archive metadata')
        raw=download_attachment(meta['url'])
        html=checked_html(raw,meta)
        if slug=='ocarina-of-time' and meta['format']=='oot-3d' and meta['htmlSha256']==OOT_PATCH_SOURCE:
            html=patch_oot_3d_for_site(html)
            update_oot_download(destination, guide, meta, raw, html, publish=publish, local=local)
        del raw
        root=destination/'guides'/slug
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        count,total,reader=split_embedded(html,root,meta['format'])
        if total+reader>guide['hostedBytes']:
            raise ValueError('Owner guide exceeds its declared hosting budget')
        print(f'Owner atlas verified: {slug}, {count} external assets, {total+reader:,} hosted bytes',flush=True)
