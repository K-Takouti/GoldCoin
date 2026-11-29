from PyQt6.QtWidgets import QDialog, QMenu

from app.models.plot import ModelErrorBarStyle
from app.uis.menu_sections import add_menu_section
from app.uis.dialogs.linestyle_dialog import LineStyleSelector


class BundleActionsMenu:
    def __init__(self, canvas, parent):
        self.canvas = canvas
        self.manager = canvas.manager_lines
        self.parent = parent
        self.menu = None
        self.actions = {
            "style": ("Appearance…", self.edit_style, "Bundle actions"),
            "show": ("Show Bundle", self.manager.show_line_bundle, "Bundle actions"),
            "hide": ("Hide Bundle", self.manager.hide_line_bundle, "Bundle actions"),
            "select": ("Select Bundle Lines", self.select, "Tool actions"),
            "fit": ("Fit Bundle", self.fit, "Tool actions"),
            "delete": ("Delete Bundle", self.manager.remove_line_bundle, "Bundle actions"),
        }

    def populate(self, menu, bundle_id):
        groups = {}
        for key, (label, callback, category) in self.actions.items():
            groups.setdefault(category, []).append((key, label))
        for category, actions in groups.items():
            add_menu_section(menu, category)
            for key, label in actions:
                action = menu.addAction(label)
                action.setData(key)
                action.triggered.connect(lambda checked=False, key=key: self.execute(key, bundle_id))

    def show(self, bundle_id, position):
        if self.manager.get_line_bundle(bundle_id) is None:
            return
        if self.menu is not None:
            self.menu.close()
            self.menu.deleteLater()
        self.menu = QMenu(self.parent)
        self.populate(self.menu, bundle_id)
        self.menu.popup(position)

    def execute(self, key, bundle_id):
        if self.manager.get_line_bundle(bundle_id) is not None:
            self.actions[key][1](bundle_id)

    def select(self, bundle_id):
        self.manager.set_selected_lines(line.id_line for line in self.manager.get_line_bundle(bundle_id).model_lines)

    def fit(self, bundle_id):
        bundle = self.manager.get_line_bundle(bundle_id)
        if self.canvas.manager_figure.autoscale_model_lines(bundle.model_lines):
            self.canvas.draw_idle()

    def edit_style(self, bundle_id):
        bundle = self.manager.get_line_bundle(bundle_id)
        if not bundle.model_lines:
            return
        first = bundle.model_lines[0]
        dialog = LineStyleSelector(first.linestyle, first.errorstyle or ModelErrorBarStyle(), self.parent,
                                   uncertainty_available=any(line.uncertainty is not None for line in bundle.model_lines))
        dialog.setWindowTitle("Bundle appearance")
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.manager.set_bundle_style(bundle_id, dialog.ls, dialog.es)
        finally:
            dialog.deleteLater()
