from aurex.notifications import NotificationConfiguration
from aurex.telegram.notification_pages import render_notification_preferences


def test_notification_preference_renderer():assert 'Critical Only: True' in render_notification_preferences(NotificationConfiguration(enabled=True,critical_only=True,categories=('risk',)))
