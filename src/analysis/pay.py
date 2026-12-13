from math import isfinite
from statistics import median, quantiles


FACTORS = {
    unit: factor
    for factor, units in [
        (1, ("annual", "annually", "annum", "year", "yearly", "pa")),
        (2080, ("hourly", "hour", "hr")),
        (12, ("monthly", "month", "mo")),
        (52, ("weekly", "week", "wk")),
    ]
    for unit in units
}


def unit(hint):
    key = str(hint or "").strip().casefold().removeprefix("per ").lstrip("/")
    return FACTORS.get(key)


def normalise_to_annual(low, high, hint="annual"):
    factor = unit(hint)
    if not factor:
        return None
    values = []
    for value in (low, high):
        if value is None or value == "":
            continue
        try:
            number = float(value)
        except (ValueError, TypeError, OverflowError):
            return None
        if isinstance(value, bool) or not isfinite(number * factor) or number <= 0:
            return None
        values.append(number)
    if values and values[0] <= values[-1]:
        return median(values) * factor


def annual_pay(row, currency=None):
    if row.get("salary_is_predicted") or row.get("pay_excluded"):
        return None
    if currency and row.get("currency") and row["currency"].upper() != currency:
        return None
    return normalise_to_annual(
        row.get("salary_min"), row.get("salary_max"), row.get("period", "annual")
    )


def pay_stats(rows: list, currency=None) -> dict:
    values = [annual_pay(r, currency) for r in rows]
    data = [v for v in values if v]
    share = len(data) / len(rows) if rows else 0
    if len(data) >= 4:
        a, _, b = quantiles(data, n=4, method="inclusive")
        data = [v for v in data if a - 1.5 * (b - a) <= v <= b + 1.5 * (b - a)]
    q = (
        quantiles(data, n=4, method="inclusive")
        if len(data) > 1
        else (data or [None]) * 3
    )
    return dict(n=len(data), p25=q[0], median=q[1], p75=q[2], disclosure_share=share)
