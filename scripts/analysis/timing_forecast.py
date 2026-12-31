"""Forecast five-session market conditions from a verified pair of daily histories."""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np

from scripts.analysis.valuation_learning import Row
from scripts.utils.market_sessions import is_session, session_on_or_after

VERSION = "daily-state-ridge-1"
TARGETS = ("dailyVolatility", "relativeToVT", "tradingRange")
MIN_WINDOWS = 20
RIDGE = 12.0


def _bars(history: Row, symbol: str, entry: date) -> list[Row]:
    daily = history.get("daily")
    if not isinstance(daily, dict):
        return []
    if history.get("symbol") != symbol or daily.get("openAt", "")[:10] != str(entry):
        return []
    bars: list[Row] = daily.get("bars", [])
    expected = entry
    for bar in reversed(bars):
        day = date.fromisoformat(bar["d"])
        if not is_session(day) or session_on_or_after(day + timedelta(days=1)) != expected:
            return []
        low, high, opening, close = (bar[k] for k in ("l", "h", "o", "c"))
        if not 0 < low <= min(opening, close) <= max(opening, close) <= high < math.inf:
            return []
        if not all(
            math.isfinite(n) and not isinstance(n, bool) for n in (opening, close, low, high)
        ):
            return []
        expected = day
    return bars


def _state(levels: np.ndarray, end: int, length: int) -> np.ndarray:
    """The first close is the purchase price. The range starts the following session."""
    block = levels[end - length : end + 1]
    change = block[-1, :2] / block[0, :2] - 1
    return np.array(
        [
            np.std(block[1:, 0] / block[:-1, 0] - 1, ddof=1),
            change[0] - change[1],
            block[1:, 2].max() / block[1:, 3].min() - 1,
        ]
    )


def _fit(levels: np.ndarray, starts: range) -> np.ndarray:
    def features(end: int) -> np.ndarray:
        return np.concatenate([_state(levels, end, n) for n in (5, 20)])

    # Inputs stop before the entry close, both in historical examples and at registration.
    x: np.ndarray = np.stack([features(i - 1) for i in starts])
    y: np.ndarray = np.stack([_state(levels, i + 5, 5) for i in starts])
    center, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-10] = 1
    z: np.ndarray = (x - center) / scale
    coef: np.ndarray = np.linalg.solve(
        z.T @ z + RIDGE * np.eye(z.shape[1]), z.T @ (y - y.mean(axis=0))
    )
    latest: np.ndarray = (features(len(levels) - 1) - center) / scale
    prediction: np.ndarray = y.mean(axis=0) + latest @ coef
    prediction[[0, 2]] = np.maximum(0, prediction[[0, 2]])
    return prediction


def predict(histories: Row, symbol: str, entry: date) -> Row | None:
    """Use the common suffix only. Missing optional data leaves F on E's rule."""
    try:
        stock = _bars(histories.get(symbol, {}), symbol, entry)
        market = _bars(histories.get("VT", {}), "VT", entry)
        size = min(len(stock), len(market))
        starts = range(size - 6, 20, -6)
        if len(starts) < MIN_WINDOWS:
            return None
        levels = np.array(
            [
                [bar["c"], vt["c"], bar["h"], bar["l"]]
                for bar, vt in zip(stock[-size:], market[-size:], strict=True)
            ],
            dtype=float,
        )
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            prediction = _fit(levels, starts)
        if not np.isfinite(prediction).all():
            return None
    except (KeyError, TypeError, ValueError, ArithmeticError, np.linalg.LinAlgError):
        return None
    return {
        "version": VERSION,
        "through": stock[-1]["d"],
        "firstTrainingEntry": stock[-size:][starts[-1]]["d"],
        "windows": len(starts),
        **dict(zip(TARGETS, prediction.tolist(), strict=True)),
    }
