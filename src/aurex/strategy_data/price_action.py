from decimal import Decimal

from aurex.strategy_data.models import PriceActionAnalysis


class PriceActionAnalyzer:
 def analyze(self,candles,structure=None):
  if len(candles)<3:return PriceActionAnalysis(trend='unknown')
  last,prev=candles[-1],candles[-2];high=max(c.high for c in candles);low=min(c.low for c in candles);eq=(high+low)/Decimal(2)
  trend=getattr(structure,'trend','neutral');bos=last.close>prev.high or last.close<prev.low;fvg=(candles[-3].high,last.low) if candles[-3].high<last.low else (last.high,candles[-3].low) if last.high<candles[-3].low else None
  return PriceActionAnalysis(trend=str(trend),bos=bos,choch=bool(structure and str(trend)=='transition'),impulse=abs(last.close-last.open)>abs(prev.close-prev.open),pullback=last.low<prev.low and last.close>last.open,liquidity_sweep=last.high>prev.high and last.close<prev.high,equal_highs=abs(last.high-prev.high)<=Decimal('0.0001'),equal_lows=abs(last.low-prev.low)<=Decimal('0.0001'),breakout=last.close>prev.high or last.close<prev.low,range_bound=high-low<=abs(prev.close-prev.open)*Decimal(4),support=low,resistance=high,premium_discount='premium' if last.close>eq else 'discount',order_block=(prev.low,prev.high) if prev.close<prev.open else None,fair_value_gap=fvg)
