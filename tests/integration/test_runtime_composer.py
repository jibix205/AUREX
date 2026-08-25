import asyncio

from aurex.runtime import RuntimeComposer, RuntimeServiceRegistry
from aurex.runtime.models import ServiceRegistration


class Scheduler:
 def __init__(self):self.jobs=[]
 async def register(self,j,h):self.jobs.append(j)
def test_composer_registers_injected_public_handlers():
 async def run():
  r=RuntimeServiceRegistry();r.register(ServiceRegistration(service_id='health',service_name='Health',interval_seconds=5,metadata={'category':'health_monitor'}));s=Scheduler()
  async def handler():pass
  await RuntimeComposer(r,s,{'health':handler}).register_schedules();assert s.jobs[0].job_id=='health'
 asyncio.run(run())
