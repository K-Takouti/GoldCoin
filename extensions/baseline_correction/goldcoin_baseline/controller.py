from copy import deepcopy
from math import isfinite
from uuid import uuid4

from matplotlib.lines import Line2D
from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import QListWidgetItem

from app.extensions.api import ExtensionController
from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle
from .numerics import fit_baseline
from .tool import BaselineRegionTool


class BaselineController(ExtensionController):
    def __init__(self, context, panel):
        super().__init__(panel)
        self.context = context
        self.ui = panel
        self.records = {}
        self.number = 0
        self.tool = BaselineRegionTool(context.canvas)
        context.register_tool(self.tool, {"highlight", "pickline", "crosshair", "extrema", "scrollzoom"})
        context.register_action("correct", "Baseline correction…", self.open_lines)
        context.connect(panel.use_selection.clicked, lambda checked: self.open_lines(context.lines.get_selected_line_ids()))
        context.connect(panel.choose_region.clicked, self.tool.trigger)
        context.connect(self.tool.region_selected, self.add_region)
        context.connect(context.tools.active_changed, self.tool_changed)
        context.connect(panel.add_region.clicked, self.add_typed_region)
        context.connect(panel.remove_region.clicked, self.remove_region)
        context.connect(panel.clear_regions.clicked, self.clear_regions)
        context.connect(panel.regions.currentRowChanged, self.update_region_controls)
        context.connect(panel.source.currentIndexChanged, self.source_changed)
        context.connect(panel.history.currentIndexChanged, self.select_record)
        context.connect(panel.create.clicked, lambda checked: self.save_correction(False))
        context.connect(panel.update.clicked, lambda checked: self.save_correction(True))
        context.connect(panel.delete.clicked, self.delete_record)
        context.connect(panel.appearance_changed, self.preview)
        context.connect(panel.tabs.currentChanged, lambda index: self.state_changed.emit())
        context.connect(context.lines.bundle_added, self.refresh_sources)
        context.connect(context.lines.bundle_changed, self.refresh_sources)
        context.connect(context.lines.bundle_removed, self.refresh_sources)
        context.connect(context.lines.line_removed, self.line_removed)
        context.connect(context.lines.line_changed, self.line_changed)
        self.refresh_history()
        self.refresh_sources()

    def tool_changed(self, name, active):
        if name == self.tool.name_tool:
            self.ui.choose_region.setChecked(active)

    def source(self):
        return self.context.lines.get_model_line(self.ui.source.currentData())

    def regions(self):
        return [self.ui.regions.item(row).data(Qt.ItemDataRole.UserRole)
                for row in range(self.ui.regions.count())]

    def set_regions(self, regions):
        self.ui.regions.clear()
        for lower, upper in regions:
            item = QListWidgetItem(f"{lower:.8g} → {upper:.8g}")
            item.setData(Qt.ItemDataRole.UserRole, (lower, upper))
            self.ui.regions.addItem(item)

    def add_typed_region(self, *_):
        try:
            lower, upper = float(self.ui.lower.text()), float(self.ui.upper.text())
        except ValueError:
            self.ui.status.setText("Enter numeric range limits.")
            return
        self.add_region(lower, upper)

    def add_region(self, lower, upper):
        if not isfinite(lower) or not isfinite(upper) or lower >= upper:
            self.ui.status.setText("Range start must be finite and less than range end.")
            return
        self.ui.lower.setText(f"{lower:.12g}")
        self.ui.upper.setText(f"{upper:.12g}")
        self.set_regions([*self.regions(), (lower, upper)])
        self.preview()
        self.state_changed.emit()

    def update_region_controls(self, *_):
        self.ui.remove_region.setEnabled(self.ui.regions.currentRow() >= 0)
        self.ui.clear_regions.setEnabled(self.ui.regions.count() > 0)

    def remove_region(self, *_):
        self.ui.regions.takeItem(self.ui.regions.currentRow())
        self.preview()
        self.state_changed.emit()

    def clear_regions(self, *_):
        self.set_regions([])
        self.preview()
        self.state_changed.emit()

    def refresh_sources(self, *_):
        selected = self.ui.source.currentData()
        with QSignalBlocker(self.ui.source):
            self.ui.source.clear()
            self.ui.source.addItem("Select a curve", None)
            for model in self.context.lines.iter_lines():
                if model.extension_key == self.context.key:
                    continue
                bundle = self.context.lines.get_bundle_from_line(model.id_line)
                self.ui.source.addItem(f"{bundle.model} · {model.id_line[:8]}", model.id_line)
            self.ui.source.setCurrentIndex(max(0, self.ui.source.findData(selected)))
        self.preview()

    def source_changed(self, *_):
        with QSignalBlocker(self.ui.history):
            self.ui.history.setCurrentIndex(0)
        self.context.lines.set_single_selected_line(self.ui.source.currentData())
        self.preview()
        self.state_changed.emit()

    def open_lines(self, ids):
        self.context.open_panel()
        ids = tuple(ids)
        if len(ids) != 1:
            self.ui.status.setText("Select one source curve or saved correction.")
            return
        line_id = ids[0]
        if line_id in self.records:
            with QSignalBlocker(self.ui.history):
                self.ui.history.setCurrentIndex(self.ui.history.findData(line_id))
            self.select_record()
        else:
            self.ui.source.setCurrentIndex(self.ui.source.findData(line_id))

    def activate_line(self, line_id):
        if line_id in self.records and self.context.lines.is_model_line_selected(line_id):
            self.open_lines([line_id])

    def refresh_history(self, selected=None):
        with QSignalBlocker(self.ui.history):
            self.ui.history.clear()
            self.ui.history.addItem("New correction", None)
            for line_id, record in self.records.items():
                self.ui.history.addItem(record["name"], line_id)
            self.ui.history.setCurrentIndex(max(0, self.ui.history.findData(selected)))

    def select_record(self, *_):
        record = self.records.get(self.ui.history.currentData())
        if record is not None:
            with QSignalBlocker(self.ui.source):
                self.ui.source.setCurrentIndex(max(0, self.ui.source.findData(record["source_id"])))
            self.set_regions(record["regions"])
            self.context.lines.set_single_selected_line(record["line_id"])
        self.preview()
        self.state_changed.emit()

    def preview(self):
        source = self.source()
        record = self.records.get(self.ui.history.currentData())
        self.ui.delete.setEnabled(record is not None)
        self.ui.create.setEnabled(False)
        self.ui.update.setEnabled(False)
        self.ui.choose_region.setEnabled(source is not None)
        self.ui.add_region.setEnabled(source is not None)
        self.ui.lower.setEnabled(source is not None)
        self.ui.upper.setEnabled(source is not None)
        self.update_region_controls()
        if source is None:
            self.tool.disable()
            self.ui.draw_preview(None, [])
            self.ui.status.setText("Source removed; the saved correction is retained." if record else "Select a source curve to begin.")
            return
        points = source.line.get_xydata()
        try:
            baseline, corrected, parameters = fit_baseline(points, self.regions())
        except ValueError as error:
            self.ui.draw_preview(points, self.regions(), x_unit=source.x_unit)
            self.ui.status.setText(str(error))
            return
        self.ui.draw_preview(points, self.regions(), baseline, corrected, x_unit=source.x_unit)
        self.ui.status.setText(
            f"Baseline = {parameters['Offset']:.6g} + {parameters['Slope']:.6g} × (x − {parameters['Reference x']:.6g})")
        self.ui.create.setEnabled(True)
        self.ui.update.setEnabled(record is not None and record["source_id"] == source.id_line)

    def save_correction(self, update):
        source = self.source()
        if source is None:
            return
        if not update:
            self.context.lines.check_capacity(1)
        points = source.line.get_xydata()
        try:
            _, corrected, parameters = fit_baseline(points, self.regions())
        except ValueError as error:
            self.ui.status.setText(str(error))
            return
        self.tool.disable()
        line_id = self.ui.history.currentData() if update else str(uuid4())
        if update:
            record = self.records[line_id]
        else:
            self.number += 1
            record = {"line_id": line_id, "source_id": source.id_line, "name": f"Baseline corrected {self.number}"}
        record["regions"] = self.regions()
        parameters = {"Source": source.id_line, "Baseline regions": str(record["regions"]), **parameters}
        if update:
            self.context.lines.update_model_line(line_id, points[:, 0].copy(), corrected, parameters,
                                                 x_unit=source.x_unit)
        else:
            style = ModelLineStyle(color="tab:green", linewidth=2)
            model = ModelLine(id_line=line_id, parameters=parameters, x_unit=source.x_unit,
                              linestyle=style, line=Line2D(points[:, 0].copy(), corrected,
                                                          label=record["name"], **style.mpl_line_style()))
            source_bundle = self.context.lines.get_bundle_from_line(source.id_line)
            bundle = ModelLineBundle(id_bundle=str(uuid4()), tag=source_bundle.tag, model=record["name"])
            bundle.add_model_line(model)
            limits = self.context.canvas.ax.get_xlim(), self.context.canvas.ax.get_ylim()
            self.context.add_bundle(bundle)
            self.context.canvas.ax.set_xlim(limits[0])
            self.context.canvas.ax.set_ylim(limits[1])
        self.records[line_id] = record
        self.refresh_history(line_id)
        self.context.lines.set_single_selected_line(line_id)
        self.preview()
        self.ui.tabs.setCurrentIndex(1)
        self.state_changed.emit()

    def delete_record(self, *_):
        line_id = self.ui.history.currentData()
        if line_id is not None:
            self.context.actions.execute("delete", [line_id])

    def line_removed(self, line_id):
        if line_id in self.records:
            selected = self.ui.history.currentData()
            del self.records[line_id]
            self.refresh_history(selected)
            self.state_changed.emit()
        self.refresh_sources()

    def line_changed(self, line_id):
        if self.ui.source.currentData() == line_id:
            self.preview()

    def capture_state(self):
        return {"version": 1, "records": deepcopy(list(self.records.values())), "number": self.number,
                "source": self.ui.source.currentData(), "regions": self.regions(),
                "current": self.ui.history.currentData(), "tab": self.ui.tabs.currentIndex()}

    def prepare_state(self, state, lines):
        if state["version"] != 1:
            raise ValueError("Unsupported baseline correction state version.")
        records = state["records"]
        record_ids = {record["line_id"] for record in records}
        curve_ids = {line.id_line for line in lines.values() if line.extension_key == self.context.key}
        if len(record_ids) != len(records) or record_ids != curve_ids:
            raise ValueError("Baseline correction records do not match their saved curves.")
        return state

    def restore_state(self, state):
        self.records = {record["line_id"]: record for record in state["records"]}
        self.number = state["number"]
        self.refresh_sources()
        self.refresh_history(state["current"])
        with QSignalBlocker(self.ui.source):
            self.ui.source.setCurrentIndex(max(0, self.ui.source.findData(state["source"])))
        self.set_regions(state["regions"])
        self.preview()
        self.ui.tabs.setCurrentIndex(state.get("tab", 0))

    def clear_session(self):
        self.tool.disable()
        self.records.clear()
        self.number = 0
        self.refresh_history()
        self.set_regions([])
        self.ui.lower.clear()
        self.ui.upper.clear()
        self.ui.tabs.setCurrentIndex(0)
        with QSignalBlocker(self.ui.source):
            self.ui.source.setCurrentIndex(0)
        self.preview()

    def shutdown(self):
        self.tool.disable()
