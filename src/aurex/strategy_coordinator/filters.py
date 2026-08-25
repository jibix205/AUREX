from datetime import UTC, datetime, timedelta


class ProposalFilter:
 def __init__(self,max_age=timedelta(minutes=5)):self.max_age=max_age
 def reason(self,p,seen):
  if not p.symbol or p.direction not in {'BUY','SELL'}:return 'invalid_proposal'
  if p.timestamp and datetime.now(UTC)-p.timestamp>self.max_age:return 'expired_proposal'
  key=(p.strategy_id,p.symbol,p.direction,p.entry_price,p.stop_loss,p.take_profit)
  return 'duplicate_proposal' if key in seen else None
