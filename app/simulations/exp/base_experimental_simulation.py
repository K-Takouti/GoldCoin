import os

from numpy import array, loadtxt, isfinite, diff
from PyQt6.QtWidgets import QFileDialog

from app.utils.main_utils import show_error_popup
from app.config.paths import documents_directory
from app.simulations.base_simulation import BaseSimulation
from app.utils.utils_const import SimulationTag


class BaseExperimentalSimulation(BaseSimulation):

    # --- These will be available in subclasses after loading data
    tag              = SimulationTag.EXPERIMENTAL
    success_upload   = False                      # except this one                 # TODO HER WE HARDCODED RETURNS , SEE IF WE CAN DO BETTER
    id_name          = None                       # Id of the loaded data
    wave_lengths     = None                       
    absorbance       = None
    len_wave_lengths = None 

    def source_data(self):
        return {"kind": "experimental", "name": self.id_name, "path": getattr(self, "path", None),
                "wavelengths": self.wave_lengths, "absorbance": self.absorbance,
                "units": {"wavelengths": "nm", "absorbance": "dimensionless"}}

    # --- Upload Method
    @classmethod
    def upload_data(cls, *, directory=None, remember_directory=None) -> None:
        """
        Load two whitespace-separated columns of wavelength in nm and absorbance.
        Accept at least two finite rows with strictly monotonic wavelengths.
        """

        try:
            file_path,_ = QFileDialog.getOpenFileName(None,'Open File', directory or documents_directory(),"All Files (*)")
            if file_path:
                path = os.path.normpath(file_path)
                if remember_directory is not None:
                    remember_directory(os.path.dirname(path))


                _data = loadtxt(path, ndmin=2, encoding="utf-8")

                # convert string to float
                if _data.shape[1] == 2:
                    if len(_data) < 2 or not isfinite(_data).all():
                        raise ValueError("At least two finite wavelength/absorbance pairs are required.")
                    if _data[-1, 0] < _data[0, 0]:
                        _data = _data[::-1]
                    if not (diff(_data[:, 0]) > 0).all():
                        raise ValueError("Wavelengths must be strictly increasing or decreasing, without duplicates.")
                    cls.path = path
                    cls.id_name = os.path.splitext(os.path.basename(path))[0]
                    cls.wave_lengths = array(_data[:, 0])
                    cls.absorbance = array(_data[:, 1])
                    cls.len_wave_lengths = len(cls.wave_lengths)

                    cls.success_upload = True
                else:
                    show_error_popup("Required format: Two columns expected:\n 1. Wavelength (nm) | 2. Absorbance")
        except Exception as e:
            show_error_popup(
                f"Could not import spectrum. Use two whitespace-separated columns: wavelength (nm) and absorbance. "
                f"Use a single decimal point or scientific notation, without thousands separators.\n{e}")
