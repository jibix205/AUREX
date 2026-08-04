"""Read-only operator report pages through injected public report providers."""
class OperatorReportService:
 def __init__(self,performance,trade_journal,risk_journal,report_bundle=None,deliver=None):self.performance,self.trade_journal,self.risk_journal,self.report_bundle,self.deliver=performance,trade_journal,risk_journal,report_bundle,deliver
 async def performance_page(self):
  report=await self.performance();return 'Performance Unavailable' if report is None else '\n'.join((f'Trades: {report.statistics.total_trades}',f'Net Profit: {report.statistics.net_profit}',f'Win Rate: {report.statistics.win_rate:.2%}',f'Max Drawdown: {report.statistics.maximum_drawdown}'))
 async def trade_journal_page(self):
  items=await self.trade_journal();return 'Trade Journal\n'+('\n'.join(str(x) for x in items) if items else 'No trades recorded.')
 async def risk_journal_page(self):
  items=await self.risk_journal();return 'Risk Journal\n'+('\n'.join(str(x) for x in items) if items else 'No risk decisions recorded.')
 async def bundle_page(self):
  if self.report_bundle is None:return await self.performance_page()
  bundle=await self.report_bundle()
  return '\n'.join((f'Trades: {bundle.paper_performance.trades}',f'Net Profit: {bundle.paper_performance.net_profit}',f'Win Rate: {bundle.paper_performance.win_rate:.2%}',f'Max Drawdown: {bundle.drawdown_report.maximum_drawdown}'))
 async def deliver_report(self,chat_id,format='csv'):
  if self.deliver is None:return 'Report delivery unavailable.'
  await self.deliver(chat_id,format);return f'{format.upper()} report delivery requested.'
