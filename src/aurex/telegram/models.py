from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum): ADMIN='admin';OPERATOR='operator';READ_ONLY='read_only';UNKNOWN='unknown'
class TelegramUser(BaseModel): model_config=ConfigDict(frozen=True);user_id:str;username:str|None=None;role:Role=Role.UNKNOWN
class TelegramCommand(BaseModel): model_config=ConfigDict(frozen=True);command:str;user:TelegramUser;received_at:datetime;correlation_id:str;arguments:tuple[str,...]=()
class TelegramResponse(BaseModel): model_config=ConfigDict(frozen=True);success:bool;message:str;data:dict[str,object]=Field(default_factory=dict)
class TelegramNotification(BaseModel): model_config=ConfigDict(frozen=True);message:str;created_at:datetime;severity:str='info'
class TelegramSession(BaseModel): model_config=ConfigDict(frozen=True);user_id:str;started_at:datetime
class AuthorizationPolicy(BaseModel): model_config=ConfigDict(frozen=True);admins:tuple[str,...]=();operators:tuple[str,...]=();read_only:tuple[str,...]=()
class CommandResult(BaseModel): model_config=ConfigDict(frozen=True);timestamp:datetime;command:TelegramCommand;response:TelegramResponse;authorized:bool
