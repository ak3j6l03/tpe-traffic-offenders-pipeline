variable "credentials" {
  description = "My Credentials"
  default     = "./keys/my-creds.json"
}

variable "project" {
  description = "Project"
  default     = "traffic-offenders"
}

variable "region" {
  description = "Region"
  default     = "asia-east1"
}

variable "location" {
  description = "Project Location"
  default     = "asia-east1"
}

variable "bq_dataset_name" {
  description = "My BigQuery Dataset Name"
  default     = "traffic"
}

variable "gcs_bucket_name" {
  description = "My Storage Bucket Name"
  default     = "traffic-offenders-bucket"
}

variable "gcs_storage_class" {
  description = "Bucket Storage Class"
  default     = "STANDARD"
}