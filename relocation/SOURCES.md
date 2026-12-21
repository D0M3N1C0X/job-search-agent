# Sources and checks: the figures for moving abroad

Read from Eurostat on 2026-10-09 with `python3 tools/relocation.py`. Every figure in `countries.json` carries its dataset and year.

## Sources

| Indicator | Dataset | Updated by Eurostat | Query |
|---|---|---|---|
| net_earnings | `earn_nt_net` | 2026-10-01 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/earn_nt_net?format=JSON&lang=EN&sinceTimePeriod=2018&currency=EUR&estruct=NET&ecase=P1_NCH_AW100&geo=IT&geo=DE&geo=AT&geo=CH&geo=ES&geo=PT&geo=FR&geo=BE&geo=NL&geo=LU&geo=PL&geo=CZ&geo=SK&geo=HU&geo=RO&geo=BG&geo=HR&geo=SI&geo=EE&geo=LV&geo=LT&geo=IE) |
| gross_earnings | `earn_nt_net` | 2026-10-01 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/earn_nt_net?format=JSON&lang=EN&sinceTimePeriod=2018&currency=EUR&estruct=GRS&ecase=P1_NCH_AW100&geo=IT&geo=DE&geo=AT&geo=CH&geo=ES&geo=PT&geo=FR&geo=BE&geo=NL&geo=LU&geo=PL&geo=CZ&geo=SK&geo=HU&geo=RO&geo=BG&geo=HR&geo=SI&geo=EE&geo=LV&geo=LT&geo=IE) |
| price_level | `prc_ppp_ind` | 2025-07-10 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_ppp_ind?format=JSON&lang=EN&sinceTimePeriod=2018&na_item=PLI_EU27_2020&ppp_cat=A01&geo=IT&geo=DE&geo=AT&geo=CH&geo=ES&geo=PT&geo=FR&geo=BE&geo=NL&geo=LU&geo=PL&geo=CZ&geo=SK&geo=HU&geo=RO&geo=BG&geo=HR&geo=SI&geo=EE&geo=LV&geo=LT&geo=IE) |
| housing_price_level | `prc_ppp_ind` | 2025-07-10 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_ppp_ind?format=JSON&lang=EN&sinceTimePeriod=2018&na_item=PLI_EU27_2020&ppp_cat=A0104&geo=IT&geo=DE&geo=AT&geo=CH&geo=ES&geo=PT&geo=FR&geo=BE&geo=NL&geo=LU&geo=PL&geo=CZ&geo=SK&geo=HU&geo=RO&geo=BG&geo=HR&geo=SI&geo=EE&geo=LV&geo=LT&geo=IE) |
| unemployment | `une_rt_a` | 2026-09-10 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/une_rt_a?format=JSON&lang=EN&sinceTimePeriod=2018&age=Y15-74&sex=T&unit=PC_ACT&geo=IT&geo=DE&geo=AT&geo=CH&geo=ES&geo=PT&geo=FR&geo=BE&geo=NL&geo=LU&geo=PL&geo=CZ&geo=SK&geo=HU&geo=RO&geo=BG&geo=HR&geo=SI&geo=EE&geo=LV&geo=LT&geo=IE) |

## Register of checks

Values rejected and gaps. A figure missing below stays empty in the product: it is neither estimated nor replaced.

| Indicator | Country / year | Outcome |
|---|---|---|
| net_earnings | IT 2024 | rejected: 2,216.11 is more than 40% off the years around it |
| net_earnings | DE 2024 | rejected: 2,956.91 is more than 40% off the years around it |
| net_earnings | AT 2024 | rejected: 3,429.91 is more than 40% off the years around it |
| net_earnings | ES 2024 | rejected: 2,195.92 is more than 40% off the years around it |
| net_earnings | PT 2024 | rejected: 1,674.90 is more than 40% off the years around it |
| net_earnings | PT 2025 | rejected: 21,449.05 is more than 40% off the years around it |
| net_earnings | FR 2024 | rejected: 2,648.69 is more than 40% off the years around it |
| net_earnings | BE 2024 | rejected: 3,009.25 is more than 40% off the years around it |
| net_earnings | NL 2024 | rejected: 3,236.54 is more than 40% off the years around it |
| net_earnings | LU 2024 | rejected: 4,468.22 is more than 40% off the years around it |
| net_earnings | PL 2024 | rejected: 1,444.99 is more than 40% off the years around it |
| net_earnings | CZ 2024 | rejected: 1,611.28 is more than 40% off the years around it |
| net_earnings | SK 2024 | rejected: 1,416.56 is more than 40% off the years around it |
| net_earnings | HU 2024 | rejected: 1,182.87 is more than 40% off the years around it |
| net_earnings | RO 2024 | rejected: 1,064.49 is more than 40% off the years around it |
| net_earnings | BG 2024 | rejected: 1,063.31 is more than 40% off the years around it |
| net_earnings | BG 2025 | rejected: 14,449.94 is more than 40% off the years around it |
| net_earnings | HR 2024 | rejected: 1,266.53 is more than 40% off the years around it |
| net_earnings | SI 2024 | rejected: 1,853.07 is more than 40% off the years around it |
| net_earnings | SI 2025 | rejected: 24,275.58 is more than 40% off the years around it |
| net_earnings | EE 2024 | rejected: 1,788.52 is more than 40% off the years around it |
| net_earnings | LV 2024 | rejected: 1,439.85 is more than 40% off the years around it |
| net_earnings | LV 2025 | rejected: 19,035.44 is more than 40% off the years around it |
| net_earnings | LT 2024 | rejected: 1,468.14 is more than 40% off the years around it |
| net_earnings | IE 2024 | rejected: 3,738.97 is more than 40% off the years around it |
| gross_earnings | IT 2024 | rejected: 3,241.00 is more than 40% off the years around it |
| gross_earnings | DE 2024 | rejected: 4,665.00 is more than 40% off the years around it |
| gross_earnings | AT 2024 | rejected: 5,055.00 is more than 40% off the years around it |
| gross_earnings | ES 2024 | rejected: 2,838.00 is more than 40% off the years around it |
| gross_earnings | PT 2024 | rejected: 2,171.00 is more than 40% off the years around it |
| gross_earnings | FR 2024 | rejected: 3,636.00 is more than 40% off the years around it |
| gross_earnings | BE 2024 | rejected: 4,962.00 is more than 40% off the years around it |
| gross_earnings | NL 2024 | rejected: 4,787.00 is more than 40% off the years around it |
| gross_earnings | LU 2024 | rejected: 6,743.00 is more than 40% off the years around it |
| gross_earnings | PL 2024 | rejected: 2,007.29 is more than 40% off the years around it |
| gross_earnings | PL 2025 | rejected: 26,628.30 is more than 40% off the years around it |
| gross_earnings | CZ 2024 | rejected: 2,055.81 is more than 40% off the years around it |
| gross_earnings | SK 2024 | rejected: 1,892.00 is more than 40% off the years around it |
| gross_earnings | SK 2025 | rejected: 24,240.00 is more than 40% off the years around it |
| gross_earnings | HU 2024 | rejected: 1,778.76 is more than 40% off the years around it |
| gross_earnings | RO 2024 | rejected: 1,819.64 is more than 40% off the years around it |
| gross_earnings | RO 2025 | rejected: 23,722.04 is more than 40% off the years around it |
| gross_earnings | BG 2024 | rejected: 1,370.28 is more than 40% off the years around it |
| gross_earnings | BG 2025 | rejected: 18,621.54 is more than 40% off the years around it |
| gross_earnings | HR 2024 | rejected: 1,844.00 is more than 40% off the years around it |
| gross_earnings | SI 2024 | rejected: 2,945.00 is more than 40% off the years around it |
| gross_earnings | SI 2025 | rejected: 38,964.00 is more than 40% off the years around it |
| gross_earnings | EE 2024 | rejected: 2,272.00 is more than 40% off the years around it |
| gross_earnings | LV 2024 | rejected: 2,026.00 is more than 40% off the years around it |
| gross_earnings | LV 2025 | rejected: 26,208.00 is more than 40% off the years around it |
| gross_earnings | LT 2024 | rejected: 2,399.00 is more than 40% off the years around it |
| gross_earnings | IE 2024 | rejected: 4,953.00 is more than 40% off the years around it |

## Not there yet

- Rents in euros a month by city: Eurostat publishes indices, not levels. The price level of housing and utilities compares countries; it is not a rent.
- Paperwork for EU citizens (registration, tax number, health care): written country by country from the official Your Europe pages and national administrations, in the guides (`relocation/guides/`).
