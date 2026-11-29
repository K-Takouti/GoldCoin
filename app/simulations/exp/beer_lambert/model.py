import numpy as np
from app.models.simulation import Parameter
from app.simulations.exp.base_experimental_simulation import BaseExperimentalSimulation
from app.simulations.scientific import scale_absorbance
from app.simulations.execution import calculate_direct
from .metadata import TITLE, DESCRIPTION


class BeerLambertSimulation(BaseExperimentalSimulation):
    widget_name = "beer_lambert_scaling"
    title_label = TITLE
    description = DESCRIPTION
    parameter_units = {"concentration_ratio": "dimensionless", "path_ratio": "dimensionless"}
    output_units = {"wavelength": "nm", "absorbance": "dimensionless"}
    parameters = [Parameter("concentration_ratio", "Target / reference concentration", 1, mode_gauss=True),
                  Parameter("path_ratio", "Target / reference path", 1)]

    def calculate(self, params, *, execute=calculate_direct):
        super().calculate(params)
        wavelength = np.linspace(self.wave_lengths[0], self.wave_lengths[-1], self.spline.num_pts)
        absorbance = self.spline_it(self.wave_lengths, self.absorbance, wavelength)
        return wavelength, execute(scale_absorbance, absorbance, self.concentration_ratio.item(), self.path_ratio.item())
