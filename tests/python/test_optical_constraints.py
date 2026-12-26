from dataclasses import replace

import pytest

from scripts.analysis.optical_constraints import OUT, combination, exposure


def test_shared_architectures():
    a = exposure()
    assert a["dspM"] == 225
    assert a["enginesM"] == pytest.approx(20)
    assert a["lasersM"] == pytest.approx(60)
    assert a["otherComponentsM"] == pytest.approx(135)
    assert a["mrvlSalesB"] == 22
    assert a["anetOut"] == 0.12
    assert exposure(45, spending=0.75)["merchantOut"] == pytest.approx(23 / 72)
    assert sum(OUT.endpoints(60).values()) == pytest.approx(480)
    b = exposure(out=replace(OUT, dsp=0.60, cpo=0.21))
    assert b["mrvlSalesB"] == pytest.approx(18.4)
    assert b["liteLaserB"] - a["liteLaserB"] == pytest.approx(1.44)
    assert b["xpoM"] == a["xpoM"]


def test_incremental_cash():
    assert combination(8, 5, 4, 0.8) == pytest.approx(
        dict(salesB=1.04, profitB=0.4568, ownerB=0.095712)
    )
    assert combination(0, 0, 0)["ownerB"] == 0
    assert combination(0, 5, 4)["ownerB"] < 0


def test_invalid_pools():
    for args in (
        dict(out=replace(OUT, cpo=0.2)),
        dict(accelerators=0),
        dict(dsp_share=1.2),
        dict(spending=0),
    ):
        with pytest.raises(ValueError):
            exposure(**args)
    with pytest.raises(ValueError):
        combination(1, -1, 2)
