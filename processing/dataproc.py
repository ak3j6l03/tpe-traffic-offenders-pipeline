import argparse
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, substring, concat

parser = argparse.ArgumentParser()
parser.add_argument("--year", type=int, required=True)
args = parser.parse_args()

spark = SparkSession.builder \
    .appName("TrafficData") \
    .getOrCreate()

raw_path = f"gs://traffic-offenders-bucket/{args.year}/*.csv"

df = spark.read \
    .option("header", True) \
    .option("inferSchema", True) \
    .csv(raw_path)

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
    if old in df.columns:
        df = df.withColumnRenamed(old, new)

df = df.dropna(subset=["violation_year_month", "violation_type", "city"])

df = df.withColumn("year", col("roc_year") + 1911)

df = df.withColumn(
    "violation_year_month",
    concat(col("year"), substring(col("violation_year_month"), 4, 3))
)

df.write.format("bigquery") \
  .option("table", f"traffic-offenders.traffic_{args.year}.traffic_processed") \
  .option("temporaryGcsBucket", "traffic-offenders-bucket") \
  .mode("overwrite") \
  .save()

spark.stop()