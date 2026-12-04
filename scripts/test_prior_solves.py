"""Tests for prior_solves.py and the fold's handling of a placement rep.

    python -m pytest scripts/test_prior_solves.py -q
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fold_record
import prior_solves
import update_review_dates as urd
from test_fold_record import CONFIG, ISO, LINK_79, TRACKER_HEAD, WEEK_START, schedule

# (name, file text or None for no file, expected numbers, or the text the error must name)
LOAD_CASES = [
    ("missing file", None, frozenset(), None),
    ("valid list with a duplicate", "problems: [1, 15, 15, 20]\n", frozenset({1, 15, 20}), None),
    ("entry not an int", "problems: [1, x]\n", None, "entry 1 'x'"),
    ("entry below 1", "problems: [3, 0]\n", None, "entry 1 0"),
    ("bool entry", "problems: [true]\n", None, "entry 0 True"),
    ("unknown top-level key", "problems: [1]\nnotes: hi\n", None, "notes"),
    ("problems not a list", "problems: 5\n", None, "problems"),
]


class LoadTests(unittest.TestCase):
    def test_load(self):
        for name, text, expected, error in LOAD_CASES:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "prior.yml"
                if text is not None:
                    path.write_text(text, encoding="utf-8")
                if error is None:
                    self.assertEqual(prior_solves.load(path), expected)
                else:
                    with self.assertRaises(prior_solves.PriorError) as caught:
                        prior_solves.load(path)
                    self.assertIn(error, str(caught.exception))


class FoldPlacementTests(unittest.TestCase):
    def test_placement_rep_mints_row_and_leaves_pending(self):
        url = "https://lc/79"
        placement_row = f"| 📍 {LINK_79} | 📍 |  |  |  |"
        catalog = [{"number": 79, "title": "Word Search", "difficulty": "Medium", "folder": "f"}]
        with mock.patch.dict(urd.CONFIG, CONFIG), \
                mock.patch.object(fold_record, "reprice_days", side_effect=lambda text, *_: text):
            inputs = fold_record.RecordInputs(TRACKER_HEAD, schedule(mon=placement_row), WEEK_START,
                                              "", f"{LINK_79}", {}, CONFIG, {})
            rep = fold_record.RepInput("79", "Word Search", ISO, "clean", (), "Medium", url)
            out = fold_record.record_rep(inputs, rep)
        rows = [line for line in out.tracker.split("\n") if "79. Word Search" in line]
        self.assertEqual(len(rows), 1)
        self.assertIn(f"| ~~📍 {LINK_79}~~ | 📍 | 🟢 |", out.schedule)
        numbers = [urd.extract_problem_number(line.split("[")[1].split("]")[0])
                   for line in out.tracker.split("\n") if "[" in line]
        self.assertEqual(prior_solves.pending(frozenset({79}), catalog, numbers), ())


if __name__ == "__main__":
    unittest.main()
