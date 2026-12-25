#!/usr/bin/env python3
"""doom.zip for "Install from ZIP": pack.py freedoom1.wad [folder with Freedoom's COPYING.txt and CREDITS.txt]"""
import hashlib, sys, zipfile
from pathlib import Path
here = Path(__file__).resolve().parent; wad = Path(sys.argv[1]); docs = Path(sys.argv[2]) if len(sys.argv) > 2 else wad.parent
want = '7323bcc168c5a45ff10749b339960e98314740a734c30d4b9f3337001f9e703d'
data = wad.read_bytes(); got = hashlib.sha256(data).hexdigest()
if got != want: print(f'note: not the freedoom1.wad of version 0.13.0 ({got})', file=sys.stderr)
out = here.parent.parent / 'dist' / 'extras'; out.mkdir(parents=True, exist_ok=True)          # not in dist itself: what is there becomes part of the qTabGIS apps
files = {p.relative_to(here / 'plugin').as_posix(): p for p in (here / 'plugin').rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.wad'}
files |= {'freedoom1.wad': wad, 'licenses/freedoom-COPYING.txt': docs / 'COPYING.txt', 'licenses/freedoom-CREDITS.txt': docs / 'CREDITS.txt', 'licenses/engine-GPL-2.txt': here / 'engine' / 'LICENSE'}
with zipfile.ZipFile(out / 'doom.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for name, p in sorted(files.items()): z.writestr(zipfile.ZipInfo(f'qdoom/{name}', (2026, 1, 1, 0, 0, 0)), p.read_bytes(), zipfile.ZIP_DEFLATED)
print(f'{(out / "doom.zip").stat().st_size / 1e6:.1f} MB')
