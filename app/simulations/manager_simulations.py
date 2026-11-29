from typing import Callable,Dict, List
from dataclasses import asdict
from app.config.defaults import default_config
from app.config.models.model_simulation import SimulationConfig
from app.models.plot import CurveLimitError
from PyQt6.QtCore import QObject, pyqtSignal
from app.simulations.base_simulation import BaseSimulation
from app.simulations.lit.base_literatur_simulation import BaseLiteraturSimulation
from app.simulations.discovery import discover_simulations
from app.simulations.execution import CalculationRunner
from app.simulations.exp.base_experimental_simulation import BaseExperimentalSimulation
from app.utils.utils_const import SimulationTag , get_tags_dict


class ManagerSimulation(QObject):
    calculation_finished = pyqtSignal()
    simulation_added    = pyqtSignal(str, object)      # widget_name, instance
    simulation_removed  = pyqtSignal(str)              # widget_name
    simulation_result   = pyqtSignal(str, object)      # widget_name, ModelBundleLine ? # TODO
    simulation_state    = pyqtSignal(str, str)         # widget_name,  TODO ? 
    simulation_error    = pyqtSignal(str, str)         # widget_name,  TODO ? 

    def __init__(self, parent=None, *, config_provider=default_config, config_changed=None, config_setter=None):
        super().__init__(parent)
        self._config_provider = config_provider
        self._config_changed = config_changed
        self._config_setter = config_setter
        self._runner = None

        # --- Tags 
        self._tags     : Dict[str, str]                                 = get_tags_dict()
        self._registry : Dict[str, Dict[str , type[BaseSimulation]]]    = self._discover_all()

    def _discover_all(self) -> Dict[str, Dict[str, type[BaseSimulation]]]:
        return {
            tag_key: discover_simulations(f"app.simulations.{tag_val}")
            for tag_key, tag_val in self._tags.items()
        }

    def get_simulations(self, tag : SimulationTag) ->  Dict[str, type[BaseSimulation]]:
        return self._registry.get(tag.value)
    

        
    def create_simulations(self, tag: SimulationTag) -> List[BaseSimulation]:
        simulations = [sim(config=self._config_provider()) for sim in self.get_simulations(tag).values()]
        if self._config_changed is not None:
            for sim in simulations:
                self._config_changed.connect(sim.apply_config)
        if self._config_setter is not None:
            for sim in simulations:
                sim.style_changed.connect(lambda sim=sim: self._save_style(sim))
        return simulations

    def _save_style(self, sim):
        config = self._config_provider()
        styles = dict(config.simulation.line_styles)
        styles[sim.widget_name] = {
            "line": asdict(sim.line_style),
            "error": {key: value for key, value in asdict(sim.error_style).items() if value is not None},
        }
        self._config_setter(config.updated(simulation=config.simulation.updated(line_styles=styles)))

    def plot_simulations(self, simulations, canvas):
        if self.busy:
            return
        count = sum(sim.requested_line_count() for sim in simulations)
        limit = min(self._config_provider().simulation.max_parameter_combinations, SimulationConfig.PLOT_CURVE_LIMIT)
        if count > limit:
            raise CurveLimitError(f"Requested {count:,} curves across the selected models, including ensemble means. "
                                  f"The limit is {limit:,} curves per Plot action. Reduce the ranges or sample counts.")
        canvas.manager_lines.check_capacity(count)
        self._runner = CalculationRunner(canvas.window(), count)
        try:
            with self._runner as runner:
                bundles = [sim.get_sim_lines(execute=runner.execute) for sim in simulations]
                if runner.cancelled.is_set():
                    return
        except InterruptedError:
            return
        finally:
            self._runner = None
            self.calculation_finished.emit()
        with canvas.manager_lines.batch_updates():
            for bundle in bundles:
                canvas.add_line_bundle(bundle)

    @property
    def busy(self):
        return self._runner is not None

    def cancel(self):
        if self._runner is not None:
            self._runner.cancel()

    # --------------------------------------------- Gettins Vars 

    def get_upload_func(self, tag : SimulationTag) -> Callable:
        sims = self.get_simulations(tag)
        if sims:
            base = BaseExperimentalSimulation if tag == SimulationTag.EXPERIMENTAL else BaseLiteraturSimulation
            if tag == SimulationTag.EXPERIMENTAL:
                return self._upload_experimental_data
            return base.upload_data

    def _upload_experimental_data(self):
        paths = self._config_provider().paths
        BaseExperimentalSimulation.upload_data(
            directory=paths.import_directory,
            remember_directory=self._remember_import_directory if paths.remember_last_directory and self._config_setter is not None else None,
        )

    def _remember_import_directory(self, directory):
        config = self._config_provider()
        self._config_setter(config.updated(paths=config.paths.updated(import_directory=directory)))

    # --- TODO The following are Experimental specfic TODO See if we can do better  
    def get_success_upload(self, tag : SimulationTag) -> bool:
        sims = self.get_simulations(tag)
        if sims:
            return getattr(next(iter(sims.values())), "success_upload", None)
            
    def get_id_name(self, tag : SimulationTag) -> str:
        sims = self.get_simulations(tag)
        if sims:
            return getattr(next(iter(sims.values())), "id_name", None)
