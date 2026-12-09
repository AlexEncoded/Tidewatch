# Trivy

[English](README.md) | [Español](README.es.md)

Trivy runs in GitHub Actions to scan:

- Repository dependencies and files.
- Terraform and Kubernetes configuration.
- Detectable secrets.
- API and worker Docker images.

The pipeline fails on unremediated `HIGH` or `CRITICAL` vulnerabilities.
Exceptions must be documented and limited to cases with a technical
justification in a `.trivyignore` file.
