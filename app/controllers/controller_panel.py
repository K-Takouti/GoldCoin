
from app.config.models.model_figure import InteractionConfig
from app.config.store import ConfigStore

from app.simulations.exp.base_experimental_simulation import BaseExperimentalSimulation
from app.uis.main_gui import MainView


from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLineEdit, QScrollArea, QVBoxLayout, QWidget

from app.uis.panel.panel_gui import PanelSection
from app.utils.utils_figure.figure_widget import AppFigureCanvas
from app.uis.line_actions_menu import LineActionsMenu
from app.uis.bundle_actions_menu import BundleActionsMenu
from app.uis.figure_actions_menu import FigureActionsMenu


################################################################
#                       Experimental                           #
################################################################

class ControllerPanel:
    def __init__(self, instance_view, store: ConfigStore | None = None):
        self._store = store
        # --------------------------------------- Model/view
        self.view : MainView  = instance_view

        # --------------------------------------- View : Relevant Widgets  

        # --- Widgets
        self.main_figure   : AppFigureCanvas   = self.view.main_figure
        self.panel_section : PanelSection      = self.view.panel_section


        self.line_actions = self.main_figure.line_actions
        self.bundle_menu = BundleActionsMenu(self.main_figure, self.view)
        self.line_menu = LineActionsMenu(self.line_actions, self.view, self.bundle_menu,
                                         FigureActionsMenu(self.main_figure, store) if store is not None else None)
        self.panel_section.bundle_context_requested.connect(self.bundle_menu.show)
        self.main_figure.manager_lines.bundle_changed.connect(self.panel_section.refresh_bundle_widget)
        self.main_figure.line_context_requested.connect(self.line_menu.show)
        self.main_figure.line_selection_context_requested.connect(self.line_menu.show_selection)
        self.panel_section.line_context_requested.connect(self.line_menu.show)
        self.panel_section.manager_lines = self.main_figure.manager_lines
        self.main_figure.manager_lines.line_changed.connect(self.panel_section.refresh_line_widget)
        self.main_figure.bundle_removed.connect(self.panel_section.remove_bundle_widget)
        self.main_figure.line_removed.connect(self.panel_section.remove_line_widget)
        self.main_figure.line_activated.connect(self.on_line_activated)
        self.main_figure.selection_changed.connect(self.panel_section.sync_selection)
        self.panel_section.bundle_removed.connect(self.main_figure.remove_line_bundle)

        # --- MainFigure Signal -> Panel Action
        self.main_figure.bundle_added.connect(self.on_bundle_added)     # Done
        self.main_figure.line_highlight_changed.connect(self.on_line_highlighted_panel)

        # --- Panel Signal -> MainFigure Action
        self.panel_section.delete_selected_requested.connect(self.line_actions.delete_selected)
        self.panel_section.keep_selected_requested.connect(self.line_actions.keep_selected)
        self.panel_section.line_highlight_changed.connect(self.on_line_highlighted_figure)     # DONE
        self.panel_section.line_selection_requested.connect(
            lambda line_id: self.line_actions.select(line_id, "toggle")
        )


    # --------------------------------------- MAIN FIGURE ACTION -> PANEL ACTIONS
    def on_bundle_added(self, bundle): # Done
        self.panel_section.add_bundle_widget(bundle)

    def on_line_activated(self, line_id):
        if self.view.menu_stacked.currentWidget() in self.view.extension_views.values():
            return
        interaction = self._store.current().interaction if self._store else InteractionConfig()
        if not interaction.auto_open_line_panel or not self.main_figure.manager_lines.is_model_line_selected(line_id):
            return
        self.view.show_section("lines")
        self.view.collapse_icon.setChecked(True)
        self.panel_section.open_line(line_id)

    def on_line_highlighted_panel(self, on : bool , line_id):
        self.panel_section.on_line_highlight_changed(on , line_id)
    
    def on_line_highlighted_figure(self, on : bool, line_id : str):
        self.main_figure.highlight_model_line(line_id,on)
