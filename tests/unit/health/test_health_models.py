from datetime import UTC, datetime

from aurex.health import HealthComponent, HealthStatus, RecoveryCoordinator


def test_recovery_recommends_only_nonhealthy_components():
 c=HealthComponent(component_id='broker',component_name='Broker',status=HealthStatus.CRITICAL,message='down',last_checked=datetime.now(UTC))
 assert RecoveryCoordinator().recommend((c,))[0].action=='Reconnect broker'
