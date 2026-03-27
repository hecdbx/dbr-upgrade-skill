# Databricks notebook source
# Streaming Pipeline — Legacy DBR 12.2 patterns
# Ingests from Kafka, processes with stateful operations,
# writes to Delta with foreachBatch pattern.

import os
from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    col, from_json, window, expr, input_file_name,
    current_timestamp, element_at
)
from pyspark.sql.types import (
    StructType, StructField, StringType, IntegerType,
    DoubleType, TimestampType
)

# ---------------------------------------------------------------------------
# Spark configuration for streaming
# ---------------------------------------------------------------------------

spark.conf.set("spark.sql.shuffle.partitions", "100")
spark.conf.set("spark.sql.streaming.checkpointLocation", "/mnt/checkpoints/streaming/")
spark.conf.set("spark.databricks.delta.optimizeWrite.enabled", "true")

KAFKA_BOOTSTRAP = os.environ["KAFKA_BOOTSTRAP_SERVERS"]
KAFKA_TOPIC = os.environ.get("KAFKA_TOPIC", "events")

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

event_schema = StructType([
    StructField("event_id", StringType()),
    StructField("user_id", IntegerType()),
    StructField("action", StringType()),
    StructField("amount", DoubleType()),
    StructField("timestamp", TimestampType()),
])

# ---------------------------------------------------------------------------
# Read from Kafka
# ---------------------------------------------------------------------------

kafka_stream = (
    spark.readStream
    .format("kafka")
    .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP)
    .option("subscribe", KAFKA_TOPIC)
    .option("startingOffsets", "latest")
    .load()
)

parsed = (
    kafka_stream
    .selectExpr("CAST(value AS STRING) as json_str")
    .select(from_json(col("json_str"), event_schema).alias("data"))
    .select("data.*")
    .withColumn("source_file", input_file_name())
    .withColumn("processing_time", current_timestamp())
)

# ---------------------------------------------------------------------------
# Stateful aggregation with watermark
# ---------------------------------------------------------------------------

windowed_agg = (
    parsed
    .withWatermark("timestamp", "10 minutes")
    .groupBy(
        window(col("timestamp"), "5 minutes"),
        col("action")
    )
    .agg(
        expr("SUM(amount) as total_amount"),
        expr("COUNT(*) as event_count"),
        expr("AVG(amount) as avg_amount"),
    )
)

# ---------------------------------------------------------------------------
# foreachBatch with RDD operations inside
# ---------------------------------------------------------------------------

def process_batch(batch_df, batch_id):
    """Process each micro-batch with legacy RDD pattern."""
    if batch_df.isEmpty():
        return

    # RDD operation inside foreachBatch
    error_rdd = batch_df.rdd.filter(lambda row: row["total_amount"] < 0)
    error_count = error_rdd.count()
    if error_count > 0:
        print(f"Batch {batch_id}: {error_count} negative amounts detected")

    # Write to DBFS mount
    (batch_df
        .write
        .mode("append")
        .format("delta")
        .save("/mnt/silver/windowed_aggregates/"))

    # Cache intermediate results
    batch_df.cache()
    batch_df.createOrReplaceGlobalTempView("latest_batch")


# ---------------------------------------------------------------------------
# Auto Loader for file-based streaming
# ---------------------------------------------------------------------------

auto_loader_stream = (
    spark.readStream
    .format("cloudFiles")
    .option("cloudFiles.format", "json")
    .option("cloudFiles.useIncrementalListing", "auto")
    .option("cloudFiles.schemaLocation", "/mnt/checkpoints/autoloader/schema/")
    .load("/mnt/raw-data/streaming-events/")
)

auto_loader_enriched = (
    auto_loader_stream
    .withColumn("source", input_file_name())
    .withColumn("ingest_time", current_timestamp())
)

# ---------------------------------------------------------------------------
# Start streams with processingTime trigger
# ---------------------------------------------------------------------------

query1 = (
    windowed_agg
    .writeStream
    .outputMode("update")
    .foreachBatch(process_batch)
    .trigger(processingTime="30 seconds")
    .option("checkpointLocation", "/mnt/checkpoints/windowed_agg/")
    .start()
)

query2 = (
    auto_loader_enriched
    .writeStream
    .format("delta")
    .trigger(processingTime="1 minute")
    .option("checkpointLocation", "/mnt/checkpoints/autoloader/")
    .outputMode("append")
    .start("/mnt/silver/auto_loaded_events/")
)

# Continuous trigger for low-latency
query3 = (
    parsed
    .writeStream
    .format("delta")
    .trigger(continuous="1 second")
    .option("checkpointLocation", "/mnt/checkpoints/continuous/")
    .start("/mnt/silver/realtime_events/")
)

query1.awaitTermination()
query2.awaitTermination()
query3.awaitTermination()
