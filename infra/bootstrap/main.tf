# Runs once, first, from a person's computer: the bucket that holds everybody else's state.
terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "6.75.0" }
  }
}
variable "suffix" { type = string }
provider "aws" {
  region = "eu-north-1"
  default_tags { tags = { project = "mabega", env = "shared" } }
}
resource "aws_s3_bucket" "state" {
  bucket = "mabega-state-${var.suffix}"
}
resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
