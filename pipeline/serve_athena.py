"""Step 7: serve the curated tables through the Glue Data Catalog and Athena (on Floci).

1. Register each curated table in Glue database `ds4300_curated`, twice:
     <table>          -> the Iceberg table (points at its current metadata.json)
     <table>_parquet  -> the Parquet copy in s3://<bucket>/serving/<table>/
   The Parquet copy is a fallback in case Floci's Athena can't read Iceberg.
2. Pick the source Athena can actually read (Iceberg first).
3. For each query in sql/athena/: save it as an Athena named (saved) query,
   create a view v_<name>, run it, and write the results to output/athena/.

If Athena itself fails, the same SQL runs on DuckDB over the Parquet files,
and the results are clearly labelled as a local fallback.
"""
import csv
import re
import tempfile
import time
from pathlib import Path

from common import APP_DIR, OUTPUT_DIR, aws_client, list_keys, load_config, log, read_json, wait_for, write_json

STEP = "serve_athena"
HIVE_TYPES = {"string": "string", "int": "int", "bigint": "bigint", "double": "double",
              "boolean": "boolean", "float": "float", "date": "date", "timestamp": "timestamp"}


# ------------------------------------------------------------------- Glue
def put_table(glue, db, table_input):
    try:
        glue.delete_table(DatabaseName=db, Name=table_input["Name"])
    except Exception:  # noqa: BLE001  (didn't exist yet)
        pass
    glue.create_table(DatabaseName=db, TableInput=table_input)


def columns(schema):
    return [{"Name": n, "Type": HIVE_TYPES.get(t, "string")} for n, t in schema]


def latest_iceberg_metadata(s3, bucket, cfg, name):
    lh = cfg["lakehouse"]
    prefix = f"{lh['warehouse'].split(bucket + '/', 1)[1]}/{lh['curated_namespace']}/{name}/metadata/"
    files = [k for k in list_keys(s3, bucket, prefix) if k.endswith(".metadata.json")]
    if not files:
        return None, None
    num = lambda k: int(re.findall(r"(\d+)", Path(k).name)[0])  # noqa: E731  v3.metadata.json -> 3
    return f"s3://{bucket}/{max(files, key=num)}", f"s3://{bucket}/{prefix.rsplit('/metadata/', 1)[0]}"


# ----------------------------------------------------------------- Athena
def athena_run(athena, cfg, sql, db):
    sv = cfg["serving"]
    qid = athena.start_query_execution(
        QueryString=sql, QueryExecutionContext={"Database": db},
        ResultConfiguration={"OutputLocation": sv["athena_output"]}, WorkGroup=sv["athena_workgroup"],
    )["QueryExecutionId"]
    for _ in range(300):
        st = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        if st["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if st["State"] != "SUCCEEDED":
        raise RuntimeError(f"Athena {st['State']}: {st.get('StateChangeReason')}")
    rows, token = [], None
    while True:
        kw = {"QueryExecutionId": qid, **({"NextToken": token} if token else {})}
        res = athena.get_query_results(**kw)
        rows += [[c.get("VarCharValue") for c in r["Data"]] for r in res["ResultSet"]["Rows"]]
        token = res.get("NextToken")
        if not token:
            break
    if not rows:
        return [], []
    return rows[0], rows[1:]  # first row = column headers


def duckdb_run(sql, parquet_dirs):
    """Local fallback: same SQL on DuckDB over the Parquet copies."""
    import duckdb

    con = duckdb.connect()
    for name, path in parquet_dirs.items():
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path}/*.parquet')")
    cur = con.execute(sql)
    return [d[0] for d in cur.description], [list(r) for r in cur.fetchall()]


def main():
    cfg = load_config()
    bucket, sv, a = cfg["bucket"], cfg["serving"], cfg["analysis"]
    db = sv["glue_database"]
    s3, glue, athena = aws_client(cfg, "s3"), aws_client(cfg, "glue"), aws_client(cfg, "athena")
    schemas, counts = read_json(OUTPUT_DIR / "curated_schemas.json"), read_json(OUTPUT_DIR / "curated_counts.json")

    wait_for(lambda: glue.get_databases(), "floci Glue", STEP)
    try:
        glue.create_database(DatabaseInput={"Name": db, "Description": "DS4300 P2 curated (gold) tables"})
    except glue.exceptions.AlreadyExistsException:
        pass

    # ---- 1. register in the Glue Data Catalog
    for name, schema in schemas.items():
        meta, location = latest_iceberg_metadata(s3, bucket, cfg, name)
        if meta:
            put_table(glue, db, {
                "Name": name, "TableType": "EXTERNAL_TABLE",
                "Parameters": {"table_type": "ICEBERG", "metadata_location": meta},
                "StorageDescriptor": {"Columns": columns(schema), "Location": location}})
            log(STEP, f"registered Iceberg table {db}.{name} -> {meta}")
        put_table(glue, db, {
            "Name": f"{name}_parquet", "TableType": "EXTERNAL_TABLE",
            "Parameters": {"classification": "parquet", "EXTERNAL": "TRUE"},
            "StorageDescriptor": {
                "Columns": columns(schema), "Location": f"s3://{bucket}/serving/{name}/",
                "InputFormat": "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat",
                "OutputFormat": "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat",
                "SerdeInfo": {"SerializationLibrary":
                              "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"}}})
        log(STEP, f"registered Parquet table {db}.{name}_parquet")
    write_json(OUTPUT_DIR / "glue_tables.json",
               [t["Name"] for t in glue.get_tables(DatabaseName=db)["TableList"]])

    # ---- 2. which registered source can Athena read?
    source, engine = {}, "athena"
    for name in schemas:
        for candidate in (name, f"{name}_parquet"):
            try:
                _, rows = athena_run(athena, cfg, f"SELECT COUNT(*) FROM {db}.{candidate}", db)
                n = int(rows[0][0])
                log(STEP, f"Athena reads {db}.{candidate}: {n:,} rows (Spark wrote {counts[name]:,})")
                if n == counts[name]:
                    source[name] = f"{db}.{candidate}"
                    break
            except Exception as e:  # noqa: BLE001
                log(STEP, f"Athena cannot read {db}.{candidate}: {e}")
    if len(source) < len(schemas):
        engine = "duckdb-local-fallback"
        log(STEP, "Athena could not read every table; using the local DuckDB fallback")

    # ---- 3. saved queries, views, results
    subs = {"profile": source.get("country_year_profile", "country_year_profile"),
            "decoupling": source.get("subregion_decoupling", "subregion_decoupling"),
            "year": a["end_year"]}
    tmp = Path(tempfile.mkdtemp())
    parquet_dirs = {}
    if engine != "athena":
        for name in schemas:
            d = tmp / name
            d.mkdir()
            for k in list_keys(s3, bucket, f"serving/{name}/"):
                if k.endswith(".parquet"):
                    s3.download_file(bucket, k, str(d / Path(k).name))
            parquet_dirs[name] = str(d)

    out_dir = OUTPUT_DIR / "athena"
    out_dir.mkdir(parents=True, exist_ok=True)
    summary, md = [], [f"# Query results (engine: {engine}, year: {a['end_year']})\n"]
    for sql_file in sorted((APP_DIR / "sql" / "athena").glob("*.sql")):
        qname = sql_file.stem
        sql = sql_file.read_text().format(**subs)
        status = {"query": qname, "engine": engine}
        if engine == "athena":
            try:
                athena.create_named_query(Name=qname, Database=db, QueryString=sql,
                                          Description=f"DS4300 P2 {qname}")
                status["saved_query"] = True
            except Exception as e:  # noqa: BLE001
                status["saved_query"] = f"failed: {e}"
            try:
                athena_run(athena, cfg, f"CREATE OR REPLACE VIEW v_{qname} AS {sql}", db)
                cols, rows = athena_run(athena, cfg, f"SELECT * FROM v_{qname}", db)
                status["view"] = f"{db}.v_{qname}"
            except Exception as e:  # noqa: BLE001
                log(STEP, f"view v_{qname} not created ({e}); running the saved query directly")
                status["view"] = f"failed: {e}"
                cols, rows = athena_run(athena, cfg, sql, db)
        else:
            local_sql = sql.replace(subs["profile"], "country_year_profile") \
                           .replace(subs["decoupling"], "subregion_decoupling")
            cols, rows = duckdb_run(local_sql, parquet_dirs)

        with open(out_dir / f"{qname}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        status["rows"] = len(rows)
        summary.append(status)
        buf = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        buf += ["| " + " | ".join("" if v is None else str(v) for v in r) + " |" for r in rows]
        md.append(f"## {qname}\n\n```sql\n{sql.strip()}\n```\n\n" + "\n".join(buf) + "\n")
        log(STEP, f"{qname}: {len(rows)} rows -> output/athena/{qname}.csv")

    (OUTPUT_DIR / "athena_results.md").write_text("\n".join(md))
    write_json(OUTPUT_DIR / "athena_summary.json", {"engine": engine, "sources": source, "queries": summary})
    log(STEP, "done")


if __name__ == "__main__":
    main()
