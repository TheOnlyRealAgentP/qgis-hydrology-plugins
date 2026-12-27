# Can areas that flood statistically teach HAND?

A study by Harrison Stewart, December 2026. Research, not for design.

HAND turns a flow into a water level, and the level into a flood map. It is fast and covers the country, but its levels are often wrong. FEMA's flood zones show which areas have a 1% or a 0.2% chance of flooding each year. The idea tested here: use those areas to find out where HAND's levels are wrong, correct them, and predict other floods better.

![The case in one page](images/T-1-hand-study.jpg)

## Short answer

- **There is a link.** On 1,097 river reaches in 15 cities of Alabama, Texas and Utah, HAND's level and the level that fits FEMA's 1% zone have a rank correlation of 0.57. FEMA's is 1.67 times as high at a typical reach.
- **A reach can learn from its own 1% zone.** Finished maps of the 0.2% flood then overlap FEMA's by 0.60 instead of 0.45.
- **A rule carried to other cities is not ready.** It helps in Alabama, changes nothing in Texas and hurts in Utah.
- **On real floods, water levels did not get more accurate.** More of the places that got wet are shown wet, but the typical miss stays the same.

Overlap is the area both maps flood, divided by the area at least one of them floods. 1 is perfect, 0 is no match.

## Finished maps against FEMA

| Correction | Judged on | All | Alabama | Texas | Utah |
|---|---|---|---|---|---|
| None | 1% zone | 0.43 | 0.39 | 0.57 | 0.29 |
| Rule learned in the other cities | 1% zone | 0.47 | 0.53 | 0.57 | 0.13 |
| None | 0.2% zone | 0.45 | 0.40 | 0.56 | 0.32 |
| Each reach taught by its own 1% zone | 0.2% zone | 0.60 | 0.63 | 0.62 | 0.35 |

Two things to keep in mind:

- FEMA's 1% and 0.2% zones usually come from the same study, so they share its errors. The 0.2% test shows that a correction carries over to a larger flood. It does not show that FEMA is right.
- Where FEMA has mapped a river, simply drawing the 1% zone again as the 0.2% flood overlaps by 0.80, better than corrected HAND. The gain of HAND is in what FEMA doesn't have: any flow, any day, and rivers without a study.

## What HAND misses, and why

HAND finds 51% of FEMA's 1% zone. The missed area divides like this:

| Share | Where | Reason |
|---|---|---|
| 34% | Beside rivers cut out as reservoirs, such as the Alabama at Montgomery and the Tennessee at Huntsville | NOAA's HAND has no level for them |
| 29% | Along streams close to a much bigger river | HAND floods land only from the stream it drains to, never from the big river next to it |
| 37% | Everywhere else | Levels, flows and terrain |

![What HAND misses at Montgomery](images/T-7-hand-study.jpg)

## Letting big rivers spread

If the second reason is right, a big river's level should also fill the side valleys next to it. Each spot near a large river gets the level of the nearest point on that river, if that is above the ground and connected.

- Selma rises from 0.43 to 0.70. Dallas falls from 0.72 to 0.57, where levees hold the water back.
- All 15 cities together rise from 0.44 to 0.49. With settings chosen without the city being judged, the gain is smaller: 0.465.
- Together with the learned rule, Alabama rises from 0.40 to 0.64. Texas and Utah get worse.

![The Alabama River filling its side valleys at Selma](images/T-4-hand-study.jpg)

## Checks without FEMA

| Check | HAND as it is | Corrected with the 1% zone |
|---|---|---|
| Hurricane Harvey, 135 high-water marks: typical miss | 1.48 m | 1.52 m |
| Harvey: marks shown wet | 45% | 70% |
| Harvey: average error | 0.98 m too low | 0.51 m too high |
| 59 gauges, 478 large peaks: typical miss | 0.42 m | 0.43 m |
| Gauges: rise compared with the real river | 0.80 times | 0.92 times |

One zone gives one point of a curve. It fixes the average level, not the shape.

![Checks against real floods](images/T-9-hand-study.jpg)

## Where it fails today

At Salt Lake City the rule from the other cities floods far more than FEMA shows: the overlap falls from 0.15 to 0.07. The likely reason is the landscape. Most reaches it learned from lie in wide, wet valleys, while these creeks leave steep canyons onto fans and run in pipes and canals. Part of the extra area may be real, because FEMA did not study every small stream here.

![Salt Lake City](images/T-8-hand-study.jpg)

## A setting for every sub-watershed

The idea: give each sub-watershed (USGS HUC12) values for its terrain and land cover, and custom HAND parameters. The parameter is one number: how many times rougher than NOAA assumes,
which is the same as reading the rating curve for that many times the flow. Tested on 1,097 reaches in 87 sub-watersheds. Every score is for reaches the setting never saw.

| Setting | Overlap with FEMA's 1% zone | Alabama | Texas | Utah |
|---|---|---|---|---|
| None, HAND today | 0.39 | 0.34 | 0.54 | 0.30 |
| One for everything | 0.41 | 0.39 | 0.46 | 0.29 |
| One for each kind of land (3 to 5 kinds) | 0.38 | 0.38 | 0.41 | 0.23 |
| Learned from terrain and land cover alone | 0.45 | 0.45 | 0.51 | 0.25 |
| Fitted to FEMA's zone on other reaches of the sub-watershed, for streams and rivers | 0.52 | 0.52 | 0.56 | 0.36 |
| The same for whole cities | 0.52 | 0.52 | 0.56 | 0.36 |
| Learned rule, moved by one amount a sub-watershed | 0.56 | 0.56 | 0.60 | 0.36 |
| Learned rule, moved by one amount a city | 0.57 | 0.58 | 0.60 | 0.38 |
| The best a setting for each reach could do | 0.72 | 0.74 | 0.70 | 0.49 |

- It works where some streams nearby have a FEMA study: better in 14 of 15 cities. Made-up sub-watersheds, with reaches of a city thrown together at random, give 0.48, the real ones 0.51.
- Terrain and land cover alone are not enough. The strongest link is with wetland (rank correlation 0.77 over 55 sub-watersheds, 0.62 inside Texas): where the ground is wet, HAND is too low.
- Sub-watersheds are not better than whole cities. Which size of area is best is open.
- On finished maps the gain is smaller: overlap 0.43 to 0.50, found 51% to 71%, false alarms 26% to 38%. It helps most where HAND is weakest (Montgomery 0.19 to 0.38) and hurts where HAND was already good (Tuscaloosa 0.75 to 0.61). Utah's finished maps do not gain (0.29 to 0.25).
- Many settings are far above any real roughness, up to the end of the search at 256 times. They stand in for what HAND lacks, mostly backwater from larger rivers.

![The test in one page](images/S-1-sub-watersheds.jpg)

**Against insurance claims.** No method has seen a claim. Over census block groups, the rank correlation between land under water on the map and claims per home is 0.20 today, 0.18 corrected
and 0.27 for FEMA's zone (middle city). The corrected maps reach 84% of the claims instead of 78%, but also 49% of the homes instead of 42%. The claims do not confirm a gain.

## Two whole metropolitan areas

The same study on all of Houston (15 districts, 79 street sheets) and all of Utah Valley (8 districts, 37 street sheets), with 2,953 reaches and 177 sub-watersheds. Overlap of the finished maps with FEMA's zone, on the whole area:

| Map | Houston 1% | Utah Valley 1% | Houston 0.2% | Utah Valley 0.2% |
|---|---|---|---|---|
| HAND today | 0.44 | 0.09 | 0.45 | 0.11 |
| Large rivers fill side valleys | 0.40 | 0.08 | | |
| A rule from other cities | 0.40 | 0.09 | | |
| A setting for every sub-watershed | 0.43 | 0.19 | 0.47 | 0.18 |
| HAND 2.0 with NOAA's flow | 0.37 | 0.18 | | |
| HAND 2.0 with FEMA's level (no forecast) | 0.55 | 0.29 | | |
| HAND 2.0, taught by the 1% sections | | | 0.48 | 0.35 |
| FEMA's 1% zone used as it is | | | 0.70 | 0.30 |

- **Houston**: no fix that uses only NOAA's flow beats HAND as it is. With the right water level the overlap rises to 0.55 and false alarms fall from 37% to 18%. The level is the weak part, not the mapping.
- **Utah Valley**: two fixes help, and HAND is poor to begin with. Three flat places hold 70% of what it misses: the Jordan River in Lehi, the land between Salem and Spanish Fork, and the lake shore at the Provo airport.
- The sub-watershed idea gained less on 15 cities with these two areas in full (0.39 to 0.41) than in the first test (0.39 to 0.51).

**HAND 2.0** ([hand2.py](../research/hand2.py)) changes three things. River cells take the lowest ground within 45 m, so the river lies in its real channel. The water is an elevation above the sea, carried from one FEMA cross section to the next. Within 300 m of a river a spot also floods if it is lower than the closest water. A hollow stays dry until the water stands above the lowest rim on the way in; without that rule a closed basin west of Utah Lake flooded by mistake.

Broken NOAA rating curves (stages over 20 m at flows under 20 m³/s) are left out: 109 streams in the six watersheds with any.

## What to research next

![Research plan](images/T-10-hand-study.jpg)

The other sheets: [HAND today at Selma](images/T-2-hand-study.jpg), [how far off the levels are](images/T-3-hand-study.jpg), [the learned rule](images/T-5-hand-study.jpg), [learning from the 1% zone](images/T-6-hand-study.jpg).

## How it is measured

For each reach, [reaches.py](../research/reaches.py) counts how much land lies at each 0.1 m of height above the stream, inside and outside FEMA's zones. The level whose flood overlaps the 1% zone best is "the level that fits FEMA". The correction is one number per reach: the flow is multiplied by it before NOAA's rating curve is read.

A reach's own score flatters the result, because floods of neighboring reaches overlap. [mosaic.py](../research/mosaic.py) therefore scores the finished map, cell by cell. The tables above use that.

Every correction is judged on something it has not seen: a city left out, another flood size, or measured floods.

## Sheets for white paper

The flood atlas and the study as US Letter pages that print well on any printer, drawn by the same script in QGIS or in TabGIS on a tablet. This one shows insurance claims, flood reports and satellites' water over the modeled flood:

![A page of the packet](images/print-page.jpg)

## Run it again

`ATLAS` is an empty folder with about 10 GB free. "QGIS" means QGIS's own Python, "Python" one with numpy, scipy, scikit-learn, numba, rasterio and matplotlib.

| Step | Script | With |
|---|---|---|
| Flows for 1 to 500 years | `maps/atlas_flows.py`, and `research/harris.py` for Harvey | Python |
| HAND data and depth maps | `maps/atlas_floods.py` | QGIS |
| Satellite record of water | `maps/atlas_compare.py` | QGIS |
| FEMA's zones | `research/fema.py` | QGIS |
| Stream network, elevation | `research/ground.py` | QGIS |
| Count land by height | `research/reaches.py`, and again with `PART=0.05` | QGIS |
| Correlation and corrections | `research/correlate.py`, `share.py`, `backwater.py`, `slope.py` | Python |
| Gauges | `research/gauges.py` | Python |
| Harvey | `research/harvey_marks.py`, then `harvey.py` | QGIS, Python |
| Finished maps | `research/export.py`, then `mosaic.py` | Python, QGIS |
| Big rivers spread | `research/spread.py`, `both.py` | Python |
| Sub-watersheds: land, test, finished maps, claims | `maps/print_data.py`, `research/landscape.py`, `watersheds.py`, `watersheds_more.py`, `watershed_maps.py` (then again with `sum`) | QGIS, Python |
| The packet for white paper | `maps/print_sheets.py city`, `maps/print_theory.py sub`, `theory` and `compare`, `research/packet.py` | QGIS or TabGIS, Python |
| A whole metropolitan area | `research/metro.py` (its docstring gives the order), `research/hand2.py`, `maps/print_metro.py`, `research/packet_metro.py` (needs a `metro_text.py` with your own words) | Python, QGIS or TabGIS |
| Sheets | `research/heights.py`, `maps/theory.py`, `research/figures.py` | Python, QGIS, Python |

The Harvey marks come from [HydroShare](https://www.hydroshare.org/resource/615d426f70cc4346875c725b4b8fdc59/) and go to `hwm/harvey.csv`. Everything else is fetched by the scripts, without an account or a key.

## Earlier work

- [Richardson and Beighley (2024)](https://www.frontiersin.org/articles/10.3389/frwa.2023.1296434) fitted HAND's roughness to FEMA's maps across North Carolina. Agreement rose from 47.2% to 76.3%, on the maps used for the fit.
- [NOAA's fact sheet on synthetic rating curves](https://www.weather.gov/media/owp/operations/SRC_Factsheet.pdf) names backwater, slope and roughness as limits.
