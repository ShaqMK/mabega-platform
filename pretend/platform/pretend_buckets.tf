# The provider that only the buckets use, on the pretend AWS
provider "aws" {
  alias  = "buckets"
  region = "eu-north-1"
  default_tags { tags = { project = "mabega", env = local.env } }

  access_key                  = "pretend"
  secret_key                  = "pretend"
  s3_use_path_style           = true
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  endpoints {
    athena    = "http://127.0.0.1:5000"
    budgets   = "http://127.0.0.1:5000"
    glue      = "http://127.0.0.1:5000"
    iam       = "http://127.0.0.1:5000"
    s3        = "http://127.0.0.1:5000"
    s3control = "http://127.0.0.1:5000"
    sts       = "http://127.0.0.1:5000"
  }
}
