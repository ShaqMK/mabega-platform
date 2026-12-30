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
variable "db_password" {
  type      = string
  sensitive = true
}

resource "aws_s3_bucket" "landing" {
  bucket = var.name
  tags   = { owner = var.owner }
}

# Stands in for anything that takes a password: a database, a user, a secret
resource "terraform_data" "database" {
  input = var.db_password
}
