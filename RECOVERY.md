# RECOVERY

AUREX recovery is public-interface driven. Recovery recommendations are informational unless an injected public recovery handler is registered.

Operational recovery steps:

1. Check health snapshots and recovery recommendations.
2. Keep the runtime in monitoring mode if readiness is not complete.
3. Validate broker, Telegram, database, scheduler, and market-data status.
4. Restore from a validated backup only when required.
5. Re-run `.\scripts\validate_environment.ps1`.

Do not fabricate account-risk history, broker state, market data, or MT5 session state during recovery.
