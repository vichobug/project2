"""Step 4: read the bronze files from S3 with Spark, clean them, and write each
cleaned dataset as an Iceberg table in lake.clean.*  (the silver layer).

The cleaning rules themselves live in transforms.py; this file only does I/O
and records the counts for the report in output/clean_counts.json.
"""
from common import OUTPUT_DIR, aws_client, load_config, log, read_manifest, write_json
from spark_session import build_spark, write_iceberg
from transforms import (REST_SCHEMA, clean_countries, clean_owid, clean_wdi_country,
                        clean_wdi_indicators)

STEP = "spark_clean"


def read_csv(spark, path, multiline=False):
    # Postgres COPY escapes quotes by doubling them (""), so escape='"' is required.
    # Every column is read as a string; types are set explicitly in transforms.py.
    return (spark.read.option("header", True).option("multiLine", multiline)
            .option("quote", '"').option("escape", '"').csv(path))


def main():
    cfg = load_config()
    bucket, a = cfg["bucket"], cfg["analysis"]
    cw = a["iso3_crosswalk"]
    s3 = aws_client(cfg, "s3")
    spark = build_spark(cfg, STEP)

    def raw_path(dataset):
        m = read_manifest(s3, bucket, dataset)
        return f"s3a://{bucket}/{m['files'][0]['key']}", m["row_count"]

    counts = {}

    path, n = raw_path("wdi")
    log(STEP, f"reading {path}")
    df, stats = clean_wdi_indicators(read_csv(spark, path), a["wdi_indicators"].keys(), cw)
    counts["wdi_indicators"] = {"source_dataset": "wdi", "manifest_rows": n, **stats}
    write_iceberg(spark, cfg, "clean", "wdi_indicators", df)

    path, n = raw_path("wdi_country")
    df, stats = clean_wdi_country(read_csv(spark, path, multiline=True), cw)
    counts["wdi_country"] = {"source_dataset": "wdi_country", "manifest_rows": n, **stats}
    write_iceberg(spark, cfg, "clean", "wdi_country", df)

    path, n = raw_path("owid_co2")
    log(STEP, f"reading {path}")
    df, stats = clean_owid(read_csv(spark, path), a["owid_columns"], cw, a.get("owid_name_crosswalk"))
    counts["owid_co2"] = {"source_dataset": "owid_co2", "manifest_rows": n, **stats}
    write_iceberg(spark, cfg, "clean", "owid_co2", df)

    path, n = raw_path("rest_countries")
    log(STEP, f"reading {path}")
    tables, stats = clean_countries(spark.read.schema(REST_SCHEMA).json(path), cw)
    counts["countries"] = {"source_dataset": "rest_countries", "manifest_rows": n, **stats}
    for name, tdf in tables.items():
        write_iceberg(spark, cfg, "clean", name, tdf)

    write_json(OUTPUT_DIR / "clean_counts.json", counts)
    for name, c in counts.items():
        log(STEP, f"{name}: raw {c['manifest_rows']:,} -> clean {c['clean_rows']:,}")
    spark.stop()
    log(STEP, "done")


if __name__ == "__main__":
    main()
