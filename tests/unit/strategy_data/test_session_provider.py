from datetime import UTC, datetime

from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot
from aurex.strategy_data import SessionCalendar


def status(continuous=False,open=True):return MarketIntelligenceSnapshot(symbol='XAUUSDC',observed_at=datetime.now(UTC),asset_class='metal',market_available=True,session_open=open,continuous_market=continuous,health=MarketHealth.HEALTHY,activity=MarketActivity.ACTIVE)
def test_london_dst_overlap_rollover_and_continuous():
 c=SessionCalendar();l=c.snapshot('XAUUSDC',status(),datetime(2026,7,1,13,tzinfo=UTC));assert l.london_open and l.new_york_open and l.london_new_york_overlap
 closed=c.snapshot('XAUUSDC',status(),datetime(2026,7,4,13,tzinfo=UTC));assert not closed.london_open
 crypto=c.snapshot('BTCUSDC',status(True),datetime(2026,7,4,13,tzinfo=UTC));assert crypto.continuous_market and crypto.broker_session_open
 roll=c.snapshot('XAUUSDC',status(),datetime(2026,7,1,22,2,tzinfo=UTC));assert roll.rollover_active
