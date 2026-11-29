from dataclasses import asdict
from uuid import uuid4

import numpy as np
from PyQt6.QtCore import QSignalBlocker, QThreadPool, Qt
from PyQt6.QtWidgets import QListWidgetItem, QTableWidgetItem

from goldcoin_gaussian.numerics import PARAMETERS
from goldcoin_gaussian.models import FitRecord
from goldcoin_gaussian.worker import GaussianWorker
from app.extensions.api import ExtensionController
from app.models.plot import CurveLimitError
from app.utils.main_utils import show_error_popup
from goldcoin_gaussian.renderer import GaussianRenderer
from goldcoin_gaussian.tool import GaussianFitTool


class ControllerAnalysis(ExtensionController):

    def __init__(self, context, panel):
        super().__init__(panel)
        self.context = context
        self.ui = panel
        self.canvas = context.canvas
        self.manager = context.lines
        self.renderer = GaussianRenderer(self.canvas, self.ui.residual_canvas, self.ui.residual_axes,
                                         add_bundle=context.add_bundle)
        self.records: dict[str, FitRecord] = {}
        self.worker = None
        self.update_id = None
        self._number = 0
        self._syncing = False
        self.tool = GaussianFitTool(self.canvas)
        self.context.register_tool(self.tool,
            {"pan", "highlight", "pickline", "crosshair", "extrema", "scrollzoom"})
        self.context.connect(self.ui.gaussian_button.clicked, self.tool.trigger)
        self.context.connect(self.tool.active_changed, self.ui.gaussian_button.setChecked)
        self.context.connect(self.ui.appearance_changed, self.render_residuals)
        self.context.connect(self.tool.region_selected, self.set_region)
        self.context.connect(self.ui.fit_button.clicked, lambda checked: self.start_fit())
        self.context.connect(self.ui.update_button.clicked, lambda checked: self.start_fit(update=True))
        self.context.connect(self.ui.cancel_button.clicked, lambda checked: self.cancel())
        self.context.connect(self.ui.use_selection.clicked, lambda checked: self.use_selection())
        self.context.connect(self.ui.sources.itemSelectionChanged, self.select_sources)
        self.context.connect(self.ui.history.currentItemChanged, self.select_record)
        self.context.connect(self.ui.edit_button.clicked, lambda checked: self.edit_record())
        self.context.connect(self.ui.remove_button.clicked, lambda checked: self.remove_record())
        self.context.connect(self.ui.show_curve.toggled, self.set_visible)
        self.context.connect(self.manager.bundle_added, self.refresh_sources)
        self.context.connect(self.manager.bundle_changed, self.refresh_sources)
        self.context.connect(self.manager.bundle_removed, self.refresh_sources)
        self.context.connect(self.manager.line_removed, self.line_removed)
        self.context.connect(self.manager.line_changed, self.line_changed)
        self.context.connect(self.manager.selection_changed, self.selection_changed)
        self.context.register_action("analyse", "Gaussian analysis…", self.open_lines)
        self.refresh_sources()
        self.show_record(None)
        self.context.connect(self.ui.state_changed, self.state_changed.emit)

    def capture_state(self):
        current = self.current_record()
        return {
            "fits": [asdict(record) for record in self.records.values()],
            "fit_number": self._number,
            "analysis": dict(self.ui.capture_state(), current=current.id if current else None,
                             sources=self.source_ids()),
        }

    def clear_session(self):
        self.cancel()
        self.tool.disable()
        self.records.clear()
        self._number = 0
        self.show_record(None)
        with QSignalBlocker(self.ui.history):
            self.ui.history.clear()

    def restore_records(self, records, number, current):
        self.records = {record.id: record for record in records}
        self._number = number
        with QSignalBlocker(self.ui.history):
            self.ui.history.clear()
            for record in records:
                item = QListWidgetItem(f"{record.name} · {record.source_label}")
                item.setData(Qt.ItemDataRole.UserRole, record.id)
                self.ui.history.addItem(item)
        if current is not None:
            self.focus_record(current, select=False)
        else:
            self.ui.history.setCurrentRow(-1)
            self.show_record(None)

    @property
    def busy(self):
        return self.worker is not None

    def shutdown(self):
        self.cancel()
        self.tool.disable()

    def prepare_state(self, state, lines):
        records = [FitRecord.from_state(data) for data in state["fits"]]
        if any(r.line_id not in lines or lines[r.line_id].fit_id != r.id
               or lines[r.line_id].extension_key != self.context.key for r in records):
            raise ValueError("A Gaussian result is missing its curve.")
        if {r.id for r in records} != {line.fit_id for line in lines.values()
                                     if line.fit_id is not None and line.extension_key == self.context.key}:
            raise ValueError("A Gaussian curve is missing its result.")
        return state, records

    def restore_state(self, prepared):
        state, records = prepared
        saved = state["analysis"]
        self.restore_records(records, state["fit_number"], saved["current"])
        self.set_sources(saved["sources"])
        self.ui.restore_state(saved)

    def source_label(self, model):
        bundle = self.manager.get_bundle_from_line(model.id_line)
        index = next(i for i, line in enumerate(bundle.model_lines, 1) if line.id_line == model.id_line)
        return f"{bundle.model} · line {index} · {model.id_line[:8]}"

    def refresh_sources(self, *_):
        selected = {item.data(Qt.ItemDataRole.UserRole) for item in self.ui.sources.selectedItems()}
        scroll = self.ui.sources.verticalScrollBar().value()
        with QSignalBlocker(self.ui.sources):
            self.ui.sources.clear()
            for model in self.manager.iter_lines():
                if model.fit_id is not None:
                    continue
                item = QListWidgetItem(self.source_label(model))
                item.setData(Qt.ItemDataRole.UserRole, model.id_line)
                self.ui.sources.addItem(item)
                item.setSelected(model.id_line in selected)
        self.ui.sources.verticalScrollBar().setValue(scroll)
        self.show_record(self.current_record())

    def source_ids(self):
        return [item.data(Qt.ItemDataRole.UserRole) for item in self.ui.sources.selectedItems()]

    def set_sources(self, ids):
        with QSignalBlocker(self.ui.sources):
            for i in range(self.ui.sources.count()):
                item = self.ui.sources.item(i)
                item.setSelected(item.data(Qt.ItemDataRole.UserRole) in ids)

    def use_selection(self):
        ids = self.manager.get_selected_line_ids()
        sources = {self.manager.get_model_line(i).source_line_id or i for i in ids}
        self.set_sources(sources)
        self.select_sources()

    def select_sources(self):
        if self._syncing:
            return
        self._syncing = True
        self.canvas.line_actions.select_many(self.source_ids())
        self._syncing = False
        if self.source_ids() and not self.ui.xmin.text():
            points = self.manager.get_model_line(self.source_ids()[0]).line.get_xydata()
            finite = points[np.isfinite(points).all(axis=1)]
            if finite.size:
                self.set_region(float(finite[:, 0].min()), float(finite[:, 0].max()))

    def selection_changed(self):
        if self._syncing:
            return
        selected = self.manager.get_selected_line_ids()
        fits = [r for r in self.records.values() if r.line_id in selected]
        if len(fits) == 1:
            if self.current_record() is not fits[0]:
                self.focus_record(fits[0].id, select=False)
        else:
            self.set_sources(selected)

    def open_lines(self, ids):
        self.context.open_panel()
        fits = [r for r in self.records.values() if r.line_id in ids]
        if len(ids) == 1 and fits:
            self.focus_record(fits[0].id)
        else:
            self.set_sources({self.manager.get_model_line(i).source_line_id or i for i in ids})
            self.select_sources()
            self.ui.tabs.setCurrentIndex(0)

    def set_region(self, xmin, xmax):
        self.ui.xmin.setText(f"{xmin:.12g}")
        self.ui.xmax.setText(f"{xmax:.12g}")
        self.ui.gaussian_result.setPlainText("Range chosen. Review settings, then create or update a fit.")

    def current_record(self):
        item = self.ui.history.currentItem()
        return self.records.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def activate_line(self, line_id):
        model = self.manager.get_model_line(line_id)
        if model.fit_id in self.records and self.manager.is_model_line_selected(line_id):
            self.open_lines([line_id])

    def start_fit(self, update=False):
        if self.worker is not None:
            return
        record = self.current_record() if update else None
        if update and record is None:
            return
        ids = [record.source_id] if record else self.source_ids()
        try:
            options = self.ui.options()
            if not ids:
                raise ValueError("Select at least one source line.")
            sources = []
            for source_id in ids:
                source = self.manager.get_model_line(source_id)
                if source is None:
                    raise ValueError("The source was removed. Its existing fit remains available, but cannot be refitted.")
                sources.append((source_id, self.source_label(source), source.line.get_xydata().copy()))
        except ValueError as error:
            self.ui.gaussian_result.setPlainText(str(error))
            return
        self.manager.check_capacity(len(sources) if record is None else int(self.manager.get_model_line(record.line_id) is None))
        self.tool.disable()
        self.update_id = record.id if record else None
        self.ui.set_busy(True)
        self.ui.gaussian_result.setPlainText(f"Fitting {len(sources)} source(s)…")
        self.worker = GaussianWorker(sources, options)
        self.worker.signals.finished.connect(self.finish_fit)
        QThreadPool.globalInstance().start(self.worker)

    def cancel(self):
        if self.worker is not None:
            self.worker.cancelled.set()
            self.ui.gaussian_result.setPlainText("Cancelling fit…")

    def finish_fit(self, results, errors, cancelled):
        cancelled = cancelled or (self.worker is not None and self.worker.cancelled.is_set())
        self.worker = None
        self.ui.set_busy(False)
        if cancelled:
            self.ui.gaussian_result.setPlainText("Fit cancelled; existing results are unchanged.")
            self.show_record(self.current_record())
            return
        valid_results = []
        for source_id, label, points, result in results:
            source = self.manager.get_model_line(source_id)
            if source is None or not np.array_equal(source.line.get_xydata(), points, equal_nan=True):
                errors.append(f"{label}: source changed or was removed during fitting; result discarded.")
                continue
            valid_results.append((source, label, points, result))
        record = self.records.get(self.update_id) if self.update_id else None
        if self.update_id and record is None:
            return
        additional = len(valid_results) if record is None else int(bool(valid_results) and self.manager.get_model_line(record.line_id) is None)
        try:
            self.manager.check_capacity(additional)
        except CurveLimitError as error:
            self.ui.gaussian_result.setPlainText(str(error))
            show_error_popup(str(error))
            return
        completed = []
        for source, label, points, result in valid_results:
            source_id = source.id_line
            record = self.records.get(self.update_id) if self.update_id else None
            if record is None:
                self._number += 1
                fit_id = str(uuid4())
                record = FitRecord(fit_id, str(uuid4()), source_id, label, f"Gaussian {self._number}", points, result)
                self.records[fit_id] = record
                item = QListWidgetItem(f"{record.name} · {label}")
                item.setData(Qt.ItemDataRole.UserRole, fit_id)
                self.ui.history.addItem(item)
            else:
                record.result = result
                record.source_points = points
            bundle = self.manager.get_bundle_from_line(source_id)
            self.renderer.draw(record, source, bundle.tag)
            completed.append(record.id)
        if completed:
            self.focus_record(completed[-1])
        self.ui.gaussian_result.setPlainText(f"{len(completed)} fit(s) completed." + ("\n" + "\n".join(errors) if errors else ""))
        self.show_record(self.current_record())

    def focus_record(self, fit_id, select=True):
        with QSignalBlocker(self.ui.history):
            for row in range(self.ui.history.count()):
                if self.ui.history.item(row).data(Qt.ItemDataRole.UserRole) == fit_id:
                    self.ui.history.setCurrentRow(row)
                    break
        record = self.records[fit_id]
        self.ui.load_options(record.result.options)
        self.set_sources({record.source_id})
        self.show_record(record)
        self.ui.tabs.setCurrentIndex(1)
        if select:
            self._syncing = True
            self.manager.set_single_selected_line(record.line_id)
            self._syncing = False

    def select_record(self, current, previous):
        if current is not None:
            self.focus_record(current.data(Qt.ItemDataRole.UserRole))
        else:
            self.show_record(None)

    def edit_record(self):
        record = self.current_record()
        if record is not None:
            self.ui.load_options(record.result.options)
            self.set_sources({record.source_id})
            self.ui.tabs.setCurrentIndex(0)
            self.ui.gaussian_result.setPlainText(f"Editing {record.name}. Update replaces it; Create fit(s) keeps it and adds a new fit.")

    def show_record(self, record):
        available = record is not None
        self.ui.remove_button.setEnabled(available)
        self.ui.edit_button.setEnabled(available and self.worker is None)
        self.ui.update_button.setEnabled(available and self.worker is None
                                         and self.manager.get_model_line(record.source_id) is not None)
        self.ui.update_setup_button.setEnabled(self.ui.update_button.isEnabled())
        self.ui.update_button.setText(f"Update {record.name}" if record else "Update selected fit")
        self.ui.show_curve.setEnabled(available)
        self.ui.result_table.clearContents()
        self.render_residuals()
        if record is None:
            with QSignalBlocker(self.ui.show_curve):
                self.ui.show_curve.setChecked(False)
            self.ui.result_context.setText("Select a fit to inspect its results.")
            self.ui.statistics.clear()
            return
        result = record.result
        source = self.manager.get_model_line(record.source_id)
        status = "Source removed; retained result" if source is None else (
            "Source changed; refit recommended" if not np.array_equal(source.line.get_xydata(), record.source_points, equal_nan=True) else "")
        self.ui.result_context.setText(
            f"{record.name} · {record.source_label}\nRange: {result.options.xmin:.6g} – {result.options.xmax:.6g}\n"
            f"{result.options.polarity.title()} · {result.options.baseline} baseline · x₀ = {result.reference:.6g}\n{status}")
        fixed = set(result.options.fixed)
        if result.options.baseline != "linear":
            fixed.add("slope")
        if result.options.baseline == "none":
            fixed.add("baseline")
        for row, name in enumerate((*PARAMETERS, "fwhm", "area")):
            error = result.errors[name]
            text = "fixed" if name in fixed else f"{error:.5g}" if error is not None else "unavailable"
            for column, value in enumerate((name.upper() if name == "fwhm" else name.title(), f"{result.values[name]:.7g}", text)):
                self.ui.result_table.setItem(row, column, QTableWidgetItem(value))
        self.ui.statistics.setText(
            f"N = {result.x.size} · dof = {result.dof}\nRMSE = {result.rmse:.6g} · R² = {result.r_squared:.6g}\n"
            "Std. errors: local 1σ estimates from residual variance; assume independent, equal-variance errors. "
            "Area excludes the baseline.\n" + "\n".join(result.warnings))
        model = self.manager.get_model_line(record.line_id)
        with QSignalBlocker(self.ui.show_curve):
            self.ui.show_curve.setChecked(model is not None and model.line.get_visible())

    def render_residuals(self):
        record = self.current_record()
        model = self.manager.get_model_line(record.line_id) if record else None
        self.renderer.draw_residuals(
            record.result if record else None,
            self.ui.palette().base().color().name(), self.ui.palette().text().color().name(),
            source_points=record.source_points if record else None,
            x_unit=model.x_unit if model else None,
        )

    def set_visible(self, visible):
        record = self.current_record()
        if record is not None:
            operation = self.manager.show_model_line if visible else self.manager.hide_model_line
            limits = self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()
            operation(record.line_id)
            self.canvas.ax.set_xlim(limits[0])
            self.canvas.ax.set_ylim(limits[1])

    def remove_record(self):
        record = self.current_record()
        if record is not None:
            self.canvas.line_actions.execute("delete", [record.line_id])

    def line_removed(self, line_id):
        current = self.current_record()
        fit_id = next((r.id for r in self.records.values() if r.line_id == line_id), None)
        if fit_id is not None:
            was_current = self.current_record() is self.records[fit_id]
            del self.records[fit_id]
            with QSignalBlocker(self.ui.history):
                for row in range(self.ui.history.count()):
                    if self.ui.history.item(row).data(Qt.ItemDataRole.UserRole) == fit_id:
                        self.ui.history.takeItem(row)
                        break
                if was_current:
                    self.ui.history.setCurrentRow(-1)
        if current is not None and line_id in (current.line_id, current.source_id):
            self.show_record(self.current_record())

    def line_changed(self, line_id):
        record = self.current_record()
        if record is not None and line_id in (record.line_id, record.source_id):
            self.show_record(record)
