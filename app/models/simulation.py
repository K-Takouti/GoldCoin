from dataclasses import dataclass, fields
from typing import ClassVar, List, Optional


@dataclass(frozen=False, slots=True)
class Parameter:
    ''' Paramters for the simulations, used to generate the input fields in the UI and to store the values'''
    name        : str
    label_text  : str
    init_val    : float

    min         : Optional[float] = None
    max         : Optional[float] = None
    step        : Optional[float] = None

    mode_gauss  : bool            = False # Activates the mode gauss Button
    mean        : Optional[float] = None
    sigma       : Optional[float] = None
    num         : Optional[int]   = None

    # --- Class-level Attributes
    fields_steps    : ClassVar[List[str]] = ["min","max","step"]
    fields_gauss    : ClassVar[List[str]] = ["mean","sigma","num"]

    def __post_init__(self):
        if self.min is None:
            self.min = self.init_val

    def __iter__(self):
        for f in fields(self):
            yield getattr(self, f.name)


    @property
    def active_fields(self) -> dict:
        keys = self.fields_gauss if self.mode_gauss else self.fields_steps
        return {key: getattr(self, key) for key in keys}