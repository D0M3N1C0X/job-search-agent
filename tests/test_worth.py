"""What an offer's pay abroad is worth in Italy (jsa/worth.py), and the figures it reads (tools/pay_levels.py)."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import pay_levels  # noqa: E402

from jsa.worth import FIGURES, HOME, net_at, usual, worth  # noqa: E402

DATA = json.loads(FIGURES.read_text(encoding="utf-8"))


class Curve(unittest.TestCase):
    POINTS = [(10_000, 9_000), (20_000, 16_000), (40_000, 28_000)]

    def test_the_net_follows_straight_lines_through_the_points(self):
        self.assertEqual(net_at(15_000, self.POINTS), 12_500)
        self.assertEqual(net_at(20_000, self.POINTS), 16_000)

    def test_below_the_first_point_the_share_stays_and_above_the_last_the_slope_does(self):
        self.assertEqual(net_at(5_000, self.POINTS), 4_500)
        self.assertEqual(net_at(50_000, self.POINTS), 34_000)


class Worth(unittest.TestCase):
    def test_the_home_country_is_its_own_measure(self):
        self.assertIsNone(worth(HOME, 30_000, 40_000))

    def test_what_is_not_known_is_not_said(self):
        self.assertIsNone(worth("RS", 30_000, 40_000))    # Eurostat has no net pay for Serbia
        self.assertIsNone(worth("", 30_000, 40_000))      # remote from anywhere: no country, no taxes
        self.assertIsNone(worth("DE", None, None))

    def test_the_same_net_at_home_prices_is_the_gross_it_takes_at_home(self):
        # By hand, from the figures: Germany's net for this gross, at Italian prices, then the Italian gross that leaves it.
        de, it = DATA["countries"]["DE"], DATA["countries"][HOME]
        net = net_at(50_000, de["points"])
        same = net * it["prices"] / de["prices"]
        said = worth("DE", 50_000, 50_000)
        self.assertEqual(said["net"], [round(net, -2)] * 2)
        self.assertAlmostEqual(net_at(said["low"], it["points"]), same, delta=500)
        self.assertEqual(said["low"], said["high"])
        self.assertEqual(said["low"] % 1000, 0)

    def test_dear_countries_shrink_a_pay_and_cheap_ones_stretch_it(self):
        self.assertLess(worth("CH", 80_000, 80_000)["low"], 60_000)
        self.assertGreater(worth("PL", 30_000, 30_000)["low"], 30_000)
        self.assertGreater(worth("CH", 80_000, 80_000)["prices"], 50)
        self.assertLess(worth("PL", 30_000, 30_000)["prices"], 0)

    def test_a_range_stays_a_range_and_one_end_is_enough(self):
        said = worth("FR", 30_000, 45_000)
        self.assertLess(said["low"], said["high"])
        self.assertEqual(worth("FR", None, 45_000)["low"], said["high"])
        self.assertEqual(worth("FR", 30_000, None)["high"], said["low"])

    def test_a_net_pay_is_not_taxed_twice(self):
        gross, net = worth("FR", 30_000, 30_000), worth("FR", 30_000, 30_000, "net")
        self.assertEqual(net["net"], [30_000, 30_000])
        self.assertGreater(net["low"], gross["low"])

    def test_more_pay_is_never_worth_less(self):
        for country in DATA["countries"]:
            if country == HOME:
                continue
            ends = [worth(country, g, g)["low"] for g in range(8_000, 260_000, 4_000)]
            self.assertEqual(ends, sorted(ends), country)

    def test_beyond_the_published_pay_it_says_so(self):
        self.assertFalse(worth("DE", 45_000, 60_000)["rough"])
        self.assertTrue(worth("DE", 60_000, 180_000)["rough"])


class Usual(unittest.TestCase):
    def test_a_job_of_the_same_kind_when_the_pay_is_not_stated(self):
        said = usual("DE", "2221")
        self.assertEqual((said["group"], said["vs"]), ("2", DATA["usual"]["DE"]["2"]))
        self.assertEqual(said["year"], DATA["usual_year"])

    def test_managers_are_read_as_professionals_and_it_says_so(self):
        self.assertEqual(usual("DE", "1212"), usual("DE", "2423"))

    def test_nothing_at_home_or_where_no_figure_is_published(self):
        self.assertIsNone(usual(HOME, "2221"))
        self.assertIsNone(usual("GB", "2221"))
        self.assertIsNone(usual("AT", "6111"))
        self.assertIsNone(usual("DE", ""))


class Figures(unittest.TestCase):
    def test_every_net_is_what_tax_and_contributions_leave(self):
        for country, c in DATA["countries"].items():
            self.assertTrue(all(0.4 < net / gross <= 1 for gross, net in c["points"]), country)
            # A euro more of gross leaves something, and never more than a euro.
            steps = [(n1 - n0) / (g1 - g0) for (g0, n0), (g1, n1) in zip(c["points"], c["points"][1:])]
            self.assertTrue(all(0 < step < 1 for step in steps), (country, steps))

    def test_the_countries_people_move_to_are_there(self):
        self.assertLessEqual({"DE", "FR", "CH", "NL", "GB", "ES", "AT", "BE", "IE", "SE", "PL"}, set(DATA["countries"]))

    def test_the_same_averages_as_the_country_comparison(self):
        levels = json.loads((ROOT / "relocation" / "pay_levels.json").read_text(encoding="utf-8"))
        self.assertEqual(DATA["usual_year"], levels["year"])
        self.assertEqual(DATA["usual"], {c: {g: v["vs"] for g, v in x["groups"].items()}
                                         for c, x in levels["countries"].items() if c != HOME})

    def test_the_british_net_by_the_published_rules(self):
        # 20% above the allowance, 40% above 50,270; National Insurance 8% then 2%: 2026 to 2027, worked by hand.
        self.assertAlmostEqual(pay_levels.british_net(12_570), 12_570)
        self.assertAlmostEqual(pay_levels.british_net(30_000), 30_000 - 17_430 * 0.28)
        self.assertAlmostEqual(pay_levels.british_net(50_270), 39_714)
        self.assertAlmostEqual(pay_levels.british_net(125_140), 78_110.6)

    def test_benefits_are_not_pay(self):
        cells = {("A", "GRS"): 30_858.0, ("A", "TAX"): 1_643.0, ("A", "SOC"): 1_265.0, ("A", "NET"): 32_052.0}
        self.assertEqual(pay_levels.taken_home(cells, ["A"]), [(30_858.0, 27_950.0)])
        self.assertIsNone(pay_levels.taken_home(cells, ["A", "B"]))


if __name__ == "__main__":
    unittest.main()
