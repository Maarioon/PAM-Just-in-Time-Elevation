output "elevated_role_arn" {
  value = aws_iam_role.elevated.arn
}

output "alert_topic_arn" {
  value = aws_sns_topic.alerts.arn
}

output "eligible_group" {
  value = aws_iam_group.eligible.name
}
