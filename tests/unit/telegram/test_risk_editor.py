from decimal import Decimal
from types import SimpleNamespace

from aurex.risk import RiskPolicy
from aurex.telegram.risk_editor import TelegramRiskProfileEditor


class E:
 current_profile=SimpleNamespace(risk_policy=RiskPolicy())
 def update(self,x):self.current_profile=SimpleNamespace(**{**self.current_profile.__dict__,**x});return self.current_profile
def test_risk_editor_validates_and_updates_profile():
 e=E();p=TelegramRiskProfileEditor(e).update({'risk_per_trade_percent':Decimal(2)});assert p.risk_policy.risk_per_trade_percent==2
