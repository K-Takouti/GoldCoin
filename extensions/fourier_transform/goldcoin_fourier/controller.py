from copy import deepcopy
from uuid import uuid4

from matplotlib.lines import Line2D
from PyQt6.QtCore import QSignalBlocker

from app.extensions.api import ExtensionController
from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle
from .numerics import fourier_transform


class FourierController(ExtensionController):
    picks_source_lines = True

    def __init__(self, context, panel):
        super().__init__(panel)
        self.context = context
        self.ui = panel
        self.records = {}
        self.number = 0
        context.register_action("transform", "Fourier transform…", self.open_lines, single_line=True)
        context.connect(panel.use_selection.clicked, lambda checked: self.open_lines(context.lines.get_selected_line_ids()))
        context.connect(panel.source.currentIndexChanged, self.source_changed)
        context.connect(panel.history.currentIndexChanged, self.select_record)
        context.connect(panel.window.currentIndexChanged, self.options_changed)
        context.connect(panel.remove_mean.toggled, self.options_changed)
        context.connect(panel.appearance_changed, self.preview)
        context.connect(panel.create.clicked, lambda checked: self.save_spectrum(False))
        context.connect(panel.update.clicked, lambda checked: self.save_spectrum(True))
        context.connect(panel.delete.clicked, self.delete_record)
        for signal in (context.lines.bundle_added, context.lines.bundle_changed, context.lines.bundle_removed):
            context.connect(signal, self.refresh_sources)
        context.connect(context.lines.line_removed, self.line_removed)
        context.connect(context.lines.line_changed, self.line_changed)
        self.refresh_history()
        self.refresh_sources()
        self.preview()

    def source(self):
        return self.context.lines.get_model_line(self.ui.source.currentData())

    @staticmethod
    def frequency_unit(source):
        unit = f"({source.x_unit})" if "/" in source.x_unit else source.x_unit
        return f"cycles/{unit}"

    def options(self):
        return {"window": self.ui.window.currentData(), "remove_mean": self.ui.remove_mean.isChecked()}

    def set_options(self, options):
        with QSignalBlocker(self.ui.window), QSignalBlocker(self.ui.remove_mean):
            self.ui.window.setCurrentIndex(self.ui.window.findData(options["window"]))
            self.ui.remove_mean.setChecked(options["remove_mean"])

    def options_changed(self, *_):
        self.preview()
        self.state_changed.emit()

    def refresh_sources(self, *_):
        selected = self.ui.source.currentData()
        with QSignalBlocker(self.ui.source):
            self.ui.source.clear()
            self.ui.source.addItem("Select a curve", None)
            for bundle in self.context.lines.get_all_bundles():
                for index, model in enumerate(bundle.model_lines, 1):
                    if model.extension_key == self.context.key:
                        continue
                    label = model.line.get_label()
                    name = label if label and not label.startswith("_") else f"Line {index}"
                    self.ui.source.addItem(f"{bundle.model} · {name} · {bundle.id_bundle[-8:]}", model.id_line)
            self.ui.source.setCurrentIndex(max(0, self.ui.source.findData(selected)))
        if selected != self.ui.source.currentData():
            self.preview()

    def source_changed(self, *_):
        with QSignalBlocker(self.ui.history):
            self.ui.history.setCurrentIndex(0)
        self.context.lines.set_single_selected_line(self.ui.source.currentData())
        self.options_changed()

    def open_lines(self, ids):
        self.context.open_panel()
        ids = tuple(ids)
        if len(ids) != 1:
            self.refresh_history()
            with QSignalBlocker(self.ui.source):
                self.ui.source.setCurrentIndex(0)
            self.options_changed()
            self.ui.status.setText("Select one source curve or saved spectrum.")
            return
        line_id = ids[0]
        if line_id in self.records:
            with QSignalBlocker(self.ui.history):
                self.ui.history.setCurrentIndex(self.ui.history.findData(line_id))
            self.select_record()
        else:
            with QSignalBlocker(self.ui.source):
                self.ui.source.setCurrentIndex(max(0, self.ui.source.findData(line_id)))
            self.source_changed()

    def activate_line(self, line_id):
        self.open_lines([line_id])

    def refresh_history(self, selected=None):
        with QSignalBlocker(self.ui.history):
            self.ui.history.clear()
            self.ui.history.addItem("New spectrum", None)
            for line_id, record in self.records.items():
                self.ui.history.addItem(record["name"], line_id)
            self.ui.history.setCurrentIndex(max(0, self.ui.history.findData(selected)))

    def select_record(self, *_):
        record = self.records.get(self.ui.history.currentData())
        if record is not None:
            with QSignalBlocker(self.ui.source):
                self.ui.source.setCurrentIndex(max(0, self.ui.source.findData(record["source_id"])))
            self.set_options(record["options"])
            self.context.lines.set_single_selected_line(record["line_id"])
        self.options_changed()

    def preview(self):
        source = self.source()
        record = self.records.get(self.ui.history.currentData())
        self.ui.delete.setEnabled(record is not None)
        self.ui.create.setEnabled(False)
        self.ui.update.setEnabled(False)
        if source is None:
            model = self.context.lines.get_model_line(record["line_id"]) if record else None
            if model is not None:
                self.ui.draw_preview(*model.line.get_data(), x_unit=model.x_unit)
            else:
                self.ui.draw_preview()
            self.ui.status.setText("Source removed; the saved spectrum is retained." if record else "Select a source curve to begin.")
            return
        try:
            frequency, amplitude, parameters = fourier_transform(source.line.get_xydata(), **self.options())
        except ValueError as error:
            self.ui.draw_preview()
            self.ui.status.setText(str(error))
            return
        x_unit = self.frequency_unit(source)
        self.ui.draw_preview(frequency, amplitude, x_unit=x_unit)
        self.ui.status.setText(f"Preview · {parameters['Samples']} samples · frequency step {frequency[1]:.6g} {x_unit}")
        self.ui.create.setEnabled(True)
        self.ui.update.setEnabled(record is not None and record["source_id"] == source.id_line)

    def save_spectrum(self, update):
        source = self.source()
        record = self.records.get(self.ui.history.currentData()) if update else None
        if source is None or (update and (record is None or record["source_id"] != source.id_line)):
            return
        if not update:
            self.context.lines.check_capacity(1)
        try:
            frequency, amplitude, parameters = fourier_transform(source.line.get_xydata(), **self.options())
        except ValueError as error:
            self.ui.status.setText(str(error))
            return
        if not update:
            self.number += 1
            record = {"line_id": str(uuid4()), "source_id": source.id_line,
                      "name": f"Fourier amplitude {self.number}"}
        record["options"] = self.options()
        line_id = record["line_id"]
        x_unit = self.frequency_unit(source)
        parameters = {"Source": source.id_line, **parameters, "Frequency units": x_unit}
        if update:
            self.context.lines.update_model_line(line_id, frequency, amplitude, parameters, x_unit=x_unit)
        else:
            style = ModelLineStyle(color="tab:purple", linewidth=2)
            model = ModelLine(id_line=line_id, parameters=parameters, linestyle=style, x_unit=x_unit,
                              line=Line2D(frequency, amplitude, label=record["name"], **style.mpl_line_style()))
            bundle = ModelLineBundle(id_bundle=str(uuid4()), model=record["name"],
                                     tag=self.context.lines.get_bundle_from_line(source.id_line).tag)
            bundle.add_model_line(model)
            limits = self.context.canvas.ax.get_xlim(), self.context.canvas.ax.get_ylim()
            self.context.add_bundle(bundle)
            self.context.canvas.ax.set_xlim(limits[0])
            self.context.canvas.ax.set_ylim(limits[1])
        self.records[line_id] = record
        self.refresh_history(line_id)
        self.context.lines.set_single_selected_line(line_id)
        self.preview()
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
            if selected == line_id:
                self.preview()
            self.state_changed.emit()

    def line_changed(self, line_id):
        if self.ui.source.currentData() == line_id:
            self.preview()

    def capture_state(self):
        return {"version": 1, "records": deepcopy(list(self.records.values())), "number": self.number,
                "source": self.ui.source.currentData(), "options": self.options(),
                "current": self.ui.history.currentData()}

    def prepare_state(self, state, lines):
        if state["version"] != 1:
            raise ValueError("Unsupported Fourier transform state version.")
        records = state["records"]
        record_ids = {record["line_id"] for record in records}
        curve_ids = {line.id_line for line in lines.values() if line.extension_key == self.context.key}
        if len(record_ids) != len(records) or record_ids != curve_ids:
            raise ValueError("Fourier transform records do not match their saved curves.")
        for options in [state["options"], *(record["options"] for record in records)]:
            if options["window"] not in ("none", "hann") or type(options["remove_mean"]) is not bool:
                raise ValueError("Invalid Fourier transform options.")
        if type(state["number"]) is not int or state["number"] < len(records):
            raise ValueError("Invalid Fourier spectrum counter.")
        if state["current"] is not None and state["current"] not in record_ids:
            raise ValueError("Unknown selected Fourier spectrum.")
        for record in records:
            if not isinstance(record["source_id"], str) or not isinstance(record["name"], str):
                raise ValueError("Invalid Fourier spectrum record.")
        return deepcopy(state)

    def restore_state(self, state):
        self.records = {record["line_id"]: deepcopy(record) for record in state["records"]}
        self.number = state["number"]
        self.refresh_sources()
        self.refresh_history(state["current"])
        with QSignalBlocker(self.ui.source):
            self.ui.source.setCurrentIndex(max(0, self.ui.source.findData(state["source"])))
        self.set_options(state["options"])
        self.preview()

    def clear_session(self):
        self.records.clear()
        self.number = 0
        self.refresh_history()
        self.set_options({"window": "none", "remove_mean": False})
        with QSignalBlocker(self.ui.source):
            self.ui.source.setCurrentIndex(0)
        self.preview()
