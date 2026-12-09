# Kubernetes on AKS

[English](README.md) | [Español](README.es.md)

These manifests target Azure Kubernetes Service.

- `base/` contains shared resources.
- `overlays/` contains environment-specific differences.
- Images are published to Azure Container Registry.
- Application secrets are planned to integrate with Azure Key Vault through
  Workload Identity and the Secrets Store CSI Driver.
- External access will use Azure Application Gateway for Containers or an
  ingress controller compatible with AKS.

The Kustomize base applies resource limits and a per-namespace quota. The
`overlays/dev` overlay creates the development namespace with Pod Security
labels. Helm manages the API and worker Deployments.

GitHub Actions renders the Helm charts and Kustomize overlays as part of
platform validation.
