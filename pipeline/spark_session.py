"""Builds the SparkSession used by the clean, curate and validate steps.

Three things are wired up here:
1. s3a://  -> lets Spark read and write files in Floci's S3 (hadoop-aws).
2. Iceberg -> the table format for the clean and curated layers.
3. A catalog named `lake` -> where Iceberg keeps track of tables.
   Tables are then addressed as lake.<namespace>.<table>, e.g. lake.clean.owid_co2.
"""
import os

from pyspark.sql import SparkSession


def build_spark(cfg, app_name):
    aws, lh = cfg["aws"], cfg["lakehouse"]
    cat = lh["catalog"]
    b = (
        SparkSession.builder.appName(app_name)
        .master(os.environ.get("SPARK_MASTER", "local[*]"))
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "3g"))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.sql.extensions",
                "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
        # --- S3 access through Floci
        .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
        .config("spark.hadoop.fs.s3.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")  # s3:// paths too
        .config("spark.hadoop.fs.s3a.endpoint", aws["endpoint"])
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
        .config("spark.hadoop.fs.s3a.access.key", aws["access_key"])
        .config("spark.hadoop.fs.s3a.secret.key", aws["secret_key"])
        .config("spark.hadoop.fs.s3a.aws.credentials.provider",
                "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider")
        # --- Iceberg catalog
        .config(f"spark.sql.catalog.{cat}", "org.apache.iceberg.spark.SparkCatalog")
    )
    if lh["catalog_type"] == "glue":
        b = (b.config(f"spark.sql.catalog.{cat}.catalog-impl", "org.apache.iceberg.aws.glue.GlueCatalog")
             .config(f"spark.sql.catalog.{cat}.warehouse", lh["warehouse"].replace("s3a://", "s3://"))
             .config(f"spark.sql.catalog.{cat}.io-impl", "org.apache.iceberg.aws.s3.S3FileIO")
             .config(f"spark.sql.catalog.{cat}.s3.endpoint", aws["endpoint"])
             .config(f"spark.sql.catalog.{cat}.s3.path-style-access", "true")
             .config(f"spark.sql.catalog.{cat}.glue.endpoint", aws["endpoint"])
             .config(f"spark.sql.catalog.{cat}.client.region", aws["region"]))
    else:  # hadoop catalog: metadata lives in S3 under the warehouse folder
        b = (b.config(f"spark.sql.catalog.{cat}.type", "hadoop")
             .config(f"spark.sql.catalog.{cat}.warehouse", lh["warehouse"]))

    jars = os.environ.get("SPARK_EXTRA_JARS")
    if jars:
        b = b.config("spark.jars", jars)
    spark = b.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def table_name(cfg, layer, name):
    lh = cfg["lakehouse"]
    return f"{lh['catalog']}.{lh[layer + '_namespace']}.{name}"


def write_iceberg(spark, cfg, layer, name, df):
    """Create or fully replace an Iceberg table (reruns never duplicate rows)."""
    lh = cfg["lakehouse"]
    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS {lh['catalog']}.{lh[layer + '_namespace']}")
    full = table_name(cfg, layer, name)
    df.writeTo(full).using("iceberg").createOrReplace()
    return full
