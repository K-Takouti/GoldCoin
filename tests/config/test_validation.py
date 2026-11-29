import unittest

from app.config.errors import ConfigValidationError
from app.config.models.model_app import AppConfig


class ValidationTests(unittest.TestCase):
    def test_nonfinite_numbers_are_rejected(self):
        for section, name in (("interaction", "scroll_zoom_factor"),
                              ("interaction", "line_pick_radius_px"),
                              ("interaction", "autoscale_margin"),
                              ("figure", "tick_label_size")):
            for value in (float("nan"), float("inf"), -float("inf")):
                with self.subTest(section=section, name=name, value=value):
                    with self.assertRaises(ConfigValidationError):
                        AppConfig.from_mapping({section: {name: value}})

    def test_updates_use_the_same_validation_as_loading(self):
        config = AppConfig()
        for section, changes in ((config.ui, {"font_size": True}),
                                 (config.saving, {"autosave_enabled": "yes"}),
                                 (config.interaction, {"scroll_zoom_factor": float("nan")})):
            with self.subTest(changes=changes), self.assertRaises(ConfigValidationError):
                section.updated(**changes)

    def test_line_styles_must_be_a_mapping(self):
        for value in ([], "invalid", 1):
            with self.subTest(value=value), self.assertRaises(ConfigValidationError):
                AppConfig.from_mapping({"simulation": {"line_styles": value}})

    def test_nested_configuration_cannot_mutate_without_publishing(self):
        raw = {"simulation": {"line_styles": {"mie": {"line": {"color": "red"}, "error": {}}}},
               "_extra": {"plugin": {"values": [1, 2]}}}
        config = AppConfig.from_mapping(raw)
        raw["simulation"]["line_styles"]["mie"]["line"]["color"] = "blue"
        self.assertEqual(config.simulation.line_styles["mie"]["line"]["color"], "red")
        with self.assertRaises(TypeError):
            config.simulation.line_styles["mie"]["line"]["color"] = "blue"
        with self.assertRaises(TypeError):
            config.extra["plugin"]["values"][0] = 3
        exported = config.to_dict()
        exported["_extra"]["plugin"]["values"][0] = 9
        self.assertEqual(config.extra["plugin"]["values"][0], 1)
        self.assertEqual(AppConfig.from_mapping(config.to_dict()), config)

    def test_direct_construction_and_updates_freeze_mappings(self):
        from app.config.models.model_simulation import SimulationConfig
        source = {"mie": {"line": {"color": "red"}}}
        config = SimulationConfig(line_styles=source)
        updated = config.updated(line_styles=source)
        source["mie"]["line"]["color"] = "blue"
        self.assertEqual(config.line_styles["mie"]["line"]["color"], "red")
        self.assertEqual(updated, config)
