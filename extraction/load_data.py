import os
import json
import argparse
import requests
from bs4 import BeautifulSoup
from google.cloud import storage

parser = argparse.ArgumentParser()
parser.add_argument("--year", type=int, required=True)
args = parser.parse_args()

# -------------------------
# Config
# -------------------------
GCS_BUCKET = "traffic-offenders-bucket"
cred_json = json.loads(os.environ["GOOGLE_APPLICATION_CREDENTIALS"])

# Target year and months (Gregorian)
TARGET_YEAR = args.year
TARGET_MONTHS = list(range(1, 13))  # all months, or [1,2,3]

DATASET_URL = "https://data.gov.tw/dataset/148203"

# -------------------------
# Initialize GCS client
# -------------------------
client = storage.Client.from_service_account_info(cred_json)
bucket = client.get_bucket(GCS_BUCKET)

# -------------------------
# Scrape dataset page
# -------------------------
html = requests.get(DATASET_URL).text
soup = BeautifulSoup(html, "html.parser")

data_to_upload = []

for item in soup.select("li.resource-item"):
    link_tag = item.select_one("a[href*='download']")
    if not link_tag:
        continue
    link = link_tag["href"]

    # find span with filename like '111-10交通違規累犯.csv'
    filename_tag = next((s for s in item.find_all("span") if s.text.strip().endswith("交通違規累犯.csv")), None)
    if not filename_tag:
        continue
    filename = filename_tag.text.strip()

    # convert ROC → Gregorian year/month
    roc_year_str, month_str = filename.split("交通")[0].split("-")
    year = int(roc_year_str) + 1911
    month = int(month_str)

    if year == TARGET_YEAR and month in TARGET_MONTHS:
        data_to_upload.append((year, month, link, filename))

# -------------------------
# Download & upload to GCS
# -------------------------
for year, month, url, filename in data_to_upload:
    print(f"Processing {filename} ...")

    response = requests.get(url, stream=True)
    response.raise_for_status()

    # Build filename with year/month
    new_filename = f"traffic_{year}_{month:02d}.csv"

    # GCS path: year folder + new filename
    gcs_path = f"{year}/{new_filename}"

    blob = bucket.blob(gcs_path)
    if blob.exists():
        print(f"{gcs_path} already exists, skipping...")
    else:
        blob.upload_from_file(response.raw, content_type="text/csv")
        print(f"Uploaded {gcs_path} to gs://{GCS_BUCKET}")