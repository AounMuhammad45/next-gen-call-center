param(
    [string]$BackupDir = ".\backups",
    [string]$SqlitePath = ".\backend\nextgen_dialer.db"
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$ts = (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmss")

if (Test-Path $SqlitePath) {
    $dest = Join-Path $BackupDir "nextgen_sqlite_$ts.db"
    Copy-Item -Path $SqlitePath -Destination $dest -Force
    Write-Host "Local SQLite database backed up to $dest"
} else {
    Write-Host "For Docker/PostgreSQL deployments, run: docker compose exec -T postgres pg_dump -U nextgen nextgen_dialer > $BackupDir\nextgen_pg_$ts.sql"
}
