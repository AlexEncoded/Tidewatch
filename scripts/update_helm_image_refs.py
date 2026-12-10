"""Update development Helm image references after publishing an immutable build."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


IMAGE_REPOSITORIES = {
    "api": "tidewatch-api",
    "worker": "tidewatch-worker",
    "frontend": "tidewatch-frontend",
}
REGISTRY_NAME = re.compile(r"^[a-z0-9]{5,50}$")
IMAGE_TAG = re.compile(r"^[0-9a-f]{40}$")


def update_image_references(
    values: str, registry_name: str, image_tag: str
) -> str:
    """Point each dev workload at its immutable image in the selected ACR."""
    if not REGISTRY_NAME.fullmatch(registry_name):
        raise ValueError("ACR name must contain 5-50 lowercase letters or digits")
    if not IMAGE_TAG.fullmatch(image_tag):
        raise ValueError("Image tag must be a full lowercase Git commit SHA")

    lines = values.splitlines(keepends=True)
    current_section: str | None = None
    in_image_block = False
    update_counts: dict[tuple[str, str], int] = {}

    for index, line in enumerate(lines):
        content = line.rstrip("\r\n")
        section_match = re.fullmatch(r"([a-z][a-z0-9_-]*):\s*", content)
        if section_match:
            current_section = section_match.group(1)
            in_image_block = False
            continue

        if current_section not in IMAGE_REPOSITORIES:
            continue
        if content == "  image:":
            in_image_block = True
            continue
        if (
            in_image_block
            and content.startswith("  ")
            and not content.startswith("    ")
        ):
            in_image_block = False
        if not in_image_block:
            continue

        repository_match = re.fullmatch(
            r"(    repository:)\s*.*", content
        )
        tag_match = re.fullmatch(r"(    tag:)\s*.*", content)
        ending = (
            "\r\n"
            if line.endswith("\r\n")
            else "\n"
            if line.endswith("\n")
            else ""
        )
        if repository_match:
            repository = (
                f"{registry_name}.azurecr.io/"
                f"{IMAGE_REPOSITORIES[current_section]}"
            )
            lines[index] = f"{repository_match.group(1)} {repository}{ending}"
            key = (current_section, "repository")
            update_counts[key] = update_counts.get(key, 0) + 1
        elif tag_match:
            lines[index] = f"{tag_match.group(1)} {image_tag}{ending}"
            key = (current_section, "tag")
            update_counts[key] = update_counts.get(key, 0) + 1

    expected = {
        (section, field)
        for section in IMAGE_REPOSITORIES
        for field in ("repository", "tag")
    }
    invalid = {
        key: count for key, count in update_counts.items() if count != 1
    }
    missing = sorted(expected - update_counts.keys())
    if missing or invalid:
        raise ValueError(
            "Helm values image fields must occur exactly once; "
            f"missing={missing}, duplicated={invalid}"
        )
    return "".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-name", required=True)
    parser.add_argument("--image-tag", required=True)
    parser.add_argument(
        "--values-file",
        type=Path,
        default=Path("helm/tidewatch/values-dev.yaml"),
    )
    args = parser.parse_args()

    values = args.values_file.read_text(encoding="utf-8")
    updated = update_image_references(values, args.registry_name, args.image_tag)
    args.values_file.write_text(updated, encoding="utf-8", newline="")


if __name__ == "__main__":
    main()
