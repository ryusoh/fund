"""FY2033 cash and operating assumptions shared by the two ANET diagnostics."""

# Manual reference inputs from ANET #959, sections 4 and 5.2 (fcb2e6dff).
# FY2033 net cash per share, mature ROIC and growth stages. Scenario
# probabilities and total exit values always come from the approved config.
ANET = {
    "bull": (97.53, 0.5841, (0.12, 0.08, 0.058, 0.047, 0.036)),
    "base": (83.06, 0.5703, (0.095, 0.065, 0.0505, 0.036, 0.036)),
    "bear": (44.74, 0.4451, (0.04, 0.035, 0.035, 0.035, 0.035)),
}
