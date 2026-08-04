from datetime import UTC,datetime,timedelta
from decimal import Decimal
from aurex.paper_validation import PaperTrade
from aurex.strategy_performance import *
def o(i,p,s='a',symbol='X'):
 n=datetime.now(UTC);return TradeOutcome(trade=PaperTrade(trade_id=i,symbol=symbol,strategy_id=s,opened_at=n,closed_at=n+timedelta(minutes=1),entry=Decimal('1'),exit=Decimal('2'),volume=Decimal('1'),profit=Decimal(p),rr=Decimal('2'),outcome='closed'),execution_mode='paper',timeframe='M1',confidence=.7)
def test_repository_statistics_ranking_and_replay():
 r=StrategyPerformanceRepository();r.record_trade(o('1','10'));r.record_trade(o('2','-5'));r.record_trade(o('3','20','b','BTC'));assert r.strategy_snapshot('a').winning_trades==1 and r.top_strategies()[0]=='b';assert StrategyPerformanceService(r).historical_snapshot().performances
