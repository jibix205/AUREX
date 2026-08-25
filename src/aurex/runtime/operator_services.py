"""Dependency-injected assembly of Telegram operator services."""
from dataclasses import dataclass

from aurex.telegram import OperatorDashboardService, TelegramControlCenter


@dataclass(frozen=True)
class RuntimeOperatorServices:
 dashboards:OperatorDashboardService
 control_center:TelegramControlCenter
class RuntimeOperatorServiceFactory:
 def __init__(self,transport,controls,providers,**services):self.transport,self.controls,self.providers,self.services=transport,controls,providers,services
 def build(self):
  dashboards=OperatorDashboardService(self.providers)
  return RuntimeOperatorServices(dashboards,TelegramControlCenter(self.transport,dashboards,self.controls,**self.services))
