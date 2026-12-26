#!/usr/bin/env python3
"""One zip per plugin in dist/, ready for "Install from ZIP" in QGIS. Each carries its own copy of the shared code and engine.
Also writes plugins.xml, the list QGIS reads when this repository is added under Plugins > Settings: publish the zips as release vVERSION with it.
"""
import configparser
import datetime
import os
import sys
import zipfile
from xml.sax.saxutils import escape, quoteattr
from pathlib import Path

root = Path(__file__).resolve().parent.parent; out = root / 'dist'; out.mkdir(exist_ok=True)
web = 'https://github.com/TheOnlyRealAgentP/qgis-hydrology-plugins'; raw = web.replace('github.com', 'raw.githubusercontent.com') + '/main'
files_at = os.environ.get('ZIPS_AT', web + '/releases/download/v{version}'); listed = []       # ZIPS_AT: another address, for tests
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
    ini = configparser.ConfigParser(interpolation=None); ini.read(plugin / 'metadata.txt', encoding='utf-8'); m = ini['general']; v = m['version']
    tags = dict(description=m['description'], about=m['about'], version=v, qgis_minimum_version=m['qgisMinimumVersion'], qgis_maximum_version=m['qgisMaximumVersion'], supports_qt6='True',
                homepage=m['homepage'], tracker=m['tracker'], repository=m['repository'], changelog=m['changelog'], category=m['category'], tags=m['tags'], author_name=m['author'], uploaded_by=m['author'],
                file_name=f'{plugin.name}.zip', download_url=f'{files_at.format(version=v)}/{plugin.name}.zip', icon=f'{raw}/plugins/{plugin.name}/{m["icon"]}', update_date=datetime.date.today().isoformat(), experimental='False', deprecated='False')
    listed.append(f'  <pyqgis_plugin name={quoteattr(m["name"])} version={quoteattr(v)}>\n' + ''.join(f'    <{k}>{escape(x)}</{k}>\n' for k, x in tags.items()) + '  </pyqgis_plugin>\n')
Path(os.environ.get('LIST', root / 'plugins.xml')).write_text('<?xml version="1.0" encoding="UTF-8"?>\n<plugins>\n' + ''.join(listed) + '</plugins>\n', encoding='utf-8')
