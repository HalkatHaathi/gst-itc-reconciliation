resource "random_password" "db" {
  length  = 32
  special = false
}

resource "random_password" "app_secret" {
  length  = 64
  special = false
}

resource "random_password" "qdrant" {
  length  = 48
  special = false
}

resource "aws_db_subnet_group" "main" {
  name       = local.name
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_db_instance" "main" {
  identifier                   = local.name
  engine                       = "postgres"
  engine_version               = "16"
  instance_class               = var.db_instance_class
  allocated_storage            = 20
  max_allocated_storage        = 100
  storage_type                 = "gp3"
  storage_encrypted            = true
  db_name                      = "gst"
  username                     = "gst"
  password                     = random_password.db.result
  multi_az                     = var.db_multi_az
  db_subnet_group_name         = aws_db_subnet_group.main.name
  vpc_security_group_ids       = [aws_security_group.tier["database"].id]
  publicly_accessible          = false
  backup_retention_period      = 14
  copy_tags_to_snapshot        = true
  deletion_protection          = true
  skip_final_snapshot          = false
  final_snapshot_identifier    = "${local.name}-final"
  auto_minor_version_upgrade   = true
  performance_insights_enabled = false
}

locals {
  secrets = {
    SECRET_KEY     = random_password.app_secret.result
    DATABASE_URL   = "postgresql://gst:${random_password.db.result}@${aws_db_instance.main.address}:5432/gst?sslmode=require"
    QDRANT_API_KEY = random_password.qdrant.result
  }
}

resource "aws_secretsmanager_secret" "app" {
  for_each = toset(["SECRET_KEY", "DATABASE_URL", "QDRANT_API_KEY"])
  name     = "${local.name}/${each.key}"
}

resource "aws_secretsmanager_secret_version" "app" {
  for_each      = aws_secretsmanager_secret.app
  secret_id     = each.value.id
  secret_string = local.secrets[each.key]
}
