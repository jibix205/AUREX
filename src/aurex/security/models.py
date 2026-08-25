from pydantic import BaseModel, ConfigDict


class SecretReference(BaseModel): model_config=ConfigDict(frozen=True);name:str;purpose:str=''
