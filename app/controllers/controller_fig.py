

from app.config.models.model_app import AppConfig
from app.config.store import ConfigStore
from app.uis.figure.main_figure import MainFigure
from app.uis.main_gui import MainView
from app.uis.dialogs.save_figure_dialog import SaveFigureDialog
from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtWidgets import QMenu
from app.utils.utils_figure.tools_mpl.line_editing import LINE_EDITING_TOOLS


class ControllerFigure:
    def __init__(self, store : ConfigStore , instance_view : MainView):
        # --------------------------------------- Relevant Widgets 
        self.view           : MainView      = instance_view
        self.main_figure    : MainFigure    = self.view.main_figure
        self._store                          = store 
        self.figure_btns = self.view.figure_btns
        self.save_btn = self.view.save_icon
        self._applied_appearance = None
        self._applied_scales = None

        # --------------------------------------- Relevant Figure Attr/Methodes


        # --------------------------------------- Signal Connections

        self._store.configChanged.connect(self._on_config_changed)
        self._on_config_changed(self._store.current())

        self.view.signal_change_btn_fig.connect(self.change_btn_fig)
        self.view.signal_change_btn_zoom.connect(self.change_btn_zoom)
        self.save_btn.clicked.connect(self.save_figure)
        self.view.zoom_btns.itemClicked.connect(self._on_zoom_clicked)
        self.main_figure.interaction_tool_changed.connect(self._sync_tool)
        self._navigation_index = 0
        self.main_figure.manager_tools.active_changed.connect(self._on_tool_active)
        self.line_editing_menu = QMenu("Line Editing", self.view.line_editing_btns)
        for name, (label, _) in LINE_EDITING_TOOLS.items():
            action = self.line_editing_menu.addAction(label)
            action.setData(name)
            action.setCheckable(True)
            action.triggered.connect(lambda checked=False, name=name: self._toggle_line_editing(name))
        self.stop_line_editing = self.line_editing_menu.addAction("Turn off line editing")
        self.stop_line_editing.triggered.connect(lambda: self.main_figure.set_interaction_tool("pan"))
        self.view.line_editing_btns.itemClicked.connect(self._show_line_editing)
        self._sync_line_editing()

    def _toggle_line_editing(self, name):
        self.main_figure.set_interaction_tool("pan" if self.main_figure.manager_tools.is_active(name) else name)

    def _sync_line_editing(self):
        active = next((name for name in LINE_EDITING_TOOLS if self.main_figure.manager_tools.is_active(name)), None)
        item = self.view.line_editing_btns.item(0)
        mode = LINE_EDITING_TOOLS[active][1].title() if active else "Off"
        item.setText(f"Editing: {mode}")
        item.setSelected(active is not None)
        item.setToolTip(
            f"Line Editing is active: {mode}. Drag an X interval on the selected line. "
            "Escape cancels the drag. Choose this mode again or Turn off line editing to stop."
            if active else "Line Editing is off. Select one line, then choose Keep or Remove."
        )
        model = self.main_figure.manager_lines.get_single_selected_model_line()
        for action in self.line_editing_menu.actions():
            name = action.data()
            if name in LINE_EDITING_TOOLS:
                action.setChecked(name == active)
                action.setEnabled(name == active or (model is not None and model.line.get_visible()))
        self.stop_line_editing.setEnabled(active is not None)

    def _show_line_editing(self, item):
        self._sync_line_editing()
        widget = self.view.line_editing_btns
        self.line_editing_menu.popup(widget.viewport().mapToGlobal(widget.visualItemRect(item).bottomLeft()))

    def _on_tool_active(self, name, active):
        if active and name in self.main_figure.interaction_tools:
            self._sync_tool(name)
        elif name in LINE_EDITING_TOOLS:
            self._sync_line_editing()

    def _sync_tool(self, name):
        row = self.main_figure.navigation_tools.index(name) if name in self.main_figure.navigation_tools else -1
        if row >= 0:
            self._navigation_index = row
        with QSignalBlocker(self.view.zoom_btns):
            self.view.zoom_btns.setCurrentRow(row)
        self.figure_btns.item(2).setSelected(name == "measure")
        self._sync_line_editing()

    def _on_zoom_clicked(self, item):
        row = self.view.zoom_btns.row(item)
        if row == 3:
            self.main_figure.autoscale_to_data()
        elif row == 4:
            self.main_figure.fit_selected_lines()
        elif any(self.main_figure.manager_tools.is_active(name) for name in self.main_figure.interaction_tools
                 if name not in self.main_figure.navigation_tools):
            self.change_btn_zoom(self.view.zoom_btns.row(item))


    def _on_config_changed(self, cfg : AppConfig) -> None:
        scales = (cfg.figure.default_x_scale.value, cfg.figure.default_y_scale.value)
        if scales != self._applied_scales:
            self.main_figure.set_axis_scales(**{
                axis: scale for index, (axis, scale) in enumerate(zip(("x", "y"), scales))
                if self._applied_scales is None or scale != self._applied_scales[index]
            })
            self._applied_scales = scales
        style = self.main_figure.fig.fig_style
        style.x_scale = self.main_figure.ax.get_xscale()
        style.y_scale = self.main_figure.ax.get_yscale()
        style.grid_visible = cfg.figure.show_grid
        appearance = (cfg.figure.dpi, cfg.ui.theme, cfg.figure.show_grid, scales)
        if appearance != self._applied_appearance:
            self.main_figure.set_render_dpi(cfg.figure.dpi)
            self.main_figure.setup_axes(cfg.ui.theme)
            self._applied_appearance = appearance
        self.main_figure.draw_idle()

    def change_btn_zoom(self,index):
        if index < 0:
            return
        if index >= len(self.main_figure.navigation_tools):
            with QSignalBlocker(self.view.zoom_btns):
                data_tool_active = any(self.main_figure.manager_tools.is_active(name) for name in self.main_figure.interaction_tools
                                       if name not in self.main_figure.navigation_tools)
                self.view.zoom_btns.setCurrentRow(-1 if data_tool_active else self._navigation_index)
            return
        self.main_figure.change_btn_zoom(index)

    def change_btn_fig(self, index):
        self.main_figure.change_btn_fig(index)
        if self.main_figure.manager_tools.is_active("measure"):
            self.figure_btns.item(2).setSelected(True)

    def save_figure(self):
        cfg = self._store.current()
        dlg = SaveFigureDialog(self.main_figure, config=cfg.export, directory=cfg.paths.export_directory)
        dlg.exec()
        dlg.deleteLater()
