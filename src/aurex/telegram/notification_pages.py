"""Read-only notification preferences renderer."""
def render_notification_preferences(configuration):
 return '\n'.join((f'Enabled: {configuration.enabled}',f'Chat IDs: {len(configuration.chat_ids)} configured',f'Retries: {configuration.retries}',f'Silent: {configuration.silent}',f'Critical Only: {configuration.critical_only}',f'Categories: {", ".join(configuration.categories) or "All"}'))
