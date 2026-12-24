output "url" {
  value = "https://${var.domain_name}"
}

output "load_balancer_dns_name" {
  description = "Point domain_name here if DNS is not in Route 53"
  value       = aws_lb.main.dns_name
}

output "cluster" {
  value = aws_ecs_cluster.main.name
}
