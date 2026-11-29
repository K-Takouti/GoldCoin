from copy import deepcopy
import unittest

import numpy as np
from matplotlib.lines import Line2D

from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle, ModelSpline, ModelErrorBarStyle
from app.models.simulation import Parameter
from app.projects.curves import serialize_bundles, deserialize_bundles
from app.utils.utils_const import SimulationTag


class CurveSerializationTests(unittest.TestCase):
    def bundle(self):
        style = ModelLineStyle(color="red", linewidth=2)
        line = Line2D([1, 2, 3], [4, 5, 6], visible=False, marker="o", label="Measured", **style.mpl_line_style())
        bundle = ModelLineBundle(id_bundle="bundle", tag=SimulationTag.EXPERIMENTAL,
                                 model="example", parameters=[Parameter("radius", "Radius", 10)])
        bundle.add_model_line(ModelLine(id_line="curve", line=line, parameters={"Radius": np.array([10])},
                                       linestyle=style, errorstyle=ModelErrorBarStyle(), spline=ModelSpline(),
                                       source_line_id="source", fit_id="fit", extension_key="analysis"))
        return bundle

    def test_round_trip_preserves_curve_appearance_and_provenance(self):
        original = self.bundle()
        bundles, lines = deserialize_bundles(serialize_bundles([original]))
        restored = lines["curve"]
        self.assertIs(bundles[0].model_lines[0], restored)
        self.assertEqual(bundles[0].parameters, original.parameters)
        self.assertEqual(restored.id_bundle, "bundle")
        self.assertEqual(restored.source_line_id, "source")
        self.assertEqual(restored.fit_id, "fit")
        self.assertEqual(restored.extension_key, "analysis")
        self.assertFalse(restored.line.get_visible())
        self.assertEqual(restored.line.get_marker(), "o")
        self.assertEqual(restored.line.get_label(), "Measured")
        self.assertEqual(restored.linestyle, original.model_lines[0].linestyle)
        np.testing.assert_array_equal(restored.line.get_xydata(), original.model_lines[0].line.get_xydata())

    def test_duplicate_bundle_and_line_identifiers_are_rejected(self):
        record = serialize_bundles([self.bundle()])[0]
        for duplicate_bundle in (True, False):
            second = deepcopy(record)
            if duplicate_bundle:
                second["lines"][0]["id_line"] = "other"
            else:
                second["id_bundle"] = "other"
            with self.subTest(duplicate_bundle=duplicate_bundle), self.assertRaisesRegex(ValueError, "Duplicate"):
                deserialize_bundles([record, second])

    def test_deserialization_does_not_consume_saved_records(self):
        records = serialize_bundles([self.bundle()])
        first, _ = deserialize_bundles(records)
        second, _ = deserialize_bundles(records)
        self.assertIsNot(first[0].model_lines[0].line, second[0].model_lines[0].line)
        self.assertIn("artist", records[0]["lines"][0])
        self.assertIn("x", records[0]["lines"][0])

    def test_mismatched_curve_coordinates_fail_before_restore(self):
        records = serialize_bundles([self.bundle()])
        records[0]["lines"][0]["y"] = [1, 2]
        with self.assertRaises(ValueError):
            deserialize_bundles(records)
