def resolve(scores,max_per_symbol):
 by={}
 for score in scores:by.setdefault(score.proposal.symbol,[]).append(score)
 accepted=[];rejected=[]
 for symbol,items in by.items():
  ordered=sorted(items,key=lambda x:(-x.score,x.proposal.strategy_id))
  accepted.extend(ordered[:max_per_symbol]);rejected.extend(ordered[max_per_symbol:])
 return accepted,rejected
