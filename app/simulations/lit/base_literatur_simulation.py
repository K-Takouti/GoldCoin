
import os
import numpy as np

from numpy import array, loadtxt

from app.utils.main_utils import show_error_popup
from app.simulations.base_simulation import BaseSimulation
from app.utils.utils_const import EV_TO_LAMBDA_FACTOR, SimulationTag
from app.config.catalog import LITERATURE_MATERIALS, LITERATURE_DATA_DIR


class BaseLiteraturSimulation(BaseSimulation):
    """
    File Loading
    ---------------- 
        Currently supports only files with the following format:
        Literatur data :
            Energy ev | n_real_part | n_imag_part
        Experimental data :
            Wavelength nm | absorbance
    """
    
    # --- These will be available in subclasses after loading data
    interpolation_method = "linear"
    tag                     = SimulationTag.LITERATURE
    id_name                 = None          # Id of the loaded data
    wave_lengths            = None          # In nm 
    len_wave_lengths : int  = None          # length of data
    energy                  = None          # eV                                 
    n_real_part             = None          # NDArray
    n_imag_part             = None          # NDArray
    n_element               = None          # NDArray[np.complex_]

    def source_data(self):
        return {"kind": "literature", "material": self.id_name,
                "wavelengths": self.wave_lengths, "refractive_index": self.n_element,
                "units": {"wavelengths": "nm", "refractive_index": "dimensionless"}}

    # --- Upload Method
    @classmethod
    def upload_data(cls, element):
        """
        - Literatur data :
            Energy ev | n_real_part | n_imag_part
        """

        def _splitting_the_data(data):  # -> len_wave_lengths, wave_lengths, n_real_part, n_imag_part
            _energy = data[:, 0]
            _n_real_part = data[:, 1]
            _n_imag_part = data[:, 2]

            _wave_lengths = EV_TO_LAMBDA_FACTOR / _energy
            _len_wave_lengths = len(_wave_lengths)

            # If wavelengths decrease from high to low, reverse order
            if _wave_lengths[-1] - _wave_lengths[0] < 0:
                _energy = _energy[::-1] # Now The Energie are from high to low
                _wave_lengths = _wave_lengths[::-1]
                _n_real_part = _n_real_part[::-1]
                _n_imag_part = _n_imag_part[::-1]

            cls.id_name = element
            cls.energy = _energy
            cls.wave_lengths = _wave_lengths
            cls.len_wave_lengths = _len_wave_lengths
            cls.n_real_part = _n_real_part
            cls.n_imag_part = _n_imag_part
            cls.n_element = array(cls.n_real_part) + 1j * np.array(cls.n_imag_part)

        def _get_id_name(path):
            cls.id_name = os.path.splitext(os.path.basename(path))[0]


        # Choosing the element
        _current_element = element.capitalize()
        try:
            if _current_element in LITERATURE_MATERIALS:
                _path = str(LITERATURE_DATA_DIR / f"{_current_element}.dat")
                _data = loadtxt(_path)
                _get_id_name(_path)
                _splitting_the_data(_data)


        except Exception as e:
            show_error_popup(f"An unexpected error occurred: {str(e)}")




#%% Test
"""
--------------------------       --------------------------
-------------------------- TESTS --------------------------
--------------------------       --------------------------
"""

''' python -m app.simulations.lit.base_literatur_simulation '''

if __name__ == '__main__':

    from PyQt6.QtWidgets import QWidget,QVBoxLayout,QPushButton, QApplication, QComboBox
    from app.utils.utils_figure.figure_widget import AppFigureCanvas
    from app.utils.utils_figure.figure_custom import FigureCustom
    from app.models.simulation import Parameter

    class TestSimulation(BaseLiteraturSimulation):
        def __init__(self):

            self.widget_name = "Literature_Base"
            self.title_label = "Literature_Label"

            # --- The Parameters
            para_1 = Parameter( name        = "par_1" , 
                                label_text  = "Test Parameter One", 
                                init_val    = 50,
                                mode_gauss  = True)
            para_2 = Parameter( name        = "par_2",
                                label_text  = "Test Parameter Two",
                                init_val    = 100)
            
            self.parameters = [para_1,para_2]

            super().__init__()

            
        
        def calculate(self,*args,**kwargs):
            super().calculate(*args,**kwargs) # After this call the parameters are available  

            print(self.wave_lengths , self.n_real_part)

            return self.wave_lengths , self.n_real_part


    class MainLayout(QWidget):
        def __init__(self):
            super().__init__()

            self.test_simulation = TestSimulation()

            # Figure
            figure = FigureCustom()

            # Set Layout
            self.setLayout(QVBoxLayout())
            self.main_figure = AppFigureCanvas(figure=figure)
            self.layout().addWidget(self.main_figure)

            # Loading button
            element_list = ["au", "ag","ag_crc","ga", "ge","ni","si"]

            combo_box = QComboBox()
            combo_box.addItems(element_list)
            combo_box.currentTextChanged.connect(self._on_text_changed)
            self.layout().addWidget(combo_box)


            # Plotting Button
            my_button_plot = QPushButton("plot", clicked=lambda: self.plot_simulation())
            self.layout().addWidget(my_button_plot)


        def plot_simulation(self):
            try:
                bundle = self.test_simulation.get_sim_lines()
            except Exception as e:
                print("EXCEPTION IN GET SIM LINES")

            try:
                self.main_figure.add_line_bundle(bundle)
            except Exception as e:
                print("EXCEPTION IN BUNDLE")


        # --- ComboxBox

        def _on_text_changed(self, text):
            try:
                self.test_simulation.upload_data(text)
            except Exception as e:
                print(" ERROR in UPLOADING DATA")
                print(e)

    app = QApplication([])
    mw = MainLayout()
    mw.show()
    app.exec()












