# WINDOWS DEPLOYMENT

## Runtime

```powershell
.\scripts\validate_environment.ps1
.\scripts\run_runtime.ps1
```

## Scheduled Operation

```powershell
.\scripts\register_task_scheduler.ps1
```

## NSSM Service

```powershell
.\scripts\setup_nssm_service.ps1 -NssmPath C:\Tools\nssm.exe
```

This repository has not been validated on the target Windows VPS in this session. Run validation on the VPS before treating the deployment as operational.
