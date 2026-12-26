"""The fifteen atlas maps, and a larger piece of Houston for the check against Hurricane Harvey."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from maps.atlas_places import PLACES, Place                                           # noqa: E402

AREAS = PLACES | {'harris': Place('Houston and around', 'Texas', 'Buffalo Bayou and its neighbors', -95.38, 29.8, 46, ('12040104',), 26915, 'Classic')}
