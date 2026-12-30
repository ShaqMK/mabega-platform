# The whole platform on the pretend AWS (Episode 3 onwards). Copy all three files of this folder next to main.tf.
# Tables and Athena need the pretend account's number. Buckets only work here without it, so they get their own copy.
provider "aws" {
  access_key                  = "pretend"
  secret_key                  = "pretend"
  s3_use_path_style           = true
  skip_credentials_validation = true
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

module "storage" {
  providers = { aws = aws.buckets }
}
