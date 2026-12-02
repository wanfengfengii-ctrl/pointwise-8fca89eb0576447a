from dataclasses import dataclass
from fractions import Fraction

from desk.store import BadInput


def parse_level(raw):
    if isinstance(raw, bool) or not isinstance(raw, (int, str, Fraction)):
        raise BadInput('亮度须为整数、十进制或分数')
    try:
        level = Fraction(raw)
    except (ValueError, ZeroDivisionError) as error:
        raise BadInput('亮度须为有效有理数') from error
    if not 0 <= level <= 100:
        raise BadInput('亮度须在 0 至 100 之间')
    return level


def encode_level(level):
    return str(level)


def decode_level(raw):
    return parse_level(raw)


@dataclass(frozen=True)
class Calibration:
    low: Fraction
    high: Fraction
    baseline: Fraction

    def __post_init__(self):
        for key in ('low', 'high', 'baseline'):
            object.__setattr__(self, key, parse_level(getattr(self, key)))
        if self.low > self.high:
            raise BadInput('标定下界不能高于上界')
        if not self.contains(self.baseline):
            raise BadInput('标定基准须在灯道范围内')

    def contains(self, level):
        return self.low <= level <= self.high
