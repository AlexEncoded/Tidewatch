# PostgreSQL backup storage

This module provisions a StorageV2 account for PostgreSQL dump files. It
requires HTTPS and TLS 1.2, disables anonymous container access and Shared Key
authorization, and enables Entra authentication, blob versioning, and soft
delete. Previous backup versions are lifecycle-deleted after the configured
retention period.

The private container is created separately with Azure CLI so the Terraform
provisioning identity does not need broad blob data-plane access. The caller
must create the container and assign a narrowly scoped Blob Data role before
using `scripts/postgres-backup.ps1` or `scripts/postgres-restore.ps1`.

The module does not deploy itself or configure a private endpoint. Public
network access remains enabled for operator-driven CLI operations; data access
still requires Entra authorization. Restrict network access when deploying in
an environment with a configured private endpoint or approved network rules.
