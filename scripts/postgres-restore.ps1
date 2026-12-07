param(
    [string]$BackupFile,
    [string]$StorageAccountName,
    [string]$ContainerName,
    [string]$BlobName,
    [switch]$ConfirmRestore
)

$ErrorActionPreference = "Stop"
$remoteValues = @($StorageAccountName, $ContainerName, $BlobName)
$remoteRequested = @($remoteValues | Where-Object { -not [string]::IsNullOrWhiteSpace($_) }).Count -gt 0
if ($remoteRequested) {
    if (@($remoteValues | Where-Object { [string]::IsNullOrWhiteSpace($_) }).Count -gt 0) {
        throw "Azure restore requires StorageAccountName, ContainerName, and BlobName."
    }
    if (-not [string]::IsNullOrWhiteSpace($BackupFile)) {
        throw "Specify either BackupFile or Azure Blob details, not both."
    }
    if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
        throw "Azure CLI ('az') is required for remote backup restore."
    }
}
elseif ([string]::IsNullOrWhiteSpace($BackupFile)) {
    throw "Specify BackupFile or StorageAccountName, ContainerName, and BlobName."
}

if (-not $ConfirmRestore) {
    throw "Restoration overwrites the target database. Re-run with -ConfirmRestore."
}
$databaseUrl = $env:DATABASE_URL
if ([string]::IsNullOrWhiteSpace($databaseUrl)) {
    throw "Define DATABASE_URL before restoring a backup."
}

$remoteRestoreTemporaryDirectory = $null
try {
    if ($remoteRequested) {
        $remoteRestoreTemporaryDirectory = Join-Path ([System.IO.Path]::GetTempPath()) (
            "tidewatch-restore-" + [guid]::NewGuid().ToString("N")
        )
        New-Item -ItemType Directory -Path $remoteRestoreTemporaryDirectory | Out-Null
        $resolvedBackupFile = Join-Path $remoteRestoreTemporaryDirectory "remote-backup.dump"
        Write-Host "Downloading PostgreSQL backup from Azure Blob Storage."
        az storage blob download `
            --account-name $StorageAccountName `
            --container-name $ContainerName `
            --name $BlobName `
            --file $resolvedBackupFile `
            --auth-mode login `
            --overwrite true `
            --only-show-errors
        if ($LASTEXITCODE -ne 0) {
            throw "Azure Blob download failed with exit code $LASTEXITCODE."
        }
    }
    else {
        if (-not (Test-Path -LiteralPath $BackupFile -PathType Leaf)) {
            throw "Backup file not found: $BackupFile"
        }
        $resolvedBackupFile = (Resolve-Path -LiteralPath $BackupFile).Path
    }

    if (-not (Test-Path -LiteralPath $resolvedBackupFile -PathType Leaf)) {
        throw "Backup file was not downloaded: $resolvedBackupFile"
    }
    if ((Get-Item -LiteralPath $resolvedBackupFile).Length -eq 0) {
        throw "Backup file is empty: $resolvedBackupFile"
    }

    Write-Host "Restoring PostgreSQL backup from $resolvedBackupFile"
    pg_restore --list $resolvedBackupFile
    if ($LASTEXITCODE -ne 0) {
        throw "Backup archive validation failed with exit code $LASTEXITCODE."
    }

    pg_restore --exit-on-error --single-transaction --clean --if-exists --dbname=$databaseUrl $resolvedBackupFile
    if ($LASTEXITCODE -ne 0) {
        throw "pg_restore failed with exit code $LASTEXITCODE."
    }
    Write-Host "Restore completed. Run 'alembic upgrade head' and application smoke checks."
}
finally {
    if ($null -ne $remoteRestoreTemporaryDirectory -and (Test-Path -LiteralPath $remoteRestoreTemporaryDirectory)) {
        Remove-Item -LiteralPath $remoteRestoreTemporaryDirectory -Recurse -Force
    }
}
