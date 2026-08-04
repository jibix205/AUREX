"""Telegram-safe profile lifecycle facade using public RuntimeProfileService."""


class TelegramProfileLifecycleService:
 def __init__(self,profile_service,current_profile_provider):self.profile_service,self.current_profile_provider=profile_service,current_profile_provider
 def preview(self,changes):
  return self.profile_service.preview(self.current_profile_provider(),changes)
 def save(self,changes):
  return self.profile_service.update(self.current_profile_provider(),changes)
 def history(self):
  return self.profile_service.history()
 def rollback(self,version_id):
  return self.profile_service.rollback(version_id)
 def export(self):
  return self.profile_service.export_profile(self.current_profile_provider())
 def import_profile(self,payload):
  return self.profile_service.import_profile(payload)
 def audit(self):
  return self.profile_service.audit_history()
