"""Synthetic vintages for the private earnings comparison."""

import pytest

from scripts.analysis.eps_forecast_trial import analyst, benchmarks, paired


def vintage():
    def fact(year, part, sales, op):
        return dict(
            year=year,
            part=part,
            sales=sales * 1e6,
            op=op * 1e6,
            eps=4,
            filed=f"{year+int(part=='FY')}-05-01",
        )

    def street(year, period, prior):
        quote = dict(n=3, vintage="2021-06-05", prevdate="2021-03-05", prior=prior, period=period)
        return dict(
            target=f"{year}-12-31",
            eps=dict(**quote, mean=6, prev=4),
            sales=dict(**quote, mean=120e6, prev=None),
        )

    return dict(
        y=2021,
        cut="2021-06-15",
        annual=[fact(y, "FY", 100, 10) for y in (2018, 2019, 2020)],
        q=[fact(2020, "Q1", 20, 2), fact(2021, "Q1", 24, 2.88)],
        guidance=dict(meta=dict(date="2021-05-02"), gaap=[4, 5], sales=[100, 110], adjusted=[8, 9]),
        street=[street(2021, "Current Year", 5), street(2022, "Next Year", 6)],
    )


def test_independent_bases_and_growth_decay():
    case = vintage()
    first, second = [benchmarks(case, h) for h in (1, 2)]
    assert first["B"] == second["B"] == dict(eps=120, sales=120)
    assert first["D"] == dict(eps=135)
    assert first["C"] == dict(gaap=112.5, sales=105)
    assert not second["C"]
    assert first["E"] == pytest.approx(dict(sales=110, margin=11, eps=121, gaap=121))
    assert second["E"]["sales"] == pytest.approx(115.5)
    case["street"][0]["eps"]["prev"] = 10
    assert benchmarks(case, 1)["D"]["eps"] == 105


@pytest.mark.parametrize(
    "change",
    [
        lambda c: c.update(y=2020),
        lambda c: c["q"][1].update(year=2019),
        lambda c: c["annual"][2].update(filed=c["cut"]),
        lambda c: c["guidance"]["meta"].update(date=c["cut"]),
        lambda c: c["guidance"].update(gaap=[4, 3]),
        lambda c: c["street"][1].update(target="2023-12-31"),
        lambda c: c["street"][1]["eps"].update(period="Current Year"),
        lambda c: c["street"][0]["eps"].update(prior=0),
        lambda c: c["street"][0]["eps"].update(period="Next Year"),
        lambda c: c["street"][0]["eps"].update(vintage=c["cut"]),
        lambda c: c["street"][0]["eps"].update(prevdate="2021-01-01"),
        lambda c: c["street"][1]["sales"].update(vintage="2021-06-04"),
        lambda c: c["street"][0]["eps"].update(n=1),
    ],
)
def test_reject_invalid_vintage(change):
    case = vintage()
    change(case)
    with pytest.raises(ValueError):
        for h in (1, 2):
            benchmarks(case, h)


@pytest.mark.parametrize("horizon", [1, 2])
@pytest.mark.parametrize("field", ["sales", "eps"])
@pytest.mark.parametrize("missing", [True, False])
def test_require_matching_periods(horizon, field, missing):
    case = vintage()
    quote = case["street"][horizon - 1][field]
    if missing:
        del quote["period"]
    else:
        quote["period"] = "Next Year" if horizon == 1 else "Current Year"
    with pytest.raises(ValueError):
        benchmarks(case, horizon)


def test_common_support_only():
    forecasts = {"F": analyst([110, 11, 130, 100, 120, 125]), "B": {"eps": 115}}

    def row(symbol, eps, h=1):
        return dict(symbol=symbol, horizon=h, forecasts=forecasts, actual=dict(eps=eps))

    rows = [row("X", 125), row("Y", 90), row("Z", None), row("X", 180, 2)]
    assert paired(rows, "eps", 1, "F", "B") == dict(
        n=2,
        bias=12.5,
        mae=17.5,
        median_ae=17.5,
        baseline_mae=17.5,
        delta=0,
        wins=1,
        ties=0,
        covered=1,
        intervals=2,
        low_misses=1,
        high_misses=1,
    )
    assert paired(rows, "gaap", 1, "F", "B") == {"n": 0}
    with pytest.raises(ValueError):
        paired(rows + rows, "eps", 1, "F", "B")
    with pytest.raises(ValueError):
        paired([row("W", float("nan"))], "eps", 1, "F", "B")
    with pytest.raises(ValueError):
        analyst([100, 11, 130, 122, 120, 125])
