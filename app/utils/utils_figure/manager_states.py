
class ManagerStates:
    def __init__(self):
        
        self._selected_line_ids: set[str] = set()
        self._hovered_line_id: str | None = None

    # ---------------- Queries
    def is_selected(self, line_id: str) -> bool:
        return line_id in self._selected_line_ids

    def selected_ids(self) -> set[str]:
        return set(self._selected_line_ids)

    @property
    def hovered_line_id(self) -> str | None:
        return self._hovered_line_id

    # ---------------- Hover
    def set_hovered(self, line_id: str | None) -> tuple[str | None, str | None]:
        if line_id == self._hovered_line_id:
            return None, None

        old_id = self._hovered_line_id
        self._hovered_line_id = line_id
        return old_id, line_id

    # ---------------- Selection
    def set_selected(self, line_id: str, on: bool) -> bool:
        currently_selected = line_id in self._selected_line_ids
        if currently_selected == on:
            return False

        if on:
            self._selected_line_ids.add(line_id)
        else:
            self._selected_line_ids.remove(line_id)

        return True

    def set_single_selected(self, line_id: str | None) -> tuple[set[str], set[str]]:
        return self.set_selection({line_id} if line_id is not None else set())

    def set_selection(self, line_ids: set[str]) -> tuple[set[str], set[str]]:
        old_ids = set(self._selected_line_ids)
        new_ids = set(line_ids)

        if old_ids == new_ids:
            return set(), set()

        self._selected_line_ids = new_ids
        removed = old_ids - new_ids
        added = new_ids - old_ids
        return removed, added

    def clear_selected(self) -> set[str]:
        removed = set(self._selected_line_ids)
        self._selected_line_ids.clear()
        return removed

    # ---------------- Cleanup
    def remove_line(self, line_id: str) -> tuple[bool, bool]:
        was_selected = line_id in self._selected_line_ids
        was_hovered = self._hovered_line_id == line_id

        if was_selected:
            self._selected_line_ids.remove(line_id)

        if was_hovered:
            self._hovered_line_id = None

        return was_selected, was_hovered