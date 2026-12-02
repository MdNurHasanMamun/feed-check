"""Render the configured checks as plain SQL (ANSI-style, tested shapes for PostgreSQL and SQL Server noted inline)."""
from __future__ import annotations

from typing import Any


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def render_sql(cfg: dict[str, Any], table: str | None = None, dialect: str = "postgres") -> str:
    """Return one SELECT per check. Each query returns a single row with a ``status`` column ('pass' or 'fail')."""
    t = table or cfg.get("table") or cfg["id"]
    parts = [f"-- feed-check SQL for feed '{cfg['id']}' (owner: {cfg.get('owner', 'unassigned')})"]
    tcol = cfg.get("timestamp_column")
    if tcol:
        hours = float(cfg.get("max_age_hours", 24))
        if dialect == "sqlserver":
            age = f"DATEDIFF(minute, MAX({_q(tcol)}), SYSUTCDATETIME()) / 60.0"
        else:
            age = f"EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - MAX({_q(tcol)}))) / 3600.0"
        parts.append(f"-- FEED-01 freshness\nSELECT 'FEED-01' AS control_id, {age} AS age_hours,\n"
                     f"       CASE WHEN {age} > {hours:g} THEN 'fail' ELSE 'pass' END AS status\nFROM {t};")
    if "min_rows" in cfg:
        parts.append(f"-- FEED-02 volume\nSELECT 'FEED-02' AS control_id, COUNT(*) AS n_rows,\n"
                     f"       CASE WHEN COUNT(*) < {int(cfg['min_rows'])} THEN 'fail' ELSE 'pass' END AS status\nFROM {t};")
    for col, limit in (cfg.get("max_missing_pct") or {}).items():
        pct = f"100.0 * SUM(CASE WHEN {_q(col)} IS NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0)"
        parts.append(f"-- FEED-04 completeness: {col}\nSELECT 'FEED-04' AS control_id, '{col}' AS column_name, {pct} AS pct_missing,\n"
                     f"       CASE WHEN {pct} > {float(limit):g} THEN 'fail' ELSE 'pass' END AS status\nFROM {t};")
    keys = cfg.get("unique_key")
    if keys:
        keys = [keys] if isinstance(keys, str) else list(keys)
        k = ", ".join(_q(c) for c in keys)
        parts.append(f"-- FEED-05 key uniqueness\nSELECT 'FEED-05' AS control_id, COUNT(*) AS duplicate_keys,\n"
                     f"       CASE WHEN COUNT(*) > 0 THEN 'fail' ELSE 'pass' END AS status\n"
                     f"FROM (SELECT {k} FROM {t} GROUP BY {k} HAVING COUNT(*) > 1) d;")
    return "\n\n".join(parts) + "\n"
