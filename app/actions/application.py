from collections.abc import Callable

from app.diagnostics import diagnostics


class ApplicationActions:
    def __init__(self):
        self._handlers: dict[str, Callable] = {}

    def bind(self, key: str, handler: Callable):
        self._handlers[key] = handler

    def unbind(self, key: str):
        self._handlers.pop(key, None)

    def execute(self, key: str, *args):
        handler = self._handlers.get(key)
        if handler is not None:
            diagnostics.event(f"Action: {key}")
            return handler(*args)
