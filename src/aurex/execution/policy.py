"""Execution mode policies; policies preserve ExecutionEngine validation and event flow."""
from decimal import Decimal
from typing import Protocol

from aurex.execution.models import ExecutionRequest


def _is_live_runtime_mode(mode: str) -> bool:
 return str(mode).strip().lower() in {"live", "production"}


class ExecutionPolicy(Protocol):
 async def submit(self, request: ExecutionRequest) -> dict[str, object]: ...
class BrokerExecutionPolicy:
 def __init__(self,broker):self.broker=broker
 async def submit(self,request):return await self.broker.place_order(request)
class PaperExecutionAdapter:
 """Simulates broker acceptance without calling BrokerAdapter.place_order."""
 def __init__(self,events=None):self.submissions=[];self.events=events
 async def submit(self,request):
  price=Decimal(str(request.requested_price or request.proposal.entry_price or 0))
  if price<=0:return {'accepted':False,'message':'Normalized market/entry price unavailable.'}
  self.submissions.append(request.request_id)
  return {'accepted':True,'order_id':f'paper-order-{request.request_id}','position_id':f'paper-position-{request.request_id}','fill_price':str(price),'filled_volume':str(request.risk_decision.approved_lot_size),'message':'Paper execution simulated.'}
 async def publish_terminal_outcome(self, outcome, correlation_id: str) -> None:
  """Publish immutable terminal paper outcome; lifecycle owns when this is called."""
  if self.events is None:return
  from datetime import UTC, datetime

  from aurex.core.events import DomainEvent
  from aurex.core.utilities.identifiers import new_correlation_id
  await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type='paper.trade.closed',occurred_at=datetime.now(UTC),correlation_id=correlation_id,payload={'outcome':outcome.model_dump(mode='json')}))
class DemoExecutionAdapter:
 def __init__(self,broker,account_validator):self.broker,self.account_validator=broker,account_validator
 async def submit(self,request):
  if not await self.account_validator(request.account_id):return {'accepted':False,'message':'Demo mode requires authenticated demo account.'}
  return await self.broker.place_order(request)
class LiveExecutionAdapter:
 def __init__(self,broker,readiness,operator_confirmation):self.broker,self.readiness,self.operator_confirmation=broker,readiness,operator_confirmation
 async def submit(self,request):
  if not await self.readiness() or not await self.operator_confirmation():return {'accepted':False,'message':'Live execution requires readiness and operator confirmation.'}
  return await self.broker.place_order(request)


class RuntimeModeExecutionPolicy:
 """Select paper, demo, or live policy for every submission from current runtime state."""
 def __init__(self,profile_provider,paper,demo,live,account_type_provider):
  self.profile_provider,self.paper,self.demo,self.live,self.account_type_provider=profile_provider,paper,demo,live,account_type_provider
 async def submit(self,request):
  profile=self.profile_provider();mode=str(profile.runtime_mode)
  if mode=='paper':return await self.paper.submit(request)
  account_type=str(await self.account_type_provider()).lower()
  if mode=='demo':
   if account_type not in {'demo','contest'}:return {'accepted':False,'message':'Demo mode cannot submit to a real account.'}
   return await self.demo.submit(request)
  if _is_live_runtime_mode(mode):
   if account_type!='live':return {'accepted':False,'message':'Live mode requires a broker-reported real account.'}
   return await self.live.submit(request)
  return {'accepted':False,'message':'Unsupported runtime execution mode.'}
