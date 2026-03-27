# Databricks notebook source
# ETL Pipeline — Legacy DBR 12.2 codebase
# This notebook processes raw events from S3 via DBFS mounts,
# enriches with lookup data, and writes to Delta tables.

import os
import imp
import json
from distutils.version import LooseVersion
from distutils.util import strtobool

import numpy as np
import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    col, lit, when, input_file_name, explode, udf, struct,
    from_json, to_json, current_timestamp, date_format,
    element_at, array_insert, split, to_binary, format_string
)
from pyspark.sql.types import (
    StructType, StructField, StringType, IntegerType,
    DoubleType, TimestampType, ArrayType, MapType
)

# ---------------------------------------------------------------------------
# Configuration — cluster env vars and custom Spark configs
# ---------------------------------------------------------------------------

API_KEY = os.environ["ENRICHMENT_API_KEY"]
ENV = os.environ.get("DEPLOYMENT_ENV", "production")
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "10000"))

spark.conf.set("spark.sql.legacy.parquet.int96RebaseModeInWrite", "CORRECTED")
spark.conf.set("spark.sql.legacy.parquet.datetimeRebaseModeInRead", "CORRECTED")
spark.conf.set("spark.sql.legacy.avro.datetimeRebaseModeInWrite", "CORRECTED")
spark.conf.set("spark.sql.shuffle.partitions", "400")
spark.conf.set("spark.sql.autoBroadcastJoinThreshold", "50m")
spark.conf.set("spark.databricks.delta.optimizeWrite.enabled", "true")
spark.conf.set("spark.databricks.delta.autoCompact.enabled", "true")
spark.conf.set("hive.aux.jars.path", "/dbfs/jars/custom-udf.jar")

# ---------------------------------------------------------------------------
# Schema definitions
# ---------------------------------------------------------------------------

raw_schema = StructType([
    StructField("event_id", StringType(), True),
    StructField("user_id", IntegerType(), True),
    StructField("event_type", StringType(), True),
    StructField("payload", StringType(), True),
    StructField("timestamp", TimestampType(), True),
    StructField("metadata", MapType(StringType(), StringType()), True),
    StructField("tags", ArrayType(StringType()), True),
])

# ---------------------------------------------------------------------------
# Data ingestion from DBFS mounts
# ---------------------------------------------------------------------------

raw_events = (
    spark.read
    .schema(raw_schema)
    .json("/mnt/raw-data/events/2024/")
)

# Track source file for lineage
raw_with_source = raw_events.withColumn("source_file", input_file_name())

# ---------------------------------------------------------------------------
# RDD-based data quality checks (legacy pattern)
# ---------------------------------------------------------------------------

quality_rdd = raw_with_source.rdd
null_count = quality_rdd.filter(lambda row: row["event_id"] is None).count()
duplicate_count = quality_rdd.map(lambda row: row["event_id"]).countByValue()
total_records = quality_rdd.count()

print(f"Quality report: {total_records} total, {null_count} nulls")

# Parallel collection for broadcast
lookup_rdd = spark.sparkContext.parallelize([
    ("click", 1.0), ("view", 0.5), ("purchase", 10.0), ("signup", 5.0)
])
weights_df = lookup_rdd.toDF(["event_type", "weight"])

# ---------------------------------------------------------------------------
# UDF with network call
# ---------------------------------------------------------------------------

import requests

@udf(returnType=StringType())
def enrich_user(user_id):
    """Call external API to get user segment — runs inside executor."""
    try:
        resp = requests.get(
            f"https://api.internal.company.com/users/{user_id}/segment",
            headers={"Authorization": f"Bearer {API_KEY}"},
            timeout=5
        )
        return resp.json().get("segment", "unknown")
    except Exception:
        return "unknown"

# ---------------------------------------------------------------------------
# Transformations
# ---------------------------------------------------------------------------

enriched = (
    raw_with_source
    .withColumn("user_segment", enrich_user(col("user_id")))
    .withColumn("payload_parsed", from_json(col("payload"), "struct<action:string,value:double>"))
    .withColumn("region", element_at(col("metadata"), "region"))
    .withColumn("first_tag", element_at(col("tags"), 1))
    .withColumn("hex_decoded", to_binary(col("event_id")))
    .withColumn("formatted", format_string("Event %s by user %d", col("event_type"), col("user_id")))
    .join(weights_df, "event_type", "left")
    .withColumn("score", col("weight") * col("payload_parsed.value"))
)

# Cache for multiple downstream uses
enriched.cache()
enriched.count()  # Materialize

# ---------------------------------------------------------------------------
# Aggregations with potential ANSI issues
# ---------------------------------------------------------------------------

daily_scores = spark.sql("""
    SELECT
        date_format(timestamp, 'yyyy-MM-dd') as event_date,
        event_type,
        CAST(SUM(score) AS INT) as total_score,
        CAST(AVG(score) AS SMALLINT) as avg_score,
        COUNT(*) as event_count,
        SUM(weight * payload_parsed.value) as weighted_total
    FROM enriched_view
    WHERE region IS ! NULL
      AND event_type ! IN ('test', 'debug')
    GROUP BY 1, 2
""")

# ---------------------------------------------------------------------------
# Write to DBFS mount paths
# ---------------------------------------------------------------------------

(enriched
    .write
    .mode("overwrite")
    .partitionBy("event_type")
    .parquet("/mnt/processed-data/enriched_events/"))

(daily_scores
    .write
    .mode("overwrite")
    .parquet("/mnt/processed-data/daily_scores/"))

# ---------------------------------------------------------------------------
# Pandas post-processing
# ---------------------------------------------------------------------------

summary_pdf = daily_scores.toPandas()
summary_pdf["score_bucket"] = np.where(
    summary_pdf["total_score"] > 100, "high", "low"
)

# Deprecated pandas operations
filtered = summary_pdf[summary_pdf["event_count"] > 10]
result = summary_pdf.append(filtered)
result.drop("weighted_total", axis=1, inplace=True)
result.fillna(0, inplace=True)
result.rename(columns={"event_date": "date"}, inplace=True)

# numpy deprecated aliases
dtypes_check = np.bool
int_check = np.int
float_check = np.float
complex_check = np.complex

# ---------------------------------------------------------------------------
# Module reload (legacy debugging pattern)
# ---------------------------------------------------------------------------

import importlib as _importlib_unused
imp.reload(json)

# Version check using distutils
if LooseVersion(pd.__version__) < LooseVersion("1.5.0"):
    print("Warning: old pandas version")

use_new_api = bool(strtobool(os.environ.get("USE_NEW_API", "false")))
