# ESCO, packed for job-search-agent

This service uses the ESCO classification of the European Commission.

- **Source:** the ESCO web service, `https://ec.europa.eu/esco/api`, version **v1.2.0**, read on 8 December 2026
  by `tools/build_esco.py crawl` (the `ESCO` workflow, `.github/workflows/esco.yml`). The full dump is kept on
  the repository's `esco` branch.
- **Content:** 3,039 occupations, 13,492 skills and 619 ISCO-08 groups, with their names in the 28 ESCO languages.
- **Licence:** ESCO is published by the European Commission, free of charge. Its pages did not state a licence
  in what could be read on 8 December 2026. The Commission's legal notice places content the EU owns under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise indicated (Commission Decision
  2011/833/EU on the reuse of Commission documents), which asks for credit and for changes to be indicated.
  This copy is redistributed on that basis. The European Commission does not endorse this project.

## Changes made to ESCO in this copy

`tools/build_esco.py pack` writes these files from the dump. Compared with ESCO:

- **Names were left out** that the matcher cannot use: occupation names longer than eight words (the preferred
  name is always kept), skill names longer than four words for knowledge and two words for skills and
  competences. Descriptions, scope notes and URIs of skills are not included.
- **Names were rewritten** into the form the matcher compares: lowercase, without accents or punctuation,
  gendered forms written with a slash split into separate names ("tecnico/tecnica alimentare" becomes
  "tecnico alimentare" and "tecnica alimentare"), seniority words and gender markers removed.
- **Nothing was added.** Job titles that ESCO does not have ("HR Advisor", "Personalreferentin") are in a
  separate file of this project, `jsa/data/market_titles.json`, and are not part of ESCO.

To rebuild: `python3 tools/build_esco.py pack --dump esco-dump.json.gz --out jsa/data/esco`.
