"""The flows of the larger piece of Houston, for the check against Hurricane Harvey. Writes data/flows-harris.json."""
import json
import sys
import types
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]; sys.modules.setdefault('osgeo', types.ModuleType('osgeo')); sys.modules['osgeo'].osr = None
from areas import AREAS                                                               # noqa: E402

from maps import atlas_flows                                                          # noqa: E402

p = AREAS['harris']; (atlas_flows.D / 'flows-harris.json').write_text(json.dumps(atlas_flows.flows('harris', p.hucs, p.lon, p.lat)))
