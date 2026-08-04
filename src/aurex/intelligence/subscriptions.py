class DuplicateSubscriptionGuard:
 def __init__(self):self._keys=set()
 def register(self,event_type,subscriber):
  key=(event_type,getattr(subscriber,'__qualname__',repr(subscriber)))
  if key in self._keys:return False
  self._keys.add(key);return True
