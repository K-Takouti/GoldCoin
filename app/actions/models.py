from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class LineAction:
    key: str
    label: str
    execute: Callable[[tuple[str, ...]], None]
    category: str = "Line actions"
    enabled: Callable[[tuple[str, ...]], bool] = lambda targets: bool(targets)
    single_line: bool = False

    def is_enabled(self, targets):
        return (not self.single_line or len(targets) == 1) and self.enabled(targets)
