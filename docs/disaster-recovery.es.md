# Recuperación ante desastres

[English](disaster-recovery.md) | [Español](disaster-recovery.es.md)

Procedimientos públicos de backup, restauración y recuperación ante fallos.

## Objetivo

La pérdida de una instancia de API no debe implicar pérdida de telemetría: los
datos deben recuperarse desde PostgreSQL y las aplicaciones deben reconstruirse
desde imágenes versionadas en ACR y manifiestos Git.

## Estado actual

La estrategia está documentada como objetivo y todavía no se ha probado en un
entorno Azure desplegado. El volumen PostgreSQL de Docker Compose es solo para
desarrollo local y no constituye un backup.

## Procedimiento previsto

1. Confirmar el incidente y congelar cambios de despliegue.
2. Recuperar PostgreSQL Flexible Server desde un backup o punto de restauración.
3. Verificar la cadena de migraciones Alembic antes de levantar la API.
4. Restaurar secretos mediante Key Vault y Workload Identity.
5. Reconciliar AKS con Argo CD y comprobar health checks.
6. Validar `/health`, `/metrics`, ingesta y consultas recientes.
7. Registrar tiempos, pérdida de datos y acciones en un postmortem.

## Prueba local controlada

Con PostgreSQL local y `DATABASE_URL` apuntando a una base de pruebas, generar
un backup con:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://tidewatch:tidewatch@localhost:5432/tidewatch"
./scripts/postgres-backup.ps1 -OutputFile ./.tmp/tidewatch-backup.dump
```

Restaurarlo requiere una confirmación explícita porque `pg_restore --clean`
elimina objetos existentes en la base destino. La restauración se ejecuta con
`--exit-on-error --single-transaction`: un error aborta el proceso y revierte
los cambios de esa restauración, evitando dejar una recuperación parcial. La
transacción larga puede aumentar el uso de recursos durante restauraciones
grandes:

```powershell
./scripts/postgres-restore.ps1 -BackupFile ./.tmp/tidewatch-backup.dump -ConfirmRestore
cd apps/api
alembic upgrade head
```

## Azure Blob Storage

Los mismos scripts pueden guardar un backup local y subirlo a un contenedor Blob,
o descargar un blob a un directorio temporal para restaurarlo. Requieren Azure
CLI, `az login`, un contenedor ya creado y una identidad con permisos de datos
para la operación solicitada. Usan autenticación Microsoft Entra mediante
`--auth-mode login`; no necesitan claves de cuenta ni SAS.

```powershell
az login
./scripts/postgres-backup.ps1 `
  -OutputFile ./.tmp/tidewatch-backup.dump `
  -StorageAccountName <storage-account> `
  -ContainerName <container> `
  -BlobName backups/dev/tidewatch-backup.dump

./scripts/postgres-restore.ps1 `
  -StorageAccountName <storage-account> `
  -ContainerName <container> `
  -BlobName backups/dev/tidewatch-backup.dump `
  -ConfirmRestore
```

El backup permanece local si falla la subida, y el comando informa del error.
La restauración remota siempre descarga y valida el archivo antes de invocar
`pg_restore`; exige `-ConfirmRestore` y elimina su copia temporal al terminar.
La restauración remota no se ha ejecutado todavía contra una cuenta Azure real,
por lo que los permisos, el acceso de red y el procedimiento del entorno deben
validarse antes de considerarlo recuperación desplegada. Consulta la referencia
de [Azure CLI para Blob Storage](https://learn.microsoft.com/cli/azure/storage/blob)
para los parámetros actuales.

Después de restaurar, ejecutar los smoke checks de `/health`, `/metrics`, una
ingesta y una consulta. Los helpers no se ejecutan automáticamente ni apuntan
a Azure por defecto.

### Pruebas automatizadas

La CI ejecuta dos niveles de comprobación para los scripts:

1. `pwsh -NoProfile -File scripts/test-postgres-operations.ps1` simula fallos
   de `pg_dump`, `pg_restore` y Azure CLI; verifica que no se descargue sin
   confirmación, que los fallos remotos no inicien una restauración destructiva
   y que la copia local sobreviva a una subida fallida.
2. `scripts/test-postgres-recovery-integration.ps1` usa un PostgreSQL 16
   efímero: crea una base aislada, aplica todas las migraciones de Tidewatch,
   inserta datos de prueba, genera un backup, altera la base, restaura y
   comprueba los datos y la versión Alembic recuperada. La base de prueba se
   elimina al terminar. El job informa el RPO simulado según la separación
   temporal entre la última fila antes del fallo y la última fila recuperable,
   y el RTO medido desde el inicio de la restauración hasta la verificación de
   datos y esquema.

La prueba de integración requiere `createdb`, `dropdb`, `psql`, `pg_dump`,
`pg_restore` y una instancia PostgreSQL local disponible en `localhost:5432`
con el usuario `tidewatch`; se puede ejecutar manualmente con:

```powershell
$env:PGPASSWORD = "tidewatch"
./scripts/test-postgres-recovery-integration.ps1
```

Estas pruebas validan el procedimiento y las herramientas contra PostgreSQL,
pero no simulan una pérdida de zona, un punto de restauración de Azure ni la
reconstrucción de AKS. Las cifras RPO/RTO de CI son únicamente del simulacro
local y no acreditan todavía los objetivos reales de Azure.

## Medición de RPO/RTO

En cada simulación o incidente registrar en UTC:

- `T0`: instante de la última telemetría confirmada antes del fallo.
- `T1`: instante del fallo detectado por monitorización.
- `T2`: instante en que la base restaurada acepta migraciones.
- `T3`: instante en que `/health` y `/metrics` responden correctamente.
- `T4`: instante en que una nueva ingesta y su consulta posterior tienen éxito.

El RPO observado es la antigüedad de la última lectura recuperada frente a
`T0`. El RTO observado es `T4 - T1`; debe anotarse junto con la versión de la
imagen, el punto de restauración y cualquier intervención manual. Estos
valores son de observación: no se consideran objetivos cumplidos hasta probar
la recuperación en el entorno Azure correspondiente.

## Pruebas pendientes

- Restauración real de PostgreSQL Flexible Server desde un punto de
  recuperación de Azure.
- Recuperación de AKS desde Terraform y Argo CD en un entorno desplegado.
- Validación de los objetivos RPO/RTO en Azure; las mediciones actuales solo
  cubren el simulacro local de PostgreSQL descrito arriba.
- Simulación controlada de pérdida de una zona Azure.
