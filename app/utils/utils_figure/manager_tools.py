from dataclasses import dataclass, field
from typing import Callable, Protocol, runtime_checkable

from PyQt6.QtCore import QObject, pyqtSignal


# Define a new type : A function-like object with any signature, as long as it returns None
type MplCallback = Callable[..., None]


@runtime_checkable
class FigureTool(Protocol):
    name_tool: str

    def get_callbacks(self) -> dict[str, MplCallback]:
        ...

    def on_activate(self) -> None:
        ...

    def on_deactivate(self) -> None:
        ...


@dataclass(slots=True)
class ToolEntry:
    tool            : FigureTool                 = None
    callbacks       : dict[str, MplCallback]     = field(default_factory=dict)
    cids            : dict[str, int]             = field(default_factory=dict)
    conflicts_with  : set[str]                   = field(default_factory=set)
    active          : bool                       = False

    @property
    def is_connected(self) -> bool:
        """False if dict cids is empty"""
        return bool(self.cids)


class ManagerTools(QObject):
    active_changed = pyqtSignal(str, bool)

    def __init__(self, figure_widget):
        super().__init__(figure_widget)
        self.fig = figure_widget.fig
        self._tools: dict[str, ToolEntry] = {}
        self._suspended_by_tool: dict[str, set[str]] = {}       # Suspended tools by owner

    def register(self, tool: FigureTool, conflicts_with: set[str] | None = None, *, symmetric=False) -> None:
        tool_name = tool.name_tool

        if tool_name in self._tools:
            raise ValueError(f"Tool '{tool_name}' is already registered.")

        self._tools[tool_name] = ToolEntry(
                                    tool            =   tool,
                                    callbacks       =   tool.get_callbacks(),
                                    conflicts_with  =   set(conflicts_with or set()),
                                )
        if symmetric:
            for name in conflicts_with or ():
                if name in self._tools:
                    self._tools[name].conflicts_with.add(tool_name)

    def unregister(self, tool_name: str) -> None:
        try:
            self.deactivate(tool_name)
        finally:
            self._disconnect_entry(tool_name)
            self._tools.pop(tool_name, None)
            for entry in self._tools.values():
                entry.conflicts_with.discard(tool_name)

    def activate(self, tool_name: str) -> None:
        if self.is_suspended(tool_name):
            return
        self._activate_entry(tool_name)

    def deactivate(self, tool_name: str) -> None:
        for suspended in self._suspended_by_tool.values():
            suspended.discard(tool_name)
        if tool_name in self._suspended_by_tool:
            self.release_exclusive(tool_name)
            return
        self._deactivate_entry(tool_name)

    def toggle_active(self, tool_name: str, exclusive: bool = False) -> None:
        if self.is_active(tool_name) or self.is_suspended(tool_name):
            self.deactivate(tool_name)
        elif exclusive:
            self.activate_exclusive(tool_name)
        else:
            self.activate(tool_name)

    def deactivate_all(self) -> None:
        for tool_name in list(self._tools):
            self._deactivate_entry(tool_name)

        self._suspended_by_tool.clear()

    def activate_exclusive(self, tool_name: str) -> None:
        entry = self._tools.get(tool_name)

        if entry is None or self.is_suspended(tool_name):
            return

        if tool_name in self._suspended_by_tool:
            return

        suspended: set[str] = set()

        for other_name in entry.conflicts_with:
            other_entry = self._tools.get(other_name)

            if other_entry is None:
                continue

            if other_entry.active:
                self._deactivate_entry(other_name)
                suspended.add(other_name)

            elif self.is_suspended(other_name):
                # Another exclusive tool already suspended it.
                suspended.add(other_name)

        self._suspended_by_tool[tool_name] = suspended
        try:
            self._activate_entry(tool_name)
        except Exception:
            self.release_exclusive(tool_name)
            raise

    def release_exclusive(self, tool_name: str) -> None:
        suspended = self._suspended_by_tool.pop(tool_name, set())

        try:
            self._deactivate_entry(tool_name)
        finally:
            for other_name in suspended:
                if not self.is_suspended(other_name):
                    self._activate_entry(other_name)

    def is_suspended(self, tool_name: str) -> bool:
        return any(
            tool_name in suspended_tools
            for suspended_tools in self._suspended_by_tool.values()
        )

    def _activate_entry(self, tool_name: str) -> None:
        entry = self._tools.get(tool_name)
        if entry is None or entry.active:
            return

        entry.active = True
        try:
            self._call_tool_hook(entry.tool, "on_activate")
            self._connect_entry(tool_name)
        except Exception:
            self._disconnect_entry(tool_name)
            entry.active = False
            raise
        self.active_changed.emit(tool_name, True)

    def _deactivate_entry(self, tool_name: str) -> None:
        entry = self._tools.get(tool_name)
        if entry is None or not entry.active:
            return

        self._disconnect_entry(tool_name)
        try:
            self._call_tool_hook(entry.tool, "on_deactivate")
        finally:
            entry.active = False
            self.active_changed.emit(tool_name, False)

    def _connect_entry(self, tool_name: str) -> None:
        entry = self._tools.get(tool_name)
        if entry is None:
            return

        self._disconnect_entry(tool_name)

        entry.callbacks = entry.tool.get_callbacks()
        for event_name, callback in entry.callbacks.items():
            cid = self.fig.canvas.mpl_connect(event_name, callback)
            entry.cids[event_name] = cid

    def _disconnect_entry(self, tool_name: str) -> None:
        entry = self._tools.get(tool_name)
        if entry is None:
            return

        for cid in entry.cids.values():
            self.fig.canvas.mpl_disconnect(cid)

        entry.cids.clear()

    def _call_tool_hook(self, tool: FigureTool, hook_name: str) -> None:
        hook = getattr(tool, hook_name, None)
        if callable(hook):
            hook()

    def is_registered(self, tool_name: str) -> bool:
        return tool_name in self._tools

    def is_connected(self, tool_name: str) -> bool:
        entry = self._tools.get(tool_name)
        return entry.is_connected if entry else False

    def is_active(self, tool_name: str) -> bool:
        entry = self._tools.get(tool_name)
        return entry.active if entry else False

    def get_registered_tool_names(self) -> list[str]:
        return list(self._tools.keys())

    def get_tool(self, tool_name: str) -> FigureTool | None:
        entry = self._tools.get(tool_name)
        if entry is None:
            return None
        return entry.tool
