# Azure security

[English](README.md) | [Español](README.es.md)

- Microsoft Entra ID for identity and access management.
- Managed Identity and AKS Workload Identity to avoid static credentials.
- Azure Key Vault for secrets and certificates.
- Microsoft Defender for Cloud for security posture and recommendations.
- Trivy for container images and dependencies. See the [Trivy guide](trivy/README.md).
- Kyverno for Kubernetes admission policies.
- Private Endpoints and Azure Policy where the environment requires them.

The `security.yml` workflow runs Gitleaks and Trivy against the repository and
Docker images before they can be published to ACR.
