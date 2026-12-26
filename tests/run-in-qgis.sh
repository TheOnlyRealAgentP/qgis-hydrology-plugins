#!/bin/sh
# Run tests/steps.py in the QGIS installed from Flathub, with its own throwaway profile.
here=$(cd "$(dirname "$0")/.." && pwd); out=${1:-/tmp/hydro-test}; mkdir -p "$out/profile"
timeout "${LIMIT:-150}" flatpak run --nosocket=wayland --socket=x11 --env=QT_QPA_PLATFORM=xcb --env=HYDRO_ROOT="$here" --env=HYDRO_OUT="$out" --env=HYDRO_STAY="$HYDRO_STAY" --env=HYDRO_PART="$HYDRO_PART" --env=HYDRO_LIST="$HYDRO_LIST" --env=HYDRO_STEPS="${HYDRO_STEPS:-steps}" --env=HYDRO_MAPS="${HYDRO_MAPS:-flood}" \
  org.qgis.qgis --profiles-path "$out/profile" --nologo --noversioncheck --code "$here/tests/in_qgis.py" > "$out/qgis.log" 2>&1
cat "$out/log.txt"
