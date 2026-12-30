terraform {
  required_version = ">= 1.11"
  required_providers {
    aws = { source = "hashicorp/aws", version = "6.75.0" }
  }
  # The bucket's name comes from:  terraform init -backend-config="bucket=..."
  backend "s3" {
    key          = "dev/platform.tfstate"
    region       = "eu-north-1"
    use_lockfile = true
    encrypt      = true
  }
}
variable "suffix" { type = string }
variable "email" { type = string }
variable "with_budget" {
  type        = bool
  default     = true
  description = "false on the pretend AWS, which can't make budgets"
}
variable "boundary" {
  type    = string
  default = null
}
locals { env = "dev" }
provider "aws" {
  region = "eu-north-1"
  default_tags { tags = { project = "mabega", env = local.env } }
}
module "storage" {
  source = "../../modules/storage"
  env    = local.env
  suffix = var.suffix

  can_be_emptied = true # dev only
}
module "catalogue" {
  source    = "../../modules/catalogue"
  env       = local.env
  warehouse = module.storage.buckets["warehouse"]
}
module "compute" {
  source    = "../../modules/compute"
  env       = local.env
  warehouse = module.storage.buckets["warehouse"]
}
module "access" {
  source    = "../../modules/access"
  boundary  = var.boundary
  env       = local.env
  landing   = module.storage.buckets["landing"]
  warehouse = module.storage.buckets["warehouse"]
}
module "monitoring" {
  count  = var.with_budget ? 1 : 0
  source = "../../modules/monitoring"
  env    = local.env
  email  = var.email
}
