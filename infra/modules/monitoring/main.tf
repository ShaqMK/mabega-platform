# A budget that sends an email before the money is gone.
variable "env" { type = string }
variable "email" { type = string }
resource "aws_budgets_budget" "this" {
  name         = "mabega-${var.env}"
  budget_type  = "COST"
  limit_amount = "5"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.email]
  }
}
