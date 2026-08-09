import argparse
import sys
from pathlib import Path

# Add project root to python path
BASE_DIR = Path(__file__).parent.parent.resolve()
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from config import (
    MAX_PAGES_TO_SCRAPE,
    FINANCIAL_CONFIG_HASH, FINANCIAL_CONFIG_SNAPSHOT,
    PREFERENCE_CONFIG_HASH, PREFERENCE_CONFIG_SNAPSHOT,
    SCORE_CONFIG_HASH, SCORE_CONFIG_SNAPSHOT
)
from src.db import (
    init_db,
    get_pending_properties,
    get_unnotified_candidates,
    save_home_report,
    save_financial_evaluation,
    save_property_evaluation,
    save_preference_evaluation
)
from src.scraper import scrape_espc_listings
from src.pdf_extractor import download_pdf, extract_pdf_content
from src.llm_parser import parse_home_report_data
from src.financial_engine import evaluate_financial_model
from src.preference_engine import evaluate_pre_hr_hard_preferences, evaluate_post_hr_hard_preferences
from src.scoring import score_property
from src.notifier import send_candidate_notification


def run_pipeline(dry_run: bool = False, max_pages: int = MAX_PAGES_TO_SCRAPE):
    """
    Execute full Automated Property Engine v3.2 4-layer decoupled pipeline.
    """
    print("==========================================================")
    print("   AUTOMATED PROPERTY ENGINE v3.2: MARKET INTELLIGENCE   ")
    print(f"   Mode: {'DRY-RUN' if dry_run else 'LIVE'} | Pages: {max_pages}")
    print("==========================================================")

    # 1. Initialize Relational SQLite Schema
    init_db()

    # 2. Ingestion Pipeline
    print("\n--- STAGE 1: SCRAPING ESPC LISTINGS ---")
    processed_properties = scrape_espc_listings(max_pages=max_pages)

    # 3. Process Pending Properties
    print("\n--- STAGE 2 & 3: STAGED FILTERS, FINANCIAL ENGINE & SCORING ---")
    pending = get_pending_properties()
    print(f"Found {len(pending)} pending properties to evaluate.")

    for prop in pending:
        prop_dict = dict(prop)
        prop_id = prop_dict["id"]
        url = prop_dict["url"]
        pdf_url = prop_dict.get("pdf_url") or ""
        listing_price = prop_dict.get("listing_price")

        print(f"\nProcessing Property #{prop_id}: {url}")

        # Stage 1: Pre-HR Cheap Factual Filter
        pre_status, pre_reasons, pre_missing = evaluate_pre_hr_hard_preferences(prop_dict)
        if pre_status == "DISQUALIFIED":
            disqual_str = "; ".join(pre_reasons)
            print(f"  ❌ Pre-HR DISQUALIFIED: {disqual_str} (Skipping PDF Download)")

            pref_id = save_preference_evaluation({
                "property_id": prop_id,
                "hard_pref_match": "DISQUALIFIED",
                "disqualification_reasons": disqual_str,
                "missing_fields": pre_missing,
                "preference_score": 0.0,
                "preference_breakdown": {"status": "DISQUALIFIED", "stage": "pre_hr"},
                "preference_config_hash": PREFERENCE_CONFIG_HASH,
                "preference_config_snapshot": PREFERENCE_CONFIG_SNAPSHOT
            })

            fin_eval = evaluate_financial_model(listing_price or 0, listing_price=listing_price)
            fin_eval["property_id"] = prop_id
            fin_eval["home_report_id"] = None
            fin_eval["financial_score"] = 0.0
            fin_eval["financial_config_hash"] = FINANCIAL_CONFIG_HASH
            fin_eval["financial_config_snapshot"] = FINANCIAL_CONFIG_SNAPSHOT
            fin_id = save_financial_evaluation(fin_eval)

            save_property_evaluation({
                "property_id": prop_id,
                "home_report_id": None,
                "financial_evaluation_id": fin_id,
                "preference_evaluation_id": pref_id,
                "quality_score": 0.0,
                "quality_breakdown": {},
                "overall_score": 0.0,
                "score_breakdown": {"financial": 0.0, "quality": 0.0, "preferences": 0.0, "overall": 0.0},
                "score_config_hash": SCORE_CONFIG_HASH,
                "score_config_snapshot": SCORE_CONFIG_SNAPSHOT
            })
            continue

        # Download and extract Home Report PDF
        pdf_text = ""
        raw_text_hash = ""
        if pdf_url:
            filename = f"hr_prop_{prop_id}.pdf"
            pdf_path = download_pdf(pdf_url, filename)
            if pdf_path:
                pdf_text, raw_text_hash = extract_pdf_content(pdf_path)

        # Stage 2: Feature & Valuation Extraction
        hr_extracted = parse_home_report_data(pdf_text, listing_price_fallback=listing_price)
        hr_val = hr_extracted["valuation"]
        epc = hr_extracted["epc_rating"]
        floor_area = hr_extracted.get("floor_area_m2") or prop_dict.get("floor_area_m2")
        report_date = hr_extracted.get("report_date", "")

        # Save Home Report record
        hr_dict = {
            "property_id": prop_id,
            "report_url": pdf_url,
            "report_date": report_date,
            "valuation": hr_val,
            "epc_rating": epc,
            "floor_area_m2": floor_area,
            "council_tax_band": hr_extracted.get("council_tax_band"),
            "garden_type": hr_extracted.get("garden_type"),
            "glazing_type": hr_extracted.get("glazing_type"),
            "aspect": hr_extracted.get("aspect"),
            "heating_type": hr_extracted.get("heating_type"),
            "raw_text_hash": raw_text_hash,
            "valuation_source": hr_extracted["valuation_source"],
            "aspect_source": hr_extracted.get("aspect_source", "unknown"),
            "garden_source": hr_extracted.get("garden_source", "unknown"),
            "heating_source": hr_extracted.get("heating_source", "unknown"),
            "glazing_source": hr_extracted.get("glazing_source", "unknown"),
            "council_tax_source": hr_extracted.get("council_tax_source", "unknown")
        }
        hr_id = save_home_report(hr_dict)

        # Stage 3: Post-HR Hard Preference Filter
        post_status, post_reasons, post_missing = evaluate_post_hr_hard_preferences(prop_dict, hr_dict)
        disqual_str = "; ".join(post_reasons) if post_reasons else ""

        if post_status == "DISQUALIFIED":
            print(f"  ❌ Post-HR DISQUALIFIED: {disqual_str}")
        elif post_status == "INSUFFICIENT_DATA":
            print(f"  ⚠️ INSUFFICIENT DATA: Missing fields -> {post_missing}")

        # Stage 4: Financial Engine Calculus
        fin_eval = evaluate_financial_model(hr_val, listing_price=listing_price, floor_area_m2=floor_area)

        # Stage 5: Objective 3-Score Triad Matrix
        prop_dict["floor_area_m2"] = floor_area
        score_res = score_property(prop_dict, hr_dict, fin_eval)

        # Save preference evaluation
        pref_id = save_preference_evaluation({
            "property_id": prop_id,
            "hard_pref_match": post_status,
            "disqualification_reasons": disqual_str,
            "missing_fields": post_missing,
            "preference_score": score_res["preference_score"],
            "preference_breakdown": score_res["preference_breakdown"],
            "preference_config_hash": PREFERENCE_CONFIG_HASH,
            "preference_config_snapshot": PREFERENCE_CONFIG_SNAPSHOT
        })

        # Save financial evaluation record
        fin_eval["property_id"] = prop_id
        fin_eval["home_report_id"] = hr_id
        fin_eval["data_quality"] = hr_extracted["data_quality"]
        fin_eval["financial_score"] = score_res["financial_score"]
        fin_eval["financial_config_hash"] = FINANCIAL_CONFIG_HASH
        fin_eval["financial_config_snapshot"] = FINANCIAL_CONFIG_SNAPSHOT
        fin_id = save_financial_evaluation(fin_eval)

        # Save objective quality & overall decision evaluation
        save_property_evaluation({
            "property_id": prop_id,
            "home_report_id": hr_id,
            "financial_evaluation_id": fin_id,
            "preference_evaluation_id": pref_id,
            "quality_score": score_res["quality_score"],
            "quality_breakdown": score_res["quality_breakdown"],
            "overall_score": score_res["overall_score"],
            "score_breakdown": score_res["score_breakdown"],
            "score_config_hash": SCORE_CONFIG_HASH,
            "score_config_snapshot": SCORE_CONFIG_SNAPSHOT
        })

        state = fin_eval["affordability_state"]
        cash_req = fin_eval["cash_required"]
        area_str = f" | Area: {floor_area}m²" if floor_area else ""
        pref_str = f" | Prefs: {post_status}"
        print(f"Result -> State: {state}{pref_str} | Overall: {score_res['overall_score']}/100 (Fin: {score_res['financial_score']} | Qual: {score_res['quality_score']} | Pref: {score_res['preference_score']}) | Cash: £{cash_req:,.2f}{area_str}")

    # 4. Milestone 6: Idempotent Telegram Notifications
    print("\n--- STAGE 4: TELEGRAM NOTIFICATION DELIVERY ---")
    candidates = get_unnotified_candidates("new_candidate")
    print(f"Found {len(candidates)} unnotified candidate matches (AFFORDABLE / NEAR_LIMIT & MATCH).")

    for cand in candidates:
        cand_dict = dict(cand)

        hr_dict = {
            "valuation": cand_dict.get("hr_valuation", 0),
            "epc_rating": cand_dict.get("epc_rating", "Unknown"),
            "report_date": cand_dict.get("report_date", ""),
            "garden_type": cand_dict.get("garden_type", "unknown"),
            "glazing_type": cand_dict.get("glazing_type", "unknown"),
            "aspect": cand_dict.get("aspect", "unknown"),
            "heating_type": cand_dict.get("heating_type", "unknown")
        }
        fin_dict = {
            "affordability_state": cand_dict.get("affordability_state"),
            "cash_required": cand_dict.get("cash_required", 0.0),
            "valuation_to_listing_ratio": cand_dict.get("valuation_to_listing_ratio"),
            "valuation_premium_percent": cand_dict.get("valuation_premium_percent"),
            "price_per_m2": cand_dict.get("price_per_m2"),
            "floor_area_m2": cand_dict.get("floor_area_m2")
        }
        score_res = score_property(cand_dict, hr_dict, fin_dict)
        cand_dict["overall_score"] = score_res["overall_score"]
        cand_dict["score"] = score_res["overall_score"]
        cand_dict["financial_score"] = score_res["financial_score"]
        cand_dict["quality_score"] = score_res["quality_score"]
        cand_dict["preference_score"] = score_res["preference_score"]

        print(f"[Notifier] Sending alert for candidate Property #{cand_dict['property_id']}: {cand_dict['title']} (Score: {score_res['overall_score']}/100)...")

        send_candidate_notification(
            cand_dict,
            notification_type="new_candidate",
            highlights=score_res["highlights"],
            dry_run=dry_run
        )

    print("\n[Main] Pipeline execution completed successfully.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Automated Property Engine v3.2 - Edinburgh Search, Evaluation & Notification")
    parser.add_argument("--dry-run", action="store_true", help="Execute pipeline without sending live Telegram messages")
    parser.add_argument("--pages", type=int, default=MAX_PAGES_TO_SCRAPE, help="Number of search pages to scrape")
    args = parser.parse_args()

    run_pipeline(dry_run=args.dry_run, max_pages=args.pages)
