import numpy as np
from matplotlib.lines import segment_hits

from typing import Iterable
from dataclasses import replace
from contextlib import contextmanager

from PyQt6.QtCore import QObject, pyqtSignal

from app.models.plot import CurveLimitError, ModelLine
from app.config.models.model_figure import FigureConfig
from app.models.line_segments import LineSegments
from app.utils.utils_figure.manager_states import ManagerStates
from app.utils.utils_figure.manager_figure import ManagerFigure
from app.models.plot import ModelLineBundle


class ManagerLines(QObject):
    """
    Manages ModelLine / ModelLineBundle objects for one figure.

    Stored state:
      - _bundles    : bundle_id     -> ModelLineBundle
      - _lines      : line_id       -> ModelLine
      - _state      : ManagerStates -> highlight and selected states
    """

    # ------------------------------ Bundle signals
    bundle_added            = pyqtSignal(str)
    bundle_removed          = pyqtSignal(str)
    bundle_changed          = pyqtSignal(str)

    # ------------------------------ Line signals
    line_added              = pyqtSignal(str)
    line_removed            = pyqtSignal(str)
    line_changed            = pyqtSignal(str)

    line_selected           = pyqtSignal(str)
    line_deselected         = pyqtSignal(str)
    selection_changed       = pyqtSignal()

    line_highlight_changed  = pyqtSignal(bool, str)

    # ------------------------------ View signal
    redraw_requested = pyqtSignal()


    def __init__(self, manager_figure: ManagerFigure, parent=None):
        super().__init__(parent)

        # --- Registers
        self._bundles   : dict[str, ModelLineBundle]    = {}
        self._lines     : dict[str, ModelLine]          = {}

        self._state = ManagerStates()
        self._figure = manager_figure
        self._original_points: ModelLine | None = None
        self._batch_depth = 0
        self._autoscale_pending = False
        self._redraw_pending = False
        

    # =========================================================
    # Bundle / line registration # ✔️ Working 
    # =========================================================
    def check_capacity(self, additional_count):
        available = max(0, FigureConfig.CURVE_LIMIT - len(self._lines))
        if additional_count > available:
            raise CurveLimitError(f"Requested {additional_count:,} additional curves, but only {available:,} "
                                  f"fit in this figure (limit: {FigureConfig.CURVE_LIMIT:,}). "
                                  "Delete existing curves before adding more.")

    def add_line_bundle(self, bundle: ModelLineBundle, *, restoring=False):
        identifiers = [line.id_line for line in bundle.model_lines]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("Duplicate line identifiers in bundle.")
        if any(line_id in self._lines and self._lines[line_id].id_bundle != bundle.id_bundle
               for line_id in identifiers):
            raise ValueError("Line identifiers must be unique across bundles.")
        previous = self._bundles.get(bundle.id_bundle)
        if not restoring:
            self.check_capacity(len(bundle.model_lines) - (len(previous.model_lines) if previous else 0))
        retained = set(identifiers) & {line.id_line for line in previous.model_lines} if previous else set()
        removed = []
        selection_changed = False
        if previous is not None:
            for line in previous.model_lines:
                self._figure.remove_model_line(line)
                if line.id_line not in retained:
                    self._lines.pop(line.id_line)
                    selected, hovered = self._state.remove_line(line.id_line)
                    selection_changed |= selected
                    removed.append((line.id_line, selected, hovered))
        self._bundles[bundle.id_bundle] = bundle

        for model_line in bundle.model_lines:
            model_line.id_bundle = bundle.id_bundle
            self._lines[model_line.id_line] = model_line

        self._figure.add_line_bundle(bundle)
        self._update_x_units()
        for line_id in retained:
            self._apply_line_visual_state(line_id)
        if not retained:
            self.autoscale_to_data(emit=False)
        for line_id, selected, hovered in removed:
            if selected:
                self.line_deselected.emit(line_id)
            if hovered:
                self.line_highlight_changed.emit(False, line_id)
            self.line_removed.emit(line_id)
        if previous is not None:
            self.bundle_removed.emit(bundle.id_bundle)

        for model_line in bundle.model_lines:
            if model_line.id_line not in retained:
                self.line_added.emit(model_line.id_line)

        self.bundle_added.emit(bundle.id_bundle)
        for line_id in retained:
            self.line_changed.emit(line_id)
        if selection_changed:
            self.selection_changed.emit()
        self._request_redraw()

    # =========================================================
    # Getters # ✔️ Working 
    # =========================================================
    def get_line_bundle(self, bundle_id: str) -> ModelLineBundle | None:
        return self._bundles.get(bundle_id)

    def get_model_line(self, line_id: str) -> ModelLine | None:
        return self._lines.get(line_id)
    

    def get_bundle_from_line(self, line_id: str) -> ModelLineBundle | None:
        model_line = self._lines.get(line_id)
        if model_line is None:
            return None
        return self._bundles.get(model_line.id_bundle)

    def get_all_bundles(self) -> list[ModelLineBundle]:
        return list(self._bundles.values())
    
    def get_all_bundle_ids(self) -> list[str]:
        return list(self._bundles.keys())
    
    def get_all_lines(self) -> list[ModelLine]:
        return list(self._lines.values())

    def iter_lines(self, *, include_original=False) -> Iterable[ModelLine]:
        yield from self._lines.values()
        if include_original and self._original_points is not None:
            yield self._original_points
    
    def get_all_line_ids(self) -> list[str]:
        return list(self._lines.keys())

    # =========================================================
    # Remove # ✔️ Working 
    # =========================================================
    def remove_line_bundle(self, bundle_id: str):
        bundle = self._bundles.pop(bundle_id, None)
        if bundle is None:
            return

        removed_any_selection = False

        for model_line in bundle.model_lines:
            self._lines.pop(model_line.id_line, None)

        for model_line in bundle.model_lines:
            line_id = model_line.id_line
            was_selected, was_hovered = self._state.remove_line(line_id)

            if was_selected:
                self.line_deselected.emit(line_id)
                removed_any_selection = True

            if was_hovered:
                self.line_highlight_changed.emit(False, line_id)

            self._figure.apply_line_visual_state(model_line, self._state)
            self._figure.remove_model_line(model_line)
            self.line_removed.emit(line_id)

        if removed_any_selection:
            self.selection_changed.emit()

        self.autoscale_to_data(emit=False)
        self.bundle_removed.emit(bundle_id)
        self._request_redraw()

    def remove_model_line(self, line_id: str):
        model_line = self._lines.pop(line_id, None)
        if model_line is None:
            return

        bundle_removed = False
        bundle_id = model_line.id_bundle

        bundle = self._bundles.get(bundle_id)
        if bundle is not None:
            bundle.remove_model_line(line_id)

            if bundle.is_empty:   # if last line was removed
                self._bundles.pop(bundle_id, None)
                bundle_removed = True

        was_selected, was_hovered = self._state.remove_line(line_id)

        if was_selected:
            self.line_deselected.emit(line_id)
            self.selection_changed.emit()

        if was_hovered:
            self.line_highlight_changed.emit(False, line_id)

        self._figure.apply_line_visual_state(model_line, self._state)
        self._figure.remove_model_line(model_line)
        self.line_removed.emit(line_id)

        if bundle_removed:
            self.bundle_removed.emit(bundle_id)
        elif bundle is not None:
            self.bundle_changed.emit(bundle_id)

        self.autoscale_to_data(emit=False)
        self._request_redraw()

    # =========================================================
    # Visibility TODO TO Implement 
    # =========================================================
    def show_model_line(self, line_id: str):
        model_line = self._lines.get(line_id)
        if model_line is None:
            return

        self._figure.set_model_line_visible(model_line, True)
        self._apply_line_visual_state(line_id)
        self.autoscale_to_data(emit=False)
        self.line_changed.emit(line_id)
        self._request_redraw()

    def update_model_line(self, line_id, x, y, parameters=None, *, uncertainty=None, x_unit=None):
        model = self._lines[line_id]
        model.segments = None
        model.uncertainty = uncertainty
        model.line.set_data(x, y)
        if parameters is not None:
            model.parameters = parameters
        if x_unit is not None:
            model.x_unit = x_unit
            self._update_x_units()
        self._apply_line_visual_state(line_id)
        self.line_changed.emit(line_id)
        self._request_redraw()

    def hide_model_line(self, line_id: str):
        model_line = self._lines.get(line_id)
        if model_line is None:
            return

        self._figure.set_model_line_visible(model_line, False)
        self.autoscale_to_data(emit=False)
        self.line_changed.emit(line_id)
        self._request_redraw()

    def edit_line_segment(self, line_id, operation, xmin, xmax):
        model = self._lines[line_id]
        segments = model.segments or LineSegments(model.line.get_xydata())
        if not segments.edit(operation, xmin, xmax):
            return False
        model.segments = segments
        self._refresh_segments(model)
        return True

    def undo_line_segment(self, line_id):
        model = self._lines[line_id]
        if model.segments is not None:
            model.segments.undo()
            self._refresh_segments(model)

    def restore_line_segments(self, line_id):
        model = self._lines[line_id]
        if model.segments is not None:
            model.segments.history.clear()
            self._refresh_segments(model)

    def _refresh_segments(self, model):
        if self.get_hovered_line_id() == model.id_line:
            self.set_hovered_line(None)
        model.line.set_data(*model.segments.points().T)
        if not model.segments.history:
            model.segments = None
        self._apply_line_visual_state(model.id_line)
        self.line_changed.emit(model.id_line)
        self._request_redraw()

    def show_line_bundle(self, bundle_id: str):
        bundle = self._bundles.get(bundle_id)
        if bundle is None:
            return

        self._figure.set_line_bundle_visible(bundle, True)
        for model in bundle.model_lines:
            self._apply_line_visual_state(model.id_line)
        self.autoscale_to_data(emit=False)

        for model_line in bundle.model_lines:
            self.line_changed.emit(model_line.id_line)

        self.bundle_changed.emit(bundle_id)
        self._request_redraw()

    def hide_line_bundle(self, bundle_id: str):
        bundle = self._bundles.get(bundle_id)
        if bundle is None:
            return

        self._figure.set_line_bundle_visible(bundle, False)
        self.autoscale_to_data(emit=False)

        for model_line in bundle.model_lines:
            self.line_changed.emit(model_line.id_line)

        self.bundle_changed.emit(bundle_id)
        self._request_redraw()

    def set_bundle_style(self, bundle_id, line_style, error_style):
        bundle = self.get_line_bundle(bundle_id)
        if bundle is None:
            return
        with self.batch_updates():
            self.set_lines_style([line.id_line for line in bundle.model_lines], line_style, error_style)
            self.bundle_changed.emit(bundle_id)
            self._request_redraw()

    def set_lines_style(self, line_ids, line_style, error_style):
        with self.batch_updates():
            for line_id in line_ids:
                model = self._lines[line_id]
                model.linestyle = replace(line_style)
                model.errorstyle = replace(error_style)
                self._apply_line_visual_state(line_id)
                self.line_changed.emit(line_id)
            self._request_redraw()

    def set_simulation_style(self, simulation):
        with self.batch_updates():
            for bundle in self.get_all_bundles():
                if bundle.tag == simulation.tag and bundle.model == simulation.widget_name:
                    self.set_bundle_style(bundle.id_bundle, simulation.line_style, simulation.error_style)

    def set_line_component(self, line_ids, field, on):
        with self.batch_updates():
            for line_id in line_ids:
                model = self._lines[line_id]
                setattr(model.linestyle, field, on)
                self._apply_line_visual_state(line_id)
                self.line_changed.emit(line_id)
            self._request_redraw()

    def iter_visible_lines(self) -> Iterable[ModelLine]:
        for model_line in self._lines.values():
            if model_line.line.get_visible():
                yield model_line

    def find_line_at(self, event) -> ModelLine | None:
        if event.inaxes is not self._figure.ax:
            return None
        lines = sorted(self.iter_visible_lines(), key=lambda model: model.line.get_zorder())
        for model in reversed(lines):
            if self._contains(model, event):
                return model
        return None

    def _contains(self, model, event):
        line = model.line
        points = line.get_transform().transform_path(line.get_path()).vertices
        radius = line.get_pickradius() * self._figure.fig.dpi / 72
        connected = line.get_linestyle() not in ("None", "", " ", None)
        markers = line.get_marker() not in ("None", "", " ", None)
        if connected and len(segment_hits(event.x, event.y, *points.T, radius)):
            return True
        if markers and np.any(np.sum((points - (event.x, event.y)) ** 2, axis=1) <= radius ** 2):
            return True
        if model.errorbars is not None:
            return any(artist.get_visible() and artist.contains(event)[0]
                       for artist in (*model.errorbars.lines[1], *model.errorbars.lines[2]))
        return False

    def set_original_points(self, points):
        if self._original_points is not None:
            self._original_points.line.remove()
            self._original_points = None
        elif points is None:
            return

        if points is not None:
            line, = self._figure.ax.plot(*points, linestyle="none", marker="o", fillstyle="none",
                                         markersize=4, color="#4386ad", zorder=8)
            self._original_points = ModelLine(line=line)
        self.autoscale_to_data(emit=False)
        self._request_redraw()

    def autoscale_to_data(self, emit: bool = True) -> bool:
        self._update_x_units()
        if self._batch_depth:
            self._autoscale_pending = True
            self._redraw_pending |= emit
            return False
        lines = list(self.iter_visible_lines())
        if self._original_points is not None:
            lines.append(self._original_points)
        changed = self._figure.autoscale_model_lines(lines)
        if changed and emit:
            self._request_redraw()
        return changed

    def _update_x_units(self):
        self._figure.fig.set_x_units(model.x_unit for model in self.iter_lines(include_original=True)
                                    if model.line.get_visible())

    @contextmanager
    def batch_updates(self):
        self._batch_depth += 1
        try:
            yield
        finally:
            self._batch_depth -= 1
            if not self._batch_depth:
                autoscale, redraw = self._autoscale_pending, self._redraw_pending
                self._autoscale_pending = self._redraw_pending = False
                if autoscale:
                    self.autoscale_to_data(emit=False)
                if redraw:
                    self._request_redraw()

    def _request_redraw(self):
        if self._batch_depth:
            self._redraw_pending = True
        else:
            self.redraw_requested.emit()


    # =========================================================
    # Highlight # ✔️ Working 
    # =========================================================
    def set_hovered_line( self, line_id: str | None, *, emit_signals: bool = True ) -> None:
        changed = self._set_hovered( line_id, emit_signal=emit_signals)

        if changed:
            self._request_redraw()

    def get_hovered_line_id(self) -> str | None:
        return self._state.hovered_line_id

    # =========================================================
    # Multi-selection # ✔️ Working 
    # =========================================================
    def select_model_line(self, line_id: str, *, emit_signals: bool = True) -> None:
        changed = self._set_selected(line_id, True, emit_signal=emit_signals)
        if not changed:
            return
        if emit_signals:
            self.selection_changed.emit()

        self._request_redraw()


    def deselect_model_line( self, line_id: str, *, emit_signals: bool = True) -> None:
        changed = self._set_selected( line_id, False, emit_signal=emit_signals)
        if not changed:
            return
        if emit_signals:
            self.selection_changed.emit()
        self._request_redraw()


    def toggle_model_line_selection(self, line_id: str):
        if line_id not in self._lines:
            return

        changed = self._set_selected(line_id, not self._state.is_selected(line_id))
        if changed:
            self.selection_changed.emit()
            self._request_redraw()


    def set_single_selected_line(self, line_id: str | None):
        self.set_selected_lines({line_id} if line_id is not None else set())

    def set_selected_lines(self, line_ids: Iterable[str]):
        removed, added = self._state.set_selection(set(line_ids).intersection(self._lines))
        if not removed and not added:
            return

        for old_id in removed:
            self.line_deselected.emit(old_id)
            self._apply_line_visual_state(old_id)

        for new_id in added:
            self.line_selected.emit(new_id)
            self._apply_line_visual_state(new_id)

        self.selection_changed.emit()
        self._request_redraw()

    def clear_selected_lines(self):
        self.set_selected_lines(set())

    def is_model_line_selected(self, line_id: str) -> bool:
        return self._state.is_selected(line_id)

    def get_selected_line_ids(self) -> set[str]:
        return self._state.selected_ids()
    
    def get_single_selected_line_id(self) -> str | None:
        ids = self.get_selected_line_ids()
        if len(ids) != 1:
            return None
        return next(iter(ids))

    def get_single_selected_model_line(self) -> ModelLine | None:
        line_id = self.get_single_selected_line_id()
        if line_id is None:
            return None
        return self.get_model_line(line_id)


    # =========================================================
    # Helpers # ✔️ Working 
    # =========================================================
    def _apply_line_visual_state(self, line_id: str):
        model_line = self._lines.get(line_id)
        if model_line is None:
            return

        self._figure.apply_line_visual_state(model_line, self._state)


    def _set_selected( self, line_id: str, on: bool, *, emit_signal: bool = True) -> bool:
        if line_id not in self._lines:
            return False

        changed = self._state.set_selected(line_id, on)
        if not changed:
            return False

        if emit_signal:
            if on:
                self.line_selected.emit(line_id)
            else:
                self.line_deselected.emit(line_id)

        self._apply_line_visual_state(line_id)
        return True


    def _set_hovered(
        self,
        line_id: str | None,
        *,
        emit_signal: bool = True,
    ) -> bool:
        if line_id is not None and line_id not in self._lines:
            line_id = None

        old_id, new_id = self._state.set_hovered(line_id)

        if old_id is None and new_id is None:
            return False

        if old_id is not None:
            self._apply_line_visual_state(old_id)

            if emit_signal:
                self.line_highlight_changed.emit(False, old_id)

        if new_id is not None:
            self._apply_line_visual_state(new_id)

            if emit_signal:
                self.line_highlight_changed.emit(True, new_id)

        return True
