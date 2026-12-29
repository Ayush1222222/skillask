---
id: terraform-review
name: Terraform Review
description: Review and write Terraform for security, least privilege, state safety and destructive changes. Use for infrastructure-as-code changes, plan output and module design.
kind: skill
triggers_positive:
  - review this terraform plan before apply
  - write a module for our storage bucket
  - why does terraform want to replace the database
  - tighten the IAM policy in our infrastructure code
  - set up remote state with locking
  - import existing cloud resources into terraform
  - check the security group rules
triggers_negative:
  - Do NOT route here if the task is application server code (that is API hardening).
  - Do NOT route here if the work is a container image (that is Dockerfile hardening).
  - Do NOT route here if the change is a database schema migration (that is migration safety).
file_signals: ["*.tf", "*.tfvars", ".terraform.lock.hcl"]
verification_rules:
  - id: open-admin-port
    type: regex
    pattern: |-
      from_port\s*=\s*(?:22|3389|5432|3306)\b[^{}]{0,300}cidr_blocks\s*=\s*\[[^\]]{0,100}"0\.0\.0\.0/0"
    files: ["*.tf"]
    message: Admin or database port open to the internet. Restrict the source range.
    severity: error
    bad_example: 'from_port = 22  to_port = 22  cidr_blocks = ["0.0.0.0/0"]'
    good_example: 'from_port = 443  to_port = 443  cidr_blocks = ["0.0.0.0/0"]'
  - id: hardcoded-credential
    type: regex
    flags: m
    pattern: |-
      ^[ \t]*(?:password|secret_key|access_key|client_secret|token)\s*=\s*"(?!\$\{)[^"\n]{6,}"
    files: ["*.tf", "*.tfvars"]
    message: Credential in code. Use a secret manager or a sensitive variable supplied at run time.
    severity: error
    bad_example: '  password = "hunter2hunter2"'
    good_example: '  password = var.db_password'
  - id: wildcard-iam
    type: regex
    pattern: |-
      (?:actions|"?Action"?)\s*[=:]\s*\[?\s*"\*"
    files: ["*.tf"]
    message: Wildcard IAM action. List the actions the workload calls.
    severity: error
    bad_example: 'actions = ["*"]'
    good_example: 'actions = ["s3:GetObject"]'
  - id: public-acl
    type: regex
    pattern: |-
      \bacl\s*=\s*"public-read(?:-write)?"
    files: ["*.tf"]
    message: Public bucket ACL. Keep private and serve through a CDN if it must be public.
    severity: warning
    bad_example: 'acl = "public-read"'
    good_example: 'acl = "private"'
---
# Terraform Review

The plan is the truth. Review what will change in the real account, not only the diff of the files.

## Read the plan
Count creates, updates, replacements and destroys. For each replacement find the attribute that forces it and decide whether data is lost. Stateful resources (databases, volumes, buckets, keys) get `prevent_destroy` and deletion protection. Renames use `moved` blocks so nothing is recreated.

## Security
- Grant specific actions on specific resources; avoid wildcard principals.
- No public ingress except the intended front door.
- Encrypt storage and transit, block public bucket access, enable access logging.
- State contains secrets: keep it in an encrypted, access-controlled remote backend with locking, never in version control.

## Structure
Pin provider and module versions and commit the lock file. Use `for_each` with stable keys rather than `count`, so removing one item does not shift the rest. Modules take few variables with types, descriptions and validation. Separate state per environment to limit blast radius.

## Verify
Run format, validate and plan. Never run apply or destroy without the user's explicit go-ahead. Report every destroy and replacement by address, the cost direction, and any drift the plan revealed.

## Common traps
- A provider upgrade producing unexplained changes.
- `ignore_changes` hiding real drift.
- Secrets exposed through outputs that are not marked sensitive.
- Applying with a stale plan file after the account changed.
