#!/bin/sh
# Fetch the open data the maps are drawn from. Usage: get_data.sh      (needs curl and python3 with pyproj)
set -e; cd "$(dirname "$0")/data"
dem() { # file service epsg xmin ymin width_m height_m cell_m
  curl -sS --retry 4 -m 200 -o "$1" "$2/exportImage?bbox=$4,$5,$(($4 + $6)),$(($5 + $7))&bboxSR=$3&imageSR=$3&size=$(($6 / $8)),$(($7 / $8))&format=tiff&pixelType=F32&interpolation=RSP_BilinearInterpolation&f=image"; rm -f "$1.aux.xml"; }
osm() { # file south,west,north,east what
  curl -sS --retry 4 -m 120 -A "map-build-script/1.0" --data-urlencode "data=[out:json][timeout:90][bbox:$2];($3;);out geom;" https://overpass-api.de/api/interpreter -o "$1"; }
USGS=https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer
NOAA=https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_all/ImageServer
ALL='way[highway];way[building];way[waterway];way[natural=water];node[place];node[natural=peak]'
[ -s dem_3m.tif ] || dem dem_3m.tif $USGS 26915 671121 4795977 6600 4800 3
[ -s osm.json ] || osm osm.json 43.2956,-90.8905,43.3404,-90.8074 "$ALL"
[ -s helens.tif ] || dem helens.tif $USGS 26910 553900 5109000 16800 13600 8
[ -s helens.json ] || osm helens.json 46.130,-122.305,46.258,-122.080 "$ALL;way[natural=glacier]"
[ -s monterey.tif ] || dem monterey.tif $NOAA 26910 576000 4048000 42000 34000 30
[ -s monterey.json ] || osm monterey.json 36.57,-122.15,36.89,-121.67 'way[highway~"^(motorway|trunk|primary)$"];node[place~"^(city|town)$"]'
