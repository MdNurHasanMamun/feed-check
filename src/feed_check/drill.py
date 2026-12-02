"""Detector adapter for failure-drill: ``detector(batch, baseline, state, **params) -> bool`` (True = alert)."""
from __future__ import annotations

import pandas as pd

from .checks import check_feed, value_hash


def detect_stale(batch: pd.DataFrame, baseline: pd.DataFrame, state: dict, timestamp_column: str = "timestamp",
                 max_age_hours: float = 30.0, value_columns: list[str] | None = None) -> bool:
    """Alert if the batch's newest record is older than the limit at the batch's evaluation time, or if the batch
    repeats the previous batch's values (a feed re-sent unchanged).

    The evaluation time is ``batch.attrs['as_of']`` when the harness provides it, else the batch's newest timestamp.
    """
    as_of = batch.attrs.get("as_of", pd.to_datetime(batch[timestamp_column]).max())
    cols = value_columns or [c for c in batch.columns if c != timestamp_column]
    cfg = {"id": "drill", "timestamp_column": timestamp_column, "max_age_hours": max_age_hours, "detect_stuck": True}
    results = check_feed(batch, cfg, as_of=as_of, previous_hash=state.get("hash"))
    state["hash"] = value_hash(batch, cols)
    return any(r.status == "fail" for r in results)
