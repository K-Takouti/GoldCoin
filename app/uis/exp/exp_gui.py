
import sys
from PyQt6 import uic
from PyQt6.QtWidgets import QLabel,QApplication,QPushButton,QWidget,QFrame
from app.resources.icon_theme_manager import IconThemeManager
from app.config.paths import resource_path

class ExperimentSection(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)

        # --- Load UI
        path = str(resource_path('app/uis/exp/ExperimentSection.ui'))
        uic.loadUi(path, self)

        # --- Find Children
        self.exp_grid_layout = self.findChild(QWidget,"exp_grid_layout")
        self.exp_placeholder_widget = self.findChild(QWidget,"exp_placeholder_widget")
        self.exp_plot_button = self.findChild(QPushButton, "exp_plot_button")
        self.exp_line = self.findChild(QFrame, "exp_line")
        self.status_upload = self.findChild(QLabel,'status_upload')
        self.status_upload.setWordWrap(True)
        self.upload_button = self.findChild(QPushButton, "upload_button")

        # --- Set Icons
        IconThemeManager.bind(self.upload_button, "upload_icon")


# --- TESTS
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = ExperimentSection()
    window.show()
    sys.exit(app.exec())
