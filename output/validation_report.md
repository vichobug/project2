# Validation report

## Row counts by layer

| dataset | source_rows | raw_rows | clean_table | clean_rows | notes |
|---|---|---|---|---|---|
| wdi | 398468 | 398468 | wdi_indicators | 40255 | kept 798 rows for 3 indicators; unpivoted to 52,668 country-indicator-year rows; dropped 12,413 empty cells |
| wdi_country | 265 | 265 | wdi_country | 265 | aggregates flagged: 48 |
| owid_co2 | 56269 | 56269 | owid_co2 | 56269 | aggregates flagged: 7,788 |
| rest_countries | 254 | 254 | countries | 250 | null keys dropped: 4 |

### Curated tables

| table | rows |
|---|---|
| country_year_profile | 2898 |
| subregion_decoupling | 24 |

## Join key checks

| table / key | rows | null_keys | duplicate_keys | passed |
|---|---|---|---|---|
| curated.country_year_profile (iso3, year) | 2898 | {'iso3': 0, 'year': 0} | 0 | True |
| curated.subregion_decoupling (subregion) | 24 | {'subregion': 0} | 0 | True |
| clean.countries (iso3) | 250 | {'iso3': 0} | 0 | True |
| clean.wdi_country (iso3) | 265 | {'iso3': 0} | 0 | True |
| clean.wdi_indicators (iso3, indicator_code, year) | 40255 | {'iso3': 0, 'indicator_code': 0, 'year': 0} | 0 | True |
| clean.owid_co2 countries only (iso3, year) | 48481 | {'iso3': 0, 'year': 0} | 0 | True |

See output/trace.md for the by-hand trace and output/join_failures.json for join failures.
