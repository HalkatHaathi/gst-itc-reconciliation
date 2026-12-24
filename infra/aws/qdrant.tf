# One server with its own disk. Qdrant needs block storage, so it cannot run on Fargate with a shared file system.
# shortcut: a single node; the index is rebuilt from Postgres if lost. Move to a Qdrant cluster when search load or uptime needs it.
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}

data "aws_iam_policy_document" "ec2_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "qdrant" {
  name               = "${local.name}-qdrant"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

resource "aws_iam_role_policy_attachment" "qdrant_ssm" {
  role       = aws_iam_role.qdrant.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "qdrant_key" {
  name = "read-api-key"
  role = aws_iam_role.qdrant.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = aws_secretsmanager_secret.app["QDRANT_API_KEY"].arn }]
  })
}

resource "aws_iam_instance_profile" "qdrant" {
  name = "${local.name}-qdrant"
  role = aws_iam_role.qdrant.name
}

resource "aws_instance" "qdrant" {
  ami                    = data.aws_ssm_parameter.al2023.value
  instance_type          = "t4g.small"
  subnet_id              = aws_subnet.private[0].id
  vpc_security_group_ids = [aws_security_group.tier["qdrant"].id]
  iam_instance_profile   = aws_iam_instance_profile.qdrant.name
  user_data = templatefile("${path.module}/qdrant-init.sh", {
    region    = var.region
    secret_id = aws_secretsmanager_secret.app["QDRANT_API_KEY"].arn
  })
  user_data_replace_on_change = true

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    encrypted = true
  }

  tags = { Name = "${local.name}-qdrant" }

  lifecycle {
    ignore_changes = [ami]
  }

  depends_on = [aws_route_table_association.private, aws_secretsmanager_secret_version.app]
}

resource "aws_ebs_volume" "qdrant" {
  availability_zone = local.azs[0]
  size              = 20
  type              = "gp3"
  encrypted         = true
  tags              = { Name = "${local.name}-qdrant-data" }
}

resource "aws_volume_attachment" "qdrant" {
  device_name                    = "/dev/sdf"
  volume_id                      = aws_ebs_volume.qdrant.id
  instance_id                    = aws_instance.qdrant.id
  stop_instance_before_detaching = true
}
