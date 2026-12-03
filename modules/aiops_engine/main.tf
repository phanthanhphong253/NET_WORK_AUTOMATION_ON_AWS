terraform {
  required_version = ">= 1.17.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = ">= 2.4"
    }
  }
}

data "archive_file" "lambda_zip" {
  type        = "zip"
  source_dir  = "${path.module}/../../src/lambda_aiops"
  output_path = "${path.module}/lambda_aiops_payload.zip"
  excludes    = ["__pycache__", "*.pyc"]
}

resource "aws_iam_role" "lambda_role" {
  name = "aiops-engine-role-${lower(var.environment)}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })
}

resource "aws_iam_policy" "lambda_policy" {
  name        = "aiops-engine-policy-${lower(var.environment)}"
  description = "Least-privilege policy for AIOps Engine Lambda execution"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "EC2ReadAccess"
        Effect = "Allow"
        Action = [
          "ec2:DescribeSecurityGroups",
          "ec2:DescribeRouteTables",
          "ec2:DescribeVpcs",
          "ec2:DescribeSubnets"
        ]
        Resource = "*"
      },
      {
        Sid    = "SSMParameterAccess"
        Effect = "Allow"
        Action = [
          "ssm:GetParameter",
          "ssm:GetParameters"
        ]
        Resource = "arn:aws:ssm:*:*:parameter/aiops/*"
      },
      {
        Sid    = "CloudWatchLogging"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:log-group:/aws/lambda/*"
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_policy_attach" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = aws_iam_policy.lambda_policy.arn
}

resource "aws_cloudwatch_log_group" "lambda_logs" {
  name              = "/aws/lambda/aiops-engine-${lower(var.environment)}"
  retention_in_days = var.log_retention_days
}

resource "aws_lambda_function" "aiops_engine" {
  function_name    = "aiops-engine-${lower(var.environment)}"
  role             = aws_iam_role.lambda_role.arn
  handler          = "lambda_function.lambda_handler"
  runtime          = "python3.11"
  filename         = data.archive_file.lambda_zip.output_path
  source_code_hash = data.archive_file.lambda_zip.output_base64sha256
  timeout          = var.lambda_timeout
  memory_size      = var.lambda_memory_size

  environment {
    variables = {
      VPC_ID               = var.vpc_id
      ENVIRONMENT          = var.environment
      LOG_LEVEL            = "INFO"
      GITHUB_REPO          = var.github_repo
      GITHUB_BASE_BRANCH   = var.github_base_branch
      GEMINI_MODEL         = var.gemini_model
      TARGET_SECURITY_FILE = var.target_security_file
      AUTO_REMEDIATE       = tostring(var.auto_remediate)
    }
  }

  depends_on = [
    aws_iam_role_policy_attachment.lambda_policy_attach,
    aws_cloudwatch_log_group.lambda_logs
  ]
}

resource "aws_cloudwatch_event_rule" "aiops_schedule" {
  name                = "aiops-engine-scheduled-scan-${lower(var.environment)}"
  description         = "Trigger AIOps Lambda to scan for CIS compliance violations"
  schedule_expression = var.schedule_expression
}

resource "aws_cloudwatch_event_target" "aiops_target" {
  rule      = aws_cloudwatch_event_rule.aiops_schedule.name
  target_id = "aiops-lambda-target"
  arn       = aws_lambda_function.aiops_engine.arn
}

resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.aiops_engine.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.aiops_schedule.arn
}
