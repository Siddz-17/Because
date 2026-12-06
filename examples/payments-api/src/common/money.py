"""Money is always an integer number of minor units (cents). See the decision vault."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Money:
    minor_units: int
    currency: str = "USD"

    def __add__(self, other: "Money") -> "Money":
        if other.currency != self.currency:
            raise ValueError("currency mismatch")
        return Money(self.minor_units + other.minor_units, self.currency)

    @classmethod
    def from_major(cls, major: str, currency: str = "USD") -> "Money":
        whole, _, frac = major.partition(".")
        return cls(int(whole) * 100 + int((frac + "00")[:2]), currency)
