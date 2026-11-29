from PyQt6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout
import importlib
import inspect
import pkgutil

from app.config.paths import resource_path


def get_path_icon(icon_name: str):  
    from app.resources.manager_resources import ResourceManager
    return ResourceManager.icon_path(icon_name)

def get_style(name: str) -> str:
    path_from_root = f'app/resources/styles/{name}.qss'
    path = resource_path(path_from_root)
    return path.read_text(encoding="utf-8")


################################################################
#                         discover                             #
################################################################

def discover_subclasses(package_name: str, base_class: type , check_attr : str) -> dict[str, type]:
    """
    Find subclasses of `base_class` inside a package.
    Only classes with a truthy `check_attr` are included.

    Args:
        package_name: Package to scan.
        base_class: Required parent class.
        check_attr: Attribute name that must be truthy.

    Returns:
        Dict mapping class names to class objects.
    """
    package = importlib.import_module(package_name)
    found: dict[str, type] = {}
    already_checked = set()

    for module_info in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        module_name = module_info.name
        module = importlib.import_module(module_name)

        for _, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, base_class) and obj is not base_class:
                if obj.__name__ not in already_checked:
                    already_checked.add(obj.__name__)
                    if getattr(obj, check_attr, None):
                        found[obj.__name__] = obj
    return found

################################################################
#                             Error                            #
################################################################
def show_error_popup(error_message):
    popup = QDialog()
    popup.setWindowTitle("Error")
    popup.setMinimumSize(300, 150)
    layout = QVBoxLayout()
    label = QLabel(error_message)               # Create a label for the error message
    label.setWordWrap(True)                     # Ensure the text wraps if it's long
    close_button = QPushButton("Close")         # Create a close button
    close_button.clicked.connect(popup.close)   # Connect close action
    layout.addWidget(label)                     # Add widgets to the layout
    layout.addWidget(close_button)
    popup.setLayout(layout)                     # Set the layout to the popup dialog
    popup.exec()                                # Show the popup
