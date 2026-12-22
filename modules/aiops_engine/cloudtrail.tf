# ============================================================
# CLOUDTRAIL TRAIL (TÙY CHỌN)
# Luật EventBridge realtime chỉ nhận được sự kiện "AWS API Call via CloudTrail"
# khi tài khoản có ít nhất một trail đang ghi log.
# Chỉ bật enable_cloudtrail khi tài khoản CHƯA có trail nào, để tránh tạo trùng.
# ============================================================

locals {
  create_trail      = var.enable_cloudtrail && var.enable_realtime_trigger
  trail_name        = "aiops-engine-trail-${lower(var.environment)}"
  trail_bucket_name = "aiops-cloudtrail-${lower(var.environment)}-${data.aws_caller_identity.current.account_id}"
  trail_arn         = "arn:aws:cloudtrail:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:trail/${local.trail_name}"
}

resource "aws_s3_bucket" "trail_logs" {
  count         = local.create_trail ? 1 : 0
  bucket        = local.trail_bucket_name
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "trail_logs" {
  count  = local.create_trail ? 1 : 0
  bucket = aws_s3_bucket.trail_logs[0].id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "trail_logs" {
  count  = local.create_trail ? 1 : 0
  bucket = aws_s3_bucket.trail_logs[0].id

  rule {
    id     = "expire-trail-logs"
    status = "Enabled"

    filter {}

    expiration {
      days = var.log_retention_days
    }
  }
}

resource "aws_s3_bucket_policy" "trail_logs" {
  count  = local.create_trail ? 1 : 0
  bucket = aws_s3_bucket.trail_logs[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AWSCloudTrailAclCheck"
        Effect    = "Allow"
        Principal = { Service = "cloudtrail.amazonaws.com" }
        Action    = "s3:GetBucketAcl"
        Resource  = "arn:aws:s3:::${local.trail_bucket_name}"
        Condition = {
          StringEquals = { "aws:SourceArn" = local.trail_arn }
        }
      },
      {
        Sid       = "AWSCloudTrailWrite"
        Effect    = "Allow"
        Principal = { Service = "cloudtrail.amazonaws.com" }
        Action    = "s3:PutObject"
        Resource  = "arn:aws:s3:::${local.trail_bucket_name}/AWSLogs/${data.aws_caller_identity.current.account_id}/*"
        Condition = {
          StringEquals = {
            "aws:SourceArn" = local.trail_arn
            "s3:x-amz-acl"  = "bucket-owner-full-control"
          }
        }
      }
    ]
  })

  depends_on = [aws_s3_bucket_public_access_block.trail_logs]
}

resource "aws_cloudtrail" "aiops" {
  count                         = local.create_trail ? 1 : 0
  name                          = local.trail_name
  s3_bucket_name                = aws_s3_bucket.trail_logs[0].id
  include_global_service_events = false
  is_multi_region_trail         = false
  enable_log_file_validation    = true

  depends_on = [aws_s3_bucket_policy.trail_logs]
}
