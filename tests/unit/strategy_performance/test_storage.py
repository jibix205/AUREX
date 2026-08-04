from datetime import UTC,datetime
from decimal import Decimal
from aurex.paper_validation import PaperTrade
from aurex.strategy_performance import TradeOutcome,StrategyPerformanceRepository
from aurex.strategy_performance.storage import JsonlStrategyPerformanceStorage
def test_storage_replay_and_repository_dedup(tmp_path):
 o=TradeOutcome(trade=PaperTrade(trade_id='x',symbol='X',strategy_id='s',opened_at=datetime.now(UTC),closed_at=datetime.now(UTC),entry=Decimal('1'),exit=Decimal('2'),volume=Decimal('1'),profit=Decimal('1')),execution_mode='paper',timeframe='M1');st=JsonlStrategyPerformanceStorage(tmp_path/'outcomes.jsonl');r=StrategyPerformanceRepository(st);r.record_trade(o);r.record_trade(o);assert len(StrategyPerformanceRepository(st).strategy_history('s'))==1
