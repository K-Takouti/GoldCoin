from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtGui import QKeySequence


@dataclass(frozen=True)
class ActionDefinition:
    key: str
    text: str
    icon: str | None = None
    shortcut: str | QKeySequence.StandardKey | None = None
    checkable: bool = False


@dataclass(frozen=True)
class MenuDefinition:
    key: str
    text: str
    items: tuple[ActionDefinition | "MenuDefinition" | None, ...]


APPLICATION_MENUS = (
    MenuDefinition("file", "&File", (
        ActionDefinition("new_project", "&New Project", shortcut=QKeySequence.StandardKey.New),
        ActionDefinition("open_project", "&Open Project…", shortcut=QKeySequence.StandardKey.Open),
        ActionDefinition("save_project", "&Save Project", "save_icon", QKeySequence.StandardKey.Save),
        ActionDefinition("save_project_as", "Save Project &As…", shortcut=QKeySequence.StandardKey.SaveAs),
        ActionDefinition("recover_session", "Recover Autosaved Session…"),
        None,
        ActionDefinition("import_data", "&Import Data…", "upload_icon", "Ctrl+I"),
        ActionDefinition("export_figure", "&Export Figure…", "save_icon", "Ctrl+Shift+E"),
        None,
        ActionDefinition("quit", "&Quit", shortcut=QKeySequence.StandardKey.Quit),
    )),
    MenuDefinition("edit", "&Edit", (
        ActionDefinition("select_all", "Select All Lines", shortcut="Ctrl+A"),
        ActionDefinition("clear_selection", "Clear Selection", shortcut="Ctrl+Shift+A"),
        ActionDefinition("delete_selected", "Delete Selected Lines"),
    )),
    MenuDefinition("simulation", "&Simulation", (
        ActionDefinition("plot_literature", "Plot Enabled Literature Models"),
        ActionDefinition("plot_experimental", "Plot Enabled Experimental Models"),
    )),
    MenuDefinition("view", "&View", (
        MenuDefinition("sections", "Go to Section", ()),
        ActionDefinition("sidebar", "Side &Panel", checkable=True),
        MenuDefinition("fit", "&Fit", (
            ActionDefinition("fit_all", "&All Data", "fit_icon"),
            ActionDefinition("fit_selected", "&Selected Lines", "fit_selected_icon"),
        )),
    )),
    MenuDefinition("settings", "&Settings", (
        ActionDefinition("preferences", "&Preferences…", "settings_icon", QKeySequence.StandardKey.Preferences),
    )),
    MenuDefinition("help", "&Help", (
        ActionDefinition("help", "&User Guide", "info_icon", "F1"),
        ActionDefinition("report_problem", "Report a &problem…"),
        ActionDefinition("check_updates", "Check for &updates…"),
        ActionDefinition("about", "&About GoldCoin", "info_icon"),
    )),
)
