# How GitHub gets into AWS without a stored key. Runs once, from a person's computer, after the bootstrap.
terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "6.75.0" }
  }
  backend "s3" {
    key          = "shared/github.tfstate"
    region       = "eu-north-1"
    use_lockfile = true
    encrypt      = true
  }
}
variable "suffix" { type = string }
variable "repo" {
  type        = string
  description = "What GitHub calls this repo in its tokens: repo:OWNER@OWNER_ID/REPO@REPO_ID"
}
variable "rehearsal" {
  type        = bool
  default     = false
  description = "true: your own account may use the roles, to test them before GitHub does"
}
variable "extra" {
  type        = map(list(string))
  default     = {}
  description = "Only for the rehearsal: actions that turned out to be missing"
}
provider "aws" {
  region = "eu-north-1"
  default_tags { tags = { project = "mabega", env = "shared" } }
}
data "aws_caller_identity" "me" {}

resource "aws_iam_openid_connect_provider" "github" {
  count          = var.rehearsal ? 0 : 1
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

locals {
  account = data.aws_caller_identity.me.account_id
  host    = "token.actions.githubusercontent.com"

  # Who may use each role. A job on a pull request can only plan.
  who = {
    plan        = ["${var.repo}:pull_request", "${var.repo}:ref:refs/heads/main"]
    deploy-dev  = ["${var.repo}:ref:refs/heads/main"]
    deploy-prod = ["${var.repo}:environment:production"]
    load-dev    = ["${var.repo}:ref:refs/heads/main"]
    load-prod   = ["${var.repo}:environment:production"]
  }
  envs = { plan = ["dev", "prod"], deploy-dev = ["dev"], deploy-prod = ["prod"] }
}

resource "aws_iam_role" "ci" {
  for_each             = local.who
  name                 = "mabega-ci-${each.key}"
  max_session_duration = 3600
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [var.rehearsal ? {
      Effect    = "Allow", Action = "sts:AssumeRole"
      Principal = { AWS = "arn:aws:iam::${local.account}:root" }
      Condition = {}
      } : {
      Effect    = "Allow", Action = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = "arn:aws:iam::${local.account}:oidc-provider/${local.host}" }
      Condition = { StringEquals = { "${local.host}:aud" = "sts.amazonaws.com", "${local.host}:sub" = each.value } }
    }]
  })
}

# Reading. No s3:GetObject on the data: a plan never needs to see a claim.
data "aws_iam_policy_document" "read" {
  for_each = local.envs
  statement {
    sid       = "ReadTheSettings"
    resources = flatten([for e in each.value : ["arn:aws:s3:::mabega-${e}-*-${var.suffix}"]])
    actions = [
      "s3:ListBucket", "s3:GetBucket*", "s3:ListTagsForResource", "s3:GetLifecycleConfiguration", "s3:GetEncryptionConfiguration",
      "s3:GetAccelerateConfiguration", "s3:GetReplicationConfiguration",
    ]
  }
  statement {
    sid       = "ReadTheTables"
    actions   = ["glue:GetDatabase", "glue:GetTable", "glue:GetTables", "glue:GetTags", "glue:GetPartitionIndexes"]
    resources = concat(["arn:aws:glue:eu-north-1:${local.account}:catalog"], flatten([for e in each.value : ["arn:aws:glue:eu-north-1:${local.account}:database/mabega_${e}", "arn:aws:glue:eu-north-1:${local.account}:table/mabega_${e}/*"]]))
  }
  statement {
    sid       = "ReadTheRest"
    actions   = ["athena:GetWorkGroup", "athena:ListTagsForResource", "iam:GetRole", "iam:GetRolePolicy", "iam:ListRolePolicies", "iam:ListAttachedRolePolicies", "budgets:ViewBudget", "budgets:ListTagsForResource"]
    resources = flatten([for e in each.value : ["arn:aws:athena:eu-north-1:${local.account}:workgroup/mabega-${e}", "arn:aws:iam::${local.account}:role/mabega-${e}-*", "arn:aws:budgets::${local.account}:budget/mabega-${e}"]])
  }
  statement {
    sid       = "ReadTheState"
    actions   = ["s3:GetObject"]
    resources = [for e in each.value : "arn:aws:s3:::mabega-state-${var.suffix}/${e}/*"]
  }
  statement {
    sid       = "ListTheState"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::mabega-state-${var.suffix}"] # names only. Without it, a first run can't tell "no state yet" from "not allowed"
  }
  dynamic "statement" {
    for_each = length(lookup(var.extra, each.key, [])) > 0 ? [1] : []
    content {
      sid       = "FoundInTheRehearsal"
      actions   = var.extra[each.key]
      resources = ["*"]
    }
  }
}

# Changing. Each deploy role can only touch its own environment, by name.
data "aws_iam_policy_document" "write" {
  for_each = { deploy-dev = "dev", deploy-prod = "prod" }
  statement {
    sid       = "Buckets"
    actions   = ["s3:CreateBucket", "s3:PutBucketVersioning", "s3:PutBucketPublicAccessBlock", "s3:PutLifecycleConfiguration", "s3:PutBucketTagging", "s3:TagResource", "s3:UntagResource"]
    resources = ["arn:aws:s3:::mabega-${each.value}-*-${var.suffix}"]
  }
  # Only dev's robot can delete a bucket or a file. Production's can't.
  dynamic "statement" {
    for_each = each.value == "dev" ? [1] : []
    content {
      sid       = "DevCanBeEmptied"
      actions   = ["s3:DeleteBucket", "s3:ListBucketVersions", "s3:DeleteObject", "s3:DeleteObjectVersion"]
      resources = ["arn:aws:s3:::mabega-dev-*-${var.suffix}", "arn:aws:s3:::mabega-dev-*-${var.suffix}/*"]
    }
  }
  statement {
    sid     = "Tables"
    actions = ["glue:CreateDatabase", "glue:UpdateDatabase", "glue:DeleteDatabase", "glue:CreateTable", "glue:UpdateTable", "glue:DeleteTable", "glue:TagResource", "glue:UntagResource"]
    resources = ["arn:aws:glue:eu-north-1:${local.account}:catalog", "arn:aws:glue:eu-north-1:${local.account}:database/mabega_${each.value}",
    "arn:aws:glue:eu-north-1:${local.account}:table/mabega_${each.value}/*", "arn:aws:glue:eu-north-1:${local.account}:userDefinedFunction/mabega_${each.value}/*"]
  }
  statement {
    sid       = "AthenaAndTheBudget"
    actions   = ["athena:CreateWorkGroup", "athena:UpdateWorkGroup", "athena:DeleteWorkGroup", "athena:TagResource", "athena:UntagResource", "budgets:ModifyBudget", "budgets:TagResource", "budgets:UntagResource"]
    resources = ["arn:aws:athena:eu-north-1:${local.account}:workgroup/mabega-${each.value}", "arn:aws:budgets::${local.account}:budget/mabega-${each.value}"]
  }
  # It may make roles, but only roles that stay inside the boundary below. Otherwise it could make itself a stronger one.
  statement {
    sid       = "RolesInsideTheBoundary"
    actions   = ["iam:CreateRole", "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:PutRolePermissionsBoundary"]
    resources = ["arn:aws:iam::${local.account}:role/mabega-${each.value}-*"]
    condition {
      test     = "StringEquals"
      variable = "iam:PermissionsBoundary"
      values   = [aws_iam_policy.boundary[each.value].arn]
    }
  }
  statement {
    sid       = "RolesTheRest"
    actions   = ["iam:DeleteRole", "iam:TagRole", "iam:UntagRole", "iam:UpdateAssumeRolePolicy", "iam:ListInstanceProfilesForRole"]
    resources = ["arn:aws:iam::${local.account}:role/mabega-${each.value}-*"]
  }
  statement {
    sid       = "WriteItsOwnState"
    actions   = ["s3:PutObject"]
    resources = ["arn:aws:s3:::mabega-state-${var.suffix}/${each.value}/*"]
  }
  statement {
    sid       = "GiveBackTheLock"
    actions   = ["s3:DeleteObject"]
    resources = ["arn:aws:s3:::mabega-state-${var.suffix}/${each.value}/*.tflock"]
  }
}

resource "aws_iam_role_policy" "read" {
  for_each = local.envs
  name     = "read"
  role     = aws_iam_role.ci[each.key].id
  policy   = data.aws_iam_policy_document.read[each.key].json
}
resource "aws_iam_role_policy" "write" {
  for_each = data.aws_iam_policy_document.write
  name     = "write"
  role     = aws_iam_role.ci[each.key].id
  policy   = each.value.json
}

# Loading (Episode 7). Reads the files as they arrived, writes the finished tables, and changes no settings.
data "aws_iam_policy_document" "load" {
  for_each = { load-dev = "dev", load-prod = "prod" }
  statement {
    sid       = "ReadWhatArrived"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation", "s3:GetObject"]
    resources = ["arn:aws:s3:::mabega-${each.value}-*-${var.suffix}", "arn:aws:s3:::mabega-${each.value}-*-${var.suffix}/*"]
  }
  statement {
    sid       = "WriteTheTables"
    actions   = ["s3:PutObject"]
    resources = ["arn:aws:s3:::mabega-${each.value}-warehouse-${var.suffix}/*"]
  }
  statement {
    sid     = "AskAthena"
    actions = ["athena:StartQueryExecution", "athena:GetQueryExecution", "athena:GetQueryResults", "glue:GetDatabase", "glue:GetTable", "glue:GetTables", "glue:GetPartitions"]
    resources = ["arn:aws:athena:eu-north-1:${local.account}:workgroup/mabega-${each.value}", "arn:aws:glue:eu-north-1:${local.account}:catalog",
    "arn:aws:glue:eu-north-1:${local.account}:database/mabega_${each.value}", "arn:aws:glue:eu-north-1:${local.account}:table/mabega_${each.value}/*"]
  }
}
resource "aws_iam_role_policy" "load" {
  for_each = data.aws_iam_policy_document.load
  name     = "load"
  role     = aws_iam_role.ci[each.key].id
  policy   = each.value.json
}

# The most that any role made by a deploy can ever do
resource "aws_iam_policy" "boundary" {
  for_each = toset(["dev", "prod"])
  name     = "mabega-${each.key}-boundary"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket", "s3:GetBucketLocation"], Resource = ["arn:aws:s3:::mabega-${each.key}-*-${var.suffix}", "arn:aws:s3:::mabega-${each.key}-*-${var.suffix}/*"] },
      { Effect = "Allow", Action = ["athena:StartQueryExecution", "athena:GetQueryExecution", "athena:GetQueryResults"], Resource = "arn:aws:athena:eu-north-1:${local.account}:workgroup/mabega-${each.key}" },
      { Effect = "Allow", Action = ["glue:GetDatabase", "glue:GetTable", "glue:GetTables", "glue:GetPartitions"], Resource = ["arn:aws:glue:eu-north-1:${local.account}:catalog", "arn:aws:glue:eu-north-1:${local.account}:database/mabega_${each.key}", "arn:aws:glue:eu-north-1:${local.account}:table/mabega_${each.key}/*"] },
    ]
  })
}
output "roles" { value = { for k, r in aws_iam_role.ci : k => r.arn } }
output "boundaries" { value = { for k, p in aws_iam_policy.boundary : k => p.arn } }
