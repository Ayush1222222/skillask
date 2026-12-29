---
id: dockerfile-hardening
name: Dockerfile Hardening
description: Write or review Dockerfiles and Compose setups for small, secure and cache-friendly images. Use when containerising an app or fixing image size, build time or runtime privilege problems.
kind: skill
triggers_positive:
  - containerize this service
  - write a Dockerfile for the app
  - our image is over a gigabyte, shrink it
  - make docker builds use the cache properly
  - stop the container from running as root
  - review our compose file for risky settings
  - add a healthcheck to the container
triggers_negative:
  - Do NOT route here if the task is a CI workflow that only happens to build images (that is GitHub Actions work).
  - Do NOT route here if the work is provisioning cloud infrastructure (that is Terraform review).
  - Do NOT route here if the request is a standalone shell script (that is Bash script safety).
file_signals: ["Dockerfile", "*.dockerfile", "docker-compose.yml", "compose.yaml", ".dockerignore"]
verification_rules:
  - id: latest-base-image
    type: regex
    flags: im
    pattern: |-
      ^FROM[ \t]+(?:--platform=\S+[ \t]+)?[\w./-]+:latest\b
    files: ["Dockerfile", "*.dockerfile", "Dockerfile.*"]
    message: latest changes under you. Pin a version tag, ideally with a digest.
    severity: error
    bad_example: 'FROM python:latest'
    good_example: 'FROM python:3.12-slim'
  - id: secret-in-env
    type: regex
    flags: m
    pattern: |-
      ^(?:ENV|ARG)[ \t]+\w{0,40}(?:PASSWORD|SECRET|SECRET_KEY|TOKEN|API_KEY)(?:=|[ \t]+)["']?(?![$/])[^\s"']{4,}
    files: ["Dockerfile", "*.dockerfile", "Dockerfile.*"]
    message: Secret baked into an image layer. Use build secrets or runtime environment.
    severity: error
    bad_example: 'ENV API_KEY=abc123secret'
    good_example: 'ENV TOKENIZERS_PARALLELISM=false'
  - id: runs-as-root
    type: regex_required
    flags: m
    pattern: |-
      ^USER[ \t]+(?!root\b|0\b)\S+
    files: ["Dockerfile"]
    message: No non-root USER. Create an unprivileged user and switch to it.
    severity: warning
    bad_example: 'FROM alpine:3.20'
    good_example: 'USER app'
  - id: add-remote-url
    type: regex
    flags: m
    pattern: |-
      ^ADD[ \t]+https?://
    files: ["Dockerfile", "*.dockerfile", "Dockerfile.*"]
    message: ADD from a URL skips verification. Fetch with a checksum check or use COPY.
    severity: warning
    bad_example: 'ADD https://example.com/tool.tgz /opt/'
    good_example: 'COPY tool.tgz /opt/'
---
# Dockerfile Hardening

An image should contain what the program needs to run, and nothing an attacker would enjoy.

## Base and stages
Pick a maintained slim or distroless base with an explicit version. Use a multi-stage build: compilers and dev dependencies stay in the build stage, and only the built artefact and runtime dependencies are copied across.

## Cache order
Copy the dependency manifest and lockfile first, install from the lockfile, then copy the source. A source edit should not reinstall dependencies. Keep a `.dockerignore` that excludes version control, local environments, secrets, caches and test output.

## Privilege and runtime
- Create a fixed-uid user and set `USER` before the entry point; give it write access only where needed.
- Use exec form for `CMD` and `ENTRYPOINT` so signals reach the process, and add an init if it spawns children.
- Add a healthcheck that exercises the service cheaply.
- In Compose, avoid privileged mode, host networking and mounting the Docker socket. Prefer a read-only root filesystem and drop capabilities.

## Secrets
Build arguments and environment lines persist in image history. Use build secret mounts for private registries, and inject runtime secrets at start.

## Layers
Combine package index update, install and cleanup in one step. Do not pipe a downloaded script into a shell; download a pinned release and check its checksum.

## Verify
Build twice to confirm caching, inspect the size and history, run the container as configured and send it a stop signal. Report sizes before and after.
