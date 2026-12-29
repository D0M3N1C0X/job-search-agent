"""Which town a posting is in (jsa/towns.py), and where two people would both find work."""

import unittest

from jsa.towns import AROUND_KM, Placed, Town, Towns, spellings, together
from jsa.sources.ats import EUROPE


class TownsCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.towns = Towns()

    def named(self, location, country):
        town = self.towns.find(location, country)
        return town.english if town else None


class FindTests(TownsCase):
    def test_a_place_as_boards_write_it(self):
        for location, country, town in (
                ("München, de", "DE", "Munich"), ("Germany - Osnabrueck", "DE", "Osnabrück"), ("LS Berlin, Berlin, Germany", "DE", "Berlin"),
                ("NL - Geleen", "NL", "Geleen"), ("Getafe Area", "ES", "Getafe"), ("Wien, Austria", "AT", "Vienna"), ("s-Gravenhage", "NL", "The Hague"),
                ("Frankfurt Taunusanlage 12", "DE", "Frankfurt"), ("Vaesteras, Vastmanland County, Sweden", "SE", "Västerås"),
                ("EMEA > PRT > Lisboa > Lisboa P3286", "PT", "Lisbon"), ("Belgium-Wavre", "BE", "Wavre"), ("ANVERS", "BE", "Antwerp")):
            with self.subTest(location):
                self.assertEqual(self.named(location, country), town)

    def test_what_names_no_town_is_put_nowhere(self):
        for location, country in (("Remote - United Kingdom", "GB"), ("Germany", "DE"), ("bundesweit, de", "DE"), ("Location Negotiable", "PL"), ("", "IT"),
                                  ("Baden-Württemberg, de", "DE"), ("Brandenburg, Germany", "DE"), ("Gironde, fr", "FR"), ("Paris", "XX")):
            with self.subTest(location):
                self.assertIsNone(self.named(location, country))

    def test_the_town_before_the_one_it_is_near(self):
        self.assertEqual(self.named("Baden bei Wien, at", "AT"), "Baden")
        self.assertEqual(self.named("Altdorf bei Nürnberg, de", "DE"), "Altdorf")

    def test_a_short_name_is_the_one_town_that_opens_with_it(self):
        self.assertEqual(self.named("Marburg, Biegenstraße 2", "DE"), "Marburg an der Lahn")
        self.assertEqual(self.named("Kingston, gb", "GB"), "Kingston upon Thames")      # not Hull
        self.assertIsNone(self.named("Saint, fr", "FR"))

    def test_a_town_is_called_as_the_reader_calls_it(self):
        munich = self.towns.find("Munich", "DE")
        self.assertEqual([munich.name("it"), munich.name("en")], ["Monaco di Baviera", "Munich"])
        self.assertEqual(self.towns.find("Iraklio, gr", "GR").name("it"), "Heraklion")

    def test_every_country_of_the_feed_has_its_towns(self):
        self.assertEqual([c for c in EUROPE if not self.towns.of(c)], [])

    def test_letters_and_what_stands_for_them(self):
        self.assertEqual(spellings("Århus"), {"arhus", "aarhus"})
        self.assertEqual(spellings("Köln"), {"koln", "koeln"})


def town(name, lat, lon, people, country="DE"):
    return Town(country, name, name, lat, lon, people)


BIG, SUBURB, FAR = town("Big", 48.0, 11.0, 900), town("Suburb", 48.1, 11.1, 20), town("Far", 50.0, 9.0, 300)


def at(place, *ids, country="DE"):
    return [Placed(i, country, place) for i in ids]


class TogetherTests(unittest.TestCase):
    def test_two_towns_close_by_are_one_place_to_live(self):
        self.assertLess(BIG.km_to(SUBURB), AROUND_KM)
        [germany] = together(at(BIG, "a"), at(SUBURB, "b", "c"))
        self.assertEqual(germany["towns"], [{"name": "Big", "around": 1, "mine": ["a"], "theirs": ["b", "c"]}])

    def test_a_town_with_work_for_one_of_the_two_is_not_there(self):
        [germany] = together(at(BIG, "a"), at(FAR, "b"))
        self.assertEqual([germany["mine"], germany["theirs"], germany["towns"]], [1, 1, []])

    def test_a_country_with_work_for_one_of_the_two_is_not_there(self):
        self.assertEqual(together(at(BIG, "a"), at(town("Lyon", 45.7, 4.8, 500, "FR"), "b", country="FR")), [])

    def test_who_finds_less_there_decides_the_order(self):
        mine = at(BIG, *"abcdef") + at(FAR, "g", "h")
        [germany] = together(mine, at(BIG, "x") + at(FAR, "y", "z"))
        self.assertEqual([t["name"] for t in germany["towns"]], ["Far", "Big"])

    def test_a_posting_that_names_no_town_counts_for_its_country(self):
        [germany] = together(at(BIG, "a") + at(None, "n"), at(BIG, "b"))
        self.assertEqual([germany["mine"], germany["towns"][0]["mine"]], [2, ["a"]])

    def test_work_from_anywhere_is_in_no_country(self):
        self.assertEqual(together(at(None, "a", country=""), at(None, "b", country="")), [])


if __name__ == "__main__":
    unittest.main()
