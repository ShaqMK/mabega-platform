# The same, for a state that is kept in a bucket (Episode 2 onwards)
terraform {
  backend "s3" {
    bucket                      = "mabega-state"
    key                         = "pretend.tfstate"
    region                      = "eu-north-1"
    use_lockfile                = true
    access_key                  = "pretend"
    secret_key                  = "pretend"
    use_path_style              = true
    skip_credentials_validation = true
    skip_requesting_account_id  = true
    skip_metadata_api_check     = true
    endpoints                   = { s3 = "http://127.0.0.1:5000" }
  }
}
