from datetime import UTC, datetime
from time import perf_counter

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.news.models import *
from aurex.news.provider import NewsProvider
from aurex.observability import MetricsRegistry


class NewsIntelligenceEngine:
 def __init__(self,provider:NewsProvider,events:EventBus,knowledge:KnowledgeBaseRepository,metrics:MetricsRegistry,policy:NewsPolicy)->None:self.provider,self.events,self.knowledge,self.metrics,self.policy=provider,events,knowledge,metrics,policy;self._blackout=False
 async def refresh(self,account_id:str|None=None)->NewsSnapshot:
  started=perf_counter()
  try:await self.provider.refresh();health=self.provider.health()
  except Exception:health=ProviderHealth.FAILED
  now=datetime.now(UTC);snapshot=self.snapshot(now,health)
  self.knowledge.upsert_knowledge('news_snapshot',new_correlation_id(),snapshot.model_dump(mode='json'),now,account_id)
  self.metrics.increment('news.refresh_count');self.metrics.gauge('news.refresh_latency_ms',(perf_counter()-started)*1000);self.metrics.gauge('news.events_total',len(self.provider.events()));self.metrics.gauge('news.events_upcoming',len(snapshot.upcoming));self.metrics.gauge('news.events_active',len(snapshot.active));self.metrics.gauge('news.blackout_active',1 if not snapshot.news_allowed else 0)
  await self._event(EventType.NEWS_UPDATED,account_id,{'provider':self.provider.provider_name});await self._event(EventType.NEWS_SNAPSHOT_CREATED,account_id,{'allowed':snapshot.news_allowed})
  health_event={ProviderHealth.HEALTHY:EventType.NEWS_PROVIDER_HEALTHY,ProviderHealth.STALE:EventType.NEWS_PROVIDER_STALE}.get(health,EventType.NEWS_PROVIDER_FAILED);await self._event(health_event,account_id,{'health':health})
  if self._blackout!= (not snapshot.news_allowed):await self._event(EventType.NEWS_BLACKOUT_STARTED if not snapshot.news_allowed else EventType.NEWS_BLACKOUT_ENDED,account_id,{'reason':snapshot.reason})
  self._blackout=not snapshot.news_allowed;return snapshot
 def snapshot(self,now:datetime,health:ProviderHealth|None=None)->NewsSnapshot:
  events=tuple(sorted((self._mapped(x) for x in self.provider.events()),key=lambda x:x.timestamp));relevant=tuple(x for x in events if self._rank(x.impact)>=self._rank(self.policy.minimum_impact) and x.status not in {EventStatus.CANCELLED,EventStatus.COMPLETED})
  active=tuple(x for x in relevant if x.timestamp-self.policy.before<=now<=x.timestamp+self.policy.after);upcoming=tuple(x for x in relevant if x.timestamp>now);symbols=tuple(sorted({s for x in active for s in x.affected_symbols}));curr=tuple(sorted({x.currency for x in active}));highest=max((x.impact for x in active),key=self._rank,default=None);next_event=upcoming[0] if upcoming else None
  return NewsSnapshot(now=now,upcoming=upcoming,active=active,highest_impact=highest,affected_currencies=curr,affected_symbols=symbols,news_allowed=not bool(active),reason='news_blackout' if active else 'no_active_blackout',time_until_next=(next_event.timestamp-now).total_seconds() if next_event else None,provider_health=health or self.provider.health(),snapshot_at=now)
 def _mapped(self,event:NewsEvent)->NewsEvent:return event.model_copy(update={'affected_symbols':event.affected_symbols or self.policy.currency_symbols.get(event.currency,())})
 @staticmethod
 def _rank(value:Impact)->int:return list(Impact).index(value)
 async def _event(self,kind,account,payload):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=datetime.now(UTC),correlation_id=new_correlation_id(),account_id=account,payload=payload))
