"""Production operator factory; all services are injected and remain public-boundary only."""
from aurex.runtime.operator_services import RuntimeOperatorServiceFactory
from aurex.telegram.charts import ChartPageService
from aurex.telegram.dashboard_providers import (
 CallableDashboardProvider,
 RiskDashboardProvider,
 StrategyDashboardProvider,
 SymbolDashboardProvider,
)
from aurex.telegram.faq import FAQPageService


class ProductionOperatorFactory:
 def __init__(self,transport,controls,providers,strategies,profile,symbols,risk,notifications,navigation,authorizer,conversations,wizard):
  self.transport,self.controls,self.providers=transport,controls,providers
  self.services={'strategies':strategies,'profile':profile,'symbols':symbols,'risk':risk,'notifications':notifications,'navigation':navigation,'authorizer':authorizer,'conversations':conversations,'wizard':wizard}
 @classmethod
 def from_services(cls,transport,controls,runtime_status,broker_status,scheduler_status,health,recovery,strategies,symbols,risk,notifications,reports,navigation,authorizer,conversations,wizard):
  providers={'runtime':CallableDashboardProvider(runtime_status),'broker':CallableDashboardProvider(broker_status),'mt5':CallableDashboardProvider(broker_status),'scheduler':CallableDashboardProvider(scheduler_status),'health':health,'recovery':recovery,'strategies':StrategyDashboardProvider(strategies),'symbols':SymbolDashboardProvider(symbols),'risk':RiskDashboardProvider(risk),'notifications':notifications,'reports':reports,'charts':ChartPageService(),'faq':FAQPageService()}
  return cls(transport,controls,providers,strategies,risk,symbols,risk,notifications,navigation,authorizer,conversations,wizard)
 def build(self):return RuntimeOperatorServiceFactory(self.transport,self.controls,self.providers,**self.services).build()
