"""Incremental Bronze ingestion for Databricks Serverless Structured Streaming.

Uses AvailableNow to consume currently available Event Hubs messages and stop.
A Databricks serverless job can run this notebook on a recurring schedule; each
run resumes from the same Structured Streaming checkpoints.
"""

from pyspark.sql.functions import col, current_timestamp, to_date

spark.conf.set("spark.sql.session.timeZone", "UTC")

NAMESPACE = "eaqi-eventhubs-uaenorth-01"
BOOTSTRAP = f"{NAMESPACE}.servicebus.windows.net:9093"
CREDENTIAL = "eaqi-eventhubs"
BRONZE_ROOT = "abfss://bronze@egypthairqualitylake.dfs.core.windows.net/eaqi"
CHECKPOINT_ROOT = "abfss://checkpoints@egypthairqualitylake.dfs.core.windows.net/eaqi"
MAX_OFFSETS = "500"
TOPICS = {
    "air-quality": "air_quality",
    "openaq-measurements": "openaq_measurements",
    "weather": "weather",
}

queries = {}
for topic, dataset in TOPICS.items():
    kafka_stream = (
        spark.readStream.format("kafka")
        .option("databricks.serviceCredential", CREDENTIAL)
        .option("kafka.bootstrap.servers", BOOTSTRAP)
        .option("subscribe", topic)
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "true")
        .option("maxOffsetsPerTrigger", MAX_OFFSETS)
        .option("kafka.request.timeout.ms", "60000")
        .option("kafka.metadata.max.age.ms", "180000")
        .load()
    )
    records = (
        kafka_stream.select(
            col("key").cast("string").alias("kafka_key"),
            col("value").cast("string").alias("raw_value"),
            col("topic"),
            col("partition"),
            col("offset"),
            col("timestamp").alias("kafka_timestamp"),
        )
        .withColumn("ingestion_timestamp", current_timestamp())
        .withColumn("ingestion_date", to_date(col("ingestion_timestamp")))
    )
    output_path = f"{BRONZE_ROOT}/{dataset}"
    checkpoint_path = f"{CHECKPOINT_ROOT}/{dataset}"
    query = (
        records.writeStream.format("parquet")
        .outputMode("append")
        .option("path", output_path)
        .option("checkpointLocation", checkpoint_path)
        .partitionBy("ingestion_date")
        .trigger(availableNow=True)
        .start()
    )
    queries[dataset] = (query, output_path)

for dataset, (query, output_path) in queries.items():
    query.awaitTermination()
    count = spark.read.parquet(output_path).count()
    print(
        f"BRONZE_AVAILABLE_NOW_SUCCESS dataset={dataset} rows={count} output={output_path}"
    )
