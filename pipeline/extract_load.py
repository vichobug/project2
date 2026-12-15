"""Step 3: extract each dataset from its source system and load it, unchanged,
into the bronze layer: s3://<bucket>/raw/<dataset>/<date_loaded>/

- Postgres tables -> gzipped CSV (header + rows exactly as stored)
- Mongo collection -> JSON Lines (one document per line; Mongo's internal _id is left out)

Safe to run twice on the same day: the day's folder is emptied before writing,
so a rerun replaces the files instead of adding duplicates.

Each folder gets a manifest.json (source system, extract time, files, row counts),
and the row counts are checked against the Step 2 baseline.
"""
import gzip
import json

from common import (DATA_DIR, OUTPUT_DIR, aws_client, count_csv_rows, delete_prefix, ensure_bucket,
                    list_keys, load_config, log, mongo_db, now_iso, pg_connect, read_json, run_date,
                    sha256_file, wait_for, write_json)

STEP = "extract_load"
STAGING = DATA_DIR / "staging"


def extract_postgres(conn, table, out_path):
    """COPY the table to a gzipped CSV. The count is taken inside the same
    transaction, so it describes exactly the rows that were exported."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cur.execute(f'SELECT count(*) FROM "{table}"')
        source_rows = cur.fetchone()[0]
        with gzip.open(out_path, "wb") as gz, \
                cur.copy(f'COPY (SELECT * FROM "{table}") TO STDOUT WITH (FORMAT csv, HEADER true)') as copy:
            for chunk in copy:
                gz.write(chunk)
    return source_rows, count_csv_rows(out_path)


def extract_mongo(db, collection, out_path):
    source_rows = db[collection].count_documents({})
    written = 0
    with open(out_path, "w", encoding="utf-8") as f:
        for doc in db[collection].find({}, {"_id": 0}):
            f.write(json.dumps(doc, ensure_ascii=False, default=str) + "\n")
            written += 1
    return source_rows, written


def main():
    cfg = load_config()
    bucket, date = cfg["bucket"], run_date()
    s3 = aws_client(cfg, "s3")
    wait_for(lambda: ensure_bucket(s3, bucket), "floci S3", STEP)
    conn = wait_for(lambda: pg_connect(cfg), "postgres", STEP)
    db = mongo_db(cfg)
    baseline = read_json(OUTPUT_DIR / "baseline_counts.json")["datasets"]
    STAGING.mkdir(parents=True, exist_ok=True)

    summary = {}
    for name, spec in cfg["datasets"].items():
        started = now_iso()
        local = STAGING / spec["file"]
        if spec["source_system"] == "postgres":
            source_rows, file_rows = extract_postgres(conn, spec["object"], local)
        else:
            source_rows, file_rows = extract_mongo(db, spec["object"], local)

        prefix = f"raw/{name}/{date}/"
        removed = delete_prefix(s3, bucket, prefix)  # idempotency: replace, never append
        key = prefix + spec["file"]
        s3.upload_file(str(local), bucket, key)
        size_in_s3 = s3.head_object(Bucket=bucket, Key=key)["ContentLength"]

        manifest = {
            "dataset": name,
            "source_system": spec["source_system"],
            "source_object": spec["object"],
            "extract_started_at": started,
            "extract_finished_at": now_iso(),
            "date_loaded": date,
            "files": [{"key": key, "format": "csv.gz" if key.endswith(".gz") else "jsonl",
                       "bytes": size_in_s3, "sha256": sha256_file(local), "rows": file_rows}],
            "row_count": file_rows,
            "source_row_count": source_rows,
            "baseline_row_count": baseline[name]["rows"],
            "matches_source": file_rows == source_rows,
            "matches_baseline": file_rows == baseline[name]["rows"],
            "upload_verified": size_in_s3 == local.stat().st_size,
            "objects_replaced_from_earlier_run_today": removed,
        }
        s3.put_object(Bucket=bucket, Key=prefix + "manifest.json",
                      Body=json.dumps(manifest, indent=2).encode(), ContentType="application/json")
        write_json(OUTPUT_DIR / "manifests" / f"{name}.json", manifest)

        objects_now = list_keys(s3, bucket, prefix)
        summary[name] = {k: manifest[k] for k in
                         ("row_count", "baseline_row_count", "matches_baseline", "upload_verified")}
        summary[name]["objects_in_folder"] = len(objects_now)
        log(STEP, f"{name}: {file_rows:,} rows -> s3://{bucket}/{key} "
                  f"(baseline {baseline[name]['rows']:,}, replaced {removed} old objects)")

    write_json(OUTPUT_DIR / "extract_summary.json", {"date_loaded": date, "datasets": summary})
    bad = [n for n, s in summary.items() if not (s["matches_baseline"] and s["upload_verified"])]
    if bad:
        raise SystemExit(f"Row counts or uploads did not match for: {bad}")
    log(STEP, "done: all bronze counts match the Step 2 baseline")


if __name__ == "__main__":
    main()
