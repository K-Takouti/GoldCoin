from app.models.simulation import Parameter
from app.simulations.lit.base_literatur_simulation import BaseLiteraturSimulation
from app.simulations.scientific import material_grid, extinction_absorbance
from app.simulations.execution import calculate_direct
from .metadata import TITLE, DESCRIPTION


class MieModell(BaseLiteraturSimulation):
    widget_name = "mie_modell"
    title_label = TITLE
    description = DESCRIPTION
    model_version = 2
    parameter_units = {"mie_radius_nm": "nm", "n_medium": "dimensionless", "number_density_um3": "particles/um^3", "path_mm": "mm"}
    output_units = {"wavelength": "nm", "absorbance": "dimensionless"}
    parameters = [Parameter("mie_radius_nm", "Sphere radius (nm)", 15),
                  Parameter("n_medium", "Host refractive index", 1.33),
                  Parameter("number_density_um3", "Number density (particles/µm³)", 1),
                  Parameter("path_mm", "Optical path (mm)", 1)]

    def calculate(self, params, *, execute=calculate_direct):
        super().calculate(params)
        wavelength, index = material_grid(self.wave_lengths, self.n_element, self.spline.num_pts)
        return wavelength, execute(extinction_absorbance, wavelength, self.mie_radius_nm.item(), index,
            self.n_medium.item(), self.number_density_um3.item(), self.path_mm.item(), cancellable=True)
