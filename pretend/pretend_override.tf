# The pretend AWS. Copy this file next to main.tf, and nothing you do reaches a real account.
# For the whole platform in infra/environments, copy the three files in pretend/platform instead.
# Start it first:   pip install "moto[server]==5.2.7"   then   moto_server -p 5000
provider "aws" {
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
