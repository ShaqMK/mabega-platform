terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "6.75.0" }
  }
}
provider "aws" {
  region = "eu-north-1"
}
variable "name" { type = string }
variable "owner" { default = "wekesa" }

resource "aws_s3_bucket" "landing" {
  bucket = var.name
  tags   = { owner = var.owner }
}
