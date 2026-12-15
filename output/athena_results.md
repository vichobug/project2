# Query results (engine: athena, year: 2023)

## q1_subregion_decoupling

```sql
-- Business question 1: which subregions grew GDP per person while CO2 per person fell?
-- One row per subregion; same set of countries at the start and the end year.
SELECT subregion,
       n_countries,
       ROUND(gdp_per_capita_start, 0)     AS gdp_per_capita_start_usd,
       ROUND(gdp_per_capita_end, 0)       AS gdp_per_capita_end_usd,
       ROUND(gdp_per_capita_change_pct, 1) AS gdp_per_capita_change_pct,
       ROUND(co2_per_capita_t_start, 2)   AS co2_per_capita_start_t,
       ROUND(co2_per_capita_t_end, 2)     AS co2_per_capita_end_t,
       ROUND(co2_per_capita_change_pct, 1) AS co2_per_capita_change_pct,
       decoupled
FROM ds4300_curated.subregion_decoupling
ORDER BY decoupled DESC, co2_per_capita_change_pct ASC
```

| subregion | n_countries | gdp_per_capita_start_usd | gdp_per_capita_end_usd | gdp_per_capita_change_pct | co2_per_capita_start_t | co2_per_capita_end_t | co2_per_capita_change_pct | decoupled |
|---|---|---|---|---|---|---|---|---|
| Northern Europe | 11 | 43517.0 | 51382.0 | 18.1 | 8.16 | 4.7 | -42.4 | true |
| Western Europe | 6 | 40219.0 | 45681.0 | 13.6 | 8.55 | 5.77 | -32.5 | true |
| Southern Europe | 7 | 27745.0 | 30088.0 | 8.4 | 6.77 | 4.76 | -29.8 | true |
| Australia and New Zealand | 2 | 50752.0 | 58708.0 | 15.7 | 16.67 | 13.09 | -21.5 | true |
| Caribbean | 17 | 5847.0 | 6827.0 | 16.8 | 3.38 | 2.67 | -21.2 | true |
| North America | 5 | 41161.0 | 49883.0 | 21.2 | 14.61 | 11.73 | -19.7 | true |
| Central Europe | 6 | 15865.0 | 21680.0 | 36.7 | 8.48 | 6.86 | -19.1 | true |
| Southeast Europe | 9 | 6734.0 | 10505.0 | 56.0 | 4.77 | 4.43 | -7.0 | true |
| South America | 12 | 8073.0 | 8628.0 | 6.9 | 2.75 | 2.58 | -6.0 | true |
| Central Asia | 5 | 3856.0 | 5781.0 | 49.9 | 6.64 | 6.39 | -3.8 | true |
| Northern Africa | 6 | 3382.0 | 3557.0 | 5.2 | 2.29 | 2.26 | -1.2 | true |
| Middle Africa | 9 | 1358.0 | 1235.0 | -9.1 | 0.4 | 0.28 | -30.1 | false |
| Southern Africa | 6 | 4816.0 | 4786.0 | -0.6 | 6.69 | 5.32 | -20.5 | false |
| Eastern Europe | 4 | 7025.0 | 8641.0 | 23.0 | 9.9 | 10.02 | 1.2 | false |
| Western Africa | 16 | 1678.0 | 1820.0 | 8.4 | 0.48 | 0.49 | 1.9 | false |
| Polynesia | 4 | 11346.0 | 12015.0 | 5.9 | 2.15 | 2.23 | 3.6 | false |
| Western Asia | 15 | 12421.0 | 16007.0 | 28.9 | 8.07 | 8.52 | 5.7 | false |
| Micronesia | 5 | 3104.0 | 3623.0 | 16.7 | 1.85 | 2.08 | 12.3 | false |
| Central America | 7 | 4332.0 | 5849.0 | 35.0 | 1.09 | 1.36 | 25.0 | false |
| Eastern Asia | 6 | 8922.0 | 15385.0 | 72.4 | 6.91 | 8.73 | 26.2 | false |
| Melanesia | 4 | 2372.0 | 2727.0 | 15.0 | 0.67 | 0.87 | 30.2 | false |
| South-Eastern Asia | 11 | 3269.0 | 4891.0 | 49.6 | 1.97 | 2.8 | 42.4 | false |
| Southern Asia | 9 | 1394.0 | 2247.0 | 61.3 | 1.41 | 2.08 | 47.3 | false |
| Eastern Africa | 14 | 708.0 | 980.0 | 38.4 | 0.14 | 0.23 | 61.8 | false |

## q2_top_carbon_intensity_by_income

```sql
-- Business question 2a: within each WDI income group, which countries emit the
-- most CO2 per US$ of GDP? Top 5 per income group in the analysis year.
SELECT income_group, rnk, country_name, iso3, landlocked,
       co2_kg_per_usd_gdp, co2_per_capita_t, gdp_per_capita_usd
FROM (
    SELECT income_group, country_name, iso3, landlocked,
           ROUND(co2_kg_per_usd_gdp, 3) AS co2_kg_per_usd_gdp,
           ROUND(co2_per_capita_t, 2)   AS co2_per_capita_t,
           ROUND(gdp_per_capita_usd, 0) AS gdp_per_capita_usd,
           RANK() OVER (PARTITION BY income_group ORDER BY co2_kg_per_usd_gdp DESC) AS rnk
    FROM ds4300_curated.country_year_profile
    WHERE year = 2023 AND income_group IS NOT NULL AND co2_kg_per_usd_gdp IS NOT NULL
) ranked
WHERE rnk <= 5
ORDER BY income_group, rnk
```

| income_group | rnk | country_name | iso3 | landlocked | co2_kg_per_usd_gdp | co2_per_capita_t | gdp_per_capita_usd |
|---|---|---|---|---|---|---|---|
| High income | 1 | Trinidad and Tobago | TTO | false | 1.474 | 21.36 | 15923.0 |
| High income | 2 | Russia | RUS | false | 1.142 | 11.93 | 10560.0 |
| High income | 3 | Bahrain | BHR | false | 0.98 | 24.95 | 25343.0 |
| High income | 4 | Palau | PLW | false | 0.965 | 12.59 | 13071.0 |
| High income | 5 | Oman | OMN | false | 0.899 | 16.06 | 17854.0 |
| Low income | 1 | Afghanistan | AFG | true | 0.662 | 0.25 | 378.0 |
| Low income | 2 | Mozambique | MOZ | false | 0.475 | 0.29 | 611.0 |
| Low income | 3 | Gambia | GMB | false | 0.414 | 0.3 | 736.0 |
| Low income | 4 | Burkina Faso | BFA | true | 0.407 | 0.3 | 745.0 |
| Low income | 5 | Sudan | SDN | false | 0.375 | 0.25 | 678.0 |
| Lower middle income | 1 | Venezuela | VEN | false | 2.614 | 3.73 | 1428.0 |
| Lower middle income | 2 | Laos | LAO | true | 1.144 | 3.03 | 2649.0 |
| Lower middle income | 3 | Kyrgyzstan | KGZ | true | 1.144 | 1.49 | 1298.0 |
| Lower middle income | 4 | India | IND | false | 0.951 | 2.12 | 2230.0 |
| Lower middle income | 5 | Uzbekistan | UZB | true | 0.812 | 3.48 | 4281.0 |
| Upper middle income | 1 | Mongolia | MNG | true | 2.561 | 11.58 | 4457.0 |
| Upper middle income | 2 | Ukraine | UKR | false | 1.712 | 3.71 | 2164.0 |
| Upper middle income | 3 | Iran | IRN | false | 1.593 | 9.06 | 5688.0 |
| Upper middle income | 4 | Turkmenistan | TKM | true | 1.477 | 11.64 | 7880.0 |
| Upper middle income | 5 | Iraq | IRQ | false | 1.266 | 5.49 | 4337.0 |

## q3_landlocked_vs_coastal

```sql
-- Business question 2b: within each income group, are landlocked countries more
-- carbon intensive than coastal ones? "pooled" = total CO2 / total GDP of the group.
SELECT income_group,
       CASE WHEN landlocked THEN 'Landlocked' ELSE 'Coastal' END AS geography,
       COUNT(*)                                        AS n_countries,
       ROUND(AVG(co2_kg_per_usd_gdp), 3)               AS avg_co2_kg_per_usd,
       ROUND(SUM(co2_mt) * 1e9 / SUM(gdp_total_usd), 3) AS pooled_co2_kg_per_usd,
       ROUND(AVG(co2_per_capita_t), 2)                 AS avg_co2_per_capita_t
FROM ds4300_curated.country_year_profile
WHERE year = 2023 AND income_group IS NOT NULL AND landlocked IS NOT NULL
  AND co2_kg_per_usd_gdp IS NOT NULL
GROUP BY income_group, CASE WHEN landlocked THEN 'Landlocked' ELSE 'Coastal' END
ORDER BY income_group, geography
```

| income_group | geography | n_countries | avg_co2_kg_per_usd | pooled_co2_kg_per_usd | avg_co2_per_capita_t |
|---|---|---|---|---|---|
| High income | Coastal | 64 | 0.32 | 0.238 | 8.64 |
| High income | Landlocked | 7 | 0.19 | 0.138 | 6.13 |
| Low income | Coastal | 9 | 0.267 | 0.239 | 0.18 |
| Low income | Landlocked | 11 | 0.256 | 0.222 | 0.16 |
| Lower middle income | Coastal | 36 | 0.464 | 0.708 | 0.99 |
| Lower middle income | Landlocked | 11 | 0.651 | 0.723 | 1.5 |
| Upper middle income | Coastal | 47 | 0.53 | 0.636 | 3.38 |
| Upper middle income | Landlocked | 12 | 0.91 | 1.02 | 5.92 |
