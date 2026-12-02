"""feed-check: freshness and completeness checks for the data feeds behind manufacturing dashboards and models.

A dashboard keeps showing a number after the feed behind it has stopped updating. feed-check tests each feed against
written limits (maximum age, row counts, missing values, keys, and "stuck" values that repeat while timestamps move)
and returns results in the same format as the other tools in this toolkit. It can also render the same checks as SQL
for teams that prefer to run them in the database.
"""
from .checks import Result, check_feed, check_all, load_config
from .sql import render_sql

__version__ = "0.1.0"
__all__ = ["Result", "check_feed", "check_all", "load_config", "render_sql", "__version__"]
