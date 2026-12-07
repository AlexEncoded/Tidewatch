$ErrorActionPreference = "Stop"
$script:DumpExitCode = 0
$script:DumpCalls = 0
$script:RestoreExitCodes = [System.Collections.Generic.Queue[int]]::new()
$script:RestoreCalls = [System.Collections.Generic.List[string]]::new()
$script:AzExitCode = 0
$script:AzCalls = [System.Collections.Generic.List[string]]::new()

function Assert-Equal($Actual, $Expected, $Message) {
    if ($Actual -ne $Expected) {
        throw "$Message (expected '$Expected', got '$Actual')"
    }
}

function pg_dump {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    $script:DumpCalls++
    if ($script:DumpExitCode -eq 0) {
        $fileArgument = $Arguments | Where-Object { $_ -like "--file=*" } | Select-Object -First 1
        if ($null -ne $fileArgument) {
            $outputFile = $fileArgument -replace "^--file=", ""
        }
        else {
            $fileIndex = [array]::IndexOf($Arguments, "--file")
            if ($fileIndex -lt 0 -or $fileIndex + 1 -ge $Arguments.Count) {
                throw "pg_dump mock did not receive a --file output path: $Arguments"
            }
            $outputFile = $Arguments[$fileIndex + 1]
        }
        [System.IO.File]::WriteAllText($outputFile, "valid archive")
    }
    $global:LASTEXITCODE = $script:DumpExitCode
}

function pg_restore {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    $script:RestoreCalls.Add(($Arguments -join " "))
    $global:LASTEXITCODE = $script:RestoreExitCodes.Dequeue()
}

function az {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    $script:AzCalls.Add(($Arguments -join " "))
    if ($script:AzExitCode -eq 0 -and $Arguments -contains "download") {
        $fileIndex = [array]::IndexOf($Arguments, "--file")
        if ($fileIndex -lt 0 -or $fileIndex + 1 -ge $Arguments.Count) {
            throw "Azure CLI mock did not receive a --file download path: $Arguments"
        }
        [System.IO.File]::WriteAllText($Arguments[$fileIndex + 1], "valid archive")
    }
    $global:LASTEXITCODE = $script:AzExitCode
}

$temporaryDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("tidewatch-pg-test-" + [guid]::NewGuid().ToString("N"))
$previousDatabaseUrl = $env:DATABASE_URL
New-Item -ItemType Directory -Path $temporaryDirectory | Out-Null
$env:DATABASE_URL = "postgresql://test:test@localhost/tidewatch"

try {
    $backup = Join-Path $temporaryDirectory "backup.dump"
    [System.IO.File]::WriteAllText($backup, "previous complete archive")
    $env:DATABASE_URL = ""
    $missingBackupDatabaseUrlRejected = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-backup.ps1") -OutputFile $backup
    }
    catch {
        $missingBackupDatabaseUrlRejected = $true
    }
    Assert-Equal $missingBackupDatabaseUrlRejected $true "Backup must require DATABASE_URL"
    Assert-Equal $script:DumpCalls 0 "Backup without DATABASE_URL must not invoke pg_dump"
    $env:DATABASE_URL = "postgresql://test:test@localhost/tidewatch"

    $script:DumpExitCode = 1
    $backupFailed = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-backup.ps1") -OutputFile $backup
    }
    catch {
        $backupFailed = $true
    }
    Assert-Equal $backupFailed $true "A failed pg_dump must fail the backup command"
    Assert-Equal ([System.IO.File]::ReadAllText($backup)) "previous complete archive" "A failed backup must preserve the previous archive"
    Assert-Equal (Get-ChildItem -LiteralPath $temporaryDirectory -Force | Where-Object Name -Like "*.tmp" | Measure-Object | Select-Object -ExpandProperty Count) 0 "A failed backup must remove its temporary file"

    $script:DumpExitCode = 0
    . (Join-Path $PSScriptRoot "postgres-backup.ps1") -OutputFile $backup
    Assert-Equal ([System.IO.File]::ReadAllText($backup)) "valid archive" "A successful backup must replace the destination"

    $dumpCallsBeforePartialRemoteBackup = $script:DumpCalls
    $partialRemoteBackupRejected = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-backup.ps1") -OutputFile $backup -StorageAccountName "teststorage"
    }
    catch {
        $partialRemoteBackupRejected = $true
    }
    Assert-Equal $partialRemoteBackupRejected $true "Remote backup must reject incomplete Azure Blob configuration"
    Assert-Equal $script:DumpCalls $dumpCallsBeforePartialRemoteBackup "Invalid remote backup settings must be rejected before pg_dump"

    $script:AzCalls.Clear()
    . (Join-Path $PSScriptRoot "postgres-backup.ps1") -OutputFile $backup -StorageAccountName "teststorage" -ContainerName "backups" -BlobName "daily/tidewatch.dump"
    Assert-Equal $script:AzCalls.Count 1 "Remote backup must upload the completed archive"
    Assert-Equal ($script:AzCalls[0].Contains("--auth-mode login")) $true "Azure backup upload must use the signed-in identity"
    Assert-Equal ($script:AzCalls[0].Contains("--overwrite true")) $true "Azure backup upload must replace the selected blob"

    $script:AzExitCode = 1
    $remoteUploadFailed = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-backup.ps1") -OutputFile $backup -StorageAccountName "teststorage" -ContainerName "backups" -BlobName "daily/tidewatch.dump"
    }
    catch {
        $remoteUploadFailed = $true
    }
    Assert-Equal $remoteUploadFailed $true "An Azure upload failure must fail the backup command"
    Assert-Equal ([System.IO.File]::ReadAllText($backup)) "valid archive" "An Azure upload failure must preserve the completed local backup"
    $script:AzExitCode = 0

    Push-Location $temporaryDirectory
    try {
        . (Join-Path $PSScriptRoot "postgres-backup.ps1")
        Assert-Equal (Test-Path -LiteralPath (Join-Path $temporaryDirectory "tidewatch-backup.dump") -PathType Leaf) $true "The default backup filename must match the custom archive format"
    }
    finally {
        Pop-Location
    }

    $script:RestoreCalls.Clear()
    $missingRestoreBackupRejected = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-restore.ps1") -BackupFile (Join-Path $temporaryDirectory "missing.dump") -ConfirmRestore
    }
    catch {
        $missingRestoreBackupRejected = $true
    }
    Assert-Equal $missingRestoreBackupRejected $true "Restore must reject a missing backup archive"
    Assert-Equal $script:RestoreCalls.Count 0 "A missing archive must not invoke pg_restore"

    $restoreConfirmationRequired = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-restore.ps1") -BackupFile $backup
    }
    catch {
        $restoreConfirmationRequired = $true
    }
    Assert-Equal $restoreConfirmationRequired $true "Restore must require explicit confirmation"
    Assert-Equal $script:RestoreCalls.Count 0 "Restore without confirmation must not invoke pg_restore"

    $emptyBackup = Join-Path $temporaryDirectory "empty.dump"
    [System.IO.File]::WriteAllText($emptyBackup, "")
    $emptyBackupRejected = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-restore.ps1") -BackupFile $emptyBackup -ConfirmRestore
    }
    catch {
        $emptyBackupRejected = $true
    }
    Assert-Equal $emptyBackupRejected $true "An empty backup must be rejected"
    Assert-Equal $script:RestoreCalls.Count 0 "An empty backup must not invoke pg_restore"

    $env:DATABASE_URL = ""
    $missingRestoreDatabaseUrlRejected = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-restore.ps1") -BackupFile $backup -ConfirmRestore
    }
    catch {
        $missingRestoreDatabaseUrlRejected = $true
    }
    Assert-Equal $missingRestoreDatabaseUrlRejected $true "Restore must require DATABASE_URL"
    Assert-Equal $script:RestoreCalls.Count 0 "Restore without DATABASE_URL must not invoke pg_restore"
    $env:DATABASE_URL = "postgresql://test:test@localhost/tidewatch"

    $script:RestoreExitCodes.Enqueue(1)
    $restoreFailed = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-restore.ps1") -BackupFile $backup -ConfirmRestore
    }
    catch {
        $restoreFailed = $true
    }
    Assert-Equal $restoreFailed $true "An invalid archive must fail restore"
    Assert-Equal $script:RestoreCalls.Count 1 "An invalid archive must not invoke destructive restore"

    $script:RestoreCalls.Clear()
    $script:RestoreExitCodes.Enqueue(0)
    $script:RestoreExitCodes.Enqueue(0)
    Push-Location $temporaryDirectory
    try {
        . (Join-Path $PSScriptRoot "postgres-restore.ps1") -BackupFile "backup.dump" -ConfirmRestore
    }
    finally {
        Pop-Location
    }
    Assert-Equal $script:RestoreCalls.Count 2 "A valid archive must be inspected and then restored"
    Assert-Equal ($script:RestoreCalls[1] -match "--clean") $true "Restore must retain its explicit clean semantics"
    Assert-Equal ($script:RestoreCalls[1] -match "--exit-on-error") $true "Restore must stop after its first error"
    Assert-Equal ($script:RestoreCalls[1] -match "--single-transaction") $true "Restore must roll back instead of leaving a partial database"
    Assert-Equal ($script:RestoreCalls[0].Contains($backup)) $true "Restore must pass an absolute path to archive validation"
    Assert-Equal ($script:RestoreCalls[1].Contains($backup)) $true "Restore must pass an absolute path to pg_restore"

    $script:RestoreCalls.Clear()
    $script:AzCalls.Clear()
    $remoteRestoreConfirmationRequired = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-restore.ps1") -StorageAccountName "teststorage" -ContainerName "backups" -BlobName "daily/tidewatch.dump"
    }
    catch {
        $remoteRestoreConfirmationRequired = $true
    }
    Assert-Equal $remoteRestoreConfirmationRequired $true "Remote restore must require explicit confirmation"
    Assert-Equal $script:AzCalls.Count 0 "Remote restore without confirmation must not download an archive"
    Assert-Equal $script:RestoreCalls.Count 0 "Remote restore without confirmation must not invoke pg_restore"

    $script:AzCalls.Clear()
    $script:RestoreExitCodes.Enqueue(0)
    $script:RestoreExitCodes.Enqueue(0)
    . (Join-Path $PSScriptRoot "postgres-restore.ps1") -StorageAccountName "teststorage" -ContainerName "backups" -BlobName "daily/tidewatch.dump" -ConfirmRestore
    Assert-Equal $script:AzCalls.Count 1 "Remote restore must download the selected archive"
    Assert-Equal ($script:AzCalls[0].Contains("--auth-mode login")) $true "Azure restore download must use the signed-in identity"
    Assert-Equal $script:RestoreCalls.Count 2 "Downloaded archive must be validated before destructive restore"
    Assert-Equal ($script:RestoreCalls[0] -match "tidewatch-restore-") $true "Remote restore must use an isolated temporary archive"
    $remoteRestorePath = ($script:RestoreCalls[0] -split " ")[-1]
    Assert-Equal (Test-Path -LiteralPath $remoteRestorePath) $false "Remote restore must remove its temporary archive after completion"

    $script:RestoreCalls.Clear()
    $script:AzCalls.Clear()
    $script:AzExitCode = 1
    $script:RestoreExitCodes.Enqueue(0)
    $remoteDownloadFailed = $false
    try {
        . (Join-Path $PSScriptRoot "postgres-restore.ps1") -StorageAccountName "teststorage" -ContainerName "backups" -BlobName "daily/tidewatch.dump" -ConfirmRestore
    }
    catch {
        $remoteDownloadFailed = $true
    }
    Assert-Equal $remoteDownloadFailed $true "A failed Azure download must fail the restore command"
    Assert-Equal $script:RestoreCalls.Count 0 "A failed download must never invoke pg_restore"
    $failedDownloadPath = [regex]::Match(
        $script:AzCalls[0], "--file (.+?) --auth-mode"
    ).Groups[1].Value
    Assert-Equal (Test-Path -LiteralPath (Split-Path -Parent $failedDownloadPath)) $false "A failed remote download must remove its temporary directory"
    $script:AzExitCode = 0

    Write-Host "PostgreSQL backup and restore safety tests passed."
    $global:LASTEXITCODE = 0
}
finally {
    if ($null -eq $previousDatabaseUrl) {
        Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    }
    else {
        $env:DATABASE_URL = $previousDatabaseUrl
    }
    Remove-Item -LiteralPath $temporaryDirectory -Recurse -Force
}
