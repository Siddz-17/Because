from src.common.money import Money


def test_from_major_is_exact():
    assert Money.from_major("0.10") + Money.from_major("0.20") == Money(30)
