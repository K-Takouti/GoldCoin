from pathlib import Path

from app.extensions.registry import ExtensionDefinition


def create_view():
    from .panel import BaselinePanel
    return BaselinePanel()


def create_controller(context, panel):
    from .controller import BaselineController
    return BaselineController(context, panel)


extension = ExtensionDefinition(
    key="baseline",
    title="Baseline correction",
    icon=Path(__file__).with_name("baseline.svg"),
    create_view=create_view,
    create_controller=create_controller,
)
