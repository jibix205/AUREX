from decimal import Decimal
from math import sqrt
class IndicatorCalculator:
 @staticmethod
 def sma(values,n):return sum(values[-n:],Decimal('0'))/Decimal(n) if len(values)>=n else None
 @staticmethod
 def ema(values,n):
  if len(values)<n:return None
  value=sum(values[:n],Decimal('0'))/Decimal(n);k=Decimal(2)/Decimal(n+1)
  for x in values[n:]:value=x*k+value*(1-k)
  return value
 @staticmethod
 def atr(candles,n):
  if len(candles)<n+1:return None
  trs=[max(c.high-c.low,abs(c.high-p.close),abs(c.low-p.close)) for p,c in zip(candles[-n-1:-1],candles[-n:])]
  return sum(trs,Decimal('0'))/Decimal(n)
 @staticmethod
 def rsi(values,n):
  if len(values)<n+1:return None
  changes=[values[i]-values[i-1] for i in range(-n,0)];gain=sum((max(x,Decimal('0')) for x in changes),Decimal('0'))/Decimal(n);loss=-sum((min(x,Decimal('0')) for x in changes),Decimal('0'))/Decimal(n)
  return Decimal(100) if loss==0 else Decimal(100)-(Decimal(100)/(Decimal(1)+gain/loss))
 @staticmethod
 def highest(values,n):return max(values[-n:]) if len(values)>=n else None
 @staticmethod
 def lowest(values,n):return min(values[-n:]) if len(values)>=n else None
 @staticmethod
 def average_volume(candles,n):return sum((c.volume for c in candles[-n:]),Decimal('0'))/Decimal(n) if len(candles)>=n else None
