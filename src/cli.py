import argparse
import os
import sys
import yaml
from pathlib import Path
from datetime import datetime

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).parent.parent.resolve()
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from config import (
    GEMINI_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID,
    MAX_PURCHASE_CASH, DEFAULT_LTV_LIMIT, OFFER_PREMIUM_PERCENT,
    MIN_BEDROOMS, MIN_FLOOR_AREA_M2, MAX_COUNCIL_TAX_BAND,
    PREFERRED_NEIGHBORHOODS, PREFERENCES_YAML_PATH, DB_PATH
)
from src.db import (
    init_db, get_system_stats, get_top_candidates,
    get_property_details, search_properties, cleanup_stale_listings
)
from src.explainer import explain_property
from src.main import run_pipeline


def print_banner():
    print("🏠 \033[1mEdinburgh Property Discovery Engine v3.3\033[0m")
    print("────────────────────────────────────────────────────────\n")


def cmd_status(args):
    """Output operational dashboard summary."""
    init_db()
    stats = get_system_stats()

    gemini_status = "Connected ✅" if GEMINI_API_KEY else "Missing ❌"
    telegram_status = "Connected ✅" if (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID) else "Missing ❌"
    db_status = "Healthy ✅" if DB_PATH.exists() else "Not Found ❌"

    print_banner()
    print("📊 OPERATIONAL DASHBOARD")
    print("────────────────────────────────────────────────────────")
    print(f"  Last Scan Time:      {stats.get('last_updated', 'Never')}")
    print(f"  Listings Checked:    {stats.get('total_properties', 0):,}")
    print(f"  Active Listings:     {stats.get('active_properties', 0):,}")
    print(f"  Pending Evaluation:  {stats.get('pending_properties', 0):,}")
    print(f"  Disqualified:        {stats.get('disqualified_properties', 0):,}")
    print(f"  Affordable Matches:  {stats.get('affordable_count', 0):,} 🟢")
    print(f"  Near Limit Matches:  {stats.get('near_limit_count', 0):,} 🟡")
    print(f"  Notifications Sent:  {stats.get('notifications_sent', 0):,} 📩")
    print("────────────────────────────────────────────────────────")
    print("🔧 INFRASTRUCTURE STATUS")
    print(f"  Database SQLite:     {db_status}")
    print(f"  Telegram Bot API:    {telegram_status}")
    print(f"  Gemini Flash API:    {gemini_status}")
    print("────────────────────────────────────────────────────────\n")


def cmd_candidates(args):
    """Output high-yield formatted candidates cards."""
    init_db()
    limit = args.limit or 5
    top = get_top_candidates(limit=limit)

    print_banner()
    print(f"🥇 EDINBURGH TOP PROPERTY CANDIDATES (Top {len(top)})")
    print("────────────────────────────────────────────────────────\n")

    if not top:
        print("  No candidate properties currently match your criteria.")
        print("  Run `./property-engine scan` to discover new listings.\n")
        return

    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]

    for idx, cand in enumerate(top):
        c_dict = dict(cand)
        medal = medals[idx] if idx < len(medals) else f"#{idx+1}"
        pid = c_dict.get("property_id") or c_dict.get("id")
        title = c_dict.get("title") or "Property Listing"
        price_val = c_dict.get("listing_price", 0)
        price_text = f"£{price_val:,}" if price_val else (c_dict.get("listing_price_text") or "").strip().split("\n")[0]
        hr_val = c_dict.get("hr_valuation", 0)
        premium = c_dict.get("valuation_premium_percent")
        cash = c_dict.get("cash_required", 0.0)
        score = c_dict.get("score")
        if score is None:
            score = c_dict.get("overall_score", 0.0)
        area = c_dict.get("floor_area_m2")
        beds = c_dict.get("bedrooms")
        epc = c_dict.get("epc_rating", "Unknown")
        tax = c_dict.get("council_tax_band", "Unknown")
        fin_s = c_dict.get("financial_score") or 0.0
        qual_s = c_dict.get("quality_score") or 0.0
        pref_s = c_dict.get("preference_score") or 0.0

        prem_str = f" (+{premium:.1f}% vs listing)" if premium else ""
        area_str = f" · {area}m²" if area else ""
        bed_str = f"{beds} bed" if beds else "Flat"

        print(f"{medal} [{pid}] {title}")
        print(f"   {bed_str}{area_str} · {price_text}")
        print(f"   HR valuation: £{hr_val:,}{prem_str}\n")
        print(f"   Overall Score:  \033[1m{score if score is not None else 0.0}/100\033[0m")
        print(f"   Financial:      {fin_s}/100")
        print(f"   Quality:        {qual_s}/100")
        print(f"   Preference:     {pref_s}/100\n")
        print(f"   Cash required:  £{cash:,.2f}")
        print(f"   EPC:            {epc}")
        print(f"   Council Tax:    Band {str(tax).upper()}")

        exp = explain_property(str(pid))
        if exp and exp.get("why_interesting"):
            print("\n   ✨ Why interesting:")
            for item in exp["why_interesting"]:
                print(f"   • {item}")

        print("\n────────────────────────────────────────────────────────\n")


def cmd_show(args):
    """Output detailed single property report."""
    init_db()
    exp = explain_property(args.target)
    if not exp:
        print(f"❌ Error: Could not find property matching '{args.target}'.")
        return

    det = exp["details"]
    print_banner()
    print(f"🏠 PROPERTY REPORT #{det['property_id']}: {det.get('title')}")
    print(f"URL: {det.get('url')}\n")

    print("📌 LISTING FACTS")
    print(f"  Listing Price:    {det.get('listing_price_text') or '£' + str(det.get('listing_price', 0))}")
    print(f"  Bedrooms:         {det.get('bedrooms', 'N/A')}")
    print(f"  Property Type:    {det.get('property_type', 'flat').title()}")
    print(f"  Floor Level:      {det.get('floor_level', 'unknown').title()}")
    print(f"  Floor Area:       {det.get('floor_area_m2', 'N/A')} m²")
    print(f"  Neighborhood:     {(det.get('neighborhood_canonical') or 'unknown').title()}")

    print("\n📋 HOME REPORT")
    print(f"  Valuation:        £{det.get('hr_valuation', 0):,}")
    print(f"  Report Date:      {det.get('report_date', 'N/A')}")
    print(f"  EPC Rating:       Band {det.get('epc_rating', 'Unknown').upper()}")

    fin = exp["financial_summary"]
    print("\n💷 FINANCIAL MODEL CALCULUS")
    print(f"  Estimated Offer:  £{fin.get('estimated_offer', 0):,.2f}")
    print(f"  Mortgage (95% LTV):£{fin.get('mortgage_amount', 0):,.2f}")
    print(f"  Cash to Purchase: £{fin.get('cash_to_purchase', 0):,.2f}")
    print(f"  LBTT Tax:         £{fin.get('lbtt', 0):,.2f}")
    print(f"  Legal Fee:        £{fin.get('legal_fee', 0):,.2f}")
    print("  ──────────────────────────────────────────")
    state_icon = "🟢" if fin.get("affordability_state") == "AFFORDABLE" else ("🟡" if fin.get("affordability_state") == "NEAR_LIMIT" else "🔴")
    print(f"  Cash Required:    \033[1m£{fin.get('cash_required', 0):,.2f}\033[0m ({state_icon} {fin.get('affordability_state')})")

    scores = exp["scores"]
    print("\n🎯 DECISION SCORES MATRIX")
    print(f"  Overall Score:    \033[1m{scores.get('overall_score')}/100\033[0m")
    print(f"  Financial Score:  {scores.get('financial_score')}/100")
    print(f"  Quality Score:    {scores.get('quality_score')}/100")
    print(f"  Preference Score: {scores.get('preference_score')}/100")

    if exp.get("why_interesting"):
        print("\n✨ WHY IT'S INTERESTING")
        for item in exp["why_interesting"]:
            print(f"  ✓ {item}")

    if exp.get("concerns"):
        print("\n⚠️ CONCERNS & CAVEATS")
        for item in exp["concerns"]:
            print(f"  • {item}")

    print("\n────────────────────────────────────────────────────────\n")


def cmd_explain(args):
    """Output transparent mathematical score calculation & gate reasoning."""
    init_db()
    exp = explain_property(args.target)
    if not exp:
        print(f"❌ Error: Could not find property matching '{args.target}'.")
        return

    det = exp["details"]
    hp = exp["hard_preferences"]
    scores = exp["scores"]

    print_banner()
    print(f"🔍 TRANSPARENT EXPLANATION FOR PROPERTY #{det['property_id']}")
    print(f"Title: {det.get('title')}\n")

    print("🛡️ HARD PREFERENCE GATE EVALUATION")
    print(f"  Status:           \033[1m{hp['status']}\033[0m")
    print(f"  Bedrooms Check:   {hp['checks']['bedrooms']}")
    print(f"  Floor Area Check: {hp['checks']['floor_area']}")
    print(f"  Council Tax Check:{hp['checks']['council_tax']}")
    if hp['reasons']:
        print(f"  Disqualification: {'; '.join(hp['reasons'])}")

    print("\n📊 SCORE MATHEMATICAL FORMULA BREAKDOWN")
    print(f"  Financial Score (50% Weight):  {scores['financial_score']}/100")
    print(f"    • Based on total cash required (£{det.get('cash_required', 0):,.2f}) vs ceiling (£{MAX_PURCHASE_CASH:,.2f})")

    print(f"  Quality Score (25% Weight):    {scores['quality_score']}/100")
    print("    • Weighted blend of EPC rating, Valuation/Listing ratio, Price/m², and Floor Area space")

    print(f"  Preference Score (25% Weight): {scores['preference_score']}/100")

    print("\n  Overall Score Math:")
    print(f"    ({scores['financial_score']} × 0.50) + ({scores['quality_score']} × 0.25) + ({scores['preference_score']} × 0.25)")
    print(f"    = \033[1m{scores['overall_score']}/100\033[0m")
    print("\n────────────────────────────────────────────────────────\n")


def cmd_config_check(args):
    """Human-friendly configuration and credentials validator."""
    print_banner()
    print("🔍 CONFIGURATION VALIDATOR")
    print("────────────────────────────────────────────────────────")

    valid = True

    # 1. API Keys
    if GEMINI_API_KEY:
        print("  ✓ Gemini API Key:            Configured ✅")
    else:
        print("  ✗ Gemini API Key:            Missing (GEMINI_API_KEY in .env) ⚠️")

    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        print("  ✓ Telegram Notifications:     Configured ✅")
    else:
        print("  ✗ Telegram Notifications:     Missing credentials ⚠️")

    # 2. Preferences YAML
    if PREFERENCES_YAML_PATH.exists():
        print("  ✓ Preferences File:           Found (config/preferences.yaml) ✅")
    else:
        print("  ✗ Preferences File:           Missing (config/preferences.yaml) ❌")
        valid = False

    # 3. Parameters
    print(f"  ✓ Maximum Cash Ceiling:       £{MAX_PURCHASE_CASH:,.2f}")
    print(f"  ✓ First Time Buyer Mortgage:  {int(DEFAULT_LTV_LIMIT*100)}% LTV")
    print(f"  ✓ Simulated Offer Premium:    +{OFFER_PREMIUM_PERCENT}%")
    print(f"  ✓ Minimum Bedrooms:          {MIN_BEDROOMS}")
    print(f"  ✓ Minimum Floor Area:         {MIN_FLOOR_AREA_M2} m²")
    print(f"  ✓ Max Council Tax Band:       Band {MAX_COUNCIL_TAX_BAND}")
    print(f"  ✓ Preferred Neighborhoods:    {len(PREFERRED_NEIGHBORHOODS)} areas ({', '.join(PREFERRED_NEIGHBORHOODS[:4])}...)")

    print("────────────────────────────────────────────────────────")
    if valid:
        print("✨ Configuration valid and ready for scan!\n")
    else:
        print("⚠️ Configuration has issues. Please fix them above.\n")


def cmd_setup(args):
    """Interactive CLI setup wizard."""
    print_banner()
    print("🧙 EDINBURGH PROPERTY ENGINE SETUP WIZARD")
    print("────────────────────────────────────────────────────────\n")
    print("Welcome! Let's set up your personal house-hunting criteria.\n")

    try:
        min_beds = input("Minimum bedrooms [default: 2]: ").strip() or "2"
        min_area = input("Minimum floor area in m² [default: 45]: ").strip() or "45"
        max_tax = input("Maximum Council Tax Band (A-H) [default: D]: ").strip().upper() or "D"
        max_cash = input("Maximum cash required in £ [default: 21000]: ").strip() or "21000"
        areas_raw = input("Preferred neighborhoods (comma separated) [default: Leith, Stockbridge, Marchmont, Trinity]: ").strip()

        areas = [a.strip().lower() for a in areas_raw.split(",")] if areas_raw else ["leith", "stockbridge", "marchmont", "trinity"]

        new_config = {
            "property": {
                "minimum_bedrooms": int(min_beds),
                "minimum_floor_area_m2": float(min_area),
                "excluded_types": ["studio"]
            },
            "location": {
                "preferred_neighborhoods": areas
            },
            "dealbreakers": {
                "maximum_council_tax_band": max_tax,
                "ground_floor_requires_garden": True,
                "garden_required_floor_levels": ["ground", "lower_ground"]
            },
            "budget": {
                "maximum_cash_required": float(max_cash),
                "near_limit_buffer": 2000.0,
                "offer_premium_percent": 5.0,
                "mortgage_ltv": 0.95,
                "legal_fee": 1800.0
            },
            "preferences": {
                "private_garden": 15,
                "shared_garden": 8,
                "balcony": 10,
                "south_facing": 10,
                "west_facing": 6,
                "double_glazing": 8,
                "gas_heating": 5,
                "preferred_neighborhood": 12
            },
            "neighborhood_mapping": {
                "leith walk": "leith",
                "newhaven": "leith",
                "comely bank": "stockbridge",
                "newington": "marchmont",
                "tollcross": "bruntsfield"
            }
        }

        with open(PREFERENCES_YAML_PATH, "w", encoding="utf-8") as f:
            yaml.dump(new_config, f, default_flow_style=False, sort_keys=False)

        print("\n✨ Setup complete! Preferences saved to config/preferences.yaml.")
        print("Run `./property-engine config check` to verify your environment.\n")

    except KeyboardInterrupt:
        print("\n\nSetup canceled.")


def cmd_scan(args):
    """Run discovery pipeline."""
    run_pipeline(dry_run=args.dry_run, max_pages=args.pages)


def cmd_cleanup(args):
    """Clean up stale listings."""
    init_db()
    days = getattr(args, "days", 7) or 7
    count = cleanup_stale_listings(days_threshold=days)
    print_banner()
    print(f"🧹 Cleaned up {count} stale listings not seen in the last {days} days.\n")


def cmd_bot(args):
    """Start interactive Telegram bot daemon."""
    from src.bot import run_bot
    run_bot()


def main():
    parser = argparse.ArgumentParser(
        prog="property-engine",
        description="Automated Edinburgh Property Discovery Engine CLI v3.3"
    )
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # status
    p_status = subparsers.add_parser("status", help="Display operational dashboard & infrastructure status")

    # candidates
    p_cand = subparsers.add_parser("candidates", help="List top candidate property matches")
    p_cand.add_argument("--limit", type=int, default=5, help="Number of candidates to display")

    # show
    p_show = subparsers.add_parser("show", help="Inspect detailed single property report")
    p_show.add_argument("target", help="Property ID or address keyword")

    # explain
    p_exp = subparsers.add_parser("explain", help="Transparent explainability breakdown for a property")
    p_exp.add_argument("target", help="Property ID or address keyword")

    # config
    p_cfg = subparsers.add_parser("config", help="Configuration utilities")
    p_cfg_sub = p_cfg.add_subparsers(dest="config_command")
    p_cfg_check = p_cfg_sub.add_parser("check", help="Validate credentials and YAML preference criteria")

    # setup
    p_setup = subparsers.add_parser("setup", help="Interactive first-run wizard")

    # scan / run
    p_scan = subparsers.add_parser("scan", help="Run discovery pipeline scan")
    p_scan.add_argument("--dry-run", action="store_true", help="Execute without sending Telegram notifications")
    p_scan.add_argument("--pages", type=int, default=3, help="Number of search pages to scrape")

    p_run = subparsers.add_parser("run", help="Alias for scan")
    p_run.add_argument("--dry-run", action="store_true", help="Execute without sending Telegram notifications")
    p_run.add_argument("--pages", type=int, default=3, help="Number of search pages to scrape")

    # cleanup
    p_clean = subparsers.add_parser("cleanup", help="Clean up stale property listings")
    p_clean.add_argument("--days", type=int, default=7, help="Inactivity threshold in days")

    # bot
    p_bot = subparsers.add_parser("bot", help="Start interactive Telegram bot daemon")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    if args.command == "status":
        cmd_status(args)
    elif args.command == "candidates":
        cmd_candidates(args)
    elif args.command == "show":
        cmd_show(args)
    elif args.command == "explain":
        cmd_explain(args)
    elif args.command == "config":
        if args.config_command == "check":
            cmd_config_check(args)
        else:
            cmd_config_check(args)
    elif args.command == "setup":
        cmd_setup(args)
    elif args.command in ("scan", "run"):
        cmd_scan(args)
    elif args.command == "cleanup":
        cmd_cleanup(args)
    elif args.command == "bot":
        cmd_bot(args)


if __name__ == "__main__":
    main()
