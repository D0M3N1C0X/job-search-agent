"""The pay a posting states, read from the board's own fields or from its text.

Since the EU Pay Transparency Directive (Directive (EU) 2023/970, to be in
national law by 7 June 2026) more postings name a range, and a posting that
does is worth knowing about before reading it. This module finds that range
and puts it on one footing: currency, low and high, the period it is quoted
for, and the same figures as a gross year in euros so postings in different
countries can be compared.

What it will not do is guess. A figure is kept only when the posting says it
is pay (a currency next to a word such as salary, Gehalt, RAL or
wynagrodzenie, or a period such as "per month"), when it is not a bonus, a
budget or a company's revenue, and when the year it implies is a plausible
salary. A predicted salary from an aggregator is not a stated one and is
dropped. Every conversion that is an estimate says so: `period_inferred` when
the posting gave no period, and the rates are reference rates, not today's.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET  # noqa: S405 - parses the ECB's own feed, fetched over https
from dataclasses import asdict, dataclass
from typing import Any

# Euro area, plus Bulgaria from 1 January 2026.
_EURO = {"AT", "BE", "BG", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR", "IE", "IT", "LT", "LU", "LV",
         "MT", "NL", "PT", "SI", "SK"}
LOCAL_CURRENCY = {**{c: "EUR" for c in _EURO}, "PL": "PLN", "GB": "GBP", "UK": "GBP", "CH": "CHF",
                  "LI": "CHF", "SE": "SEK", "NO": "NOK", "DK": "DKK", "CZ": "CZK", "HU": "HUF",
                  "RO": "RON", "IS": "ISK", "US": "USD"}

# Units of each currency per euro. Approximate ECB reference rates (mid-2025):
# good enough to put postings side by side, not to quote. The nightly feed
# replaces them with the day's rates (`parse_ecb_rates`).
REFERENCE_RATES = {"EUR": 1.0, "PLN": 4.25, "GBP": 0.85, "CHF": 0.94, "SEK": 11.0, "NOK": 11.6,
                   "DKK": 7.46, "CZK": 24.8, "HUF": 400.0, "RON": 5.05, "ISK": 145.0, "USD": 1.15}
RATES_NOTE = "approximate ECB reference rates, mid-2025"

# Months paid in a year where a monthly figure usually means more than twelve.
_PAYMENTS_PER_YEAR = {"AT": 14, "PT": 14, "GR": 14, "IT": 13}
HOURS_PER_YEAR = 2080   # 40 hours x 52 weeks
DAYS_PER_YEAR = 220

# A gross year below or above these, in euros, is not a salary read correctly.
ANNUAL_FLOOR_EUR = 6_000
ANNUAL_CEILING_EUR = 600_000
MAX_SPREAD = 4.0        # high / low: a wider "range" is two different numbers
# "35.000 € brutto monatlich", "€ 28.000,00 lordi mensili": between these many euros a month, the figure is the year's.
YEAR_CALLED_MONTH_EUR = (20_000, 150_000)


@dataclass(slots=True)
class Pay:
    currency: str
    low: float | None
    high: float | None
    period: str                 # year | month | week | day | hour
    source: str                 # the board's own field, or "text"
    period_inferred: bool = False
    basis: str = ""             # gross | net | "" (not said)
    annual_low_eur: int | None = None
    annual_high_eur: int | None = None
    snippet: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def label(self) -> str:
        """"€50,000–70,000 / year", "from PLN 12,000 / month"."""
        def fmt(v: float) -> str:
            return f"{v:,.0f}" if v >= 100 else f"{v:,.2f}".rstrip("0").rstrip(".")
        cur = {"EUR": "€", "GBP": "£", "USD": "$"}.get(self.currency, self.currency + " ")
        if self.low is not None and self.high is not None and self.low != self.high:
            amount = f"{cur}{fmt(self.low)}–{fmt(self.high)}"
        elif self.low is not None and self.high is None:
            amount = f"from {cur}{fmt(self.low)}"
        elif self.high is not None and self.low is None:
            amount = f"up to {cur}{fmt(self.high)}"
        else:
            amount = f"{cur}{fmt(self.low or self.high or 0)}"
        return f"{amount} / {self.period}" + (" (net)" if self.basis == "net" else "")


# ------------------------------------------------------------ structured

_INTERVALS = {
    # Ashby: "1 YEAR", "1 MONTH", "1 HOUR"; Lever: "per-year-salary", "per-hour-wage"
    "year": "year", "annual": "year", "yearly": "year",
    "month": "month", "monthly": "month",
    "week": "week", "weekly": "week",
    "day": "day", "daily": "day",
    "hour": "hour", "hourly": "hour",
}


def _interval(value: Any) -> str:
    for word in re.findall(r"[a-z]+", str(value or "").lower()):
        if word in _INTERVALS:
            return _INTERVALS[word]
    return ""


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _code(value: Any) -> str:
    """An ISO 4217 code, or "": a board's field is written by strangers like the rest of the posting."""
    code = str(value or "").strip().upper()
    return code if re.fullmatch(r"[A-Z]{3}", code) else ""


def from_ashby(compensation: Any) -> dict[str, Any] | None:
    """Ashby's `compensation` object (requested with includeCompensation=true)."""
    if not isinstance(compensation, dict):
        return None
    for part in compensation.get("summaryComponents") or []:
        if not isinstance(part, dict) or str(part.get("compensationType", "")).lower() != "salary":
            continue
        low, high = _number(part.get("minValue")), _number(part.get("maxValue"))
        if low is None and high is None:
            continue
        return {"currency": _code(part.get("currencyCode")), "min": low, "max": high,
                "interval": _interval(part.get("interval")), "source": "ashby"}
    return None


def from_lever(salary_range: Any) -> dict[str, Any] | None:
    """Lever's `salaryRange` object: currency, interval, min, max."""
    if not isinstance(salary_range, dict):
        return None
    interval = _interval(salary_range.get("interval"))
    low, high = _number(salary_range.get("min")), _number(salary_range.get("max"))
    if not interval or (low is None and high is None):   # "one-time" is not pay for a period
        return None
    return {"currency": _code(salary_range.get("currency")), "min": low, "max": high,
            "interval": interval, "source": "lever"}


def from_adzuna(item: Any, currency: str) -> dict[str, Any] | None:
    """Adzuna's salary_min / salary_max, annual. A predicted salary is Adzuna's estimate, not the
    employer's figure, so it is dropped."""
    if not isinstance(item, dict) or str(item.get("salary_is_predicted", "0")) == "1":
        return None
    low, high = _number(item.get("salary_min")), _number(item.get("salary_max"))
    if low is None and high is None:
        return None
    return {"currency": currency, "min": low, "max": high, "interval": "year", "source": "adzuna"}


# ------------------------------------------------------------------ text

_CUR = (r"€|£|\$|\beur(?:os?)?\b|\bgbp\b|\busd\b|\bpln\b|zł|\bzl\b|\bzłotych\b|\bchf\b|\bfr\.|"
        r"\bsek\b|\bnok\b|\bdkk\b|\bkr\b\.?|\bczk\b|kč|\bhuf\b|\bft\b|\bron\b|\blei\b|\bisk\b")
_AMT = (r"\d{1,3}(?:[ .,'  ]\d{3})+(?:[.,]\d{1,2})?(?:\s?[kK]\b)?"
        r"|\d+(?:[.,]\d+)?(?:\s?[kK]\b)?")
_TO = r"\s*(?:-|–|—|to|bis|und|a|à|et|do|tot|en|till|until|och|og|e|and|y|až)\s*"
_RANGE = re.compile(
    rf"(?P<c1>{_CUR})?\s?(?P<a1>{_AMT})\s?(?P<c2>{_CUR})?"
    rf"(?:{_TO}(?P<c3>{_CUR})?\s?(?P<a2>{_AMT})\s?(?P<c4>{_CUR})?)?",
    re.I,
)

_PAY_WORDS = re.compile(
    r"salar|\bpay\b|\bpaid\b|compensation|remuneration|\bwage|\bbase\b|\bote\b|gross|"
    r"brutto|gehalt|vergütung|verguetung|\blohn|entgelt|\bral\b|retribuzion|stipendio|compenso|lordo|"
    r"salaire|rémunération|remuneration|\bbrut\b|salario|sueldo|retribuci|\bbruto|"
    r"wynagrodzeni|pensj|widełki|\bnetto\b|\bb2b\b|\buop\b|salaris|\bloon\b|\blön|\bløn|\bmzda|\bplat\b|"
    r"fizetés|bérezés|salariu|salário|remuneraç|vencimento",
    re.I,
)
_NOT_PAY_AFTER = re.compile(
    r"^\s{0,2}(?!(?:plus|and|und|e|et|y|oraz)\b)(?:[\w-]+\s){0,3}(?:bonus|\w*prämie|budget|allowance|voucher|reimburs|relocation|equity|stock|"
    r"options|revenue|funding|raised|turnover|umsatz|fatturato|chiffre|valuation|arr\b|investment|"
    r"customers|users|employees|million|billion|bn\b|mln|mld|mio\b|mrd|m\b|b\b)",
    re.I,
)
# Words just after a figure that make it money to spend, not pay: "€20,000 per year to spend on tools".
_SPEND_AFTER = re.compile(r"to spend|spending|budget|allowance|stipend|reimburs|voucher|referral", re.I)
_YEAR = re.compile(r"(?:19|20)\d\d")
_NOT_PAY_BEFORE = re.compile(
    r"(?:bonus|budget|allowance|revenue|funding|raised|turnover|umsatz|fatturato|valuation|"
    r"investment|series [a-e]|grant|stipend for|reimburse\w*|equity|rsus?|stock|shares|refresh)\W{0,12}$",
    re.I,
)
# A perk or a target named in the same breath, a few words before the figure: "Bruto bonus van max €500",
# "Relocation support: up to €2,500", "Rewards (£250, £500, £750", "buoni pasto €8", "quotas of $600K". A
# comma, a stop or a word for pay in between ends the breath ("bonus, base salary €40,000").
_PERK_BEFORE = re.compile(
    r"(?:\w*bonus\w*|budgets?|quotas?|rewards?|vouchers?|\bhra\b|buoni pasto|ti(?:ckets?|tres?)[ -]restaurants?|maaltijdcheques?|"
    r"essensgutschein\w*|premio|premie|capex|regres|božičnic\w*|relocation|umzug\w*|reubicación|ricollocazione|trasferimento)"
    r"(?:[ \-:('’]{1,3}(?!(?:salar|pay\b|base|gross|brutto|gehalt|lohn|ral\b|retribu|stipend|salair|sueldo|wynagr|loon\b|lön|løn))[^\W\d_]+){0,5}"
    r"[ :(]{0,3}(?:[€£$]\s?\d+(?:[.,]\d+)*(?:\s?k)?[ ,/]+)*$",
    re.I,
)
# Paid once, or now and then: "Prime d'intéressement : 1000€", "Startprämie in Höhe von 1.000 EUR", "referral scheme
# (£1,000)". Only against a lone figure the size of a month's pay: "13,5 mois et des primes diverses (entre 26 et 30K€)"
# is the year's.
_ONE_OFF = re.compile(r"(?:\w*prämien?|\bprimes?|\breferral|\bpolecenia|panier repas)(?:[ \-–:('’]{1,3}[^\W\d_]+){0,5}[ \-–:(]{0,3}$", re.I)
# "38,75 uur per week", "40 hours a week": the hours of the job, not the period of its pay.
_WORKING_HOURS = re.compile(
    r"\d+(?:[.,]\d+)?\s?(?:-\s?\d+(?:[.,]\d+)?\s?)?(?:h|hrs?|hours?|uur|uren|std\.?|stunden|ore|heures|horas|godzin|timmar|timer)\b"
    r"\.?\s?(?:/|per|pro|a|à|par|por|alla|in der|i|na|w)?\s?(?:week|wk|woche|settiman\w+|semaine|semana|tydzień|tygodniowo|vecka|uge)\b",
    re.I,
)
# Where the words about a figure stop: a period after "plus" or a new bullet belongs to something else
# ("ab 44000 €* - plus attraktiven monatlichen Benefits" is a yearly figure).
_CLAUSE_END = re.compile(r"\s(?:plus|zzgl\.?|zuzüglich|oltre a|en plus|in addition)\b|\+|•|;|\.\s|\n", re.I)
_SENTENCE_START = re.compile(r"•|;|\.\s|\n")
# "5 .800,00 €": a stray space inside a figure.
_STRAY_SPACE = re.compile(r"(?<=\d) \.(?=\d{3}\b)")
_PERIODS = [
    ("year", r"per\s+(?:annum|year)|\bp\.?\s?a\.?(?=\W|$)|annual|yearly|/\s?(?:year|yr|jahr|anno|an|año|rok|jaar|år)\b|"
             r"jährlich|jaehrlich|im jahr|pro jahr|jahresgehalt|\bral\b|annu[oa]|all'anno|l'anno|par an\b|annuel|"
             r"al año|anual|por ano|rocznie|w skali roku|per jaar|jaarlijks|årlig|om året|ročně|évi"),
    ("month", r"per\s+month|monthly|/\s?(?:month|mo|monat|mese|mois|mes|mies|maand|månad|mån|md|mesiac|měsíc|lună|luna|hó)\b|"
              r"monatlich|"
              r"im monat|pro monat|monatsgehalt|mensil(?!it)|al mese|par mois|mensuel|al mes|mensual|"
              r"miesięcznie|miesiecznie|mies\.|per maand|maandelijks|i månaden|månadslön|månedlig|měsíčně|havi|"
              r"mensal|mensais|por mês"),
    ("week", r"per\s+week|weekly|/\s?(?:week|wk|woche)\b|wöchentlich|a settimana|par semaine"),
    ("day", r"per\s+day|daily rate|day rate|/\s?(?:day|tag|giorno|jour|día|dzień)\b|tagessatz|al giorno|par jour|"
            r"por día|dziennie"),
    ("hour", r"per\s+hour|hourly|/\s?(?:h|hr|hour|std|stunde|ora|heure|hora|godz)\b|stündlich|pro stunde|"
             r"all'ora|de l'heure|por hora|na godzinę|za godzinę"),
]
_NET = re.compile(r"\bnet(?:to|o)?\b|na rękę|na reke", re.I)
_GROSS = re.compile(r"\bgross\b|brutto|bruttó|\bbrut\b|\bbruto|lordo", re.I)
_LOW_ONLY = re.compile(
    r"(?:from|starting at|starting from|at least|minimum|min\.?|\bab\b|mindestens|mindest(?:gehalt|entgelt|lohn)(?:\s+\w+){0,3}|"
    r"\bda\b|a partire da|à partir de|desde|\bod\b|vanaf|fr\.?\s?o\.?\s?m\.?)\W{0,12}$",
    re.I,
)
_HIGH_ONLY = re.compile(r"(?:up to|max\.?|maximum|bis zu|fino a|jusqu'à|hasta|\bdo\b|tot)\W{0,12}$", re.I)
_PAYMENTS = re.compile(r"\b(1[2-5])\s*(?:mensilit|pagas|gehälter|monatsgehälter|salaries|monthly)", re.I)

_SYMBOLS = {"€": "EUR", "£": "GBP", "$": "USD", "zł": "PLN", "zl": "PLN", "złotych": "PLN", "fr.": "CHF",
            "kč": "CZK", "ft": "HUF", "lei": "RON", "euro": "EUR", "euros": "EUR"}


_KRONA = {"SE": "SEK", "NO": "NOK", "DK": "DKK", "IS": "ISK"}


def _currency(symbol: str | None, country: str) -> str:
    """The currency a sign or code names; "kr" is the krona of the posting's country."""
    if not symbol:
        return ""
    sign = symbol.strip().lower()
    sign = sign if sign == "fr." else sign.rstrip(".")
    if sign in _SYMBOLS:
        return _SYMBOLS[sign]
    if sign == "kr":
        return _KRONA.get(country, "")
    return sign.upper() if len(sign) == 3 and sign.isalpha() else ""


def parse_amount(token: str) -> float | None:
    """'50,000' 50000 · '50.000' 50000 · '4.500,00' 4500 · '55k' 55000 · '3.5' 3.5 · "100'000" 100000."""
    text = token.strip()
    thousands = 1
    if text[-1:] in "kK":
        thousands = 1000
        text = text[:-1].strip()
    text = text.replace(" ", " ").replace(" ", " ")
    decimals = ""
    match = re.search(r"[.,](\d{1,2})$", text)
    if match and not re.search(r"[ .,']\d{3}$", text):
        decimals = match.group(1)
        text = text[: match.start()]
    digits = re.sub(r"[ .,']", "", text)
    if not digits.isdigit():
        return None
    value = float(digits + ("." + decimals if decimals else ""))
    return value * thousands if value else None


def _period_near(after: str, before: str) -> str:
    """The period named next to a figure: after it first, then before it, each within its own clause."""
    cut = _CLAUSE_END.search(after)
    after = after[: cut.start()] if cut else after
    starts = list(_SENTENCE_START.finditer(before))
    before = before[starts[-1].end():] if starts else before
    for window in (after, before):
        best: tuple[int, str] | None = None
        for name, pattern in _PERIODS:
            found = re.search(pattern, window, re.I)
            if found and (best is None or found.start() < best[0]):
                best = (found.start(), name)
        if best:
            return best[1]
    return ""


def _inferred_period(value: float, currency: str) -> str:
    """No period given: the size of the figure says it, in the currency's own scale."""
    in_eur = value / REFERENCE_RATES.get(currency, 1.0)
    if in_eur >= 12_000:
        return "year"
    if in_eur >= 600:
        return "month"
    if in_eur >= 120:
        return "day"
    return "hour"


def _candidates(text: str, country: str) -> list[Pay]:
    found: list[Pay] = []
    local = LOCAL_CURRENCY.get(country.upper(), "")
    text = _STRAY_SPACE.sub(".", text)
    for m in _RANGE.finditer(text):
        a1, a2 = m.group("a1"), m.group("a2")
        tokens = [m.group(k) for k in ("c1", "c2", "c3", "c4")]
        # A code beats a sign: "$43,500 - $45,000 PLN" is in zloty.
        named = sorted((t for t in tokens if t), key=lambda t: not t.strip().isalpha())
        currency = next((c for c in (_currency(t, country) for t in named) if c), "")
        before, after = text[max(0, m.start() - 90): m.start()], text[m.end(): m.end() + 70]
        if m.start() > 90:      # half a word is another word: "gene|ral ledger" is not a RAL
            before = re.sub(r"^\w+", "", before)
        context = before[-90:] + " " + after[:50]
        said_pay = bool(_PAY_WORDS.search(context))
        period = _period_near(_WORKING_HOURS.sub(" ", after)[:40], _WORKING_HOURS.sub(" ", before)[-70:])
        bare = not currency
        if bare:
            # A bare number is pay only when the posting says so in so many words, in the country's money,
            # and is not a year ("Start date: March 2027 - Salary: 1000€").
            if not (said_pay and local and (period or re.search(r"\bral\b", context, re.I))):
                continue
            if _YEAR.fullmatch(a1.strip()) and (not m.group("a2") or _YEAR.fullmatch(m.group("a2").strip())):
                continue
            currency = local
        if not (said_pay or period):
            continue
        if (_NOT_PAY_AFTER.search(after) or _NOT_PAY_BEFORE.search(before) or _PERK_BEFORE.search(before)
                or _SPEND_AFTER.search(after[:25])):
            continue
        v1 = parse_amount(a1)
        v2 = parse_amount(a2) if a2 else None
        if v1 is None:
            continue
        # "30-35k": the k on the second figure belongs to both.
        if v2 is not None and a2 and a2.strip()[-1:] in "kK" and a1.strip()[-1:] not in "kK" and v1 < 1000:
            v1 *= 1000
        low: float | None
        high: float | None
        if v2 is None:
            if _HIGH_ONLY.search(before):
                low, high = None, v1
            elif _LOW_ONLY.search(before):
                low, high = v1, None
            else:
                low = high = v1
        else:
            low, high = sorted((v1, v2))
        if v2 is None and re.search(r"\bral\b", context, re.I) and 12 <= v1 < 1000:
            # "RAL 35" in an Italian posting means thousands; "€8" next to it is a meal voucher
            low, high = (low * 1000 if low else None), (high * 1000 if high else None)
        inferred = not period
        period = period or _inferred_period(low or high or 0, currency)
        said = _SENTENCE_START.split(before)[-1]
        if inferred and period == "month" and (_ONE_OFF.search(before) or (low is None and not _PAY_WORDS.search(said))):
            continue    # "Pflegekräfte bis zu max. 2.000 EUR", with no word of a salary or a month: for whoever signs
        if inferred and period in ("hour", "day"):
            continue    # an hourly or daily figure is stated as one; a small bare number is a placeholder
        window = before[-60:] + " " + after[:60]
        basis = "net" if _NET.search(window) and not _GROSS.search(window) else ("gross" if _GROSS.search(window) else "")
        found.append(Pay(currency=currency, low=low, high=high, period=period, source="text" if not bare else "text-bare",
                         period_inferred=inferred, basis=basis,
                         snippet=re.sub(r"\s+", " ", text[max(0, m.start() - 40): m.end() + 30]).strip()))
    return found


# --------------------------------------------------------------- footing

def payments_per_year(country: str, text: str = "") -> int:
    stated = _PAYMENTS.search(text or "")
    if stated:
        return int(stated.group(1))
    return _PAYMENTS_PER_YEAR.get(country.upper(), 12)


def annualise(pay: Pay, country: str, text: str = "", rates: dict[str, float] | None = None) -> Pay | None:
    """Fill in the gross year in euros, or None when the figures cannot be a salary."""
    rate = (rates or REFERENCE_RATES).get(pay.currency) or REFERENCE_RATES.get(pay.currency)
    if not rate:
        return None
    if pay.period == "month" and YEAR_CALLED_MONTH_EUR[0] <= (pay.low or pay.high or 0) / rate <= YEAR_CALLED_MONTH_EUR[1]:
        pay.period, pay.period_inferred = "year", True
    factor = {"year": 1, "month": payments_per_year(country, text), "week": 52,
              "day": DAYS_PER_YEAR, "hour": HOURS_PER_YEAR}[pay.period]
    lows = pay.low * factor / rate if pay.low else None
    highs = pay.high * factor / rate if pay.high else None
    for value in (lows, highs):
        if value is not None and not ANNUAL_FLOOR_EUR <= value <= ANNUAL_CEILING_EUR:
            return None
    if lows and highs and highs / lows > MAX_SPREAD:
        return None
    pay.annual_low_eur = round(lows) if lows else None
    pay.annual_high_eur = round(highs) if highs else None
    return pay


def extract_pay(job: Any, rates: dict[str, float] | None = None) -> Pay | None:
    """The pay a job states: the board's own field first, then its text."""
    country = (getattr(job, "country", "") or "").upper()
    text = "\n".join(filter(None, [getattr(job, "title", ""), getattr(job, "description", "")]))
    raw = getattr(job, "raw", None) or {}
    stated = raw.get("pay") if isinstance(raw, dict) else None
    if isinstance(stated, dict) and stated.get("interval"):
        currency = _code(stated.get("currency")) or LOCAL_CURRENCY.get(country, "")
        pay = Pay(currency=currency, low=_number(stated.get("min")), high=_number(stated.get("max")),
                  period=stated["interval"], source=str(stated.get("source") or "board"))
        if pay.low is not None and pay.high is not None and pay.low > pay.high:
            pay.low, pay.high = pay.high, pay.low
        result = annualise(pay, country, text, rates)
        if result:
            return result
    # A figure with its currency beside it beats one that only borrows the country's.
    candidates = sorted(_candidates(text, country), key=lambda p: p.source == "text-bare")
    for pay in candidates:
        result = annualise(pay, country, text, rates)
        if result:
            result.source = "text"
            return result
    return None


def parse_ecb_rates(xml_text: str) -> dict[str, float]:
    """The ECB's daily reference rates (eurofxref-daily.xml): units of each currency per euro."""
    rates = {"EUR": 1.0}
    root = ET.fromstring(xml_text)  # noqa: S314 - the ECB's own feed, no entities
    for cube in root.iter():
        if cube.tag.endswith("Cube") and cube.get("currency") and cube.get("rate"):
            try:
                rates[str(cube.get("currency"))] = float(str(cube.get("rate")))
            except ValueError:
                continue
    return rates
