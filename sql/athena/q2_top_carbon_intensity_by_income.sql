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
    FROM {profile}
    WHERE year = {year} AND income_group IS NOT NULL AND co2_kg_per_usd_gdp IS NOT NULL
) ranked
WHERE rnk <= 5
ORDER BY income_group, rnk
