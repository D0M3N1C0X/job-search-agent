"""A small ESCO, in the crawl's dump format, packed into a temporary folder for the tests.

Synthetic: the shapes and the kind of names ESCO has, not its data. Eleven
occupations across five sectors, names in English, German, Italian and Polish.
A skill in more than three occupations counts as generic here (one in twenty
of the real ~3,000), so only "work in teams" is.
"""

import atexit
import json
import shutil
import tempfile
from pathlib import Path

from jsa import esco_build

ISCO = esco_build.ISCO_PREFIX
OCC = esco_build.OCCUPATION_PREFIX
SKILL = esco_build.SKILL_PREFIX

SKILLS = {
    # uuid: (type, {lang: [names]})
    "labour-law": ("knowledge", {"en": ["labour law", "employment law"], "de": ["Arbeitsrecht"],
                                 "it": ["diritto del lavoro"], "pl": ["prawo pracy"]}),
    "hr-policy": ("skill", {"en": ["apply HR policies", "HR policy"], "de": ["Personalrichtlinien anwenden"]}),
    "grievances": ("skill", {"en": ["manage employee grievances"]}),
    "payroll": ("knowledge", {"en": ["payroll"], "de": ["Lohnabrechnung"], "it": ["paghe"]}),
    "personnel-management": ("knowledge", {"en": ["personnel management"], "de": ["Personalmanagement"]}),
    "recruitment": ("skill", {"en": ["recruit employees", "recruitment"], "it": ["selezione del personale"]}),
    "hris": ("knowledge", {"en": ["HR information systems", "HRIS"]}),
    "python": ("knowledge", {"en": ["Python"]}),
    "sql": ("knowledge", {"en": ["SQL"]}),
    "software-design": ("skill", {"en": ["create software design", "software design"]}),
    "debugging": ("skill", {"en": ["debug software", "debugging"]}),
    "statistics": ("knowledge", {"en": ["statistics"], "de": ["Statistik"]}),
    "accounting": ("knowledge", {"en": ["accounting", "bookkeeping"], "de": ["Buchhaltung"],
                                 "pl": ["księgowość"]}),
    "tax": ("knowledge", {"en": ["tax legislation", "tax law"], "it": ["diritto tributario"]}),
    "patient-care": ("skill", {"en": ["provide nursing care", "patient care"], "de": ["Patientenversorgung"]}),
    "teamwork": ("skill", {"en": ["work in teams"]}),
}

# uuid: (code, broader, {lang: [preferred, alternatives...]}, essential, optional)
OCCUPATIONS = {
    "hr-officer": ("2423.3", ISCO + "2423",
                   {"en": ["human resources officer", "HR officer", "personnel officer", "HR advisor"],
                    "de": ["Personalreferent/Personalreferentin", "Personalsachbearbeiter/Personalsachbearbeiterin"],
                    "it": ["addetto alle risorse umane/addetta alle risorse umane"],
                    "pl": ["specjalista do spraw kadr/specjalistka do spraw kadr"]},
                   ["labour-law", "hr-policy", "grievances", "teamwork"], ["payroll", "hris", "recruitment"]),
    "hr-case-officer": ("2423.3.1", OCC + "hr-officer", {"en": ["employee relations officer"]},
                        ["labour-law", "grievances"], []),
    "recruiter": ("2423.6", ISCO + "2423", {"en": ["recruitment consultant", "recruiter", "talent acquisition specialist"],
                                            "de": ["Personalvermittler/Personalvermittlerin"]},
                  ["recruitment", "teamwork"], ["hris"]),
    "hr-manager": ("1212.1", ISCO + "1212", {"en": ["human resources manager", "HR manager", "head of HR"],
                                             "de": ["Personalleiter/Personalleiterin"]},
                   ["personnel-management", "labour-law", "teamwork"], ["recruitment"]),
    "developer": ("2512.4", ISCO + "2512", {"en": ["software developer", "software engineer", "programmer"],
                                            "de": ["Softwareentwickler/Softwareentwicklerin"],
                                            "pl": ["programista/programistka"]},
                  ["software-design", "debugging", "teamwork"], ["python", "sql"]),
    "data-analyst": ("2511.3", ISCO + "2511", {"en": ["data analyst", "data analytics specialist"],
                                               "de": ["Datenanalyst/Datenanalystin"]},
                     ["statistics", "sql", "teamwork"], ["python"]),
    "accountant": ("2411.1", ISCO + "2411", {"en": ["accountant", "chartered accountant"],
                                             "de": ["Buchhalter/Buchhalterin"],
                                             "it": ["contabile"], "pl": ["księgowy/księgowa"]},
                   ["accounting", "tax", "teamwork"], ["payroll"]),
    "tax-advisor": ("2411.2", ISCO + "2411", {"en": ["tax advisor", "tax consultant"],
                                              "it": ["consulente fiscale"]},
                    ["tax", "accounting", "teamwork"], []),
    "nurse": ("2221.1", ISCO + "2221", {"en": ["nurse responsible for general care", "registered nurse", "nurse"],
                                        "de": ["Pflegefachkraft", "Krankenpfleger/Krankenschwester"]},
              ["patient-care", "teamwork"], []),
    "hr-assistant": ("4416.1", ISCO + "4416", {"en": ["human resources assistant", "HR assistant",
                                                      "personnel assistant"],
                                               "de": ["Personalassistent/Personalassistentin"]},
                     ["hr-policy", "payroll", "teamwork"], ["hris"]),
    "team-player": ("9999.1", ISCO + "9999", {"en": ["general worker"]}, ["teamwork"], []),
}

# A market list of the fixture's own: tests do not depend on the real jsa/data/market_titles.json.
MARKET = {"2423.3": {"en": ["hr advisor", "personnel assistant"], "de": ["hr referentin"]},
          "2221.1": {"en": ["nurse"]}, "0000.0": {"en": ["no such occupation"]}}

GROUPS = {
    "1": "Managers", "12": "Administrative and commercial managers", "121": "Business services managers",
    "1212": "Human resource managers", "2": "Professionals", "22": "Health professionals",
    "222": "Nursing professionals", "2221": "Nursing professionals", "24": "Business professionals",
    "241": "Finance professionals", "2411": "Accountants", "242": "Administration professionals",
    "2423": "Personnel and careers professionals", "25": "ICT professionals",
    "251": "Software and applications developers and analysts", "2511": "Systems analysts",
    "2512": "Software developers", "9": "Elementary occupations", "99": "Other", "999": "Other",
    "9999": "Other elementary workers", "4": "Clerical support workers", "44": "Other clerical support workers",
    "441": "Other clerical support workers", "4416": "Personnel clerks",
}


def dump():
    return {
        "source": esco_build.API, "version": "v-test", "built": "2026-12-07",
        "groups": {ISCO + code: {"code": code, "labels": {"en": [name]}} for code, name in GROUPS.items()},
        "occupations": {OCC + uuid: {"code": code, "broader": [broader], "labels": names,
                                     "essential": sorted(SKILL + s for s in ess),
                                     "optional": sorted(SKILL + s for s in opt)}
                        for uuid, (code, broader, names, ess, opt) in OCCUPATIONS.items()},
        "skills": {SKILL + uuid: {"type": kind, "labels": names} for uuid, (kind, names) in SKILLS.items()},
    }


_PACKED = None


def packed() -> Path:
    """The fixture packed once per test run; read-only for the tests."""
    global _PACKED
    if _PACKED is None:
        folder = Path(tempfile.mkdtemp(prefix="jsa-esco-"))
        atexit.register(shutil.rmtree, folder, True)
        esco_build.pack(dump(), folder, ["en", "de", "it", "pl"])
        (folder / "market_titles.json").write_text(json.dumps({"titles": MARKET}), encoding="utf-8")
        _PACKED = folder
    return _PACKED
