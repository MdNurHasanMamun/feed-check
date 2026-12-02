# feed-check

**Freshness and completeness checks for the data feeds behind manufacturing dashboards and models.**

A supplier lead-time feed stops refreshing and the inventory dashboard keeps showing last month's figures as if they
were current. A sensor export arrives half empty and the maintenance model scores machines on missing readings.
`feed-check` tests each feed against written limits before anyone acts on it, and can emit the same checks as SQL for
teams that prefer to run them inside the database.

It is one of four open tools for keeping AI-enabled business-intelligence and predictive-analytics systems reliable
in the production, maintenance, and supply-chain decisions of small and medium-sized manufacturers:

| Tool | Control family |
|---|---|
| [kpi-guard](https://github.com/MdNurHasanMamun/kpi-guard) | KPI definitions and change control |
| **feed-check** | Data freshness and completeness |
| [drift-sentinel](https://github.com/MdNurHasanMamun/drift-sentinel) | Data and model drift; model performance |
| [failure-drill](https://github.com/MdNurHasanMamun/failure-drill) | Validation of the controls by deliberate failure |

## Install

```bash
pip install git+https://github.com/MdNurHasanMamun/feed-check.git
```

## Quick start

```bash
feed-check run examples/feeds.yaml --as-of 2026-11-30T12:00:00Z
#  [PASS] FEED-01 supplier_lead_time: latest record 2026-11-30 05:40 UTC is 6.3 h old (limit 26 h)
#  [FAIL] FEED-04 supplier_lead_time: lead_time_days: 12.5% missing (limit 5%)  -> Mark the inventory ...
#  [FAIL] FEED-05 supplier_lead_time: 1 duplicate rows on key ['supplier_id', 'part_no']  -> ...

# keep value hashes between runs to catch a feed that re-sends the same data with new timestamps
feed-check run examples/feeds.yaml --state .feed_state.json

# print the same checks as SQL (PostgreSQL or SQL Server)
feed-check sql examples/feeds.yaml --dialect sqlserver
```

Exit status is 1 when any check fails.

## Feed configuration

```yaml
feeds:
  - id: supplier_lead_time
    path: supplier_lead_time.csv          # CSV for the Python runner
    table: purchasing.supplier_feed       # table name for the SQL renderer
    owner: Purchasing analyst
    frequency: daily 06:00
    timestamp_column: updated_at
    max_age_hours: 26
    min_rows: 5
    expected_rows: {baseline: 8, tolerance_pct: 40}
    max_missing_pct: {supplier_id: 0, lead_time_days: 5}
    unique_key: [supplier_id, part_no]
    detect_stuck: true
    failure_action: Mark the inventory dashboard's lead-time tiles as stale; notify the purchasing analyst
```

## Controls

| ID | Check | Fails when |
|---|---|---|
| FEED-00 | Readable | the feed cannot be read |
| FEED-01 | Freshness | the newest record is older than `max_age_hours` (a timestamp in the future is a warning: clock or time-zone error) |
| FEED-02 | Minimum volume | fewer than `min_rows` rows |
| FEED-03 | Expected volume | row count is off the baseline by more than `tolerance_pct` |
| FEED-04 | Completeness | a required column is missing or exceeds its missing-value limit |
| FEED-05 | Key uniqueness | duplicate rows on `unique_key` |
| FEED-06 | Stuck values | values are identical to the previous load although the feed "refreshed" |

Every result names the feed owner and the failure action, and maps to MEASURE 2.4 (monitoring in production) of the
NIST AI Risk Management Framework. Results share one JSON format with the other three tools (`--json`).

## Status and limitations

Version 0.1.0, an early release tested on synthetic data. In a development run of `failure-drill`, the freshness and
stuck-value checks caught a stopped daily feed on the first day in 20 of 20 trials with no false alarms, once the
age limit was set to fit the refresh cycle (a 30-hour limit on a daily feed catches the failure one day late). The SQL
renderer produces standard queries; check them against your database before scheduling.

## License

MIT. See [LICENSE](LICENSE). Citation details are in [CITATION.cff](CITATION.cff).
