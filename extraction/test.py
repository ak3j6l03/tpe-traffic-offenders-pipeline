import requests
from bs4 import BeautifulSoup

# Taipei dataset page
url = "https://data.gov.tw/dataset/148203"
html = requests.get(url).text
soup = BeautifulSoup(html, "html.parser")

# Target year and months 
target_year = 2025
target_months = list(range(1, 13))

# Scrape and collect only the selected year/month
data = []

for item in soup.select("li.resource-item"):
    # get download link
    link_tag = item.select_one("a[href*='download']")
    if not link_tag:
        continue
    link = link_tag["href"]

    # get filename span ending with '交通違規累犯.csv'
    filename_tag = next((s for s in item.find_all("span") if s.text.strip().endswith("交通違規累犯.csv")), None)
    if not filename_tag:
        continue
    filename = filename_tag.text.strip()

    # convert ROC → Gregorian year/month
    roc_year_str, month_str = filename.split("交通")[0].split("-")
    year = int(roc_year_str) + 1911
    month = int(month_str)

    if year == target_year and month in target_months:
        data.append((year, month, link))

# Preview results
for y, m, url in data:
    print(y, m, url)