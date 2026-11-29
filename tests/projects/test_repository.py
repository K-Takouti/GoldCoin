import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

from app.projects.repository import ProjectRepository


class ProjectRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "project.goldcoin"
        self.repo = ProjectRepository()

    def test_nested_arrays_preserve_dtype_shape_and_values(self):
        arrays = [np.arange(30, dtype=np.int16).reshape(5, 6)[:, ::2],
                  np.asfortranarray(np.arange(24).reshape(4, 6)),
                  np.array([1 + 2j, 3 - 4j]), np.empty((0, 2)), np.array(42),
                  np.array(["gold", "silver"])]
        self.repo.save(self.path, {"nested": [{"data": array} for array in arrays], "scalar": np.float64(2)})
        restored = self.repo.load(self.path)
        self.assertEqual(restored["scalar"], 2)
        for original, record in zip(arrays, restored["nested"], strict=True):
            actual = record["data"]
            self.assertEqual(actual.dtype, original.dtype)
            self.assertEqual(actual.shape, original.shape)
            np.testing.assert_array_equal(actual, original)

    def test_large_array_round_trip(self):
        array = np.random.default_rng(42).normal(size=(1000, 1000))
        self.repo.save(self.path, {"data": array})
        np.testing.assert_array_equal(self.repo.load(self.path)["data"], array)

    def test_backup_rotation_and_reduced_retention(self):
        for value in range(5):
            self.repo.save(self.path, {"value": value}, backup_count=3)
        self.assertEqual(self.repo.load(self.path), {"value": 4})
        for number in range(1, 4):
            self.assertEqual(self.repo.load(f"{self.path}.bak{number}"), {"value": 4-number})
        self.repo.save(self.path, {"value": 5}, backup_count=1)
        self.assertEqual(self.repo.load(f"{self.path}.bak1"), {"value": 4})
        self.assertFalse(Path(f"{self.path}.bak2").exists())
        self.assertFalse(Path(f"{self.path}.bak3").exists())

    def test_failed_serialization_preserves_existing_project(self):
        self.repo.save(self.path, {"value": 1})
        before = self.path.read_bytes()
        for invalid in (object(), np.array([object()], dtype=object)):
            with self.subTest(invalid=type(invalid)), self.assertRaises((TypeError, ValueError)):
                self.repo.save(self.path, {"invalid": invalid})
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_backup_retention_treats_project_name_as_literal(self):
        self.path = self.path.with_name("spectrum [Au].goldcoin")
        unrelated = self.path.with_name("spectrum A.goldcoin.bak9")
        unrelated.write_bytes(b"another project's backup")
        for value in range(4):
            self.repo.save(self.path, {"value": value}, backup_count=3)
        self.repo.save(self.path, {"value": 4}, backup_count=1)
        self.assertEqual(self.repo.load(f"{self.path}.bak1"), {"value": 3})
        self.assertFalse(Path(f"{self.path}.bak2").exists())
        self.assertFalse(Path(f"{self.path}.bak3").exists())
        self.assertEqual(unrelated.read_bytes(), b"another project's backup")

    def test_failed_replace_cleans_temporary_file(self):
        self.repo.save(self.path, {"value": 1})
        with patch("app.projects.repository.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.repo.save(self.path, {"value": 2})
        self.assertEqual(self.repo.load(self.path), {"value": 1})
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_future_version_is_rejected_before_loading_arrays(self):
        with ZipFile(self.path, "w") as archive:
            archive.writestr("project.json", json.dumps({"version": 999, "session": {"__array__": "missing.npy"}}))
        with self.assertRaisesRegex(ValueError, "Unsupported project version"):
            self.repo.load(self.path)

    def test_v2_migration_preserves_data_without_inventing_provenance(self):
        snapshot = {"project_path": "original.goldcoin", "state": {
            "bundles": [{"id_bundle": "old", "lines": [{"x": np.array([1., 2.])}]}],
            "extensions": {"unavailable": {"payload": np.array([3., 4.])}},
        }}
        with patch.object(self.repo, "VERSION", 2):
            self.repo.save(self.path, snapshot)
        original = self.path.read_bytes()
        restored = self.repo.load(self.path)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertIsNone(restored["state"]["bundles"][0]["provenance"])
        np.testing.assert_array_equal(restored["state"]["bundles"][0]["lines"][0]["x"], [1., 2.])
        np.testing.assert_array_equal(restored["state"]["extensions"]["unavailable"]["payload"], [3., 4.])
        self.repo.save(self.path, restored)
        with ZipFile(self.path) as archive:
            self.assertEqual(json.loads(archive.read("project.json"))["version"], self.repo.VERSION)

    def test_invalid_versions_are_rejected_before_decoding(self):
        for version in (0, -1, True, 2.0, "2"):
            with self.subTest(version=version):
                with ZipFile(self.path, "w") as archive:
                    archive.writestr("project.json", json.dumps({"version": version, "session": {"__array__": "missing.npy"}}))
                with self.assertRaisesRegex(ValueError, "Unsupported project version"):
                    self.repo.load(self.path)
