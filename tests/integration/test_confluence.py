import asyncio
from datetime import UTC, datetime
from pathlib import Path

from aurex.confluence import *
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot, Timeframe
from aurex.observability import MetricsRegistry
from aurex.structure.models import StructureState, TrendState


def test_trend_agreement_conflict_and_events(tmp_path:Path):
 async def run():
  db=SQLiteDatabase(tmp_path/'c.db');db.migrate();events=[]
  async def cap(e):events.append(str(e.event_type))
  bus=EventBus();bus.subscribe('*',cap);now=datetime.now(UTC);market=MarketIntelligenceSnapshot(symbol='EURUSD',observed_at=now,asset_class='forex',market_available=True,session_open=True,continuous_market=False,health=MarketHealth.HEALTHY,activity=MarketActivity.ACTIVE)
  engine=MultiTimeframeConfluenceEngine(bus,KnowledgeBaseRepository(db),MetricsRegistry());s={'H4':StructureState(symbol='EURUSD',timeframe=Timeframe.H4,updated_at=now,trend=TrendState.BULLISH,confidence=.9,price_zone='discount'),'M15':StructureState(symbol='EURUSD',timeframe=Timeframe.M15,updated_at=now,trend=TrendState.BULLISH,confidence=.8,price_zone='discount')}
  out=await engine.evaluate(s,market,'c',support=SupportResistanceObservation(distance_score=.8,agreement_score=.8,cluster_strength=.8),volatility=.8);assert out.trend_score==1 and out.recommendation in {ConfluenceRecommendation.STRONG,ConfluenceRecommendation.MODERATE};assert 'confluence.updated' in events
  s['M15']=s['M15'].model_copy(update={'trend':TrendState.BEARISH});assert (await engine.evaluate(s,market,'c')).recommendation is ConfluenceRecommendation.CONFLICTED
 asyncio.run(run())
