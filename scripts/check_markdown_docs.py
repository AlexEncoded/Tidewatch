"""Validate local Markdown links and paired English/Spanish selectors."""

from __future__ import annotations

import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit


LINK_PATTERN = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)]*)\)")
INLINE_CODE_PATTERN = re.compile(r"(`+).*?\1")
HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
EXPLICIT_HEADING_ID_PATTERN = re.compile(r"\s*\{#([^}]+)}\s*$")
HTML_ANCHOR_PATTERN = re.compile(
    r"<(?:[a-zA-Z][^>]*\s)?(?:id|name)=[\"']([^\"']+)[\"']",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MarkdownLink:
    label: str
    target: str
    line: int


def _without_code(text: str) -> str:
    """Remove fenced and inline code so examples are not treated as links."""
    output: list[str] = []
    fence_character: str | None = None
    fence_length = 0

    for line in text.splitlines():
        fence = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            marker = fence.group(1)
            if fence_character is None:
                fence_character = marker[0]
                fence_length = len(marker)
            elif marker[0] == fence_character and len(marker) >= fence_length:
                fence_character = None
                fence_length = 0
            continue
        if fence_character is not None:
            continue
        output.append(INLINE_CODE_PATTERN.sub("", line))

    return "\n".join(output)


def _links(text: str) -> list[MarkdownLink]:
    visible_text = _without_code(text)
    links: list[MarkdownLink] = []
    for match in LINK_PATTERN.finditer(visible_text):
        raw_target = match.group(2).strip()
        if raw_target.startswith("<") and ">" in raw_target:
            target = raw_target[1 : raw_target.index(">")]
        else:
            target = raw_target.split(maxsplit=1)[0] if raw_target else ""
        if target:
            links.append(
                MarkdownLink(
                    label=match.group(1).strip(),
                    target=target,
                    line=visible_text.count("\n", 0, match.start()) + 1,
                )
            )
    return links


def _slug(heading: str) -> str:
    heading = HTML_TAG_PATTERN.sub("", heading)
    heading = re.sub(r"`([^`]*)`", r"\1", heading)
    heading = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", heading)
    heading = EXPLICIT_HEADING_ID_PATTERN.sub("", heading).strip().lower()
    cleaned = "".join(
        character
        for character in heading
        if character == "-"
        or not unicodedata.category(character).startswith(("P", "S"))
    )
    return re.sub(r"\s+", "-", cleaned).strip("-")


def _anchors(path: Path) -> set[str]:
    text = _without_code(path.read_text(encoding="utf-8"))
    anchors = set(HTML_ANCHOR_PATTERN.findall(text))
    seen: dict[str, int] = {}
    for match in re.finditer(r"^#{1,6}\s+(.+?)\s*#*\s*$", text, re.MULTILINE):
        heading = match.group(1)
        explicit = EXPLICIT_HEADING_ID_PATTERN.search(heading)
        slug = explicit.group(1) if explicit else _slug(heading)
        duplicate_number = seen.get(slug, 0)
        seen[slug] = duplicate_number + 1
        anchors.add(slug if duplicate_number == 0 else f"{slug}-{duplicate_number}")
    return anchors


def _markdown_target(path: Path) -> Path | None:
    if path.is_dir():
        for name in ("README.md", "index.md"):
            candidate = path / name
            if candidate.is_file():
                return candidate
        return None
    if path.suffix.lower() in {".md", ".html", ".htm"} and path.is_file():
        return path
    return None


def _expected_language_pair(path: Path) -> tuple[Path, Path] | None:
    if path.name.endswith(".es.md"):
        english = path.with_name(path.name[: -len(".es.md")] + ".md")
        spanish = path
    else:
        spanish = path.with_name(f"{path.stem}.es.md")
        if not spanish.is_file():
            return None
        english = path
    if english.is_file() and spanish.is_file():
        return english, spanish
    return None


def _target_path(source: Path, target: str) -> tuple[Path, str]:
    parsed = urlsplit(target)
    destination = unquote(parsed.path)
    fragment = unquote(parsed.fragment)
    path = (source.parent / destination).resolve() if destination else source.resolve()
    return path, fragment


def validate_documentation(root: Path) -> list[str]:
    """Return validation errors for public Markdown in ``root``."""
    errors: list[str] = []
    excluded_directories = {".git", ".venv", "node_modules", "PLANNING"}
    markdown_files = sorted(
        path
        for path in root.rglob("*.md")
        if not excluded_directories.intersection(path.relative_to(root).parts)
    )

    for source in markdown_files:
        relative_source = source.relative_to(root).as_posix()
        text = source.read_text(encoding="utf-8")
        links = _links(text)

        for link in links:
            parsed = urlsplit(link.target)
            if parsed.scheme or link.target.startswith("//"):
                continue
            destination, fragment = _target_path(source, link.target)
            relative_destination = destination.relative_to(root).as_posix() if destination.is_relative_to(root) else str(destination)
            if not destination.exists():
                errors.append(
                    f"{relative_source}:{link.line}: missing local target {link.target}"
                )
                continue
            if fragment:
                anchor_file = _markdown_target(destination)
                if anchor_file is not None and fragment not in _anchors(anchor_file):
                    errors.append(
                        f"{relative_source}:{link.line}: missing anchor "
                        f"{link.target} in {relative_destination}"
                    )

        pair = _expected_language_pair(source)
        if pair is None:
            continue
        english, spanish = pair
        expected_targets = {
            "english": english.resolve(),
            "español": spanish.resolve(),
        }
        selector = [link for link in links if link.line <= 12]
        found: dict[str, Path] = {}
        for link in selector:
            language = link.label.strip().lower()
            if language in expected_targets:
                target_path, _ = _target_path(source, link.target)
                found[language] = target_path

        for language, expected in expected_targets.items():
            if found.get(language) != expected:
                errors.append(
                    f"{relative_source}: add a top-of-file {language} selector "
                    f"to {expected.relative_to(root).as_posix()}"
                )

    return errors


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    errors = validate_documentation(root)
    if errors:
        print("Markdown documentation checks failed:", file=sys.stderr)
        print("\n".join(f"- {error}" for error in errors), file=sys.stderr)
        return 1
    print("Markdown local links and language selectors are valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
