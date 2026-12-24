#!/usr/bin/env python3
"""One zip per plugin in dist/, ready for "Install from ZIP" in QGIS. Each carries its own copy of the shared code and engine."""
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent; out = root / 'dist'; out.mkdir(exist_ok=True)
for old in out.glob('*.zip'):
    old.unlink()
for plugin in sorted((root / 'plugins').iterdir()):
    if not (plugin / 'metadata.txt').exists():
        continue
    files = {f'{plugin.name}/{p.name}': p for p in plugin.iterdir() if p.is_file()}
    files |= {f'{plugin.name}/hydro/{p.relative_to(root / "hydro").as_posix()}': p for p in (root / 'hydro').rglob('*') if p.is_file()}
    files[f'{plugin.name}/LICENSE'] = root / 'LICENSE'
    with zipfile.ZipFile(out / f'{plugin.name}.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, p in sorted(files.items()):
            if '__pycache__' not in name and not name.endswith('.pyc'):
                z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), p.read_bytes(), zipfile.ZIP_DEFLATED)
    print(f'{plugin.name}.zip  {(out / (plugin.name + ".zip")).stat().st_size / 1024:,.0f} KB', file=sys.stderr)
