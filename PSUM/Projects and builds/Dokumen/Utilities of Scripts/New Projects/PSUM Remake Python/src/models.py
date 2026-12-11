from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
import re


def number(value):
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip().replace(',', '.')
    match = re.fullmatch(r'([+-]?\d+(?:\.\d+)?)\s*(?:mWh|Wh|mV|V|%|°?\s*C)?', text, re.I)
    if not match:
        return None
    result = float(match[1])
    return result if math.isfinite(result) else None


def count(value):
    value = number(value)
    return int(value) if value is not None and value >= 0 and value.is_integer() else None


def cycles(value):
    matches = re.findall(r'Battery\s*(\d+)\s*:\s*(\d+)', str(value), re.I)
    return {int(i): int(n) for i, n in matches} if matches else ({0: count(value)} if count(value) is not None else {})


def capacity(value, unit='mWh'):
    n = number(value)
    if n is None or n < 0 or n == 4294967295:
        return None
    if re.search(r'(?<!m)Wh', str(value), re.I):
        return n * 1000
    return n if unit == 'mWh' else n * 1000


def temperature(value):
    n = number(value)
    if n is not None and n >= 200 and 'c' not in str(value).lower():
        n /= 10
    return n if n is not None and -40 <= n <= 100 else None


@dataclass
class Battery:
    key: str
    source: str
    name: str = 'Battery'
    manufacturer: str = 'Unknown'
    design: float | None = None
    full: float | None = None
    remaining: float | None = None
    charge: float | None = None
    cycles: int | None = None
    temp: float | None = None
    voltage: float | None = None
    status: str = 'Unknown'
    raw: dict = field(default_factory=dict)

    @property
    def health(self):
        if self.design is None or self.full is None or self.design <= 0:
            return None
        h = self.full / self.design * 100
        return h if math.isfinite(h) and 0 <= h <= 150 else None


@dataclass
class Snapshot:
    taken: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    batteries: list = field(default_factory=list)
    providers: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    data: dict = field(default_factory=dict)
    demo: bool = False
