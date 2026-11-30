"""Tests for json_out.write_json. Run: python -m pytest scripts/test_json_out.py"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import json_out

DUMPS = {"ensure_ascii": False, "separators": (",", ":")}
OLD = '{"generatedAt":"2026-01-01","n":1}\n'


class WriteJsonTests(unittest.TestCase):
    def test_write_json_keeps_an_unchanged_export_and_stamps_a_changed_one(self):
        cases = [
            # (name, existing text or None, payload, expected return, expected text)
            ("same payload, new stamp: untouched", OLD,
             {"generatedAt": "2026-02-02", "n": 1}, False, OLD),
            ("changed payload: written with the new stamp", OLD,
             {"generatedAt": "2026-02-02", "n": 2}, True,
             '{"generatedAt":"2026-02-02","n":2}\n'),
            ("missing file: written", None,
             {"generatedAt": "2026-02-02", "n": 1}, True,
             '{"generatedAt":"2026-02-02","n":1}\n'),
        ]
        for name, existing, payload, expected_return, expected_text in cases:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "out.json"
                if existing is not None:
                    path.write_text(existing, encoding="utf-8", newline="")
                self.assertIs(json_out.write_json(path, payload, **DUMPS), expected_return)
                self.assertEqual(path.read_text(encoding="utf-8"), expected_text)


if __name__ == "__main__":
    unittest.main()
