# NEXTGEN DIALER — Database Backup & Restore Guide

## Automated Backups (Linux VPS / Docker)

Run a manual backup of both PostgreSQL and call recordings:
```bash
chmod +x scripts/backup.sh scripts/restore.sh
./scripts/backup.sh
```

Schedule daily backups via `cron` (e.g., 02:00 UTC):
```cron
0 2 * * * cd /opt/nextgen-dialer && ./scripts/backup.sh >> /var/log/nextgen-backup.log 2>&1
```

## Restoring a Backup (Linux VPS / Docker)

```bash
./scripts/restore.sh ./backups/nextgen_db_YYYYMMDD_HHMMSS.sql.gz
```
The restore script imports the gzipped SQL dump into PostgreSQL and runs `alembic upgrade head` to guarantee schema consistency.

## Local Windows Backup & Restore (PowerShell)

```powershell
.\scripts\backup.ps1
.\scripts\restore.ps1 -BackupFile .\backups\nextgen_sqlite_YYYYMMDD_HHMMSS.db
```

## Retention & Security Best Practices
- Encrypt off-site backups (e.g., GPG or KMS-encrypted S3/GCS bucket) because SIP credentials and customer PII reside in the database.
- Back up your `.env` (`ENCRYPTION_KEY` and `SECRET_KEY`) in a secure secrets manager — without `ENCRYPTION_KEY`, encrypted SIP credentials cannot be decrypted after restore.
- Test restore procedures monthly in a staging environment.
