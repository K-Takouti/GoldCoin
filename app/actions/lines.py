from collections.abc import Iterable
from types import MappingProxyType
from typing import TYPE_CHECKING

from app.actions.models import LineAction

if TYPE_CHECKING:
    from app.utils.utils_figure.manager_lines import ManagerLines


class LineActions:
    def __init__(self, manager: "ManagerLines"):
        self.manager = manager
        self._actions: dict[str, LineAction] = {}
        self.actions = MappingProxyType(self._actions)
        self.register(LineAction("delete", "Delete", self._delete))
        for key, label, callback in (
            ("undo_segment", "Undo last segment edit", manager.undo_line_segment),
            ("restore_segments", "Restore full line", manager.restore_line_segments),
        ):
            self.register(LineAction(key, label, lambda ids, callback=callback: callback(ids[0]),
                                     "Line editing", self._can_edit_segment, single_line=True))

    def _can_edit_segment(self, targets):
        return len(targets) == 1 and self.manager.get_model_line(targets[0]).segments is not None

    def register(self, action: LineAction):
        if action.key in self._actions:
            raise ValueError(f"Duplicate line action: {action.key}")
        self._actions[action.key] = action

    def unregister(self, key: str):
        self._actions.pop(key, None)

    def execute(self, action_key: str, line_ids: Iterable[str]):
        action = self._actions.get(action_key)
        if action is None:
            return
        targets = tuple(dict.fromkeys(
            line_id for line_id in line_ids if self.manager.get_model_line(line_id) is not None
        ))
        if targets and action.is_enabled(targets):
            action.execute(targets)

    def select(self, line_id: str | None, mode: str = "single"):
        if line_id is None:
            if mode == "single":
                self.manager.clear_selected_lines()
        elif mode == "toggle":
            self.manager.toggle_model_line_selection(line_id)
        elif mode == "add":
            self.manager.select_model_line(line_id)
        elif self.manager.is_model_line_selected(line_id):
            self.manager.deselect_model_line(line_id)
        else:
            self.manager.set_single_selected_line(line_id)

    def delete_selected(self, scope: Iterable[str]):
        self.execute("delete", self.manager.get_selected_line_ids().intersection(scope))

    def select_many(self, line_ids: Iterable[str], mode: str = "replace"):
        targets = set(line_ids)
        selected = self.manager.get_selected_line_ids()
        if mode == "add":
            targets |= selected
        elif mode == "toggle":
            targets ^= selected
        self.manager.set_selected_lines(targets)

    def context_targets(self, line_id: str | None) -> tuple[str, ...]:
        if line_id is not None and not self.manager.is_model_line_selected(line_id):
            self.manager.set_single_selected_line(line_id)
        selected = self.manager.get_selected_line_ids()
        return tuple(line_id for line_id in self.manager.get_all_line_ids() if line_id in selected)

    def keep_selected(self, scope: Iterable[str]):
        scope = set(scope)
        selected = self.manager.get_selected_line_ids()
        if selected.intersection(scope):
            self.execute("delete", scope - selected)

    def _delete(self, line_ids: tuple[str, ...]):
        with self.manager.batch_updates():
            for line_id in line_ids:
                self.manager.remove_model_line(line_id)
