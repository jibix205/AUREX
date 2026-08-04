"""Deterministic artifact organization for AUREX Intelligence Core."""

import json
import logging
from datetime import datetime
from pathlib import Path

from aurex.aic.models import ChartPhase


class AICStorage:
    """Own AIC files while leaving operational SQLite ownership unchanged."""

    AREAS = ("charts", "analysis", "reports", "memory", "patterns", "replays")

    def __init__(self, root: Path, logger: logging.Logger | None = None) -> None:
        self.root = root
        self.logger = logger or logging.getLogger("aurex.aic.storage")

    def initialize(self) -> None:
        for area in self.AREAS:
            (self.root / area).mkdir(parents=True, exist_ok=True)
        for phase in (ChartPhase.BEFORE, ChartPhase.DURING, ChartPhase.AFTER):
            (self.root / "charts" / phase.value).mkdir(parents=True, exist_ok=True)
        self.logger.info("AIC storage initialized at %s", self.root)

    def chart_path(
        self,
        *,
        captured_at: datetime,
        broker: str,
        strategy: str,
        trade_id: str,
        timeframe: str,
        symbol: str,
        phase: ChartPhase,
    ) -> Path:
        date = captured_at.strftime("%Y-%m-%d")
        folder = (
            self.root
            / "charts"
            / phase.value
            / date
            / self._safe(broker)
            / self._safe(strategy)
            / self._safe(trade_id)
            / self._safe(timeframe)
            / self._safe(symbol)
        )
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{captured_at.strftime('%H%M%S_%f')}.png"

    def artifact_path(self, area: str, identity: str, suffix: str = ".json") -> Path:
        if area not in self.AREAS:
            raise ValueError(f"Unsupported AIC storage area: {area}")
        folder = self.root / area
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{self._safe(identity)}{suffix}"

    def write_json(self, area: str, identity: str, payload: dict[str, object]) -> Path:
        path = self.artifact_path(area, identity)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str), encoding="utf-8")
        temporary.replace(path)
        self.logger.info("AIC artifact persisted: %s", path)
        return path

    @staticmethod
    def _safe(value: str) -> str:
        text = "".join(char if char.isalnum() or char in "-_." else "_" for char in str(value))
        return text.strip("._") or "unknown"
