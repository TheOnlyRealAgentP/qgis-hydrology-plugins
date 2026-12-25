#!/bin/sh
# Data for the hydrology sheets: terrain and flood peaks from the USGS, names and lakes from OpenStreetMap.
# Usage: get_hydro.sh      (needs the GDAL programs; without them it uses the ones of the QGIS Flatpak)
cd "$(dirname "$0")/data" || exit 1; mkdir -p hydro/peaks
S3=/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current
export GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR CPL_VSIL_CURL_ALLOWED_EXTENSIONS=.tif GDAL_HTTP_MAX_RETRY=4 GDAL_HTTP_RETRY_DELAY=3 GDAL_NUM_THREADS=4
command -v gdalwarp >/dev/null && gdal() { "$@"; } || gdal() { p=$1; shift; flatpak run --share=network --filesystem=home --command=$p org.qgis.qgis "$@"; }
# the whole basin of the Provo River in 10 m cells, in four strips at the same time
strip() { [ -s "hydro/basin$1.tif" ] || { gdal gdalwarp -q -overwrite -multi -t_srs EPSG:26912 -te 430000 $2 515000 $3 -tr 10 10 -r bilinear -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES $S3/n41w112/USGS_13_n41w112.tif $S3/n41w111/USGS_13_n41w111.tif hydro/part$1.tif && mv hydro/part$1.tif hydro/basin$1.tif; }; }
if [ ! -s hydro/basin.tif ]; then
  strip 1 4445000 4461750 & strip 2 4461750 4478500 & strip 3 4478500 4495250 & strip 4 4495250 4512000 & wait
  gdal gdal_merge.py -q -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES -o hydro/basin.part.tif hydro/basin1.tif hydro/basin2.tif hydro/basin3.tif hydro/basin4.tif && mv hydro/basin.part.tif hydro/basin.tif && rm hydro/basin[1-4].tif
fi
# the tiles come from get_terrain.sh
for n in 37 38 39 40; do [ -s tiles/n${n}w108.tif ] || gdal gdal_translate -q -outsize 6.25% 6.25% -r average -co COMPRESS=DEFLATE -co PREDICTOR=3 "$S3/n${n}w108/USGS_13_n${n}w108.tif" tiles/n${n}w108.tif & done; wait
[ -s hydro/utah_wide_shade.tif ] || { gdal gdalwarp -q -overwrite -r average -t_srs EPSG:26912 -te 0 4060000 900000 4690000 -tr 200 200 tiles/n*.tif hydro/wide.tif && gdal gdaldem hillshade -q -multidirectional -z 4 -co COMPRESS=DEFLATE -co TILED=YES hydro/wide.tif hydro/utah_wide_shade.tif && rm hydro/wide.tif; }
[ -s hydro/osm.json ] || curl -sSf --retry 4 -m 150 -A "map-build-script/1.0" --data-urlencode 'data=[out:json][timeout:120][bbox:40.15,-111.83,40.76,-110.81];(way["natural"="water"]["name"];relation["natural"="water"]["name"];way["natural"="water"]["water"~"lake|reservoir"];way["highway"~"^(motorway|trunk|primary|secondary)$"];node["place"~"^(city|town|village|hamlet)$"];node["natural"="peak"]["name"]["ele"];);out geom;' https://overpass-api.de/api/interpreter -o hydro/osm.json
U=https://waterservices.usgs.gov/nwis/site; P=https://nwis.waterdata.usgs.gov/nwis/peak
[ -s hydro/sites.rdb ] || curl -sSf --retry 3 -o hydro/sites.rdb "$U/?format=rdb&stateCd=ut&siteType=ST&hasDataTypeCd=pk&siteOutput=expanded"
[ -s hydro/series.rdb ] || curl -sSf --retry 3 -o hydro/series.rdb "$U/?format=rdb&stateCd=ut&siteType=ST&seriesCatalogOutput=true&outputDataTypeCd=pk"
# stations with 20 or more yearly peaks, one small file for each, a few at a time
awk -F'\t' '/^agency_cd/ { for (i = 1; i <= NF; i++) if ($i == "count_nu") n = i } /^USGS/ && $n >= 20 { print $2 }' hydro/series.rdb | sort -u > hydro/long.txt
xargs -P 6 -I{} sh -c '[ -s hydro/peaks/{}.rdb ] || curl -sSf --retry 3 -o hydro/peaks/{}.rdb "'$P'?site_no={}&agency_cd=USGS&format=rdb"' < hydro/long.txt
echo "stations $(ls hydro/peaks | wc -l) of $(wc -l < hydro/long.txt)"
