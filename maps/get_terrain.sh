#!/bin/sh
# Terrain for the Utah maps, read straight out of the USGS 1/3 arc-second tiles: only the parts and the detail that are needed.
# Usage: get_terrain.sh      (needs the GDAL programs; without them it uses the ones of the QGIS Flatpak)
cd "$(dirname "$0")/data" || exit 1; mkdir -p tiles
S3=/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current
export GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR CPL_VSIL_CURL_ALLOWED_EXTENSIONS=.tif GDAL_HTTP_MAX_RETRY=4 GDAL_HTTP_RETRY_DELAY=3
command -v gdalwarp >/dev/null && gdal() { "$@"; } || gdal() { p=$1; shift; flatpak run --share=network --filesystem=home --command=$p org.qgis.qgis "$@"; }
area() { # file xmin ymin xmax ymax cell_m tile...
  out=$1; x0=$2 y0=$3 x1=$4 y1=$5 c=$6; shift 6; [ -s "$out" ] && return; in=; for t in "$@"; do in="$in $S3/$t/USGS_13_$t.tif"; done
  gdal gdalwarp -q -overwrite -t_srs EPSG:26912 -te $x0 $y0 $x1 $y1 -tr $c $c -r bilinear -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES $in "part.$out" && mv "part.$out" "$out"; echo "$out"; }
small() { # tile percent
  [ -s "tiles/$1.tif" ] || { gdal gdal_translate -q -outsize "$2" "$2" -r average -co COMPRESS=DEFLATE -co PREDICTOR=3 "$S3/$1/USGS_13_$1.tif" "tiles/part.$1.tif" && mv "tiles/part.$1.tif" "tiles/$1.tif"; }; }
area provo.tif 438000 4447000 458000 4462500 6 n41w112
area zion.tif 320000 4118000 336000 4131500 8 n38w113 n38w114
for n in 37 38 39 40 41 42 43; do for w in 108 109 110 111 112 113 114 115 116 117; do
  p=6.25%; [ $w = 108 ] && [ $n -lt 41 ] && continue; [ $n -ge 40 ] && [ $n -le 42 ] && [ $w -ge 111 ] && [ $w -le 114 ] && p=12.5%
  small n${n}w$w $p & [ $((w % 2)) = 0 ] && wait; done; wait; echo "row $n"; done
ls tiles/n*.tif > tiles/list.txt
warp() { gdal gdalwarp -q -overwrite -r average -co COMPRESS=DEFLATE -co TILED=YES "$@"; }
shade() { gdal gdaldem hillshade -q -multidirectional -z "$3" -co COMPRESS=DEFLATE -co TILED=YES "$1" "$2"; }
[ -s utah_dem.tif ] || warp -t_srs EPSG:26912 -te 20000 4070000 760000 4680000 -tr 200 200 -ot Int16 -co PREDICTOR=2 tiles/n*.tif utah_dem.tif
[ -s utah_shade.tif ] || shade utah_dem.tif utah_shade.tif 4
[ -s wasatch_shade.tif ] || { warp -t_srs EPSG:26912 -te 290000 4397000 538000 4600000 -tr 100 100 tiles/n4*.tif tiles/front.tif && shade tiles/front.tif wasatch_shade.tif 3; }
echo "terrain done"
