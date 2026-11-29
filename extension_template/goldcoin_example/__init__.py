from pathlib import Path

import numpy as np
from PyQt6.QtWidgets import QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from app.extensions.api import ExtensionController
from app.extensions.registry import ExtensionDefinition


class SummaryPanel(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Summarize selected curves"))
        self.run_button = QPushButton("Calculate")
        self.results = QPlainTextEdit()
        self.results.setReadOnly(True)
        layout.addWidget(self.run_button)
        layout.addWidget(self.results)


class SummaryController(ExtensionController):
    def __init__(self, context, panel):
        super().__init__(panel)
        self.context = context
        self.panel = panel
        context.connect(panel.run_button.clicked, lambda checked: self.summarize(context.lines.get_selected_line_ids()))
        context.register_action("summarize", "Selection summary…", self.open_lines)

    def open_lines(self, line_ids):
        self.context.open_panel()
        self.summarize(line_ids)

    def summarize(self, line_ids):
        results = []
        for line_id in sorted(line_ids):
            model = self.context.lines.get_model_line(line_id)
            values = np.asarray(model.line.get_ydata(), dtype=float)
            values = values[np.isfinite(values)]
            if values.size:
                results.append(f"{line_id}: mean = {values.mean():.6g}, samples = {values.size}")
        self.panel.results.setPlainText("\n".join(results) or "Select curves on the figure first.")
        self.state_changed.emit()

    def capture_state(self):
        return {"version": 1, "results": self.panel.results.toPlainText()}

    def prepare_state(self, state, lines):
        if state["version"] != 1:
            raise ValueError("Unsupported selection summary state version")
        return state

    def restore_state(self, state):
        self.panel.results.setPlainText(state["results"])

    def clear_session(self):
        self.panel.results.clear()


extension = ExtensionDefinition(
    key="selection_summary",
    title="Summary",
    icon=Path(__file__).with_name("summary.svg"),
    create_view=SummaryPanel,
    create_controller=SummaryController,
)
