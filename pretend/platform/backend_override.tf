# The state, in a bucket of the pretend AWS. The bucket and the key come from the init command
terraform {
  backend "s3" {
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
