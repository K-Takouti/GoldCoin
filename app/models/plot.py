# --- Extern
from dataclasses import dataclass, field
from typing import Callable, ClassVar, Dict, List, Tuple, Optional

from matplotlib.lines import Line2D
from scipy.interpolate import CubicSpline, interp1d

# --- Intern
from app.models.simulation import Parameter
from app.models.line_segments import LineSegments
from app.models.uncertainty import EnsembleSpread
from app.config.models.model_app import FigureConfig, SimulationConfig
from app.utils.utils_const import SimulationTag, StyleTarget


class CurveLimitError(ValueError):
    pass


def x_unit_label(units):
    units = list(dict.fromkeys(units))
    if not units:
        return "nm"
    return units[0] if len(units) == 1 else "Mixed x units: " + ", ".join(units)


# ------------------------------------------- Model Figure
@dataclass(frozen=False, slots=True, kw_only=True)
class ModelFigStyle:
    # --- Color
    foreground_color: str = "#273343"
    font_family: str = "sans-serif"
    axis_labelsize: float = 10.0
    axis_label_padding: float = 8.0
    title_padding: float = 10.0
    selection_color: str = "#286DAE"

    # --- Figure
    facecolor: str = "none"
    frameon: bool = False
    layout: str = "fixed"
    dpi: int = FigureConfig().dpi
    title: str = ""
    title_size: int = 11
    left_padding: int = 76
    right_padding: int = 32
    bottom_padding: int = 44
    top_padding: int = 42
    minimum_width: int = 420
    minimum_height: int = 280

    # --- Axes
    axes_patch_visible: bool = False
    axes_facecolor: str = "#FFFFFF"
    x_scale: str = "linear"
    y_scale: str = "linear"

    # --- Grid
    grid_visible: bool = True
    grid_which: str = "major"
    grid_linestyle: str = "-"
    grid_linewidth: float = 0.5
    grid_alpha: float = 0.55
    grid_color: str = "#C9D1DC"

    # --- Spines
    spine_linewidth: float = 0.8
    spine_zorder: float = 10.0
    spine_color: str = "#637186"

    # --- Ticks
    tick_axis: str = "both"
    tick_direction: str = "in"
    tick_labelsize: float = 9.0
    tick_zorder: float = 9.0
    scientific_lower_limit: int = -3
    scientific_upper_limit: int = 4
    label_padding: float = 6.0
    offset_text_size: int = 8

    major_tick_length: float = 4.0
    major_tick_width: float = 0.8
    minor_tick_length: float = 2.0
    minor_tick_width: float = 0.6
    minor_ticks_visible: bool = True

    xmajor_nbins: int = 7
    ymajor_nbins: int = 6
    major_prune: Optional[str] = "both"

    # --- Label (position in axes coordinates)
    label_text: str = "nm"
    label_position: Tuple[float, float] = (0.99, 0.015)
    label_ha: str = "right"
    label_va: str = "bottom"
    label_fontsize: float = 9.0
    label_fontweight: str = "normal"
    label_clip_on: bool = False


    
# ------------------------------------------- Line Style TODO Marker Hovered
@dataclass(frozen=False, slots=True, kw_only=True)
class ModelLineStyle:
    """Matplotlib-compatible kwargs for mlines.Line2D"""
    color       : str   = "#145a96"     # TODO ColorType ? 
    linestyle   : str   = "-"             # TODO linestyle 
    linewidth   : float = FigureConfig().line_width 
    zorder      : int   = 5
    marker      : str   = "o"
    markersize  : int   = 8               # TODO float
    alpha       : float = 1.0

    show_line: bool = True
    show_markers: bool = False
    show_errors: bool = False

    # --- Class-level Attributes
    selected_line_style   : ClassVar[dict[str, object]] = (0,(14,2,14,2))
    selected_marker_style : ClassVar[dict[str, object]] = {"fillstyle":"none"}
    hovered_line_factor   :  ClassVar[float]            = 1.5

    line_names            : ClassVar[Dict[str, str]] = {
        '-':  'Solid'   ,
        '--': 'Dashed'  ,
        '-.': 'Dash-dot',
        ':' : 'Dotted'
    }

    marker_names          : ClassVar[Dict[str, str]] = {
        'o': 'Circle',
        's': 'Square',
        '*': 'Star',
        'x': 'X',
        '+': 'Plus',
        'd': 'Diamond',
        '^': 'Triangle Up',
        'v': 'Triangle Down'
    }

    # --- Line 
    def mpl_line_style(self) -> dict:
        return {
            "color"     : self.color,
            "linestyle" : self.linestyle if self.show_line else "None",
            "linewidth" : self.linewidth,
            "zorder"    : self.zorder ,
            "alpha"     : self.alpha,
        }

    def mpl_line_hovered_style(self)  -> dict:
        return {
            "color"     : self.color,
            "linestyle" : self.linestyle if self.show_line else "None",
            "linewidth" : self.linewidth * self.hovered_line_factor,
            "zorder"    : self.zorder + 1,
            "alpha"     : self.alpha,
        }

    def mpl_line_selected_style(self)  -> dict:
        return {
            "color"     : self.color,
            "linestyle" : self.selected_line_style,
            "linewidth" : self.linewidth,
            "zorder"    : self.zorder + 1,
            "alpha"     : self.alpha,
        }

    def mpl_marker_style(self) -> dict:
        return {
            "linestyle": "",
            "marker"    : self.marker if self.show_markers else "None",
            "markersize": self.markersize,
            "zorder"    : self.zorder,
            "alpha"     : self.alpha,
            "markerfacecolor"   : self.color,
            "markeredgecolor"   : self.color,
            "fillstyle"         : "full",
        }

    def mpl_line_and_marker_style(self) -> dict:
        return {
            **self.mpl_marker_style(),
            **self.mpl_line_style(),
        }

    def mpl_style(self, target: StyleTarget = StyleTarget.BOTH) -> dict:
        if target is StyleTarget.LINE:
            return self.mpl_line_style()
        if target is StyleTarget.MARKER:
            return self.mpl_marker_style()
        return self.mpl_line_and_marker_style()

    def mpl_line_hovered_overlay(self) -> dict:
        return {
            "linewidth": self.linewidth * self.hovered_line_factor,
            "zorder": self.zorder + 1,
        }

    def mpl_line_selected_overlay(self) -> dict:
        return {
            "linewidth": self.linewidth + 2.0,
            "alpha": 1.0,
            "zorder": self.zorder + 2,
        }


# ------------------------------------------- Error Bars
@dataclass(frozen=False, slots=True, kw_only=True)
class ModelErrorBarStyle:
    """Matplotlib-compatible kwargs for Axes.errorbar()"""

    ecolor      : str    = "#145a96"
    elinewidth  : float  = 1.0
    capsize     : float  = 4.0
    capthick    : float  = 1.0

    # limit arrows (per Matplotlib)
    lolims      : bool = False
    uplims      : bool = False
    xlolims     : bool = False
    xuplims     : bool = False

    alpha       : float = 1.0
    zorder      : int = 5
    label       : Optional[str] = None


# ------------------------------------------- Splines
@dataclass(frozen=False, slots=True, kw_only=True)
class ModelSpline:
    name    : str   = SimulationConfig().spline_method
    num_pts : int   = SimulationConfig().spline_points

    # --- Class-level Attributes
    spline_map: ClassVar[Dict[str, Callable]] = {
        "linear"    : lambda x, y: interp1d(x, y, kind='linear'),
        "cubic"     : lambda x, y: CubicSpline(x, y, bc_type='natural')
    }

    # Validation
    def __post_init__(self):
        if self.name not in self.spline_map:
            object.__setattr__(self, 'name', SimulationConfig().spline_method)
        if self.num_pts <= 1:
            object.__setattr__(self, 'num_pts', SimulationConfig().spline_points)

    def get_spline(self, x, y):
        return self.spline_map[self.name](x, y)


# ------------------------------------------- Model Line
@dataclass(frozen=False, slots=True, kw_only=True)
class ModelLine:
    '''Holds all information about a line to be plotted'''
    id_line     :   Optional[str]       = None      # The Line has a specific Line ID 
    id_bundle   :   Optional[str]       = None      # We Keep track of the Bundle ID that this Line Id belongs to (to reverse search later)

    line        :   Line2D              = None
    parameters  :   Dict                = None      # {paramater_1 : value 1 , parameter_2 : values 2}

    linestyle   :   Optional[ModelLineStyle]        = None
    errorstyle  :   Optional[ModelErrorBarStyle]    = None
    spline      :   Optional[ModelSpline]           = None
    source_line_id: Optional[str] = None
    fit_id: Optional[str] = None
    extension_key: Optional[str] = None
    x_unit: str = "nm"
    segments: Optional[LineSegments] = None
    uncertainty: Optional[EnsembleSpread] = None
    errorbars: object = field(default=None, repr=False)


# TODO in line style and errorstyle implement matpotlib compatible dictionaries that you an api here 
# TODO we could actually also already take care of settings the lines style in here 


# ------------------------------------------- Model Line Bundle
@dataclass(frozen=False, slots=True, kw_only=True)
class ModelLineBundle:
    id_bundle   : Optional[str]     = None
    tag         : SimulationTag     = None # Example "Experimental" , "Literature"
    model       : str               = None # Example "Mie", ...
    model_lines : List[ModelLine]   = field(default_factory=list) # creates a separate list per instance
    parameters  : List[Parameter]   = field(default_factory=list)
    provenance: dict | None = None

    #  ---- Properties
    @property
    def is_empty(self) -> bool:
        return not self.model_lines

    #  ---- Adding
    def add_model_line(self, model_line: ModelLine) -> None:
        """ Append a ModelLine to the end of this bundle """
        self.model_lines.append(model_line)
        model_line.id_bundle = self.id_bundle

    def add_model_lines(self,  model_lines: List[ModelLine] ):
        for model_line in model_lines:
            self.add_model_line(model_line)

    #  ---- Getting     
    def get_model_line(self, id_line: str) -> Tuple[int, ModelLine]:
        for idx, ml in enumerate(self.model_lines):
            if ml.id_line == id_line:
                return idx, ml
        raise LookupError(f"Line with id '{id_line}' not found in bundle")

    #  ---- Removing
    def remove_model_line(self, line_id) -> None:
        """Remove a line from this bundle and refresh shifted indices."""
        idx , _ = self.get_model_line(line_id)
        model_line = self.model_lines.pop(idx)
        model_line.id_bundle = None


# ------------------------------------------- Model Scroll Zoom
@dataclass(frozen=False, slots=True, kw_only=True)
class ModelScrollZoom:
    scale_factor: float = 1.18
    zoom_x: bool = True
    zoom_y: bool = True
    minimum_transformed_span: float = 1e-12
