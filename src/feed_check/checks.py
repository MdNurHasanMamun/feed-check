"""Feed checks: freshness, volume, completeness, key uniqueness, and stuck values."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

FAMILY = "Data freshness and completeness"
NIST = "MEASURE 2.4 (functionality monitored in production); MANAGE (response to detected failures)"


@dataclass
class Result:
    control_id: str
    subject: str
    status: str  # "pass" | "warn" | "fail"
    detail: str
    family: str = FAMILY
    failure_action: str = ""
    owner: str = ""
    nist_ai_rmf: str = NIST
    checked_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_config(path: str | Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    feeds = data.get("feeds", [])
    base = Path(path).resolve().parent
    for f in feeds:  # resolve relative data paths against the config file's folder
        if "path" in f and not Path(f["path"]).is_absolute():
            f["path"] = str(base / f["path"])
    return feeds


def _as_utc(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def value_hash(df: pd.DataFrame, columns: list[str] | None = None) -> str:
    """Order-independent hash of a feed's values (timestamps excluded), used to spot a feed that is re-sent unchanged."""
    cols = sorted(columns or list(df.columns))
    rows = np.sort(pd.util.hash_pandas_object(df[cols], index=False).to_numpy())  # row order does not matter
    return hashlib.sha256(rows.tobytes()).hexdigest()


def check_feed(df: pd.DataFrame, cfg: dict[str, Any], as_of=None, previous_hash: str | None = None) -> list[Result]:
    """Run every check configured for one feed. ``as_of`` defaults to now (UTC)."""
    fid, owner = str(cfg["id"]), str(cfg.get("owner", ""))
    action = str(cfg.get("failure_action", "Mark dependent dashboard tiles as stale and notify the feed owner"))
    now = _as_utc(as_of) if as_of is not None else pd.Timestamp.now(tz="UTC")
    out: list[Result] = []

    def add(cid, status, detail):
        out.append(Result(cid, fid, status, detail, failure_action=action if status != "pass" else "", owner=owner))

    # FEED-01 freshness
    tcol = cfg.get("timestamp_column")
    if tcol:
        if tcol not in df.columns:
            add("FEED-01", "fail", f"timestamp column {tcol!r} not found")
        else:
            ts = pd.to_datetime(df[tcol], errors="coerce", utc=True)
            latest = ts.max()
            if pd.isna(latest):
                add("FEED-01", "fail", "no valid timestamps")
            else:
                age_h = (now - latest).total_seconds() / 3600
                limit = float(cfg.get("max_age_hours", 24))
                if age_h < -0.5:  # newer than the evaluation time: clock or time-zone error upstream
                    add("FEED-01", "warn", f"latest record {latest:%Y-%m-%d %H:%M} UTC is {-age_h:.1f} h in the "
                                           "future; check the source clock or time zone")
                else:
                    add("FEED-01", "fail" if age_h > limit else "pass",
                        f"latest record {latest:%Y-%m-%d %H:%M} UTC is {age_h:.1f} h old (limit {limit:g} h)")
    # FEED-02 volume
    n = len(df)
    if "min_rows" in cfg:
        add("FEED-02", "fail" if n < int(cfg["min_rows"]) else "pass", f"{n} rows (minimum {cfg['min_rows']})")
    exp = cfg.get("expected_rows")
    if exp:
        base, tol = float(exp["baseline"]), float(exp.get("tolerance_pct", 30))
        dev = abs(n - base) / base * 100 if base else 0.0
        add("FEED-03", "fail" if dev > tol else "pass", f"{n} rows vs expected {base:g} ({dev:.0f}% off, tolerance {tol:g}%)")
    # FEED-04 completeness
    for col, limit in (cfg.get("max_missing_pct") or {}).items():
        if col not in df.columns:
            add("FEED-04", "fail", f"required column {col!r} missing")
            continue
        pct = float(df[col].isna().mean() * 100) if n else 100.0
        add("FEED-04", "fail" if pct > float(limit) else "pass", f"{col}: {pct:.1f}% missing (limit {limit}%)")
    # FEED-05 key uniqueness
    keys = cfg.get("unique_key")
    if keys:
        keys = [keys] if isinstance(keys, str) else list(keys)
        dups = int(df.duplicated(subset=keys).sum())
        add("FEED-05", "fail" if dups else "pass", f"{dups} duplicate rows on key {keys}")
    # FEED-06 stuck values: the feed refreshes but carries the same values as last time
    if cfg.get("detect_stuck", False) and previous_hash is not None:
        cols = [c for c in df.columns if c != tcol]
        same = value_hash(df, cols) == previous_hash
        add("FEED-06", "fail" if same else "pass",
            "values identical to the previous load (feed may be re-sending stale data)" if same else "values changed since last load")
    return out


def check_all(feeds: list[dict[str, Any]], as_of=None, state: dict | None = None) -> list[Result]:
    """Load each configured CSV feed and run its checks. ``state`` keeps value hashes between runs."""
    state = state if state is not None else {}
    results: list[Result] = []
    for cfg in feeds:
        try:
            df = pd.read_csv(cfg["path"])
        except Exception as exc:  # unreadable feed is itself a failure
            results.append(Result("FEED-00", str(cfg.get("id")), "fail", f"cannot read feed: {exc}",
                                  owner=str(cfg.get("owner", "")), failure_action="Treat the feed as down"))
            continue
        prev = state.get(str(cfg["id"]))
        results.extend(check_feed(df, cfg, as_of, prev))
        tcol = cfg.get("timestamp_column")
        state[str(cfg["id"])] = value_hash(df, [c for c in df.columns if c != tcol])
    return results
