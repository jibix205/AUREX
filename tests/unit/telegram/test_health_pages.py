import asyncio
from types import SimpleNamespace

from aurex.telegram.health_pages import HealthDashboardProvider, RecoveryDashboardProvider


async def health():return SimpleNamespace(overall_status='healthy',components=(SimpleNamespace(component_name='Broker',status='healthy'),),active_alerts=())
def test_health_and_recovery_public_providers():
 async def run():
  h=await HealthDashboardProvider(health).snapshot();r=await RecoveryDashboardProvider(lambda:asyncio.sleep(0,result=()),lambda:asyncio.sleep(0,result=())).snapshot();assert h.overall=='healthy' and not r.recommendations
 asyncio.run(run())
