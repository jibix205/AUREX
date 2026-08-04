# BACKUP

Create a backup:

```powershell
.\scripts\backup.ps1
```

Validate or restore:

```powershell
.\scripts\restore.ps1 -Archive .\backups\aurex-backup-YYYYMMDDTHHMMSSZ.zip -WhatIfOnly
.\scripts\restore.ps1 -Archive .\backups\aurex-backup-YYYYMMDDTHHMMSSZ.zip
```

Backups intentionally do not include logs or credential material. Runtime databases are included only by the operations backup script for operational recovery, not deployment packaging.
