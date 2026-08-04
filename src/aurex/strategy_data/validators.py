class SpreadValidator:
 def __init__(self,limits=None):self.limits=limits or {'XAUUSDC':300,'BTCUSDC':1500}
 def allowed(self,symbol,spread,point):return spread is not None and point is not None and spread/point<=self.limits.get(symbol,float('inf'))
class SessionValidator:
 def allowed(self,symbol,status):
  return bool(status and (status.continuous_market or status.session_open))
