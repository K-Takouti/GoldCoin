
from PyQt6.QtWidgets import QGroupBox ,QLabel,QMainWindow,QApplication,QWidget,QLineEdit,QPushButton,QComboBox,QFrame
from PyQt6 import uic
from PyQt6.QtCore import pyqtSignal
from app.config.paths import resource_path
from app.config.catalog import LITERATURE_MATERIALS


class LiteraturSection(QWidget):

    element_changed = pyqtSignal(str)

    def __init__(self,parent=None):
        super().__init__(parent)

         # --- Load UI
        path = str(resource_path('app/uis/lit/LiteraturSection.ui'))
        uic.loadUi(path, self)

        # --- Place holder widget
        self.lit_placeholder_widget = self.findChild(QWidget,"lit_placeholder_widget")
        
        # --- Plot Button
        self.lit_plot_button = self.findChild(QPushButton, "lit_plot_button")

        # --- Element Dropbox
        self.element_dropbox = self.findChild(QComboBox, "element_dropbox")
        for key, name in LITERATURE_MATERIALS.items():
            self.element_dropbox.addItem(f"{key} - {name}", key)

        self.element_dropbox.setCurrentIndex(0)
        self.element_dropbox.currentTextChanged.connect(self._on_element_changed)


    def _on_element_changed(self, _ ):
        element = self.element_dropbox.currentData()
        self.element_changed.emit(element)