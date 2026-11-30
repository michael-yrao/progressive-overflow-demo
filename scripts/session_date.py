"""The session date: ONE rule, the same in every script, hook and CI run.

The rule (the owner's decision D1, 2026-11-29)
----------------------------------------------
    session date = the local date in the config `timezone`,
                   minus one day before `session_rollover_hour`.

A study session that starts at 22:00 and runs to 01:00 is one session with one date, its
start date. The rollover hour (`session_rollover_hour` in cse.config.yml) is where a new
session date begins; before it, the clock still belongs to the day before.

There is no guessing. An earlier version inferred "a session is in progress" from git
state (a dirty tree, a recent commit) and trusted the raw wall date on CI. That made the
answer depend on whether files had been touched, and it was wrong in the small hours:
on 2026-11-29 a bot regenerate commit (`70019bb0`) changed only `generatedAt` from 11-28
to 11-29. The same instant now gives the same date everywhere, tree dirty or clean, CI or
terminal.

The clock seam
--------------
`clock_now()` is the only place the engine reads the clock. It returns a naive datetime in
the config `timezone`, never the machine's zone. Set env `CSE_NOW=YYYY-MM-DDTHH:MM`
(interpreted in the config timezone) to pin it; one stderr line says so. Tests and manual
checks use this seam; nothing else patches the clock.

`--date` stays on the scripts that have it. It is the manual correction for a session
that the rule dates differently from the one you mean, and it always wins.
"""
from __future__ import annotations

import os
import sys
import zoneinfo
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path

# Git runs hooks with a cp1252 console on Windows; the first emoji printed would
# otherwise kill the script mid-report while the commit still succeeds. See _console.
import _console

_console.force_utf8()

# Fallbacks are for a repo with no config yet; each one announces itself on stderr.
DEFAULT_CONFIG = {"session_rollover_hour": 5, "timezone": "UTC"}
ROLLOVER_KEY = "session_rollover_hour"
TIMEZONE_KEY = "timezone"
CONFIG_PATH = Path(__file__).resolve().parents[1] / "cse.config.yml"

NOW_ENV_VAR = "CSE_NOW"
NOW_ENV_FORMAT = "%Y-%m-%dT%H:%M"
PINNED_REASON = f"{NOW_ENV_VAR} pins the clock"


def _config_value(key: str, config_path: Path | None) -> object | None:
    """The config's value for `key`, or None when the config, PyYAML or the key is missing."""
    path = config_path or CONFIG_PATH
    try:
        import yaml  # noqa: PLC0415
        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return loaded.get(key)
    except Exception:  # noqa: BLE001 — a missing config is a normal state, not an error
        return None


def _announce_default(key: str) -> object:
    fallback = DEFAULT_CONFIG[key]
    print(f"session_date: {key} not set in cse.config.yml; using the default {fallback}",
          file=sys.stderr)
    return fallback


def rollover_hour(config_path: Path | None = None) -> int:
    """The hour before which the clock still belongs to the previous session date.

    Read from `session_rollover_hour` in cse.config.yml. When the config, PyYAML or the key
    is missing, falls back to DEFAULT_CONFIG and prints one stderr line saying so.
    """
    value = _config_value(ROLLOVER_KEY, config_path)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return _announce_default(ROLLOVER_KEY)  # type: ignore[return-value]


def config_zone(config_path: Path | None = None) -> tzinfo:
    """The config `timezone` as a zone. Unset falls back to UTC (announced); unknown raises."""
    value = _config_value(TIMEZONE_KEY, config_path)
    name = value if isinstance(value, str) and value else _announce_default(TIMEZONE_KEY)
    try:
        return zoneinfo.ZoneInfo(str(name))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"timezone {name!r} is not one zoneinfo knows") from exc


def clock_now(zone: tzinfo | None = None) -> datetime:
    """The engine's one clock read: naive local time in the config zone, or `CSE_NOW`.

    `zone` overrides the config zone for a caller that already holds one; `CSE_NOW` is
    always read as local time in whichever zone applies, so it needs no zone itself.
    """
    pinned = os.environ.get(NOW_ENV_VAR)
    if pinned:
        try:
            parsed = datetime.strptime(pinned, NOW_ENV_FORMAT)
        except ValueError as exc:
            raise ValueError(f"{NOW_ENV_VAR}: expected YYYY-MM-DDTHH:MM, got {pinned!r}") from exc
        print(f"session_date: {NOW_ENV_VAR}={pinned} pins the clock (config timezone)",
              file=sys.stderr)
        return parsed
    return datetime.now(zone or config_zone()).replace(tzinfo=None)


def detect_session_date(now: datetime | None = None) -> tuple[datetime, str | None]:
    """Return (session_date, reason). `now` is naive local time in the config zone.

    `reason` is None except when `CSE_NOW` supplied the clock, so a pinned run is visible.
    """
    reason = PINNED_REASON if now is None and os.environ.get(NOW_ENV_VAR) else None
    local = now or clock_now()
    if local.hour < rollover_hour():
        return local - timedelta(days=1), reason
    return local, reason


def session_today() -> date:
    """The session date as a plain date: what every "today" in the engine should use."""
    return detect_session_date()[0].date()


def resolve_datetime(explicit: str | None = None, *, now: datetime | None = None) -> datetime:
    """Session date as a datetime. `explicit` (YYYY-MM-DD or YYYYMMDD) always wins."""
    if explicit:
        for candidate in ("%Y-%m-%d", "%Y%m%d"):
            try:
                return datetime.strptime(explicit, candidate)
            except ValueError:
                continue
        raise SystemExit(f"--date: expected YYYY-MM-DD or YYYYMMDD, got {explicit!r}")
    return detect_session_date(now)[0]


def resolve(explicit: str | None = None, *, fmt: str = "%Y-%m-%d",
            now: datetime | None = None) -> str:
    """Session date formatted with `fmt`. See `resolve_datetime`."""
    return resolve_datetime(explicit, now=now).strftime(fmt)
