"""Words of two languages that say the same (jsa/bridge.py), learnt from ESCO's names."""

from __future__ import annotations

import unittest

from jsa.bridge import Bridge, content, same, stem
from jsa.esco import Esco

LINES = ("Somministrazione di farmaci e assistenza a pazienti. Saldatura e pulizia delle camere. Vendita al dettaglio. "
         "Contabilità generale e buste paga. Gestione del magazzino con muletto. Sviluppo di software. Prevenzione delle infezioni.")
POSTING = ("You will give medication to patients, with infection control. Welding, cleaning rooms, retail sales. "
           "General accounting and payroll. Forklift driving in our warehouse. Software development.")


class Words(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = Bridge(Esco.load(["en", "it", "de"]))

    def same(self, ours: str, theirs: str, language: str = "en") -> dict[str, tuple[str, bool]]:
        return {k: (p.word.lower(), p.sure) for k, p in same(ours, theirs, "it", language, self.bridge).items()}

    def test_italian_lines_meet_an_english_posting(self):
        found = self.same(LINES, POSTING)
        for ours, theirs in (("infezioni", "infection"), ("saldatura", "welding"), ("pulizia", "cleaning"), ("camere", "rooms"),
                             ("dettaglio", "retail"), ("contabilita", "accounting"), ("magazzino", "warehouse"),
                             ("sviluppo", "development")):
            with self.subTest(ours=ours):
                self.assertEqual(found.get(stem(ours)), (theirs, True))

    def test_what_one_name_alone_says_is_only_likely(self):
        self.assertEqual(self.same("farmaci, vendita", "medication, sales"), {"farmac": ("medication", False), "vendit": ("sales", False)})
        self.assertFalse(self.same("guida", "training")["guida"][1])
        self.assertFalse(self.same("assistenza", "disability")["assistenz"][1])

    def test_the_same_start_is_sure_at_the_seventh_letter(self):
        found = self.same("monitoraggio, medicazioni", "monitor, medication")
        self.assertEqual(found, {"monitoraggi": ("monitor", True), "medicazion": ("medication", False)})

    def test_a_german_posting(self):
        found = self.same("Contabilità fornitori e saldatura", "Buchhaltung und Schweißen", "de")
        self.assertEqual(found, {"contabilit": ("buchhaltung", True), "saldatur": ("schweißen", False)})

    def test_one_language_needs_no_table(self):
        found = same("Riconciliazione bancaria", "Cerchiamo chi segua la riconciliazione", "it", "it")
        self.assertEqual({k: (p.word, p.sure) for k, p in found.items()}, {"riconciliazion": ("riconciliazione", True)})

    def test_words_that_hold_a_sentence_together_are_not_shared(self):
        self.assertEqual(self.same("Lavoro con altri team", "Work with other teams in your role"), {})
        self.assertEqual(content("With their own experience and this team"), {})

    def test_a_phrase_in_one_language_alone_is_foreign_in_the_other(self):
        said = {text: self.bridge.foreign(text, "it", "en") for text in ("saldatura", "budget", "AutoCAD", "gestione del personale")}
        self.assertEqual(said, {"saldatura": True, "budget": False, "AutoCAD": False, "gestione del personale": True})
        self.assertFalse(self.bridge.foreign("saldatura", "it", "it"))

    def test_a_skill_has_an_english_name_only_when_all_of_it_does(self):
        self.assertEqual(self.bridge.in_english("Contabilità", "it"), "accounting")
        for text, language in (("Contabilità di magazzino a mano", "it"), ("accounting", "en"), ("contabilità", "pl")):
            self.assertEqual(self.bridge.in_english(text, language), "")

    def test_a_shift_is_not_a_night(self):                # "turno" is in one name of ESCO alone, and "overnight" too
        self.assertFalse(self.same("Assistenza per turno", "overnight shifts").get("turno", ("", False))[1])

    def test_a_language_that_is_not_loaded_is_no_error(self):
        self.assertEqual(self.same("saldatura", "spawanie", "pl"), {})


if __name__ == "__main__":
    unittest.main()
