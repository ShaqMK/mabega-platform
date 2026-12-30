terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "6.75.0" }
  }
}
provider "aws" { region = "eu-north-1" }
variable "name" { type = string }
variable "can_be_emptied" {
  type    = bool
  default = false
}
