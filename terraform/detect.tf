data "archive_file" "evaluator" {
  type        = "zip"
  source_dir  = "${path.module}/../lambda/session_evaluator"
  output_path = "${path.module}/.build/session_evaluator.zip"
  excludes    = ["__pycache__", "*.pyc"]
}

resource "aws_sns_topic" "alerts" {
  name = "jit-security-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "lambda_perms" {
  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
  }

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.evaluator.arn}:*"]
  }
}

resource "aws_iam_role" "evaluator" {
  name               = "jit-session-evaluator"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy" "evaluator" {
  name   = "evaluator"
  role   = aws_iam_role.evaluator.id
  policy = data.aws_iam_policy_document.lambda_perms.json
}

resource "aws_cloudwatch_log_group" "evaluator" {
  name              = "/aws/lambda/jit-session-evaluator"
  retention_in_days = 90
}

resource "aws_lambda_function" "evaluator" {
  function_name    = "jit-session-evaluator"
  role             = aws_iam_role.evaluator.arn
  runtime          = "python3.12"
  handler          = "handler.lambda_handler"
  filename         = data.archive_file.evaluator.output_path
  source_code_hash = data.archive_file.evaluator.output_base64sha256
  timeout          = 10
  memory_size      = 128

  environment {
    variables = {
      ALERT_TOPIC_ARN = aws_sns_topic.alerts.arn
      TICKET_REGEX    = var.ticket_regex
      BUSINESS_TZ     = var.business_tz
      BUSINESS_START  = tostring(var.business_start_hour)
      BUSINESS_END    = tostring(var.business_end_hour)
      WATCHED_ROLE    = aws_iam_role.elevated.arn
    }
  }

  depends_on = [aws_cloudwatch_log_group.evaluator]
}

# ---------------------------------------------------------------- rules
resource "aws_cloudwatch_event_rule" "assume" {
  name        = "jit-assume-elevated"
  description = "AssumeRole calls against the elevated role"

  event_pattern = jsonencode({
    source        = ["aws.sts"]
    "detail-type" = ["AWS API Call via CloudTrail"]
    detail = {
      eventName         = ["AssumeRole"]
      requestParameters = { roleArn = [aws_iam_role.elevated.arn] }
    }
  })
}

resource "aws_cloudwatch_event_rule" "activity" {
  name        = "jit-elevated-activity"
  description = "API calls made by sessions of the elevated role"

  event_pattern = jsonencode({
    "detail-type" = ["AWS API Call via CloudTrail"]
    detail = {
      userIdentity = {
        type = ["AssumedRole"]
        sessionContext = {
          sessionIssuer = { arn = [aws_iam_role.elevated.arn] }
        }
      }
    }
  })
}

resource "aws_cloudwatch_event_target" "assume" {
  rule = aws_cloudwatch_event_rule.assume.name
  arn  = aws_lambda_function.evaluator.arn
}

resource "aws_cloudwatch_event_target" "activity" {
  rule = aws_cloudwatch_event_rule.activity.name
  arn  = aws_lambda_function.evaluator.arn
}

resource "aws_lambda_permission" "assume" {
  statement_id  = "AllowAssumeRule"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.evaluator.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.assume.arn
}

resource "aws_lambda_permission" "activity" {
  statement_id  = "AllowActivityRule"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.evaluator.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.activity.arn
}
