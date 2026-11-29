from app.diagnostics import diagnostics
from app.simulations.base_simulation import BaseSimulation
from app.simulations.exp.base_experimental_simulation import BaseExperimentalSimulation
from app.simulations.lit.base_literatur_simulation import BaseLiteraturSimulation
from app.uis.lit.lit_gui import LiteraturSection
from app.uis.main_gui import MainView
from typing import List , Dict, Callable


from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLineEdit,QComboBox, QPushButton

from app.utils.utils_const import SimulationTag
from app.simulations.manager_simulations import ManagerSimulation
from app.utils.main_utils import show_error_popup



################################################################
#                        Literature                            #
################################################################

class ControllerLit:

    TAG =  SimulationTag.LITERATURE

    def __init__(self, view : MainView , mng_sims):
        # --------------------------------------- The simualtion models
        self.view       : MainView                  = view
        self.mng_sims   : ManagerSimulation         = mng_sims
        self.sims_list  : List[BaseSimulation]      = self.mng_sims.create_simulations(self.TAG)


        # --------------------------------------- View : Relevant Widgets/Attributes
        # --- Widgets
        self.lit_section        : LiteraturSection  = self.view.lit_section
        self.element_dropbox    : QComboBox         = self.view.lit_section.element_dropbox
        self.placeholder_layout                     = self.view.lit_placeholder_widget.layout()
        self.placeholder_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.plot_button        : QPushButton       = self.view.lit_plot_button

        for model_widget in  self.sims_list:                    # TODO populate the comboBox
            self.placeholder_layout.addWidget(model_widget,alignment=Qt.AlignmentFlag.AlignTop)
            model_widget.style_changed.connect(
                lambda model=model_widget: self.view.main_figure.manager_lines.set_simulation_style(model))

        # --- Attributes

        # --------------------------------------- Model : Relevant  Attr/Methodes
        # --- Methodes
        upload_element : Callable =  self.mng_sims.get_upload_func(self.TAG)

        # --------------------------------------- Signal Connection
        self.lit_section.element_changed.connect( lambda element : upload_element(element))
        self.plot_button.clicked.connect(self.plot_simulation)

        # --------------------------------------- Init
        upload_element(self.element_dropbox.currentData())


    def plot_simulation(self):
        diagnostics.event("Simulation requested")
        selected = [sim for sim in self.sims_list if sim.isChecked()]
        if not selected:
            return
        try:
            self.mng_sims.plot_simulations(selected, self.view.main_figure)
        except ValueError as error:
            show_error_popup(str(error))
