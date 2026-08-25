from collections.abc import Callable

from aurex.telegram.models import TelegramCommand, TelegramResponse


class CommandDispatcher:
 def __init__(self):self._handlers:dict[str,Callable[[TelegramCommand],TelegramResponse]]={}
 def register(self,command:str,handler:Callable[[TelegramCommand],TelegramResponse])->None:self._handlers[command]=handler
 def dispatch(self,command:TelegramCommand)->TelegramResponse:return self._handlers.get(command.command,lambda _:TelegramResponse(success=False,message='Unsupported command.'))(command)
"""Legacy dispatcher retained for public import compatibility only."""
