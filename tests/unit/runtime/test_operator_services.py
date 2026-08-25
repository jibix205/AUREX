import asyncio

from aurex.runtime.operator_services import RuntimeOperatorServiceFactory


class T:
 async def answer_callback(self,x):pass
 async def send_message(self,*x):pass
class C:pass
class P:
 async def snapshot(self):return {'state':'ready'}
def test_operator_factory_builds_public_dashboard_and_control_center():
 o=RuntimeOperatorServiceFactory(T(),C(),{'runtime':P()}).build();assert 'ready' in asyncio.run(o.dashboards.page('runtime')).render()
