from __future__ import annotations

import re
from typing import Any

from synology_photos_ai.config import Settings

_SKIP_PERSON_NAMES = frozenset({"", "unknown", "unnamed"})


def person_names_from_api(person_data: Any) -> list[str]:
    """Extract named people from Browse.Item `additional.person` payloads."""
    if not person_data:
        return []
    entries: list[Any]
    if isinstance(person_data, dict):
        entries = [person_data]
    elif isinstance(person_data, list):
        entries = person_data
    else:
        return []

    names: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        name = _name_from_entry(entry)
        if name is None:
            continue
        key = name.casefold()
        if key in _SKIP_PERSON_NAMES or key in seen:
            continue
        seen.add(key)
        names.append(name)
    return names


def _name_from_entry(entry: Any) -> str | None:
    if isinstance(entry, str):
        text = entry.strip()
        return text or None
    if not isinstance(entry, dict):
        return None
    for key in ("name", "display_name", "label"):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    nested = entry.get("person")
    if isinstance(nested, dict):
        return _name_from_entry(nested)
    return None


def person_names_to_tags(names: list[str], *, tag_prefix: str) -> list[str]:
    prefix = tag_prefix.strip()
    tags: list[str] = []
    seen: set[str] = set()
    for name in names:
        slug = re.sub(r"\s+", "-", name.strip().lower())
        slug = re.sub(r"[^a-z0-9\-]", "", slug)
        if not slug:
            continue
        stem = f"person-{slug}"
        tag = f"{prefix}-{stem}" if prefix else stem
        if tag in seen:
            continue
        seen.add(tag)
        tags.append(tag)
    return tags


def person_tags_for_names(names: list[str], settings: Settings) -> list[str]:
    return person_names_to_tags(names, tag_prefix=settings.tag_prefix)


def merge_person_and_vision_tags(
    person_tags: list[str],
    vision_tags: list[str],
    *,
    max_tags: int,
) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for tag in person_tags + vision_tags:
        if tag in seen:
            continue
        seen.add(tag)
        merged.append(tag)
        if len(merged) >= max_tags:
            break
    return merged
