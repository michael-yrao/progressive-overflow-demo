"""Prior solves: problems the learner solved before starting, listed in prior.yml.

A prior solve is a claim, not a rep. It never becomes a tracker row, never counts as a
problem or a rep, never earns streak. Pending placement is derived, never stored: the prior
solves that are in the curriculum catalog and have no tracker row. A placement rep (Start
glyph 📍) turns one claim into a real rating; the fold then mints the tracker row.

The join key everywhere is the integer problem number. This module imports yaml only when a
prior.yml exists; callers pass the catalog and the tracked numbers in.
"""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

PRIOR_PATH = Path("docs/foundations/dsa/mastery/prior.yml")  # relative to a repo root
PROBLEMS_KEY = "problems"
MIN_PROBLEM_NUMBER = 1


class PriorError(ValueError):
    """prior.yml is malformed; the message names the offending key or entry."""


def _entry_number(index: int, entry: object) -> int:
    is_number = isinstance(entry, int) and not isinstance(entry, bool)
    if not is_number or entry < MIN_PROBLEM_NUMBER:
        raise PriorError(f"entry {index} {entry!r} is not a problem number")
    return entry


def load(path: Path) -> frozenset[int]:
    """The listed problem numbers. A missing or empty file is no prior solves."""
    if not path.is_file():
        return frozenset()
    import yaml  # noqa: PLC0415  (lazy: a repo with no prior.yml never needs PyYAML)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PriorError(f"not valid YAML: {exc}") from exc
    if data is None:
        return frozenset()
    if not isinstance(data, dict):
        raise PriorError(f"top level must be a mapping with only the key '{PROBLEMS_KEY}'")
    unknown = [key for key in data if key != PROBLEMS_KEY]
    if unknown:
        raise PriorError(f"unknown key {unknown[0]!r}; only '{PROBLEMS_KEY}' is allowed")
    problems = data.get(PROBLEMS_KEY)
    if problems is None:
        return frozenset()
    if not isinstance(problems, list):
        raise PriorError(f"'{PROBLEMS_KEY}' must be a list of problem numbers")
    return frozenset(_entry_number(index, entry) for index, entry in enumerate(problems))


def pending(prior: frozenset[int], catalog: Iterable[dict],
            tracked: Iterable[int]) -> tuple[dict, ...]:
    """Catalog entries, in catalog order, that are prior solves with no tracker row."""
    tracked_set = frozenset(tracked)
    return tuple(entry for entry in catalog
                 if entry["number"] in prior and entry["number"] not in tracked_set)


def counts(prior: frozenset[int], catalog: Iterable[dict],
           tracked: Iterable[int]) -> tuple[int, int]:
    """(listed, pending)."""
    return len(prior), len(pending(prior, catalog, tracked))
