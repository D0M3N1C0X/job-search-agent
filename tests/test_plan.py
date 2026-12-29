"""The moving plan tells people what to do and by when: every rule has its source, every day is counted on purpose."""

import json
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_plan  # noqa: E402

WITH_GUIDE = {p.stem.upper() for p in build_plan.GUIDES.glob("??.json")}
WITHOUT = {"DK", "FI", "GB", "NO", "SE"}

# The last day for each step, as the source was read. A change here is a change of what people are told: the source is
# read again first, and the date in the country's file moved.
DEADLINES: dict[str, dict[str, str]] = {
    "AT": {"address": "home+3d", "stay": "arrival+4m", "health": "work-1d"},
    "BE": {"commune": "arrival+3m"},
    "BG": {},
    "CH": {"commune": "arrival+14d before work", "health": "arrival+3m"},
    "CZ": {"police": "arrival+30d", "health": "work+8d"},
    "DE": {"address": "home+14d"},
    "DK": {"stay": "arrival+3m"},
    "EE": {"address": "arrival+3m"},
    "ES": {"nie": "arrival+3m", "social": "work-1d"},
    "FI": {},
    "FR": {},
    "GB": {"visa": "work-21d", "deposit": "home+30d"},
    "HR": {"stay": "arrival+3m", "address": "home+15d", "health": "work+8d"},
    "HU": {"stay": "arrival+92d"},
    "IE": {},
    "LT": {},
    "LU": {"commune": "arrival+3m", "health": "work+8d"},
    "LV": {},
    "NL": {"address": "arrival+5d", "health": "arrival+4m"},
    "NO": {"police": "arrival+3m"},
    "PL": {"stay": "arrival+3m", "address": "home+29d"},
    "PT": {"stay": "arrival+3m+30d"},
    "RO": {},
    "SE": {},
    "SI": {"health": "work"},
    "SK": {"police": "arrival+10wd", "stay": "arrival+3m+30d", "health": "work+8d"},
}

# The months of rent the budget counts as a deposit, as each country's rule was read: changed only after reading it again.
DEPOSITS = {"AT": 3, "BE": 3, "CH": 3, "CZ": 3, "DE": 3, "ES": 2, "FI": 3, "FR": 2, "GB": 1.2, "IE": 1, "LU": 2, "LV": 2, "NL": 2, "NO": 3, "PL": 3, "PT": 2, "SE": 3, "SK": 3}


def said(by: dict) -> str:
    n = "".join(f"+{by[k]}{unit}" if by[k] >= 0 else f"{by[k]}{unit}" for k, unit in (("months", "m"), ("days", "d"), ("workdays", "wd")) if k in by)
    return by["from"] + n + (f" before {by['before']}" if "before" in by else "")


class TestPlans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = build_plan.plans()
        cls.countries = cls.made["countries"]
        cls.every = [(code, fact) for code, plan in [*cls.countries.items(), ("eu", cls.made["eu"]), ("other", cls.made["other"])] for fact in plan["facts"]]

    def test_every_country_with_a_guide_has_a_plan_and_five_more(self):
        self.assertEqual(set(self.countries), WITH_GUIDE | WITHOUT)

    def test_a_plan_goes_from_the_contract_to_the_first_months(self):
        for code, plan in self.countries.items():
            steps = [s for f in plan["facts"] for s in f["do"]]
            with self.subTest(country=code):
                self.assertGreaterEqual(len(steps), 7)
                self.assertEqual({s["when"] for s in steps}, set(build_plan.WHEN))
                self.assertTrue(any("by" in s for s in steps))
                self.assertIn("contract", {s["id"] for s in steps})
                self.assertIn("aire", {s["id"] for s in steps})

    def test_every_rule_names_its_source_and_the_day_it_was_read(self):
        for code, fact in self.every:
            with self.subTest(country=code, fact=fact["it"][:50]):
                if "source" not in fact:
                    # Ours: it may advise, and set no last day.
                    self.assertFalse([s for s in fact["do"] if "by" in s])
                    continue
                self.assertTrue(fact["url"].startswith("https://"))
                self.assertTrue(fact["source"].strip() and fact["source_en"].strip())
                self.assertLessEqual(date(2026, 10, 9), date.fromisoformat(fact["checked"]))

    def test_both_languages_say_it(self):
        for code, fact in self.every:
            for thing in (fact, *fact["do"]):
                self.assertTrue(thing["it"].strip() and thing["en"].strip())
                self.assertNotEqual(thing["it"], thing["en"], code)
                self.assertIsNone(re.search(r"(?<=\w)'(?=\w)", thing["it"] + thing["en"]), thing)
        for code, plan in self.countries.items():
            self.assertEqual(len(plan["gaps"]["it"]), len(plan["gaps"]["en"]), code)

    def test_what_holds_in_the_union_is_not_said_outside_it(self):
        outside = [json.dumps(self.countries[c], ensure_ascii=False) for c in ("CH", "GB", "NO")] + [json.dumps(self.made["other"], ensure_ascii=False)]
        for plan in outside:
            self.assertNotIn("2014/92", plan)
            self.assertNotIn("EURES", plan)
        self.assertIn("EURES", json.dumps(self.countries["DE"], ensure_ascii=False))

    def test_the_last_days(self):
        told = {code: {s["id"]: said(s["by"]) for f in plan["facts"] for s in f["do"] if "by" in s} for code, plan in self.countries.items()}
        for code, days in told.items():
            self.assertEqual(days.pop("aire"), "arrival+90d", code)
        self.assertEqual(told, DEADLINES)

    def test_the_deposits(self):
        told = {code: [f["deposit"] for f in plan["facts"] if "deposit" in f] for code, plan in self.countries.items()}
        self.assertEqual({code: months[0] for code, months in told.items() if months}, DEPOSITS)
        self.assertEqual([code for code, months in told.items() if len(months) > 1], [], "two rules on the deposit of one country")

    def test_a_country_without_a_rule_on_the_deposit_says_so(self):
        for code, plan in self.countries.items():
            if code not in DEPOSITS:
                self.assertRegex(" ".join(plan["gaps"]["it"]).lower(), r"caparra|cauzione|deposito", code)

    def test_the_budget_has_the_pay_the_prices_and_the_currency(self):
        money = self.made["money"]
        self.assertEqual({code for code in self.countries if code not in money["countries"]}, set())
        for code, there in money["countries"].items():
            self.assertEqual(there["points"], sorted(there["points"]), code)
            self.assertGreater(there["prices"], 30, code)
        for code, currency in money["currency"].items():
            self.assertGreater(money["rates"][currency], 0, code)
        self.assertEqual(money["currency"]["CH"], "CHF")
        self.assertNotIn("DE", money["currency"])
        self.assertNotIn("IT", money["countries"])

    def test_the_file_says_the_same_as_the_plans_and_no_fact_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "plan.json"
            build_plan.write_plan(target)
            small = json.loads(target.read_text(encoding="utf-8"))
            self.assertLess(target.stat().st_size, 120_000)
        self.assertEqual(len({json.dumps(f) for f in small["facts"]}), len(small["facts"]))
        for code, plan in self.countries.items():
            self.assertEqual([small["facts"][i] for i in small["countries"][code]["facts"]], plan["facts"])


class TestMistakes(unittest.TestCase):
    """What would mislead somebody stops the build."""

    good = {"id": "address", "it": "Registrati", "en": "Register", "when": "arrival", "by": {"from": "home", "days": 14}}

    def test_a_step_as_it_should_be(self):
        self.assertEqual(build_plan.checked_step(dict(self.good), "here"), self.good)

    def test_a_step_that_is_not(self):
        for change in ({"when": "someday"}, {"it": " "}, {"id": "Not An Id"}, {"by": {"from": "birth", "days": 3}}, {"by": {"from": "home", "weeks": 2}},
                       {"by": {"from": "home", "days": "14"}}, {"extra": 1}):
            with self.subTest(change=change), self.assertRaises(build_plan.PlanError):
                build_plan.checked_step({**self.good, **change}, "here")

    def test_a_source_without_its_english_name(self):
        with self.assertRaises(build_plan.PlanError):
            build_plan.in_english("Ministero di fantasia")

    def test_a_step_there_twice(self):
        fact = {"text": "a", "en": "b", "advice": True, "do": [self.good]}
        general = {"checked": "2026-12-29", "gaps": [], "gaps_en": [], "before": [fact]}
        with self.assertRaises(build_plan.PlanError):
            build_plan.country_plan("DE", {"country": "DE", "checked": "2026-12-29", "home": [fact]}, general, {"checked": "2026-12-29"})


if __name__ == "__main__":
    unittest.main()
