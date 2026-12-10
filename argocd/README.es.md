# Argo CD on AKS

[English](README.md) | [Español](README.es.md)

Configuración GitOps para sincronizar los overlays de Kubernetes en AKS.

Argo CD se autenticará usando Microsoft Entra ID y las aplicaciones utilizarán
identidades administradas cuando necesiten acceder a servicios de Azure.

La primera aplicación está en `applications/tidewatch-dev.yaml`. Apunta al
chart de `helm/tidewatch` y utiliza `values-dev.yaml` para el entorno de
desarrollo.

El workflow manual de publicación construye las imágenes desde `main`, las
etiqueta con el SHA de ese commit y registra en `values-dev.yaml` los
repositorios y tags correspondientes de ACR. Argo CD reconcilia automáticamente
ese cambio de Git. Antes de publicar, exige que CI y seguridad estén en verde
para ese commit.
Antes de ejecutarlo, configura los secretos `AZURE_CLIENT_ID`,
`AZURE_TENANT_ID` y `AZURE_SUBSCRIPTION_ID` de GitHub, federa la rama `main`
con esa identidad y asígnale el rol `AcrPush` limitado al registro. Ejecuta el
workflow con el nombre del recurso ACR, no con el hostname de login.

Antes de sincronizarla en AKS hay que crear el Secret `tidewatch-database` en el
namespace de destino. Más adelante lo sustituiremos por Azure Key Vault y
Workload Identity.
