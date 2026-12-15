-- Business question 2b: within each income group, are landlocked countries more
-- carbon intensive than coastal ones? "pooled" = total CO2 / total GDP of the group.
SELECT income_group,
       CASE WHEN landlocked THEN 'Landlocked' ELSE 'Coastal' END AS geography,
       COUNT(*)                                        AS n_countries,
       ROUND(AVG(co2_kg_per_usd_gdp), 3)               AS avg_co2_kg_per_usd,
       ROUND(SUM(co2_mt) * 1e9 / SUM(gdp_total_usd), 3) AS pooled_co2_kg_per_usd,
       ROUND(AVG(co2_per_capita_t), 2)                 AS avg_co2_per_capita_t
FROM {profile}
WHERE year = {year} AND income_group IS NOT NULL AND landlocked IS NOT NULL
  AND co2_kg_per_usd_gdp IS NOT NULL
GROUP BY income_group, CASE WHEN landlocked THEN 'Landlocked' ELSE 'Coastal' END
ORDER BY income_group, geography
