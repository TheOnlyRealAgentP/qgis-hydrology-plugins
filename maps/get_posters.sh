#!/bin/sh
# Data for the six posters. Run get_terrain.sh and get_data.sh first (they fetch the USGS tiles and the Natural Earth lakes), then this, then:
#   python3 prepare_posters.py          (numpy and GDAL; or: flatpak run --filesystem=home --command=python3 org.qgis.qgis prepare_posters.py)
set -e; cd "$(dirname "$0")/data"; mkdir -p posters
UA=map-build-script/1.0; TILE=/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/n41w112/USGS_13_n41w112.tif
USGS=https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage
osm() { [ -s "$1" ] || curl -sSf --retry 4 -m 120 -A $UA --data-urlencode "data=[out:json][timeout:90][bbox:$2];($3);out geom;" https://overpass-api.de/api/interpreter -o "$1"; }
bear() { # name xmin ymin width height, in meters; the server is busy at times, so ask again until a picture comes
  while ! head -c 2 "posters/bear_$1.tif" 2>/dev/null | grep -q 'II\|MM'; do curl -s -m 60 -o "posters/bear_$1.tif" "$USGS?bbox=$2,$3,$(($2 + $4)),$(($3 + $5))&bboxSR=26912&imageSR=26912&size=$(($4 / 4)),$(($5 / 4))&format=tiff&pixelType=F32&interpolation=RSP_BilinearInterpolation&f=image"; sleep 1; done; }
# PS-2 Bear River: 4 m cells
bear sw 481600 4604600 5400 7200; bear se 487000 4604600 5400 7200; bear nw 481600 4611800 5400 7200; bear ne 487000 4611800 5400 7200
bear see 492400 4604600 3240 7200; bear nee1 492400 4611800 3240 3600; bear nee2 492400 4615400 3240 3600
osm bear.json 41.57,-111.25,41.74,-111.06 'way["waterway"];node["place"];'
# PS-3 rivers: HydroRIVERS (Lehner and Grill, 2013)
[ -s hydrorivers_na.zip ] || curl -sSfL --retry 5 -A $UA -o hydrorivers_na.zip https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_na_shp.zip
# PS-5 earthquakes: the server gives 20,000 at a time
quakes() { [ -s "posters/q$1.csv" ] || curl -sSf --retry 4 -m 100 -o "posters/q$1.csv" "https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&minmagnitude=5.5&starttime=$1-01-01&endtime=$2&orderby=time-asc"; }
quakes 1976 1988-01-01; quakes 1988 1998-01-01; quakes 1998 2006-01-01; quakes 2006 2012-01-01; quakes 2012 2019-01-01; quakes 2019 2026-12-24
# PS-6 Timpanogos: more ground to the east, because the shadows come from there
command -v gdalwarp >/dev/null && gdal() { "$@"; } || gdal() { p=$1; shift; flatpak run --share=network --filesystem=home --command=$p org.qgis.qgis "$@"; }
[ -s timp_wide.tif ] || gdal gdalwarp -q -t_srs EPSG:26912 -te 435000 4456000 470000 4485000 -tr 8 8 -r cubic -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES $TILE timp_wide.tif
[ -s posters/timp.tif ] || gdal gdalwarp -q -te 435000 4461000 457000 4485000 -tr 8 8 -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES timp_wide.tif posters/timp.tif
osm posters/timp.json 40.31,-111.75,40.49,-111.52 'way["highway"];way["natural"="water"];way["waterway"~"river|stream"];node["natural"~"peak|saddle|spring"];node["waterway"="waterfall"];node["place"];'
echo "poster data done"
