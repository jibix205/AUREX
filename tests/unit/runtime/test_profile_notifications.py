from aurex.market.models import Timeframe
from aurex.notifications import NotificationConfiguration
from aurex.risk import RiskPolicy
from aurex.runtime.profile import RuntimeProfileConfiguration


def test_profile_notification_configuration_default_and_enabled():
 base=dict(runtime_mode='demo',account_id='a',broker='b',server='s',profile_name='p',enabled_symbols=('XAUUSDC',),enabled_timeframes=(Timeframe.M1,),enabled_strategy_plugins=(),risk_policy=RiskPolicy(),trading_schedule={},news_filter={},market_polling_interval=1,structure_update_interval=1,strategy_evaluation_interval=1,health_check_interval=1,recovery_settings={},logging_level='INFO')
 assert not RuntimeProfileConfiguration(**base).notification_configuration.enabled
 assert RuntimeProfileConfiguration(**base,notification_configuration=NotificationConfiguration(enabled=True,chat_ids=('1',))).notification_configuration.enabled
