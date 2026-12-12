"""Scottish first-time-buyer LBTT (bands from 2026-12 repo config; check against revenue.scot before relying on it)."""

FTB_LBTT_NIL_RATE = 200000.0
FTB_LBTT_BRACKETS = [
    (200000.0, 250000.0, 0.02),
    (250000.0, 325000.0, 0.05),
    (325000.0, 750000.0, 0.10),
    (750000.0, float("inf"), 0.12),
]


def calculate_ftb_lbtt(purchase_price: float) -> float:
    """LBTT for an eligible first-time buyer: nil rate up to £200,000, then progressive bands."""
    if purchase_price <= FTB_LBTT_NIL_RATE:
        return 0.0
    total = sum((min(purchase_price, upper) - lower) * rate
                for lower, upper, rate in FTB_LBTT_BRACKETS if purchase_price > lower)
    return round(total, 2)
