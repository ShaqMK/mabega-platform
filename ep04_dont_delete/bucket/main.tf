variable "name" { type = string }
variable "can_be_emptied" { type = bool }
resource "aws_s3_bucket" "this" {
  bucket        = var.name
  force_destroy = var.can_be_emptied
}
resource "aws_s3_bucket_versioning" "this" {
  bucket = aws_s3_bucket.this.id
  versioning_configuration { status = "Enabled" }
}
