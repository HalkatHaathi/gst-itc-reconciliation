# Traffic only moves one way: internet -> load balancer -> frontend -> backend -> database and search.
resource "aws_security_group" "tier" {
  for_each = toset(["alb", "frontend", "backend", "database", "qdrant"])
  name     = "${local.name}-${each.key}"
  vpc_id   = aws_vpc.main.id
}

locals {
  links = {
    frontend = { from = "alb", to = "frontend", port = 3000 }
    backend  = { from = "frontend", to = "backend", port = 8000 }
    database = { from = "backend", to = "database", port = 5432 }
    qdrant   = { from = "backend", to = "qdrant", port = 6333 }
  }
}

resource "aws_vpc_security_group_ingress_rule" "link" {
  for_each                     = local.links
  security_group_id            = aws_security_group.tier[each.value.to].id
  referenced_security_group_id = aws_security_group.tier[each.value.from].id
  ip_protocol                  = "tcp"
  from_port                    = each.value.port
  to_port                      = each.value.port
}

resource "aws_vpc_security_group_ingress_rule" "web" {
  for_each          = toset(["80", "443"])
  security_group_id = aws_security_group.tier["alb"].id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = tonumber(each.key)
  to_port           = tonumber(each.key)
}

resource "aws_vpc_security_group_egress_rule" "out" {
  for_each          = toset(["alb", "frontend", "backend", "qdrant"])
  security_group_id = aws_security_group.tier[each.key].id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}
