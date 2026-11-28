from decimal import Decimal

DEFAULT_RATES = {
    "JPY": Decimal("0.21"),
    "USD": Decimal("32.0"),
    "EUR": Decimal("35.0"),
    "KRW": Decimal("0.023"),
}


def get_spot_rate(currency_code: str, manual_rate: float | None = None) -> Decimal:
    if manual_rate is not None and manual_rate > 0:
        return Decimal(str(manual_rate))
    code = currency_code.upper()
    if code not in DEFAULT_RATES:
        raise ValueError(f"不支援的幣別：{currency_code}")
    return DEFAULT_RATES[code]
    