"""Tests for the GitOps development image reference updater."""

from __future__ import annotations

import unittest
from pathlib import Path

from scripts.update_helm_image_refs import update_image_references


class HelmImageReferenceTests(unittest.TestCase):
    def test_updates_all_published_images_and_preserves_other_values(self) -> None:
        values_path = Path("helm/tidewatch/values-dev.yaml")
        values = values_path.read_text(encoding="utf-8")
        commit = "0123456789abcdef0123456789abcdef01234567"

        updated = update_image_references(values, "tidewatchdevacr", commit)

        for image in ("api", "worker", "frontend"):
            with self.subTest(image=image):
                expected_repository = {
                    "api": "tidewatch-api",
                    "worker": "tidewatch-worker",
                    "frontend": "tidewatch-frontend",
                }[image]
                section = updated.split(f"{image}:\n", maxsplit=1)[1]
                self.assertIn(
                    f"repository: tidewatchdevacr.azurecr.io/{expected_repository}",
                    section.splitlines()[1],
                )
                self.assertEqual(section.splitlines()[2].strip(), f"tag: {commit}")

        self.assertIn("waveImuHeightFactor: 0.1", updated)
        self.assertIn("intervalSeconds: 15", updated)
        self.assertIn("enabled: false", updated)
        self.assertEqual(
            update_image_references(updated, "tidewatchdevacr", commit), updated
        )

    def test_rejects_invalid_registry_and_non_immutable_tags(self) -> None:
        values = Path("helm/tidewatch/values-dev.yaml").read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            update_image_references(values, "Tidewatch", "0" * 40)
        with self.assertRaises(ValueError):
            update_image_references(values, "tidewatchdevacr", "dev")

    def test_rejects_missing_image_fields(self) -> None:
        with self.assertRaises(ValueError):
            update_image_references(
                "api:\n  image:\n    repository: old/image\n",
                "tidewatchdevacr",
                "0" * 40,
            )

    def test_rejects_duplicate_image_fields(self) -> None:
        values = Path("helm/tidewatch/values-dev.yaml").read_text(encoding="utf-8")
        duplicated = values.replace(
            "    repository: tidewatch/api\n",
            "    repository: tidewatch/api\n    repository: duplicate/image\n",
        )
        with self.assertRaises(ValueError):
            update_image_references(duplicated, "tidewatchdevacr", "0" * 40)


if __name__ == "__main__":
    unittest.main()
