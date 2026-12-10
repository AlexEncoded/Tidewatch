# Argo CD on AKS

[English](README.md) | [Español](README.es.md)

GitOps configuration for synchronizing Kubernetes overlays to AKS.

Argo CD will authenticate through Microsoft Entra ID. Applications will use
managed identities when they need to access Azure services.

The first application definition is `applications/tidewatch-dev.yaml`. It
points to the `helm/tidewatch` chart and uses `values-dev.yaml` for the
development environment.

The manual image-publishing workflow builds images from `main`, tags them with
that commit SHA, and commits the matching ACR repositories and tags to
`values-dev.yaml`. It requires the CI and security workflows for that commit to
be green before publishing. Argo CD then reconciles the Git change
automatically.
Before running it, configure the `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, and
`AZURE_SUBSCRIPTION_ID` GitHub secrets, federate the GitHub `main` branch to
that identity, and grant it the `AcrPush` role scoped to the registry. Dispatch
the workflow with the ACR resource name, not its login-server hostname.

Before syncing it to AKS, create the `tidewatch-database` Secret in the target
namespace. This will later be replaced with Azure Key Vault and Workload
Identity.
