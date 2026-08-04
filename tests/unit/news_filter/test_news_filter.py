from datetime import UTC,datetime,timedelta
from aurex.core.contracts.strategy import TradeProposal
from aurex.news_filter import *
def p(symbol='XAUUSDC'):return TradeProposal(strategy_id='x',symbol=symbol,direction='BUY',rationale='x',confidence_hint=.5)
def test_news_filter_blocks_high_usd_xau_allows_btc_default():
 now=datetime.now(UTC);event=NewsEvent(event_id='n',timestamp=now,currency='USD',priority=NewsPriority.HIGH,category=NewsCategory.CPI,title='CPI');f=NewsFilter(InMemoryNewsCalendarProvider((event,)),NewsFilterConfiguration());r=f.evaluate((p(),p('BTCUSDC')),now);assert len(r.accepted_proposals)==1 and r.accepted_proposals[0].symbol=='BTCUSDC' and len(r.rejected_decisions)==1
def test_news_metrics_optional_injection():
 class M:
  def __init__(self):self.v=0
  def increment(self,n,x=1):self.v+=x
 now=datetime.now(UTC);e=NewsEvent(event_id='x',timestamp=now,currency='USD',priority=NewsPriority.HIGH,category=NewsCategory.CPI,title='x');m=M();NewsFilter(InMemoryNewsCalendarProvider((e,)),NewsFilterConfiguration(),m).evaluate((p(),),now);assert m.v==1
