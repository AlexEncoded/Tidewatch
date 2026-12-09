# Azure infrastructure

[English](README.md) | [Español](README.es.md)

Azure infrastructure managed with Terraform.

## Planned resources

| Area | Azure service |
|---|---|
| Network | Virtual Network, subnets, NSGs, and Private DNS |
| Containers | AKS and Azure Container Registry |
| Data | PostgreSQL Flexible Server |
| Secrets | Azure Key Vault |
| Observability | Log Analytics, Azure Monitor, and Managed Prometheus |
| Identity | Microsoft Entra ID and Managed Identity |
| Recovery | Private Azure Blob Storage with Entra authentication, versioning, and soft delete |

## Conventions

- Each environment lives in its own directory (`dev`, `staging`, `production`).
- Secrets are retrieved from Key Vault or the pipeline; never store them in
  versioned `.tfvars` files.
- Remote state will be stored in Azure Storage with locking through a Blob
  Lease.
- Names and tags must include the environment, application, and owner.

## Local requirements

```bash
az login
az account set --subscription <SUBSCRIPTION_ID>
terraform init
terraform validate
terraform plan
```

Before running `apply`, create the remote-state Storage Account and configure
the backend for the environment.

The local development database runs through the root `docker-compose.yml`. In
Azure, it will be replaced by PostgreSQL Flexible Server without changing the
application's connection contract.

The `dev` environment provisions a dedicated account for PostgreSQL dumps with
a default `Deny` firewall. See `terraform/dev/README.md` to allow the
operator's IP, create the private container, and restrict data roles. The
module does not deploy resources; review budget and connectivity before running
`terraform apply`.
