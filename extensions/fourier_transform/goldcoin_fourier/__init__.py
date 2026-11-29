from pathlib import Path

from app.extensions.registry import ExtensionDefinition


def create_view():
    from .panel import FourierPanel
    return FourierPanel()


def create_controller(context, panel):
    from .controller import FourierController
    return FourierController(context, panel)


extension = ExtensionDefinition(
    key="fourier",
    title="Fourier transform",
    icon=Path(__file__).with_name("fourier.svg"),
    create_view=create_view,
    create_controller=create_controller,
)
