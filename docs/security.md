# Security

[English](security.md) | [Español](security.es.md)

Security model, controls, threats, and DevSecOps practices for the project.

Microsoft Entra ID is the primary identity provider. Managed Identities and
AKS Workload Identity are preferred over static secrets.

## Current controls

- GitHub Actions runs tests, builds containers, validates Terraform, and runs
  Gitleaks and Trivy.
- API and worker images run as non-root users.
- Helm deployments use `runAsNonRoot`, empty Linux capabilities,
  `allowPrivilegeEscalation: false`, and a read-only filesystem.
- Kyverno and Pod Security labels protect Kubernetes namespaces.
- Terraform defines RBAC and authorized API server IP ranges for AKS.
- Key Vault uses RBAC and network ACLs with the default action set to `Deny`.

## Remaining work

- Complete Workload Identity and remove secrets from local configuration.
- Add external notifications without exposing telemetry data.
- Add scanning and data quality policies.
- Review dependencies and action versions regularly.
