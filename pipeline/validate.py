"""Step 6: validation.

1. Row counts layer by layer: source DB -> bronze (raw) -> silver (clean) -> gold (curated)
2. Join keys in clean/curated tables: no nulls, unique where expected
3. A by-hand trace of a few countries from the source systems to the curated table

Writes output/validation_report.md (+ .json). Exits with an error if a key check fails.
"""
from pyspark.sql import functions as F

from common import (OUTPUT_DIR, aws_client, load_config, log, mongo_db, pg_connect, read_json,
                    read_manifest, write_json)
from spark_session import build_spark, table_name
from spark_clean import read_csv

STEP = "validate"


def key_check(df, keys):
    total = df.count()
    nulls = {k: df.filter(F.col(k).isNull()).count() for k in keys}
    dups = total - df.dropDuplicates(keys).count()
    return {"rows": total, "null_keys": nulls, "duplicate_keys": dups,
            "passed": dups == 0 and not any(nulls.values())}


def md_table(rows, cols):
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join("" if r.get(c) is None else str(r.get(c)) for c in cols) + " |" for r in rows]
    return "\n".join(out)


def main():
    cfg = load_config()
    a, bucket = cfg["analysis"], cfg["bucket"]
    year, cw = a["end_year"], a["iso3_crosswalk"]
    spark = build_spark(cfg, STEP)
    s3 = aws_client(cfg, "s3")
    t = lambda layer, name: spark.table(table_name(cfg, layer, name))  # noqa: E731

    baseline = read_json(OUTPUT_DIR / "baseline_counts.json")["datasets"]
    clean_counts = read_json(OUTPUT_DIR / "clean_counts.json")
    curated_counts = read_json(OUTPUT_DIR / "curated_counts.json")
    manifests = {d: read_manifest(s3, bucket, d) for d in cfg["datasets"]}

    # ---------------------------------------------------------- 1. layer counts
    clean_for = {"wdi": "wdi_indicators", "wdi_country": "wdi_country", "owid_co2": "owid_co2",
                 "rest_countries": "countries"}
    layers = []
    for ds, clean_name in clean_for.items():
        c = clean_counts[clean_name]
        notes = []
        if ds == "wdi":
            notes.append(f"kept {c['rows_for_selected_indicators']:,} rows for {len(a['wdi_indicators'])} "
                         f"indicators; unpivoted to {c['unpivoted_rows']:,} country-indicator-year rows; "
                         f"dropped {c['empty_cells_dropped']:,} empty cells")
        for k in ("duplicates_removed", "exact_duplicates_removed", "key_duplicates_removed",
                  "null_keys_dropped", "aggregates_flagged"):
            if c.get(k):
                notes.append(f"{k.replace('_', ' ')}: {c[k]:,}")
        layers.append({"dataset": ds, "source_rows": baseline[ds]["rows"],
                       "raw_rows": manifests[ds]["row_count"], "clean_table": clean_name,
                       "clean_rows": c["clean_rows"], "notes": "; ".join(notes)})
    curated_rows = [{"table": k, "rows": v} for k, v in curated_counts.items()]

    # ------------------------------------------------------------ 2. key checks
    checks = {
        "curated.country_year_profile (iso3, year)": key_check(t("curated", "country_year_profile"), ["iso3", "year"]),
        "curated.subregion_decoupling (subregion)": key_check(t("curated", "subregion_decoupling"), ["subregion"]),
        "clean.countries (iso3)": key_check(t("clean", "countries"), ["iso3"]),
        "clean.wdi_country (iso3)": key_check(t("clean", "wdi_country"), ["iso3"]),
        "clean.wdi_indicators (iso3, indicator_code, year)":
            key_check(t("clean", "wdi_indicators"), ["iso3", "indicator_code", "year"]),
        "clean.owid_co2 countries only (iso3, year)":
            key_check(t("clean", "owid_co2").filter(~F.col("is_aggregate")), ["iso3", "year"]),
    }

    # --------------------------------------------------------------- 3. trace
    conn, db = pg_connect(cfg), mongo_db(cfg)
    codes = list(a["wdi_indicators"])
    raw = {d: f"s3a://{bucket}/{manifests[d]['files'][0]['key']}" for d in cfg["datasets"]}
    raw_wdi, raw_owid = read_csv(spark, raw["wdi"]), read_csv(spark, raw["owid_co2"])
    raw_rest = spark.read.json(raw["rest_countries"])
    trace_md = [f"# By-hand trace: {', '.join(a['trace_countries'])} in {year}\n"]
    for iso3 in a["trace_countries"]:
        alt = [iso3] + [k for k, v in cw.items() if v == iso3]  # codes that map to this country
        sec = [f"## {iso3}\n"]
        with conn.cursor() as cur:
            cur.execute(f'SELECT "Indicator Code", "{year}" FROM "wdi_data" '
                        f'WHERE upper(trim("Country Code")) = ANY(%s) AND "Indicator Code" = ANY(%s) '
                        f'ORDER BY 1', (alt, codes))
            sec.append(f"**1. Source, PostgreSQL `wdi_data`** (wide row, column \"{year}\"): "
                       + ", ".join(f"{c} = {v}" for c, v in cur.fetchall()))
            cur.execute('SELECT country, iso_code, year, co2, co2_per_capita FROM "owid_co2" '
                        'WHERE iso_code = ANY(%s) AND year = %s', (alt, str(year)))
            sec.append(f"**1. Source, PostgreSQL `owid_co2`**: {cur.fetchall()}")
        doc = db[cfg["datasets"]["rest_countries"]["object"]].find_one(
            {"codes.alpha_3": {"$in": alt}}, {"_id": 0, "names.common": 1, "codes.alpha_3": 1,
                                             "subregion": 1, "landlocked": 1})
        sec.append(f"**1. Source, MongoDB `countries`**: {doc}")

        r = (raw_wdi.filter(F.upper(F.trim(F.col("Country Code"))).isin(alt) & F.col("Indicator Code").isin(codes))
             .select("Indicator Code", str(year)).collect())
        sec.append(f"**2. Bronze `{manifests['wdi']['files'][0]['key']}`**: "
                   + ", ".join(f"{x[0]} = {x[1]}" for x in r))
        r = raw_owid.filter(F.col("iso_code").isin(alt) & (F.col("year") == str(year))) \
            .select("iso_code", "co2", "co2_per_capita").collect()
        sec.append(f"**2. Bronze `{manifests['owid_co2']['files'][0]['key']}`**: {[x.asDict() for x in r]}")
        r = raw_rest.filter(F.col("codes.alpha_3").isin(alt)).select("codes.alpha_3", "subregion", "landlocked").collect()
        sec.append(f"**2. Bronze `{manifests['rest_countries']['files'][0]['key']}`**: {[x.asDict() for x in r]}")

        r = t("clean", "wdi_indicators").filter((F.col("iso3") == iso3) & (F.col("year") == year)) \
            .select("indicator_code", "value").collect()
        sec.append("**3. Silver `clean.wdi_indicators`** (long rows): "
                   + ", ".join(f"{x[0]} = {x[1]}" for x in r))
        r = t("clean", "owid_co2").filter((F.col("iso3") == iso3) & (F.col("year") == year)) \
            .select("iso_code_raw", "iso3", "co2_mt", "co2_per_capita_t").collect()
        sec.append(f"**3. Silver `clean.owid_co2`**: {[x.asDict() for x in r]}")
        r = t("clean", "countries").filter(F.col("iso3") == iso3) \
            .select("iso3", "common_name", "subregion", "landlocked").collect()
        sec.append(f"**3. Silver `clean.countries`**: {[x.asDict() for x in r]}")

        r = t("curated", "country_year_profile").filter((F.col("iso3") == iso3) & (F.col("year") == year)).collect()
        sec.append(f"**4. Gold `curated.country_year_profile`**: {[x.asDict() for x in r]}")
        trace_md.append("\n\n".join(sec) + "\n")
    (OUTPUT_DIR / "trace.md").write_text("\n".join(trace_md))

    # ---------------------------------------------------------------- report
    report = ["# Validation report\n", "## Row counts by layer\n",
              md_table(layers, ["dataset", "source_rows", "raw_rows", "clean_table", "clean_rows", "notes"]),
              "\n### Curated tables\n", md_table(curated_rows, ["table", "rows"]),
              "\n## Join key checks\n",
              md_table([{"table / key": k, **{x: v[x] for x in ("rows", "null_keys", "duplicate_keys", "passed")}}
                        for k, v in checks.items()],
                       ["table / key", "rows", "null_keys", "duplicate_keys", "passed"]),
              "\nSee output/trace.md for the by-hand trace and output/join_failures.json for join failures.\n"]
    (OUTPUT_DIR / "validation_report.md").write_text("\n".join(report))
    write_json(OUTPUT_DIR / "validation_report.json", {"layers": layers, "curated": curated_rows, "key_checks": checks})
    spark.stop()

    failed = [k for k, v in checks.items() if not v["passed"]]
    raw_ok = all(l["source_rows"] == l["raw_rows"] for l in layers)
    log(STEP, f"source==raw counts: {raw_ok}; key checks failed: {failed or 'none'}")
    if failed or not raw_ok:
        raise SystemExit("Validation failed; see output/validation_report.md")
    log(STEP, "done")


if __name__ == "__main__":
    main()
