"""Tests for check_single_source.check_script_defaults — the hard half of the checker.

Stdlib unittest, no filesystem access: the registry and the default-dict reader are patched.
The contract under test: a disagreeing default prints a line starting `ERROR: ` (land.py
counts that marker and holds the push); an agreeing default, or a key the config lacks, prints
nothing.

    python scripts/test_check_single_source.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_single_source as css  # noqa: E402

REGISTRY = (("scripts/fake.py", "DEFAULT_CONFIG", {"limit": "section.limit"}),)

CASES = (
    # (name, config, script defaults, expect an ERROR line)
    ("agrees", {"section": {"limit": 5}}, {"limit": 5}, False),
    ("disagrees", {"section": {"limit": 5}}, {"limit": 9}, True),
    ("config lacks the key: skipped, not a finding", {}, {"limit": 9}, False),
)


class CheckScriptDefaultsTest(unittest.TestCase):
    def test_hard_finding_contract(self):
        for name, cfg, defaults, expect_error in CASES:
            with self.subTest(name), \
                    mock.patch.object(css, "SCRIPT_DEFAULTS", REGISTRY), \
                    mock.patch.object(css, "read_default_dict", return_value=defaults):
                findings = css.check_script_defaults(cfg)
                if expect_error:
                    self.assertEqual(len(findings), 1)
                    self.assertTrue(findings[0].startswith("ERROR: "), findings[0])
                else:
                    self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()
