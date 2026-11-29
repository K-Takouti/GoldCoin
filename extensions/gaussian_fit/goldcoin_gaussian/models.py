from dataclasses import dataclass

import numpy as np

from goldcoin_gaussian.numerics import GaussianOptions, GaussianResult


@dataclass
class FitRecord:
    id: str
    line_id: str
    source_id: str
    source_label: str
    name: str
    source_points: np.ndarray
    result: GaussianResult

    @classmethod
    def from_state(cls, state):
        state = dict(state)
        result = dict(state.pop("result"))
        result["options"] = GaussianOptions(**result["options"])
        return cls(**state, result=GaussianResult(**result))
