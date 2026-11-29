from PyQt6.QtWidgets import QDialog, QMenu

from app.models.plot import ModelErrorBarStyle

from app.actions import LineActions
from app.uis.menu_sections import add_menu_section
from app.uis.dialogs.linestyle_dialog import AppearanceToggles, LineStyleSelector


class LineActionsMenu:
    def __init__(self, actions: LineActions, parent, bundle_menu=None, figure_menu=None):
        self.actions = actions
        self.parent = parent
        self.bundle_menu = bundle_menu
        self.figure_menu = figure_menu
        self.menu = None

    def show(self, line_id, position):
        targets = self.actions.context_targets(line_id)
        self._show_targets(targets, position, line_id)

    def show_selection(self, position):
        self._show_targets(self.actions.context_targets(None), position)

    def _show_targets(self, targets, position, line_id=None):
        if self.menu is not None:
            self.menu.close()
            self.menu.deleteLater()
        self.menu = QMenu(self.parent)
        if self.bundle_menu is not None:
            bundles = {}
            for target_id in targets:
                bundle = self.actions.manager.get_bundle_from_line(target_id)
                if bundle is not None:
                    bundles[bundle.id_bundle] = bundle
            if bundles:
                add_menu_section(self.menu, "Bundle actions")
            for index, bundle in enumerate(bundles.values(), 1):
                label = f"Bundle: {bundle.model.replace('_', ' ').title()}"
                if len(bundles) > 1:
                    label = f"{index}. {label}"
                submenu = self.menu.addMenu(label)
                self.bundle_menu.populate(submenu, bundle.id_bundle)
        if targets:
            add_menu_section(self.menu, "Appearance")
            models = [self.actions.manager.get_model_line(target) for target in targets]
            edit = self.menu.addAction("Appearance…")
            edit.triggered.connect(lambda: self.edit_style(targets))
            for field, label in AppearanceToggles.components:
                action = self.menu.addAction(label)
                action.setObjectName(field)
                action.setCheckable(True)
                action.setChecked(all(getattr(model.linestyle, field) for model in models))
                if field == "show_errors" and not any(model.uncertainty is not None for model in models):
                    action.setEnabled(False)
                    action.setText("Error bars — no uncertainty data")
                action.triggered.connect(lambda on, field=field:
                                         self.actions.manager.set_line_component(targets, field, on))
        groups = {}
        for definition in self.actions.actions.values() if targets else ():
            groups.setdefault(definition.category, []).append(definition)
        for category, definitions in groups.items():
            add_menu_section(self.menu, category)
            for definition in definitions:
                action_targets = (line_id,) if line_id is not None and definition.single_line else targets
                action = self.menu.addAction(definition.label)
                action.setData(definition.key)
                action.setEnabled(definition.is_enabled(action_targets))
                action.triggered.connect(
                    lambda checked=False, key=definition.key, ids=action_targets: self.actions.execute(key, ids)
                )
        if self.figure_menu is not None:
            self.figure_menu.populate(self.menu)
        self.menu.popup(position)

    def edit_style(self, targets):
        models = [self.actions.manager.get_model_line(target) for target in targets]
        first = models[0]
        dialog = LineStyleSelector(first.linestyle, first.errorstyle or ModelErrorBarStyle(), self.parent,
                                   uncertainty_available=any(model.uncertainty is not None for model in models))
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.actions.manager.set_lines_style(targets, dialog.ls, dialog.es)
        finally:
            dialog.deleteLater()
