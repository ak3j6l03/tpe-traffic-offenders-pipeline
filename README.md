# Taipei Repeat Traffic Offenders Data Pipeline

## Problem Description

Traffic accidents in Taiwan have been increasingly reported in the news, often involving repeat offenders and raising concerns about elderly drivers. This project uses Taipei’s monthly updated repeat traffic offenders dataset to analyze patterns such as age distribution and violation types.

By aggregating the data yearly and visualizing it in a dashboard, the goal is to generate insights that can support better traffic safety policies and regulations.

## Tech Stack

| Component           | Tool / Platform                     |
|--------------------|------------------------------------|
| Cloud               | Google Cloud Platform (GCP)        |
| IaC                 | Terraform                          |
| Data Lake           | Google Cloud Storage (GCS)         |
| Data Warehouse      | BigQuery                           |
| Batch Processing    | PySpark (Dataproc)                 |
| Transformations     | dbt (GitHub + Kestra)             |
| Orchestration       | Kestra (Docker Compose)            |
| Dashboard           | Looker Studio                      |
| Containerization    | Docker / Docker Compose            |

## Projcet Architecture

![alt text](images/architecture.png)

This is a hybrid data pipeline. Initial data processing (cleaning and merging) is done using PySpark in an ETL style, then analytics transformations are performed in BigQuery using dbt in an ELT style. Orchestration and job management are handled by Kestra running in Docker Compose. This pipeline provides an end-to-end flow from raw data extraction to dashboard visualization.

## Data Sources

The data used for this project was obtained from the [Taiwan Government Open Data Platform](https://data.gov.tw/dataset/148203).  

For demonstration purposes, this pipeline processes data from **January to December 2024** and **January to December 2025**. Each month contains over 5,000 rows, and the total for these two years roughly exceeds 60,000 rows. Users who wish to explore earlier years’ data can further run this pipeline to process additional records.

## Infrastructure as Code

Use Terraform to provision the cloud infrastructure for the pipeline:
- Create a **GCS bucket** for raw data storage, with lifecycle rules to handle incomplete uploads.
- Create a **BigQuery dataset** for source tables.

Before running, create a **GCP project** and a **service account** with the necessary roles (e.g., Storage Admin, BigQuery Admin). Download its `creds.json` and store it locally. Terraform uses this file to authenticate and deploy the resources.

## Extraction (Python Web Scraper)

`extraction/load_data.py` extracts raw traffic offenders data and uploads it to the GCS bucket.

- The script scrapes *Taiwan Government Open Data Platform* because the monthly download links do not follow a regular pattern. It searches for links using HTML tags to locate the correct CSV files.
- Raw CSV files are then uploaded to the GCS bucket, organized by year, with month included in each filename.
- The script accepts a **year** as an input argument, which can be provided by Kestra when running the job.

This ensures that all monthly raw data for the target year is automatically collected and stored in the data lake.

## Preprocessing (PySpark)

`processing/dataproc.py` reads raw CSV files from the GCS bucket, cleans the data, renames columns to English, and merges all monthly files for the target year into a single table in BigQuery.

- The script is uploaded to the GCS bucket and executed via Kestra, which triggers a Dataproc job to run it.
- Each year’s data is processed into one consolidated BigQuery table, using a temporary GCS bucket for intermediate storage.
- Before running, ensure **Dataproc** has access to the GCS bucket by using a **service account** with BigQuery Admin, **Dataproc Worker**, and Storage Admin roles.

The script accepts a **year** argument, which can be passed by Kestra when executing the job.

## Transformation (dbt)

The dbt project transforms the processed traffic offenders data in BigQuery into analytics-ready tables for reporting.

### Project Structure

```text
dbt-traffic/
├── models/
│   ├── staging/
│   │   ├── stg_traffic_offenders.sql
│   │   ├── sources.yml
│   │   └── schema.yml
│   │
│   ├── intermediate/
│   │   ├── int_traffic_offenders.sql
│   │   └── schema.yml
│   │
│   └── marts/
│       └── reporting/
│           ├── rpt_age_distribution.sql
│           ├── rpt_age_distribution_cumulative.sql
│           ├── rpt_gender_distribution.sql
│           ├── rpt_gender_distribution_cumulative.sql
│           ├── rpt_monthly_violations.sql
│           ├── rpt_monthly_violations_cumulative.sql
│           ├── rpt_violation_type.sql
│           ├── rpt_violation_type_cumulative.sql
│           └── schema.yml
│
├── seeds/
│   └── violation_type_lookup.csv
│
├── macros/
│   └── generate_schema_name.sql
│
└── dbt_project.yml
```

### Macro

- `generate_schema_name.sql`

    Although dbt recommends not modifying this macro, it is used here to:
    - Allow configuration of schema names, storing cumulative tables in a general dataset while keeping yearly tables in the original (default) dataset.
    - Allow Kestra to automatically manage dataset names for each run.

This ensures consistent naming conventions and enables flexible, automated management of both yearly and cumulative tables.

### Models 

- **Staging (`stg_traffic_offenders`):** 

    Reads from the BigQuery source table for a given year, which can be specified via Kestra. Cleans and casts columns to appropriate types, and filters out invalid ages.

- **Intermediate (`int_traffic_offenders`):**

    Joins the staging table with the violation type lookup to standardize violation types in English and normalize gender values.

- **Marts / Reporting:**

    Builds final analytical tables for dashboards. 

    - **Non-cumulative tables:** <br>
        Yearly data only, stored in the default dataset: `DBT_DATASET`_`DBT_YEAR`.

    - **Cumulative tables:** <br>
        Aggregates data from all previously run years (e.g., 2024 + 2025) for longitudinal reporting, stored in a general dataset: `DBT_DATASET`.

### Lineage Diagram

![alt text](images/lineage2.png)

### Paritioning & Clustering

- The monthly table (`rpt_monthly_violations`) is partitioned by **date**, allowing queries to scan only relevant time ranges instead of the full table.

- Other reporting tables are clustered by categorical columns such as **age**, **gender**, or **repeat_violation_type** to optimize query performance. This groups similar values together, reducing the amount of data scanned during filtering and aggregation.

These optimizations improve BigQuery query performance, which in turn reduces dashboard load times and enables faster interactive filtering in Looker Studio.

### Incremental Loading

Cumulative tables use `materialized='incremental'` in dbt to append new yearly data while preventing duplicates. For example, when running 2025 after 2024, the incremental logic ensures only new years are added:

```sql
{% if is_incremental() %}
-- Prevent duplicate years
WHERE {{ env_var('DBT_YEAR') }} NOT IN (
    SELECT DISTINCT year FROM {{ this }}
)
{% endif %}
```
This ensures efficient updates, keeps historical yearly data intact, and avoids duplicate records in cumulative tables.

## Orchestration (Kestra)

Kestra orchestrates the end-to-end pipeline by coordinating extraction, preprocessing, and transformation through modular, parameterized flows.

```text
orchestration/
├── docker/
│   └── docker-compose.yaml
├── flow/
│   └── pipeline.yaml
└── subflows/
    ├── extraction.yaml
    ├── processing.yaml
    └── transformation.yaml
```

### Flow Overview

![alt text](images/flow.png) 

The pipeline is structured with a parent flow (`pipeline.yml`) that triggers three subflows sequentially:

- Extraction (`extraction.yml`) → collects raw data and uploads to GCS
- Loading (`processing.yml`) → runs PySpark on Dataproc and loads data into BigQuery
- Transformation (`transformation.yml`) → executes dbt models to build analytics tables

The parent flow passes runtime parameters such as **year** and **dbt_command** to each stage, enabling flexible and reusable executions.

### Subflows
- **Extraction:**

    ![alt text](images/subflow-1.png)
    Runs a Python script inside a Docker container to scrape data from the source website and upload raw CSV files to GCS. Dependencies are installed at runtime, and GCP credentials are injected via environment variables.

- **Loading:**

    ![alt text](images/subflow-2.png)
    - Creates a year-specific BigQuery dataset if it does not exist
    - Uploads the PySpark script to GCS
    - Submits a Dataproc PySpark batch job to process raw data from GCS and write cleaned data into BigQuery

    >💡**Note:** <br>
    > Kestra may occasionally mark the `run_pyspark` task as failed even though the Dataproc batch job completes successfully. This is a reporting issue in Kestra, not a failure of the job itself.

- **Transformation:**

    ![alt text](images/subflow-3.png)
    - Syncs the dbt project from GitHub
    - Runs dbt commands (dbt build or dbt debug) inside a container
    - Uses environment variables to dynamically configure dataset names and target year

### Gantt Chart

![alt text](images/gantt.png)

## Visualization (Looker Studio)

View the interactive dashboards in Looker Studio: [Open Dashboard](https://lookerstudio.google.com/s/i1nXvl1kNYY)

Looker Studio is used to build dashboards on top of the cumulative reporting tables in BigQuery.  

- Connects directly to the cumulative tables created by dbt, providing an up-to-date view of repeat traffic offenders.
- Supports key metrics such as:
  - Age distribution
  - Gender distribution
  - Monthly violations
  - Violations by violation type
- Displays yearly trends, enabling longitudinal analysis.
- Allows easy filtering by **year** and **age** for interactive exploration.

### 2025 Dashboard 
![alt text](images/dashboard-1.png)

### 2024 Dashboard
![alt text](images/dashboard-2.png)

## Reproducibility

### Prerequisites
* Google Cloud Platform account
* GCP and Dataproc service account
* Terraform installed
* Docker and Docker Compose installed
* Git installed

### Steps to Run

1. Clone the Project Repository
    ```bash
    git clone https://github.com/ak3j6l03/tpe-traffic-offenders-pipeline.git
    cd tpe-traffic-offenders-pipeline
    ```

2. Terraform Deployment

    Update `variables.tf` with your GCP project ID and region

    ```bash
    # Initialize
    cd teraform
    terraform init

    # Apply configuration
    terraform apply
    ```
    Type `yes` when prompted.

3. Start Kestra

    ```bash
    cd orchestration/docker
    docker-compose up -d
    ```
    Access Kestra UI at http://localhost:8080 <br>
    Default username: admin@kestra.io, Password: Admin1234

4. Store Secrets in Kestra KV

    Manually add all required sensitive values to the Kestra KV store under the same namespace as your flows.
    ![alt text](images/kvs.png)
    
5. Import Flows and Load Scripts

    - Import the pipeline YAML files from the `flows/` and `subflows/` directories into Kestra.  
    - Upload the required Python scripts (e.g., `load_data.py` and `dataproc.py`) as **namespace files** so they can be accessed during execution.

6. Run the Pipeline via Kestra
    - Parent flow: pipeline
    - Subflows: extraction -> processing -> transformation
    
    Input arguments like `year` and `dbt_command` can be set in the parent flow

7. View the Dashboard
    
    Open Looker Studio dashboard connected to the cumulative BigQuery tables:
 [View Dashboard](https://lookerstudio.google.com/s/i1nXvl1kNYY)

## Future Improvements

- **CI/CD Integration:**  
  Implement CI/CD pipelines (e.g., GitHub Actions) to automate dbt testing, builds, and deployment.

- **Expand Data Coverage:**  
  The current dataset focuses on Taipei only. More comprehensive analysis would require the government to expand data collection to include multiple cities.

- **Pipeline Scheduling:**  
  Add automated triggers and backfill capabilities in Kestra to support scheduled runs (e.g., monthly ingestion and yearly aggregation).

## Observations

- The dashboard highlights that **driving without a license** is a significant violation pattern and may require stricter enforcement.  
- The pipeline is designed to support both **monthly updates** (as new data is released) and **yearly analysis** for trend exploration.