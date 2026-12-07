import pytest

from tahta_uykuda.energy import CalculatorInput, calculate, energy_saved_kwh, interval_saved_wh


def test_brief_formula():
    # 10 boards × (200-35) W × 3 h × 180 days / 1000 = 891 kWh
    assert energy_saved_kwh(10, 200, 35, 3, 180) == pytest.approx(891.0)


def test_calculator_outputs_and_national():
    r = calculate(CalculatorInput(boards=10, active_w=200, sleep_w=35, saved_hours_per_day=3, school_days=180,
                                  price_per_kwh=4.5, co2_kg_per_kwh=0.442, national_boards=620000))
    assert r["annual"]["kwh"] == pytest.approx(891.0)
    assert r["daily"]["kwh"] == pytest.approx(4.95)
    assert r["annual"]["money"] == pytest.approx(891 * 4.5)
    assert r["national_annual"]["kwh"] == pytest.approx(620000 * 165 * 3 * 180 / 1000)
    assert r["label"] == "estimate"


def test_sleep_power_cannot_exceed_active():
    assert energy_saved_kwh(1, 30, 50, 5, 10) == 0
    assert interval_saved_wh(3600, 200, 35) == pytest.approx(165)
