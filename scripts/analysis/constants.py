"""Shared constants for data/analysis/ metadata and config hygiene."""

NON_TICKER_ANALYSIS_FILES: frozenset[str] = frozenset(
    {
        "index.json",
        "theme_timeline.json",
        "watchlist.json",
        "event_flags.json",
        "risk_policy.json",
        "alerts.json",
    }
)
