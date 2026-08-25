import asyncio

from aurex.telegram.pages import OperatorDashboardService


class P:
 async def snapshot(self):return {'status':'running','health':'healthy'}
def test_dashboard_pages_use_injected_provider_or_not_configured():
 async def run():
  s=OperatorDashboardService({'runtime':P()});assert 'running' in (await s.page('runtime')).render();assert 'Not Configured' in (await s.page('risk')).render()
 asyncio.run(run())
