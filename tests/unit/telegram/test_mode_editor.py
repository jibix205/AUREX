import asyncio
from types import SimpleNamespace

from aurex.telegram.mode_editor import RuntimeModeEditor


class E:
 def update(self,x):self.value=x;return x
class R:
 async def validate(self):return SimpleNamespace(pipeline_allowed=True)
def test_mode_editor_requires_live_confirmation_and_readiness():
 async def run():
  e=E();m=RuntimeModeEditor(e,R());assert m.select('u','paper')['runtime_mode']=='paper';assert m.select('u','live') is None;assert (await m.confirm_live('u'))['runtime_mode']=='live'
 asyncio.run(run())
