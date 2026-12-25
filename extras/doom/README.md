# qDoom: Doom inside QGIS, and the level as a map

A QGIS plugin that runs the 1993 Doom engine in a panel, with the free levels of [Freedoom](https://freedoom.github.io). While you play, the level is a real map: floor heights are a raster, pools, walls and doors are vector layers, and you, the monsters and your route move on it.

It runs in desktop QGIS 4 on 64-bit Linux, and in qTabGIS on Android tablets with touch controls.

![The game and its level in qTabGIS](../../docs/images/doom-qtabgis.jpg)

![Sheet DM-1: which pool every floor drains to, and what happened in the recorded game](../../docs/images/DM-1-freedoom-drainage.jpg)

## Install

1. Download `doom.zip` from the [releases](https://github.com/TheOnlyRealAgentP/qgis-hydrology-plugins/releases), or build it as shown below.
2. In QGIS: **Plugins → Manage and Install Plugins → Install from ZIP**.
3. Press the **qDoom** button in the toolbar, choose a level and press **Play**.

| | Touch | Keyboard |
|---|---|---|
| Walk | stick at the lower left | arrow keys, or W and S |
| Turn | swipe on the picture | arrow keys, or the mouse |
| Fire, open | round buttons | Ctrl, Space |
| Menu | **Menu** button | Esc |

**More → Watch recorded game** plays one of the four games that come with Freedoom. **Open another WAD file** plays your own copy of a Doom game.

## How it works

The engine is [doomgeneric](https://github.com/ozkl/doomgeneric), compiled to one library without a window, sound or a clock. The plugin asks it for one step at a time, 35 in a second:

```python
while self.owed >= 1:
    self.owed -= 1
    if not self.engine.step(self.screen.take_turn()): return self.ended()
```

A Doom level stores its floors only as the edges of walls. `level.py` joins those edges to rings, cuts out the holes, and writes polygons with the floor height as an attribute. One meter is 32 map units, so the player is 1.75 m tall. All 36 levels of Freedoom come out complete: every used floor has a polygon, and all 16,083 things stand on one.

The sheet above uses the same flow routine as the flood tools in this repository. Pools are the outlets, walls are barriers, and every floor drains down to one of them:

```python
_, direction = core.flow(ground, CELL, CELL)
```

## Build

```sh
extras/doom/build.sh                          # the engine, for this computer and for Android (needs the NDK)
extras/doom/pack.py path/to/freedoom1.wad     # dist/extras/doom.zip, with Freedoom 0.13.0 inside
```

`showcase.py` draws sheet DM-1.

## Licenses

| Part | License |
|---|---|
| Engine, in `engine/`: Doom © 1993-1996 id Software, Chocolate Doom, doomgeneric; changed to run as a library | GPL-2.0-or-later |
| The plugin, in `plugin/` | GPL-2.0-or-later |
| Freedoom: levels, pictures, monsters (only in the ZIP) | BSD-3-Clause |

Not made or approved by id Software, the Freedoom project or QGIS. This plugin is not part of the qTabGIS apps.
