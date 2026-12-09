# Argo CD on AKS

[English](README.md) | [Español](README.es.md)

GitOps configuration for synchronizing Kubernetes overlays to AKS.

Argo CD will authenticate through Microsoft Entra ID. Applications will use
managed identities when they need to access Azure services.

The first application definition is `applications/tidewatch-dev.yaml`. It
points to the `helm/tidewatch` chart and uses `values-dev.yaml` for the
development environment.

Before syncing it to AKS, create the `tidewatch-database` Secret in the target
namespace. This will later be replaced with Azure Key Vault and Workload
Identity.
