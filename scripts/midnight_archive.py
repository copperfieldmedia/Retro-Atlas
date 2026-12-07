"""Build Retro Atlas's self-contained Midnight Cabinet companion."""
import base64
import io
import os
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from release_assets import ReleaseAPI, archive_details, archive_url, publish_release, stage_archive

SLUG = 'polybius'
ENTRY = f'guides/{SLUG}/guide.txt'
ZIP_NAME = 'Polybius_Interruption_Edition.zip'
HTML_NAME = 'Polybius - Interruption.html'
MEDIA = {
    'assets/cabinet.webp': 'image/webp',
    'assets/closed-circuit.mp3': 'audio/mpeg',
}


def make_archive(destination):
    entry = destination / ENTRY
    html = entry.read_text(encoding='utf-8')
    for filename, mime in MEDIA.items():
        source = f'src="{filename}"'
        if html.count(source) != 1:
            raise ValueError(f'Midnight Cabinet asset reference missing or duplicated: {filename}')
        data = base64.b64encode((entry.parent / filename).read_bytes()).decode('ascii')
        html = html.replace(source, f'src="data:{mime};base64,{data}"')
    buffer = io.BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_STORED) as archive:
        archive.writestr(ZipInfo(HTML_NAME, (2026, 12, 7, 0, 0, 0)), html.encode('utf-8'))
        archive.writestr(ZipInfo('READ ME.txt', (2026, 12, 7, 0, 0, 0)),
                         b'POLYBIUS / INTERRUPTION\nOpen the HTML in a browser. It runs offline.\n')
    return buffer.getvalue()


def prepare_midnight_archive(destination, catalogue, *, publish=False, local=False):
    guide = next((guide for guide in catalogue['guides'] if guide['id'] == SLUG), None)
    if guide is None:
        return
    if guide.get('entry') != ENTRY or guide.get('community') is not False:
        raise ValueError('Unexpected Midnight Cabinet catalogue entry')
    data = make_archive(destination)
    size, digest = archive_details(data)
    tag = 'polybius-interruption-' + digest[:20]
    url = archive_url(tag, ZIP_NAME)
    if (guide.get('download'), guide.get('downloadSha256'), guide.get('sizeBytes')) != (url, digest, size):
        raise ValueError('Midnight Cabinet release metadata does not match the offline edition')
    if local:
        folder = destination / 'downloads'
        folder.mkdir(exist_ok=True)
        (folder / ZIP_NAME).write_bytes(data)
        guide['download'] = 'downloads/' + ZIP_NAME
    if publish:
        if os.environ.get('GITHUB_REPOSITORY') != 'copperfieldmedia/Retro-Atlas':
            raise ValueError('Offline publication requires the trusted repository workflow')
        api = ReleaseAPI(os.environ.get('GITHUB_TOKEN', ''))
        staged = stage_archive(api, tag=tag, name=ZIP_NAME, data=data,
                               title='Polybius · Interruption Edition',
                               body='The self-contained Midnight Cabinet operator dossier inspired by the arcade legend. Unzip and open the HTML in a browser. Includes the original soundtrack and cover artwork.')
        publish_release(api, staged['release_id'])
        print(f'Midnight Cabinet offline archive verified: {size:,} bytes', flush=True)
