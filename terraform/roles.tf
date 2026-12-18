data "aws_caller_identity" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  # Same pattern as var.ticket_regex but in IAM StringLike syntax (no regex support in IAM).
  ticket_like = "*-*"
}

# ------------------------------------------------------------- elevated role
data "aws_iam_policy_document" "elevated_trust" {
  statement {
    sid     = "AssumeOnlyWithMfaAndTicket"
    actions = ["sts:AssumeRole", "sts:SetSourceIdentity"]

    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${local.account_id}:root"]
    }

    condition {
      test     = "Bool"
      variable = "aws:MultiFactorAuthPresent"
      values   = ["true"]
    }

    condition {
      test     = "StringLike"
      variable = "sts:SourceIdentity"
      values   = [local.ticket_like]
    }

    # Only members of the jit-eligible group can pass the identity-side check below; this
    # additionally refuses any principal that is itself an assumed-role session.
    condition {
      test     = "StringLike"
      variable = "aws:PrincipalArn"
      values   = ["arn:aws:iam::${local.account_id}:user/*"]
    }
  }
}

resource "aws_iam_role" "elevated" {
  name                 = "jit-elevated-admin"
  description          = "Time-boxed administrator. Assume with MFA + SourceIdentity=<ticket>."
  assume_role_policy   = data.aws_iam_policy_document.elevated_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "elevated_admin" {
  role       = aws_iam_role.elevated.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

# ------------------------------------------------------------- eligibility
resource "aws_iam_group" "eligible" {
  name = "jit-eligible"
}

resource "aws_iam_group_policy_attachment" "eligible_readonly" {
  group      = aws_iam_group.eligible.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "request_elevation" {
  statement {
    sid       = "RequestElevationWithMfa"
    actions   = ["sts:AssumeRole", "sts:SetSourceIdentity"]
    resources = [aws_iam_role.elevated.arn]

    condition {
      test     = "Bool"
      variable = "aws:MultiFactorAuthPresent"
      values   = ["true"]
    }
  }
}

resource "aws_iam_group_policy" "request_elevation" {
  name   = "request-elevation"
  group  = aws_iam_group.eligible.name
  policy = data.aws_iam_policy_document.request_elevation.json
}
