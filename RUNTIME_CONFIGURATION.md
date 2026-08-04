# RUNTIME CONFIGURATION

Runtime profiles are validated by `RuntimeProfileConfiguration` and loaded through `RuntimeProfileStore`.

Readiness gates that keep the runtime in monitoring mode:

- Invalid or missing runtime profile
- AccountRiskStateProvider not READY
- No enabled strategy plugins
- Missing or unavailable symbols
- Broker capability discovery unavailable

Monitoring mode may run broker discovery, market monitoring, structure monitoring, health, recovery recommendations, Telegram dashboards, notifications, and reporting without registering the strategy pipeline.
