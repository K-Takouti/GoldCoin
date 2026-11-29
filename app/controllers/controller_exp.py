from app.diagnostics import diagnostics
from typing import Callable, Dict, List

from app.simulations.base_simulation import BaseSimulation
from app.simulations.exp.base_experimental_simulation import BaseExperimentalSimulation
from app.uis.main_gui import MainView


from PyQt6.QtCore import Qt, QObject, QSignalBlocker, pyqtSignal
from PyQt6.QtWidgets import QLineEdit, QScrollArea, QVBoxLayout, QWidget

from app.utils.utils_const import SimulationTag
from app.simulations.manager_simulations import ManagerSimulation
from app.utils.main_utils import show_error_popup


################################################################
#                       Experimental                           #
################################################################

class ControllerExp(QObject):
    data_changed = pyqtSignal()

    TAG = SimulationTag.EXPERIMENTAL

    def __init__(self, view : MainView , mng_sims : ManagerSimulation):
        super().__init__(view)
        # --------------------------------------- Model/view
        self.view       : MainView                          = view
        self.mng_sims   : ManagerSimulation                 = mng_sims
        self.sims_list  : List[BaseSimulation]              = self.mng_sims.create_simulations(self.TAG)
        

        # --------------------------------------- View : Relevant Widgets  

        # --- Widgets
        self.upload_button      = self.view.upload_button
        self.show_original_points = self.view.exp_section.show_original_points
        self._upload_style = self.upload_button.styleSheet()
        exp_plot_button         = self.view.exp_plot_button
        self.placeholder_layout = self.view.exp_placeholder_widget.layout()
        self.placeholder_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        for model_widget in self.sims_list:
            self.placeholder_layout.addWidget(model_widget,alignment=Qt.AlignmentFlag.AlignTop)
            model_widget.style_changed.connect(
                lambda model=model_widget: self.view.main_figure.manager_lines.set_simulation_style(model))

        # --- Attributes
        self.success_upload : bool|None     = self.mng_sims.get_success_upload(self.TAG) 
        self.id_name        : str           = self.mng_sims.get_id_name(self.TAG)

        # --- Methodes
        self.upload_data    : Callable      = self.mng_sims.get_upload_func(self.TAG)
        

        # --------------------------------------- Signal Connections
        self.upload_button.clicked.connect(self.upload_path)
        exp_plot_button.clicked.connect(self.plot_simulation)
        self.show_original_points.toggled.connect(self.update_original_points)
        self.refresh_upload()


    # ✔️ 
    def upload_path(self):
        diagnostics.event("Import requested")
        previous = BaseExperimentalSimulation.wave_lengths
        self.upload_data()
        if BaseExperimentalSimulation.wave_lengths is not previous:
            self.refresh_upload()
            self.data_changed.emit()

    def refresh_upload(self, show_points=None):
        self.success_upload = self.mng_sims.get_success_upload(self.TAG)
        self.id_name = self.mng_sims.get_id_name(self.TAG)
        self.show_original_points.setEnabled(bool(self.success_upload))
        if show_points is not None or not self.success_upload:
            with QSignalBlocker(self.show_original_points):
                self.show_original_points.setChecked(bool(self.success_upload and show_points))
        self.update_original_points(self.show_original_points.isChecked())
        if self.success_upload:
            new_style = self._upload_style + "background-color: #00cc44;border: 2px #00cc44;"
            self.upload_button.setStyleSheet(new_style)
            self.view.status_upload.setText(self.id_name)
        else:
            self.upload_button.setStyleSheet(self._upload_style)
            self.view.status_upload.setText("No file uploaded")

    def update_original_points(self, visible):
        source = BaseExperimentalSimulation
        points = (source.wave_lengths, source.absorbance) if visible else None
        self.view.main_figure.manager_lines.set_original_points(points)

    # ✔️
    def plot_simulation(self):
        diagnostics.event("Simulation requested")
        selected = [sim for sim in self.sims_list if sim.isChecked()]
        if not selected:
            return
        if not self.success_upload:
            self.upload_path()
        if self.success_upload:
            try:
                self.mng_sims.plot_simulations(selected, self.view.main_figure)
            except ValueError as error:
                show_error_popup(str(error))
