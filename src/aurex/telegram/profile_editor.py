"""Validated profile edits delegated to RuntimeProfileService only."""
class TelegramProfileEditor:
 def __init__(self,profile_service,current_profile):self.profile_service,self.current_profile=profile_service,current_profile
 def update(self,changes):self.current_profile=self.profile_service.update(self.current_profile,changes);return self.current_profile
 def summary(self):return self.current_profile.model_dump(mode='json')
