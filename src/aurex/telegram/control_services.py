"""Public-interface control services for Telegram handlers."""
class RuntimeControlService:
 def __init__(self,lifecycle,scheduler):self.lifecycle,self.scheduler=lifecycle,scheduler
 async def start(self):await self.lifecycle.startup()
 async def pause(self):await self.scheduler.pause()
 async def resume(self):await self.scheduler.resume()
 async def restart(self):await self.lifecycle.restart()
 async def stop(self):await self.lifecycle.shutdown()
