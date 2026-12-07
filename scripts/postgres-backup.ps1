param(
    [string]$OutputFile = "tidewatch-backup.dump",
    [string]$StorageAccountName,
    [string]$ContainerName,
    [string]$BlobName
)

$ErrorActionPreference = "Stop"
$remoteValues = @($StorageAccountName, $ContainerName, $BlobName)
$remoteRequested = @($remoteValues | Where-Object { -not [string]::IsNullOrWhiteSpace($_) }).Count -gt 0
if ($remoteRequested -and @($remoteValues | Where-Object { [string]::IsNullOrWhiteSpace($_) }).Count -gt 0) {
    throw "Azure upload requires StorageAccountName, ContainerName, and BlobName."
}
if ($remoteRequested -and -not (Get-Command az -ErrorAction SilentlyContinue)) {
    throw "Azure CLI ('az') is required for remote backup upload."
}

$databaseUrl = $env:DATABASE_URL
if ([string]::IsNullOrWhiteSpace($databaseUrl)) {
    throw "Define DATABASE_URL before creating a backup."
}

$resolvedOutputFile = if ([System.IO.Path]::IsPathRooted($OutputFile)) {
    $OutputFile
}
else {
    Join-Path (Get-Location).Path $OutputFile
}
$destination = [System.IO.Path]::GetFullPath($resolvedOutputFile)
$directory = [System.IO.Path]::GetDirectoryName($destination)
if (-not (Test-Path -LiteralPath $directory -PathType Container)) {
    throw "Backup directory does not exist: $directory"
}
$temporaryFile = Join-Path $directory ("." + [System.IO.Path]::GetFileName($destination) + "." + [guid]::NewGuid().ToString("N") + ".tmp")

try {
    Write-Host "Creating PostgreSQL backup at $destination"
    pg_dump --dbname=$databaseUrl --format=custom --file $temporaryFile
    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump failed with exit code $LASTEXITCODE."
    }
    if (-not (Test-Path -LiteralPath $temporaryFile -PathType Leaf)) {
        throw "pg_dump did not create a non-empty backup."
    }
    if ((Get-Item -Force -LiteralPath $temporaryFile).Length -eq 0) {
        throw "pg_dump did not create a non-empty backup."
    }

    [System.IO.File]::Move($temporaryFile, $destination, $true)
    if ($remoteRequested) {
        Write-Host "Uploading PostgreSQL backup to Azure Blob Storage."
        az storage blob upload `
            --account-name $StorageAccountName `
            --container-name $ContainerName `
            --name $BlobName `
            --file $destination `
            --auth-mode login `
            --overwrite true `
            --only-show-errors
        if ($LASTEXITCODE -ne 0) {
            throw "Backup exists locally, but Azure Blob upload failed with exit code $LASTEXITCODE."
        }
        Write-Host "Backup created locally and uploaded to Azure Blob Storage."
    }
    else {
        Write-Host "Backup created successfully. Store it in approved backup storage."
    }
}
finally {
    if (Test-Path -LiteralPath $temporaryFile) {
        Remove-Item -LiteralPath $temporaryFile -Force
    }
}
