"""Tests for the repository Markdown documentation checker."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.check_markdown_docs import _anchors, validate_documentation


class MarkdownDocumentationTests(unittest.TestCase):
    def test_valid_local_links_and_language_selectors_pass(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "README.md").write_text(
                "# Tidewatch\n\n"
                "[English](README.md) | [Español](README.es.md)\n\n"
                "[Guide](guide.md#overview)\n",
                encoding="utf-8",
            )
            (root / "README.es.md").write_text(
                "# Tidewatch\n\n"
                "[English](README.md) | [Español](README.es.md)\n",
                encoding="utf-8",
            )
            (root / "guide.md").write_text(
                "# Guide\n\n## Overview\n",
                encoding="utf-8",
            )

            self.assertEqual(validate_documentation(root), [])

    def test_missing_local_target_and_anchor_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "README.md").write_text(
                "# Tidewatch\n\n"
                "[English](README.md) | [Español](README.es.md)\n\n"
                "[Missing](missing.md)\n"
                "[Bad anchor](guide.md#absent)\n",
                encoding="utf-8",
            )
            (root / "README.es.md").write_text(
                "# Tidewatch\n\n"
                "[English](README.md) | [Español](README.es.md)\n",
                encoding="utf-8",
            )
            (root / "guide.md").write_text("## Present\n", encoding="utf-8")

            errors = validate_documentation(root)

            self.assertTrue(any("missing local target missing.md" in e for e in errors))
            self.assertTrue(any("missing anchor guide.md#absent" in e for e in errors))

    def test_private_planning_files_are_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            planning = root / "PLANNING"
            planning.mkdir()
            (planning / "private.md").write_text(
                "[internal](missing-private.md)\n", encoding="utf-8"
            )

            self.assertEqual(validate_documentation(root), [])

    def test_github_heading_anchors_support_duplicates_and_unicode(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            markdown = Path(temporary_directory) / "guide.md"
            markdown.write_text(
                "## Ocean\n## Ocean\n## Día y noche\n", encoding="utf-8"
            )

            self.assertEqual(
                _anchors(markdown), {"ocean", "ocean-1", "día-y-noche"}
            )


if __name__ == "__main__":
    unittest.main()
