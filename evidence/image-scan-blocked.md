# Trivy blocked a vulnerable image

- Date: 28 December 2026
- Pull request: https://github.com/alifarouk000000/atlas-commerce-platform/pull/13
- Failed runs:
  [first](https://github.com/alifarouk000000/atlas-commerce-platform/actions/runs/52297989606),
  [second](https://github.com/alifarouk000000/atlas-commerce-platform/actions/runs/52298607249)
- Image: `atlas-frontend` 0.1.0 and 0.1.1, based on `nginx-unprivileged:stable-alpine`

The `image-build-and-scan` check failed and the branch rules prevented the merge.
Scanning 0.1.1 showed six vulnerabilities in nginx 1.30.6, all fixed in 1.30.7:

| Vulnerability | Severity |
|---|---|
| CVE-2026-113425 | Critical |
| CVE-2026-121810 | Critical |
| CVE-2026-123007 | Critical |
| CVE-2026-123633 | Critical |
| CVE-2026-118899 | High |
| CVE-2026-123634 | High |

A smaller base image did not help, because the official image did not have the
fixed nginx yet. The frontend now installs nginx from Alpine's own packages.

`scripts/release.py` also scans every image before it is pushed, so a vulnerable
image no longer reaches the registry.
