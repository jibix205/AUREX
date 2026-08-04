"""Read-only Telegram rendering from existing public providers."""
def runtime_page(readiness, status, plugins):
    lines=["AUREX Runtime", "Mode: Monitoring" if readiness.monitoring_allowed and not readiness.pipeline_allowed else "Mode: Pipeline Ready"]
    lines.append(f"Connection: {status.connection}")
    lines.append(f"Broker: {status.broker or 'Unavailable'}")
    lines.append(f"Account: {status.account or 'Unavailable'}")
    lines.append(f"Strategies: {', '.join(status.enabled_strategies) or 'Not Configured'}")
    lines.append(f"Plugins: {', '.join(plugins) or 'Not Configured'}")
    return '\n'.join(lines)
