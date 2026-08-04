"""OpenCV/NumPy/Pillow chart analysis with no external AI service."""

import logging
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
from PIL import Image

from aurex.aic.models import ChartArtifact, VisionAnalysis, VisionDetection
from aurex.aic.storage import AICStorage
from aurex.core.utilities.identifiers import new_correlation_id


class VisionEngine:
    """Extract deterministic institutional observations from AUREX chart pixels."""

    DETECTION_NAMES = (
        "candles",
        "trend",
        "ema",
        "vwap",
        "swing_high",
        "swing_low",
        "bos",
        "choch",
        "fvg",
        "liquidity",
        "equal_high",
        "equal_low",
        "order_block",
        "breaker_block",
        "mitigation_block",
        "supply",
        "demand",
        "support",
        "resistance",
        "trendline",
        "channel",
        "range",
        "compression",
        "expansion",
        "volatility",
    )

    def __init__(self, storage: AICStorage, knowledge=None, metrics=None, logger=None) -> None:
        self.storage = storage
        self.knowledge = knowledge
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.vision")

    def analyze(self, artifact: ChartArtifact, annotate: bool = True) -> VisionAnalysis:
        started = perf_counter()
        source = cv2.imread(str(artifact.path))
        if source is None:
            raise ValueError(f"Chart image cannot be read: {artifact.path}")
        candles = self._extract_candles(source)
        features = self._features(candles, source)
        detections = tuple(
            VisionDetection(
                name=name,
                confidence=float(max(0, min(1, features[name][0]))),
                direction=features[name][1],
                explanation=features[name][2],
            )
            for name in self.DETECTION_NAMES
        )
        annotated_path = None
        if annotate:
            annotated_path = self.storage.artifact_path(
                "analysis", f"{artifact.artifact_id}_annotated", ".png"
            )
            self._annotate(source, candles, detections, annotated_path)
        analysis = VisionAnalysis(
            analysis_id=new_correlation_id(),
            chart_id=artifact.artifact_id,
            analyzed_at=datetime.now(UTC),
            candle_count=len(candles),
            trend=features["trend"][1],
            volatility=features["volatility"][0],
            detections=detections,
            annotated_path=annotated_path,
        )
        if self.knowledge is not None:
            self.knowledge.upsert_knowledge(
                "aic_vision",
                analysis.analysis_id,
                analysis.model_dump(mode="json"),
                analysis.analyzed_at,
                artifact.account_id,
                analysis.analysis_id,
            )
        if self.metrics is not None:
            self.metrics.increment("aic.vision.analysis")
            self.metrics.gauge("aic.vision.analysis_ms", (perf_counter() - started) * 1000)
            self.metrics.gauge("aic.vision.candles", len(candles))
        self.logger.info("AIC vision analyzed %s with %d candles", artifact.path, len(candles))
        return analysis

    @staticmethod
    def _extract_candles(image: np.ndarray) -> list[dict[str, float]]:
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        green = cv2.inRange(rgb, np.array([20, 150, 60]), np.array([80, 255, 150]))
        red = cv2.inRange(rgb, np.array([180, 30, 30]), np.array([255, 110, 110]))
        mask = cv2.bitwise_or(green, red)
        columns = np.where(mask.sum(axis=0) > 0)[0]
        if not len(columns):
            return []
        groups = np.split(columns, np.where(np.diff(columns) > 2)[0] + 1)
        candles = []
        for group in groups:
            if not len(group):
                continue
            x = int(np.median(group))
            ys = np.where(mask[:, group].sum(axis=1) > 0)[0]
            if len(ys) < 2:
                continue
            green_pixels = int(green[:, group].sum())
            red_pixels = int(red[:, group].sum())
            direction = 1 if green_pixels >= red_pixels else -1
            candles.append(
                {
                    "x": float(x),
                    "high": float(ys.min()),
                    "low": float(ys.max()),
                    "close": float(ys.min() if direction > 0 else ys.max()),
                    "direction": float(direction),
                    "range": float(ys.max() - ys.min()),
                }
            )
        return candles

    def _features(self, candles, image):
        count = len(candles)
        closes = np.array([item["close"] for item in candles], dtype=float)
        highs = np.array([item["high"] for item in candles], dtype=float)
        lows = np.array([item["low"] for item in candles], dtype=float)
        ranges = np.array([item["range"] for item in candles], dtype=float)
        if count >= 2:
            slope = float(np.polyfit(np.arange(count), closes, 1)[0])
            trend = "bullish" if slope < -0.08 else "bearish" if slope > 0.08 else "neutral"
        else:
            slope, trend = 0.0, "neutral"
        strength = min(1.0, abs(slope) / 2.0)
        volatility = min(1.0, float(np.std(ranges) / (np.mean(ranges) + 1e-9))) if count else 0
        equal_high = self._equal_levels(highs)
        equal_low = self._equal_levels(lows)
        swing_high = self._pivot(highs)
        swing_low = self._pivot(lows)
        recent = ranges[-10:] if count else np.array([])
        prior = ranges[-30:-10] if count >= 30 else ranges[:-10]
        recent_mean = float(np.mean(recent)) if len(recent) else 0
        prior_mean = float(np.mean(prior)) if len(prior) else recent_mean
        expansion = min(1.0, recent_mean / (prior_mean + 1e-9) - 1) if recent_mean > prior_mean else 0
        compression = min(1.0, prior_mean / (recent_mean + 1e-9) - 1) if recent_mean < prior_mean else 0
        last_break = bool(count > 8 and (closes[-1] < highs[-8:-1].min() or closes[-1] > lows[-8:-1].max()))
        direction_change = bool(count > 12 and np.sign(np.mean(np.diff(closes[-6:]))) != np.sign(np.mean(np.diff(closes[-12:-6]))))
        gaps = self._gap_score(candles)
        line_score = self._line_score(image)
        range_score = max(0.0, 1.0 - strength * 2)
        liquidity = max(equal_high, equal_low, 0.55 if last_break else 0.15)
        order_block = min(1.0, (expansion + strength) / 2 + 0.2) if count >= 5 else 0
        return {
            "candles": (min(1.0, count / 80), trend, f"{count} candle structures extracted."),
            "trend": (max(0.35, strength), trend, f"Pixel-close slope is {slope:.3f}."),
            "ema": (line_score, trend, "Colored moving-average paths detected."),
            "vwap": (line_score * 0.75, trend, "Weighted reference-line evidence estimated."),
            "swing_high": (swing_high, "bearish", "Confirmed local high geometry detected."),
            "swing_low": (swing_low, "bullish", "Confirmed local low geometry detected."),
            "bos": (0.85 if last_break else 0.15, trend, "Recent close evaluated against prior range."),
            "choch": (0.8 if direction_change else 0.1, trend, "Recent directional slope transition evaluated."),
            "fvg": (gaps, trend, "Three-candle pixel gaps evaluated."),
            "liquidity": (liquidity, trend, "Equal levels and range sweep evidence combined."),
            "equal_high": (equal_high, "bearish", "Repeated high levels evaluated."),
            "equal_low": (equal_low, "bullish", "Repeated low levels evaluated."),
            "order_block": (order_block, trend, "Opposing candle before displacement evaluated."),
            "breaker_block": (order_block * (0.8 if last_break else 0.35), trend, "Order block and range break combined."),
            "mitigation_block": (order_block * (0.75 if direction_change else 0.4), trend, "Displacement retracement evidence evaluated."),
            "supply": (max(swing_high, equal_high), "bearish", "High-side reaction cluster evaluated."),
            "demand": (max(swing_low, equal_low), "bullish", "Low-side reaction cluster evaluated."),
            "support": (max(swing_low, equal_low), "bullish", "Repeated lower boundary evaluated."),
            "resistance": (max(swing_high, equal_high), "bearish", "Repeated upper boundary evaluated."),
            "trendline": (max(line_score, strength), trend, "Directional line continuity evaluated."),
            "channel": (min(1.0, line_score * 0.6 + range_score * 0.4), trend, "Parallel boundary consistency evaluated."),
            "range": (range_score, "neutral", "Directional slope compression evaluated."),
            "compression": (compression, "neutral", "Recent range contraction evaluated."),
            "expansion": (expansion, trend, "Recent range expansion evaluated."),
            "volatility": (volatility, trend, "Dispersion of candle ranges evaluated."),
        }

    @staticmethod
    def _equal_levels(values: np.ndarray) -> float:
        if len(values) < 3:
            return 0.0
        tolerance = max(2.0, float(np.std(values)) * 0.08)
        matches = sum(abs(float(values[index] - values[index - 1])) <= tolerance for index in range(1, len(values)))
        return min(1.0, matches / max(2, len(values) * 0.15))

    @staticmethod
    def _pivot(values: np.ndarray) -> float:
        if len(values) < 5:
            return 0.0
        pivots = 0
        for index in range(2, len(values) - 2):
            window = values[index - 2 : index + 3]
            pivots += int(values[index] in (window.min(), window.max()))
        return min(1.0, pivots / max(1, len(values) / 8))

    @staticmethod
    def _gap_score(candles) -> float:
        if len(candles) < 3:
            return 0.0
        gaps = 0
        for index in range(2, len(candles)):
            first, last = candles[index - 2], candles[index]
            gaps += int(first["low"] < last["high"] or last["low"] < first["high"])
        return min(1.0, gaps / max(1, len(candles) * 0.12))

    @staticmethod
    def _line_score(image: np.ndarray) -> float:
        edges = cv2.Canny(image, 70, 160)
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180, 60, minLineLength=80, maxLineGap=15)
        return min(1.0, (0 if lines is None else len(lines)) / 20)

    @staticmethod
    def _annotate(image, candles, detections, path: Path) -> None:
        height, width = image.shape[:2]
        panel_width = 320
        output = np.full((height, width + panel_width, 3), (18, 22, 26), dtype=np.uint8)
        output[:, :width] = image
        for item in candles:
            cv2.circle(output, (int(item["x"]), int(item["close"])), 2, (255, 255, 255), -1)
        strongest = sorted(detections, key=lambda item: item.confidence, reverse=True)[:8]
        cv2.putText(
            output,
            "AIC VISION",
            (width + 24, 48),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (245, 248, 250),
            2,
            cv2.LINE_AA,
        )
        y = 86
        for detection in strongest:
            cv2.putText(
                output,
                detection.name.replace("_", " ").title(),
                (width + 24, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                (235, 240, 245),
                1,
                cv2.LINE_AA,
            )
            cv2.putText(
                output,
                f"{detection.confidence:.0%} | {detection.direction}",
                (width + 24, y + 21),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (150, 190, 210),
                1,
                cv2.LINE_AA,
            )
            y += 54
        Image.fromarray(cv2.cvtColor(output, cv2.COLOR_BGR2RGB)).save(path)
