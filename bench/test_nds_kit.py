#!/usr/bin/env python3
"""Unit tests for the named bench-kit exception allowlist."""

from __future__ import annotations

import importlib.util
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("nds_kit", ROOT / "nds_kit.py")
assert SPEC is not None and SPEC.loader is not None
nds_kit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(nds_kit)


def near_tie_points() -> list[list[str]]:
    """Two binary64 tokens that collapse to the same IEEE-754 binary32."""
    left = "1.0"
    right = "1.0000000000000002"
    assert left != right
    assert float(left) != float(right)
    assert struct.pack("f", float(left)) == struct.pack("f", float(right))
    return [[left, "0"], [right, "1"]]


class DeclaredExceptionAllowlist(unittest.TestCase):
    def test_allowlist_is_only_nan_objectives(self) -> None:
        self.assertEqual(set(nds_kit.DECLARED_EXCEPTIONS), {"nan_objectives"})

    def test_nan_objectives_mismatch_is_declared(self) -> None:
        exceptions: list[dict[str, str]] = []
        unexpected: list[str] = []
        nds_kit.record_mismatch(
            "nan_objectives",
            "nan_objectives: set-front mismatch",
            exceptions,
            unexpected,
        )
        self.assertEqual(
            exceptions,
            [
                {
                    "case": "nan_objectives",
                    "reason": nds_kit.DECLARED_EXCEPTIONS["nan_objectives"],
                }
            ],
        )
        self.assertEqual(unexpected, [])
        parity = {
            "cases": 148,
            "unexpected": unexpected,
            "exceptions": exceptions,
        }
        self.assertEqual(nds_kit.parity_exit_code(parity), 0)

    def test_other_case_mismatch_is_unexpected_and_exits_nonzero(self) -> None:
        exceptions: list[dict[str, str]] = []
        unexpected: list[str] = []
        nds_kit.record_mismatch(
            "dominates_simple",
            "dominates_simple: set-front mismatch",
            exceptions,
            unexpected,
        )
        self.assertEqual(exceptions, [])
        self.assertEqual(unexpected, ["dominates_simple: set-front mismatch"])
        parity = {"cases": 148, "unexpected": unexpected, "exceptions": exceptions}
        self.assertEqual(nds_kit.parity_exit_code(parity), 1)

    def test_near_tie_points_do_not_declare_an_exception(self) -> None:
        points = near_tie_points()
        self.assertEqual(len(points), 2)
        self.assertNotIn("near_tie_probe", nds_kit.DECLARED_EXCEPTIONS)
        exceptions: list[dict[str, str]] = []
        unexpected: list[str] = []
        nds_kit.record_mismatch(
            "near_tie_probe",
            "near_tie_probe: set-front mismatch",
            exceptions,
            unexpected,
        )
        self.assertIsNone(nds_kit.declared_exception("near_tie_probe"))
        self.assertEqual(exceptions, [])
        self.assertEqual(unexpected, ["near_tie_probe: set-front mismatch"])
        parity = {"cases": 148, "unexpected": unexpected, "exceptions": exceptions}
        self.assertNotEqual(nds_kit.parity_exit_code(parity), 0)


if __name__ == "__main__":
    unittest.main()
