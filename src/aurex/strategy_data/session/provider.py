from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from aurex.strategy_data.session.models import StrategySessionSnapshot


class SessionCalendar:
 def __init__(self,server_timezone='UTC',sessions=None,rollover_utc=time(22,0)):
  self.server_timezone=ZoneInfo(server_timezone);self.sessions=sessions or {'london':('Europe/London',time(8),time(17)),'new_york':('America/New_York',time(8),time(17)),'asia':('Asia/Tokyo',time(9),time(18))};self.rollover=rollover_utc
 def _open(self,name,utc):
  zone,start,end=self.sessions[name];local=utc.astimezone(ZoneInfo(zone));return start<=local.timetz().replace(tzinfo=None)<end and local.weekday()<5
 def snapshot(self,symbol,status,utc_time=None):
  utc=utc_time or datetime.now(UTC);continuous=bool(status and status.continuous_market);broker=bool(status and (status.session_open or continuous));london=self._open('london',utc) if not continuous else True;ny=self._open('new_york',utc) if not continuous else True;asia=self._open('asia',utc) if not continuous else True;roll=utc.time().replace(tzinfo=None)>=self.rollover and utc.time().replace(tzinfo=None)<time(22,5)
  return StrategySessionSnapshot(symbol=symbol,broker_session_open=broker,continuous_market=continuous,london_open=london,new_york_open=ny,asia_open=asia,london_new_york_overlap=london and ny,rollover_active=roll,timezone=str(self.server_timezone),server_time=utc.astimezone(self.server_timezone),utc_time=utc,observed_at=utc)
class StrategySessionProvider:
 def __init__(self,market_status,calendar):self.market_status,self.calendar=market_status,calendar
 def session_snapshot(self,symbol):return self.calendar.snapshot(symbol,self.market_status(symbol))
