"""Unit tests for govcon_audit.py. No network: the live calls get a fake fetch."""

import csv
import datetime as dt
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import govcon_audit as ga  # noqa: E402

TODAY = dt.date(2026, 12, 3)


def row(**kw):
    base = {"award_id": "A1", "incumbent_contractor": "ACME FEDERAL LLC", "uei": "ABC123DEF456",
            "agency": "Department of Veterans Affairs", "sub_agency": "Veterans Affairs", "naics": "541512",
            "naics_sector": "Computer Systems Design Services", "potential_value_usd": "50000000",
            "total_obligated_usd": "20000000", "expiration_date": "2027-09-30", "potential_end": "2027-09-30",
            "source": "https://www.usaspending.gov/award/A1/"}
    base.update(kw)
    return ga.normalize(base)


def fake_fetch(answers):
    calls = []

    def fetch(url):
        calls.append(url)
        for part, answer in answers.items():
            if part in url:
                return answer
        return 404, b"{}"

    fetch.calls = calls
    return fetch


class NormalizeTests(unittest.TestCase):
    def test_open_csv_shape(self):
        r = row()
        self.assertEqual(r["incumbent"], "ACME FEDERAL LLC")
        self.assertEqual(r["expires"], "2027-09-30")
        self.assertEqual(r["value"], 50000000.0)

    def test_specstream_api_shape(self):
        r = ga.normalize({"Award ID": "X9", "Incumbent contractor": "PERATON INC.", "Expiration date": "2028-12-31",
                          "Potential end": "2035-12-31", "Potential value USD": "50729000", "NAICS": "541512"})
        self.assertEqual((r["award_id"], r["incumbent"], r["value"]), ("X9", "PERATON INC.", 50729000.0))
        self.assertFalse(ga.zero_options(r))

    def test_lookup_tool_shape(self):
        r = ga.normalize({"award_id": "W1", "incumbent": "GRANITE CONSTRUCTION COMPANY", "expires": "2026-12-02",
                          "potential_end": "2026-12-02", "value": 239133774, "small_business": False,
                          "naics": "237990"})
        self.assertEqual(r["value"], 239133774.0)
        self.assertEqual(r["business_size"], "OTHER THAN SMALL BUSINESS")
        self.assertTrue(ga.zero_options(r))

    def test_money_parsing(self):
        self.assertEqual(ga.money("$1,234.50"), 1234.5)
        self.assertEqual(ga.money(""), 0.0)
        self.assertEqual(ga.money("n/a"), 0.0)
        self.assertEqual(ga.money(42), 42.0)

    def test_naics_is_digits_only(self):
        self.assertEqual(row(naics="541512.0")["naics"], "541512")


class OptionTests(unittest.TestCase):
    def test_zero_options_when_ends_match(self):
        self.assertTrue(ga.zero_options(row()))

    def test_options_left_when_potential_end_later(self):
        self.assertFalse(ga.zero_options(row(potential_end="2030-09-30")))

    def test_missing_potential_end_counts_as_none_left(self):
        self.assertTrue(ga.zero_options(row(potential_end="")))


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            row(award_id="A1"),
            row(award_id="A2", naics="541330", agency="Department of Defense", sub_agency="Department of the Army",
                incumbent_contractor="LEIDOS INC", potential_end="2031-01-01"),
            row(award_id="A3", expiration_date="2026-11-01", potential_end="2026-11-01"),
            row(award_id="A4", potential_value_usd="500000", expiration_date="2027-01-15", potential_end="2027-01-15"),
        ]

    def ids(self, rows):
        return [r["award_id"] for r in rows]

    def test_drops_contracts_already_ended(self):
        self.assertNotIn("A3", self.ids(ga.filter_rows(self.rows, today=TODAY)))

    def test_naics_prefix(self):
        self.assertEqual(self.ids(ga.filter_rows(self.rows, naics=["5413"], today=TODAY)), ["A2"])

    def test_agency_matches_sub_agency_case_insensitive(self):
        self.assertEqual(self.ids(ga.filter_rows(self.rows, agencies=["army"], today=TODAY)), ["A2"])

    def test_incumbent_by_name_or_uei(self):
        self.assertEqual(self.ids(ga.filter_rows(self.rows, incumbent="leidos", today=TODAY)), ["A2"])
        self.assertEqual(len(ga.filter_rows(self.rows, incumbent="abc123def456", today=TODAY)), 3)

    def test_zero_options_only(self):
        self.assertEqual(self.ids(ga.filter_rows(self.rows, zero_only=True, today=TODAY)), ["A1", "A4"])

    def test_min_value_and_window(self):
        self.assertEqual(self.ids(ga.filter_rows(self.rows, min_value=1e6, today=TODAY)), ["A1", "A2"])
        self.assertEqual(self.ids(ga.filter_rows(self.rows, ends_within=90, today=TODAY)), ["A4"])

    def test_dedupe_by_award(self):
        self.assertEqual(len(ga.dedupe([row(), row(), row(award_id="B")])), 2)


class ScoreTests(unittest.TestCase):
    def test_score_bounds(self):
        for r in (row(potential_value_usd="1"), row(potential_value_usd="1e12"), row(expiration_date="2028-12-31")):
            self.assertTrue(0 <= ga.score(r, TODAY) <= 100)

    def test_zero_options_outrank_equal_contract_with_options(self):
        a, b = row(award_id="Z"), row(award_id="O", potential_end="2031-01-01")
        self.assertEqual(ga.rank([b, a], TODAY)[0]["award_id"], "Z")

    def test_bigger_value_ranks_higher(self):
        big, small = row(award_id="B", potential_value_usd="9e9"), row(award_id="S", potential_value_usd="9e6")
        self.assertEqual(ga.rank([small, big], TODAY)[0]["award_id"], "B")

    def test_capture_window_beats_last_minute(self):
        soon = row(award_id="S", expiration_date="2026-12-20", potential_end="2026-12-20")
        window = row(award_id="W", expiration_date="2027-09-30", potential_end="2027-09-30")
        self.assertGreater(ga.score(window, TODAY), ga.score(soon, TODAY))


class HelperTests(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(ga.slug("Department of Veterans Affairs"), "department-of-veterans-affairs")

    def test_full_agency_names(self):
        rows = [row(), row(agency="Department of Defense")]
        self.assertEqual(ga.full_agency_names(["veterans"], rows), ["Department of Veterans Affairs"])
        self.assertEqual(ga.full_agency_names(["Nowhere"], rows), ["Nowhere"])

    def test_live_pages_skip_partial_naics(self):
        self.assertEqual(ga.live_pages(["5415", "541512"], ["Department of Defense"]),
                         ["/data/expiring-contracts/naics/541512", "/data/expiring-contracts/agency/department-of-defense"])

    def test_usd_and_quarter(self):
        self.assertEqual(ga.usd(1.49e12), "$1.49T")
        self.assertEqual(ga.usd(7.42e9), "$7.42B")
        self.assertEqual(ga.quarter("2027-08-16"), "2027 Q3")


class LiveTests(unittest.TestCase):
    def test_live_lists_reads_count_and_rows(self):
        desc = json.dumps({"title": "Expiring NAICS 541512", "rows": 3474, "updated": "2026-12-02"}).encode()
        sample = json.dumps({"rows": [{"Award ID": "L1", "Incumbent contractor": "X", "Expiration date": "2028-12-31",
                                       "Potential end": "2028-12-31", "Potential value USD": "1000"}]}).encode()
        fetch = fake_fetch({"/v1/data/lists/sample?": (200, sample), "/v1/data/lists?": (200, desc)})
        lists, rows, missed = ga.live_lists(["/data/expiring-contracts/naics/541512"], fetch)
        self.assertEqual(lists[0]["rows"], 3474)
        self.assertEqual(rows[0]["award_id"], "L1")
        self.assertEqual(missed, [])
        self.assertTrue(all(u.startswith(ga.API) for u in fetch.calls))

    def test_rate_limit_is_reported_not_raised(self):
        fetch = fake_fetch({"/v1/data/lists?": (429, b"{}")})
        lists, rows, missed = ga.live_lists(["/data/expiring-contracts/naics/541512"], fetch)
        self.assertEqual((lists, rows), ([], []))
        self.assertIn("rate limited", missed[0])

    def test_open_data_download_failure_raises_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                ga.load_open_data(tmp, fake_fetch({}))


class EndToEndTests(unittest.TestCase):
    def run_sample(self, *extra):
        tmp = tempfile.mkdtemp()
        report, kept = ga.run(["--offline-sample", "--out", tmp, "--today", "2026-12-03", *extra])
        return tmp, report, kept

    def test_offline_sample_writes_all_files(self):
        tmp, report, kept = self.run_sample()
        for name in ("report.md", "recompetes.csv", "results.json"):
            self.assertTrue(os.path.exists(os.path.join(tmp, name)), name)
        with open(os.path.join(tmp, "recompetes.csv"), newline="") as fh:
            lines = list(csv.DictReader(fh))
        self.assertEqual(len(lines), len(kept))
        self.assertEqual(lines[0]["rank"], "1")

    def test_report_ends_with_one_cta_line(self):
        _, report, _ = self.run_sample()
        last = report.strip().splitlines()[-1]
        self.assertIn("https://specstream.ai/tools/expiring-contract-lookup", last)
        self.assertIn("$49/mo", last)
        self.assertIn("5,000 rows", last)
        self.assertIn("$499", last)
        self.assertIn("https://buy.stripe.com/fZueV5arFfer8TucQybAs0i", last)
        self.assertEqual(report.count("specstream.ai/tools/expiring-contract-lookup"), 1)

    def test_report_has_no_dashes_in_prose(self):
        _, report, _ = self.run_sample("--zero-options-only")
        prose = "\n".join(l for l in report.splitlines() if not l.startswith("|"))
        self.assertIsNone(re.search(r"[–—]| - ", prose))

    def test_zero_options_only_end_to_end(self):
        _, _, kept = self.run_sample("--zero-options-only")
        self.assertTrue(kept)
        self.assertTrue(all(r["zero_options"] for r in kept))

    def test_offline_sample_makes_no_network_call(self):
        def refuse(url):
            raise AssertionError("network call in offline mode: " + url)
        tmp = tempfile.mkdtemp()
        ga.run(["--offline-sample", "--naics", "541512", "--out", tmp, "--today", "2026-12-03"], fetch=refuse)


if __name__ == "__main__":
    unittest.main()
