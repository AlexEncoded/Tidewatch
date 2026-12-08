# Disaster recovery

[English](disaster-recovery.md) | [Español](disaster-recovery.es.md)

Public procedures for backups, restores, and recovery from failures.

## Objective

Losing an API instance must not mean losing telemetry: data should be
recoverable from PostgreSQL, and applications should be rebuildable from
versioned images in ACR and Git manifests.

## Current status

The strategy is documented as a target and has not yet been tested in a
deployed Azure environment. The Docker Compose PostgreSQL volume is for local
development only and is not a backup.

## Planned procedure

1. Confirm the incident and freeze deployment changes.
2. Recover PostgreSQL Flexible Server from a backup or restore point.
3. Verify the Alembic migration chain before starting the API.
4. Restore secrets through Key Vault and Workload Identity.
5. Reconcile AKS with Argo CD and check health endpoints.
6. Validate `/health`, `/metrics`, ingestion, and recent queries.
7. Record timings, data loss, and actions in a postmortem.

## Controlled local test

With local PostgreSQL and `DATABASE_URL` pointing to a test database, create a
backup with:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://tidewatch:tidewatch@localhost:5432/tidewatch"
./scripts/postgres-backup.ps1 -OutputFile ./.tmp/tidewatch-backup.dump
```

Restoring requires explicit confirmation because `pg_restore --clean` removes
existing objects from the target database. The restore runs with
`--exit-on-error --single-transaction`: an error aborts the process and rolls
back the changes from that restore, avoiding a partial recovery. A long
transaction may increase resource use during large restores:

```powershell
./scripts/postgres-restore.ps1 -BackupFile ./.tmp/tidewatch-backup.dump -ConfirmRestore
cd apps/api
alembic upgrade head
```

## Azure Blob Storage

The same scripts can save a local backup and upload it to a Blob container, or
download a blob to a temporary directory for restoration. They require Azure
CLI, `az login`, an existing container, and an identity with data permissions
for the requested operation. They use Microsoft Entra authentication through
`--auth-mode login`; account keys and SAS tokens are not needed.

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

The backup remains local if upload fails, and the command reports the error.
Remote restoration always downloads and validates the file before invoking
`pg_restore`; it requires `-ConfirmRestore` and removes its temporary copy when
finished. Remote restoration has not yet been run against a real Azure account,
so permissions, network access, and the environment procedure must be validated
before it can be considered a deployed recovery capability. See the
[Azure CLI reference for Blob Storage](https://learn.microsoft.com/cli/azure/storage/blob)
for current parameters.

After restoration, run smoke checks for `/health`, `/metrics`, an ingestion,
and a query. The helpers do not run automatically and do not target Azure by
default.

### Automated tests

CI runs two levels of checks for the scripts:

1. `pwsh -NoProfile -File scripts/test-postgres-operations.ps1` simulates
   failures from `pg_dump`, `pg_restore`, and Azure CLI. It verifies that no
   download occurs without confirmation, remote failures do not start a
   destructive restore, and a local backup survives a failed upload.
2. `scripts/test-postgres-recovery-integration.ps1` uses an ephemeral
   PostgreSQL 16 instance: it creates an isolated database, applies all Tidewatch
   migrations, inserts test data, creates a backup, alters the database,
   restores it, and checks the data and recovered Alembic version. The test
   database is removed at the end. The job reports simulated RPO based on the
   time gap between the last row before failure and the last recoverable row,
   and measured RTO from restore start through data and schema verification.

The integration test requires `createdb`, `dropdb`, `psql`, `pg_dump`,
`pg_restore`, and a local PostgreSQL instance available at `localhost:5432`
with the `tidewatch` user. Run it manually with:

```powershell
$env:PGPASSWORD = "tidewatch"
./scripts/test-postgres-recovery-integration.ps1
```

These tests validate the procedure and tools against PostgreSQL, but they do
not simulate an Azure zone outage, an Azure restore point, or AKS reconstruction.
CI RPO/RTO figures come only from the local drill and do not yet demonstrate
the real Azure objectives.

## Measuring RPO/RTO

For each simulation or incident, record these times in UTC:

- `T0`: time of the last confirmed telemetry before the failure.
- `T1`: time monitoring detected the failure.
- `T2`: time the restored database accepts migrations.
- `T3`: time `/health` and `/metrics` respond successfully.
- `T4`: time a new ingestion and its subsequent query succeed.

Observed RPO is the age of the latest recovered reading relative to `T0`.
Observed RTO is `T4 - T1`; record it along with the image version, restore
point, and any manual intervention. These are observational values: they do
not count as achieved objectives until recovery is tested in the corresponding
Azure environment.

## Remaining tests

- Restore PostgreSQL Flexible Server from an Azure restore point.
- Recover AKS from Terraform and Argo CD in a deployed environment.
- Validate RPO/RTO objectives in Azure; current measurements cover only the
  local PostgreSQL drill described above.
- Run a controlled simulation of an Azure zone outage.
