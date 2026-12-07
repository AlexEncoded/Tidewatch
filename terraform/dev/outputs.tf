output "resource_group_name" {
  description = "Development resource group name."
  value       = azurerm_resource_group.main.name
}

output "container_registry_login_server" {
  description = "ACR login server for image tags."
  value       = azurerm_container_registry.main.login_server
}

output "log_analytics_workspace_id" {
  description = "Log Analytics workspace resource ID."
  value       = azurerm_log_analytics_workspace.main.id
}

output "aks_subnet_id" {
  description = "Subnet reserved for AKS."
  value       = module.network.aks_subnet_id
}

output "postgres_subnet_id" {
  description = "Subnet reserved for PostgreSQL Flexible Server."
  value       = module.network.postgres_subnet_id
}

output "postgres_server_fqdn" {
  description = "Private PostgreSQL server hostname."
  value       = module.postgres.fully_qualified_domain_name
}

output "aks_cluster_name" {
  description = "AKS cluster name."
  value       = module.aks.cluster_name
}

output "aks_oidc_issuer_url" {
  description = "AKS OIDC issuer URL for Workload Identity."
  value       = module.aks.oidc_issuer_url
}

output "key_vault_uri" {
  description = "Key Vault URI for application secrets."
  value       = module.key_vault.key_vault_uri
}

output "backup_storage_account_name" {
  description = "Storage Account name for Azure Blob backup and restore scripts."
  value       = module.backup_storage.storage_account_name
}

output "backup_storage_account_id" {
  description = "Storage Account scope for assigning Blob data roles."
  value       = module.backup_storage.storage_account_id
}

output "backup_blob_endpoint" {
  description = "Blob endpoint for the PostgreSQL backup Storage Account."
  value       = module.backup_storage.blob_endpoint
}

output "backup_container_name" {
  description = "Private Blob container name to create for PostgreSQL backups."
  value       = module.backup_storage.container_name
}

output "tidewatch_api_workload_identity_client_id" {
  description = "Client ID to configure on the Tidewatch API ServiceAccount."
  value       = azurerm_user_assigned_identity.tidewatch_api.client_id
}
