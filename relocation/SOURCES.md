# Sources and checks: the figures for moving abroad

Read from Eurostat on 2026-12-27 with `python3 tools/relocation.py`. Every figure in `countries.json` carries its dataset and year.

## Sources

| Indicator | Dataset | Updated by Eurostat | Query |
|---|---|---|---|
| net_earnings | `earn_ses_annual`, `earn_nt_net`, 2022 | 2026-12-27 (read) | [PAY_LEVELS.md](PAY_LEVELS.md) |
| gross_earnings | `earn_ses_annual`, 2022 | 2026-12-27 (read) | [PAY_LEVELS.md](PAY_LEVELS.md) |
| price_level | `prc_ppp_ind`, 2022 | 2026-12-27 (read) | [PAY_LEVELS.md](PAY_LEVELS.md) |
| housing_price_level | `prc_ppp_ind` | 2025-07-10 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_ppp_ind?format=JSON&lang=EN&sinceTimePeriod=2018&na_item=PLI_EU27_2020&ppp_cat=A0104&geo=IT&geo=DE&geo=AT&geo=CH&geo=ES&geo=PT&geo=FR&geo=BE&geo=NL&geo=LU&geo=PL&geo=CZ&geo=SK&geo=HU&geo=RO&geo=BG&geo=HR&geo=SI&geo=EE&geo=LV&geo=LT&geo=IE) |
| unemployment | `une_rt_a` | 2026-12-10 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/une_rt_a?format=JSON&lang=EN&sinceTimePeriod=2018&age=Y15-74&sex=T&unit=PC_ACT&geo=IT&geo=DE&geo=AT&geo=CH&geo=ES&geo=PT&geo=FR&geo=BE&geo=NL&geo=LU&geo=PL&geo=CZ&geo=SK&geo=HU&geo=RO&geo=BG&geo=HR&geo=SI&geo=EE&geo=LV&geo=LT&geo=IE) |

## Register of checks

Values rejected and gaps. A figure missing below stays empty in the product: it is neither estimated nor replaced.

| Indicator | Country / year | Outcome |
|---|---|---|
| — | — | nothing unusual |

## Not there yet

- Rents in euros a month by city: Eurostat publishes indices, not levels. The price level of housing and utilities compares countries; it is not a rent.
- Paperwork for EU citizens (registration, tax number, health care): written country by country from the official Your Europe pages and national administrations, in the guides (`relocation/guides/`).
