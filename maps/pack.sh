#!/bin/sh
# Copies the three projects and only the data they use into build/showcase, ready to open on any device.
cd "$(dirname "$0")/data" || exit 1
out=../../build/showcase; mkdir -p $out
for z in *.qgz; do
  cp "$z" $out/
  unzip -p "$z" '*.qgs' | grep -oE '<datasource>\./[^|<]*' | sed 's/<datasource>\.\///'
done | sort -u | while read -r f; do cp "$f" $out/; done
cp kickapoo_rating.csv $out/ 2>/dev/null
if for z in $out/*.qgz; do unzip -p "$z"; done | grep -aq /home/; then echo 'a project still has a path from this computer' >&2; exit 1; fi
du -sh $out
