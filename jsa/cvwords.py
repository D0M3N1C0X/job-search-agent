"""The words a CV is written with: headings, months, levels, languages, trades and towns.

Data for `cvimport`, which holds the reading itself. The product is for people leaving Italy, so Italian is covered
in full (the Europass forms, old and new, the words of a CV typed at home) and seven other languages for the headings,
dates and levels a CV from them uses. Everything is compared without accents, capitals or punctuation unless it says so.
"""

from __future__ import annotations

import re

# Section headings, matched on a whole line and compared as letters only: "Doświadczenie zawodowe" is
# "doswiadczeniezawodowe". "personal" is the block of name and contacts, which reads as the top of the CV does.
SECTIONS: dict[str, list[str]] = {
    "personal": ["informazioni personali", "dati personali", "dati anagrafici", "anagrafica", "contatti", "contatto",
                 "recapiti", "i miei contatti", "personal information", "personal details", "personal data", "contact",
                 "contacts", "contact details", "contact information", "contact me", "personliche daten", "kontakt",
                 "kontaktdaten", "coordonnees", "informations personnelles", "datos personales", "contacto",
                 "dane osobowe", "dane kontaktowe", "persoonlijke gegevens", "contactgegevens", "dados pessoais",
                 "contato"],
    "summary": ["profile", "summary", "professional summary", "about", "about me", "personal statement",
                "personal profile", "professional profile", "career objective", "career summary", "executive summary",
                "objective", "profilo", "sommario", "chi sono", "su di me", "profilo professionale",
                "profilo personale", "profilo sintetico", "presentazione", "breve presentazione", "riepilogo",
                "sintesi", "sintesi professionale", "obiettivo", "obiettivi", "obiettivo professionale",
                "obiettivi professionali", "profil", "kurzprofil", "zusammenfassung", "uber mich",
                "resume", "a propos", "perfil", "perfil profesional", "resumen", "sobre mi",
                "podsumowanie", "o mnie", "profiel", "samenvatting", "over mij", "resumo", "sobre mim"],
    "experience": ["experience", "work", "professional experience", "work experience", "working experience",
                   "relevant experience", "employment", "employment history", "work history", "career history",
                   "professional background", "internships", "esperienza", "esperienze",
                   "esperienza professionale", "esperienze professionali", "esperienza lavorativa",
                   "esperienze lavorative", "esperienza di lavoro", "esperienze di lavoro",
                   "principali esperienze", "principali esperienze lavorative", "principali esperienze professionali",
                   "precedenti esperienze lavorative", "esperienze lavorative e tirocini",
                   "esperienze professionali e tirocini", "esperienze maturate", "percorso professionale",
                   "percorso lavorativo", "carriera", "carriera professionale", "storia lavorativa",
                   "attivita lavorativa", "attivita professionale", "tirocini", "stage e tirocini",
                   "tirocini e stage", "berufserfahrung", "erfahrung", "beruflicher werdegang", "werdegang",
                   "praxiserfahrung", "experience professionnelle", "experiences professionnelles",
                   "parcours professionnel", "experiencia", "experiencia profesional", "experiencia laboral",
                   "doswiadczenie", "doswiadczenie zawodowe", "przebieg kariery", "werkervaring", "ervaring",
                   "loopbaan", "experiencia profissional"],
    "education": ["education", "academic background", "education and training", "education & qualifications",
                  "education and qualifications", "qualifications", "academic qualifications", "formazione",
                  "istruzione", "istruzione e formazione", "formazione e istruzione", "titolo di studio",
                  "titoli di studio", "studi", "studi e formazione", "percorso di studi", "percorso formativo",
                  "percorso accademico", "formazione accademica", "formazione scolastica", "formazione professionale",
                  "formazione e corsi", "corsi", "corsi di formazione", "ausbildung", "bildung",
                  "bildungsweg", "studium", "formation", "education et formation", "etudes", "educacion", "formacion",
                  "formacion academica", "estudios", "wyksztalcenie", "edukacja", "opleiding",
                  "opleidingen", "educacao", "formacao", "formacao academica"],
    "skills": ["skills", "core skills", "technical skills", "key skills", "top skills", "it skills",
               "digital skills", "hard skills", "soft skills", "skills and tools", "skills & tools", "tools",
               "technologies", "tech stack", "competencies", "key competencies", "expertise", "areas of expertise",
               "job related skills", "personal skills", "communication skills",
               "organisational skills", "organisational / managerial skills", "competenze",
               "competenze tecniche", "competenze chiave", "competenze principali", "principali competenze",
               "competenze professionali", "competenze digitali", "competenze informatiche",
               "competenze personali", "competenze trasversali", "competenze organizzative",
               "competenze organizzative e gestionali", "competenze comunicative",
               "competenze comunicative e interpersonali", "competenze relazionali", "competenze specifiche",
               "competenze acquisite", "competenze tecnico professionali", "altre competenze", "altre capacita",
               "altre capacita e competenze", "capacita", "capacita e competenze", "competenze e capacita",
               "capacita e competenze personali", "capacita e competenze tecniche",
               "capacita e competenze professionali", "capacita e competenze organizzative",
               "capacita e competenze relazionali", "capacita e competenze informatiche",
               "capacita e competenze artistiche", "capacita tecniche", "abilita", "conoscenze",
               "conoscenze tecniche", "conoscenze informatiche", "conoscenza informatica", "strumenti", "software",
               "tecnologie", "informatica", "cosa so fare", "what i do", "kenntnisse", "fahigkeiten", "kompetenzen", "fachkenntnisse",
               "it kenntnisse", "competences", "competences techniques", "habilidades",
               "competencias", "conocimientos", "umiejetnosci", "kompetencje", "vaardigheden",
               "competenties", "competencias tecnicas"],
    "languages": ["languages", "language", "language skills", "linguistic skills", "foreign languages",
                  "languages & certifications", "languages and certifications", "lingue", "lingua",
                  "lingue straniere", "lingue conosciute", "lingue parlate", "conoscenze linguistiche",
                  "competenze linguistiche", "capacita linguistiche", "conoscenza delle lingue",
                  "conoscenza lingue", "conoscenza delle lingue straniere", "lingue e certificazioni",
                  "sprachen", "sprachkenntnisse", "langues", "idiomas", "jezyki", "jezyki obce", "znajomosc jezykow",
                  "talen", "talenkennis", "linguas"],
    "certifications": ["certifications", "certificates", "licenses & certifications", "licenses and certifications",
                       "driving licence", "driving license", "certificazioni", "certificazioni e corsi",
                       "corsi e certificazioni", "attestati", "attestati e certificazioni", "abilitazioni",
                       "abilitazione", "abilitazioni e patenti", "patente", "patenti", "patente di guida",
                       "patente o patenti", "patentini", "patenti e abilitazioni", "zertifikate",
                       "zertifizierungen", "certificats", "certificaciones", "certificados", "certyfikaty",
                       "certificaten", "certificeringen", "certificacoes"],
    "projects": ["projects", "portfolio", "progetti", "progetti personali", "people analytics projects", "projekte",
                 "projets", "proyectos", "projekty", "projecten", "projetos"],
    "research": ["research", "publications", "research & publications", "pubblicazioni",
                 "ricerca e pubblicazioni", "publikationen", "forschung", "publicaciones", "publikacje"],
    "additional": ["additional experience", "other experience", "altre esperienze", "additional information",
                   "esperienze aggiuntive", "volunteering", "volunteer experience", "volontariato",
                   "esperienze di volontariato", "attivita di volontariato", "altre informazioni",
                   "ulteriori informazioni", "informazioni aggiuntive", "interessi", "interessi personali", "hobby",
                   "hobby e interessi", "interessi e hobby", "tempo libero", "interests", "hobbies",
                   "hobbies and interests", "referenze", "references", "allegati", "ehrenamt", "interessen",
                   "benevolat", "centres d interet", "voluntariado", "intereses", "wolontariat", "zainteresowania",
                   "vrijwilligerswerk"],
}

# A heading nobody listed, in capitals: "LE MIE ESPERIENZE NEL SETTORE". One of its first two words says what it is.
# In the order they are tried: "COMPETENZE LINGUISTICHE" is about languages.
STEMS = (("languages", ("lingue", "linguistic")), ("experience", ("esperienz", "experience", "berufserfahrung")),
         ("education", ("istruzione", "formazione", "education")),
         ("skills", ("competenz", "skills", "capacita", "conoscenze")),
         ("certifications", ("certificazion", "certification", "patent", "abilitazion", "attestat")))

# Headings that say something themselves, so the line is kept: "Madrelingua" gives the next language its level.
TELLING = {"madrelingua": "languages", "madre lingua": "languages", "lingua madre": "languages", "prima lingua": "languages",
           "altra lingua": "languages", "altre lingue": "languages", "mother tongue": "languages",
           "other language": "languages", "other languages": "languages"}

# Lines that are not the person's: a form's own title, page numbers, the consent an Italian CV ends with.
NOISE = re.compile(
    r"trattamento dei\s+(?:miei\s+)?dati\s+personali|d\.?\s?lgs\.?[^.]*196|\b196/2003\b|\b2016/679\b"
    r"|^(?:page|pagina|pag\.)\s*\d+|^\d+\s*/\s*\d+$|^©\s*(?:unione|european union)|^europass$"
    r"|^formato europeo\b.*|^per (?:maggiori|ulteriori) informazioni\b.*europass", re.I)
TITLE_OF_A_CV = re.compile(r"^(?:europass\s*)?(?:curriculum(?:\s+vitae)?(?:\s+et\s+studiorum)?|c\.?\s?v\.?|lebenslauf"
                           r"|r[ée]sum[ée])(?:\s*europass)?\s*(?:(?:di|of|von|de)\s+|[:–—-]\s*|$)", re.I)

_MONTH_NAMES = """january february march april may june july august september october november december
jan feb mar apr jun jul aug sept sep oct nov dec
gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre
genn gen febb magg mag giu lug ago sett set ott dic
januar jänner februar märz mai juni juli oktober dezember mär mrz okt dez
janvier février fevrier mars avril juin juillet août aout septembre octobre décembre decembre janv févr fév fevr avr juil déc
enero febrero abril mayo junio julio septiembre octubre noviembre diciembre ene abr
styczeń stycznia luty lutego marzec marca kwiecień kwietnia maj maja czerwiec czerwca lipiec lipca sierpień sierpnia
wrzesień września październik października listopad listopada grudzień grudnia sty lut kwi cze lip sie wrz paź lis gru
januari februari maart mei augustus mrt
janeiro fevereiro março marco maio junho julho setembro outubro dezembro fev out"""
# A month begins a word, or a capital follows a small letter: "Example CorpJan 2024" is how a right-hand tab comes out.
MONTH = (r"(?:(?<![^\W\d_])|(?-i:(?<=[a-zà-ÿ])(?=[A-ZÀ-Ý])))(?:"
         + "|".join(sorted(set(_MONTH_NAMES.split()), key=lambda m: (-len(m), m))) + r")(?![^\W\d_])\.?")
MONTHS = ("jan gen ene sty janv", "feb fev lut fevr", "mar mrz mrt", "apr abr avr kwi",
          "may mag mai maj mei", "jun giu juin cze", "jul lug juil lip", "aug ago aout sie",
          "sep set wrz sept", "oct ott okt out paz", "nov lis", "dec dic dez gru")
# A season of work, dated by its name: "Estate 2022". (first month, last month)
SEASON = (r"(?:stagion[ei](?:\s+(?:estiv[ae]|invernal[ei]))?|estate|inverno|summer(?:\s+season)?|winter(?:\s+season)?"
          r"|sommer|zomer|verano|été)(?:\s+del)?\s+")
SEASONS = ((re.compile(r"estiv|estate|summer|sommer|zomer|verano|été", re.I), (6, 9)),
           (re.compile(r"invern|winter", re.I), (1, 3)))
PRESENT = (r"(?:presente|present|current|now|attuale|attualmente|today|ongoing|date|oggi|tutt['’]\s?oggi|data odierna"
           r"|tuttora(?:\s+in\s+corso)?|in\s+corso|corrente|momento\s+attuale|heute|aktuell|derzeit|jetzt|laufend|présent"
           r"|aujourd['’]hui|en\s+cours|en\s+curso|(?:la\s+)?actualidad|actuel|actual|obecnie|nadal|heden|nu|atual|hoje)"
           r"(?![^\W\d_])")

# Levels as CVs write them, and what they mean on the European scale. An adjective of an Italian CV ("inglese ottimo")
# is read as the level people who write it usually have; LinkedIn's five grades are the ones its export prints.
LEVEL_MEANS = {
    "native": ("native or bilingual", "native speaker", "native", "bilingual", "mother tongue", "first language",
               "madrelingua o bilingue", "prima lingua", "lingua madre", "madre lingua", "madrelingua", "lingua nativa", "bilingue",
               "muttersprachlich", "muttersprache", "langue maternelle", "natif", "nativo", "nativa",
               "lengua materna", "ojczysty", "moedertaal", "lingua materna"),
    "C1": ("full professional proficiency", "full professional", "business fluent", "fluently", "fluent", "proficient",
           "excellent", "very good", "advanced", "conoscenza professionale completa", "ottima", "ottimo",
           "eccellente", "molto buono", "molto buona", "fluentemente", "fluente", "avanzato", "avanzata", "fließend",
           "fliessend", "verhandlungssicher", "sehr gut", "courant", "fluido", "fluida", "biegły", "biegle",
           "vloeiend", "avancé", "avanzado", "zaawansowany", "gevorderd"),
    "B2": ("professional working proficiency", "professional working", "conoscenza professionale", "upper intermediate",
           "intermedio avanzato", "good", "buona", "buono", "gut"),
    "B1": ("limited working proficiency", "limited working", "conoscenza lavorativa limitata", "intermediate",
           "conversational", "working knowledge", "discreta", "discreto", "sufficiente", "intermedio", "intermedia",
           "intermédiaire", "średniozaawansowany"),
    "A2": ("elementary proficiency", "elementary", "basic", "conoscenza base", "conoscenza elementare", "scolastica",
           "scolastico", "elementare", "base", "grundkenntnisse", "notions", "básico", "podstawowy", "basis"),
    "A1": ("beginner", "principiante", "anfänger", "débutant", "principiante assoluto"),
}
LEVEL = re.compile(r"(?<![^\W\d_])(A1|A2|B1|B2|C1|C2|"
                   + "|".join(sorted({w.replace(" ", r"[ -]") for words in LEVEL_MEANS.values() for w in words},
                                     key=lambda w: (-len(w), w))) + r")(?![^\W\d_])", re.I)
# The levels that say something outside a list of languages: "good" and "base" are ordinary words.
SURE_LEVEL = re.compile(r"(?<![^\W\d_])(?:[ABC][12]|native|madre ?lingua|lingua madre|mother tongue|fluent\w*|bilingue|bilingual"
                        r"|ottim[oa]|buon[oa]|avanzat[oa]|scolastic[oa])(?![^\W\d_])", re.I)
# The key of the Europass table: "A1 e A2: livello elementare, B1 e B2: livello autonomo, C1 e C2: livello avanzato".
LEVEL_KEY = re.compile(r"capacit[àa] di (?:lettura|scrittura|espressione orale)\W*$"
                       r"|\bA1\b.*\bA2\b.*\bC1\b|\bA1\s*(?:/|e|and|-)\s*A?2\s*:|\bA1\b.*:.*\bbas(?:e|ic)\b", re.I)

# A language's name in English, Italian, its own tongue, German, French, Spanish, Polish, Dutch, Portuguese.
LANGUAGE_NAMES = {
    "en": "english inglese englisch anglais ingles angielski engels",
    "it": "italian italiano italienisch italien wloski italiaans",
    "de": "german tedesco deutsch allemand aleman niemiecki duits alemao",
    "fr": "french francese franzosisch francais frances francuski frans",
    "es": "spanish spagnolo spanisch espagnol espanol castellano hiszpanski spaans espanhol",
    "pt": "portuguese portoghese portugiesisch portugais portugues portugalski portugees",
    "nl": "dutch flemish olandese fiammingo niederlandisch neerlandais neerlandes holenderski nederlands vlaams",
    "pl": "polish polacco polnisch polonais polaco polski pools",
    "ro": "romanian rumeno rumanisch roumain rumano rumunski roemeens romana",
    "cs": "czech ceco tschechisch tcheque checo czeski tsjechisch cestina",
    "sk": "slovak slovacco slowakisch slovaque eslovaco slowacki slowaaks slovencina",
    "hu": "hungarian ungherese ungarisch hongrois hungaro wegierski hongaars magyar",
    "el": "greek greco griechisch grec griego grecki grieks",
    "sv": "swedish svedese schwedisch suedois sueco szwedzki zweeds svenska",
    "da": "danish danese danisch danois danes dunski deens dansk",
    "fi": "finnish finlandese finnisch finnois finlandes finski fins suomi",
    "no": "norwegian norvegese norwegisch norvegien noruego norweski noors norsk",
    "bg": "bulgarian bulgaro bulgarisch bulgare bulgarski bulgaars",
    "hr": "croatian croato kroatisch croate croata chorwacki hrvatski",
    "sr": "serbian serbo serbisch serbe serbio serbski",
    "sl": "slovenian slovene sloveno slowenisch esloveno slowenski sloveens",
    "lt": "lithuanian lituano litauisch lituanien litewski litouws",
    "lv": "latvian lettone lettisch letton leton lotewski lets",
    "et": "estonian estone estnisch estonien estonio estonski ests",
    "ga": "irish gaelic irlandese",
    "mt": "maltese",
    "uk": "ukrainian ucraino ukrainisch ukrainien ucraniano ukrainski oekraiens",
    "ru": "russian russo russisch russe ruso rosyjski",
    "tr": "turkish turco turkisch turc turecki turks",
    "ar": "arabic arabo arabisch arabe arabski",
    "zh": "chinese mandarin cinese chinesisch chinois chino chinski chinees",
    "ja": "japanese giapponese japanisch japonais japones japonski japans",
    "ko": "korean coreano koreanisch coreen koreanski",
    "hi": "hindi",
    "sq": "albanian albanese albanisch albanais shqip",
    "ca": "catalan catalano katalanisch",
    "lb": "luxembourgish lussemburghese luxemburgisch luxembourgeois",
    "he": "hebrew ebraico hebraisch hebreu",
    "fa": "persian farsi persiano persisch",
    "ur": "urdu",
    "bn": "bengali bengalese bangla",
    "pa": "punjabi panjabi",
    "is": "icelandic islandese",
    "mk": "macedonian macedone",
    "bs": "bosnian bosniaco",
    "vi": "vietnamese vietnamita",
    "tl": "tagalog filipino filippino",
    "gl": "galician galiziano",
    "hy": "armenian armeno",
    "ka": "georgian georgiano",
    "si": "sinhala singalese cingalese",
    "ta": "tamil",
    "am": "amharic amarico",
    "ti": "tigrinya tigrino",
    "wo": "wolof",
    "so": "somali somalo",
}
LANGUAGE_CODES = {name: code for code, names in LANGUAGE_NAMES.items() for name in names.split()}

# What marks a line as the employer rather than the role, when a CV puts them on lines of their own. The common
# nouns count with a capital only: "Studio Ferri" is an office, "collaboratrice di studio" a job.
COMPANY = re.compile(
    r"\b(?:Inc|Ltd|LLC|LLP|plc|GmbH|S\.?p\.?A|S\.?r\.?l|SRLS|S\.?n\.?c|S\.a\.s|SARL|(?-i:AG|KG|SE|SA|SAS|S\.A|BV|B\.V|NV|N\.V"
    r"|AB|A/S|ASA|Oy)|Sp\.? z o\.?o|Corp|Corporation|Company|Group|Gruppe|Groupe|Gruppo|Holding|Bank|Banca|Bancaria"
    r"|University|Universit\w*|Hospital|Ospedale|Klinikum|Agency|Foundation|Fondazione|Stiftung"
    r"|(?-i:Hotel|Albergo|Ristorante|Trattoria|Pizzeria|Osteria|Bar|Caffè|Pasticceria|Panificio|Salone|Farmacia|Clinica"
    r"|Casa di [Cc]ura|Policlinico|RSA|ASL|ASST|AUSL|USL|Azienda|Cooperativa|Coop|Studio|Impresa|Officin[ae]|Scuola|Istituto"
    r"|Liceo|Politecnico|Comune di|Provincia di|Regione|Ministero|Agenzia|Associazione|Consorzio|Supermercat[oi]"
    r"|Costruzioni|Trasporti|Logistica|Edil\w+|Restaurant|School|College|Clinic|Resort|Camping|Villaggio|Ente))\b\.?", re.I)
# What marks it as the role: the head nouns of job titles in the languages read here, Italian trades in full.
ROLE = re.compile(
    r"\b(?:engineer|developer|manager|analyst|designer|scientist|specialist|consultant|director|lead|head"
    r"|officer|assistant|associate|coordinator|executive|partner|intern|trainee|nurse|recruiter|architect"
    r"|administrator|advisor|adviser|accountant|representative|technician|teacher|researcher|editor|writer"
    r"|owner|founder|operator|agent|clerk|controller|auditor|buyer|planner|producer|programmer|tester|generalist"
    r"|chef|cook|wait(?:er|ress|ing staff)|bartender|barista|baker|driver|cleaner|housekeeper|receptionist|cashier"
    r"|electrician|plumber|welder|carpenter|mechanic|builder|labourer|worker|picker|secretary|pharmacist|doctor"
    r"|physician|midwife|physiotherapist|dentist|tutor|lecturer|professor|translator|journalist|photographer|lawyer"
    r"|biologist|chemist|economist|copywriter|nanny|carer|caregiver|hairdresser|beautician|stylist|apprentice|au pair"
    r"|responsabile|addett[oai]|impiegat[oa]|specialista|tecnic[oa]|sviluppat(?:ore|rice)|ingegnere|consulente|direttore"
    r"|direttrice|vicedirettore|vicedirettrice|dirigente|assistente|operat(?:ore|rice)|operai[oa]|collaborat(?:ore|rice)"
    r"|coordinat(?:ore|rice)|capo|caposala|capocantiere|caporeparto|capoturno|apprendista|stagista|tirocinante|tirocinio"
    r"|stage|praticante|cuoc[oa]|aiuto|commis|camerier[ea]|lavapiatti|pizzaiol[oa]|pasticcer[ea]|panettier[ea]"
    r"|gelatai[oa]|macellai[oa]|salumier[ea]|commess[oa]|cassier[ea]|scaffalista|vendit(?:ore|rice)|promoter|store manager"
    r"|agente|gestore|parrucchier[ea]|barbiere|acconciat(?:ore|rice)|estetista|massaggiat(?:ore|rice)|infermier[ea]|ostetric[oa]"
    r"|medico|chirurgo|odontoiatra|igienista|farmacista|fisioterapista|logopedista|psicolog[oa]|veterinari[oa]|oss|osa"
    r"|badante|colf|baby[ -]?sitter|educat(?:ore|rice)|insegnante|docente|maestr[oa]|professor(?:e|essa)|format(?:ore|rice)"
    r"|animat(?:ore|rice)|bagnin[oa]|istrut(?:tore|trice)|personal trainer|guida|hostess|steward|governante|portiere"
    r"|custode|guardia|vigilante|muratore|manovale|carpentiere|piastrellista|imbianchin[oa]|pittore|cartongessista"
    r"|gruista|escavatorista|geometra|perito|architett[oa]|disegnat(?:ore|rice)|progettista|elettricista|idraulico"
    r"|termoidraulico|frigorista|falegname|fabbro|saldat(?:ore|rice)|tornitore|fresatore|meccanico|carrozziere"
    r"|elettrauto|manutent(?:ore|rice)|montat(?:ore|rice)|magazzinier[ea]|mulettista|carrellista|autista|camionista|corriere"
    r"|fattorino|spedizionier[ea]|giardinier[ea]|bracciante|agricoltore|agronom[oa]|enolog[oa]|avvocat[oa]|notaio|contabile"
    r"|ragionier[ea]|commercialista|segretari[oa]|centralinista|sistemista|programmat(?:ore|rice)|analista|grafic[oa]"
    r"|fotograf[oa]|videomaker|giornalista|redat(?:tore|trice)|tradut(?:tore|trice)|interprete|biolog[oa]|chimic[oa]"
    r"|ricercat(?:ore|rice)|assegnista|dottorand[oa]|borsista|sart[oa]|restaurat(?:ore|rice)|musicista|attore|attrice"
    r"|referent\w*|sachbearbeiter\w*|leiter\w*|entwickler\w*|berater\w*|ingenieur\w*|kellner\w*|koch|köchin"
    r"|verk[äa]ufer\w*|techniker\w*|mechaniker\w*|fahrer\w*|erzieher\w*|lehrer\w*|buchhalter\w*|mitarbeiter\w*"
    r"|krankenpfleger\w*|pflegefach\w+|krankenschwester|assistentin?|aushilfe|praktikant\w*|techniciene?|technicienne"
    r"|vendeu(?:r|se)|assistante|employ[ée]e?|ouvri[èe]re?|conduct(?:eur|rice)|gestionnaire|conseill[èe]re?|comptable"
    r"|secr[ée]taire|enseignante?|professeure?|aide[ -]\w+|stagiaire|alternante?"
    r"|dise[ñn]ador\w*|becari[oa]|administrativ[oa]|vendedor\w*|dependient[ea]|conductor\w*|abogad[oa]|pasante|avocate?|juriste|rechtsanw[äa]lt\w*|auxiliar|profesor\w*"
    r"|contable|gerente|limpiador\w*|sprzedawca|kierowca|ksi[ęe]gow[ay]|pracownik|magazynier|nauczyciel\w*|kelnerka?"
    r"|piel[ęe]gniar\w+|kuchar[zk]a?"
    r"|charg[ée]e?|responsable|d[ée]veloppeu\w*|ing[ée]nieur\w*|serveu\w*|cuisinier\w*|infirmi[èe]re?"
    r"|desarrollador\w*|ingeniero\w*|t[ée]cnico|especialista|jefe|camarer[oa]|cociner[oa]|enfermer[oa]"
    r"|specjalista|kierownik|asystent\w*|programista)\b", re.I)

# The Italian towns a CV gives without the country: provincial capitals and the larger other towns, beyond the ones the
# feed's places know. Read only where a CV states a place, never in a sentence.
ITALIAN_TOWNS = frozenset(re.split(r",\s+", """agrigento, altamura, ancona, andria, aosta, aprilia, ascoli piceno, asti, avellino, aversa, bagheria, barletta,
bassano del grappa, battipaglia, belluno, benevento, biella, bisceglie, bolzano, brindisi, busto arsizio, caltanissetta,
campobasso, carpi, carrara, caserta, castellammare di stabia, catanzaro, cava de tirreni, cerignola, cesena, chieti,
chioggia, cinisello balsamo, civitavecchia, cosenza, cremona, crotone, cuneo, empoli, faenza, fano, ferrara, foggia,
foligno, forli, frosinone, gallarate, gela, grosseto, imola, imperia, ivrea, jesi, l aquila, la spezia, lamezia terme,
latina, lecce, lecco, legnano, livorno, lodi, lucca, macerata, mantova, marsala, massa, merano, mestre, modica,
moncalieri, monfalcone, montesilvano, monza, nuoro, novara, olbia, oristano, pavia, pesaro, pescara, piacenza, pisa,
pistoia, pomezia, pordenone, portici, potenza, pozzuoli, prato, quartu sant elena, ragusa, ravenna, reggio calabria,
reggio di calabria, reggio emilia, reggio nell emilia, rho, rimini, riva del garda, rovereto, rovigo, salerno, san remo,
sanremo, meran, bozen, brixen, bressanone, sassari, sassuolo, savona, schio, senigallia, sesto san giovanni, siena, siracusa, sondrio, taranto, teramo,
terni, tivoli, trani, trapani, trento, treviglio, treviso, udine, urbino, velletri, verbania, vercelli, viareggio,
vibo valentia, vigevano, viterbo, vittoria, voghera"""))
PROVINCES = frozenset("""AG AL AN AO AP AQ AR AT AV BA BG BI BL BN BO BR BS BT BZ CA CB CE CH CL CN CO CR CS CT CZ EN FC FE FG FI
FM FR GE GO GR IM IS KR LC LE LI LO LT LU MB MC ME MI MN MO MS MT NA NO NU OR PA PC PD PE PG PI PN PO PR PT PU PV PZ RA RC RE RG RI
RM RN RO SA SI SO SP SR SS SU SV TA TE TN TO TP TR TS TV UD VA VB VC VE VI VR VT VV""".split())
# Facts an Italian CV states with a label, and what each is good for. "skip" is what the search has no use for, and what
# would be misread: a date of birth looks like a phone number, a nationality like a country.
PERSONAL = (
    ("skip", r"(?:data|luogo)(?: e (?:data|luogo))? di nascita|nat[oa] (?:a|il)|et[àa]|nazionalit[àa]|cittadinanza|sesso|genere"
             r"|stato civile|codice fiscale|c\. ?f\.|p\. ?iva|partita iva|fax|automunit[oa]|date of birth|born|nationality"
             r"|citizenship|gender|marital status|geburtsdatum|staatsangeh[öo]rigkeit|date de naissance|nationalit[ée]"
             r"|fecha de nacimiento|nacionalidad|data urodzenia"),
    ("name", r"nome (?:e|/) cognome|cognome (?:e|/) nome|nome\(i\)\s*/\s*cognome\(i\)|cognome\(i\)\s*/\s*nome\(i\)|nominativo"
             r"|nome|full name|first name\(s\)\s*/\s*surname\(s\)|name"),
    ("surname", r"cognome|surname|last name"),
    ("place", r"indirizzo(?: di residenza)?|indirizzo\(i\)|residenza|residente (?:a|in)|domicilio|domiciliat[oa] a|citt[àa]|localit[àa]"
              r"|address|location|city|wohnort|anschrift|adresse?|direcci[óo]n|ciudad"),
    ("contact", r"telefono|tel|cellulare|cell|recapito telefonico|mobile|phone|e-?mail|posta elettronica|mail|pec|linkedin|github"),
    ("headline", r"professione|qualifica|occupazione(?: desiderata)?|posizione(?: desiderata)?|ruolo|job applied for|position"),
)
# The same for a role in a form: the old "formato europeo" and the CVs that copy it.
ROLE_FIELDS = (
    ("dates", r"date?(?:\s*\(\s*da\s*[–-]\s*a\s*\))?|dates?(?:\s*\(from\s*[–-]\s*to\))?|periodo|period"),
    ("company", r"nome e (?:indirizzo|tipo)[^:]*datore di lavoro|(?:nome del )?datore di lavoro|(?:nome )?azienda|societ[àa]|ente"
                r"|name and address of employer|employer|company"),
    ("skip", r"tipo di (?:azienda|attivit[àa])(?: o settore)?|settore|type of business or sector|contratto|tipo di contratto"),
    ("title", r"tipo di impiego|(?:lavoro o )?posizion[ei] ricopert[aei]|funzione o posto occupato|qualifica|mansione"
              r"|ruolo(?: ricoperto)?|occupation or position held|position held|job title|role|posizione"),
    ("duties", r"principali (?:mansioni|attivit[àa])(?: e responsabilit[àa])?|mansioni(?: svolte)?|attivit[àa] svolt[ae]"
               r"|main activities and responsibilities|responsabilit[àa]|responsibilities|duties|descrizione"),
    ("place", r"citt[àa]|paese|city|country|indirizzo|localit[àa]|luogo|sede"),
)
