# Plans the whole stack against a fake AWS: no account, no credentials, nothing created.
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["ap-south-1a", "ap-south-1b"] }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}
mock_provider "random" {}

variables {
  image_tag       = "test"
  domain_name     = "app.example.com"
  certificate_arn = "arn:aws:acm:ap-south-1:111111111111:certificate/test"
}

run "defaults_plan" {
  command = plan
}

run "optional_parts_plan" {
  command = plan
  variables {
    route53_zone_id   = "Z000TEST"
    alarm_email       = "ops@example.com"
    app_ai_secret_arn = "arn:aws:secretsmanager:ap-south-1:111111111111:secret:ai-test"
    app_ai_model      = "test-model"
    nat_per_az        = true
  }
}
