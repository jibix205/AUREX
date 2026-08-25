from datetime import UTC, datetime
from time import perf_counter

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry
from aurex.telegram.authorization import Authorizer
from aurex.telegram.dispatcher import CommandDispatcher
from aurex.telegram.models import CommandResult, TelegramCommand, TelegramResponse


class TelegramControlEngine:
 def __init__(self,authorizer:Authorizer,dispatcher:CommandDispatcher,events:EventBus,knowledge:KnowledgeBaseRepository,metrics:MetricsRegistry)->None:self.authorizer,self.dispatcher,self.events,self.knowledge,self.metrics=authorizer,dispatcher,events,knowledge,metrics
 async def handle(self,command:TelegramCommand)->CommandResult:
  started=perf_counter();await self._event(EventType.TELEGRAM_COMMAND_RECEIVED,command,{})
  allowed=self.authorizer.allowed(command.user,command.command)
  response=TelegramResponse(success=False,message='Unauthorized.') if not allowed else self.dispatcher.dispatch(command)
  kind=EventType.TELEGRAM_AUTHORIZATION_FAILED if not allowed else EventType.TELEGRAM_COMMAND_COMPLETED if response.success else EventType.TELEGRAM_COMMAND_FAILED
  result=CommandResult(timestamp=datetime.now(UTC),command=command,response=response,authorized=allowed)
  self.knowledge.upsert_knowledge('telegram_history',new_correlation_id(),result.model_dump(mode='json'),result.timestamp,None,command.correlation_id)
  self.metrics.increment('telegram.commands');self.metrics.increment('telegram.success' if response.success else 'telegram.failure');self.metrics.increment('telegram.authorization_failure' if not allowed else 'telegram.authorized');self.metrics.gauge('telegram.latency_ms',(perf_counter()-started)*1000)
  await self._event(kind,command,{'success':response.success});return result
 async def _event(self,kind,command,payload):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=datetime.now(UTC),correlation_id=command.correlation_id,payload={'user_id':command.user.user_id,'command':command.command,**payload}))
"""Legacy command engine retained for public import compatibility only."""
