from datetime import UTC, datetime

from aurex.health.models import HealthComponent, HealthStatus, RecoveryRecommendation


class RecoveryCoordinator:
 _actions={'broker':'Reconnect broker','scheduler':'Restart scheduler','telegram':'Restart Telegram transport','news_provider':'Refresh News Provider','database':'Reconnect database','event_bus':'Restart Event Bus','market_data':'Restart Market Data polling'}
 def recommend(self,components:tuple[HealthComponent,...])->tuple[RecoveryRecommendation,...]:
  return tuple(RecoveryRecommendation(timestamp=datetime.now(UTC),component_id=x.component_id,action=self._actions.get(x.component_id,'Investigate component'),reason=x.message,priority=x.status) for x in components if x.status in {HealthStatus.WARNING,HealthStatus.CRITICAL,HealthStatus.OFFLINE})
