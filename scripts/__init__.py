"""Scripts package.

Keep package initialization stdlib-only: eager ``yfinance``/NumPy imports here
add ~700ms to every CLI invocation and trigger C-extension reload crashes under
``coverage``'s ``sys_modules_saved()``. Callers that import ``yfinance`` must
configure its tz cache explicitly via ``scripts.utils.yf_cache`` (enforced by
``tests/python/test_resource_cleanup.py``).
"""
