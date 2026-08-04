from datetime import UTC,datetime,timedelta
from decimal import Decimal
from aurex.paper_validation import *
def t(i,p,s='XAUUSDC'):
 now=datetime.now(UTC);return PaperTrade(trade_id=i,symbol=s,strategy_id='ema',opened_at=now,closed_at=now+timedelta(minutes=1),entry=Decimal('1'),exit=Decimal('2'),volume=Decimal('1'),profit=Decimal(p),rr=Decimal('2'),outcome='closed')
def test_paper_statistics_and_symbols_are_deterministic():
 r=PaperTradingValidationService().report((t('1','10'),t('2','-5','BTCUSDC'),t('3','0')));assert r.statistics.trades==3 and r.statistics.wins==1 and len(r.by_symbol)==2
