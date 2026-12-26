#!/bin/sh
# Installs the packed plugins from a small web server on this computer into an empty QGIS profile. Usage: tests/install.sh OUT (a new folder)   or   tests/install.sh OUT web (from GitHub)
here=$(cd "$(dirname "$0")/.." && pwd); out=$1; [ -e "$out/profile" ] && { echo "$out was used already: choose a new folder"; exit 1; }; mkdir -p "$out/www"
if [ "$2" = web ]; then at=https://raw.githubusercontent.com/TheOnlyRealAgentP/qgis-hydrology-plugins/main/plugins.xml
else at=http://127.0.0.1:8765/plugins.xml; ZIPS_AT=http://127.0.0.1:8765 LIST="$out/www/plugins.xml" python3 "$here/scripts/pack.py"; cp "$here"/dist/*.zip "$out/www/"; python3 -m http.server 8765 --bind 127.0.0.1 --directory "$out/www" 2> "$out/web.log" & fi
HYDRO_PART=$2 HYDRO_LIST=$at HYDRO_STEPS=steps_install sh "$here/tests/run-in-qgis.sh" "$out"; [ "$2" = web ] || kill $!
