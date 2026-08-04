"""Optional chart page helpers; charts never provide market data or execution authority."""


class ChartPageService:
    def __init__(self, symbols_provider=None):
        self.symbols_provider = symbols_provider

    async def snapshot(self):
        symbols = ()
        if self.symbols_provider:
            symbols = tuple(await self.symbols_provider())
        return {
            "Chart Source": "AUREX normalized candles or optional public links",
            "Symbols": ", ".join(symbols) if symbols else "Not Configured",
            "Timeframes": "M1, M5, M15, M30, H1, H4, D1",
            "Status": "Chart generation/link delivery is optional and non-trading.",
        }
