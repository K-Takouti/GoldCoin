from scipy.constants import c, h, eV
from enum import Enum, auto

# ---------------------------------------------- Programm Constants
class SimulationTag(Enum):
    LITERATURE      = "Literature"
    EXPERIMENTAL    = "Experimental"

def get_tags_dict():
    """Return a dict mapping each SimulationTag's full Enum value to it's first 3 lowercase letters."""
    return {tag.value : tag.value.lower()[:3] for tag in list(SimulationTag)}


class StyleTarget(Enum): 
    LINE    = auto()
    MARKER  = auto()
    BOTH    = auto()

# ---------------------------------------------- Physic Constanst
# --- Electron Volt to Nanometer 
EV_TO_LAMBDA_FACTOR = h * c / eV * 1e9




#%% Test
"""
--------------------------       --------------------------
-------------------------- TESTS --------------------------
--------------------------       --------------------------
"""

'''  python -m app.utils.utils_const '''


if __name__ == "__main__":

    tag = SimulationTag.LITERATURE
    print(tag.value)
    print(get_tags_dict())





