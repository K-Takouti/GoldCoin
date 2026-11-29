from dataclasses import asdict

import numpy as np
from matplotlib.lines import Line2D

from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle, ModelErrorBarStyle, ModelSpline
from app.models.simulation import Parameter
from app.models.line_segments import LineSegments
from app.models.uncertainty import EnsembleSpread
from app.utils.utils_const import SimulationTag


def serialize_bundles(bundles):
    serialized = []
    for bundle in bundles:
        lines = []
        for model in bundle.model_lines:
            line = model.line
            lines.append({
                "id_line": model.id_line, "parameters": model.parameters,
                "source_line_id": model.source_line_id, "fit_id": model.fit_id,
                "extension_key": model.extension_key,
                "x_unit": model.x_unit,
                "segments": asdict(model.segments) if model.segments else None,
                "uncertainty": asdict(model.uncertainty) if model.uncertainty else None,
                "linestyle": asdict(model.linestyle),
                "errorstyle": asdict(model.errorstyle) if model.errorstyle else None,
                "spline": asdict(model.spline) if model.spline else None,
                "x": np.asarray(line.get_xdata()), "y": np.asarray(line.get_ydata()),
                "artist": {"visible": line.get_visible(), "label": line.get_label(),
                           "antialiased": line.get_antialiased(), "marker": line.get_marker(),
                           "markersize": line.get_markersize(), "drawstyle": line.get_drawstyle()},
            })
        serialized.append({"id_bundle": bundle.id_bundle, "tag": bundle.tag.value,
                        "model": bundle.model, "parameters": [asdict(p) for p in bundle.parameters],
                        "lines": lines, "provenance": bundle.provenance})
    return serialized


def deserialize_bundles(records):
    bundles = []
    for data in records:
        bundle = ModelLineBundle(id_bundle=data["id_bundle"], tag=SimulationTag(data["tag"]),
                                 model=data["model"], parameters=[Parameter(**p) for p in data["parameters"]],
                                 provenance=data.get("provenance"))
        for data_line in data["lines"]:
            data_line = dict(data_line)
            if "x_unit" not in data_line and "Frequency units" in (data_line.get("parameters") or {}):
                data_line["x_unit"] = data_line["parameters"]["Frequency units"]
            style = ModelLineStyle(**data_line.pop("linestyle"))
            segments = data_line.pop("segments", None)
            line = Line2D(data_line.pop("x"), data_line.pop("y"), **style.mpl_line_style(),
                          **data_line.pop("artist"))
            line.get_xydata()
            if segments is not None:
                segments = LineSegments(**segments)
                line.set_data(*segments.points().T)
            uncertainty = data_line.pop("uncertainty", None)
            if uncertainty is not None:
                uncertainty = EnsembleSpread(**uncertainty)
            error = data_line.pop("errorstyle")
            spline = data_line.pop("spline")
            bundle.add_model_line(ModelLine(**data_line, line=line, linestyle=style, segments=segments, uncertainty=uncertainty,
                errorstyle=ModelErrorBarStyle(**error) if error else None,
                spline=ModelSpline(**spline) if spline else None))
        bundles.append(bundle)
    lines = {line.id_line: line for bundle in bundles for line in bundle.model_lines}
    if len(lines) != sum(len(b.model_lines) for b in bundles) or len({b.id_bundle for b in bundles}) != len(bundles):
        raise ValueError("Duplicate project identifiers.")
    return bundles, lines
