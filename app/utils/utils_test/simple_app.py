
from PyQt6.QtWidgets import QApplication,QWidget,QVBoxLayout,QToolBar,QToolButton,QPushButton, QLabel
from PyQt6.QtCore import pyqtSignal, Qt

from app.uis.figure.main_figure import MainFigure



class TestApp(QWidget):

    button1_pressed         = pyqtSignal(bool)
    button2_pressed         = pyqtSignal(bool)
    button3_pressed         = pyqtSignal(bool)
    button_plot_pressed     = pyqtSignal() 

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Test App') 
        self.setLayout(QVBoxLayout())
        self.sidebar = QToolBar()
        self.main_figure = MainFigure()
        self.layout().addWidget(self.main_figure)

        # --------------------- Testings

        # Erstelle Buttons mit Icons
        self.button1 = QToolButton()
        self.button1.setIcon(self.button1.style().standardIcon(self.button1.style().StandardPixmap.SP_DirHomeIcon))
        self.button1.setCheckable(True)

        self.button2 = QToolButton()
        self.button2.setIcon(self.button2.style().standardIcon(self.button2.style().StandardPixmap.SP_ComputerIcon))
        self.button2.setCheckable(True)

        self.button3 = QToolButton()
        self.button3.setIcon(self.button3.style().standardIcon(self.button3.style().StandardPixmap.SP_MessageBoxInformation))
        self.button3.setCheckable(True)

        # Buttons zur Sidebar hinzufügen
        self.sidebar.addWidget(self.button1)
        self.sidebar.addWidget(self.button2)
        self.sidebar.addWidget(self.button3)

        # Main Buttons
        self.button_main    = QPushButton("Main Button")
        self.settings_icon  = QPushButton("Settings Button")
        
        # Text Area 
        self.text_label  = QLabel("No Text To Show")
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.text_label.setWordWrap(True)

        # --- Adding Widgets
        self.layout().addWidget(self.sidebar)
        self.layout().addWidget(self.button_main)
        self.layout().addWidget(self.settings_icon)
        self.layout().addWidget(self.text_label)

    def set_text_label(self, text: str) -> None:
        self.text_label.setText(text)




# --- Test 

''' python -m app.utils.utils_test.simple_app '''

if __name__ == "__main__":

    # --- Callbacks
    def pressed_one(bool):
        print(bool)

    def pressed_plot():
        print("PLot")

    # --- App
    app         = QApplication([])
    test_app    = TestApp()

    # --- Connect
    test_app.button1_pressed.connect(pressed_one)
    test_app.button_plot_pressed.connect(pressed_plot)

    # --- Exec
    test_app.show()
    app.exec()