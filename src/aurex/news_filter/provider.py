from typing import Protocol


class NewsCalendarProvider(Protocol):
 def events(self): ...
class InMemoryNewsCalendarProvider:
 def __init__(self,events=()):self._events=tuple(events)
 def events(self):return self._events
