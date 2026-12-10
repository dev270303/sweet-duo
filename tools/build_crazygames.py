"""Build a CrazyGames upload for one Game Room game.

    py tools/build_crazygames.py ludo        (or: python3 tools/build_crazygames.py ludo)

Writes dist/crazygames/<game>/ (index.html + the shared scripts it uses) and
dist/crazygames-<game>.zip, ready to upload in the CrazyGames Developer Portal.

What changes compared with the GitHub Pages page:
  * the CrazyGames SDK v3 script is added before the game's own scripts
    (crazy.js picks it up; without it crazy.js does nothing),
  * the "All games" link back to the Sweet Duo hub is removed (other games are not in the upload),
  * if vendor/peerjs.min.js exists, PeerJS is loaded from the upload instead of unpkg.com.
"""
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SDK_TAG = '<script src="https://sdk.crazygames.com/crazygames-sdk-v3.js"></script>\n'
PEERJS_CDN = 'https://unpkg.com/peerjs@1.5.4/dist/peerjs.min.js'


def build(game: str) -> Path:
    page = ROOT / f'{game}.html'
    if not page.exists():
        sys.exit(f'No such game page: {page.name}')
    html = page.read_text(encoding='utf-8')
    if 'crazy.js' not in html:
        sys.exit(f'{page.name} is not wired for CrazyGames yet (it does not load crazy.js).')

    out = ROOT / 'dist' / 'crazygames' / game
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    # SDK first, before any game script
    first_script = html.index('<script')
    html = html[:first_script] + SDK_TAG + html[first_script:]

    # no link to the hub page, which is not part of this upload
    html = re.sub(r'\s*<a class="back" href="\./">[^<]*</a>', '', html)

    vendored = ROOT / 'vendor' / 'peerjs.min.js'
    if vendored.exists():
        html = html.replace(PEERJS_CDN, 'peerjs.min.js')
        shutil.copy2(vendored, out / 'peerjs.min.js')

    (out / 'index.html').write_text(html, encoding='utf-8', newline='\n')

    # copy the local scripts the page loads (relative paths only)
    for src in re.findall(r'<script\b[^>]*\ssrc="([^":]+)"', html):
        if (out / src).exists():
            continue
        (out / src).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / src, out / src)

    zpath = ROOT / 'dist' / f'crazygames-{game}.zip'
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.rglob('*')):
            z.write(f, f.relative_to(out).as_posix())

    files = sorted(p.name for p in out.iterdir())
    size = sum(p.stat().st_size for p in out.iterdir())
    print(f'Built {out.relative_to(ROOT)}: {", ".join(files)} ({size / 1024:.0f} KB)')
    print(f'Zip:  {zpath.relative_to(ROOT)}')
    if PEERJS_CDN in html:
        print('Note: PeerJS still loads from unpkg.com (add vendor/peerjs.min.js to bundle it).')
    return out


if __name__ == '__main__':
    build(sys.argv[1] if len(sys.argv) > 1 else 'ludo')
