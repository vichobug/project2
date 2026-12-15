"""Step 5: join the three cleaned datasets on the normalized ISO3 key and build
the curated (gold) Iceberg tables that answer the business questions.

Outputs
  lake.curated.country_year_profile   1 row = one country in one year
  lake.curated.subregion_decoupling   1 row = one subregion, start year vs end year
  s3://<bucket>/serving/<table>/      Parquet copies, a fallback for Athena
  output/join_failures.json           which countries failed to join, per pair
  output/curated_counts.json, output/curated_schemas.json
"""
from pyspark.sql import functions as F

from common import OUTPUT_DIR, load_config, log, write_json
from spark_session import build_spark, table_name, write_iceberg
from transforms import (build_country_year_profile, build_subregion_decoupling, join_failures,
                        wdi_wide)

STEP = "spark_curate"


def main():
    cfg = load_config()
    a, bucket = cfg["analysis"], cfg["bucket"]
    start, end = a["start_year"], a["end_year"]
    spark = build_spark(cfg, STEP)
    t = lambda name: spark.table(table_name(cfg, "clean", name))  # noqa: E731

    wdi_ind, wdi_country, owid, countries = t("wdi_indicators"), t("wdi_country"), t("owid_co2"), t("countries")

    # ---- which rows fail to join, and why (documented in the report)
    wide = wdi_wide(wdi_ind, a["wdi_indicators"], start, end)
    wdi_countries = wide.join(wdi_country.filter(~F.col("is_aggregate")).select("iso3"), "iso3")
    owid_countries = owid.filter(~F.col("is_aggregate") & F.col("year").between(start, end))
    names = (countries.select("iso3", F.col("common_name").alias("name"))
             .unionByName(wdi_country.select("iso3", F.col("country_name").alias("name")))
             .unionByName(owid.filter(~F.col("is_aggregate")).select("iso3", F.col("country_name").alias("name")))
             .dropDuplicates(["iso3"]))
    failures = {
        "country_level": [
            join_failures(wdi_countries, owid_countries, "wdi", "owid", names),
            join_failures(wdi_countries, countries, "wdi", "rest", names),
            join_failures(owid_countries, countries, "owid", "rest", names),
        ],
        "row_level_country_years": {
            "wdi_rows": wdi_countries.count(),
            "owid_rows": owid_countries.count(),
            "wdi_rows_without_owid_match": wdi_countries.join(owid_countries, ["iso3", "year"], "left_anti").count(),
            "owid_rows_without_wdi_match": owid_countries.join(wdi_countries, ["iso3", "year"], "left_anti").count(),
        },
        "excluded_aggregates": {
            "wdi_aggregate_codes": wdi_country.filter("is_aggregate").count(),
            "owid_aggregate_rows_in_years": owid.filter(F.col("is_aggregate") & F.col("year").between(start, end)).count(),
        },
    }
    write_json(OUTPUT_DIR / "join_failures.json", failures)
    for pair in failures["country_level"]:
        sides = [k for k in pair if k.startswith("only_in_")]
        log(STEP, f"{pair['pair']}: {pair['matched_countries']} matched, "
                  + ", ".join(f"{len(pair[s])} {s}" for s in sides))

    # ---- curated tables
    profile = build_country_year_profile(wide, wdi_country, owid, countries).cache()
    decoupling = build_subregion_decoupling(profile, start, end).cache()

    counts, schemas = {}, {}
    for name, df in [("country_year_profile", profile), ("subregion_decoupling", decoupling)]:
        write_iceberg(spark, cfg, "curated", name, df)
        # Parquet copy so Athena can read it even if Floci's Athena can't read Iceberg
        df.coalesce(1).write.mode("overwrite").parquet(f"s3a://{bucket}/serving/{name}/")
        counts[name] = df.count()
        schemas[name] = [(f.name, f.dataType.simpleString()) for f in df.schema.fields]
        log(STEP, f"{name}: {counts[name]:,} rows")

    write_json(OUTPUT_DIR / "curated_counts.json", counts)
    write_json(OUTPUT_DIR / "curated_schemas.json", schemas)
    spark.stop()
    log(STEP, "done")


if __name__ == "__main__":
    main()
