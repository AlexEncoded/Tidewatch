output "storage_account_id" {
  description = "Azure resource ID of the backup Storage Account."
  value       = azurerm_storage_account.backups.id
}

output "storage_account_name" {
  description = "Storage Account name for Azure CLI backup commands."
  value       = azurerm_storage_account.backups.name
}

output "blob_endpoint" {
  description = "Blob endpoint used by Azure Storage clients."
  value       = azurerm_storage_account.backups.primary_blob_endpoint
}

output "container_name" {
  description = "Private container name to create for PostgreSQL backups."
  value       = var.container_name
}
