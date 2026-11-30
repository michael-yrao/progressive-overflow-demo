"""The one study-streak rule, stdlib only, shared by gamify.py and the SessionStart hook.

Two pure steps, so a reader can apply "today" long after the file was generated:

- `streak_facts(days, freeze_max, earn_every)` is true whatever today is: the run ending at
  the last study day, the longest run, and the freeze bank right after that day.
- `streak_on(facts, today)` spends the misses since the last study day against that bank.

A streak counts DISTINCT days practiced. The bank starts full at `freeze_max`; every
`earn_every`-th study day (counted over the whole history) earns one freeze, never past the
max. Each missed calendar day between two study days spends one freeze and keeps the run
going without adding to it (the day goes to `frozenDays`); a gap longer than the bank breaks
the run and empties the bank. Today is not missed until it is over, so the trailing misses
are `(today - last).days - 1`.
"""
from __future__ import annotations

import datetime as dt


def _missed_days(prev: dt.date, cur: dt.date) -> list[dt.date]:
    """The calendar days strictly between two dates."""
    return [prev + dt.timedelta(days=n) for n in range(1, (cur - prev).days)]


def streak_facts(days: list[dt.date], freeze_max: int, earn_every: int) -> dict:
    """What is true regardless of today. `frozenDays` holds only gaps bridged before the
    last study day; `freezes` is the bank right after it."""
    bank, run, longest = freeze_max, 0, 0
    frozen: list[dt.date] = []
    for index, day in enumerate(days):
        missed = _missed_days(days[index - 1], day) if index else []
        if missed and len(missed) <= bank:
            bank -= len(missed)
            frozen = frozen + missed
        elif missed:
            run, bank = 0, 0
        run += 1
        longest = max(longest, run)
        if (index + 1) % earn_every == 0:
            bank = min(freeze_max, bank + 1)
    return {"run": run, "longest": longest,
            "lastStudyDay": days[-1].isoformat() if days else None,
            "studyDays": len(days), "freezes": bank, "freezeMax": freeze_max,
            "frozenDays": [d.isoformat() for d in frozen]}


def streak_on(facts: dict, today: dt.date) -> dict:
    """Apply `today` to the facts: `current` is the run while the bank covers the trailing
    misses, else 0; `freezesLeft` is what remains once they are spent."""
    if facts["lastStudyDay"] is None:
        return {"current": 0, "freezesLeft": facts["freezes"], "frozenDays": []}
    trailing = _missed_days(dt.date.fromisoformat(facts["lastStudyDay"]), today)
    is_live = len(trailing) <= facts["freezes"]
    return {"current": facts["run"] if is_live else 0,
            "freezesLeft": facts["freezes"] - len(trailing) if is_live else 0,
            "frozenDays": facts["frozenDays"] + [d.isoformat() for d in trailing]
            if is_live else facts["frozenDays"]}
