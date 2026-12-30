# Two buckets: files as they arrive, and the tables we make from them.
variable "env" { type = string }
variable "suffix" { type = string }
variable "can_be_emptied" {
  type        = bool
  default     = false
  description = "true lets a destroy delete the files too. Only for dev."
}

resource "aws_s3_bucket" "this" {
  for_each = toset(["landing", "warehouse"])
  bucket   = "mabega-${var.env}-${each.key}-${var.suffix}"

  force_destroy = var.can_be_emptied
}
resource "aws_s3_bucket_versioning" "this" {
  for_each = aws_s3_bucket.this
  bucket   = each.value.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_public_access_block" "this" {
  for_each                = aws_s3_bucket.this
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_lifecycle_configuration" "this" {
  for_each = aws_s3_bucket_versioning.this
  bucket   = each.value.bucket
  rule {
    id     = "old-versions-30-days"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration { noncurrent_days = 30 }
  }
}
output "buckets" { value = { for k, b in aws_s3_bucket.this : k => b.id } }
