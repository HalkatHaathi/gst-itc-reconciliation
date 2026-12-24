data "aws_ecr_repository" "app" {
  for_each = toset(["backend", "frontend"])
  name     = "${local.name}-${each.key}"
}

resource "aws_service_discovery_http_namespace" "main" {
  name = local.name
}

resource "aws_ecs_cluster" "main" {
  name = local.name
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_cloudwatch_log_group" "app" {
  for_each          = toset(["backend", "frontend"])
  name              = "/ecs/${local.name}/${each.key}"
  retention_in_days = 30
}

data "aws_iam_policy_document" "tasks_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "execution" {
  name               = "${local.name}-execution"
  assume_role_policy = data.aws_iam_policy_document.tasks_trust.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execution_secrets" {
  name = "read-app-secrets"
  role = aws_iam_role.execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = concat([for s in aws_secretsmanager_secret.app : s.arn], compact([var.app_ai_secret_arn]))
    }]
  })
}

# What the running app may do in AWS: only accept `aws ecs execute-command`, used to add staff accounts.
resource "aws_iam_role" "task" {
  name               = "${local.name}-task"
  assume_role_policy = data.aws_iam_policy_document.tasks_trust.json
}

resource "aws_iam_role_policy" "task_exec" {
  name = "ecs-exec"
  role = aws_iam_role.task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ssmmessages:CreateControlChannel", "ssmmessages:CreateDataChannel", "ssmmessages:OpenControlChannel", "ssmmessages:OpenDataChannel"]
      Resource = "*"
    }]
  })
}

locals {
  services = {
    backend = {
      port   = 8000
      cpu    = 512
      memory = 2048
      tasks  = var.backend_tasks
      health = "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:8000/health')\""
      env = {
        QDRANT_URL   = "http://${aws_instance.qdrant.private_ip}:6333"
        APP_AI_MODEL = var.app_ai_model
      }
      secrets = merge(
        { for k, s in aws_secretsmanager_secret.app : k => s.arn },
        var.app_ai_secret_arn == "" ? {} : { APP_AI_KEY = var.app_ai_secret_arn },
      )
    }
    frontend = {
      port   = 3000
      cpu    = 256
      memory = 512
      tasks  = var.frontend_tasks
      health = "wget -qO /dev/null http://127.0.0.1:3000/login"
      env = {
        BACKEND_URL   = "http://backend:8000"
        COOKIE_SECURE = "1"
        HOSTNAME      = "0.0.0.0"
      }
      secrets = {}
    }
  }
}

resource "aws_ecs_task_definition" "app" {
  for_each                 = local.services
  family                   = "${local.name}-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = each.value.cpu
  memory                   = each.value.memory
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn

  container_definitions = jsonencode([{
    name         = each.key
    image        = "${data.aws_ecr_repository.app[each.key].repository_url}:${var.image_tag}"
    essential    = true
    portMappings = [{ name = "http", containerPort = each.value.port }]
    environment  = [for k, v in each.value.env : { name = k, value = v }]
    secrets      = [for k, v in each.value.secrets : { name = k, valueFrom = v }]
    healthCheck  = { command = ["CMD-SHELL", each.value.health], interval = 30, retries = 3, startPeriod = 120 }
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app[each.key].name
        awslogs-region        = var.region
        awslogs-stream-prefix = each.key
      }
    }
  }])
}

# Two resources, not for_each: the frontend must start after the backend is registered, or it cannot find it.
resource "aws_ecs_service" "backend" {
  name                   = "backend"
  cluster                = aws_ecs_cluster.main.id
  task_definition        = aws_ecs_task_definition.app["backend"].arn
  desired_count          = var.backend_tasks.min
  launch_type            = "FARGATE"
  enable_execute_command = true
  wait_for_steady_state  = true

  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.tier["backend"].id]
  }

  service_connect_configuration {
    enabled   = true
    namespace = aws_service_discovery_http_namespace.main.arn
    service {
      port_name = "http"
      client_alias {
        port     = 8000
        dns_name = "backend"
      }
    }
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  lifecycle {
    ignore_changes = [desired_count] # autoscaling owns it
  }

  depends_on = [aws_db_instance.main, aws_volume_attachment.qdrant, aws_secretsmanager_secret_version.app, aws_iam_role_policy.execution_secrets]
}

resource "aws_ecs_service" "frontend" {
  name                  = "frontend"
  cluster               = aws_ecs_cluster.main.id
  task_definition       = aws_ecs_task_definition.app["frontend"].arn
  desired_count         = var.frontend_tasks.min
  launch_type           = "FARGATE"
  wait_for_steady_state = true

  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.tier["frontend"].id]
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.frontend.arn
    container_name   = "frontend"
    container_port   = 3000
  }

  service_connect_configuration {
    enabled   = true
    namespace = aws_service_discovery_http_namespace.main.arn
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  lifecycle {
    ignore_changes = [desired_count]
  }

  depends_on = [aws_ecs_service.backend, aws_lb_listener.https]
}

resource "aws_appautoscaling_target" "app" {
  for_each           = local.services
  service_namespace  = "ecs"
  scalable_dimension = "ecs:service:DesiredCount"
  resource_id        = "service/${aws_ecs_cluster.main.name}/${each.key}"
  min_capacity       = each.value.tasks.min
  max_capacity       = each.value.tasks.max
  depends_on         = [aws_ecs_service.backend, aws_ecs_service.frontend]
}

resource "aws_appautoscaling_policy" "cpu" {
  for_each           = aws_appautoscaling_target.app
  name               = "${local.name}-${each.key}-cpu"
  service_namespace  = each.value.service_namespace
  scalable_dimension = each.value.scalable_dimension
  resource_id        = each.value.resource_id
  policy_type        = "TargetTrackingScaling"

  target_tracking_scaling_policy_configuration {
    target_value       = 60
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
  }
}
