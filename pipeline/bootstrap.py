"""Step 2: set up the source systems.

1. Download the source files once and cache them in ./data (not in git).
   The REST Countries API is called once and saved to ./snapshots/rest_countries.json,
   which IS committed, so graders never need an API key.
2. Load WDI and OWID (tabular CSV) into PostgreSQL, every column as TEXT,
   exactly as the files have them.
3. Load REST Countries (nested JSON) into MongoDB, one document per country.
4. Record baseline row/document counts in output/baseline_counts.json.

Re-running is safe: tables and the collection are dropped and reloaded.
"""
import csv
import json
import os
import shutil
import time
import zipfile
from pathlib import Path

import requests

from common import (DATA_DIR, OUTPUT_DIR, SNAPSHOT_DIR, count_csv_rows, load_config, log,
                    mongo_db, now_iso, pg_connect, wait_for, write_json)

STEP = "bootstrap"
HEADERS = {"User-Agent": "ds4300-p2-student-pipeline/1.0"}


# ------------------------------------------------------------------ downloads
def download(url, dest):
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size > 0:
        log(STEP, f"using cached {dest.name}")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    log(STEP, f"downloading {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=300, headers=HEADERS) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.rename(dest)
    return dest


def get_wdi_files(cfg):
    """WDI comes as one zip; we need the data file and the country file."""
    folder = DATA_DIR / "wdi"
    data_csv, country_csv = folder / "wdi_data.csv", folder / "wdi_country.csv"
    if data_csv.exists() and country_csv.exists():
        log(STEP, "using cached WDI CSVs")
        return data_csv, country_csv
    zip_path = download(cfg["sources"]["wdi_zip_url"], folder / "WDI_CSV.zip")
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        data_name = next(n for n in names if Path(n).name in ("WDICSV.csv", "WDIData.csv"))
        country_name = next(n for n in names if Path(n).name == "WDICountry.csv")
        for member, target in [(data_name, data_csv), (country_name, country_csv)]:
            with z.open(member) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
    return data_csv, country_csv


def get_rest_snapshot(cfg):
    """Page through the REST Countries v5 API once, politely, and save the result."""
    path = SNAPSHOT_DIR / "rest_countries.json"
    if path.exists():
        log(STEP, "using committed REST Countries snapshot")
        return path
    key = os.environ.get("REST_COUNTRIES_API_KEY", "rc_live_demo")
    url, limit = cfg["sources"]["rest_countries_url"], cfg["sources"]["rest_countries_page_size"]
    countries, offset, retries = [], 0, 0
    while True:
        r = requests.get(url, params={"limit": limit, "offset": offset},
                         headers={**HEADERS, "Authorization": f"Bearer {key}"}, timeout=60)
        if r.status_code == 429 and retries < 5:  # rate limited: back off and retry
            retries += 1
            time.sleep(10)
            continue
        r.raise_for_status()
        body = r.json()["data"]
        page, meta = body["objects"], body.get("meta", {})
        total = meta.get("total", 0)
        countries += page
        log(STEP, f"REST Countries: fetched {len(countries)} of {total}")
        if not page or len(countries) >= total or len(page) < limit:
            break
        offset += len(page)
        time.sleep(1)  # stay far below the 20 requests / 10 s limit
    if len(countries) < 200:
        raise SystemExit(f"Only {len(countries)} countries returned. The demo key only returns a sample: "
                         "create a free key at restcountries.com and run with REST_COUNTRIES_API_KEY=<key>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(countries, ensure_ascii=False, indent=1))
    return path


# --------------------------------------------------------------- PostgreSQL
def load_csv_into_postgres(conn, table, csv_path):
    """Create a table whose columns match the CSV header (all TEXT) and COPY the
    file in unchanged. Typing happens later, in Spark (Step 4)."""
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        header = next(csv.reader(f))
    columns = [(h.strip() or f"unnamed_{i}") for i, h in enumerate(header)]
    column_sql = ", ".join('"{}" TEXT'.format(c.replace('"', '""')) for c in columns)
    with conn.cursor() as cur:
        cur.execute(f'DROP TABLE IF EXISTS "{table}"')
        cur.execute(f'CREATE TABLE "{table}" ({column_sql})')
        with open(csv_path, "rb") as f, \
                cur.copy(f'COPY "{table}" FROM STDIN WITH (FORMAT csv, HEADER true)') as copy:
            while chunk := f.read(1 << 20):
                copy.write(chunk)
        cur.execute(f'SELECT count(*) FROM "{table}"')
        return cur.fetchone()[0]


def main():
    cfg = load_config()
    ds = cfg["datasets"]

    wdi_data, wdi_country = get_wdi_files(cfg)
    owid = download(cfg["sources"]["owid_co2_url"], DATA_DIR / "owid" / "owid-co2-data.csv")
    rest = get_rest_snapshot(cfg)

    conn = wait_for(lambda: pg_connect(cfg), "postgres", STEP)
    db = mongo_db(cfg)
    wait_for(lambda: db.command("ping"), "mongo", STEP)

    baseline = {}
    for name, path in [("wdi", wdi_data), ("wdi_country", wdi_country), ("owid_co2", owid)]:
        table = ds[name]["object"]
        log(STEP, f"loading {path.name} into postgres table {table}")
        rows = load_csv_into_postgres(conn, table, path)
        file_rows = count_csv_rows(path)
        baseline[name] = {"source_system": "postgres", "object": table, "rows": rows,
                          "source_file": path.name, "source_file_rows": file_rows,
                          "loaded_completely": rows == file_rows}
        log(STEP, f"  {table}: {rows:,} rows (file has {file_rows:,})")

    docs = json.loads(Path(rest).read_text())
    coll = db[ds["rest_countries"]["object"]]
    coll.drop()
    coll.insert_many(docs)
    n_docs = coll.count_documents({})
    baseline["rest_countries"] = {"source_system": "mongodb", "object": coll.name, "rows": n_docs,
                                  "source_file": rest.name, "source_file_rows": len(docs),
                                  "loaded_completely": n_docs == len(docs)}
    log(STEP, f"  mongo {coll.name}: {n_docs:,} documents")

    write_json(OUTPUT_DIR / "baseline_counts.json", {"recorded_at": now_iso(), "datasets": baseline})
    if not all(b["loaded_completely"] for b in baseline.values()):
        raise SystemExit("A source did not load completely; see output/baseline_counts.json")
    log(STEP, "done")


if __name__ == "__main__":
    main()
