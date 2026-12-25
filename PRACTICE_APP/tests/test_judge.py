"""Pure logic: normalising, comparing, statement splitting, case validation."""
import datetime as dt
import unittest
from decimal import Decimal

from helpers import fixture

import numpy as np
import pandas as pd
from cases import CaseError, clean_data
from judge import compare, normalize
from sql_runner import split_statements


def table(columns, *rows):
    return {"columns": columns.split(), "rows": [list(r) for r in rows]}


class Normalize(unittest.TestCase):
    def test_values(self):
        for value, want in [
                (None, None), (float("nan"), None), (pd.NaT, None), (pd.NA, None), (np.nan, None),
                (True, 1), (np.bool_(False), 0), (Decimal("2.50"), 2.5), (3.0, 3), (np.int64(7), 7),
                (np.float64(1 / 3), 0.3333), (0.1 + 0.2, 0.3), (Decimal("0.03125"), 0.0313),
                (0.03125, 0.0313), (-0.00001, 0), (dt.date(2020, 1, 2), "2020-01-02"),
                (dt.datetime(2020, 1, 2), "2020-01-02"), (pd.Timestamp("2020-01-02"), "2020-01-02"),
                (pd.Timestamp("2020-01-02 03:04:05"), "2020-01-02 03:04:05"),
                (dt.timedelta(hours=26, minutes=5), "26:05:00"), (pd.Timedelta("-1h"), "-01:00:00"),
                (np.datetime64("2020-01-02"), "2020-01-02"), ("1", "1"), (b"x", "x"), (10**20, 10**20)]:
            got = normalize(value)
            self.assertEqual(got, want, repr(value))
            self.assertIn(type(got), (type(None), int, float, str), repr(value))


class Compare(unittest.TestCase):
    def test_order_only_matters_when_asked(self):
        a, b = table("x", [1], [2]), table("X", [2], [1])
        self.assertTrue(compare(a, b, False)["ok"])
        r = compare(a, b, True)
        self.assertFalse(r["ok"])
        self.assertIn("order", r["message"])

    def test_duplicates_count(self):
        r = compare(table("x", [1], [1], [2]), table("x", [1], [2], [2]), False)
        self.assertFalse(r["ok"])
        r = compare(table("x", [1]), table("x", [1], [1]), False)
        self.assertEqual((r["ok"], r["diff_cells"]), (False, [[1, 0]]))

    def test_types_are_not_mixed(self):
        self.assertFalse(compare(table("x", [1]), table("x", ["1"]), False)["ok"])
        self.assertFalse(compare(table("x", [None]), table("x", [0]), False)["ok"])

    def test_diff_cells_follow_the_shown_order(self):
        exp = table("id name", [1, "a"], [2, "b"], [3, "c"])
        act = table("id name", [3, "c"], [2, "WRONG"], [1, "a"])
        r = compare(exp, act, False)
        self.assertEqual(r["diff_cells"], [[1, 1]])
        self.assertEqual(r["expected_diff_cells"], [[1, 1]])
        act = table("id name", [2, "WRONG"], [3, "c"], [1, "a"])
        r = compare(exp, act, False)
        self.assertEqual((r["diff_cells"], r["expected_diff_cells"]), ([[0, 1]], [[1, 1]]))

    def test_missing_row_is_marked_in_expected(self):
        r = compare(table("a b", [1, 2], [3, 4]), table("a b", [3, 4]), False)
        self.assertEqual((r["diff_cells"], r["expected_diff_cells"]), ([], [[0, 0], [0, 1]]))
        self.assertIn("Missing row", r["message"])

    def test_columns(self):
        self.assertIn("column", compare(table("a b"), table("a"), False)["message"])
        self.assertIn("'b'", compare(table("a b"), table("a c"), False)["message"])


class Split(unittest.TestCase):
    def test_split(self):
        text = "-- a;b\nSELECT ';' AS x; # c;\n/* d; */\n\nSELECT \"a\\\";\" ;\n;-- end"
        self.assertEqual(split_statements(text), [(2, "SELECT ';' AS x"), (5, 'SELECT "a\\";"')])

    def test_delimiter(self):
        text = "DELIMITER //\nCREATE FUNCTION f() RETURNS INT BEGIN SELECT 1; END//\nDELIMITER ;\nSELECT 2;"
        self.assertEqual([line for line, _ in split_statements(text)], [2, 4])
        self.assertIn("SELECT 1; END", split_statements(text)[0][1])

    def test_minus_minus_is_not_always_a_comment(self):
        self.assertEqual(split_statements("SELECT 1--1"), [(1, "SELECT 1--1")])


class Cases(unittest.TestCase):
    TABLES = [{"sql_name": "T", "py_name": "t", "columns": [
        {"name": "i", "type": "INT"}, {"name": "d", "type": "DECIMAL(5,2)"},
        {"name": "day", "type": "DATE"}, {"name": "ts", "type": "DATETIME"},
        {"name": "e", "type": "ENUM('yes','no')"}, {"name": "s", "type": "VARCHAR(3)"}]}]

    def clean(self, *row):
        return clean_data(self.TABLES, {"T": [list(row)]}, "Case 1")["T"][0]

    def test_values_are_made_canonical(self):
        self.assertEqual(self.clean("7", "1.005", "2020-02-29", "2020-01-01", "YES", "abc"),
                         [7, 1.01, "2020-02-29", "2020-01-01 00:00:00", "yes", "abc"])
        self.assertEqual(self.clean(*[None] * 6), [None] * 6)

    def test_bad_values_name_the_cell(self):
        good = [1, 1, "2020-01-01", "2020-01-01", "yes", "abc"]
        for i, bad, part in [(0, "x", "whole number"), (0, 1.5, "whole number"), (0, 2**31, "range"),
                             (0, "", "whole number"), (1, "nan", "not a number"), (2, "2021-02-29", "not a date"),
                             (3, "soon", "date and time"), (4, "maybe", "one of"), (5, "abcd", "longer"),
                             (5, {}, "must be text")]:
            row = list(good)
            row[i] = bad
            with self.assertRaises(CaseError) as e:
                self.clean(*row)
            self.assertIn(part, str(e.exception))
            self.assertIn("row 1, column", str(e.exception))

    def test_shape(self):
        for data in ([], {}, {"T": 1}, {"T": [[1]]}, {"T": [], "U": []}, {"T": [None]}):
            with self.assertRaises(CaseError):
                clean_data(self.TABLES, data, "Case 1")

    def test_fixture_data_is_already_canonical(self):
        for pid in ("lc-9001", "lc-9002", "lc-9003", "lc-9004"):
            p = fixture(pid)
            for t in p["tests"]:
                self.assertEqual(clean_data(p["tables"], t["data"], ""), t["data"])


if __name__ == "__main__":
    unittest.main()
