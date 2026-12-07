"""Energy, money and CO2 calculations.

Beginner note
-------------
The core formula (from the project brief) is::

    Energy saved (kWh) = boards × (active W − sleep W) × saved hours × days / 1000

We divide by 1000 because 1 kWh = 1000 Wh. Every result produced here
is an ESTIMATE unless the input numbers came from a real wattmeter.

Every conversion factor is documented in ``FACTOR_SOURCES`` and can be
changed in the settings page – the judges should be able to see where
each number comes from.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

FACTOR_SOURCES = {
    "co2_kg_per_kwh": {
        "tr": "Türkiye elektrik şebekesi emisyon faktörü (kg CO2/kWh). Varsayılan 0.442; "
              "Enerji ve Tabii Kaynaklar Bakanlığı'nın yayımladığı güncel değerle değiştirin.",
        "en": "Turkey electricity grid emission factor (kg CO2/kWh). Default 0.442; replace it with "
              "the latest value published by the Ministry of Energy and Natural Resources.",
    },
    "household_kwh_per_year": {
        "tr": "Ortalama bir hanenin yıllık elektrik tüketimi (kWh). Varsayılan 2500; EPDK/TEDAŞ verisiyle güncelleyin.",
        "en": "Average household electricity use per year (kWh). Default 2500; update with EPDK/TEDAŞ data.",
    },
    "tree_kg_co2_per_year": {
        "tr": "Olgun bir ağacın yılda bağladığı CO2 (kg). Sık kullanılan yaklaşık değer: 21 kg. Kaba bir karşılaştırmadır.",
        "en": "CO2 absorbed by one mature tree per year (kg). Commonly cited approximation: 21 kg. A rough comparison only.",
    },
    "car_kg_co2_per_km": {
        "tr": "Ortalama bir binek otomobilin km başına CO2 salımı (kg). Varsayılan 0.12.",
        "en": "Average passenger car CO2 per km (kg). Default 0.12.",
    },
    "price_per_kwh": {
        "tr": "Okulunuzun güncel elektrik birim fiyatı (vergiler dahil). Faturanızdan alın.",
        "en": "Your school's current electricity price per kWh including taxes. Take it from your bill.",
    },
    "active_w": {
        "tr": "Tahtanın açık ve çalışırken çektiği güç (W). Wattmetre ile ölçülmelidir.",
        "en": "Power drawn by the board while on (W). Should be measured with a wattmeter.",
    },
}


@dataclass
class CalculatorInput:
    boards: float = 1
    active_w: float = 200.0
    sleep_w: float = 35.0
    saved_hours_per_day: float = 3.0
    school_days: float = 180
    price_per_kwh: float = 4.5
    co2_kg_per_kwh: float = 0.442
    months_per_school_year: float = 9
    national_boards: float = 620000
    household_kwh_per_year: float = 2500.0
    tree_kg_co2_per_year: float = 21.0
    car_kg_co2_per_km: float = 0.12


def energy_saved_kwh(boards: float, active_w: float, sleep_w: float, hours: float, days: float) -> float:
    """The formula from the project brief."""
    return boards * max(active_w - sleep_w, 0.0) * hours * days / 1000.0


def equivalents(kwh: float, co2_kg: float, inp: CalculatorInput) -> dict:
    return {
        "households_year": kwh / inp.household_kwh_per_year if inp.household_kwh_per_year else 0.0,
        "trees_year": co2_kg / inp.tree_kg_co2_per_year if inp.tree_kg_co2_per_year else 0.0,
        "car_km": co2_kg / inp.car_kg_co2_per_km if inp.car_kg_co2_per_km else 0.0,
    }


def calculate(inp: CalculatorInput) -> dict:
    """Return daily / monthly / annual / nationwide estimates."""
    daily = energy_saved_kwh(inp.boards, inp.active_w, inp.sleep_w, inp.saved_hours_per_day, 1)
    annual = energy_saved_kwh(inp.boards, inp.active_w, inp.sleep_w, inp.saved_hours_per_day, inp.school_days)
    monthly = annual / inp.months_per_school_year if inp.months_per_school_year else 0.0
    national = energy_saved_kwh(inp.national_boards, inp.active_w, inp.sleep_w,
                                inp.saved_hours_per_day, inp.school_days)

    def money(kwh: float) -> float:
        return kwh * inp.price_per_kwh

    def co2(kwh: float) -> float:
        return kwh * inp.co2_kg_per_kwh

    return {
        "label": "estimate",
        "input": asdict(inp),
        "daily": {"kwh": daily, "money": money(daily), "co2_kg": co2(daily)},
        "monthly": {"kwh": monthly, "money": money(monthly), "co2_kg": co2(monthly)},
        "annual": {"kwh": annual, "money": money(annual), "co2_kg": co2(annual),
                   "equivalents": equivalents(annual, co2(annual), inp)},
        "national_annual": {"kwh": national, "money": money(national), "co2_kg": co2(national),
                            "equivalents": equivalents(national, co2(national), inp)},
        "formula": "kWh = boards × (active W − sleep W) × hours × days / 1000",
    }


def interval_saved_wh(seconds: float, active_w: float, sleep_w: float) -> float:
    """Energy saved while one board slept for ``seconds``."""
    return max(active_w - sleep_w, 0.0) * seconds / 3600.0


def sleep_power(energy_cfg: dict, mode: str) -> float:
    return float(energy_cfg["suspend_w"] if mode == "suspend" else energy_cfg["display_off_w"])
