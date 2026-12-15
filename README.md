# DS 4300 Project 2: Is Growth Decoupling from Carbon?

An ELT pipeline built on a medallion lakehouse (bronze, silver, gold). It joins three public datasets on the ISO alpha-3 country code:

| Dataset | What it adds | Source system |
|---|---|---|
| World Bank **WDI** (`WDICSV.csv`, `WDICountry.csv`) | GDP per capita, population, income group | PostgreSQL |
| **REST Countries** API v5 | subregion, landlocked flag, borders, languages, currencies | MongoDB |
| **OWID CO₂ and Greenhouse Gas Emissions** (third dataset) | CO₂ totals and per capita | PostgreSQL |

**Business questions**
1. **Decoupling by subregion:** which subregions grew GDP per capita from 2010 to 2023 while CO₂ per capita fell?
2. **Carbon intensity vs income:** within each income group, which countries emit the most CO₂ per US$ of GDP, and are landlocked countries more carbon-intensive than coastal ones?

## How to run

Requirements: Docker Desktop with **8 GB of memory** (Settings → Resources) and about 5 GB of free disk space.

```
docker compose up --build --exit-code-from serve_athena
```

That one command does everything, in order:

| Step | Compose service | What it does |
|---|---|---|
| infrastructure | `floci`, `postgres`, `mongo` | Floci emulates AWS (S3, Glue, Athena) locally, so no AWS account is needed. Postgres and Mongo are the source systems. |
| 2. Source systems | `bootstrap` | Downloads WDI and OWID once and caches them in `data/`. Loads them into Postgres (all columns TEXT, unchanged) and REST Countries into Mongo. Writes the baseline counts. |
| 3. Bronze | `extract_load` | Extracts each source unchanged to `s3://ds4300-p2/raw/<dataset>/<date>/`, with a `manifest.json` beside each file. Checks counts against the baseline. Safe to rerun on the same day. |
| 4. Silver | `spark_clean` | Spark reads the raw files, sets explicit types, unpivots WDI, flattens the REST JSON and explodes its lists into child tables. Normalizes the join keys and removes or flags duplicates and aggregates. Writes the Iceberg tables `lake.clean.*`. |
| 5. Gold | `spark_curate` | Joins the three sources into the Iceberg tables `lake.curated.country_year_profile` and `lake.curated.subregion_decoupling`, and records the join failures. |
| 6. Validation | `validate` | Row counts by layer, null and uniqueness checks on the keys, and a by-hand trace of USA, CHL and DEU. |
| 7. Serving | `serve_athena` | Registers the curated tables in the Glue Data Catalog, saves 3 Athena named queries, and runs them on Athena. |

The full run takes about 6 to 8 minutes; the first run takes longer because it builds the image and downloads about 300 MB. `--exit-code-from serve_athena` stops the containers once the last step finishes. Without it, Floci, Postgres and Mongo keep running until you press Ctrl+C.

Each step can also be rerun on its own, for example `docker compose run --rm --no-deps spark_curate`. Floci keeps S3 in memory, so after a Docker restart, run the full command again.

## Data access (no shared folder needed)

- **WDI and OWID:** too large for git (about 230 MB). `bootstrap` downloads them from their public URLs into `data/` (gitignored) and reuses the cached copy afterwards.
  - https://databank.worldbank.org/data/download/WDI_CSV.zip
  - https://owid-public.owid.io/data/co2/owid-co2-data.csv
- **REST Countries:** the API needs a key, so it was called once (3 paged requests) and saved to `snapshots/rest_countries.json`, which **is committed**. Graders need no key. To refresh it, delete the file and put `REST_COUNTRIES_API_KEY=...` in `.env` (see `.env.example`).

## Outputs (evidence for the report)

All of these are written to `output/`:

| File | Contents |
|---|---|
| `baseline_counts.json` | Step 2 row and document counts in Postgres and Mongo |
| `manifests/*.json`, `extract_summary.json` | Step 3 manifests and count checks |
| `clean_counts.json` | Step 4 rows dropped, flagged and deduplicated per dataset |
| `join_failures.json`, `curated_counts.json`, `curated_schemas.json` | Step 5 |
| `validation_report.md`, `trace.md` | Step 6 |
| `glue_tables.json`, `athena_summary.json`, `athena_results.md`, `athena/*.csv` | Step 7 query results |

## Repo layout

```
docker-compose.yml   every service and the order they run in
config.yaml          all settings: URLs, bucket, years, indicators, key crosswalks
pipeline/            one script per step, plus transforms.py (all cleaning and join logic)
sql/athena/          the 3 Athena queries
snapshots/           committed REST Countries snapshot
output/              evidence written by each run
report/              slide deck and the script that fills the course template
```

## Notes on the local AWS emulator (Floci)

- **Athena protocol:** recent `botocore` sends Athena requests in the newer `rest-json` protocol, which Floci does not route. `pipeline/common.py` loads a copy of the Athena API model switched back to the classic `json` protocol.
- **Iceberg file paths:** tables are written under `s3://` paths rather than `s3a://`, because Floci's Athena engine (DuckDB) cannot open `s3a://` paths.
- **Views:** Floci's Athena rejects `CREATE VIEW`, so the queries are served as Athena **named (saved) queries**.
