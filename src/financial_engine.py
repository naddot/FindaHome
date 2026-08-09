import math
from typing import Dict, Any, Optional

from config import (
    MAX_PURCHASE_CASH,
    NEAR_LIMIT_BUFFER,
    LEGAL_FEE_ESTIMATE,
    OFFER_PREMIUM_PERCENT,
    DEFAULT_LTV_LIMIT,
    MAX_LENDER_MORTGAGE,
    FTB_LBTT_NIL_RATE,
    FTB_LBTT_BRACKETS
)


def calculate_ftb_lbtt(purchase_price: float) -> float:
    """
    Calculate Scottish Land & Buildings Transaction Tax (LBTT) for an eligible First Time Buyer.
    Nil-rate band threshold is £200,000.
    Standard progressive tax brackets apply thereafter.
    """
    if purchase_price <= FTB_LBTT_NIL_RATE:
        return 0.0

    total_lbtt = 0.0
    for lower, upper, rate in FTB_LBTT_BRACKETS:
        if purchase_price > lower:
            taxable_amount = min(purchase_price, upper) - lower
            if taxable_amount > 0:
                total_lbtt += taxable_amount * rate

    return round(total_lbtt, 2)


def calculate_estimated_mortgage_payment(
    borrowing_amount: float,
    annual_interest_rate: float = 0.045,
    term_years: int = 30
) -> float:
    """
    Calculate estimated monthly repayment (principal + interest) for mortgage principal.
    Default parameters: 4.5% interest rate over a 30-year term.
    """
    if borrowing_amount <= 0:
        return 0.0

    monthly_rate = annual_interest_rate / 12.0
    num_payments = term_years * 12

    monthly_payment = (
        borrowing_amount
        * (monthly_rate * (1 + monthly_rate) ** num_payments)
        / ((1 + monthly_rate) ** num_payments - 1)
    )
    return round(monthly_payment, 2)


def evaluate_financial_model(
    hr_valuation: int,
    listing_price: Optional[int] = None,
    floor_area_m2: Optional[float] = None,
    offer_premium_pct: float = OFFER_PREMIUM_PERCENT,
    ltv_limit: float = DEFAULT_LTV_LIMIT,
    legal_fee: float = LEGAL_FEE_ESTIMATE,
    max_cash: float = MAX_PURCHASE_CASH,
    near_limit_buffer: float = NEAR_LIMIT_BUFFER,
    max_lender_mortgage: Optional[float] = MAX_LENDER_MORTGAGE
) -> Dict[str, Any]:
    """
    Execute updated Scottish financial model v2.2:
    1. Estimated Offer = HR Valuation * (1 + offer_premium_pct/100)
    2. Mortgage Amount = min(LTV * HR Valuation, max_lender_mortgage) if cap present else LTV * HR Valuation
    3. Cash to Purchase = Estimated Offer - Mortgage
    4. LBTT Tax (£200k FTB nil-rate threshold)
    5. Cash Required = Cash to Purchase + LBTT + Legal Fee
    6. Strict Affordability State:
       - AFFORDABLE: cash_required <= max_cash (£21k)
       - NEAR_LIMIT: max_cash < cash_required <= max_cash + near_limit_buffer (£21k-£23k)
       - UNAFFORDABLE: cash_required > max_cash + near_limit_buffer (> £23k)
    7. Unit Price Metrics: price_per_m2, valuation_per_m2, valuation_premium_percent
    8. Snapshot parameter fields included in output.
    """
    if hr_valuation <= 0:
        return {
            "hr_valuation": 0,
            "estimated_offer": 0.0,
            "mortgage_amount": 0.0,
            "mortgage_ltv": ltv_limit,
            "cash_to_purchase": 0.0,
            "cash_required": float("inf"),
            "valuation_to_listing_ratio": None,
            "valuation_premium_percent": None,
            "offer_to_valuation_ratio": None,
            "price_per_m2": None,
            "valuation_per_m2": None,
            "affordability_state": "UNAFFORDABLE",
            "monthly_mortgage": 0.0,
            "lbtt": 0.0,
            "legal_fee": legal_fee,
            "offer_premium_percent": offer_premium_pct,
            "ltv_limit": ltv_limit,
            "cash_ceiling": max_cash
        }

    # 1. Estimated Offer Simulation (HR + 5%)
    estimated_offer = hr_valuation * (1.0 + (offer_premium_pct / 100.0))

    # 2. Mortgage Amount (LTV limit check)
    raw_mortgage = hr_valuation * ltv_limit
    if max_lender_mortgage is not None:
        max_mortgage = min(raw_mortgage, max_lender_mortgage)
    else:
        max_mortgage = raw_mortgage

    # 3. Cash to Purchase (Overbid + Deposit)
    cash_to_purchase = max(0.0, estimated_offer - max_mortgage)

    # 4. Scottish FTB LBTT Tax
    lbtt = calculate_ftb_lbtt(estimated_offer)

    # 5. Total Upfront Cash Required
    cash_required = cash_to_purchase + lbtt + legal_fee

    # 6. Strict Boundary Affordability State
    if cash_required <= max_cash:
        affordability_state = "AFFORDABLE"
    elif cash_required <= (max_cash + near_limit_buffer):
        affordability_state = "NEAR_LIMIT"
    else:
        affordability_state = "UNAFFORDABLE"

    # 7. Financial Ratios & Valuation Premium
    val_to_listing_ratio = None
    val_premium_pct = None
    if listing_price and listing_price > 0:
        val_to_listing_ratio = round(hr_valuation / float(listing_price), 4)
        val_premium_pct = round(((float(hr_valuation) / float(listing_price)) - 1.0) * 100.0, 1)

    offer_to_val_ratio = round(estimated_offer / float(hr_valuation), 4)

    price_per_m2 = None
    valuation_per_m2 = None
    if floor_area_m2 and floor_area_m2 > 0:
        price_per_m2 = round(estimated_offer / floor_area_m2, 2)
        valuation_per_m2 = round(hr_valuation / floor_area_m2, 2)

    # 8. Monthly Repayment
    monthly_mortgage = calculate_estimated_mortgage_payment(max_mortgage)

    return {
        "hr_valuation": hr_valuation,
        "estimated_offer": round(estimated_offer, 2),
        "mortgage_amount": round(max_mortgage, 2),
        "mortgage_ltv": ltv_limit,
        "cash_to_purchase": round(cash_to_purchase, 2),
        "lbtt": round(lbtt, 2),
        "legal_fee": round(legal_fee, 2),
        "cash_required": round(cash_required, 2),
        "valuation_to_listing_ratio": val_to_listing_ratio,
        "valuation_premium_percent": val_premium_pct,
        "offer_to_valuation_ratio": offer_to_val_ratio,
        "price_per_m2": price_per_m2,
        "valuation_per_m2": valuation_per_m2,
        "affordability_state": affordability_state,
        "monthly_mortgage": monthly_mortgage,
        "offer_premium_percent": offer_premium_pct,
        "ltv_limit": ltv_limit,
        "cash_ceiling": max_cash
    }
