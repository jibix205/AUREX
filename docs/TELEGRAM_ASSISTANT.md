# AUREX Telegram Assistant

## Architecture

The production Telegram path is:

1. `runtime.telegram_operator.TelegramOperatorPoller` receives authorized updates.
2. `telegram.control_center.TelegramControlCenter` owns the callback registry.
3. `telegram.dashboard_manager.PersistentDashboardManager` owns one editable message per chat.
4. `telegram.intelligence.AurexConversationAssistant` routes local text intents.
5. `telegram.intelligence.AurexServiceAdapter` retrieves existing AUREX service data.
6. `notifications.NotificationPolicy` classifies event delivery.

No hosted model, external AI API, GPU, or paid inference service is used. Intent matching is
deterministic and uses normalization, aliases, regular expressions, and local typo similarity.

Operator state is persisted at `data/telegram/operator_state.json`. It contains navigation,
preferences, bounded context, and a 50-item activity timeline. It never stores bot tokens or MT5
passwords.

## Using The Assistant

Send `/start` to create a fresh control-center card. Button results update the card that was tapped,
so an older card cannot receive the visible response. The main controls are Dashboard, Trading,
Portfolio, Analysis, Reports, Settings, and Guide.

| Control | Available features |
|---|---|
| Dashboard | Runtime readiness, mode, account, symbols, strategies, and AIC status |
| Trading | Open positions, orders, strategies, markets, MT5 account, runtime, pause, and resume |
| Portfolio | Open positions, pending orders, today's trades, and daily performance |
| Analysis | Intelligence, requested chart images, patterns, memory, replay, confidence, and explanations |
| Reports | Daily, weekly, monthly, performance, health, and errors |
| Settings | Account mode, risk editor, symbols, timeframes, alerts, security, and saved-login removal |
| Guide | This feature summary and natural-language examples |

The Charts desk offers Latest Chart plus Gold and Bitcoin timeframe selectors for M1, M5, M15,
M30, H1, H4, and D1. Symbol/timeframe requests run local AIC analysis against matching MT5 candles
and deliver the generated PNG. Latest Chart returns the newest stored AIC image when one exists.

Example requests:

- `Analyze Gold H1`
- `Show open trades`
- `Why did you enter?`
- `Why was my last order rejected?`
- `What is your confidence?`
- `Show the chart`
- `Search memory for Gold trades`
- `Replay the last trade`
- `Show today's performance`
- `What did you learn today?`
- `Mute alerts`

Typing `Trading`, `Portfolio`, `Analysis`, `Reports`, `Settings`, or `Charts` opens the same desk as
the corresponding button. Send `/help`, `help`, or `guide` to show the complete in-bot guide.

Follow-up requests reuse the selected market, timeframe, and trade. Information is returned only
when an existing AUREX service provides evidence.

## Notifications

| Level | Telegram behavior |
|---|---|
| Critical | New HTML alert unless muted by the operator |
| Important | Dashboard activity; trade pushes require opt-in |
| Informational | Dashboard activity only |
| Debug | Structured logs only |

Settings supports mute, critical-only, trade alerts, system alerts, chart alerts, and daily digest.
Charts are delivered only when requested or explicitly enabled by an alert/report preference.

## Safety

Read-only requests run immediately. Pause, resume, scheduler restart, mode/risk changes, strategy
changes, logout, position changes, order cancellation, and order submission require explicit
confirmation. Live close/manual-order flows require a second confirmation and an expiring
idempotency key. Conversational manual orders are review-only in the current production adapter.

## Compatibility

`telegram.operator`, `telegram.router`, `telegram.engine`, and `telegram.dispatcher` remain importable
for compatibility tests but are not instantiated by the production runtime.
