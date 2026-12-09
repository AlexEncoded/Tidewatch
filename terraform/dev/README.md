# Development environment

[English](README.md) | [Español](README.es.md)

Azure development environment with names and resources separate from staging
and production. Sensitive configuration is injected at runtime.

## Initial resources

- Resource Group `rg-tidewatch-dev`.
- Azure Container Registry for API and worker images.
- Log Analytics Workspace for future AKS observability.
- Private PostgreSQL Flexible Server with Private DNS and backups.
- Azure Storage for PostgreSQL dumps, with HTTPS/TLS 1.2, Entra access without
  Shared Key, blob versions, and limited retention.
- AKS with Azure CNI, Workload Identity, and read access to ACR.
- Azure Key Vault with RBAC authorization.

## Usage

```bash
az login
az account set --subscription <SUBSCRIPTION_ID>
copy terraform.tfvars.example terraform.tfvars
terraform init
terraform fmt -check
terraform validate
terraform plan -out dev.tfplan
```

Run `apply` only after reviewing names, region, and budget. ACR is configured
without an administrator account; future access will use Managed Identity.
PostgreSQL and AKS require paid resources, so do not deploy them until the
budget is confirmed.

The backup module creates the storage account and retention policy, but it does
not create the container or assign data permissions. An administrator must
create the private `postgres-backups` container, then assign `Storage Blob Data
Contributor` to the operator who uploads backups, or `Storage Blob Data Reader`
to identities that only restore. Scope the assignment to the container. These
identities and `az login` are used by the backup/restore scripts. The storage
firewall denies traffic by default: add the operator's public IP as a `/32`
CIDR in `backup_storage_allowed_ip_ranges` before applying Terraform. The
example value `203.0.113.10/32` is reserved for documentation and must be
replaced.

To create the container after applying Terraform:

```powershell
$storageAccount = terraform output -raw backup_storage_account_name
$container = terraform output -raw backup_container_name
az storage container create `
  --account-name $storageAccount `
  --name $container `
  --auth-mode login `
  --public-access off
```

The storage account has a public endpoint protected by a `Deny` firewall and
allows only configured IPs, using Entra authorization. Anonymous access and
Shared Key are disabled. This configuration does not replace a Private
Endpoint or a verified recovery in Azure. Current backups and their older
versions are deleted after 90 days by default; adjust both retention periods
and replication according to RPO/RTO and budget before a real deployment.

PostgreSQL secrets are not created by this module. The next step is to connect
Key Vault to AKS through Workload Identity and the Secrets Store CSI Driver.
