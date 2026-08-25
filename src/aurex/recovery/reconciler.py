from datetime import UTC, datetime

from aurex.recovery.models import ReconciliationReport


class RecoveryReconciler:
 async def reconcile(self,adapter,position_manager,account_id:str)->ReconciliationReport:
  broker_positions=await adapter.positions(account_id);broker_orders=await adapter.orders(account_id)
  local_positions={x.position_id for x in position_manager.positions(account_id)};local_orders={x.order_id for x in position_manager.orders(account_id)}
  remote_positions={str(x.get('position_id') or x.get('ticket')) for x in broker_positions};remote_orders={str(x.get('order_id') or x.get('ticket')) for x in broker_orders}
  return ReconciliationReport(timestamp=datetime.now(UTC),account_id=account_id,missing_positions=tuple(sorted(local_positions-remote_positions)),unexpected_positions=tuple(sorted(remote_positions-local_positions)),missing_orders=tuple(sorted(local_orders-remote_orders)),unexpected_orders=tuple(sorted(remote_orders-local_orders)))
