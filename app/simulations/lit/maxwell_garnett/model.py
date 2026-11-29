from app.models.simulation import Parameter
from app.simulations.lit.base_literatur_simulation import BaseLiteraturSimulation
from app.simulations.scientific import material_grid, effective_absorbance
from app.simulations.execution import calculate_direct
from .metadata import TITLE, DESCRIPTION


class MaxwellGarnettSimulation(BaseLiteraturSimulation):
    widget_name = "maxwell_garnett"
    title_label = TITLE
    description = DESCRIPTION
    model_version = 2
    parameter_units = {"n_medium": "dimensionless", "volume_fraction": "dimensionless", "path_mm": "mm"}
    output_units = {"wavelength": "nm", "decadic_attenuation": "dimensionless"}
    parameters = [Parameter("n_medium", "Host refractive index", 1.33),
                  Parameter("volume_fraction", "Particle volume fraction", 0.0001),
                  Parameter("path_mm", "Optical path (mm)", 1)]

    def calculate(self, params, *, execute=calculate_direct):
        super().calculate(params)
        wavelength, index = material_grid(self.wave_lengths, self.n_element, self.spline.num_pts)
        return wavelength, execute(effective_absorbance, wavelength, index, self.n_medium.item(),
            self.volume_fraction.item(), self.path_mm.item())
