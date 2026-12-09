# Azure Infrastructure

[English](README.md) | [Español](README.es.md)

Infraestructura de Azure gestionada con Terraform.

## Recursos previstos

| Área | Servicio Azure |
|---|---|
| Red | Virtual Network, subnets, NSG y Private DNS |
| Contenedores | AKS y Azure Container Registry |
| Datos | PostgreSQL Flexible Server |
| Secretos | Azure Key Vault |
| Observabilidad | Log Analytics, Azure Monitor y Managed Prometheus |
| Identidad | Microsoft Entra ID y Managed Identity |
| Recuperación | Azure Blob privado con autenticación Entra, versionado y soft delete |

## Convenciones

- Cada entorno vive en su propia carpeta (`dev`, `staging`, `production`).
- Los secretos se obtienen desde Key Vault o desde el pipeline; nunca se guardan
  en `.tfvars` versionados.
- El estado remoto se almacenará en Azure Storage con bloqueo mediante Blob Lease.
- Los nombres y tags deben incluir entorno, aplicación y propietario.

## Requisitos locales

```bash
az login
az account set --subscription <SUBSCRIPTION_ID>
terraform init
terraform validate
terraform plan
```

Antes de ejecutar `apply` hay que crear el Storage Account del estado remoto y
configurar el backend según el entorno.

La base de datos local de desarrollo se ejecuta mediante el `docker-compose.yml`
de la raíz. En Azure se sustituirá por PostgreSQL Flexible Server sin cambiar el
contrato de conexión de la aplicación.

El entorno `dev` provisiona una cuenta dedicada para dumps PostgreSQL con
firewall `Deny` por defecto. Revisa `terraform/dev/README.md` para permitir la IP
del operador, crear el contenedor privado y limitar los roles de datos. El
módulo no despliega recursos: revisa presupuesto y conectividad antes de ejecutar
`terraform apply`.
