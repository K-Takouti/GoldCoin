from copy import deepcopy

import numpy as np
from PyQt6.QtWidgets import QFileDialog, QPushButton
from app.models.simulation import Parameter
from app.simulations.exp.base_experimental_simulation import BaseExperimentalSimulation
from app.simulations.scientific import mix_absorbance
from app.simulations.execution import calculate_direct
from app.utils.main_utils import show_error_popup
from .metadata import TITLE, DESCRIPTION


class SpectralMixtureSimulation(BaseExperimentalSimulation):
    widget_name = "spectral_mixture"
    title_label = TITLE
    description = DESCRIPTION
    parameter_units = {"stock_fraction": "dimensionless", "path_ratio": "dimensionless"}
    output_units = {"wavelength": "nm", "absorbance": "dimensionless"}
    parameters = [Parameter("stock_fraction", "Stock 1 volume fraction", 0.5),
                  Parameter("path_ratio", "Mixture / reference path", 1)]

    def __init__(self, *, config=None):
        super().__init__(config=config)
        self.second_source = None
        self.setChecked(False)
        self.load_second_button = QPushButton("Load stock 2 spectrum")
        self.load_second_button.clicked.connect(self.load_second)
        self.layout_main.insertRow(1, self.load_second_button)

    def load_second(self):
        path, _ = QFileDialog.getOpenFileName(self, "Stock 2: wavelength (nm), absorbance")
        if path:
            try:
                self.set_second_source(path)
            except (OSError, ValueError) as error:
                show_error_popup(str(error))

    def set_second_source(self, path):
        data = np.loadtxt(path, ndmin=2)
        if data.shape[1] != 2 or len(data) < 2 or not np.isfinite(data).all():
            raise ValueError("Stock 2 requires two finite wavelength/absorbance columns and at least two rows.")
        if data[-1, 0] < data[0, 0]:
            data = data[::-1]
        if not np.all(np.diff(data[:, 0]) > 0):
            raise ValueError("Stock 2 wavelengths must be strictly monotonic.")
        self.second_source = {"path": str(path), "wavelengths": data[:, 0], "absorbance": data[:, 1],
                              "units": {"wavelengths": "nm", "absorbance": "dimensionless"}}
        self.load_second_button.setText("Stock 2 loaded (click to replace)")
        self.setChecked(True)
        self.state_changed.emit()

    def capture_state(self):
        return {"stock_2": deepcopy(self.second_source)}

    def restore_state(self, state):
        self.second_source = deepcopy(state.get("stock_2"))
        self.load_second_button.setText("Stock 2 loaded (click to replace)" if self.second_source else "Load stock 2 spectrum")

    def source_data(self):
        return {"stock_1": super().source_data(), "stock_2": self.second_source}

    def calculate(self, params, *, execute=calculate_direct):
        super().calculate(params)
        if self.second_source is None:
            raise ValueError("Load stock 2 before calculating a spectral mixture.")
        second = self.second_source
        lower = max(self.wave_lengths[0], second["wavelengths"][0])
        upper = min(self.wave_lengths[-1], second["wavelengths"][-1])
        if lower >= upper:
            raise ValueError("Stock spectra must have an overlapping wavelength interval.")
        wavelength = np.linspace(lower, upper, self.spline.num_pts)
        first_y = self.spline_it(self.wave_lengths, self.absorbance, wavelength)
        second_y = self.spline_it(second["wavelengths"], second["absorbance"], wavelength)
        return wavelength, execute(mix_absorbance, first_y, second_y, self.stock_fraction.item(), self.path_ratio.item())
