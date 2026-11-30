"""Tests for study_streak.py — the one streak rule. Run: python scripts/test_study_streak.py"""
from __future__ import annotations

import datetime as dt
import unittest

import study_streak as ss

FREEZE_MAX = 2
EARN_EVERY = 7


def _days(*iso: str) -> list[dt.date]:
    return [dt.date.fromisoformat(d) for d in iso]


class StreakFactsTests(unittest.TestCase):
    def test_facts_ignore_today(self):
        cases = [
            # (name, days, earn_every, expected fields)
            ("empty", [], EARN_EVERY,
             {"run": 0, "longest": 0, "lastStudyDay": None, "studyDays": 0,
              "freezes": 2, "frozenDays": []}),
            ("clean run", ["2026-09-18", "2026-09-19", "2026-09-20"], EARN_EVERY,
             {"run": 3, "longest": 3, "lastStudyDay": "2026-09-20", "studyDays": 3,
              "freezes": 2, "frozenDays": []}),
            ("bridged gap spends a freeze", ["2026-09-18", "2026-09-20"], EARN_EVERY,
             {"run": 2, "freezes": 1, "frozenDays": ["2026-09-19"]}),
            ("gap beyond the bank breaks the run", ["2026-09-10", "2026-09-14"], EARN_EVERY,
             {"run": 1, "longest": 1, "freezes": 0, "frozenDays": []}),
            ("a freeze is earned every earn_every study days, capped at the max",
             ["2026-09-18", "2026-09-20", "2026-09-21", "2026-09-22"], 2,
             {"freezes": 2, "frozenDays": ["2026-09-19"]}),
        ]
        for name, days, earn_every, expected in cases:
            with self.subTest(name):
                facts = ss.streak_facts(_days(*days), FREEZE_MAX, earn_every)
                self.assertEqual({k: facts[k] for k in expected}, expected)
                self.assertEqual(facts["freezeMax"], FREEZE_MAX)


class StreakOnTests(unittest.TestCase):
    def test_today_spends_the_trailing_misses(self):
        cases = [
            # (name, days, today, expected)
            ("today is the last study day", ["2026-09-20"], "2026-09-20",
             {"current": 1, "freezesLeft": 2, "frozenDays": []}),
            ("trailing miss within the bank is live", ["2026-09-17"], "2026-09-19",
             {"current": 1, "freezesLeft": 1, "frozenDays": ["2026-09-18"]}),
            ("trailing misses beyond the bank are broken", ["2026-09-10"], "2026-09-20",
             {"current": 0, "freezesLeft": 0, "frozenDays": []}),
            ("a bridged gap and a trailing miss both show", ["2026-09-18", "2026-09-20"],
             "2026-09-22", {"current": 2, "freezesLeft": 0,
                            "frozenDays": ["2026-09-19", "2026-09-21"]}),
            ("no study days", [], "2026-09-20",
             {"current": 0, "freezesLeft": 2, "frozenDays": []}),
        ]
        for name, days, today, expected in cases:
            with self.subTest(name):
                facts = ss.streak_facts(_days(*days), FREEZE_MAX, EARN_EVERY)
                self.assertEqual(ss.streak_on(facts, dt.date.fromisoformat(today)), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
