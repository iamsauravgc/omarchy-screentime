"""python3 tests/test_receipt.py: the receipt adds up and never double counts."""
import datetime as dt
import importlib.util
import json
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("screentime", os.path.join(HERE, "..", "bin", "screentime.py"))
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)


class Receipt(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        st.DATA_DIR = self.dir.name                       # never the real history
        st.DB = os.path.join(self.dir.name, "usage.db")
        self.con = st.connect()
        self.day = dt.date.today()

    def tearDown(self):
        self.con.close()
        self.dir.cleanup()

    def use(self, rows):
        self.con.executemany("INSERT INTO usage VALUES (?,?,?,?)",
                             [(self.day.isoformat(), a, s, n) for a, s, n in rows])

    def check(self, r, seconds):
        self.assertEqual(r["minutes"], seconds // 60)
        for part in ("items", "categories"):
            self.assertEqual(sum(x["minutes"] for x in r[part]), r["minutes"], part)

    def test_browser_time_is_split_into_sites(self):
        rows = [("Terminal", "", 3635), ("Brave", "YouTube", 1799), ("Brave", st.PRIVATE_SITE, 2500), ("Brave", "", 95)]
        self.use(rows)
        r = st.receipt(self.con, self.day, self.day)
        self.check(r, sum(x[2] for x in rows))
        self.assertEqual([x["name"] for x in r["items"]], ["Terminal", "YouTube", "Brave", st.PRIVATE_SITE])

    def test_long_lists_end_in_one_line(self):
        rows = [(f"App {i}", "", 1000 - i * 37) for i in range(20)]
        self.use(rows)
        r = st.receipt(self.con, self.day, self.day)
        self.check(r, sum(x[2] for x in rows))
        self.assertEqual(len(r["items"]), st.RECEIPT_LINES)
        self.assertTrue(r["items"][-1]["rest"])

    def test_nothing_recorded(self):
        self.assertEqual(st.receipt(self.con, self.day, self.day)["items"], [])

    def test_names_choice_is_kept(self):
        self.assertTrue(st.report(self.con)["receiptNames"])
        st.handle_command(self.con, json.dumps({"cmd": "receiptNames", "on": False}))
        self.assertFalse(st.report(self.con)["receiptNames"])


if __name__ == "__main__":
    unittest.main()
