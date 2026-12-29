import tempfile
import unittest
from pathlib import Path

from order_check import cents, compare, money, read_orders, run

HERE = Path(__file__).resolve().parent


class TestOrders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "result.csv"

    def test_fixture(self):
        counts = run(HERE / "shop.csv", HERE / "payout.csv", self.out)
        self.assertEqual(counts, {"相符": 2, "重复待核": 1, "金额不符": 1, "仅左表": 1, "仅右表": 1})
        self.assertEqual(self.out.read_text(encoding="utf-8-sig"),
                         (HERE / "example.csv").read_text(encoding="utf-8-sig"))

    def test_no_overwrite(self):
        self.out.write_text("keep", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            run(HERE / "shop.csv", HERE / "payout.csv", self.out)
        self.assertEqual(self.out.read_bytes(), b"keep")

    def test_amount(self):
        for n in (-701, -1, 0, 100, 9999999999999999):
            self.assertEqual(cents(money(n)), n)
        for bad in ("NaN", "1e3", ".5", "1.009", "1,999.12", ""):
            with self.assertRaises(ValueError):
                cents(bad)

    def test_duplicate_never_matches(self):
        row, = compare({"007": [50, 50]}, {"007": [100]})
        self.assertEqual(row, ("ID:007", "重复待核", 2, 1, "1.00", "1.00", ""))

    def test_quoted_and_formula(self):
        self.out.write_text('amount,order_id\n0,"=1,2"\n', encoding="utf-8-sig")
        row, = compare({}, read_orders(self.out))
        self.assertEqual(row[0], "ID:=1,2")
        self.assertEqual(row[4:], ("", "0.00", ""))

    def test_fail_closed(self):
        for body in ("order_id,amount,amount\n", "order_id,amount\n,1\n",
                     "order_id,amount\nx,1,2\n", "order_id,amount\nx,0.001\n"):
            self.out.write_text(body, encoding="utf-8")
            with self.assertRaises(ValueError):
                read_orders(self.out)
