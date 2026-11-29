from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtCore import Qt
from app.uis.dialogs.help_dialog import HelpDialog
from app.uis.error_handler import report_problem
from app.uis.dialogs.update_dialog import UpdateDialog
from app.version import APP_VERSION


class ControllerMenu:
    def __init__(self, view, config, experimental, figure, literature):
        self.view = view
        menu = view.application_menu
        manager = view.main_figure.manager_lines
        simulations = [*experimental.sims_list, *literature.sims_list]
        self.help_dialog = HelpDialog(simulations, view)
        menu.menus["help"].addSeparator()
        for title, keys in self.help_dialog.groups:
            section = menu.menus["help"].addMenu(title)
            for key in keys:
                action = section.addAction(self.help_dialog.pages[key][0])
                action.triggered.connect(lambda checked=False, key=key: self.help_dialog.show_section(key))
        for sim in simulations:
            sim.help_requested.connect(self.help_dialog.show_section)
        for key, item in view._section_items.items():
            action = menu.menus["sections"].addAction(item.data(Qt.ItemDataRole.AccessibleTextRole))
            action.triggered.connect(lambda checked=False, key=key: self.show_section(key))
        handlers = {
            "help": self.help_dialog.show_section,
            "select_all": lambda: manager.set_selected_lines(manager.get_all_line_ids()),
            "clear_selection": manager.clear_selected_lines,
            "delete_selected": lambda: view.main_figure.line_actions.delete_selected(manager.get_all_line_ids()),
            "plot_literature": lambda: self.plot(literature),
            "plot_experimental": lambda: self.plot(experimental),
            "import_data": experimental.upload_path,
            "export_figure": figure.save_figure,
            "quit": view.close,
            "sidebar": view.collapse_icon.setChecked,
            "fit_all": view.main_figure.autoscale_to_data,
            "fit_selected": view.main_figure.fit_selected_lines,
            "preferences": config.open_settings,
            "about": self.show_about,
            "report_problem": lambda: report_problem(view),
            "check_updates": self.check_updates,
        }
        for key, handler in handlers.items():
            menu.bind(key, handler)

        sidebar = menu.actions["sidebar"]
        sidebar.setChecked(view.collapse_icon.isChecked())
        view.collapse_icon.toggled.connect(sidebar.setChecked)

    def plot(self, controller):
        focus = self.view.focusWidget()
        if focus is not None:
            focus.clearFocus()
        controller.plot_simulation()

    def show_section(self, key):
        self.view.show_section(key)
        self.view.collapse_icon.setChecked(True)

    def show_about(self):
        QMessageBox.about(
            self.view, "About GoldCoin",
            f"GoldCoin {APP_VERSION}\nScientific data visualization, simulation, and analysis.\n\n"
            "Author: Kerim Takouti · Developed for TU Darmstadt\n"
            "GPL-3.0-only · No warranty.\n"
            "See LICENSE, AUTHORS.md and THIRD_PARTY_NOTICES.md supplied with GoldCoin.",
        )

    def check_updates(self):
        dialog = UpdateDialog(self.view)
        dialog.open()
