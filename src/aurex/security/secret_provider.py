from typing import Protocol


class SecretProvider(Protocol):
 def get_secret(self,name:str)->str|None:...
 def has_secret(self,name:str)->bool:...
class SecretProviderAdapter:
 def __init__(self,provider):self.provider=provider
 def get_secret(self,name):return self.provider.retrieve(name)
 def has_secret(self,name):return self.get_secret(name) is not None
