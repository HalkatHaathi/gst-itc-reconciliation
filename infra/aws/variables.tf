variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "image_tag" {
  description = "Image tag to run: the commit SHA pushed by the deploy workflow"
  type        = string
}

variable "domain_name" {
  description = "Public host name of the app, for example app.example.com"
  type        = string
}

variable "certificate_arn" {
  description = "ACM certificate for domain_name, in the same region"
  type        = string
}

variable "route53_zone_id" {
  description = "Hosted zone for domain_name. Empty if DNS is managed elsewhere."
  type        = string
  default     = ""
}

variable "alarm_email" {
  type    = string
  default = ""
}

variable "app_ai_secret_arn" {
  description = "Secrets Manager secret holding the shared AI key, created by hand so the key never enters Terraform. Empty runs without AI."
  type        = string
  default     = ""
}

variable "app_ai_model" {
  type    = string
  default = ""
}

variable "frontend_tasks" {
  type    = object({ min = number, max = number })
  default = { min = 2, max = 6 }
}

# Each backend copy can open about 40 database connections and there is no pool: raise db_instance_class with max.
variable "backend_tasks" {
  type    = object({ min = number, max = number })
  default = { min = 2, max = 4 }
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.small"
}

variable "db_multi_az" {
  type    = bool
  default = true
}

variable "nat_per_az" {
  description = "One NAT gateway per zone survives a zone failure and costs twice as much"
  type        = bool
  default     = false
}
