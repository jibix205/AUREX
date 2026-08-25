"""Validated risk policy editing through RuntimeProfileService."""
from aurex.risk import RiskPolicy


class TelegramRiskProfileEditor:
 def __init__(self,profile_editor):self.profile_editor=profile_editor
 def view(self):
  policy=self.profile_editor.current_profile.risk_policy
  return policy.model_dump(mode='json')
 def update(self,changes):
  current=self.profile_editor.current_profile.risk_policy
  policy=RiskPolicy.model_validate({**current.model_dump(mode='json'),**changes})
  return self.profile_editor.update({'risk_policy':policy})
