"""Shared helpers used by every pipeline step.

Each step is a separate script that runs in its own container (see
docker-compose.yml). They all read config.yaml and talk to the same services,
so the connection code lives here once.
"""
import datetime as dt
import gzip
import hashlib
import json
import os
import time
from pathlib import Path

import yaml

APP_DIR = Path(os.environ.get("APP_DIR", "/app"))
CONFIG_PATH = Path(os.environ.get("CONFIG_PATH", APP_DIR / "config.yaml"))
DATA_DIR = APP_DIR / "data"          # cached downloads (not in git)
SNAPSHOT_DIR = APP_DIR / "snapshots"  # small committed snapshot of the REST API
OUTPUT_DIR = APP_DIR / "output"       # counts, manifests, traces, query results for the report


def log(step, msg):
    print(f"[{dt.datetime.now():%H:%M:%S}] [{step}] {msg}", flush=True)


def load_config():
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def run_date():
    """The <date_loaded> folder used in S3. Override with RUN_DATE=YYYY-MM-DD."""
    return os.environ.get("RUN_DATE") or dt.date.today().isoformat()


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- AWS (Floci)
def _classic_athena_models():
    """Recent botocore talks to Athena with the newer 'rest-json' protocol, but
    Floci only understands the classic 'json' protocol (POST / with an
    X-Amz-Target header), so its router mistakes the calls for S3 requests.
    Write a copy of the Athena API model switched back to classic json and
    return the folder, so the client can load it instead of the bundled one."""
    import botocore.session

    folder = Path("/tmp/botocore-models")
    model = botocore.session.get_session().get_component("data_loader").load_service_model("athena", "service-2")
    meta = model["metadata"]
    if meta.get("protocol") != "json":
        meta.update(protocol="json", protocols=["json"], jsonVersion="1.1", targetPrefix="AmazonAthena")
        for op in model["operations"].values():
            op["http"] = {"method": "POST", "requestUri": "/"}
        out = folder / "athena" / meta["apiVersion"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "service-2.json").write_text(json.dumps(model))
    return folder


def aws_client(cfg, service):
    import boto3
    from botocore.config import Config

    aws = cfg["aws"]
    session = boto3.session.Session()
    if service == "athena":
        loader = session._session.get_component("data_loader")
        loader.search_paths.insert(0, str(_classic_athena_models()))
    return session.client(
        service,
        endpoint_url=aws["endpoint"],
        region_name=aws["region"],
        aws_access_key_id=aws["access_key"],
        aws_secret_access_key=aws["secret_key"],
        config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 5}),
    )


def ensure_bucket(s3, bucket):
    try:
        s3.head_bucket(Bucket=bucket)
    except Exception:
        s3.create_bucket(Bucket=bucket)


def list_keys(s3, bucket, prefix):
    keys = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        keys += [o["Key"] for o in page.get("Contents", [])]
    return keys


def delete_prefix(s3, bucket, prefix):
    keys = list_keys(s3, bucket, prefix)
    for i in range(0, len(keys), 1000):
        s3.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": k} for k in keys[i:i + 1000]]})
    return len(keys)


def latest_raw_prefix(s3, bucket, dataset):
    """raw/<dataset>/<date>/ for RUN_DATE if it exists, otherwise the newest date."""
    wanted = f"raw/{dataset}/{run_date()}/"
    if list_keys(s3, bucket, wanted):
        return wanted
    resp = s3.list_objects_v2(Bucket=bucket, Prefix=f"raw/{dataset}/", Delimiter="/")
    dates = sorted(p["Prefix"] for p in resp.get("CommonPrefixes", []))
    if not dates:
        raise RuntimeError(f"No raw data found for {dataset}; run extract_load first")
    return dates[-1]


def read_manifest(s3, bucket, dataset):
    prefix = latest_raw_prefix(s3, bucket, dataset)
    body = s3.get_object(Bucket=bucket, Key=prefix + "manifest.json")["Body"].read()
    return json.loads(body)


# ------------------------------------------------------------ source systems
def pg_connect(cfg):
    import psycopg

    p = cfg["postgres"]
    return psycopg.connect(host=p["host"], port=p["port"], user=p["user"],
                           password=p["password"], dbname=p["database"], autocommit=True)


def mongo_db(cfg):
    from pymongo import MongoClient

    m = cfg["mongo"]
    return MongoClient(m["uri"], serverSelectionTimeoutMS=5000)[m["database"]]


def wait_for(check, what, step, timeout=240):
    """Retry `check` until it works; services take a few seconds to start."""
    start, last = time.time(), None
    while time.time() - start < timeout:
        try:
            return check()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3)
    raise RuntimeError(f"[{step}] timed out waiting for {what}: {last}")


# --------------------------------------------------------------------- files
def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str, ensure_ascii=False))


def read_json(path):
    return json.loads(Path(path).read_text())


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_csv_rows(path):
    """Data rows in a CSV (or .csv.gz), not counting the header. Uses a real
    CSV parser so quoted fields containing newlines count as one row."""
    import csv

    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", newline="", encoding="utf-8-sig") as f:
        return sum(1 for _ in csv.reader(f)) - 1
