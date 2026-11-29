from dataclasses import asdict, fields

from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtWidgets import QComboBox, QLineEdit, QPushButton

from app.models.plot import ModelLineStyle, ModelErrorBarStyle, ModelSpline
from app.models.simulation import Parameter
from app.simulations.exp.base_experimental_simulation import BaseExperimentalSimulation
from app.simulations.lit.base_literatur_simulation import BaseLiteraturSimulation
from app.projects.curves import serialize_bundles, deserialize_bundles


DATA_FIELDS = {
    BaseExperimentalSimulation: ("success_upload", "id_name", "path", "wave_lengths", "absorbance", "len_wave_lengths"),
    BaseLiteraturSimulation: ("id_name", "energy", "wave_lengths", "len_wave_lengths", "n_real_part", "n_imag_part", "n_element"),
}


class Session:
    def __init__(self, view, experimental, literature, extensions):
        self.view = view
        self.experimental = experimental
        self.literature = literature
        self.extensions = extensions
        self.canvas = view.main_figure
        self.manager = self.canvas.manager_lines
        self.simulations = {sim.widget_name: sim for sim in (*experimental.sims_list, *literature.sims_list)}

    def capture(self):
        simulations = {}
        for name, sim in self.simulations.items():
            for par in sim.parameters:
                for field in (*par.fields_steps, *(par.fields_gauss if par.mode_gauss else [])):
                    sim._commit_line_edit(par, field, sim.findChild(QLineEdit, f"{field}_{par.name}"))
            sim._change_num_spline_pts()
            simulations[name] = {
                "enabled": sim.isChecked(), "gaussian": sim._flag_mode,
                "parameters": [asdict(par) for par in sim.parameters],
                "inputs": {f"{field}_{par.name}": sim.findChild(QLineEdit, f"{field}_{par.name}").text()
                           for par in sim.parameters for field in (*par.fields_steps, *(par.fields_gauss if par.mode_gauss else []))},
                "spline": asdict(sim.spline), "linestyle": asdict(sim.line_style),
                "errorstyle": asdict(sim.error_style), "model_state": sim.capture_state(),
            }
        bundles = serialize_bundles(self.manager.get_all_bundles())
        ax = self.canvas.ax
        return {
            "simulations": simulations,
            "datasets": {cls.tag.value: {name: getattr(cls, name, None) for name in names}
                         for cls, names in DATA_FIELDS.items()},
            "material": self.literature.element_dropbox.currentData(),
            "bundles": bundles, "extensions": self.extensions.capture_state(),
            "view": {"xlim": ax.get_xlim(), "ylim": ax.get_ylim(),
                     "xscale": ax.get_xscale(), "yscale": ax.get_yscale(),
                     "show_original_points": self.experimental.show_original_points.isChecked(),
                     "selected": sorted(self.manager.get_selected_line_ids()),
                     "section": self.view.current_section(),
                     "panel_bundle": self.view.panel_section._selected_bundle,
                     "panel_tab": self.view.panel_section.tabs_bundles.currentIndex(),
                     "sidebar": self.view.collapse_icon.isChecked(),
                     "compact_sidebar": self.view.compact_sidebar_button.isChecked(),
                     "tool": next((name for name in self.canvas.interaction_tools
                                    if self.canvas.manager_tools.is_active(name)), "pan"),
                     "crosshair": self.canvas.manager_tools.is_active("crosshair") or self.canvas.manager_tools.is_suspended("crosshair"),
                     "extrema": self.canvas.manager_tools.is_active("extrema") or self.canvas.manager_tools.is_suspended("extrema")},
        }

    def prepare(self, state):
        if self.literature.element_dropbox.findData(state["material"]) < 0:
            raise ValueError(f"Material {state['material']} is unavailable in this release; its optical data requires verification.")
        if set(state["simulations"]) - set(self.simulations):
            raise ValueError("This project requires a different set of simulation models.")
        bundles, lines = deserialize_bundles(state["bundles"])
        extensions = self.extensions.prepare_state(state["extensions"], lines)
        return state, bundles, extensions

    def restore(self, prepared):
        state, bundles, extensions = prepared
        self.extensions.clear_session()
        with self.manager.batch_updates():
            for bundle_id in self.manager.get_all_bundle_ids():
                self.manager.remove_line_bundle(bundle_id)
        for cls, names in DATA_FIELDS.items():
            for name in names:
                setattr(cls, name, state["datasets"][cls.tag.value][name])
        self.experimental.refresh_upload(show_points=state["view"].get("show_original_points", False))
        combo = self.literature.element_dropbox
        with QSignalBlocker(combo):
            combo.setCurrentIndex(combo.findData(state["material"]))
        for name, saved in state["simulations"].items():
            sim = self.simulations[name]
            for par, values in zip(sim.parameters, saved["parameters"], strict=True):
                for field in fields(Parameter):
                    setattr(par, field.name, values[field.name])
            for input_name, text in saved["inputs"].items():
                edit = sim.findChild(QLineEdit, input_name)
                with QSignalBlocker(edit):
                    edit.setText(text)
            sim.spline = ModelSpline(**saved["spline"])
            sim.edit_num_spline_pts.setText(str(sim.spline.num_pts))
            sim.findChild(QComboBox).setCurrentText(sim.spline.name)
            sim.line_style = ModelLineStyle(**saved["linestyle"])
            sim.error_style = ModelErrorBarStyle(**saved["errorstyle"])
            sim.apply_identity_style()
            for button in sim.findChildren(QPushButton):
                if button.property("mode_widget_name") is not None:
                    button.setChecked(saved["gaussian"])
            sim._sync_line_edits()
            sim.restore_state(saved.get("model_state", {}))
            sim.setChecked(saved["enabled"])
        with self.manager.batch_updates():
            for bundle in bundles:
                self.canvas.add_line_bundle(bundle, restoring=True)
        view = state["view"]
        self.manager.set_selected_lines(view["selected"])
        self.extensions.restore_state(extensions)
        self.view.show_section(view["section"])
        if view["panel_bundle"] is not None:
            self.view.panel_section.open_bundle(view["panel_bundle"])
        self.view.panel_section.tabs_bundles.setCurrentIndex(view["panel_tab"])
        self.view.collapse_icon.setChecked(view["sidebar"])
        self.view.set_sidebar_compact(view.get("compact_sidebar", False))
        tool = view["tool"]
        if isinstance(tool, int):
            tool = ("pan", "zoom", "spanselector", "pan", "measure")[tool]
        if self.canvas.manager_tools.get_tool(tool) is None:
            tool = "pan"
        self.canvas.set_interaction_tool(tool)
        for name in ("crosshair", "extrema"):
            operation = self.canvas.manager_tools.activate if view[name] else self.canvas.manager_tools.deactivate
            operation(name)
        self.canvas.ax.set_xscale(view["xscale"])
        self.canvas.ax.set_yscale(view["yscale"])
        self.canvas.fig.fig_style.x_scale = view["xscale"]
        self.canvas.fig.fig_style.y_scale = view["yscale"]
        self.canvas.ax.set_xlim(view["xlim"])
        self.canvas.ax.set_ylim(view["ylim"])
        self.canvas.draw_idle()
