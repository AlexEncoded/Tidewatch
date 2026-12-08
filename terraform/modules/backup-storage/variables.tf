variable "name" {
  description = "Globally unique lowercase Azure Storage Account name (3-24 alphanumeric characters)."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{3,24}$", var.name))
    error_message = "Storage Account names must contain 3-24 lowercase letters or digits."
  }
}

variable "container_name" {
  description = "Private container name used to scope version retention and CLI operations."
  type        = string
  default     = "postgres-backups"

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$", var.container_name))
    error_message = "Container names must contain 3-63 lowercase letters, digits, or hyphens and start and end with a letter or digit."
  }
}

variable "allowed_ip_ranges" {
  description = "Public IPv4 CIDR ranges allowed to reach the storage account; empty denies all public clients."
  type        = list(string)
  default     = []

  validation {
    condition = alltrue([
      for ip_range in var.allowed_ip_ranges :
      can(regex("^([0-9]{1,3}\\.){3}[0-9]{1,3}/([0-9]|[12][0-9]|3[0-2])$", ip_range)) &&
      can(cidrhost(ip_range, 0))
    ])
    error_message = "Each allowed_ip_ranges entry must be a valid IPv4 CIDR range."
  }
}

variable "location" {
  description = "Azure region."
  type        = string
}

variable "resource_group_name" {
  description = "Resource Group containing the backup Storage Account."
  type        = string
}

variable "replication_type" {
  description = "Storage replication tier; use ZRS or GRS according to the recovery requirements."
  type        = string
  default     = "LRS"

  validation {
    condition     = contains(["LRS", "ZRS", "GRS", "RAGRS", "GZRS", "RAGZRS"], var.replication_type)
    error_message = "replication_type must be a supported Azure Storage replication option."
  }
}

variable "blob_retention_days" {
  description = "Days to retain soft-deleted blobs and versions."
  type        = number
  default     = 30

  validation {
    condition     = var.blob_retention_days >= 1 && var.blob_retention_days <= 365
    error_message = "blob_retention_days must be between 1 and 365."
  }
}

variable "container_retention_days" {
  description = "Days to retain soft-deleted containers."
  type        = number
  default     = 30

  validation {
    condition     = var.container_retention_days >= 1 && var.container_retention_days <= 365
    error_message = "container_retention_days must be between 1 and 365."
  }
}

variable "version_retention_days" {
  description = "Days to retain previous versions of backup blobs before lifecycle deletion."
  type        = number
  default     = 90

  validation {
    condition     = var.version_retention_days >= 1 && var.version_retention_days <= 36500
    error_message = "version_retention_days must be between 1 and 36500."
  }
}

variable "backup_retention_days" {
  description = "Days to retain current PostgreSQL backup blobs before lifecycle deletion."
  type        = number
  default     = 90

  validation {
    condition     = var.backup_retention_days >= 1 && var.backup_retention_days <= 36500
    error_message = "backup_retention_days must be between 1 and 36500."
  }
}

variable "tags" {
  description = "Tags applied to backup resources."
  type        = map(string)
  default     = {}
}
