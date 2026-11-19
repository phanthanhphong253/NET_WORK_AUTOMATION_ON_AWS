output "lambda_function_arn" {
  description = "ARN of the AIOps Engine Lambda function"
  value       = aws_lambda_function.aiops_engine.arn
}

output "lambda_function_name" {
  description = "Name of the AIOps Engine Lambda function"
  value       = aws_lambda_function.aiops_engine.function_name
}

output "eventbridge_rule_arn" {
  description = "ARN of the EventBridge scheduled rule"
  value       = aws_cloudwatch_event_rule.aiops_schedule.arn
}

output "lambda_iam_role_arn" {
  description = "ARN of the IAM role used by the Lambda function"
  value       = aws_iam_role.lambda_role.arn
}
