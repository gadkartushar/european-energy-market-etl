"""Optional PySpark conversion of the supplied ENTSO-E wide CSV to Parquet."""
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql.functions import col, to_timestamp

ROOT = Path(__file__).resolve().parent
source = ROOT / "data" / "raw" / "entsoe" / "entsoe_data_2024_2025.csv"
destination = ROOT / "data" / "processed" / "spark" / "entsoe_hourly"

spark = SparkSession.builder.appName("EnverusEnergyMarketENTSOE").getOrCreate()
try:
    frame = spark.read.option("header", True).option("inferSchema", True).csv(str(source))
    frame = frame.withColumn("datetime_parsed", to_timestamp(col("datetime")))
    frame = frame.withColumnRenamed("country", "bidding_zone")
    frame.write.mode("overwrite").partitionBy("bidding_zone").parquet(str(destination))
    print(f"Wrote {frame.count()} ENTSO-E rows to {destination}")
finally:
    spark.stop()
