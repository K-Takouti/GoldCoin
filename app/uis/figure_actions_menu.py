from PyQt6.QtGui import QActionGroup

from app.config.config_enums import AxisScale
from app.uis.menu_sections import add_menu_section


class FigureActionsMenu:
    def __init__(self, canvas, store):
        self.canvas = canvas
        self.store = store

    def populate(self, menu):
        add_menu_section(menu, "Figure")
        config = self.store.current().figure
        for axis in ("x", "y"):
            submenu = menu.addMenu(f"{axis.upper()} axis scale")
            group = QActionGroup(submenu)
            for scale in AxisScale:
                action = submenu.addAction(scale.value.title())
                action.setCheckable(True)
                action.setChecked(getattr(self.canvas.ax, f"get_{axis}scale")() == scale.value)
                group.addAction(action)
                action.triggered.connect(lambda checked=False, axis=axis, scale=scale: self.update(**{f"default_{axis}_scale": scale}))
        grid = menu.addAction("Show grid")
        grid.setCheckable(True)
        grid.setChecked(config.show_grid)
        grid.triggered.connect(lambda checked: self.update(show_grid=checked))
        fit = menu.addAction("Fit visible data")
        fit.setEnabled(any(self.canvas.manager_lines.iter_visible_lines()))
        fit.triggered.connect(self.canvas.autoscale_to_data)
        selected = menu.addAction("Fit selected lines")
        selected.setEnabled(any(line.id_line in self.canvas.manager_lines.get_selected_line_ids()
                                for line in self.canvas.manager_lines.iter_visible_lines()))
        selected.triggered.connect(self.canvas.fit_selected_lines)

    def update(self, **changes):
        self.store.set_section("figure", self.store.current().figure.updated(**changes))
        self.canvas.set_axis_scales(**{
            axis: changes[f"default_{axis}_scale"].value
            for axis in ("x", "y") if f"default_{axis}_scale" in changes
        })
