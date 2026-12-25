#!/bin/sh
# Data for the futuristic and retro posters (PS-7 to PS-12). Run get_terrain.sh, get_data.sh and get_posters.sh first, then this, then:
#   python3 prepare_retro.py          (numpy and GDAL; or: flatpak run --filesystem=home --command=python3 org.qgis.qgis prepare_retro.py)
set -e; mkdir -p "$(dirname "$0")/data/retro"; cd "$(dirname "$0")/data/retro"; UA=map-build-script/1.0
TNM=/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1/TIFF/current
command -v gdalwarp >/dev/null && gdal() { "$@"; } || gdal() { p=$1; shift; flatpak run --share=network --filesystem=home --command=$p org.qgis.qgis "$@"; }
get() { [ -s "$1" ] || curl -sSfL --retry 4 -m 170 -A $UA -o "$1" "$2"; }
osm() { [ -s "$1" ] || curl -sSf --retry 4 -m 120 -A $UA --data-urlencode "data=[out:json][timeout:90];$2out geom;" https://overpass-api.de/api/interpreter -o "$1"; }
cut() { [ -s "$1" ] || gdal gdalwarp -q -t_srs EPSG:26912 -te $3 $4 $5 $6 -tr $7 $7 -r average -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES $TNM/$2/USGS_1_$2.tif "$1"; }
# PS-7 Mars: heights measured by the laser altimeter on Mars Global Surveyor, 32 cells to a degree
get mola32.img https://pds-geosciences.wustl.edu/mgs/mgs-m-mola-5-megdr-l3-v1/mgsl_300x/meg032/megt90n000fb.img
# PS-8 Manhattan: building outlines and roof heights, City of New York
get nyc.json "https://data.cityofnewyork.us/resource/5zhs-2jue.json?\$select=the_geom,height_roof,ground_elevation,name,base_bbl&\$limit=80000&\$where=within_box(the_geom,40.785,-74.024,40.696,-73.940)%20AND%20starts_with(base_bbl,%271%27)"
get nyc_shore.json https://data.cityofnewyork.us/resource/gthc-hcne.geojson
# PS-9 Grand Canyon and PS-10 Wasatch: USGS terrain
cut canyon.tif n37w113 374000 3987000 411000 4018000 20
cut wasatch.tif n41w112 416000 4436000 480000 4508000 40
osm canyon.json '(way["waterway"="river"]["name"="Colorado River"](35.95,-112.35,36.30,-111.95);node["natural"="peak"]["name"](35.98,-112.30,36.27,-111.98);node["tourism"="viewpoint"]["name"](35.98,-112.30,36.27,-111.98);node["place"]["name"](35.98,-112.30,36.27,-111.98););'
osm peaks.json 'node["natural"="peak"]["name"](40.05,-111.90,40.70,-111.30);'
# PS-11 Great Salt Lake
osm gsl.json 'relation["natural"="water"]["name"="Great Salt Lake"];'
osm gsl_lines.json '(way["waterway"="river"]["name"~"Bear River|Weber River|Jordan River|Ogden River"](40.50,-113.20,41.85,-111.70);way["railway"="rail"]["usage"="main"](40.50,-113.20,41.85,-111.70);node["place"="island"](40.6,-113.2,41.8,-111.8););'
# PS-12 Utah: land cover, one cell in ten
get nlcd_utah.tif 'https://www.mrlc.gov/geoserver/mrlc_download/wcs?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mrlc_download__NLCD_2021_Land_Cover_L48&subset=X(-1600000,-1030000)&subset=Y(1600000,2300000)&format=image/geotiff&scaleFactor=0.1'
echo "data for PS-7 to PS-12 done"
