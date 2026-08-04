import asyncio
from decimal import Decimal
from aurex.execution.policy import PaperExecutionAdapter
from aurex.execution.models import ExecutionRequest,OrderType
from tests.unit.risk.test_sizing import request as risk_request

def test_paper_policy_never_calls_broker_and_simulates_fill():
 async def run():
  # Policy accepts any request-like object with normalized request fields.
  class R: request_id='x';requested_price=None;proposal=type('P',(),{'entry_price':1.2})();risk_decision=type('D',(),{'approved_lot_size':Decimal('.1')})()
  policy=PaperExecutionAdapter();out=await policy.submit(R());assert out['accepted'] and policy.submissions==['x']
 asyncio.run(run())
