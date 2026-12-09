# Entorno de desarrollo de Azure

[English](README.md) | [Español](README.es.md)

Entorno Azure de desarrollo. Usará nombres y recursos separados de staging y
producción. La configuración sensible se inyectará desde el entorno de ejecución.

## Recursos iniciales

- Resource Group `rg-tidewatch-dev`.
- Azure Container Registry para las imágenes de API y worker.
- Log Analytics Workspace para la futura observabilidad de AKS.
- PostgreSQL Flexible Server privado con Private DNS y backup.
- Azure Storage para dumps PostgreSQL, con HTTPS/TLS 1.2, acceso Entra sin
  Shared Key, versiones de blobs y retención limitada.
- AKS con Azure CNI, Workload Identity y acceso de lectura al ACR.
- Azure Key Vault con autorización RBAC.

## Uso

```bash
az login
az account set --subscription <SUBSCRIPTION_ID>
copy terraform.tfvars.example terraform.tfvars
terraform init
terraform fmt -check
terraform validate
terraform plan -out dev.tfplan
```

El `apply` se hará después de revisar nombres, región y presupuesto. El ACR
está configurado sin usuario administrador; el acceso futuro se realizará con
Managed Identity. PostgreSQL y AKS requieren recursos con coste, por lo que no
deben desplegarse hasta confirmar el presupuesto.

El módulo de backups crea la cuenta y la política de retención, pero no crea el
contenedor ni asigna permisos de datos. Un administrador debe crear el
contenedor privado `postgres-backups`; después, asigna `Storage Blob Data
Contributor` al operador que subirá backups o `Storage Blob Data Reader` a
identidades que solo restaurarán. Limita la asignación al contenedor. Estas
identidades y `az login` son las que usan los scripts de backup/restore. El
firewall de la cuenta deniega el tráfico por defecto: añade la IP pública del
operador como CIDR `/32` en `backup_storage_allowed_ip_ranges` antes de aplicar
Terraform. El valor de ejemplo `203.0.113.10/32` es reservado para documentación
y se debe sustituir.

Para iniciar el contenedor tras aplicar Terraform:

```powershell
$storageAccount = terraform output -raw backup_storage_account_name
$container = terraform output -raw backup_container_name
az storage container create `
  --account-name $storageAccount `
  --name $container `
  --auth-mode login `
  --public-access off
```

La cuenta mantiene endpoint público con firewall `Deny` y permite solo las IPs
de la lista configurada, con autorización Entra; el acceso anónimo y Shared Key
están deshabilitados. Esta configuración no sustituye un Private Endpoint ni
una recuperación verificada en Azure. Los backups vigentes y sus versiones
antiguas se eliminan tras 90 días por defecto; ajustar ambas retenciones y
replicación según el RPO/RTO y el presupuesto antes de un despliegue real.

Los secretos de PostgreSQL no se crean desde este módulo. El siguiente paso será
conectar Key Vault con AKS mediante Workload Identity y Secrets Store CSI Driver.
