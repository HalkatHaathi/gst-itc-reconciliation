# CI/CD and AWS

Nothing here has been applied to AWS. `terraform validate` passes; a first `apply` on a real account will be the first real test.

## Pipeline

| When | What runs | File |
|---|---|---|
| Every pull request | backend tests on real Postgres and Qdrant, frontend build, end-to-end smoke test, dependency audit, Terraform and workflow checks | `.github/workflows/ci.yml` |
| Merge to `main` | build images, push to ECR, `terraform apply`, check the site. Skipped until `AWS_ROLE_ARN` is set | `.github/workflows/deploy.yml` |

Merging needs a pull request and a green `ci-ok`, the one job that depends on all the others.

## Turn on merge protection (once, after the first push)

```bash
gh api -X POST "repos/{owner}/{repo}/rulesets" --input .github/rulesets/main.json
```

Private repositories need a paid GitHub plan for rulesets. The ruleset asks for no approvals, because one person cannot approve their own pull request: raise `required_approving_review_count` when a second person joins.

## What Terraform builds

    internet -> WAF -> load balancer (HTTPS) -> frontend (Fargate, 2-6) -> backend (Fargate, 2-4) -> RDS Postgres (Multi-AZ)
                                                                                                 \-> Qdrant (EC2 + EBS)

Also: VPC over two zones, NAT, Secrets Manager, ECR, CloudWatch logs and alarms, SNS email, CPU autoscaling, automatic rollback of a failed release. The backend is not reachable from the internet.

This costs money every month from the moment it is applied (NAT gateway, load balancer, Multi-AZ database, at least four Fargate tasks, one EC2 server, WAF). Price it in the AWS calculator first. To make it cheaper: `db_multi_az = false` and lower task minimums.

## First deployment

1. Request an ACM certificate for your domain in the deploy region.
2. With admin credentials on your machine:

```bash
terraform -chdir=infra/bootstrap init
```

```bash
terraform -chdir=infra/bootstrap apply -var github_repository=OWNER/NAME
```

Keep `infra/bootstrap/terraform.tfstate` safe; it is not committed.

3. In GitHub, create an environment named `production`, add yourself as a required reviewer and limit it to `main`.
4. Add repository variables (Settings, Secrets and variables, Actions, Variables):

| Variable | Value |
|---|---|
| `AWS_ROLE_ARN`, `TF_STATE_BUCKET` | printed by bootstrap |
| `AWS_REGION` | for example `ap-south-1` |
| `DOMAIN_NAME`, `CERTIFICATE_ARN` | from step 1 |
| `ROUTE53_ZONE_ID` | optional; without it, point DNS at `load_balancer_dns_name` yourself |
| `ALARM_EMAIL` | optional; confirm the email AWS sends |
| `APP_AI_SECRET_ARN`, `APP_AI_MODEL` | optional; create the secret by hand in Secrets Manager |

5. Run the `deploy` workflow.

## Operating

- Roll back: run `deploy` with `image_tag` set to an earlier commit SHA. The database schema only ever adds, so older code still runs.
- Add a staff account: `aws ecs execute-command --cluster gst-itc --task TASK_ID --container backend --interactive --command "python -m app.admin 'Company' you@example.com approver"`
- Database backups are automatic (14 days). Restore creates a new instance from a snapshot or a point in time.

## Limits to know before scaling further

- No database connection pool. Past four backend copies, add RDS Proxy or a pool.
- Qdrant is one server. If it is lost, rebuild the index with `POST /api/law/reindex`.
- One AWS environment (production). A staging copy needs its own state key and resource names.
- The deploy role has admin rights on the account. Use a dedicated AWS account.
- A release briefly runs old and new copies side by side, so schema changes must stay additive.

## Testing without AWS

`terraform -chdir=infra/aws init -backend=false && terraform -chdir=infra/aws test` plans the whole stack against a fake AWS: no account, no cost. CI runs it. It catches wrong references and bad values, not IAM permissions, quotas or whether the services start.
