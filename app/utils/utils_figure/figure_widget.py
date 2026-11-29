from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtGui import QContextMenuEvent
from matplotlib.backend_bases import MouseEvent, MouseButton
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas

# --- TYPING
from app.config.config_enums import ThemeName
from app.models.plot import ModelLineBundle
from app.models.plot import ModelLine
from app.utils.utils_figure.figure_custom import FigureCustom

# --- MANAGERS
from app.utils.utils_figure.manager_lines   import ManagerLines
from app.utils.utils_figure.manager_tools   import ManagerTools
from app.utils.utils_figure.manager_figure  import ManagerFigure
from app.actions import LineActions

# --- TOOLS 
from app.utils.utils_figure.tools_mpl.pick_line  import PickLine
from app.utils.utils_figure.tools_mpl.highlight  import HighlightLine
from app.utils.utils_figure.tools_mpl.pan        import PanTool
from app.utils.utils_figure.tools_mpl.scrollzoom import ScrollZoomTool
from app.utils.utils_figure.tools_mpl.crosshair  import CrossHairTool
from app.utils.utils_figure.tools_mpl.autoscale  import AutoScaleTool
from app.utils.utils_figure.tools_mpl.extrema    import ExtremaTool
from app.utils.utils_figure.tools_mpl.span_selector import SpanSelectorTool
from app.utils.utils_figure.tools_mpl.select_lines import SelectLinesTool
from app.utils.utils_figure.tools_mpl.measure import MeasureTool
from app.utils.utils_figure.tools_mpl.line_editing import LINE_EDITING_TOOLS, LineEditingTool




class AppFigureCanvas(FigureCanvas):

    DISPLAY_DPI = 120

    navigation_tools = ("pan", "zoom", "spanselector")
    interaction_tools = (*navigation_tools, "measure", *LINE_EDITING_TOOLS)
    interaction_tool_changed = pyqtSignal(str)

    # ------------------------------ Tool Signals  
    bundle_added            = pyqtSignal(object)
    bundle_removed          = pyqtSignal(str)

    line_removed            = pyqtSignal(str)
    line_highlight_changed  = pyqtSignal(bool, str)

    # ------------------------------ Line signals
    line_activated          = pyqtSignal(str)
    line_selected           = pyqtSignal(str)
    line_deselected         = pyqtSignal(str)
    selection_changed       = pyqtSignal()
    line_context_requested  = pyqtSignal(object, object)
    line_selection_context_requested = pyqtSignal(object)

    # ------------------------------ Tool Signals  
    crosshair_position_changed = pyqtSignal(float, float)
    crosshair_position_cleared = pyqtSignal() 

    def __init__(self, figure: FigureCustom, parent=None):
        self._render_scale = figure.fig_style.dpi / self.DISPLAY_DPI
        figure.set_dpi(self.DISPLAY_DPI)
        figure._original_dpi = self.DISPLAY_DPI
        super().__init__(figure)

        self.fig = figure
        self.ax = figure.ax
        self._line_background = None
        self._blit_lines = set()
        self._tool_artists = set()
        self._tool_background = None
        self._tool_base_artists = ()
        self._blit_foreground = []
        self._blit_zorder = None
        self._pan_active = False
        self._scroll_active = False
        self._pan_background = None
        self.mpl_connect("draw_event", self._cache_line_background)
        self.mpl_connect("resize_event", self._invalidate_line_background)
        self.setParent(parent)
        self.setMinimumSize(figure.fig_style.minimum_width, figure.fig_style.minimum_height)
  
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMouseTracking(True)


        self.manager_figure     = ManagerFigure(self.fig)
        self.manager_lines      = ManagerLines( manager_figure = self.manager_figure, parent=self )
        self.line_actions = LineActions(self.manager_lines)
        self.manager_tools      = ManagerTools(self) 

        # self.setup_axes()
        self._setup_tools()
        self._connect_managers()


    # ------------------------------------------------------------------ Appearance
    def _set_device_pixel_ratio(self, ratio):
        return super()._set_device_pixel_ratio(ratio * self._render_scale)

    def set_axis_scales(self, **scales):
        changed = False
        for axis, scale in scales.items():
            if getattr(self.ax, f"get_{axis}scale")() != scale:
                if scale == "log":
                    getattr(self.ax, f"set_{axis}lim")(1, 10)
                getattr(self.ax, f"set_{axis}scale")(scale, **({"nonpositive": "mask"} if scale == "log" else {}))
                changed = True
        self.fig.fig_style.x_scale = self.ax.get_xscale()
        self.fig.fig_style.y_scale = self.ax.get_yscale()
        if changed:
            self.autoscale_to_data()
            self.draw_idle()

    def set_render_dpi(self, dpi):
        self.fig.fig_style.dpi = dpi
        self._render_scale = dpi / self.DISPLAY_DPI
        self._update_pixel_ratio()

    def setup_axes(self, theme : ThemeName):
        """ Subclasses can override this function to setup the figure apperance """
        pass
    
    # ------------------------------------------------------------------ HELPERS
    def _setup_tools(self):
        # --- Special Tools
        self.crosshair_tool = CrossHairTool(self)
        self.extrema_tool   = ExtremaTool(self, order=1)

        # --- Register
        self.manager_tools.register(HighlightLine(self), set())
        self.manager_tools.register(PickLine(self), set())
        self.manager_tools.register(PanTool(self), {"highlight", "pickline"})
        self.manager_tools.register(ScrollZoomTool(self), set())
        self.manager_tools.register(AutoScaleTool(self), set())
        self.manager_tools.register(self.crosshair_tool, {"highlight"})
        self.manager_tools.register(self.extrema_tool, set())
        for name, rectangle in (("spanselector", False), ("zoom", True)):
            self.manager_tools.register(
                SpanSelectorTool(self, rectangle=rectangle),
                {"highlight", "pickline", "crosshair", "extrema"}
                | set(self.interaction_tools) - {name},
            )
        self.manager_tools.register(SelectLinesTool(self))
        self.manager_tools.register(
            MeasureTool(self),
            {"highlight", "pickline", "crosshair", "extrema", "scrollzoom", "autoscale"}
            | set(self.interaction_tools) - {"measure"},
        )

        for name, (_, operation) in LINE_EDITING_TOOLS.items():
            self.manager_tools.register(
                LineEditingTool(self, name, operation),
                {"highlight", "pickline", "crosshair", "extrema", "scrollzoom", "autoscale"}
                | set(self.interaction_tools) - {name},
                symmetric=True,
            )

        # --- Activate
        self.manager_tools.activate("highlight")
        self.manager_tools.activate("pickline")
        self.manager_tools.activate("pan")
        self.manager_tools.activate("scrollzoom")
        self.manager_tools.activate("autoscale")
        self.manager_tools.activate("selectlines")

        # --- Connect QtSignals
        self.crosshair_tool.position_changed.connect(self.crosshair_position_changed)
        self.crosshair_tool.position_cleared.connect(self.crosshair_position_cleared)

    def _connect_managers(self):
        ml = self.manager_lines
        ml.bundle_added.connect(lambda bundle_id: self.bundle_added.emit(ml.get_line_bundle(bundle_id)))
        ml.bundle_removed.connect(self.bundle_removed)
        ml.redraw_requested.connect(self.draw_idle)
        ml.line_highlight_changed.connect(self.line_highlight_changed)
        ml.line_selected.connect(self.line_selected)
        ml.line_deselected.connect(self.line_deselected)
        ml.line_removed.connect(self.line_removed)
        ml.selection_changed.connect(self.selection_changed)
 
    
    # ------------------------------------------------------------------ Basics

    def contextMenuEvent(self, event):
        if event.reason() == QContextMenuEvent.Reason.Mouse:
            event.accept()
            return
        ratio = self.device_pixel_ratio
        mouse = MouseEvent("button_press_event", self, event.pos().x() * ratio,
                           self.figure.bbox.height - event.pos().y() * ratio,
                           button=MouseButton.RIGHT)
        if mouse.inaxes is self.ax:
            self.line_context_requested.emit(None, event.globalPos())
            event.accept()
        else:
            event.ignore()

    def _invalidate_line_background(self, event=None):
        self._line_background = None
        self._pan_background = None
        self._tool_background = None

    def _register_tool_artist(self, artist):
        self._tool_artists.add(artist)
        self._invalidate_line_background()

    def _sync_blit_lines(self):
        self._tool_artists.intersection_update(self.ax.get_children())
        lines = {
            line for line in (*self.ax.lines, *self._tool_artists)
            if line in self._blit_lines or not line.get_animated()
        } if self.supports_blit else set()
        for line in self._blit_lines - lines:
            line.set_animated(False)
        for line in lines - self._blit_lines:
            if not line.get_animated():
                line.set_animated(True)
        if lines != self._blit_lines:
            self._invalidate_line_background()
        self._blit_lines = lines
        zorder = min((line.get_zorder() for line in lines), default=None)
        if zorder != self._blit_zorder:
            self._invalidate_line_background()
        self._blit_zorder = zorder

    def _cache_line_background(self, event):
        if event.canvas is not self or event.canvas.is_saving():
            self._invalidate_line_background()
            return
        if (self._pan_active or self._scroll_active) and self.supports_blit:
            self._pan_background = self.copy_from_bbox(self.figure.bbox)
            self._draw_pan_axes()
            return
        if not self.supports_blit or not self._blit_foreground:
            return
        self._line_background = self.copy_from_bbox(self.figure.bbox)
        self._draw_foreground()

    def _draw_foreground(self):
        artists = sorted(self._blit_foreground, key=lambda artist: artist.get_zorder())
        split = next((i for i, artist in enumerate(artists) if artist in self._tool_artists), len(artists))
        base = tuple(artists[:split])
        if (self._tool_background is None or base != self._tool_base_artists
                or any(artist.stale for artist in base)):
            self.restore_region(self._line_background)
            for artist in base:
                self.ax.draw_artist(artist)
                artist.stale = False
            self._tool_background = self.copy_from_bbox(self.figure.bbox)
            self._tool_base_artists = base
        else:
            self.restore_region(self._tool_background)
        for artist in artists[split:]:
            self.ax.draw_artist(artist)

    def draw(self):
        self._sync_blit_lines()
        if (self._pan_active or self._scroll_active) and self.supports_blit and not self.is_saving():
            if self._pan_background is not None:
                self.restore_region(self._pan_background)
                self._draw_pan_axes()
                self.blit(self.figure.bbox)
                return
            animated = self.ax.get_animated()
            try:
                self.ax.set_animated(True)
                super().draw()
            finally:
                self.ax.set_animated(animated)
            return
        if self._line_background is not None and not self.figure.stale and not self.is_saving():
            self._draw_foreground()
            self.blit(self.figure.bbox)
            return
        self._invalidate_line_background()
        if not self._blit_lines or self.is_saving():
            self._blit_foreground = []
            return super().draw()
        zorder = self._blit_zorder
        self._blit_foreground = sorted(
            (artist for artist in self.ax.get_children()
             if artist is not self.ax.patch
             and (artist in self._blit_lines
                  or (not artist.get_animated() and artist.get_zorder() >= zorder))),
            key=lambda artist: artist.get_zorder(),
        )
        animated = [artist.get_animated() for artist in self._blit_foreground]
        try:
            for artist in self._blit_foreground:
                artist.set_animated(True)
            super().draw()
        finally:
            for artist, original in zip(self._blit_foreground, animated):
                artist.set_animated(original)

    def _draw_pan_axes(self):
        lines = [line for line in self._blit_lines if line.get_animated()]
        try:
            for line in lines:
                line.set_animated(False)
            self.ax.draw(self.get_renderer())
        finally:
            for line in lines:
                line.set_animated(True)

    def redraw(self):
        self.draw_idle()

    def clear_axes(self):
        self.ax.cla()
        self.setup_axes()
        self.draw_idle()

    def autoscale_to_data(self) -> bool:
        return self.manager_lines.autoscale_to_data()

    def fit_selected_lines(self) -> bool:
        selected = self.manager_lines.get_selected_line_ids()
        changed = self.manager_figure.autoscale_model_lines([
            model for model in self.manager_lines.iter_visible_lines()
            if model.id_line in selected
        ])
        if changed:
            self.draw_idle()
        return changed

    def set_interaction_tool(self, name):
        for other in self.interaction_tools:
            if other != "pan" and other != name:
                self.manager_tools.deactivate(other)
        if name == "pan":
            self.manager_tools.activate(name)
        else:
            self.manager_tools.activate_exclusive(name)
        self.interaction_tool_changed.emit(name)

    # ------------------------------------------------------------------ ManagerLines

    # --- BUNDLES
    def add_line_bundle(self, line_bundle: ModelLineBundle, *, restoring=False):
        self.manager_lines.add_line_bundle(line_bundle, restoring=restoring)

    def remove_line_bundle(self, bundle_id: str):
        self.manager_lines.remove_line_bundle(bundle_id)

    def get_line_bundle(self, bundle_id: str):
        return self.manager_lines.get_line_bundle(bundle_id)


    # --- LINES 
    def remove_model_line(self, line_id: str):
        self.manager_lines.remove_model_line(line_id)

    def get_model_line(self, line_id: str):
        return self.manager_lines.get_model_line(line_id)

    def highlight_model_line(self, line_id: str , on : bool):
        if on or self.manager_lines.get_hovered_line_id() == line_id:
            self.manager_lines.set_hovered_line(line_id if on else None)
        
    def select_model_line(self, line_id: str):
        self.manager_lines.select_model_line(line_id)

    def deselect_model_line(self, line_id:str):
        self.manager_lines.deselect_model_line(line_id)


    # ----------------------------------- TODO TO IMPLEMENT
    def show_model_line(self, line_id: str):
        self.manager_lines.show_model_line(line_id)

    def hide_model_line(self, line_id: str):
        self.manager_lines.hide_model_line(line_id)

    def show_line_bundle(self, bundle_id: str):
        self.manager_lines.show_line_bundle(bundle_id)

    def hide_line_bundle(self, bundle_id: str):
        self.manager_lines.hide_line_bundle(bundle_id)

    # ----------------------------------- Tools Toogle 

    # --- CrossHair
    def toggle_crosshair_selected(self):
        self.manager_tools.toggle_active("crosshair", exclusive=True)

    def is_crosshair_active(self) -> bool:
        return self.manager_tools.is_active("crosshair")
    
    # --- Extrema 
    def toggle_extrema(self):
        self.manager_tools.toggle_active("extrema")

    def is_extrema_active(self) -> bool:
        return self.manager_tools.is_active("extrema")

    def refresh_extrema(self):
        self.extrema_tool.refresh()


#%% Test
"""
--------------------------       --------------------------
-------------------------- TESTS --------------------------
--------------------------       --------------------------
"""

''' python -m app.utils.utils_figure.figure_widget '''


if __name__ == "__main__":

    from PyQt6.QtCore import pyqtSignal,Qt
    from PyQt6.QtWidgets import QApplication, QVBoxLayout, QPushButton, QToolBar, QToolButton,QWidget
    from app.utils.utils_test.random_bundle import make_radom_bundle_line
    from random import choice


    class MainLayout(QWidget):
        def __init__(self,parent =None):

            super().__init__()
            self.setWindowTitle('Main Figure Test')
            self.counter = 0 
            self.setLayout(QVBoxLayout())
            self.sidebar = QToolBar()

            self.figure = FigureCustom()
            self.canvas = AppFigureCanvas(self.figure, parent=self)
            self.layout().addWidget(self.canvas)


            # ---  Erstelle Buttons mit Icons
            self.button1 = QToolButton()
            self.button1.setIcon(self.button1.style().standardIcon(self.button1.style().StandardPixmap.SP_DialogDiscardButton))
            self.button1.setToolTip("Delete Random Line")
            self.button1.clicked.connect(self.remove_random_line)

            self.button11 = QToolButton()
            self.button11.setIcon(self.button1.style().standardIcon(self.button1.style().StandardPixmap.SP_DialogResetButton))
            self.button11.setToolTip("Delete Random Random Bundle")
            self.button11.clicked.connect(self.remove_random_bundle)

            self.button12 = QToolButton()
            self.button12.setIcon(self.button1.style().standardIcon(self.button1.style().StandardPixmap.SP_ArrowUp))
            self.button12.setToolTip("HighLight a Random Line")
            self.button12.pressed.connect(self.highlight_random_line)

            self.button2 = QToolButton()
            self.button2.setIcon(self.button1.style().standardIcon(self.button1.style().StandardPixmap.SP_MediaPlay))
            self.button2.setToolTip("CrossHair on a Selected Line")
            self.button2.pressed.connect(self.crosshair_selected)

            self.button3 = QToolButton()
            self.button3.setIcon(self.button1.style().standardIcon(self.button1.style().StandardPixmap.SP_FileDialogDetailedView))
            self.button3.setToolTip("Toggle Extrema")
            self.button3.setCheckable(True)
            self.button3.clicked.connect(self.toggle_extrema_tool)

            # ---- Buttons zur Sidebar hinzufügen
            self.sidebar.addWidget(self.button1)
            self.sidebar.addWidget(self.button11)
            self.sidebar.addWidget(self.button12)
            self.sidebar.addWidget(self.button2)
            self.sidebar.addWidget(self.button3)

            # Alles zum Hauptlayout hinzufügen
            self.layout().addWidget(self.sidebar)
   
            # Plot Button
            my_button = QPushButton("plot", clicked=lambda: self.update_simulation())
            self.layout().addWidget(my_button)

  
        # ---------------------------------------------------------------------- Tests Hier 
        def remove_random_line(self):
            lm = self.canvas.manager_lines
            all_line_ids = [model_line.id_line for model_line in lm.get_all_lines()]
            if all_line_ids: 
                random_line_to_remove = choice(all_line_ids)
                lm.remove_model_line(random_line_to_remove)

        def remove_random_bundle(self):
            lm = self.canvas.manager_lines
            all_bundle_ids = lm.get_all_bundle_ids()
            if all_bundle_ids:
                random_bundle_to_remove = choice(all_bundle_ids)
                lm.remove_line_bundle(random_bundle_to_remove)
    
        def highlight_random_line(self):
            lm = self.canvas.manager_lines
            all_line_ids = [model_line.id_line for model_line in lm.get_all_lines()]
            if all_line_ids: 
                random_line_to_highlight = choice(all_line_ids)
                lm.set_hovered_line(random_line_to_highlight)

        def crosshair_selected(self, checked=False):
            self.canvas.toggle_crosshair_selected()
            self.button2.setChecked(self.canvas.is_crosshair_active())

        def toggle_extrema_tool(self, checked=False):
            self.canvas.toggle_extrema()
            self.button3.setChecked(self.canvas.is_extrema_active())

        # ---------------------------------------------------------------------- Plot
        def update_simulation(self):
            bundle = make_radom_bundle_line()
            self.canvas.add_line_bundle(bundle)



    app = QApplication([])
    mw = MainLayout()
    mw.show()
    app.exec()
