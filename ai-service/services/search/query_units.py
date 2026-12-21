"""Conservative unit conversions for catalog specifications and user queries."""
import re
from decimal import Decimal

MEMORY = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(mb|gb|tb|mib|gib|tib)\b", re.I)
MEASURE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g|lbs?|mah|ah)\b", re.I)
UNITS = {"mb": 1/1024, "gb": 1, "tb": 1024, "kg": 1000, "g": 1,
         "lb": 453.59237, "lbs": 453.59237, "mah": 1, "ah": 1000}


def amount_in_base_units(match):
    unit = match[2].lower().replace("ib", "b")
    value = Decimal(match[1]) * Decimal(str(UNITS[unit]))
    if value > 10**15:
        raise ValueError("Specification exceeds supported range")
    return float(value)


def capacity(text):
    match = MEMORY.search(str(text))
    if match:
        return amount_in_base_units(match)


def measurement(text, field):
    for match in MEASURE.finditer(str(text)):
        if (match[2].lower() in ("ah", "mah")) == (field == "battery"):
            return amount_in_base_units(match)
