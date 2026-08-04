# AUREX Intelligence Core User Guide

## Telegram

Send `/start` and use:

- **Intelligence** for AIC status, tracked trades, task count, and storage.
- **Memory** for recent learned trades.
- **Patterns** for win rate and net profit by classified setup.
- **Replay** for replay availability and the latest tracked trade.
- **Charts** for configured symbols and timeframes.
- **Reports** for performance reporting.

Control-center button presses edit the existing message. Trade notifications remain event-driven
and duplicate-suppressed.

## Chart Capture

AIC captures:

- Before entry when execution starts.
- During trade when execution completes, positions are modified, and the scheduled capture runs.
- After exit when broker reconciliation detects closure.
- All supported timeframes: M1, M5, M15, M30, H1, H4, and D1.

Files are stored under `data/aic/charts/`.

## Intelligence

Vision analyzes candles, trend, moving-average paths, VWAP evidence, swings, BOS, CHOCH, FVG,
liquidity, equal levels, blocks, supply/demand, support/resistance, trendlines, channels, ranges,
compression, expansion, and volatility.

Confidence is an explainable 0-100 score. It is information, not permission to trade. Existing
AI, risk, news, execution, and broker gates remain authoritative.

## Reports and Review

Daily processing generates daily, weekly, monthly, quarterly, and yearly reports plus an
evidence-only review of winners, losers, common mistakes, and setup recommendations. AIC never
changes risk or enables strategies automatically.
