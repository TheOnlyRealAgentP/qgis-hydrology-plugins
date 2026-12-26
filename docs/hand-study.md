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

## What to research next

![Research plan](images/T-10-hand-study.jpg)

The other sheets: [HAND today at Selma](images/T-2-hand-study.jpg), [how far off the levels are](images/T-3-hand-study.jpg), [the learned rule](images/T-5-hand-study.jpg), [learning from the 1% zone](images/T-6-hand-study.jpg).

## How it is measured

For each reach, [reaches.py](../research/reaches.py) counts how much land lies at each 0.1 m of height above the stream, inside and outside FEMA's zones. The level whose flood overlaps the 1% zone best is "the level that fits FEMA". The correction is one number per reach: the flow is multiplied by it before NOAA's rating curve is read.

A reach's own score flatters the result, because floods of neighboring reaches overlap. [mosaic.py](../research/mosaic.py) therefore scores the finished map, cell by cell. The tables above use that.

Every correction is judged on something it has not seen: a city left out, another flood size, or measured floods.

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
| Sheets | `research/heights.py`, `maps/theory.py`, `research/figures.py` | Python, QGIS, Python |

The Harvey marks come from [HydroShare](https://www.hydroshare.org/resource/615d426f70cc4346875c725b4b8fdc59/) and go to `hwm/harvey.csv`. Everything else is fetched by the scripts, without an account or a key.

## Earlier work

- [Richardson and Beighley (2024)](https://www.frontiersin.org/articles/10.3389/frwa.2023.1296434) fitted HAND's roughness to FEMA's maps across North Carolina. Agreement rose from 47.2% to 76.3%, on the maps used for the fit.
- [NOAA's fact sheet on synthetic rating curves](https://www.weather.gov/media/owp/operations/SRC_Factsheet.pdf) names backwater, slope and roughness as limits.
