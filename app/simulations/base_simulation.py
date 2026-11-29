import numpy as np
from numpy import array
from app.models.uncertainty import ensemble_spread
from matplotlib.lines import Line2D
from matplotlib.colors import to_hex
from copy import copy
from uuid import uuid4
from random import randrange
from math import prod

# --- PyQt imports
from PyQt6.QtGui import QIntValidator,QDoubleValidator
from PyQt6.QtCore import pyqtSignal, QLocale
from PyQt6.QtWidgets import QGridLayout, QSizePolicy, QPushButton, QLabel, QFormLayout, QWidget, QLineEdit, QHBoxLayout, QStackedLayout, QGroupBox, QToolButton, QComboBox, QVBoxLayout

# -- App imports
from app.models.plot import CurveLimitError, ModelErrorBarStyle, ModelLine, ModelLineStyle, ModelSpline
from app.models.simulation import Parameter
from app.simulations.parameters import sample_steps, sample_normal, parameter_combinations, step_count, normal_count
from app.simulations.provenance import capture_provenance
from app.config.models.model_app import AppConfig, SimulationConfig
from app.config.paths import resource_path
from app.utils.utils_const import SimulationTag
from app.resources.icon_theme_manager import IconThemeManager
from app.uis.dialogs.linestyle_dialog import LineStyleSelector, AppearanceToggles
from app.uis.dialogs.gauss_dialog import GaussianDialog
from app.utils.utils_uis import StylableLine, WrappingCheckBox
from app.utils.main_utils import show_error_popup

from app.models.plot import ModelLineBundle
from app.utils.utils_uis import CustomDoubleValidator


class BaseSimulation(QGroupBox):
    """Build simulation controls, sample parameters, and manage plotted results."""
    
    # ------------------------------ These must be implemented in subclasses with the following type

    # --- Second Layer - BaseLiteratur and BaseExperimental
    tag         : SimulationTag     # Whether Class is Experimental or Literature

    # --- Third Layer -  Example,Mie,...
    widget_name : str               # Qt widgetname, third layer identifier -
    title_label : str               # Title that will appear at the top of the Qt group
    parameters  : list[Parameter]   # For a User to add if they want to add a Model (Example Mie)

    # ------------------------------ PyQt signals
    description = ""
    model_version = 1
    parameter_units = {}
    output_units = {}

    help_requested = pyqtSignal(str)
    parameters_changed = pyqtSignal() 
    state_changed = pyqtSignal()
    style_changed = pyqtSignal()

    def __init__(self, *, config: AppConfig | None = None):
        super().__init__()
        config = config if config is not None else AppConfig()
        self._config = config
        self._antialias = config.figure.antialias
        self._max_parameter_combinations = min(config.simulation.max_parameter_combinations, SimulationConfig.PLOT_CURVE_LIMIT)
        self._gaussian_sample_count = min(config.simulation.gaussian_sample_count, max(1, self._max_parameter_combinations - 1))

        # ---------------------------------------------- Vaidate Instance has Attributes
        self._validate_instance_has_attrs()
        self.parameters = [copy(par) for par in self.parameters]

        # --- Set the parameters as attributes with the name of the parameter and the initial value
        for par in self.parameters:
            setattr(self, "_"+par.name , array([par.init_val]))

        # ---------------------------------------------- All the Models a Line needs 
        ''' Ui updates are saved here '''
        self.spline         = ModelSpline(name=config.simulation.spline_method, num_pts=config.simulation.spline_points)
        self.line_style     = ModelLineStyle(linewidth=config.figure.line_width)
        self.error_style    = ModelErrorBarStyle()
        saved_style = config.simulation.line_styles.get(self.widget_name)
        if saved_style is not None:
            self.line_style = ModelLineStyle(**saved_style["line"])
            self.error_style = ModelErrorBarStyle(**saved_style["error"])

        # ---------------------------------------------- Validator
        self.validator = CustomDoubleValidator(bottom=0.0 , top=1e9, decimals=4)
        self.validator.setNotation(QDoubleValidator.Notation.StandardNotation)
        locale = QLocale(QLocale.Language.English) # Important for the validator
        self.validator.setLocale(locale)

        # ---------------------------------------------- Flags
        self._flag_mode = False   # False : Steps / True: Gauss     # TODO I don't like this one , but what can we do ? 

        # ---------------------------------------------- Initialize Group Box
        self._initialize_groupbox()

        # ---------------------------------------------- Create the edit fields Dynamically
        self.add_edit_fields()

        # ---------------------------------------------- Create the Spline Section
        self.add_spline_dropbox()
        self.appearance_separator = StylableLine(color=self.line_style.color)
        self.layout_main.addRow(self.appearance_separator)
        self.layout_main.addRow(self.appearance)
        self.layout_main.addRow(self.error_notice)
        self.apply_identity_style()

        # ---------------------------------------------- Connect signals
        self.parameters_changed.connect(self.update_model) 

    def apply_config(self, config):
        previous = self._config
        self._config = config
        self._antialias = config.figure.antialias
        self._max_parameter_combinations = min(config.simulation.max_parameter_combinations, SimulationConfig.PLOT_CURVE_LIMIT)
        self._gaussian_sample_count = min(config.simulation.gaussian_sample_count, max(1, self._max_parameter_combinations - 1))
        if (self.widget_name not in config.simulation.line_styles
                and self.line_style.linewidth == previous.figure.line_width):
            self.line_style.linewidth = config.figure.line_width
        if self.spline.name == previous.simulation.spline_method:
            self.findChild(QComboBox).setCurrentText(config.simulation.spline_method)
        if (config.simulation.spline_points != previous.simulation.spline_points
                and self.spline.num_pts == previous.simulation.spline_points):
            self.spline.num_pts = config.simulation.spline_points
            self.edit_num_spline_pts.setText(str(self.spline.num_pts))



################################################################################################################################
#                                                 Helpers                                                        #
################################################################################################################################

    def _validate_instance_has_attrs(self):
        has_attrs = {   
            "tag"           : hasattr(self, "tag") , 
            "parameters"    : hasattr(self, "parameters"),
            "widget_name"   : hasattr(self, "widget_name"),
            "title_label"   : hasattr(self, "title_label"),}

        for attr, has_attr in has_attrs.items():
            if not has_attr:
                raise NotImplementedError(f"Subclasses must implement the attribute {attr}")

        count_mode = 0              # TODO Maybe This Thing is unnecessary
        for p in self.parameters:
            if p.mode_gauss:
                count_mode += 1
        if count_mode >= 2:
            raise ValueError("Only One single Parameter is allowed to have Gauss Mode ") 


    @classmethod
    def _new_id_bundle(cls, tag: SimulationTag, model: str):
        return f"{tag.value}_{model}_{uuid4().hex}"
    
    def _new_id_line(self, id_bundle, idx):
        return f"{id_bundle}_{idx}"

    def _new_bundle_lines(self) -> ModelLineBundle:
        id_bundle         = self._new_id_bundle(self.tag ,self.widget_name )
        return ModelLineBundle( id_bundle   = id_bundle, 
                                tag         = self.tag, 
                                model       = self.widget_name,
                                parameters  = [copy(par) for par in self.parameters])

    def _set_parameters(self) -> None: 
        '''  Helper that sets the Values of the ListParameters as Instance Values 
             So They can be used inside the methode get_sim_lines '''
        for par in self.parameters:
            if self._flag_mode and par.mode_gauss:
                self._set_normal(par)
            else:
                self._set_steps(par)



################################################################################################################################
#                                                  To Override methodes                                                        #
################################################################################################################################
    '''  Here we are not using abstract methodes because it interfers with pyqt'''
    
    # --- Must override in second level
    def upload_data(self):
        ''' Must be be implemented in Experimental and Literatur BaseClasses (Second Layer)
            Important : decorate this function with @classmethod 
            Reason    : This Allows Changes to apply for all class instances
        '''
        pass

    # --- Must override in third level
    def calculate(self,*args,**kwargs):
        ''' Calculation function that is meant to be implemented in subclasses (Third Layer). 
            Important : super function must be called to make the parameters available.
            Available : the splint_it methode
        '''
        for key, value in args[0].items():
                setattr(self, key, value)
        self.parameters_changed.emit() # calls update model

    # --- Optional Override
    def update_model(self):
        ''' Can be implemented in subclasses if changes 
        to parameters influences the value of other parameters (ThirdLayer)'''
        pass

    def source_data(self):
        return {}

    def capture_state(self):
        return {}

    def restore_state(self, state):
        pass

################################################################################################################################
#                                                       Model related                                                          #
################################################################################################################################
    def _build_parameters(self, params):
        # TODO float of array is depricated
        return {
            par.label_text: params[par.name].astype(float)
            for par in self.parameters
        }


    def _get_backed_model_line(self, id_bundle, params , id_idx, execute=None):
        id_line     = self._new_id_line(id_bundle,id_idx)
        parameters  = self._build_parameters(params)
        points = self.calculate(params) if execute is None else self.calculate(params, execute=execute)
        line        = Line2D(*points,picker=True, antialiased=self._antialias)
        line.set_gid(id_line)
        line_style = self.line_style.mpl_line_style()
        line.update(line_style)
        return ModelLine(   id_line     = id_line, 
                            line        = line, 
                            parameters  = parameters, 
                            linestyle   = copy(self.line_style),
                            errorstyle  = copy(self.error_style),
                            spline      = copy(self.spline))

    def requested_line_count(self):
        counts = {par.name: normal_count(par) if self._flag_mode and par.mode_gauss else step_count(par)
                  for par in self.parameters}
        count = prod(counts.values())
        gaussian = [par.name for par in self.parameters if self._flag_mode and par.mode_gauss]
        if len(gaussian) == 1 and counts[gaussian[0]] >= 2:
            count += count // counts[gaussian[0]]
        return count

    def get_sim_lines(self, *, execute=None) -> ModelLineBundle:
        ''' Called in controller in the plot function '''
        count = self.requested_line_count()
        if count > self._max_parameter_combinations:
            raise CurveLimitError(f"Requested {count:,} curves, including ensemble means. "
                                  f"The limit is {self._max_parameter_combinations:,} curves per Plot action.")
        # --- Sets the values of the list Parameters as Instance Values so They can be used inside the methode calculate
        self._set_parameters()  
        # --- After That : We group these values in a dict
        params   = { par.name : getattr(self,"_"+par.name) for par in  self.parameters }
        bundle_lines = self._new_bundle_lines()
        for index, combination in enumerate(parameter_combinations(params, self._max_parameter_combinations)):
            bundle_lines.add_model_line(self._get_backed_model_line(bundle_lines.id_bundle, combination, index, execute))

        gaussian = [par.name for par in self.parameters if self._flag_mode and par.mode_gauss]
        if len(gaussian) == 1 and len(params[gaussian[0]]) >= 2:
            fixed = [par.label_text for par in self.parameters if par.name not in gaussian]
            groups = {}
            for model in bundle_lines.model_lines:
                key = tuple(float(model.parameters[name].item()) for name in fixed)
                groups.setdefault(key, []).append(model)
            for models in groups.values():
                x = models[0].line.get_xdata()
                if not all(np.array_equal(x, model.line.get_xdata()) for model in models):
                    continue
                mean, uncertainty = ensemble_spread([model.line.get_ydata() for model in models])
                summary = ModelLine(
                    id_line=self._new_id_line(bundle_lines.id_bundle, len(bundle_lines.model_lines)),
                    line=Line2D(x, mean, label="Gaussian ensemble mean ±1 SD"),
                    parameters={name: models[0].parameters[name] for name in fixed},
                    linestyle=copy(self.line_style), errorstyle=copy(self.error_style),
                    uncertainty=uncertainty,
                )
                bundle_lines.add_model_line(summary)

        summaries = [model for model in bundle_lines.model_lines if model.uncertainty is not None]
        if summaries:
            self.error_notice.setText(f"Mean ±1 SD · {summaries[0].uncertainty.sample_count} Gaussian samples")
        elif any(par.mode_gauss for par in self.parameters):
            self.error_notice.setText("No error bars: set Gaussian σ and n ≥ 2, then Plot.")
        bundle_lines.provenance = capture_provenance(self, params)
        return bundle_lines

    def spline_it(self, x, y, x_spline):
        ''' Can be called in the third level in the calculate methode '''
        spline_func = self.spline.get_spline(x, y)
        return spline_func(x_spline)

    def _set_steps(self, par: Parameter):
        setattr(self, "_" + par.name, sample_steps(par, self._max_parameter_combinations))

    def _set_normal(self, par: Parameter):
        setattr(self, "_" + par.name, sample_normal(par, self._max_parameter_combinations))


################################################################################################################################
#                                                    Group Box Related                                                         #
################################################################################################################################ 
    
    def _initialize_groupbox(self) -> None:
        """Initialize the group box UI layout and header."""

        self.setProperty("simulation", True)
        self.setAccessibleName(self.title_label)
        self.setCheckable(True)
        self.setChecked(True)

        # --- Set Layout
        self.layout_main = QFormLayout()
        self.layout_main.setContentsMargins(10, 10, 10, 10)
        self.layout_main.setVerticalSpacing(8)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.heading = WrappingCheckBox(self.title_label, self)
        self.heading.setObjectName("simulationHeading")
        self.heading.setChecked(self.isChecked())
        self.heading.toggled.connect(self.setChecked)
        self.toggled.connect(self.heading.setChecked)
        self.toggled.connect(lambda: self.heading.setEnabled(True))
        root.addWidget(self.heading)
        root.addLayout(self.layout_main)

        # --- LineStyle Button
        self.line_config_btn = QToolButton()
        self.line_config_btn.setObjectName(f"LineConfigBtn_{self.widget_name}")
        IconThemeManager.bind(self.line_config_btn, "settings_icon")
        self.line_config_btn.setStyleSheet(self._get_style_sheet(self.line_style.color))
        self.line_config_btn.setFixedWidth(36)
        self.line_config_btn.setToolTip("Color and Line Style")
        self.line_config_btn.clicked.connect(self.open_line_style_selector)

        row = QHBoxLayout()
        self.info_button = QToolButton()
        IconThemeManager.bind(self.info_button, "info_icon")
        self.info_button.setToolTip(f"Learn about {self.title_label}")
        self.info_button.setAccessibleName(f"Help for {self.title_label}")
        self.info_button.clicked.connect(lambda: self.help_requested.emit(self.widget_name))
        self.toggled.connect(lambda: self.info_button.setEnabled(True))
        row.addWidget(self.info_button)
        row.addStretch(1)
        self.random_color_button = QToolButton()
        self.random_color_button.setText("⚄")
        self.random_color_button.setToolTip("Random color")
        self.random_color_button.setAccessibleName("Random color")
        self.random_color_button.clicked.connect(self.randomize_color)
        row.addWidget(self.random_color_button)
        row.addWidget(self.line_config_btn)     # Add LineStyle Button
        self.layout_main.addRow(row)           

        self.appearance = AppearanceToggles(self.line_style, self)
        self.appearance.changed.connect(self.set_appearance_component)
        self.error_notice = QLabel("Error bars show mean ±1 SD. Use Gauss mode with at least 2 samples, then Plot.")
        if not any(par.mode_gauss for par in self.parameters):
            self.appearance.buttons["show_errors"].setEnabled(False)
            self.appearance.buttons["show_errors"].setToolTip("This simulation has no uncertainty data.")
            self.error_notice.setText("No uncertainty data available for this simulation.")
        self.error_notice.setWordWrap(True)
        self.error_notice.setVisible(self.line_style.show_errors)

        # --- Separator line
        self.line_1 = StylableLine(color=self.line_style.color)   
        self.layout_main.addRow(self.line_1)           

    def showEvent(self, event):
        super().showEvent(event)
        self.heading.setEnabled(True)
        self.info_button.setEnabled(True)

    def add_edit_fields(self) -> None:
        """ Create editable parameter fields (min, max, step).
            Field object names must match Parameter dataclass attributes
            for controller updates to work.
        """

        self._line_edits = []   # Save all the line edits (List of Lists)
        for _ , param in enumerate(self.parameters):
            
            row_label = QHBoxLayout()
            row_label.setSpacing(6)
            label = QLabel(param.label_text)
            label.setWordWrap(True)
            label.setToolTip(param.label_text)
            row_label.addWidget(label)

            # Add the toggle and dialog btn
            if param.mode_gauss:
                row_label.addStretch(1)

                # Add Dialog Button Gauss Settings
                mode_gauss_confi = QToolButton()
                mode_widget_name = str(param.name)+"_gauss_confi_btn"
                mode_gauss_confi.setObjectName(mode_widget_name)
                mode_gauss_confi.setText("⚙")  
                mode_gauss_confi.setToolTip("Set Gauss Parameters")
                mode_gauss_confi.setVisible(False)
                mode_gauss_confi.clicked.connect(self.open_dlg_mode_gauss)
                row_label.addWidget(mode_gauss_confi)

                # Add Toogle btn Mode Gauss
                mode_toggle = QPushButton("Steps")
                mode_toggle.setCheckable(True)
                mode_toggle.setChecked(self._flag_mode)
                mode_toggle.setProperty("mode_widget_name", mode_widget_name)
                mode_toggle.toggled.connect(self.toggle_mode)
                mode_toggle.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
                row_label.addWidget(mode_toggle)

                # As Preparation for Edit Fields
                tmp_row_gaus    = QGridLayout()
                tmp_row_gaus.setSpacing(6)
                stacked_layout  = QStackedLayout()
                stacked_layout.setContentsMargins(0, 0, 0, 0)
                fields_gauss    = param.fields_gauss 
                tmp_list_gauss = []   

            parameter_heading = QWidget()
            row_label.setContentsMargins(0, 0, 0, 0)
            parameter_heading.setLayout(row_label)
            self.layout_main.addRow(parameter_heading)

            tmp_list = []
            tmp_row = QGridLayout()
            tmp_row.setSpacing(6)

            for idx, field in enumerate(param.fields_steps):

                line_edit = QLineEdit()
                line_edit.setObjectName(f"{field}_{param.name}")
                line_edit.setToolTip(label.toolTip())
                line_edit.setMinimumWidth(0)
                line_edit.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                line_edit.setValidator(self.validator)
                line_edit.editingFinished.connect(lambda p=param, f=field, l=line_edit: self._commit_line_edit(p, f, l))
                line_edit.textChanged.connect(lambda txt, p=param, f=field: self._on_text_cleared(txt, p, f))
                tmp_row.addWidget(QLabel(field.capitalize()), 0, idx)
                tmp_row.addWidget(line_edit, 1, idx)

                if param.mode_gauss:
                    line_edit_gauss = QLineEdit()
                    line_edit_gauss.setObjectName(f"{fields_gauss[idx]}_{param.name}")
                    line_edit_gauss.setToolTip(f"{fields_gauss[idx].capitalize()}: {param.label_text}")
                    line_edit_gauss.setMinimumWidth(0)
                    line_edit_gauss.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                    line_edit_gauss.setValidator(self.validator)
                    if fields_gauss[idx] == "num":
                        line_edit_gauss.setValidator(QIntValidator(1, 200000, line_edit_gauss))
                    line_edit_gauss.editingFinished.connect( lambda p=param, f=fields_gauss[idx], l=line_edit_gauss : self._commit_line_edit(p,f,l)) 
                    line_edit_gauss.textChanged.connect(lambda txt, p=param, f=fields_gauss[idx]: self._on_text_cleared(txt, p, f))
                    tmp_row_gaus.addWidget(QLabel(fields_gauss[idx].capitalize()), 0, idx)
                    tmp_row_gaus.addWidget(line_edit_gauss, 1, idx)
                    
                if idx == 0:
                    line_edit.setPlaceholderText(str(param.init_val))
                    if param.mode_gauss:
                        line_edit_gauss.setPlaceholderText(str(param.init_val))
                else:
                    line_edit.textChanged.connect(self._sync_line_edits)
                    tmp_list.append(line_edit)
                    if param.mode_gauss:
                        line_edit_gauss.textChanged.connect(self._sync_line_edits)
                        tmp_list_gauss.append(line_edit_gauss)

            self._line_edits.append((param, False, tmp_list))

            if param.mode_gauss:
                self._line_edits.append((param, True, tmp_list_gauss))
                wdg_step = QWidget()
                tmp_row.setContentsMargins(0, 0, 0, 0)
                wdg_step.setLayout(tmp_row)

                wdg_gauss = QWidget()
                tmp_row_gaus.setContentsMargins(0, 0, 0, 0)
                wdg_gauss.setLayout(tmp_row_gaus)
                
                wdg_step.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
                wdg_gauss.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

                stacked_layout.addWidget(wdg_step)
                stacked_layout.addWidget(wdg_gauss)

                dynamic_field = QWidget()
                dynamic_field.setLayout(stacked_layout)
                dynamic_field.setContentsMargins(0, 0, 0, 0)
                dynamic_field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
                self.layout_main.addRow(dynamic_field)
                mode_toggle.toggled.connect(lambda on: stacked_layout.setCurrentIndex(1 if on else 0)) # TODO Make function + add Flag Mode Gauss
                    
            else:
                self.layout_main.addRow(tmp_row)
            

    # ---------------------------------------------- Helpers
    def _sync_line_edits(self):
        ''' Disable the max and step fields of n-th row if max or step field of the m-th row is filled '''
        active_rows = [(i, le) for i, (par, gaussian, le) in enumerate(self._line_edits)
                       if not par.mode_gauss or gaussian == self._flag_mode]
        filled_index = next((i for i, le in active_rows if any(e.text().strip() for e in le)), None)
        for i, le in active_rows:
            enabled = filled_index is None or i == filled_index
            for e in le:
                e.setEnabled(enabled)

    def _commit_line_edit(self, par:Parameter, field:str, line_edit:QLineEdit):
        """ 
            Read the text from a QLineEdit, convert it to float, and store it
            in the given Parameter field.

            Arguments
            ----------
            par     : (Parameter) The parameter object to update.
            field   : (str) The name of the Parameter attribute to modify.
            line_edit : (QLineEdit) The input widget containing the new numeric value.
        """
        if not line_edit.hasAcceptableInput():
            return
        setattr(par, field, int(line_edit.text()) if field == "num" else float(line_edit.text()))

    def _on_text_cleared(self, txt:str, param:Parameter, field:str):
        if not txt.strip():
            setattr(param, field, param.init_val if field == "min" else None)


################################################################################################################################
#                                                   Line Style Related                                                         #
################################################################################################################################
    def apply_identity_style(self):
        self.appearance.set_style(self.line_style)
        self.error_notice.setVisible(self.line_style.show_errors)
        self.error_style.ecolor = self.line_style.color
        color = to_hex(self.line_style.color)
        check = resource_path("app/resources/control_icons/check.svg").as_posix()
        selector = 'QGroupBox[simulation="true"]'
        self.setStyleSheet(f"""
            {selector} {{ border: 1px solid {color}; margin-top: 0; padding-top: 0; }}
            {selector}::indicator {{ width: 0; height: 0; border: none; }}
            {selector}::title {{ padding: 0; margin: 0; height: 0; background: transparent; }}
            QCheckBox#simulationHeading {{ border: none; background: transparent; padding: 6px; font-weight: bold; }}
            QCheckBox#simulationHeading::indicator {{ width: 14px; height: 14px; border: 1px solid {color}; border-radius: 3px; }}
            QCheckBox#simulationHeading::indicator:unchecked {{ background: transparent; image: none; }}
            QCheckBox#simulationHeading::indicator:checked {{ background: {color}; image: url("{check}"); }}
        """)
        self.line_1.set_color(color)
        self.line_2.set_color(color)
        self.appearance_separator.set_color(color)
        self.line_config_btn.setStyleSheet(self._get_style_sheet(color))

    def set_appearance_component(self, field, on):
        setattr(self.line_style, field, on)
        self.apply_identity_style()
        self.style_changed.emit()
        self.state_changed.emit()

    def randomize_color(self):
        self.line_style.color = f"#{randrange(0x1000000):06x}"
        self.apply_identity_style()
        self.style_changed.emit()
        self.state_changed.emit()

    def open_line_style_selector(self):
        dialog = LineStyleSelector(
            self.line_style, self.error_style, self,
            uncertainty_available=None if any(par.mode_gauss for par in self.parameters) else False,
        )
        result = dialog.exec()
        dialog.deleteLater()
        if result:
            self.line_style     = dialog.ls
            self.error_style    = dialog.es
            self.apply_identity_style()
            self.style_changed.emit()
            self.state_changed.emit()

    def open_dlg_mode_gauss(self):
        dlg = GaussianDialog(self)
        par = next(p for p in self.parameters if p.mode_gauss)
        dlg.mean_spin.setValue(par.mean if par.mean is not None else par.init_val)
        dlg.sigma_spin.setValue(par.sigma if par.sigma is not None else 1.0)
        dlg.num_spin.setValue(par.num if par.num is not None else self._gaussian_sample_count)
        result = dlg.exec()
        dlg.deleteLater()
        if result:
            vals = dlg.get_values()
 
            for p in self.parameters:
                if p.mode_gauss:
                    try: 
                        # --- Mean
                        p.mean  = vals["mean"]
                        wdg_mean = self.findChild(QLineEdit, f"mean_{p.name}")
                        wdg_mean.setText(str(vals["mean"]))

                        # --- Sigma
                        p.sigma = vals["sigma"]
                        wdg_sigma = self.findChild(QLineEdit, f"sigma_{p.name}")
                        wdg_sigma.setText(str(vals["sigma"]))

                        # --- Num
                        p.num   = int(vals["num"])
                        wdg_num = self.findChild(QLineEdit, f"num_{p.name}")
                        wdg_num.setText(str(vals["num"]))
                    except Exception as e :
                        show_error_popup(f"An Error Has occured: {e}")

    def toggle_mode(self,val):
        btn = self.sender()
        btn.setText("Gauss" if val else "Steps")
        mode_widget_name = btn.property("mode_widget_name")
        dlg_btn = self.findChild(QToolButton, mode_widget_name)
        dlg_btn.setVisible(val)
        self._flag_mode = val
        self._sync_line_edits()
        
################################################################################################################################
#                                                   Spline Related                                                             #
################################################################################################################################
    
    # --- Create Spline Drop-Box
    def add_spline_dropbox(self):

        # --- Separator line
        self.line_2 = StylableLine(color=self.line_style.color)   
        self.layout_main.addRow(self.line_2)    

        # --- Row 
        row = QHBoxLayout()
        row.setSpacing(6)

        item_label = QLabel("Spline:")
        row.addWidget(item_label)

        dropbox = QComboBox()
        dropbox.addItems(self.spline.spline_map.keys())
        dropbox.setCurrentText(self.spline.name)
        dropbox.currentTextChanged.connect(self._change_spline_choice)
        row.addWidget(dropbox,1)

        item_label = QLabel("Points:")
        row.addWidget(item_label)

        self.edit_num_spline_pts = QLineEdit()
        validator = QIntValidator(*SimulationConfig.POINTS_RANGE, self.edit_num_spline_pts)
        self.edit_num_spline_pts.setValidator(validator)
        self.edit_num_spline_pts.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.edit_num_spline_pts.setText(str(self.spline.num_pts))
        self.edit_num_spline_pts.editingFinished.connect(self._change_num_spline_pts)
        row.addWidget(self.edit_num_spline_pts,1)

        # --- Add the row to the layout
        self.layout_main.addRow(row)

    def _change_spline_choice(self,spline_name):
        self.spline.name = spline_name

    def _change_num_spline_pts(self):
        if self.edit_num_spline_pts.hasAcceptableInput():
            self.spline.num_pts = int(self.edit_num_spline_pts.text())
  
    # --- Get Style Sheet for LineConfig btn
    def _get_style_sheet(self, color: str) -> str:
        obj = f"LineConfigBtn_{self.widget_name}"
        return f"""
            #{obj} {{
                background-color: {color};
                padding: 0px;
                min-height: 28px;
            }}"""
