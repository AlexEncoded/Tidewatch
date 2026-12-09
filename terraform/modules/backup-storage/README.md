# PostgreSQL backup storage

[English](README.md) | [Español](README.es.md)

This module provisions a StorageV2 account for PostgreSQL dump files. It
requires HTTPS and TLS 1.2, disables anonymous container access and Shared Key
authorization, and enables Entra authentication, blob versioning, and soft
delete. Current backup blobs and previous versions are lifecycle-deleted after
their respective configured retention periods.

The private container is created separately with Azure CLI so the Terraform
provisioning identity does not need broad blob data-plane access. The caller
must create the container and assign a narrowly scoped Blob Data role before
using `scripts/postgres-backup.ps1` or `scripts/postgres-restore.ps1`.

Public network access is filtered by a deny-by-default firewall. Set
`allowed_ip_ranges` to the operator's public IPv4 CIDR (usually `/32`) before
using Azure CLI; an empty list blocks public clients. The module does not
configure a private endpoint. Data access still requires Entra authorization.
