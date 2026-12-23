# What a job is worth abroad: sources and checks

Read from Eurostat on 2026-12-23 with `python3 tools/pay_levels.py`, which explains the three steps from these series to the figures in `pay_levels.json`. Every series is of 2022. The page that shows them is `docs/dove/`.

| Series | Dataset | Updated by Eurostat | Query |
|---|---|---|---|
| Hourly pay by occupation | `earn_ses22_14` | 2026-02-09 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/earn_ses22_14?format=JSON&lang=EN&geo=AL&geo=AT&geo=BA&geo=BE&geo=BG&geo=CH&geo=CY&geo=CZ&geo=DE&geo=DK&geo=EE&geo=ES&geo=FI&geo=FR&geo=UK&geo=EL&geo=HR&geo=HU&geo=IE&geo=IS&geo=IT&geo=LT&geo=LU&geo=LV&geo=ME&geo=MK&geo=MT&geo=NL&geo=NO&geo=PL&geo=PT&geo=RO&geo=RS&geo=SE&geo=SI&geo=SK&indic_se=ERN&age=TOTAL&sex=T&unit=EUR&sizeclas=GE10&isco08=TOTAL&isco08=OC1&isco08=OC2&isco08=OC3&isco08=OC4&isco08=OC5&isco08=OC6&isco08=OC7&isco08=OC8&isco08=OC9) |
| Yearly pay of full-time employees | `earn_ses_annual` | 2026-02-09 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/earn_ses_annual?format=JSON&lang=EN&geo=AL&geo=AT&geo=BA&geo=BE&geo=BG&geo=CH&geo=CY&geo=CZ&geo=DE&geo=DK&geo=EE&geo=ES&geo=FI&geo=FR&geo=UK&geo=EL&geo=HR&geo=HU&geo=IE&geo=IS&geo=IT&geo=LT&geo=LU&geo=LV&geo=ME&geo=MK&geo=MT&geo=NL&geo=NO&geo=PL&geo=PT&geo=RO&geo=RS&geo=SE&geo=SI&geo=SK&nace_r2=B-S_X_O&worktime=FT&age=TOTAL&sex=T&indic_se=MEAN_E_EUR&isco08=TOTAL&time=2022) |
| Gross and net at six levels of pay | `earn_nt_net` | 2026-11-10 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/earn_nt_net?format=JSON&lang=EN&geo=AL&geo=AT&geo=BA&geo=BE&geo=BG&geo=CH&geo=CY&geo=CZ&geo=DE&geo=DK&geo=EE&geo=ES&geo=FI&geo=FR&geo=UK&geo=EL&geo=HR&geo=HU&geo=IE&geo=IS&geo=IT&geo=LT&geo=LU&geo=LV&geo=ME&geo=MK&geo=MT&geo=NL&geo=NO&geo=PL&geo=PT&geo=RO&geo=RS&geo=SE&geo=SI&geo=SK&currency=EUR&estruct=GRS&estruct=NET&ecase=P1_NCH_AW50&ecase=P1_NCH_AW67&ecase=P1_NCH_AW80&ecase=P1_NCH_AW100&ecase=P1_NCH_AW125&ecase=P1_NCH_AW167&time=2022) |
| Price level of household consumption | `prc_ppp_ind` | 2025-07-10 | [query](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_ppp_ind?format=JSON&lang=EN&geo=AL&geo=AT&geo=BA&geo=BE&geo=BG&geo=CH&geo=CY&geo=CZ&geo=DE&geo=DK&geo=EE&geo=ES&geo=FI&geo=FR&geo=UK&geo=EL&geo=HR&geo=HU&geo=IE&geo=IS&geo=IT&geo=LT&geo=LU&geo=LV&geo=ME&geo=MK&geo=MT&geo=NL&geo=NO&geo=PL&geo=PT&geo=RO&geo=RS&geo=SE&geo=SI&geo=SK&na_item=PLI_EU27_2020&ppp_cat=A01&time=2022) |

## What the figures are not

- **An offer.** They are for a whole ISCO major group (all "professionals" together), so a nurse and a software developer of the same country share one figure.
- **Everyone's net.** They are for a single person without children and without special schemes for newcomers.
- **Today's pay.** Wages and prices have moved since 2022.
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
