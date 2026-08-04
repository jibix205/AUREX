"""Operator dashboard rendering from read-only RuntimeStatusView."""
def render_dashboard(status):
 return '\n'.join((f'Connection: {status.connection}',f'Broker: {status.broker or "Unavailable"}',f'Account: {status.account or "Unavailable"}',f'Mode: {status.mode or "Unconfigured"}',f'Strategies: {", ".join(status.enabled_strategies) or "None"}',f'Symbols: {", ".join(status.enabled_symbols) or "None"}',f'Scheduler: {status.scheduler_status}',f'Health: {status.health_status}'))
