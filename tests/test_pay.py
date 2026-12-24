"""Pay stated in a posting: the board's own fields, and the text in the languages of Europe."""

import time
import unittest

from jsa.models import Job
from jsa.pay import (_PERK_BEFORE, Pay, annualise, extract_pay, from_adzuna, from_ashby, from_lever, parse_amount,
                     parse_ecb_rates)
from jsa.sources import ats, feeds


def job(text, country="DE", **kw):
    return Job(source="test", company="Acme", title=kw.pop("title", "Analyst"), url="https://example.com",
               country=country, description=text, **kw)


def read(text, country="DE"):
    pay = extract_pay(job(text, country))
    return None if pay is None else (pay.currency, pay.low, pay.high, pay.period)


class Amounts(unittest.TestCase):
    def test_separators_decimals_and_thousands(self):
        for token, value in [("50,000", 50000), ("50.000", 50000), ("50 000", 50000), ("100'000", 100000),
                             ("4.500,00", 4500), ("3,200.50", 3200.5), ("55k", 55000), ("50.5k", 50500),
                             ("3.5", 3.5), ("1.234.567", 1234567), ("12 000", 12000),
                             ("15,2022", 15.2022), ("0.991", 0.991)]:
            with self.subTest(token=token):
                self.assertEqual(parse_amount(token), value)


class StatedInText(unittest.TestCase):
    def test_ranges_across_languages_and_currencies(self):
        cases = [
            ("DE", "Salary: €55,000 – €65,000 per year, plus bonus.", ("EUR", 55000, 65000, "year")),
            ("DE", "Das Bruttojahresgehalt liegt zwischen 55.000 € und 65.000 €.", ("EUR", 55000, 65000, "year")),
            ("IT", "RAL 30-35k a seconda dell'esperienza", ("EUR", 30000, 35000, "year")),
            ("IT", "Retribuzione: RAL tra 30.000 e 35.000 euro lordi annui", ("EUR", 30000, 35000, "year")),
            ("PL", "Wynagrodzenie: 12 000 - 15 000 zł brutto/mies. (UoP)", ("PLN", 12000, 15000, "month")),
            ("GB", "£40,000 to £50,000 per annum", ("GBP", 40000, 50000, "year")),
            ("NL", "Salaris: € 3.500 - € 4.800 bruto per maand", ("EUR", 3500, 4800, "month")),
            ("SE", "Lön: 45 000–55 000 kr/månad", ("SEK", 45000, 55000, "month")),
            ("CH", "Salary range CHF 100'000 - 120'000", ("CHF", 100000, 120000, "year")),
            ("FR", "Rémunération : 45-55 k€ brut annuel", ("EUR", 45000, 55000, "year")),
            ("ES", "Salario: 30.000€ - 36.000€ brutos anuales", ("EUR", 30000, 36000, "year")),
            ("RO", "Salariu: 8.000 - 10.000 lei brut/lună", ("RON", 8000, 10000, "month")),
            ("NL", "Hourly rate €45 - €60 per hour, freelance.", ("EUR", 45, 60, "hour")),
        ]
        for country, text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(read(text, country), expected)

    def test_open_ended_figures(self):
        self.assertEqual(read("up to €70k base salary"), ("EUR", None, 70000, "year"))
        self.assertEqual(read("The salary for this role is from €48,000.", "IE"), ("EUR", 48000, None, "year"))
        self.assertEqual(read("Für diese Position gilt ein Mindestgehalt von € 3.200 brutto monatlich, "
                              "Bereitschaft zur Überzahlung.", "AT"), ("EUR", 3200, None, "month"))

    def test_money_that_is_not_pay_is_left_alone(self):
        for text in ["We raised €50 million in Series B and have 300 employees.",
                     "You get a €1,000 learning budget and €5,000 sign-on bonus.",
                     "Founded in 2015, we serve 2 500 customers.",
                     "We manage €10bn for our clients across 40 offices.",
                     "Pay: competitive, with a 30% ruling where eligible."]:
            with self.subTest(text=text):
                self.assertIsNone(read(text))

    def test_mistakes_found_on_the_live_feed(self):
        # Each of these was read as pay on the first night of the real feed.
        self.assertEqual(read("Start date: March 2027 - Salary : 1000€ gross per month", "IT"),
                         ("EUR", 1000, 1000, "month"))
        self.assertIsNone(read("Total Compensation Range €10 — €10 EUR. Country-specific benefits.", "PT"))
        self.assertIsNone(read("What we offer: up to 4000 EUR employee referral bonus, fitness."))
        self.assertIsNone(read("Every engineer has €20,000 per year to spend on the best AI tools."))

    def test_mistakes_found_on_the_second_night(self):
        self.assertEqual(read("Das Jahresgehalt für diese Position startet ab 44000 €* - plus attraktiven "
                              "monatlichen Benefits."), ("EUR", 44000, None, "year"))
        self.assertEqual(read("Montiere Wärmepumpen und verdiene bis zu 5 .800,00 € brutto /Monat !"),
                         ("EUR", None, 5800, "month"))
        self.assertIsNone(read("Sample Equity grade: 4 New hire equity: $32,000-$48,000 Annual Refresh: $10,000",
                               "PL"))

    def test_perks_and_targets_are_not_the_pay(self):
        # Each of these was read as the pay of a job on the feed of 22 December 2026.
        for country, text in [
                ("GB", "Benefits: Anniversary Rewards (£250, £500, £750, 4-week fully paid sabbatical)"),
                ("DE", "Compensation: VSOP options. Relocation support: up to €2,500 and four weeks' accommodation"),
                ("DE", "Vergütung: VSOP. Relocation-Unterstützung: Bis zu 2.500 € Umzugskostenzuschuss"),
                ("ES", "Salario competitivo. Ayuda para la reubicación: hasta 2.500 € y cuatro semanas"),
                ("GB", "Fertility HRA (up to $10,000 per year)"),
                ("FR", "Meal vouchers: €10/day, 50% covered"),
                ("NL", "Salary, company bonus 8%, 950 € gross monthly car allowance, laptop"),
                ("ES", "Bonus mensual de 500€ sujeto a Partner Status"),
                ("NL", "Een startbonus van € 1.500,-, een aantrekkelijk salaris"),
                ("IT", "Retribuzione competitiva, con un bonus annuale fino a 15k, legato ai risultati"),
                ("FR", "Compensation. Experience hitting annual quotas of $600K+ ARR"),
                ("FR", "Annual reunion event: managing a budget of €300k to bring people together"),
                ("SI", "Regres za letni dopust v višini 2.200 EUR bruto"),
                # And on the feed of 23 December.
                ("FR", "Salaire selon profil • Prime d'intéressement : 1000€ maximum • Plan d'épargne groupe"),
                ("FR", "Rémunération attractive • Titres-restaurant 10€ /jour travaillé • Prime d'ancienneté à part"),
                ("DE", "Faires Gehalt. Eine Startprämie in Höhe von 1.000 EUR (brutto; Auszahlung nach der Probezeit)"),
                ("DE", "Gutes Gehalt • 1.000 € brutto Prämie pro empfohlenem Mitarbeiter"),
                ("DE", "Vergütung nach TVöD; für examinierte Pflegekräfte bis zu max. 2.000,00 EUR brutto; Vertragsschluss 2026"),
                ("CH", "Hole Freunde ins Team Orange für Deine Prämie von CHF 2 500,- brutto"),
                ("GB", "Pay As You Earn (PAYE) scheme, Employee referral scheme (£1,000), Retail discounts"),
                ("PL", "Nagrody za polecenia nowych pracowników – od 2600 zł brutto"),
                ("FR", "Vous gérez les CAPEX réguliers d'environ 500 k€/an et accompagnez les projets")]:
            with self.subTest(text=text):
                self.assertIsNone(read(text, country))

    def test_a_wall_of_figures_after_a_perk_is_read_at_once(self):
        # Every figure could be split two ways, which doubled the time with each one more.
        started = time.perf_counter()
        for wall in ("  $9", ",,$9", " $9 k", " €1,1.1,"):
            self.assertIsNone(_PERK_BEFORE.search("bonus" + wall * 40 + "!"))
        self.assertLess(time.perf_counter() - started, 1)

    def test_the_pay_is_found_past_a_perk(self):
        self.assertEqual(read("Pacchetto retributivo: RAL 45.000 | welfare aziendale | buoni pasto €8", "IT"),
                         ("EUR", 45000, 45000, "year"))
        self.assertEqual(read("Loon tussen 2.300 en 2.500 per maand • Bruto bonus van max 500€/maand", "BE"),
                         ("EUR", 2300, 2500, "month"))
        self.assertEqual(read("RAL compresa tra 24 K e 33 K + bonus", "IT"), ("EUR", 24000, 33000, "year"))
        self.assertEqual(read("Annual bonus, base salary €40,000", "IE"), ("EUR", 40000, 40000, "year"))
        self.assertEqual(read("Relocation support. Salary: €40,000 a year", "IE"), ("EUR", 40000, 40000, "year"))

    def test_half_a_word_is_not_a_word_for_pay(self):
        # "gene|ral ledger", cut where the reading window starts, made a yearly salary of "IFRS 15".
        for tail in ("general ledger", "architectural"):
            for pad in range(60, 100):
                self.assertIsNone(read(f"{tail} {'x' * pad} IFRS 15, with a clear view", "GB"))

    def test_the_hours_and_the_payments_are_not_the_period(self):
        self.assertEqual(read("Bruto maandsalaris vanaf € 2.773,33 op fulltime basis (40 uur per week)", "NL"),
                         ("EUR", 2773.33, None, "month"))
        self.assertEqual(read("Salaris: €3.800 - €5.800 (op basis van 38,75 uur per week)", "NL"),
                         ("EUR", 3800, 5800, "month"))
        self.assertEqual(read("RAL: € 23.212 (14 mensilità)", "IT"), ("EUR", 23212, 23212, "year"))

    def test_a_yearly_figure_beside_a_one_off_is_the_pay(self):
        self.assertEqual(read("Salaire sur 13,5 mois et des primes diverses (entre 26 et 30K€ bruts annuels fixes)", "FR"),
                         ("EUR", 26000, 30000, "year"))
        self.assertEqual(read("Ein Jahresbruttogehalt inkl. Prämie von 56.000€", "AT"), ("EUR", 56000, 56000, "year"))

    def test_up_to_a_figure(self):
        self.assertEqual(read("Een bruto maandsalaris tot €5500 o.b.v. fulltime", "NL"), ("EUR", None, 5500, "month"))
        self.assertEqual(read("Benefits and perks: • Salary up to 3500€ (based on seniority)", "SK"), ("EUR", None, 3500, "month"))

    def test_a_year_called_a_month(self):
        # An employer's slip, on 45 postings of the feed of 23 December: nobody fits lifts for 420,000 euros a year.
        for text, country, low in [("Vergütung: mindestens € 41.270,46 brutto/Monat (38,5 WStd.)", "AT", 41270),
                                   ("Inquadramento e retribuzione € 28.000,00 lordi mensili su 14 mensilità", "IT", 28000)]:
            pay = extract_pay(job(text, country))
            self.assertEqual((pay.period, pay.period_inferred, pay.annual_low_eur), ("year", True, low))
        self.assertEqual(read("Gehalt: 9.500 € brutto pro Monat", "DE"), ("EUR", 9500, 9500, "month"))
        self.assertIsNone(read("Base clients: companies transacting over €500K monthly", "IT"))

    def test_a_code_beats_a_sign(self):
        self.assertEqual(read("Base salary between $43,500 - $45,000 PLN gross per month", "PL"),
                         ("PLN", 43500, 45000, "month"))

    def test_a_bonus_after_the_salary_does_not_cancel_it(self):
        self.assertEqual(read("€60,000 plus bonus, salary negotiable"), ("EUR", 60000, 60000, "year"))
        self.assertEqual(read("Salary: €60k base + equity"), ("EUR", 60000, 60000, "year"))

    def test_a_bare_number_needs_the_word_and_the_country(self):
        self.assertIsNone(read("Salary 50,000 depending on experience", "US"))     # no currency, no local one
        self.assertEqual(read("Stipendio: RAL 35.000", "IT"), ("EUR", 35000, 35000, "year"))

    def test_a_dash_for_the_cents_is_not_a_range(self):
        self.assertEqual(read("Salaris tussen € 3.000,- en € 6.000,- bruto per maand", "NL"), ("EUR", 3000, 6000, "month"))
        self.assertEqual(read("Mzda: 37 000,- Kč brutto", "CZ"), ("CZK", 37000, 37000, "month"))

    def test_four_weeks_are_paid_thirteen_times(self):
        pay = extract_pay(job("Een salaris van € 3.000 bruto per 4 weken", "NL"))
        self.assertEqual((pay.period, pay.annual_low_eur), ("month", 39000))

    def test_how_often_a_month_is_paid_is_not_its_period(self):
        pay = extract_pay(job("Vollzeitgehalt beträgt ab € 2.451,- (14 mal jährlich).", "AT"))
        self.assertEqual((pay.period, pay.annual_low_eur), ("month", 34314))

    def test_an_hour_a_month_and_a_year_in_more_languages(self):
        for country, text, want in [
            ("NL", "Salaris tussen de € 17,96 en € 21,40 bruto per uur", ("EUR", 17.96, 21.4, "hour")),
            ("NL", "Een uurloon van minimaal € 16,46* en goede voorwaarden", ("EUR", 16.46, 16.46, "hour")),
            ("DE", "mit einem attraktiven Stundenlohn von 19,88 € und Bonussystem", ("EUR", 19.88, 19.88, "hour")),
            ("FR", "Rémunération de : 15,18 € brut par heure", ("EUR", 15.18, 15.18, "hour")),
            ("GB", "Salary: £15.45ph Application Closing Date: 24th December", ("GBP", 15.45, 15.45, "hour")),
            ("FI", "Palkka: 11,16–14,93 €/t kokemusvuosien mukaan", ("EUR", 11.16, 14.93, "hour")),
            ("FI", "palkka on kokemuksesta riippuen 2900 - 3500€/kk", ("EUR", 2900, 3500, "month")),
            ("FI", "vuosipalkka on välillä 48,477 – 50,997 EUR vuodessa", ("EUR", 48477, 50997, "year")),
            ("LT", "Atlyginimas: nuo 2300 iki 2800 Eur/mėn (bruto)", ("EUR", 2300, 2800, "month")),
            ("NL", "Bruto maandsalaris tussen de 2500EUR en 2800EUR obv 37 uur", ("EUR", 2500, 2800, "month")),
            ("ES", "Salario entre 35-50.000 € Bruto/año + 10% variable", ("EUR", 35000, 50000, "year")),
        ]:
            with self.subTest(text=text):
                self.assertEqual(read(text, country), want)

    def test_an_hour_is_paid_for_the_week_of_the_country(self):
        for country, year in (("DE", 31200), ("FR", 27300), ("DK", 28860)):
            pay = annualise(Pay(currency="EUR", low=15, high=15, period="hour", source="text"), country)
            self.assertEqual(pay.annual_low_eur, year, country)

    def test_a_space_inside_a_figure(self):
        self.assertEqual(read("Salary: £26, 523 per annum", "GB"), ("GBP", 26523, 26523, "year"))
        self.assertEqual(read("Salario anual base 17, 094€", "ES"), ("EUR", 17094, 17094, "year"))

    def test_what_comes_after_the_pay_does_not_cancel_it(self):
        for country, text, want in [
            ("GB", "Salary up to £68,959 + shift allowance, bonus up to 10%", ("GBP", None, 68959, "year")),
            ("IT", "Annual Salary Range: €30,000 – €50,000 - Equity Package", ("EUR", 30000, 50000, "year")),
            ("IT", "Retribuzione globale da 30.000€ a 36.000€ comprensivo di bonus", ("EUR", 30000, 36000, "year")),
            ("IT", "RAL €35.000-40.000 | buoni pasto €8/giorno", ("EUR", 35000, 40000, "year")),
            ("IT", "Gross Annual Salary range : 35.000,00 € - 40.000,00 € Remote working options", ("EUR", 35000, 40000, "year")),
        ]:
            with self.subTest(text=text):
                self.assertEqual(read(text, country), want)

    def test_more_money_that_is_not_pay(self):
        for country, text in [
            ("NL", "Tot einde jaar: € 1.000 bruto tekenbonus!"),
            ("FR", "Prime de cooptation : 1 000 €"),
            ("FR", "Salaire selon profil, Prime d\u2019intéressement\u00a0: 1000 €"),
            ("DE", "Zuschuss einmalig in Höhe von 1200,00 € brutto"),
            ("GB", "rs to close first orders worth at least $100,000 in annual contract value"),
            ("BE", "dossiers met een jaarlijkse waarde van €500.000 tot meer"),
            ("GB", "Hours: 40 hours per week, 8:30am-5:30pm - 8 working hours per day, paid"),
            ("SE", "heltidstjänst på 40/h per vecka, lön enligt avtal"),
            ("BE", "netto kledijvergoeding van €0.9916 per dag"),
        ]:
            with self.subTest(text=text):
                self.assertIsNone(read(text, country))

    def test_the_figure_of_the_postings_own_country(self):
        text = "Salary: Estonia: €3,800–4,500 gross/month Latvia: €3,900–4,700 gross/month"
        self.assertEqual(read(text, "EE"), ("EUR", 3800, 4500, "month"))
        self.assertEqual(read(text, "LV"), ("EUR", 3900, 4700, "month"))
        text = "Ranges: UK £60,000 — £72,000 GBP France €65.500 — €85.000 EUR Czechia 1 008 000 Kč — 1 320 000 Kč per year"
        self.assertEqual(read(text, "CZ"), ("CZK", 1008000, 1320000, "year"))
        self.assertIsNone(read("In New Jersey, the base salary range is $120,000 - $150,000", "GB"))
        # The name of the country is enough beside a range; one in the sentence before says nothing.
        self.assertEqual(read("Spain\n€65.000 — €85.000 EUR\n\nCzechia\n1 008 000 Kč — 1 320 000 Kč CZK", "CZ"),
                         ("CZK", 1008000, 1320000, "year"))
        self.assertEqual(read("Willingness to travel throughout Ireland.\n• Competitive salary of €70,000–€75,000.", "GB"),
                         ("EUR", 70000, 75000, "year"))

    def test_a_code_that_touches_its_figure_and_a_dash_for_the_cents(self):
        self.assertEqual(read("Salary Range:\nCHF93,800.00 - CHF174,200.00", "CH"), ("CHF", 93800, 174200, "year"))
        self.assertEqual(read("Nástupní plat: 180,-/h", "CZ"), ("CZK", 180, 180, "hour"))
        self.assertIsNone(read("En heltidstjänst på 40/h per vecka, lön enligt avtal", "SE"))
        self.assertEqual(read("Une rémunération qui reconnaît votre valeur\n• 42 000 € à 45 000 € bruts annuels", "FR"),
                         ("EUR", 42000, 45000, "year"))

    def test_gross_net_and_inferred_period_are_said(self):
        net = extract_pay(job("B2B: 18 000 – 22 000 PLN netto + VAT", "PL"))
        self.assertEqual((net.basis, net.period, net.period_inferred), ("net", "month", True))
        gross = extract_pay(job("Mzda: 2 000 – 2 500 EUR/mesiac brutto", "SK"))
        self.assertEqual((gross.basis, gross.period, gross.period_inferred), ("gross", "month", False))


class OneFooting(unittest.TestCase):
    def test_a_monthly_figure_counts_the_months_the_country_pays(self):
        self.assertEqual(extract_pay(job("€3,000 brutto monatlich Gehalt", "AT")).annual_low_eur, 42000)
        self.assertEqual(extract_pay(job("€3,000 brutto monatlich Gehalt", "DE")).annual_low_eur, 36000)
        self.assertEqual(extract_pay(job("Stipendio €2.000 al mese su 14 mensilità", "IT")).annual_low_eur, 28000)

    def test_other_currencies_become_euros_at_the_given_rates(self):
        pay = extract_pay(job("£40,000 to £50,000 per annum", "GB"), rates={"GBP": 0.8})
        self.assertEqual((pay.annual_low_eur, pay.annual_high_eur), (50000, 62500))

    def test_implausible_years_are_dropped(self):
        self.assertIsNone(annualise(Pay("EUR", 50, 60, "year", "text"), "DE"))       # 60 euros a year
        self.assertIsNone(annualise(Pay("EUR", 20000, 900000, "year", "text"), "DE"))
        self.assertIsNone(annualise(Pay("EUR", 10000, 90000, "year", "text"), "DE"))  # a spread of 9

    def test_label(self):
        self.assertEqual(Pay("EUR", 55000, 65000, "year", "text").label(), "€55,000–65,000 / year")
        self.assertEqual(Pay("PLN", 12000, None, "month", "text").label(), "from PLN 12,000 / month")
        self.assertEqual(Pay("PLN", 18000, 22000, "month", "text", basis="net").label(),
                         "PLN 18,000–22,000 / month (net)")

    def test_ecb_rates(self):
        xml = ("<gesmes:Envelope xmlns:gesmes='http://www.gesmes.org/xml/2002-08-01' "
               "xmlns='http://www.ecb.int/vocabulary/2002-08-01/eurofxref'><Cube><Cube time='2026-12-07'>"
               "<Cube currency='USD' rate='1.0850'/><Cube currency='PLN' rate='4.2410'/></Cube></Cube>"
               "</gesmes:Envelope>")
        self.assertEqual(parse_ecb_rates(xml), {"EUR": 1.0, "USD": 1.085, "PLN": 4.241})


class StatedByTheBoard(unittest.TestCase):
    def test_ashby_salary_component(self):
        comp = {"compensationTierSummary": "€50K – €70K • Offers Equity",
                "summaryComponents": [
                    {"compensationType": "EquityPercentage", "interval": "NONE", "minValue": 0.1, "maxValue": 0.2},
                    {"compensationType": "Salary", "interval": "1 YEAR", "currencyCode": "EUR",
                     "minValue": 50000, "maxValue": 70000}]}
        self.assertEqual(from_ashby(comp), {"currency": "EUR", "min": 50000, "max": 70000,
                                            "interval": "year", "source": "ashby"})
        data = {"jobs": [{"id": "x1", "title": "People Analyst", "location": "Berlin, Germany",
                          "jobUrl": "https://jobs.ashbyhq.com/acme/x1", "descriptionPlain": "SQL.",
                          "compensation": comp}]}
        pay = extract_pay(ats.parse_ashby(data, "Acme")[0])
        self.assertEqual((pay.source, pay.low, pay.high, pay.annual_high_eur), ("ashby", 50000, 70000, 70000))

    def test_lever_salary_range(self):
        stated = from_lever({"currency": "GBP", "interval": "per-year-salary", "min": 45000, "max": 55000})
        self.assertEqual(stated["interval"], "year")
        self.assertIsNone(from_lever({"currency": "EUR", "interval": "one-time", "min": 1000, "max": 1000}))
        data = [{"id": "a", "text": "HR Advisor", "hostedUrl": "https://jobs.lever.co/acme/a",
                 "categories": {"location": "London, United Kingdom"}, "descriptionPlain": "Case work.",
                 "salaryRange": {"currency": "GBP", "interval": "per-year-salary", "min": 45000, "max": 55000}}]
        self.assertEqual(extract_pay(ats.parse_lever(data, "Acme")[0]).label(), "£45,000–55,000 / year")

    def test_adzuna_drops_its_own_predictions(self):
        self.assertIsNone(from_adzuna({"salary_min": 40000, "salary_max": 50000, "salary_is_predicted": "1"}, "EUR"))
        data = {"results": [{"id": "1", "title": "HR Advisor", "company": {"display_name": "Acme"},
                             "location": {"display_name": "Amsterdam"}, "redirect_url": "https://example.com/1",
                             "description": "HR.", "salary_min": 48000, "salary_max": 56000,
                             "salary_is_predicted": "0"}]}
        self.assertEqual(extract_pay(feeds.parse_adzuna(data, "nl")[0]).label(), "€48,000–56,000 / year")

    def test_a_hostile_currency_field_is_not_passed_on(self):
        stated = from_ashby({"summaryComponents": [{"compensationType": "Salary", "interval": "1 YEAR",
                                                    "currencyCode": "<img src=x onerror=alert(1)>",
                                                    "minValue": 50000, "maxValue": 60000}]})
        self.assertEqual(stated["currency"], "")
        posting = job("A role in Berlin.", raw={"pay": stated})
        self.assertEqual(extract_pay(posting).currency, "EUR")         # the country's money, nothing else

    def test_the_board_wins_over_the_text(self):
        posting = job("Salary €30,000 per year", raw={"pay": {"currency": "EUR", "min": 50000, "max": 60000,
                                                              "interval": "year", "source": "lever"}})
        self.assertEqual(extract_pay(posting).low, 50000)


if __name__ == "__main__":
    unittest.main()
