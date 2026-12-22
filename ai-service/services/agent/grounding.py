"""Reject replies that quote prices or specs the tools never returned."""
import re

MONEY = re.compile(r"(?:₹|\bINR\b|\bRs\.?)\s*(\d[\d,]*(?:\.\d+)?)\s*(k\b|lakhs?\b)?", re.I)
BARE = re.compile(r"(?<![\w.,-])(\d{1,3}(?:,\d{2,3})+|\d{4,})(?![\w,]|\.\d|\s*(?:mah|gb|tb|kg|g|hz|mp|hours?|hrs?)\b)"
                  r"|(?<![\w.,-])(\d+(?:\.\d+)?)\s*k\b", re.I)
SPEC = re.compile(r"(?<![\w.,])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(gb|tb|kg|g|mah|hours?|hrs?|stars?)\b", re.I)
SCALE = {"gb": ("gb", 1), "tb": ("gb", 1024), "kg": ("g", 1000), "g": ("g", 1), "mah": ("mah", 1),
         "hour": ("hour", 1), "hours": ("hour", 1), "hr": ("hour", 1), "hrs": ("hour", 1),
         "star": ("star", 1), "stars": ("star", 1)}


# Some models group digits with a narrow or non-breaking space, as in "35 990".
GROUP = re.compile(r"(?<=\d)[\u00a0\u2009\u202f](?=\d{3}(?!\d))")


def _number(text, suffix=""):
    scale = 1000 if suffix.lower() == "k" else 100_000 if suffix else 1
    return float(text.replace(",", "")) * scale


def _close(value, allowed):
    # Replies may round a price or a weight. Half a percent covers "about ₹58,000" for 57,990.
    return any(abs(value - other) <= max(0.005 * other, 0.05) for other in allowed)


class Evidence:
    """Every figure the reply may quote, gathered from tool results and the shopper's own words."""

    def __init__(self):
        self.prices, self.specs = set(), {}

    def read(self, text):
        text = GROUP.sub(",", text)
        for match in MONEY.finditer(text):
            self.prices.add(_number(match[1], match[2] or ""))
        for match in BARE.finditer(text):
            self.prices.add(_number(match[1]) if match[1] else _number(match[2], "k"))
        for match in SPEC.finditer(text):
            unit, scale = SCALE[match[2].lower()]
            self.specs.setdefault(unit, set()).add(float(match[1].replace(",", "")) * scale)

    def add(self, value, unit=None):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            (self.prices if unit is None else self.specs.setdefault(unit, set())).add(float(value))

    def unsupported(self, reply):
        prices = sorted(self.prices)
        # "₹3,000 more" is arithmetic on two known prices, not an invention.
        known = prices + [high - low for i, low in enumerate(prices) for high in prices[i + 1:]]
        found = []
        claimed = Evidence()
        claimed.read(reply)
        found += [f"₹{value:,.0f}" for value in sorted(claimed.prices) if not _close(value, known)]
        for unit, values in claimed.specs.items():
            have = sorted(self.specs.get(unit, ()))
            have += [high - low for i, low in enumerate(have) for high in have[i + 1:]]
            found += [f"{value:g} {unit}" for value in sorted(values) if not _close(value, have)]
        return found
