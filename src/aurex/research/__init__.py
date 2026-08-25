"""Research-only market-data connectors and dataset services.

Nothing in this package has a route to the live MT5 execution gateway.  The
connectors produce canonical candles for replay, backtesting, and paper
validation only.
"""

from aurex.research.csv import TradingViewCsvImporter
from aurex.research.datasets import (
    DatasetState,
    DataQuality,
    ResearchDataset,
    ResearchDatasetRepository,
    ResearchDatasetService,
    ResearchSyncRequest,
)
from aurex.research.tradingview import (
    ConnectionStatus,
    ProviderCapabilities,
    ProviderError,
    TradingViewApiConnector,
    TradingViewConnector,
)

__all__ = [
    "ConnectionStatus",
    "DatasetState",
    "DataQuality",
    "ProviderCapabilities",
    "ProviderError",
    "ResearchDataset",
    "ResearchDatasetRepository",
    "ResearchDatasetService",
    "ResearchSyncRequest",
    "TradingViewCsvImporter",
    "TradingViewApiConnector",
    "TradingViewConnector",
]
