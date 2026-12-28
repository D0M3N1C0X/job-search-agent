# What a job is worth abroad: sources and checks

Read from Eurostat on 2026-12-27 with `python3 tools/pay_levels.py`, which explains the three steps from these series to the figures. `pay_levels.json` is what a kind of job is worth in each country, all of 2022: the page that shows it is `docs/dove/`; its `all` is the average of every job, for the home page and the guides. That average can pass every group by a little (France: 4% against 1% at most), where more people do the better paid jobs than in Italy. `jsa/data/pay_abroad.json` is for one offer that states its pay (`jsa/worth.py`): the taxes of 2025, or of the last year published (CH 2023, IS 2023, NO 2023), and the prices of 2024.

| Series | Dataset | Updated by Eurostat | Query |
|---|---|---|---|
| Hourly pay by occupation | `earn_ses22_14` | 2026-02-09 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/earn_ses22_14?format=JSON&lang=EN&geo=AL&geo=AT&geo=BA&geo=BE&geo=BG&geo=CH&geo=CY&geo=CZ&geo=DE&geo=DK&geo=EE&geo=ES&geo=FI&geo=FR&geo=UK&geo=EL&geo=HR&geo=HU&geo=IE&geo=IS&geo=IT&geo=LT&geo=LU&geo=LV&geo=ME&geo=MK&geo=MT&geo=NL&geo=NO&geo=PL&geo=PT&geo=RO&geo=RS&geo=SE&geo=SI&geo=SK&indic_se=ERN&age=TOTAL&sex=T&unit=EUR&sizeclas=GE10&isco08=TOTAL&isco08=OC1&isco08=OC2&isco08=OC3&isco08=OC4&isco08=OC5&isco08=OC6&isco08=OC7&isco08=OC8&isco08=OC9) |
| Yearly pay of full-time employees | `earn_ses_annual` | 2026-02-09 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/earn_ses_annual?format=JSON&lang=EN&geo=AL&geo=AT&geo=BA&geo=BE&geo=BG&geo=CH&geo=CY&geo=CZ&geo=DE&geo=DK&geo=EE&geo=ES&geo=FI&geo=FR&geo=UK&geo=EL&geo=HR&geo=HU&geo=IE&geo=IS&geo=IT&geo=LT&geo=LU&geo=LV&geo=ME&geo=MK&geo=MT&geo=NL&geo=NO&geo=PL&geo=PT&geo=RO&geo=RS&geo=SE&geo=SI&geo=SK&nace_r2=B-S_X_O&worktime=FT&age=TOTAL&sex=T&indic_se=MEAN_E_EUR&isco08=TOTAL&time=2022) |
| Gross pay, tax and contributions at six levels of pay | `earn_nt_net` | 2026-11-10 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/earn_nt_net?format=JSON&lang=EN&geo=AL&geo=AT&geo=BA&geo=BE&geo=BG&geo=CH&geo=CY&geo=CZ&geo=DE&geo=DK&geo=EE&geo=ES&geo=FI&geo=FR&geo=UK&geo=EL&geo=HR&geo=HU&geo=IE&geo=IS&geo=IT&geo=LT&geo=LU&geo=LV&geo=ME&geo=MK&geo=MT&geo=NL&geo=NO&geo=PL&geo=PT&geo=RO&geo=RS&geo=SE&geo=SI&geo=SK&currency=EUR&estruct=GRS&estruct=TAX&estruct=SOC&ecase=P1_NCH_AW50&ecase=P1_NCH_AW67&ecase=P1_NCH_AW80&ecase=P1_NCH_AW100&ecase=P1_NCH_AW125&ecase=P1_NCH_AW167&sinceTimePeriod=2022) |
| Price level of household consumption | `prc_ppp_ind` | 2025-07-10 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_ppp_ind?format=JSON&lang=EN&geo=AL&geo=AT&geo=BA&geo=BE&geo=BG&geo=CH&geo=CY&geo=CZ&geo=DE&geo=DK&geo=EE&geo=ES&geo=FI&geo=FR&geo=UK&geo=EL&geo=HR&geo=HU&geo=IE&geo=IS&geo=IT&geo=LT&geo=LU&geo=LV&geo=ME&geo=MK&geo=MT&geo=NL&geo=NO&geo=PL&geo=PT&geo=RO&geo=RS&geo=SE&geo=SI&geo=SK&na_item=PLI_EU27_2020&ppp_cat=A01&sinceTimePeriod=2022) |
| Pounds per euro, average of the year | `ert_bil_eur_a` | 2026-07-08 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/ert_bil_eur_a?format=JSON&lang=EN&currency=GBP&statinfo=AVG&unit=NAC&lastTimePeriod=1) |

The net is the gross less income tax and the employee's contributions. Eurostat's own "net earning" is not used: since 2024 it also counts benefits a person may claim on a low pay, and in Ireland it is above the gross.

The United Kingdom, whose net pay Eurostat stopped publishing in 2019, follows the rates and thresholds of tax year 2026 to 2027 for England, Wales and Northern Ireland (Scotland has its own bands), read on 24 December 2026: [rates-and-thresholds-for-employers-2026-to-2027](https://www.gov.uk/guidance/rates-and-thresholds-for-employers-2026-to-2027), [income-tax-rates](https://www.gov.uk/income-tax-rates).

## What the figures are not

- **An offer.** They are for a whole ISCO major group (all "professionals" together), so a nurse and a software developer of the same country share one figure.
- **Everyone's net.** They are for a single person without children and without special schemes for newcomers.
- **All that is paid from the net.** In Switzerland health insurance and the employee's share of the pension fund (compulsory above a yearly pay the law sets) are paid apart; in the Netherlands basic health insurance is, and in many sectors a share of the workplace pension. The pages say so where they show these two countries.
- **Prices where the job is.** A price level is a country's average: its big cities cost more.
- **Today's pay.** Wages and prices have moved since 2022. One offer uses newer taxes and prices, but not today's.
- **Managers.** The Italian survey counts far fewer of them, at 2.8 times the average pay against a median of 1.9 in the other countries. The two groups are not the same people, so jobs in ISCO group 1 are compared as professionals (group 2).

## Gaps

| Country | Outcome |
|---|---|
| AL | left out: Eurostat has no net wages |
| AT | group 6: not published |
| BA | left out: Eurostat has no net wages |
| BE | group 6: not published |
| GB | left out: Eurostat has no pay by occupation and no net wages |
| IS | group 6: not published |
| ME | left out: Eurostat has no pay by occupation and no net wages |
| MK | left out: Eurostat has no net wages |
| RS | left out: Eurostat has no net wages |
| AL | no figure for an offer: Eurostat has no net wages since 2022 |
| BA | no figure for an offer: Eurostat has no net wages since 2022 |
| ME | no figure for an offer: Eurostat has no net wages since 2022 |
| MK | no figure for an offer: Eurostat has no net wages since 2022 |
| RS | no figure for an offer: Eurostat has no net wages since 2022 |
