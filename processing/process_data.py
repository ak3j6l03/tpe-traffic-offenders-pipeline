import os
import argparse
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, substring, concat

parser = argparse.ArgumentParser()
parser.add_argument("--year", type=int, required=True)
args = parser.parse_args()

# -------------------------
# Credentials
# -------------------------
cred_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
if not cred_path:
    raise ValueError("GOOGLE_APPLICATION_CREDENTIALS not set")

# -------------------------
# Spark BigQuery connector
# -------------------------
BQ_VER = "0.34.0"
SCALA = "2.12"
bq_coord = f"com.google.cloud.spark:spark-bigquery-with-dependencies_{SCALA}:{BQ_VER}"

spark = SparkSession.builder \
    .appName("TrafficData") \
    .config("spark.jars.packages", bq_coord) \
    .config("spark.hadoop.google.cloud.auth.service.account.enable", "true") \
    .config("spark.hadoop.google.cloud.auth.service.account.json.keyfile", cred_path) \
    .getOrCreate()

# -------------------------
# Read raw CSV from GCS
# -------------------------
raw_path = f"gs://traffic-offenders-bucket/{args.year}/*"
df = spark.read \
    .option("header", True) \
    .option("inferSchema", True) \
    .csv(raw_path)

# -------------------------
# Rename and clean columns
# -------------------------
col_mapping = {
    "違規年月份": "violation_year_month",
    "年齡": "age",
    "違規人性別": "gender",
    "違規態樣": "violation_type",
    "年度": "roc_year",
    "月份": "month",
    "縣市": "city",
    "縣市代碼": "city_code"
}

for old, new in col_mapping.items():
    df = df.withColumnRenamed(old, new)

critical_cols = ["violation_year_month", "violation_type", "city"]
df = df.dropna(subset=critical_cols)

# Convert ROC year to Gregorian
df = df.withColumn("year", col("roc_year") + 1911)
df = df.withColumn(
    "violation_year_month",
    concat(col("year"), substring(col("violation_year_month"), 4, 3))
)

# -------------------------
# Write to BigQuery
# -------------------------
df.write.format("bigquery") \
  .option("table", f"traffic-offenders.traffic.traffic_processed_{args.year}") \
  .option("temporaryGcsBucket", "traffic-offenders-bucket") \
  .mode("overwrite") \
  .save()

spark.stop()