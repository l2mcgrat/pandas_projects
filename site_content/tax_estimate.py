"""Income tax, CPP and EI for an Ontario employee, from the published 2026 rates.

A planning estimate for someone whose only income is employment income and who claims the
basic personal amounts. It is not a tax return: other income, other credits and RRSP
deductions are left out, and the Ontario tax reduction (which only matters at low income)
is not modelled.
"""

from __future__ import annotations

from typing import Any

__all__ = ["PARAMETERS", "SOURCES", "annual", "health_premium", "marginal_rates", "pay_period"]

INF = float("inf")
PARAMETERS: dict[int, dict[str, Any]] = {
    2026: {
        "federal": {
            "brackets": ((58_523, 0.14), (117_045, 0.205), (181_440, 0.26), (258_482, 0.29), (INF, 0.33)),
            "basicPersonal": 16_452, "basicPersonalFloor": 14_829,  # the amount shrinks between the top two thresholds
            "employmentAmount": 1_501,  # 2025's $1,471 indexed by 2.0%; not confirmed against a CRA page
        },
        "ontario": {
            "brackets": ((53_891, 0.0505), (107_785, 0.0915), (150_000, 0.1116), (220_000, 0.1216), (INF, 0.1316)),
            "basicPersonal": 12_989,
            "surtax": ((5_818, 0.20), (7_446, 0.36)),  # on basic Ontario tax above each threshold
        },
        "cpp": {"rate": 0.0595, "baseRate": 0.0495, "exemption": 3_500, "ceiling": 74_600, "max": 4_230.45,
                "secondRate": 0.04, "secondCeiling": 85_000, "secondMax": 416.00},
        "ei": {"rate": 0.0163, "ceiling": 68_900, "max": 1_123.07},
    },
}
SOURCES = (
    ("Federal brackets, basic personal amount, CPP and EI for 2026", "https://www.mytaxcalculator.ca/tax-facts-2026"),
    ("Ontario brackets, basic personal amount, surtax and health premium for 2026", "https://wealthscale.ca/tax/ontario-tax-brackets/"),
    ("Payroll method (CRA T4127, Payroll Deductions Formulas)",
     "https://www.canada.ca/en/revenue-agency/services/forms-publications/payroll/t4127-payroll-deductions-formulas.html"),
)


def _bracket_tax(amount: float, brackets: tuple[tuple[float, float], ...]) -> float:
    tax, floor = 0.0, 0.0
    for ceiling, rate in brackets:
        if amount <= floor:
            break
        tax += (min(amount, ceiling) - floor) * rate
        floor = ceiling
    return tax


def health_premium(taxable: float) -> float:
    """Ontario Health Premium. The bands are fixed in law and are not indexed."""
    for floor, base, rate, cap in ((200_000, 750, 0.25, 900), (72_000, 600, 0.25, 750), (48_000, 450, 0.25, 600),
                                   (36_000, 300, 0.06, 450), (20_000, 0, 0.06, 300)):
        if taxable > floor:
            return min(cap, base + rate * (taxable - floor))
    return 0.0


def _basic_personal(taxable: float, federal: dict[str, Any]) -> float:
    low, high = federal["brackets"][2][0], federal["brackets"][3][0]
    if taxable <= low:
        return federal["basicPersonal"]
    if taxable >= high:
        return federal["basicPersonalFloor"]
    return federal["basicPersonal"] - (taxable - low) * (federal["basicPersonal"] - federal["basicPersonalFloor"]) / (high - low)


def _income_tax(taxable: float, cpp_base: float, ei: float, employment: float, p: dict[str, Any]) -> dict[str, float]:
    fed, ont = p["federal"], p["ontario"]
    low = fed["brackets"][0][1]
    federal = max(0.0, _bracket_tax(taxable, fed["brackets"])
                  - low * (_basic_personal(taxable, fed) + cpp_base + ei + min(fed["employmentAmount"], employment)))
    basic = max(0.0, _bracket_tax(taxable, ont["brackets"]) - ont["brackets"][0][1] * (ont["basicPersonal"] + cpp_base + ei))
    surtax = sum(rate * max(0.0, basic - threshold) for threshold, rate in ont["surtax"])
    premium = health_premium(taxable)
    return {"federal": federal, "ontarioBasic": basic, "ontarioSurtax": surtax, "healthPremium": premium,
            "ontario": basic + surtax + premium}


def annual(income: float, year: int = 2026, pension: float = 0.0) -> dict[str, float]:
    """A year of employment income: CPP, EI, federal and Ontario income tax, and what is left."""
    p = PARAMETERS[year]
    cpp, ei = p["cpp"], p["ei"]
    first = min(cpp["max"], max(0.0, min(income, cpp["ceiling"]) - cpp["exemption"]) * cpp["rate"])
    second = min(cpp["secondMax"], max(0.0, min(income, cpp["secondCeiling"]) - cpp["ceiling"]) * cpp["secondRate"])
    premium = min(ei["max"], min(income, ei["ceiling"]) * ei["rate"])
    base = first * cpp["baseRate"] / cpp["rate"]  # earns a credit; the rest of CPP is deducted from income
    taxable = max(0.0, income - (first - base) - second - pension)
    tax = {name: round(value, 2) for name, value in _income_tax(taxable, base, premium, income, p).items()}
    tax["ontario"] = round(tax["ontarioBasic"] + tax["ontarioSurtax"] + tax["healthPremium"], 2)
    first, second, premium = round(first, 2), round(second, 2), round(premium, 2)
    income_tax = round(tax["federal"] + tax["ontario"], 2)
    result = {"income": income, "taxable": taxable, "cpp": first + second, "ei": premium, **tax, "incomeTax": income_tax,
              "allDeductions": income_tax + first + second + premium, "net": income - income_tax - first - second - premium - pension}
    result["averageTaxRate"] = income_tax / income if income else 0.0
    return {key: round(value, 4 if key.endswith("Rate") else 2) for key, value in result.items()}


def marginal_rates(income: float, year: int = 2026, step: float = 100.0) -> dict[str, float]:
    """Share of the next $100 of pay that goes to income tax, and to income tax plus CPP and EI."""
    here, there = annual(income, year), annual(income + step, year)
    return {"incomeTax": round((there["incomeTax"] - here["incomeTax"]) / step, 4),
            "allDeductions": round((there["allDeductions"] - here["allDeductions"]) / step, 4)}


def pay_period(gross: float, cpp: float, ei: float, periods: int = 52, year: int = 2026, pension: float = 0.0) -> dict[str, float]:
    """Income tax a payroll system withholds for one pay period, by the CRA's annualising method.

    The period is treated as if every period of the year paid the same, so a week with
    overtime is taxed as though the whole year had that overtime.
    """
    p = PARAMETERS[year]
    rate, base_rate = p["cpp"]["rate"], p["cpp"]["baseRate"]
    taxable = max(0.0, periods * (gross - pension - cpp * (rate - base_rate) / rate))
    credit_cpp = min(periods * cpp * base_rate / rate, p["cpp"]["max"] * base_rate / rate)
    credit_ei = min(periods * ei, p["ei"]["max"])
    tax = _income_tax(taxable, credit_cpp, credit_ei, periods * gross, p)
    return {"annualTaxable": round(taxable, 2), "federal": round(tax["federal"] / periods, 2),
            "ontario": round(tax["ontario"] / periods, 2), "total": round((tax["federal"] + tax["ontario"]) / periods, 2)}
