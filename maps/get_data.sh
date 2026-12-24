#!/bin/sh
# Fetch the open data the maps are drawn from. Usage: get_data.sh      (needs curl and python3 with pyproj)
set -e; mkdir -p "$(dirname "$0")/data"; cd "$(dirname "$0")/data"
dem() { # file service epsg xmin ymin width_m height_m cell_m
  curl -sSf --retry 4 -m 200 -o "$1" "$2/exportImage?bbox=$4,$5,$(($4 + $6)),$(($5 + $7))&bboxSR=$3&imageSR=$3&size=$(($6 / $8)),$(($7 / $8))&format=tiff&pixelType=F32&interpolation=RSP_BilinearInterpolation&f=image"; rm -f "$1.aux.xml"; }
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
get() { [ -s "$1" ] || curl -sSfL --retry 4 -m 240 -A "map-build-script/1.0" -o "$1" "$2"; }
# TR-1 trails, Zion Canyon
[ -s zion.tif ] || dem zion.tif $USGS 26912 320000 4119000 16000 12500 8
[ -s zion.json ] || osm zion.json 37.200,-113.030,37.312,-112.850 'way[highway];way[waterway];way[natural=water];node[natural=peak];node[tourism~"^(viewpoint|camp_site|information)$"];way[building]'
# CS-1 downtown Madison
[ -s madison.json ] || osm madison.json 43.0610,-89.4080,43.0880,-89.3600 'way[highway];way[building];way[natural=water];rel[natural=water];way[leisure=park];way[railway=rail];node[amenity~"^(parking|library|hospital|theatre)$"];way[waterway]'
# EQ-1 earthquakes and faults around the Wasatch Front
get quakes.csv 'https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=1962-01-01&endtime=2026-12-01&minmagnitude=3&minlatitude=36.8&maxlatitude=42.7&minlongitude=-116.5&maxlongitude=-106.4&orderby=time-asc&eventtype=earthquake'
get faults.zip https://earthquake.usgs.gov/static/lfs/nshm/qfaults/Qfaults_GIS.zip
# PO-1 population change
get counties.zip https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_5m.zip
get population.csv https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/counties/totals/co-est2024-alldata.csv
# RF-1 design rainfall
get atlas14.zip https://hdsc.nws.noaa.gov/pub/hdsc/data/mw/mw100yr24ha.zip
# LC-1 land cover
get landcover.tif 'https://www.mrlc.gov/geoserver/mrlc_download/wcs?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mrlc_download__NLCD_2021_Land_Cover_L48&subset=X(260000,330000)&subset=Y(2210000,2265000)&format=image/geotiff'
# BY-1 and BY-2 the BYU campus, BY-3 Provo and its mountains
HOUSES='way[building];rel[building];way[waterway];way[natural=water];rel[natural=water]'
[ -s byu.json ] || osm byu.json 40.240,-111.662,40.262,-111.636 "way[highway];$HOUSES;way[leisure];way[amenity=parking];way[landuse=grass];way[natural=wood]"
[ -s provo.json ] || osm provo.json 40.196,-111.670,40.276,-111.538 "way[highway];$HOUSES;node[natural=peak]"
# UT-3 the whole state: highways, parks, lakes and rivers
get roads_utah.zip https://www2.census.gov/geo/tiger/TIGER2024/PRISECROADS/tl_2024_49_prisecroads.zip
for n in lakes lakes_north_america rivers_lake_centerlines rivers_north_america; do get ne_$n.zip https://naciscdn.org/naturalearth/10m/physical/ne_10m_$n.zip; done
get parks.json "https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/NPS_Land_Resources_Division_Boundary_and_Tract_Data_Service/FeatureServer/2/query?where=STATE%3D%27UT%27+OR+UNIT_CODE+IN+%28%27GLCA%27%2C%27DINO%27%29&outFields=UNIT_CODE,UNIT_NAME,UNIT_TYPE&outSR=4326&maxAllowableOffset=0.0008&f=geojson"
# UT-5 design rainfall, UT-6 land cover of Utah Valley
get atlas14_sw.zip https://hdsc.nws.noaa.gov/pub/hdsc/data/sw/sw100yr24ha.zip
get landcover_utah.tif 'https://www.mrlc.gov/geoserver/mrlc_download/wcs?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mrlc_download__NLCD_2021_Land_Cover_L48&subset=X(-1365000,-1275000)&subset=Y(1980000,2070000)&format=image/geotiff'
