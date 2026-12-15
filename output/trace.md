# By-hand trace: USA, CHL, DEU in 2023

## USA


**1. Source, PostgreSQL `wdi_data`** (wide row, column "2023"): EG.FEC.RNEW.ZS = None, NY.GDP.PCAP.KD = 65667.28158046801, SP.POP.TOTL = 336755052

**1. Source, PostgreSQL `owid_co2`**: [('United States', 'USA', '2023', '4924.07763671875', '14.33596134185791')]

**1. Source, MongoDB `countries`**: {'names': {'common': 'United States'}, 'codes': {'alpha_3': 'USA'}, 'subregion': 'North America', 'landlocked': False}

**2. Bronze `raw/wdi/2026-12-14/wdi_data.csv.gz`**: NY.GDP.PCAP.KD = 65667.28158046801, SP.POP.TOTL = 336755052, EG.FEC.RNEW.ZS = None

**2. Bronze `raw/owid_co2/2026-12-14/owid_co2.csv.gz`**: [{'iso_code': 'USA', 'co2': '4924.07763671875', 'co2_per_capita': '14.33596134185791'}]

**2. Bronze `raw/rest_countries/2026-12-14/rest_countries.jsonl`**: [{'alpha_3': 'USA', 'subregion': 'North America', 'landlocked': False}]

**3. Silver `clean.wdi_indicators`** (long rows): NY.GDP.PCAP.KD = 65667.28158046801, SP.POP.TOTL = 336755052.0

**3. Silver `clean.owid_co2`**: [{'iso_code_raw': 'USA', 'iso3': 'USA', 'co2_mt': 4924.07763671875, 'co2_per_capita_t': 14.33596134185791}]

**3. Silver `clean.countries`**: [{'iso3': 'USA', 'common_name': 'United States', 'subregion': 'North America', 'landlocked': False}]

**4. Gold `curated.country_year_profile`**: [{'iso3': 'USA', 'country_name': 'United States', 'year': 2023, 'region': 'Americas', 'subregion': 'North America', 'landlocked': False, 'is_eu_member': False, 'income_group': 'High income', 'gdp_per_capita_usd': 65667.28158046801, 'population': 336755052.0, 'gdp_total_usd': 22113788823329.15, 'renewable_share_pct': None, 'co2_mt': 4924.07763671875, 'co2_per_capita_t': 14.33596134185791, 'co2_kg_per_usd_gdp': 0.22267001263591918}]

## CHL


**1. Source, PostgreSQL `wdi_data`** (wide row, column "2023"): EG.FEC.RNEW.ZS = None, NY.GDP.PCAP.KD = 14294.710663559546, SP.POP.TOTL = 19658835

**1. Source, PostgreSQL `owid_co2`**: [('Chile', 'CHL', '2023', '75.17023468017578', '3.8237383365631104')]

**1. Source, MongoDB `countries`**: {'names': {'common': 'Chile'}, 'codes': {'alpha_3': 'CHL'}, 'subregion': 'South America', 'landlocked': False}

**2. Bronze `raw/wdi/2026-12-14/wdi_data.csv.gz`**: NY.GDP.PCAP.KD = 14294.710663559546, SP.POP.TOTL = 19658835, EG.FEC.RNEW.ZS = None

**2. Bronze `raw/owid_co2/2026-12-14/owid_co2.csv.gz`**: [{'iso_code': 'CHL', 'co2': '75.17023468017578', 'co2_per_capita': '3.8237383365631104'}]

**2. Bronze `raw/rest_countries/2026-12-14/rest_countries.jsonl`**: [{'alpha_3': 'CHL', 'subregion': 'South America', 'landlocked': False}]

**3. Silver `clean.wdi_indicators`** (long rows): NY.GDP.PCAP.KD = 14294.710663559546, SP.POP.TOTL = 19658835.0

**3. Silver `clean.owid_co2`**: [{'iso_code_raw': 'CHL', 'iso3': 'CHL', 'co2_mt': 75.17023468017578, 'co2_per_capita_t': 3.8237383365631104}]

**3. Silver `clean.countries`**: [{'iso3': 'CHL', 'common_name': 'Chile', 'subregion': 'South America', 'landlocked': False}]

**4. Gold `curated.country_year_profile`**: [{'iso3': 'CHL', 'country_name': 'Chile', 'year': 2023, 'region': 'Americas', 'subregion': 'South America', 'landlocked': False, 'is_eu_member': False, 'income_group': 'High income', 'gdp_per_capita_usd': 14294.710663559546, 'population': 19658835.0, 'gdp_total_usd': 281017358307.65765, 'renewable_share_pct': None, 'co2_mt': 75.17023468017578, 'co2_per_capita_t': 3.8237383365631104, 'co2_kg_per_usd_gdp': 0.2674932080098748}]

## DEU


**1. Source, PostgreSQL `wdi_data`** (wide row, column "2023"): EG.FEC.RNEW.ZS = None, NY.GDP.PCAP.KD = 44368.99200748806, SP.POP.TOTL = 83287273

**1. Source, PostgreSQL `owid_co2`**: [('Germany', 'DEU', '2023', '591.3729858398438', '6.994504451751709')]

**1. Source, MongoDB `countries`**: {'names': {'common': 'Germany'}, 'codes': {'alpha_3': 'DEU'}, 'subregion': 'Western Europe', 'landlocked': False}

**2. Bronze `raw/wdi/2026-12-14/wdi_data.csv.gz`**: NY.GDP.PCAP.KD = 44368.99200748806, SP.POP.TOTL = 83287273, EG.FEC.RNEW.ZS = None

**2. Bronze `raw/owid_co2/2026-12-14/owid_co2.csv.gz`**: [{'iso_code': 'DEU', 'co2': '591.3729858398438', 'co2_per_capita': '6.994504451751709'}]

**2. Bronze `raw/rest_countries/2026-12-14/rest_countries.jsonl`**: [{'alpha_3': 'DEU', 'subregion': 'Western Europe', 'landlocked': False}]

**3. Silver `clean.wdi_indicators`** (long rows): NY.GDP.PCAP.KD = 44368.99200748806, SP.POP.TOTL = 83287273.0

**3. Silver `clean.owid_co2`**: [{'iso_code_raw': 'DEU', 'iso3': 'DEU', 'co2_mt': 591.3729858398438, 'co2_per_capita_t': 6.994504451751709}]

**3. Silver `clean.countries`**: [{'iso3': 'DEU', 'common_name': 'Germany', 'subregion': 'Western Europe', 'landlocked': False}]

**4. Gold `curated.country_year_profile`**: [{'iso3': 'DEU', 'country_name': 'Germany', 'year': 2023, 'region': 'Europe', 'subregion': 'Western Europe', 'landlocked': False, 'is_eu_member': True, 'income_group': 'High income', 'gdp_per_capita_usd': 44368.99200748806, 'population': 83287273.0, 'gdp_total_usd': 3695372350062.476, 'renewable_share_pct': None, 'co2_mt': 591.3729858398438, 'co2_per_capita_t': 6.994504451751709, 'co2_kg_per_usd_gdp': 0.16003068968945597}]
