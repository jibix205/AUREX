from datetime import UTC, datetime

from aurex.news_filter.calendar import priority_at_least
from aurex.news_filter.models import NewsDecision, NewsFilterResult


class NewsFilter:
 def __init__(self,provider,configuration,metrics=None):self.provider,self.configuration,self.metrics=provider,configuration,metrics
 def evaluate(self,proposals,now=None):
  now=now or datetime.now(UTC);accepted=[];rejected=[]
  for proposal in proposals:
   event=self._blocking(proposal,now)
   if event:
    remaining=(event.timestamp-now).total_seconds();rejected.append(NewsDecision(proposal=proposal,accepted=False,reason='news_blackout',blocking_event=event,time_remaining_seconds=remaining))
   else:accepted.append(proposal)
  self.metrics and self.metrics.increment('news_rejections',len(rejected))
  return NewsFilterResult(accepted_proposals=tuple(accepted),rejected_decisions=tuple(rejected))
 def _blocking(self,proposal,now):
  if proposal.symbol=='XAUUSDC' and not self.configuration.enable_xau_filtering:return None
  if proposal.symbol=='BTCUSDC' and not self.configuration.enable_btc_filtering:return None
  if proposal.symbol not in {'XAUUSDC','BTCUSDC'}:return None
  for event in self.provider.events():
   if event.currency not in self.configuration.enabled_currencies or not priority_at_least(event.priority,self.configuration.minimum_priority):continue
   if self.configuration.enabled_categories and event.category not in self.configuration.enabled_categories:continue
   if event.timestamp-self.configuration.blackout_before<=now<=event.timestamp+self.configuration.blackout_after:return event
  return None
