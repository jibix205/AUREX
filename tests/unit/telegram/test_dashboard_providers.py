import asyncio

from aurex.telegram.dashboard_providers import CallableDashboardProvider


def test_callable_dashboard_provider_supports_async_source():
 async def run():
  p=CallableDashboardProvider(lambda:asyncio.sleep(0,result={'status':'ok'}));assert (await p.snapshot())['status']=='ok'
 asyncio.run(run())
