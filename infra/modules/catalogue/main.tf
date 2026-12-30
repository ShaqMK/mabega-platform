# One database and four tables, written down. No crawler guesses the types.
variable "env" { type = string }
variable "warehouse" { type = string }
locals {
  tables = {
    claims         = [["claim_id", "string"], ["member_no", "string"], ["clinic_code", "string"], ["visit_date", "date"], ["visit_type", "string"], ["medicine_code", "string"], ["quantity", "int"], ["amount_ksh", "bigint"]]
    payments       = [["payment_id", "string"], ["claim_id", "string"], ["paid_date", "date"], ["amount_ksh", "bigint"]]
    clinic_month   = [["clinic_code", "string"], ["claims", "bigint"], ["amount_ksh", "bigint"]]
    finance_report = [["claims", "bigint"], ["amount_ksh", "string"]]
  }
}
resource "aws_glue_catalog_database" "this" {
  name        = "mabega_${var.env}"
  description = "Questions about these tables: ask Kerubo"
}
resource "aws_glue_catalog_table" "this" {
  for_each      = local.tables
  name          = each.key
  database_name = aws_glue_catalog_database.this.name
  table_type    = "EXTERNAL_TABLE"
  parameters    = { classification = "parquet" }
  storage_descriptor {
    location      = "s3://${var.warehouse}/${each.key}/"
    input_format  = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"
    ser_de_info { serialization_library = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe" }
    dynamic "columns" {
      for_each = each.value
      content {
        name = columns.value[0]
        type = columns.value[1]
      }
    }
  }
}
