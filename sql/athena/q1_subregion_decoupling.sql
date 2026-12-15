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
FROM {decoupling}
ORDER BY decoupled DESC, co2_per_capita_change_pct ASC
