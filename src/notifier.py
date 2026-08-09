import requests
from typing import Dict, Any, List

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, MAX_PURCHASE_CASH
from src.db import record_notification, has_been_notified


def format_telegram_message(
    candidate: Dict[str, Any],
    highlights: List[str],
    notification_type: str = "new_candidate"
) -> str:
    """
    Format property alert into rich Markdown v3.1 with explicit cash breakdown,
    3-score breakdown (Financial, Quality, Preferences), and preference highlights.
    """
    address = candidate.get("address") or candidate.get("title") or "Edinburgh Property"
    url = candidate.get("url", "")
    epc = candidate.get("epc_rating", "N/A")
    listing_price_text = candidate.get("listing_price_text") or "N/A"
    price_type = str(candidate.get("price_type", "unknown")).upper().replace("_", " ")

    hr_val = candidate.get("hr_valuation", 0)
    est_offer = candidate.get("estimated_offer", 0.0)
    mortgage_amt = candidate.get("mortgage_amount", 0.0)
    ltv = int(candidate.get("mortgage_ltv", 0.95) * 100)
    cash_purchase = candidate.get("cash_to_purchase", 0.0)
    lbtt = candidate.get("lbtt", 0.0)
    legal = candidate.get("legal_fee", 1800.0)
    cash_req = candidate.get("cash_required", 0.0)
    affordability = candidate.get("affordability_state", "UNAFFORDABLE")
    val_source = candidate.get("valuation_source", "regex").upper()
    data_quality = candidate.get("data_quality", "MEDIUM")

    fin_score = candidate.get("financial_score", 0.0)
    qual_score = candidate.get("quality_score", 0.0)
    pref_score = candidate.get("preference_score", 0.0)
    overall_score = candidate.get("overall_score", 0.0)

    val_premium = candidate.get("valuation_premium_percent")
    price_m2 = candidate.get("price_per_m2")
    floor_area = candidate.get("floor_area_m2")
    report_date = candidate.get("report_date", "")

    # Calculate human-readable valuation premium vs asking
    val_diff_str = ""
    if val_premium is not None and val_premium != 0.0:
        sign = "+" if val_premium > 0 else ""
        val_diff_str = f" ({sign}{val_premium:.1f}% vs listing)"

    m2_str = f" | {floor_area} m² (£{price_m2:,.2f}/m²)" if (floor_area and price_m2) else ""
    date_str = f" (Report Date: {report_date})" if report_date else ""

    # Header badge based on notification_type and affordability_state
    if notification_type == "price_drop":
        badge = "🔻 PRICE DROP CANDIDATE ALERT!"
    elif notification_type == "became_affordable":
        badge = "✨ PROPERTY BECAME AFFORDABLE!"
    elif notification_type == "valuation_change":
        badge = "🔄 HOME REPORT VALUATION UPDATED!"
    else:
        badge = "🟢 STRONG CANDIDATE" if affordability == "AFFORDABLE" else "🟡 NEAR LIMIT CANDIDATE"

    highlights_formatted = "\n".join([f"  • {h}" for h in highlights]) if highlights else "  • Fits First Time Buyer cash parameters."

    msg = (
        f"{badge} (Overall: {overall_score}/100)\n"
        f"📊 *Score Breakdown:* 💷 Financial: {fin_score:.0f} | 🏠 Quality: {qual_score:.0f} | ❤️ Preferences: {pref_score:.0f}\n\n"
        f"📍 *Address:* [{address}]({url})\n"
        f"🏷️ *Asking Price:* {listing_price_text} ({price_type})\n"
        f"📋 *Home Report Valuation:* £{hr_val:,}{val_diff_str}{m2_str}{date_str}\n"
        f"🎯 *Simulated Offer (HR+5%):* £{est_offer:,.2f}\n"
        f"⚡ *EPC Rating:* {epc}  *(Valuation Source: {val_source} | Quality: {data_quality})*\n\n"
        f"💡 *WHY THIS PROPERTY IS INTERESTING:*\n"
        f"{highlights_formatted}\n\n"
        f"💰 *UPFRONT CASH BREAKDOWN (First Time Buyer):*\n"
        f"  • Cash toward purchase (Deposit + Premium): £{cash_purchase:,.2f}\n"
        f"  • Scottish LBTT Tax: £{lbtt:,.2f}\n"
        f"  • Legal Fee Estimate: £{legal:,.2f}\n"
        f"  ----------------------------------------\n"
        f"  • *TOTAL CASH REQUIRED:* £{cash_req:,.2f}  (Limit: £{MAX_PURCHASE_CASH:,.2f})\n\n"
        f"🏦 *Estimated Mortgage:* £{mortgage_amt:,.2f} ({ltv}% of HR valuation @ 4.5% interest)\n\n"
        f"🔗 [View Listing on ESPC]({url})"
    )
    return msg


def send_candidate_notification(
    candidate: Dict[str, Any],
    highlights: List[str],
    notification_type: str = "new_candidate",
    dry_run: bool = False,
    db_path=None
) -> bool:
    """
    Send Markdown alert via Telegram Bot API with notification type idempotency.
    """
    prop_id = candidate["property_id"]

    if has_been_notified(prop_id, notification_type, db_path=db_path):
        print(f"[Notifier] Property #{prop_id} has already been notified for '{notification_type}'. Skipping duplicate.")
        return True

    message = format_telegram_message(candidate, highlights, notification_type=notification_type)

    if dry_run or not TELEGRAM_BOT_TOKEN or TELEGRAM_BOT_TOKEN == "your_telegram_bot_token_here":
        mode_str = "[DRY-RUN]" if dry_run else "[NO-TOKEN]"
        print(f"[Notifier] {mode_str} Telegram alert ({notification_type}) for Property #{prop_id}:")
        print("==================================================================")
        print(message)
        print("==================================================================")
        if not dry_run:
            record_notification(prop_id, notification_type, "dry_run_id", db_path=db_path)
        return True

    api_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown",
        "disable_web_page_preview": False
    }

    try:
        r = requests.post(api_url, json=payload, timeout=10)
        if r.status_code == 200:
            res_data = r.json()
            msg_id = str(res_data.get("result", {}).get("message_id", ""))
            print(f"[Notifier] Telegram alert ({notification_type}) sent successfully for Property #{prop_id}")
            record_notification(prop_id, notification_type, msg_id, db_path=db_path)
            return True
        else:
            print(f"[Notifier] Telegram API error for Property #{prop_id}. Status: {r.status_code}, Text: {r.text}")
            return False
    except Exception as e:
        print(f"[Notifier] Error sending Telegram alert: {e}")
        return False
