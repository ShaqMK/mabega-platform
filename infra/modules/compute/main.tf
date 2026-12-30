# Athena: SQL on the tables, with a limit so one bad query can't cost much.
variable "env" { type = string }
variable "warehouse" { type = string }
resource "aws_athena_workgroup" "this" {
  name          = "mabega-${var.env}"
  force_destroy = true
  configuration {
    enforce_workgroup_configuration = true
    bytes_scanned_cutoff_per_query  = 104857600
    result_configuration { output_location = "s3://${var.warehouse}/results/" }
  }
}
