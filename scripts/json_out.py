"""Write a stamped JSON export without restamping an unchanged one, stdlib only.

An export carries a `generatedAt` stamp. Rewriting it on every run turns a regeneration on a
later day into a date-only diff. `write_json` keeps the file untouched (stamp included) when
nothing but the stamp would change.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_STAMP_KEY = "generatedAt"


def _without_stamp(payload: dict, stamp_key: str) -> dict:
    return {key: value for key, value in payload.items() if key != stamp_key}


def _read_existing(path: Path) -> object | None:
    """The file's parsed JSON, or None when it is missing or unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_json(path: Path, payload: dict, *, stamp_key: str = DEFAULT_STAMP_KEY,
               **dumps_kwargs) -> bool:
    """Write `json.dumps(payload, **dumps_kwargs) + "\\n"` to `path`; True when it wrote.

    When the file already holds the same payload apart from `stamp_key`, it is left as it
    is (keeping its old stamp) and False is returned.
    """
    existing = _read_existing(path)
    if isinstance(existing, dict) and (_without_stamp(existing, stamp_key)
                                       == _without_stamp(payload, stamp_key)):
        return False
    path.write_text(json.dumps(payload, **dumps_kwargs) + "\n", encoding="utf-8")
    return True
