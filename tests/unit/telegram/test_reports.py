import asyncio
from types import SimpleNamespace
from decimal import Decimal
from aurex.telegram.reports import OperatorReportService
def test_operator_reports_use_public_providers():
 async def run():
  stats=SimpleNamespace(total_trades=2,net_profit=Decimal('1'),win_rate=.5,maximum_drawdown=Decimal('0'));report=SimpleNamespace(statistics=stats);s=OperatorReportService(lambda:asyncio.sleep(0,result=report),lambda:asyncio.sleep(0,result=()),lambda:asyncio.sleep(0,result=()));assert 'Trades: 2' in await s.performance_page();assert 'No trades' in await s.trade_journal_page()
 asyncio.run(run())
