# --- matplotlib

# --- For testing 
from app.config.config_enums import ThemeName
from app.resources.manager_resources import ResourceManager

# --- PyQt

# --- Utils
from app.utils.utils_figure.figure_widget import AppFigureCanvas
from app.utils.utils_figure.figure_custom import FigureCustom
from app.utils.utils_figure.tools_mpl.line_editing import LINE_EDITING_TOOLS


class MainFigure(AppFigureCanvas):

    def __init__(self, parent=None): # The parent is Qt related
        self.figure = FigureCustom()
        super().__init__(figure = self.figure, parent=parent)

    # ------------------------------------------------------------------ Appearance
    def setup_axes(self, theme : ThemeName = ThemeName.LIGHT):

        palette = ResourceManager.theme(theme.value)
        style = self.fig.fig_style
        style.foreground_color = palette["text_color"]
        style.spine_color = palette["text_muted"]
        style.grid_color = palette["border"]
        style.axes_facecolor = palette["background"]
        style.facecolor = palette["background"]
        style.selection_color = palette["selection_color"]
        self.fig.apply_style()
        for name in ("zoom", "spanselector", "selectlines", *LINE_EDITING_TOOLS):
            tool = self.manager_tools.get_tool(name)
            if tool.span_selector is not None:
                tool.span_selector.set_props(**tool.selection_props())
        self.manager_tools.get_tool("measure").apply_style()
        self._invalidate_line_background()

    #########################################################
    #                 Controller Functions                  #
    #########################################################
    # Called in controller
    def change_btn_zoom(self,index):
        if 0 <= index < len(self.navigation_tools):
            self.set_interaction_tool(self.navigation_tools[index])


    def change_btn_fig(self,index):
        btns_fig_dict = { 
            0: self.toggle_crosshair_selected , 
            1: self.toggle_extrema            ,
            2: self.toggle_measure,
            }
        func = btns_fig_dict.get(index)
        if func:
            func()

    def toggle_measure(self):
        self.set_interaction_tool("pan" if self.manager_tools.is_active("measure") else "measure")
