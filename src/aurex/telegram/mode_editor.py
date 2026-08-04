"""Runtime mode selection with explicit live confirmation and readiness gate."""
class RuntimeModeEditor:
 def __init__(self,profile_editor,readiness):self.profile_editor,self.readiness=profile_editor,readiness;self._pending_live=set()
 def select(self,user_id,mode):
  if mode not in {'paper','demo','live'}:raise ValueError('Unsupported runtime mode.')
  if mode=='live':self._pending_live.add(user_id);return None
  return self.profile_editor.update({'runtime_mode':mode})
 async def confirm_live(self,user_id):
  if user_id not in self._pending_live:raise ValueError('Live confirmation was not requested.')
  report=await self.readiness.validate()
  if not report.pipeline_allowed:raise RuntimeError('Runtime readiness has not passed.')
  self._pending_live.remove(user_id);return self.profile_editor.update({'runtime_mode':'live'})
 def cancel_live(self,user_id):self._pending_live.discard(user_id)
