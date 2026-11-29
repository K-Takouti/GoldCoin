from dataclasses import dataclass, field

import numpy as np


@dataclass
class LineSegments:
    original: np.ndarray
    history: list[np.ndarray] = field(default_factory=list)

    def __post_init__(self):
        self.original = np.array(self.original, dtype=float, copy=True)
        self.original.setflags(write=False)
        self.history = [np.array(mask, dtype=bool, copy=True) for mask in self.history]

    @property
    def active(self):
        return self.history[-1] if self.history else np.ones(len(self.original), dtype=bool)

    def edit(self, operation, xmin, xmax):
        x = self.original[:, 0]
        visible = self.active & np.isfinite(self.original).all(axis=1)
        inside = (x >= min(xmin, xmax)) & (x <= max(xmin, xmax))
        if not np.any(visible & inside):
            return False
        mask = self.active & (inside if operation == "keep" else ~inside)
        if not np.any(mask & visible) or np.array_equal(mask, self.active):
            return False
        self.history.append(mask)
        return True

    def points(self):
        points = self.original.copy()
        points[~self.active] = np.nan
        return points

    def undo(self):
        self.history.pop()

