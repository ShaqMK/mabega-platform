# Two roles: one that loads, one that only reads the finished tables.
variable "env" { type = string }
variable "landing" { type = string }
variable "warehouse" { type = string }
variable "boundary" {
  type        = string
  default     = null
  description = "The most these roles may ever do (Episode 6). Set by CI"
}
data "aws_caller_identity" "me" {}
locals {
  words = { LANDING = var.landing, WAREHOUSE = var.warehouse, ACCOUNT = data.aws_caller_identity.me.account_id, ENV = var.env }
}
resource "aws_iam_role" "this" {
  for_each = toset(["loader", "analyst"])
  name     = "mabega-${var.env}-${each.key}"

  permissions_boundary = var.boundary
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.me.account_id}:root" } }]
  })
}
resource "aws_iam_role_policy" "this" {
  for_each = aws_iam_role.this
  name     = each.key
  role     = each.value.id
  policy   = templatefile("${path.module}/${each.key}.json.tftpl", local.words)
}
