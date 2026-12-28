# Trivy blocked a vulnerable image

- Date: 28 December 2026
- Pull request: https://github.com/alifarouk000000/atlas-commerce-platform/pull/13
- Failed run: https://github.com/alifarouk000000/atlas-commerce-platform/actions/runs/52297989606
- Image: `atlas-frontend`, first version, based on `nginx-unprivileged:stable-alpine`

The `image-build-and-scan` check failed because the base image contained at least
one high or critical vulnerability with a fix available. The branch rules then
prevented the merge. The full report is the `trivy-image-report` artifact of the
run.

Fix: switch to the slim base image, which has fewer packages, and install the
latest system updates during the build.
