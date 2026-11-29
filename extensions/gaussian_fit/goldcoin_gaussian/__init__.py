from pathlib import Path

from app.extensions.registry import ExtensionDefinition


def create_view():
    from .panel import AnalysisSection
    return AnalysisSection()


def create_controller(context, panel):
    from .controller import ControllerAnalysis
    return ControllerAnalysis(context, panel)


extension = ExtensionDefinition(
    key="gaussian",
    title="Gaussian",
    icon=Path(__file__).with_name("gaussian.svg"),
    create_view=create_view,
    create_controller=create_controller,
)
