"""Align FX rates without renewing the lifetime of a carried observation."""

from __future__ import annotations

import numpy as np
import pandas as pd


def align_fx(history: pd.DataFrame, dates: pd.Index) -> pd.DataFrame:
    """Each *_AGE counts calendar days already consumed on the CSV row date."""
    rows = history.reindex(dates, method="ffill", tolerance=pd.Timedelta(days=4))
    columns = rows.filter(regex="_AGE$").columns
    ages = rows[columns].to_numpy(dtype=float)
    if ages.size:
        source = history.index.to_series().reindex(dates, method="ffill")
        elapsed = (pd.DatetimeIndex(dates) - pd.DatetimeIndex(source)).days.to_numpy()
        if (
            not np.isfinite(ages).all()
            or (ages < 0).any()
            or (ages != np.floor(ages)).any()
            or (ages + elapsed[:, None] > 4).any()
        ):
            raise ValueError("Invalid, missing or stale FX observation")
        rows[columns] = ages + elapsed[:, None]
    return rows
