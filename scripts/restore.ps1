param(
    [Parameter(Mandatory=$true)][string]$BackupFile,
    [string]$SqlitePath = ".\backend\nextgen_dialer.db"
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}
if ($BackupFile.EndsWith(".db")) {
    Copy-Item -Path $BackupFile -Destination $SqlitePath -Force
    Write-Host "Restored local SQLite database from $BackupFile"
} else {
    Write-Host "For PostgreSQL SQL dumps, run: Get-Content $BackupFile | docker compose exec -T postgres psql -U nextgen -d nextgen_dialer"
}
