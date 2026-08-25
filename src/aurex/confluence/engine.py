from datetime import UTC, datetime
from time import perf_counter

from aurex.confluence.models import *
from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.market.models import MarketIntelligenceSnapshot
from aurex.news.models import NewsSnapshot
from aurex.observability import MetricsRegistry
from aurex.structure.models import StructureState, TrendState


class MultiTimeframeConfluenceEngine:
 def __init__(self,events:EventBus,knowledge:KnowledgeBaseRepository,metrics:MetricsRegistry)->None:self.events,self.knowledge,self.metrics=events,knowledge,metrics
 async def evaluate(self,structures:dict[str,StructureState],market:MarketIntelligenceSnapshot,correlation_id:str,account_id:str|None=None,news:NewsSnapshot|None=None,support:SupportResistanceObservation|None=None,volatility:float|None=None)->ConfluenceSnapshot:
  started=perf_counter();components=[];trends=[x.trend for x in structures.values()]
  directional=[x for x in trends if x in {TrendState.BULLISH,TrendState.BEARISH}];trend=1.0 if directional and len(set(directional))==1 else .15 if len(set(directional))>1 else .5;components.append(ConfluenceComponent(name='trend',score=trend,explanation='Timeframe trends agree.' if trend==1 else 'Timeframe trends conflict.' if trend<.5 else 'Directional trend is neutral.'))
  conf=sum(x.confidence for x in structures.values())/len(structures) if structures else .3;components.append(ConfluenceComponent(name='structure',score=conf,explanation='Structure confidence aggregated across timeframes.'))
  sup=((support.distance_score+support.agreement_score+support.cluster_strength)/3 if support else .5);components.append(ConfluenceComponent(name='support',score=sup,explanation='Support/resistance observation evaluated.' if support else 'Support/resistance unavailable; neutral score used.'))
  zones=[x.price_zone for x in structures.values()];premium=1.0 if zones and len(set(zones))==1 else .4;components.append(ConfluenceComponent(name='premium',score=premium,explanation='Premium/discount zones align.' if premium==1 else 'Premium/discount zones are mixed.'))
  session=1.0 if market.continuous_market or market.session_open else .2;components.append(ConfluenceComponent(name='session',score=session,explanation='Session is available.' if session==1 else 'Session availability is limited.'))
  ns=.2 if news and not news.news_allowed else 1.0;components.append(ConfluenceComponent(name='news',score=ns,explanation='News blackout context is active.' if ns<1 else 'No news blackout is active.'))
  vol=max(0,min(1,volatility)) if volatility is not None else .5;components.append(ConfluenceComponent(name='volatility',score=vol,explanation='Normalized volatility context evaluated.' if volatility is not None else 'Volatility unavailable; neutral score used.'))
  overall=sum(x.score for x in components)/len(components);rec=ConfluenceRecommendation.CONFLICTED if trend<.5 else ConfluenceRecommendation.STRONG if overall>=.8 else ConfluenceRecommendation.MODERATE if overall>=.6 else ConfluenceRecommendation.WEAK
  ranked=sorted(structures.items(),key=lambda x:x[1].confidence);snapshot=ConfluenceSnapshot(timestamp=datetime.now(UTC),overall_score=overall,trend_score=trend,structure_score=conf,support_score=sup,premium_discount_score=premium,session_score=session,volatility_score=vol,news_score=ns,component_explanations={x.name:x.explanation for x in components},highest_confidence_timeframe=ranked[-1][0] if ranked else None,lowest_confidence_timeframe=ranked[0][0] if ranked else None,recommendation=rec)
  self.knowledge.upsert_knowledge('confluence_snapshot',new_correlation_id(),snapshot.model_dump(mode='json'),snapshot.timestamp,account_id);self.metrics.increment('confluence.snapshots');self.metrics.gauge('confluence.score',overall);self.metrics.increment(f'confluence.{rec}');self.metrics.gauge('confluence.latency_ms',(perf_counter()-started)*1000)
  for x in components:self.metrics.gauge(f'component.{x.name}',x.score)
  for kind in (EventType.CONFLUENCE_UPDATED,EventType.CONFLUENCE_SNAPSHOT_CREATED,{'strong':EventType.CONFLUENCE_STRONG,'moderate':EventType.CONFLUENCE_MODERATE,'weak':EventType.CONFLUENCE_WEAK,'conflicted':EventType.CONFLUENCE_CONFLICTED}[rec]):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=snapshot.timestamp,correlation_id=correlation_id,account_id=account_id,payload={'overall_score':overall,'recommendation':rec}))
  return snapshot
