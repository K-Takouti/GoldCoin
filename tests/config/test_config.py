import importlib
from dataclasses import FrozenInstanceError
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import tomli_w

from app.config.defaults import default_config
from app.config.errors import ConfigIOError, ConfigMigrationError, ConfigValidationError
from app.config.models.model_app import AppConfig, CURRENT_CONFIG_VERSION
from app.config.repo import TomlConfigRepository
from app.config.store import ConfigStore


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'nested' / 'config.toml'
        self.repo = TomlConfigRepository(self.path)

    def write_raw(self, raw):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(tomli_w.dumps(raw))

    def test_retired_email_is_removed_without_resetting_preferences(self):
        expected = default_config().updated(
            ui=default_config().ui.updated(font_size=15),
            behavior=default_config().behavior.updated(reporting_dsn='https://test@example.com/42', recent_file_limit=7),
        )
        raw = expected.to_dict()
        raw['meta']['version'] = 3
        raw['behavior']['reporting_destination'] = 'retired@example.com'
        self.write_raw(raw)
        original = self.path.read_bytes()
        self.assertEqual(self.repo.load(), expected)
        self.assertNotIn('reporting_destination', self.path.read_text())
        backups = list(self.path.parent.glob('*.bak.*'))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertEqual(self.repo.load(), expected)
        self.assertEqual(len(list(self.path.parent.glob('*.bak.*'))), 1)

    def test_defaults_round_trip(self):
        cfg = self.repo.load()
        self.assertTrue(self.path.exists())
        self.assertEqual(cfg, default_config())
        self.assertEqual(self.repo.load(), cfg)
        self.assertEqual(AppConfig.from_mapping(cfg.to_dict()), cfg)

    def test_customized_groups_round_trip(self):
        raw = {
            'ui': {'theme': 'dark', 'font_size': 15, 'reduce_motion': True},
            'figure': {'default_x_scale': 'log', 'show_legend': True},
            'interaction': {'scroll_zoom_factor': 1.5, 'scroll_zoom_y': False},
            'simulation': {'spline_method': 'cubic', 'gaussian_sample_count': 200},
            'saving': {'autosave_enabled': True, 'autosave_interval_seconds': 60},
            'export': {'figure_format': 'svg', 'data': {'delimiter': ',', 'significant_digits': 12}},
            'paths': {'export_directory': '/tmp/Gold Coin/exports'},
            'behavior': {'log_level': 'debug', 'recent_file_limit': 0},
        }
        cfg = AppConfig.from_mapping(raw)
        self.repo.save(cfg)
        self.assertEqual(self.repo.load(), cfg)
        for section, values in raw.items():
            for key, value in values.items():
                if isinstance(value, dict):
                    for nested_key, nested_value in value.items():
                        self.assertEqual(cfg.to_dict()[section][key][nested_key], nested_value)
                else:
                    self.assertEqual(cfg.to_dict()[section][key], value)

    def test_partial_v2_loads_new_defaults(self):
        self.write_raw({'meta': {'version': 2}, 'ui': {'font_size': 17}, 'export': {'dpi': 450}})
        cfg = self.repo.load()
        self.assertEqual(cfg.ui.font_size, 16)
        self.assertEqual(cfg.export.dpi, 250)
        self.assertEqual(cfg.interaction, default_config().interaction)
        self.assertEqual(cfg.export.data, default_config().export.data)

    def test_v1_migration_preserves_preferences_and_backup(self):
        raw = {'meta': {'version': 1}, 'ui': {'somethingelse': 13, 'theme': 'dark'}, 'figure': {'dpi': 180}}
        self.write_raw(raw)
        original = self.path.read_bytes()
        cfg = self.repo.load()
        self.assertEqual(cfg.ui.theme.value, 'dark')
        self.assertEqual(cfg.figure.dpi, 180)
        self.assertEqual(cfg.meta.version, CURRENT_CONFIG_VERSION)
        self.assertNotIn('somethingelse', cfg.to_dict()['ui'])
        backups = list(self.path.parent.glob('*.bak.*'))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertEqual(self.repo.load(), cfg)

    def test_legacy_flat_migration(self):
        self.write_raw({'font_size': 18, 'dpi': 200, 'custom_setting': 'retained'})
        cfg = self.repo.load()
        self.assertEqual(cfg.ui.font_size, 16)
        self.assertEqual(cfg.figure.dpi, 200)
        self.assertEqual(cfg.extra['custom_setting'], 'retained')
        self.assertEqual(self.repo.load(), cfg)

    def test_future_version_does_not_modify_file(self):
        self.write_raw({'meta': {'version': 999}})
        before = self.path.read_bytes()
        with self.assertRaises(ConfigMigrationError):
            self.repo.load()
        self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_migration_does_not_modify_file(self):
        self.write_raw({'meta': {'version': 1}, 'figure': {'dpi': 0}})
        before = self.path.read_bytes()
        with self.assertRaises(ConfigValidationError):
            self.repo.load()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob('*.bak.*')), [])

    def test_invalid_fields_rejected(self):
        invalid = [
            {'ui': {'font_size': True}}, {'ui': {'theme': 'unknown'}},
            {'figure': {'dpi': '120'}}, {'figure': {'default_x_scale': 'symlog'}},
            {'interaction': {'scroll_zoom_factor': 1}},
            {'interaction': {'line_pick_radius_px': 0}},
            {'simulation': {'spline_points': 1}},
            {'saving': {'autosave_enabled': 'yes'}},
            {'saving': {'autosave_interval_seconds': 0}},
            {'export': {'data': {'significant_digits': 0}}},
            {'export': {'data': 'csv'}}, {'paths': {'export_directory': 42}},
            {'behavior': {'log_level': 'verbose'}}, {'behavior': {'recent_file_limit': -1}},
            {'figure': {'unknown_key': 1}}, {'unknown_section': {}},
        ]
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(ConfigValidationError):
                AppConfig.from_mapping(raw)

    def test_extras_round_trip(self):
        cfg = AppConfig.from_mapping({'_extra': {'plugin': {'enabled': True}}, 'ui': {'_extra': {'accent': 'blue'}}})
        self.repo.save(cfg)
        self.assertEqual(self.repo.load(), cfg)

    def test_unrepresented_extras_are_not_silently_lost(self):
        with self.assertRaises(ConfigValidationError):
            AppConfig.from_mapping({'saving': {'_extra': {'custom': 'value'}}})

    def test_immutable_update_preserves_other_sections(self):
        cfg = default_config()
        updated = cfg.updated(ui=cfg.ui.updated(font_size=16))
        self.assertEqual(cfg.ui.font_size, 11)
        self.assertEqual(updated.ui.font_size, 16)
        self.assertIs(cfg.export, updated.export)
        with self.assertRaises(FrozenInstanceError):
            cfg.ui.font_size = 16

    def test_store_persists_before_publishing(self):
        store = ConfigStore(self.repo)
        original = store.bootstrap()
        observed = []
        store.configChanged.connect(lambda cfg: observed.append((cfg, self.repo.load())))
        section = original.saving.updated(autosave_enabled=True)
        updated = store.set_section('saving', section)
        self.assertEqual(observed, [(updated, updated)])
        self.assertEqual(store.current(), updated)
        store.set_section('saving', section)
        self.assertEqual(len(observed), 1)

    def test_failed_save_preserves_disk_and_store(self):
        store = ConfigStore(self.repo)
        original = store.bootstrap()
        before = self.path.read_bytes()
        changed, failed = [], []
        store.configChanged.connect(changed.append)
        store.saveFailed.connect(lambda message, error: failed.append(error))
        with patch('app.config.repo.os.replace', side_effect=OSError('write failed')):
            with self.assertRaises(ConfigIOError):
                store.set_section('ui', original.ui.updated(font_size=16))
        self.assertEqual(store.current(), original)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(changed, [])
        self.assertEqual(len(failed), 1)
        self.assertEqual(list(self.path.parent.glob('*.tmp')), [])

    def test_settings_dialog_preserves_unexposed_preferences(self):
        from PyQt6.QtWidgets import QApplication
        from app.uis.dialogs.settings_dialog import SettingsDialog

        app = QApplication.instance() or QApplication([])
        cfg = AppConfig.from_mapping({
            'ui': {'reduce_motion': True},
            'saving': {'autosave_enabled': True},
            'export': {'data': {'delimiter': ','}},
        })
        dialog = SettingsDialog(cfg)
        dialog.fontSizeSpinBox.setValue(16)
        updated = dialog.result_config()
        self.assertEqual(updated.ui.font_size, 16)
        self.assertTrue(updated.ui.reduce_motion)
        self.assertEqual(updated.saving, cfg.saving)
        self.assertEqual(updated.export, cfg.export)
        dialog.close()
        app.processEvents()

    def test_existing_consumers_import(self):
        for module in ['app.models.plot', 'app.controllers.controller_config',
                       'app.controllers.controller_fig', 'app.controllers.theme_manager',
                       'app.simulations.manager_simulations']:
            with self.subTest(module=module):
                importlib.import_module(module)


if __name__ == '__main__':
    unittest.main()
