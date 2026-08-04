"""Validated runtime profile editing with no credential fields."""
from pathlib import Path

from aurex.runtime.profile import RuntimeProfileConfiguration


FORBIDDEN_PROFILE_KEYS = ("password", "token", "secret", "credential", "chat_id", "account_number")


class RuntimeProfileService:
 def __init__(self,store):self.store=store
 def update(self,current:RuntimeProfileConfiguration, changes:dict):
  self._reject_secret_fields(changes)
  candidate=RuntimeProfileConfiguration.model_validate({**current.model_dump(mode='json'),**changes})
  self.store.save(candidate);return candidate
 def preview(self,current:RuntimeProfileConfiguration, changes:dict):
  self._reject_secret_fields(changes)
  return RuntimeProfileConfiguration.model_validate({**current.model_dump(mode='json'),**changes})
 def validate(self,payload:dict):
  self._reject_secret_fields(payload)
  return RuntimeProfileConfiguration.model_validate(payload)
 def export_profile(self,profile:RuntimeProfileConfiguration)->dict:
  payload=profile.model_dump(mode='json')
  self._reject_secret_fields(payload)
  return payload
 def import_profile(self,payload:dict):
  profile=self.validate(payload);self.store.save(profile);return profile
 def history(self):
  return self.store.history() if hasattr(self.store,'history') else ()
 def rollback(self,version_id:str):
  if not hasattr(self.store,'rollback'):raise RuntimeError('Profile store does not support rollback.')
  return self.store.rollback(version_id)
 def audit_history(self):
  return self.store.audit_history() if hasattr(self.store,'audit_history') else ()
 @staticmethod
 def _reject_secret_fields(payload):
  def walk(prefix,value):
   if isinstance(value,dict):
    for key,item in value.items():
     lowered=str(key).lower()
     if any(word in lowered for word in FORBIDDEN_PROFILE_KEYS) and item not in (None,'',(),[],{}):
      raise ValueError(f'Secret-like field is not allowed in runtime profile: {prefix + str(key)}')
     walk(prefix+str(key)+'.',item)
   elif isinstance(value,(list,tuple)):
    for index,item in enumerate(value):walk(f'{prefix}{index}.',item)
  walk('',payload)
