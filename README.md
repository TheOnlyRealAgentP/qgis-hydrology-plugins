# Hydrology plugins for QGIS

Three plugins for flood maps, river beds and finished map sheets. They run in desktop QGIS 3.40 to 4.x and on Android tablets in TabGIS. The heavy work is done in Rust, with a numpy version for devices that have no build of it.

By Harrison Stewart. AGPL-3.0-or-later.

| Plugin | What it does |
|---|---|
| **HAND Flood Modeler** | Tap a river → flood map, from NOAA's public data. Or an elevation raster → streams, height above nearest drainage, rating curves → flood depth. |
| **Bathymetry** | Soundings → river bed, estimated channels, storage tables, survey change, cross sections with Manning flow. |
| **Engineering Map Sheet** | The map on screen → a finished sheet with title block, legend, scale, notes and revision table, in one of eight drawing styles. |

## Easy and Pro

Every panel has the two buttons at the top. The choice is remembered and counts for all three.

- **Easy** asks only what it has to. For a flood in the United States: tap your river, choose how much water, press *Map the flood*. Anywhere else: choose an elevation raster, press *Find the streams*, move the slider.
- **Pro** shows every setting and opens the tools one by one, so they can also be used in models, batch runs and scripts.

![Easy mode: the 50-year flood of the Kickapoo River at Gays Mills, Wisconsin](docs/images/easy-flood.png)

*Street map © OpenStreetMap contributors.*

How much water can be the National Water Model's forecast for the next 18 hours, any day from February 1979 to January 2023, the flood that comes once in 1, 2, 5, 10, 25, 50, 100, 200 or 500 years, one depth in every river, or your own CSV of flows.

![HAND Flood Modeler: the flood follows the slider, and a tapped reach shows its rating curve](docs/images/hand-flood-modeler.png)

![Bathymetry: a section through Monterey Canyon at sea level](docs/images/bathymetry-section.png)

## Install

Works in QGIS 3.40 and newer on Windows, macOS, Linux and Android. No account, no key, nothing else to install. Pick one way.

### 1. One paste (easiest)

1. In QGIS open **Plugins → Python Console**.
2. Paste this line and press Enter. If QGIS asks whether you trust pasted code, you can read [install.py](install.py) first.

```python
r = QgsBlockingNetworkRequest(); r.get(QNetworkRequest(QUrl('https://raw.githubusercontent.com/TheOnlyRealAgentP/qgis-hydrology-plugins/main/install.py'))); exec(bytes(r.reply().content()).decode())
```

All three plugins are installed and switched on. QGIS also offers their updates from now on.

![QGIS says the plugins are ready](docs/images/install-ready.png)

### 2. With the plugin manager

1. **Plugins → Manage and Install Plugins → Settings → Add…**
2. Name: `Hydrology plugins`. URL:
   ```
   https://raw.githubusercontent.com/TheOnlyRealAgentP/qgis-hydrology-plugins/main/plugins.xml
   ```
3. Press **OK**, open the tab **Not installed**, search for `hydrology` and install what you want. Updates show up under **Upgradeable**.

### 3. From a file, also without internet

1. Download the zips from the [latest release](https://github.com/TheOnlyRealAgentP/qgis-hydrology-plugins/releases/latest). Don't unpack them.
2. **Plugins → Manage and Install Plugins → Install from ZIP**, once for each file.

### On an Android tablet or phone

TabGIS has the plugins built in. The ways above work there too and bring newer versions.

### Then

The panels are under **Plugins → Hydrology**, the tools in the Processing toolbox. To remove a plugin: **Manage and Install Plugins → Installed → Uninstall**.

| Trouble | What to do |
|---|---|
| "The plugin list could not be read" | Check the internet connection. Behind a company proxy, set it in **Settings → Options → Network**, or use way 3. |
| The plugin is not in the list | Your QGIS is older than 3.40. |
| It works, but slowly | The fast engine is included for 64-bit Windows, macOS 11+, Linux (glibc 2.28+) and Android. Elsewhere the same steps run in numpy. |

Tested: installed from an empty profile in QGIS 4.2 on Linux, and used on Android in QGIS 4.4.1 and 3.44.17. The Windows engine passes its tests under Wine. The macOS engine is built and checked, but nobody has run it on a Mac yet: please [report](https://github.com/TheOnlyRealAgentP/qgis-hydrology-plugins/issues) how it goes.

### Build it yourself

```sh
scripts/build.sh            # Rust engine for this computer and for Android ("all": every desktop system, needs zig)
python3 scripts/pack.py     # dist/*.zip and plugins.xml
tests/install.sh NEW_FOLDER # installs them into an empty QGIS profile and tries an update
```

## How it works

```
core/      Rust: flow directions, drainage area, reaches, HAND, river coordinates, interpolation
hydro/     shared Python: core.py (engine), raster.py (GDAL), net.py (downloads), job.py (background work), stats.py, chart.py (Qt charts), style.py, panel.py, algs.py
plugins/   one folder per plugin; each links to hydro/, and pack.py copies it in
maps/      scripts that draw the sheets below from open data
research/  the HAND study: does learning from flood zones make HAND better?
tests/     checks with known answers, plus runs inside a real QGIS
```

### A flood from NOAA's data, step by step as FIMserv does it

| Step | FIMserv | Here |
|---|---|---|
| Find the watershed | `getIntersectedHUC8ID` | USGS watershed service |
| HAND data | `DownloadHUC8`, with the AWS program | the same public files over plain HTTPS |
| Flows by `feature_id` | National Water Model, past and forecast | the same model, past and forecast |
| Map | NOAA's `inundate_mosaic_wrapper.py` | [`noaa_flood()`](plugins/hand_modeler/model.py), the same rules |

**No key, token or sign-in is used anywhere.** Every address is in [noaa.py](plugins/hand_modeler/noaa.py) and opens in a web browser.

The result was compared with NOAA's own program for the Kickapoo River, 58 million cells. In the 50-year flood both wet the same 1,220,790 cells, and in the flood of August 28, 2018 the same 201,815. The depths agree to less than 0.001 mm.

A forecast file holds every river of the country, 14 MB for one hour. Only the flows are read out of it, about 2 MB:

```python
ds = gdal.Open(f'HDF5:"/vsicurl/{url}"://streamflow')
```

The rating curves come from NOAA's one small table of the watershed (1.9 MB) and not from the CSV of every branch (68 MB). It holds the same numbers. The map is made block by block, so a large watershed doesn't need more memory than a small one:

```python
deep = (np.rint(top * 1000) - z) / 1000        # whole millimeters, rounded as NOAA rounds them
part = out[a - r0:b - r0, c - c0:d - c0]
np.fmax(part, deep, out=part)                  # where branches overlap, the deepest water counts
```

Downloads go on where they stopped, are checked with the MD5 sum when the server gives one, and can be cancelled. A watershed is downloaded once and then works without internet.

### A flood from one elevation raster

Water has to get out of every hollow before anything else makes sense. Priority-Flood (Barnes et al. 2014) works inward from the edge, always from the lowest open cell. The whole chain, from terrain to rating curves, takes about two seconds for 3.9 million cells:

```rust
while let Some(c) = pit.pop_front().or_else(|| open.pop().map(|Reverse((_, _, c))| c)) {
    for d in 0..8 {
        let Some(m) = s.next(c, d) else { continue };
        if seen[m] { continue; }
        seen[m] = true;
        dir[m] = ((d + 4) % 8) as u8;          // water at m runs back to c
        if dem[m] <= filled[c] { filled[m] = filled[c]; pit.push_back(m); }
        else { open.push(Reverse((key(dem[m]), n, m))); n += 1; }
    }
}
```

Each cell then follows its flow direction to the first stream cell. The height between them is HAND. A flood is one subtraction:

```python
d = table[np.maximum(catch, 0)] - height       # the stage of each cell's reach, less its height above it
return np.where(d > 0, d, np.nan)
```

The panel's slider doesn't even do that. It recolors the HAND layer, so the water moves as fast as the map can draw.

### From stage to flow

A synthetic rating curve (Zheng et al. 2018) treats the catchment of a reach as one long channel, and Manning's equation does the rest:

```python
area, around = volume / length, bed / length
flow = area * (area / around) ** (2 / 3) * np.sqrt(slope) / n
```

### A bed that follows the river

Plain interpolation joins soundings straight across a bend. Here every point is first given river coordinates, along the center line and across from it, and distances along the river count for less:

```python
(px, py), (qx, qy) = core.channel_coords(x, y, lx, ly), core.channel_coords(qx, qy, lx, ly)
out[rows, cols] = core.idw(px / stretch, py, z, qx / stretch, qy, near, power)
```

The tool leaves out every tenth sounding, predicts it from the rest, and reports the error.

### One call for a whole sheet

```python
Builder(project, Sheet(title='Topographic Map', subtitle='Mount St. Helens, Skamania County, Washington',
                       author='Harrison Stewart', number='TP-1', legend=[...], notes=[...],
                       section=(land, line, "A–A'", 'ft')), extent, scale=48000).export('TP-1.pdf', 300)
```

The panel is filled from both ends, and `.spare` says how many millimeters are left. The result is an ordinary print layout, so everything on it can still be changed.

## Sheets made with it

Each one is drawn by a script in `maps/` from open data. `maps/get_data.sh` fetches it, `maps/get_terrain.sh` the terrain for the Utah sheets, and `maps/get_posters.sh` the data for the posters. The seal space is left blank: these are examples, not sealed engineering work.

| | |
|---|---|
| ![Flood depth, Kickapoo River at Gays Mills, Wisconsin](docs/images/FL-1-flood-depth.jpg)<br>**FL-1** Flood depth, Kickapoo River at Gays Mills, Wisconsin ([script](maps/flood.py)) | ![Topography, Mount St. Helens, Washington](docs/images/TP-1-topographic.jpg)<br>**TP-1** Topography, Mount St. Helens, Washington ([script](maps/topo.py)) |
| ![Bathymetry, Monterey Canyon, California](docs/images/BA-1-bathymetric.jpg)<br>**BA-1** Bathymetry, Monterey Canyon, California ([script](maps/bathy.py)) | ![Design rainfall, 100-year 24-hour storm, Wisconsin](docs/images/RF-1-design-rainfall.jpg)<br>**RF-1** Design rainfall, 100-year 24-hour storm, Wisconsin ([script](maps/rainfall.py)) |
| ![Earthquakes and faults, Utah](docs/images/EQ-1-earthquakes.jpg)<br>**EQ-1** Earthquakes and faults, Utah ([script](maps/quakes.py)) | ![Walking time from the Wisconsin State Capitol, Madison](docs/images/CS-1-walking-time.jpg)<br>**CS-1** Walking time from the Wisconsin State Capitol, Madison ([script](maps/walking.py)) |
| ![Population change by county, 2020 to 2024](docs/images/PO-1-population-change.jpg)<br>**PO-1** Population change by county, 2020 to 2024 ([script](maps/population.py)) | ![Land cover, northeast Iowa](docs/images/LC-1-land-cover.jpg)<br>**LC-1** Land cover, northeast Iowa ([script](maps/landcover.py)) |

### Utah and BYU

| | |
| --- | --- |
| ![Campus map, Brigham Young University](docs/images/BY-1-BYU-campus.jpg)<br>**BY-1** Campus map, Brigham Young University ([script](maps/byu.py)) | ![Ten minutes on foot from the BYU library](docs/images/BY-2-BYU-ten-minutes.jpg)<br>**BY-2** Ten minutes on foot from the BYU library ([script](maps/byu.py)) |
| ![Y Mountain and Rock Canyon, Provo](docs/images/BY-3-Y-Mountain.jpg)<br>**BY-3** Y Mountain and Rock Canyon, Provo ([script](maps/mountain.py)) | ![Population change in Utah, 2020 to 2024](docs/images/UT-1-utah-population-change.jpg)<br>**UT-1** Population change in Utah, 2020 to 2024 ([script](maps/utah.py)) |
| ![Wasatch Front earthquakes and faults](docs/images/UT-2-wasatch-front.jpg)<br>**UT-2** Wasatch Front earthquakes and faults ([script](maps/utah.py)) | ![Utah: terrain, highways and national parks](docs/images/UT-3-utah.jpg)<br>**UT-3** Utah: terrain, highways and national parks ([script](maps/state.py)) |
| ![Zion Canyon trails](docs/images/UT-4-zion-canyon.jpg)<br>**UT-4** Zion Canyon trails ([script](maps/mountain.py)) | ![Design rainfall, 100-year 24-hour storm, Utah](docs/images/UT-5-utah-design-rainfall.jpg)<br>**UT-5** Design rainfall, 100-year 24-hour storm, Utah ([script](maps/state.py)) |
| ![Land cover of Utah Valley](docs/images/UT-6-utah-valley-land-cover.jpg)<br>**UT-6** Land cover of Utah Valley ([script](maps/state.py)) |  |

### Hydrology of Utah and North America

| | |
| --- | --- |
| ![Provo River basin with its streams, gauges and heights](docs/images/HY-1-provo-river-basin.jpg)<br>**HY-1** Provo River basin, measured from 57 million cells ([script](maps/hydro_basin.py)) | ![What makes Utah flood: season and size of the 100-year flood at 158 gauges](docs/images/HY-2-floods-of-utah.jpg)<br>**HY-2** What makes Utah flood: snowmelt or summer storms, at 158 gauges ([script](maps/hydro_floods.py)) |
| ![Travel time of water to the mouth of Provo Canyon](docs/images/HY-3-provo-travel-time.jpg)<br>**HY-3** Travel time to the mouth of Provo Canyon, with the unit hydrograph ([script](maps/hydro_basin.py)) | ![Wet ground in Heber Valley](docs/images/HY-4-heber-valley-wet-ground.jpg)<br>**HY-4** Wet ground in Heber Valley, and the hollows water can't leave ([script](maps/hydro_wet.py)) |
| ![Runoff of North America on 986,463 river reaches](docs/images/HY-5-runoff-of-north-america.jpg)<br>**HY-5** Runoff of North America on 986,463 river reaches ([script](maps/hydro_rivers.py)) |  |

These five are also the heavy test for the programs. [get_hydro.sh](maps/get_hydro.sh) fetches the terrain and the gauge records, `get_terrain.sh`, `get_data.sh` and `get_posters.sh` the rest.

Travel time is the time each cell needs, added up along the way the water takes. The Rust engine walks the cells from the outlet up, so every cell is visited once:

```python
_, way = core.flow(ground, CELL, CELL)              # the way down from every cell
hours = core.travel(way, length / speed / 3600)     # what that way adds up to
```

Each sheet carries its own check. The drainage areas on HY-1 differ from the published USGS areas by 1.8% at the middle of 16 gauges, and by 5.9% at most. The unit hydrograph on HY-3 gives back exactly the one inch of water that went in. The floods on HY-2 come from a Log-Pearson III fit in [hydro/stats.py](hydro/stats.py), which `tests/test_stats.py` compares with scipy. Peaks that the USGS marks as changed by dams, diversions or cities are left out.

### Floods from 1 to 500 years

Fifteen cities in Utah, Texas and Alabama, each with floods of nine sizes, drawn by [atlas.py](maps/atlas.py). The flows come from [atlas_flows.py](maps/atlas_flows.py): USGS gauge records where there are any, NOAA's model statistics elsewhere. The depths come from NOAA's HAND data, the same way the plugin works. These are screening maps, not FEMA maps.

| | |
| --- | --- |
| ![100-year flood at Houston, Texas](docs/images/TX-houston-100-year.jpg)<br>100-year flood, Houston, Texas | ![100-year flood at Tuscaloosa, Alabama](docs/images/AL-tuscaloosa-100-year.jpg)<br>100-year flood, Tuscaloosa, Alabama |
| ![100-year flood at Ogden, Utah](docs/images/UT-ogden-100-year.jpg)<br>100-year flood, Ogden, Utah | ![How often each area floods at Kerrville, Texas](docs/images/TX-kerrville-how-often.jpg)<br>How often each area floods, Kerrville, Texas |
| ![Areas that flood often against modeled floods, Dallas](docs/images/CM-dallas.jpg)<br>How often against how deep, Dallas, Texas ([script](maps/atlas_compare.py)) | ![The Plan sheet style](docs/images/ST-plan-sheet.jpg)<br>"Plan sheet", one of the eight styles of the Map Sheet plugin |

### Can flood zones teach HAND?

[A study of 1,097 river reaches](docs/hand-study.md): where HAND's levels differ from FEMA's zones, why, what a correction gains, and where it fails. The scripts are in [research/](research).

[![The case in one page](docs/images/T-1-hand-study.jpg)](docs/hand-study.md)

### Posters

| | |
| --- | --- |
| ![Lake Bonneville: the ice-age lake over the Utah of today](docs/images/PS-1-lake-bonneville.jpg)<br>**PS-1** Lake Bonneville: the ice-age lake over the Utah of today | ![Bear River: old channels near Randolph, Utah](docs/images/PS-2-bear-river.jpg)<br>**PS-2** Bear River: old channels near Randolph, Utah |
| ![Utah: the state in 104 slices](docs/images/PS-4-utah-in-ridgelines.jpg)<br>**PS-4** Utah: the state in 104 slices | ![Timpanogos: sunrise, with real shadows](docs/images/PS-6-timpanogos.jpg)<br>**PS-6** Timpanogos: sunrise, with real shadows |
| ![Where does the river go?: 1.2 million miles of river, by where the water ends](docs/images/PS-3-where-does-the-river-go.jpg)<br>**PS-3** Where does the river go?: 1.2 million miles of river, by where the water ends | ![Ring of Fire: 24,021 earthquakes since 1976](docs/images/PS-5-ring-of-fire.jpg)<br>**PS-5** Ring of Fire: 24,021 earthquakes since 1976 |

Six wall posters, 18 × 24 inches. [prepare_posters.py](maps/prepare_posters.py) works out the layers, [posters.py](maps/posters.py) draws them, in desktop QGIS or on a tablet in TabGIS. The six above were drawn in TabGIS on a Galaxy Tab S11 Ultra, all of them in about half a minute.

The old channels of the Bear River show up when the slope of the valley is taken away. Every point of the ground is compared with the level of the river beside it, and near points of the river count most:

```python
d2 = ((ground[:, None, :] - river[None]) ** 2).sum(2)
k = 1 / (d2 + 150 ** 2) ** 1.25
height = dem - (k * level).sum(1) / k.sum(1)
```

The ridgelines hide each other without any drawing order. The lines are worked out from front to back, and a point is kept only where nothing in front of it is higher:

```python
top = y + (z - base) * lift
seen = here & (top > horizon)
horizon = np.where(here, np.maximum(horizon, top), horizon)
```

`maps/pack.sh` puts the projects and their data in one folder (183 MB). They open in QGIS 3.44 and 4: QGIS 4 stores a project's settings in a way QGIS 3 can't read and would lose the coordinate system, so `save()` in [maps/common.py](maps/common.py) writes them the older way, which both know.

### Futuristic and retro posters

| | |
| --- | --- |
| ![Ocean Mars: the planet as if its old sea were back](docs/images/PS-7-ocean-mars.jpg)<br>**PS-7** Ocean Mars: the planet as if its old sea were back | ![Manhattan in neon: 21,300 buildings at their real height](docs/images/PS-8-manhattan-neon.jpg)<br>**PS-8** Manhattan in neon: 21,300 buildings at their real height |
| ![Wasatch: the mountains above Utah Lake, 1980s style](docs/images/PS-10-wasatch-synthwave.jpg)<br>**PS-10** Wasatch: the mountains above Utah Lake, 1980s style | ![Great Salt Lake in the style of the 1800s](docs/images/PS-11-great-salt-lake-antique.jpg)<br>**PS-11** Great Salt Lake in the style of the 1800s |
| ![Utah as an 8-bit game](docs/images/PS-12-utah-8-bit.jpg)<br>**PS-12** Utah as an 8-bit game: every square is 6.5 miles of real ground | ![Grand Canyon as a hologram, built from height lines](docs/images/PS-9-grand-canyon-hologram.jpg)<br>**PS-9** Grand Canyon as a hologram, built from height lines |

Six more, 18 × 24 inches, drawn in TabGIS on an Android tablet in 71 seconds, all six together. [get_retro.sh](maps/get_retro.sh) fetches the data, [prepare_retro.py](maps/prepare_retro.py) works out the layers, [retro.py](maps/retro.py) draws them. The ground is real in all six. What is made up says so on the sheet: the water and the green on Mars, the lit windows, the stars.

The mountains on the antique map are drawn the way engravers did it, with 106,000 short strokes. Each one starts on a height line and runs downhill until the ground has dropped 80 m. Steep ground gets heavier strokes, and slopes facing away from the light get the heaviest:

```python
shade = (gx * -.707 + gy * .707) / steep
weight = .05 + .30 * np.clip(steep, 0, .75) * (1 + .75 * shade)
```

In the 8-bit map every tile is chosen by the land cover and the heights inside it. The tiles are plain text in [sprites.py](maps/sprites.py), one letter per dot.

The letters on these sheets are shapes, so they look the same on a device that lacks the fonts. The fonts are in [maps/fonts](maps/fonts) with their licenses: TH Chakra Petch and TH Charmonman, Montserrat (SIL Open Font License), C059 and Z003 (URW, AGPL with an exception for documents).

## Extra: Doom on the map

![Doom in TabGIS, with the level as a live map](docs/images/doom-qtabgis.jpg)

[qDoom](extras/doom/README.md) runs the 1993 Doom engine in a QGIS panel, with the free levels of Freedoom. The level is a real map with floor heights, pools and doors, and you and the monsters move on it while you play. It is a plugin of its own and not part of the apps.

## Checked against

```
$ python tests/test_core.py     Rust and numpy give the same answer; a V-shaped valley gives the height worked out by hand
$ python tests/test_hand.py     floods one NOAA reach to 3.048 m: 3,115 wet cells, exactly what NOAA's own table counts
$ python tests/test_bathy.py    sections, storage of a cone, survey change, a river that turns back on itself
$ python tests/test_stats.py    Log-Pearson III against scipy
$ python tests/test_noaa.py     downloads that are cut off, damaged or refused, and broken files of flows
$ tests/run-in-qgis.sh OUT      every tool and panel inside QGIS
$ tests/all-easy.sh OUT noaa past tools own bathy sheet      the easy and pro panels, used the way a person would
```

## Limits

- NOAA's HAND data and the National Water Model flows cover the lower 48 states here. Elsewhere, use your own elevation raster.
- Flows of the "once in so many years" kind are NOAA's estimates for each river of the model, worked out with Bulletin 17C going by their field names. For a design, use a gauge or a study.
- HAND floods each reach on its own. It knows nothing of levees, bridges, culverts or backwater.
- NOAA leaves reservoirs out of its HAND data, and many dammed rivers count as one: the Alabama at Montgomery or the Tennessee at Huntsville stay dry on these maps.
- NOAA's rating curves end at 83 ft. A larger flood is drawn at that level.
- Against FEMA's 1% zones in 15 cities, HAND found about half of the area ([study](docs/hand-study.md)).
- Estimated channels use regional averages (Bieger et al. 2015). They are a stand-in where no survey exists.
- Manning flow assumes steady, uniform flow. Not for design or permits without an engineer's review.

## Credits

Barnes, Lehman and Mulla (2014), Priority-Flood. Nobre et al. (2011), HAND. Zheng et al. (2018), synthetic rating curves. Bieger et al. (2015), bankfull equations. HAND data: NOAA Office of Water Prediction, hosted by CIROH. Flows: NOAA National Water Model. Watersheds: USGS Watershed Boundary Dataset. The three steps follow FIMserv (Supath Dhital and others, University of Alabama). Terrain: USGS 3D Elevation Program and NOAA NCEI. Roads, rivers and buildings: © OpenStreetMap contributors. State outlines: Natural Earth. Design rainfall: NOAA Atlas 14. Rivers: HydroRIVERS (Lehner and Grill 2013). Stream gauges and yearly peaks: USGS National Water Information System. Wetness index: Beven and Kirkby (1979). Travel time: Maidment and others (1996). Earthquakes and faults: USGS earthquake catalog and Quaternary Fault and Fold Database. Counties and population: U.S. Census Bureau. Land cover: National Land Cover Database, USGS and MRLC. Tool icons: QGIS.
