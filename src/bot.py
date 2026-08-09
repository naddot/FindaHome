import argparse
import asyncio
import logging
import sys
import json
import yaml
from pathlib import Path
from typing import Tuple

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).parent.parent.resolve()
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes
)

from config import (
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    USER_PREFERENCES,
    MAX_PURCHASE_CASH,
    MIN_BEDROOMS,
    MAX_COUNCIL_TAX_BAND,
    MIN_FLOOR_AREA_M2,
    PREFERENCES_YAML_PATH
)
from src.db import (
    get_system_stats,
    get_market_stats,
    get_top_candidates,
    get_new_listings,
    get_property_details,
    search_properties,
    cleanup_stale_listings
)
from src.main import run_pipeline

# Setup Logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger("FindaHomeBot")

# Lock to prevent parallel pipeline execution
PIPELINE_LOCK = asyncio.Lock()


def is_authorized_chat(chat_id: int) -> bool:
    """Validate chat ID against configured TELEGRAM_CHAT_ID."""
    if not TELEGRAM_CHAT_ID or TELEGRAM_CHAT_ID == "your_telegram_chat_id_here":
        return True
    try:
        return chat_id == int(str(TELEGRAM_CHAT_ID).strip())
    except ValueError:
        return True


async def check_auth(update: Update) -> bool:
    """Authorization middleware enforcing quiet drop for unauthorized chats."""
    if not update.effective_chat:
        return False
    chat_id = update.effective_chat.id
    if not is_authorized_chat(chat_id):
        logger.warning(f"Unauthorized access attempt from chat_id: {chat_id}")
        return False
    return True


def format_status(stats: dict) -> str:
    """Format system status dictionary into Markdown message."""
    total = stats.get("total_properties", 0)
    active = stats.get("active_properties", 0)
    affordable = stats.get("affordable_count", 0)
    near_limit = stats.get("near_limit_count", 0)
    unaffordable = stats.get("unaffordable_count", 0)
    disqualified = stats.get("disqualified_properties", 0)
    notifs = stats.get("notifications_sent", 0)
    last_seen = stats.get("last_updated", "N/A")

    return (
        "📊 *FindaHome Engine Status*\n\n"
        f"• Total Tracked Properties: *{total}*\n"
        f"• Active Listings: *{active}*\n"
        f"• Affordable Matches: *{affordable}* (Near Limit: *{near_limit}*)\n"
        f"• Unaffordable / Disqualified: *{unaffordable + disqualified}*\n"
        f"• Telegram Notifications Sent: *{notifs}*\n"
        f"• Last Engine Activity: `{last_seen}`"
    )


def format_market_stats(stats: dict) -> str:
    """Format market statistics dictionary into Markdown message."""
    avg_asking = stats.get("avg_asking_price", 0.0)
    avg_hr = stats.get("avg_hr_valuation", 0.0)
    avg_premium = stats.get("avg_valuation_premium", 0.0)
    avg_m2 = stats.get("avg_price_per_m2", 0.0)
    tax_bands = stats.get("tax_band_counts", {})

    tax_lines = "\n".join([f"• Band {band}: {count}" for band, count in sorted(tax_bands.items())])
    if not tax_lines:
        tax_lines = "• No tax band data available"

    sign = "+" if avg_premium >= 0 else ""

    return (
        "📈 *Edinburgh Market Intelligence*\n\n"
        f"• Avg Asking Price: *£{avg_asking:,.0f}*\n"
        f"• Avg Home Report Valuation: *£{avg_hr:,.0f}*\n"
        f"• Avg Valuation Premium: *{sign}{avg_premium:.2f}%*\n"
        f"• Avg Price / m²: *£{avg_m2:,.0f}*\n\n"
        "*Tax Band Distribution:*\n"
        f"{tax_lines}"
    )


def format_candidate_summary(prop: dict) -> Tuple[str, InlineKeyboardMarkup]:
    """Format a candidate listing into Markdown card with interactive inline buttons."""
    pid = prop.get("property_id") or prop.get("id")
    title = prop.get("title") or "Property"
    address = prop.get("address") or "Edinburgh"
    price = prop.get("listing_price") or 0
    hr_val = prop.get("hr_valuation") or prop.get("valuation") or 0
    score = prop.get("score") or prop.get("overall_score") or 0.0
    cash_req = prop.get("cash_required") or 0.0
    beds = prop.get("bedrooms") or 0
    area = prop.get("floor_area_m2") or 0.0
    aff = prop.get("affordability_state") or "UNKNOWN"

    badge = "🟢" if aff == "AFFORDABLE" else "🟡" if aff == "NEAR_LIMIT" else "🔴"

    text = (
        f"⭐ *[ID: {pid}] {title}*\n"
        f"📍 {address}\n"
        f"🛏️ {beds} Bed | 📐 {area} m² | {badge} {aff}\n"
        f"💰 Asking: *£{price:,.0f}* | HR Val: *£{hr_val:,.0f}*\n"
        f"📊 Overall Score: *{score:.1f}/100* | Cash Req: *£{cash_req:,.0f}*"
    )

    buttons = [
        [
            InlineKeyboardButton("📄 Details", callback_data=f"details:{pid}"),
            InlineKeyboardButton("❓ Why", callback_data=f"why:{pid}")
        ]
    ]
    return text, InlineKeyboardMarkup(buttons)


def format_property_details(prop: dict) -> Tuple[str, InlineKeyboardMarkup]:
    """Format full cash flow breakdown and property specs into Markdown message."""
    pid = prop.get("id") or prop.get("property_id")
    title = prop.get("title") or "Property"
    address = prop.get("address") or "Edinburgh"
    url = prop.get("url") or "#"
    price = prop.get("listing_price") or 0
    hr_val = prop.get("hr_valuation") or 0
    est_offer = prop.get("estimated_offer") or 0.0
    mortgage = prop.get("mortgage_amount") or 0.0
    ltv = (prop.get("mortgage_ltv") or 0.95) * 100
    cash_pur = prop.get("cash_to_purchase") or 0.0
    lbtt = prop.get("lbtt") or 0.0
    legal = prop.get("legal_fee") or 1800.0
    cash_req = prop.get("cash_required") or 0.0
    aff = prop.get("affordability_state") or "UNKNOWN"
    score = prop.get("score") or 0.0
    area = prop.get("floor_area_m2") or 0.0
    m2_price = prop.get("price_per_m2") or 0.0
    tax_band = prop.get("council_tax_band") or "Unknown"
    epc = prop.get("epc_rating") or "Unknown"
    garden = prop.get("garden_type") or "Unknown"
    aspect = prop.get("aspect") or "Unknown"
    heating = prop.get("heating_type") or "Unknown"

    badge = "🟢" if aff == "AFFORDABLE" else "🟡" if aff == "NEAR_LIMIT" else "🔴"

    text = (
        f"🏠 *[ID: {pid}] {title}*\n"
        f"📍 {address}\n"
        f"🔗 [View ESPC Listing]({url})\n\n"
        f"💰 *Financial Breakdown:*\n"
        f"• Listing Price: *£{price:,.0f}*\n"
        f"• Home Report Valuation: *£{hr_val:,.0f}*\n"
        f"• Estimated Offer (+5%): *£{est_offer:,.0f}*\n"
        f"• Mortgage ({ltv:.0f}% LTV): *£{mortgage:,.0f}*\n"
        f"• Purchase Cash (Deposit + Premium): *£{cash_pur:,.0f}*\n"
        f"• LBTT: *£{lbtt:,.0f}* | Legal Fee: *£{legal:,.0f}*\n"
        f"• *Total Cash Required:* *£{cash_req:,.0f}*\n"
        f"• Affordability Status: {badge} *{aff}*\n\n"
        f"📊 *Property Specifications & Scores:*\n"
        f"• Overall Engine Score: *{score:.1f} / 100*\n"
        f"• Floor Area: *{area} m²* | Price/m²: *£{m2_price:,.0f}/m²*\n"
        f"• Council Tax Band: *{tax_band}* | EPC: *{epc}*\n"
        f"• Garden: *{garden.capitalize()}* | Aspect: *{aspect.capitalize()}* | Heating: *{heating.capitalize()}*"
    )

    buttons = [
        [
            InlineKeyboardButton("❓ Score Rationale", callback_data=f"why:{pid}")
        ]
    ]
    return text, InlineKeyboardMarkup(buttons)


def format_why_rationale(prop: dict) -> str:
    """Deconstruct score components, drivers, and deductions into Markdown explanation."""
    pid = prop.get("id") or prop.get("property_id")
    title = prop.get("title") or "Property"
    score = prop.get("score") or 0.0
    fin_score = prop.get("financial_score") or 0.0
    qual_score = prop.get("quality_score") or 0.0
    pref_score = prop.get("preference_score") or 0.0
    disqual = prop.get("disqualification_reasons") or ""

    drivers = []
    aspect = (prop.get("aspect") or "").lower()
    if aspect in ("south", "west"):
        drivers.append(f"• {aspect.capitalize()} aspect orientation boost")

    neigh = prop.get("neighborhood_canonical") or prop.get("neighborhood_raw") or ""
    if neigh:
        drivers.append(f"• Location match in preferred area: {neigh.title()}")

    area = prop.get("floor_area_m2") or 0.0
    if area >= 70.0:
        drivers.append(f"• Generous floor area ({area} m²)")

    if not drivers:
        drivers.append("• Standard baseline score profile")

    deductions = []
    cash_req = prop.get("cash_required") or 0.0
    if cash_req > MAX_PURCHASE_CASH:
        deductions.append(f"• Cash required (£{cash_req:,.0f}) exceeds £{MAX_PURCHASE_CASH:,.0f} ceiling")
    elif cash_req > (MAX_PURCHASE_CASH - 2000.0):
        deductions.append(f"• Cash required (£{cash_req:,.0f}) near cash ceiling (£{MAX_PURCHASE_CASH:,.0f})")

    if disqual:
        deductions.append(f"• Disqualification note: {disqual}")

    if not deductions:
        deductions.append("• None — clean financial & preference profile")

    drivers_lines = "\n".join(drivers)
    deductions_lines = "\n".join(deductions)

    return (
        f"🧠 *Score Rationale — [ID: {pid}] {title}*\n\n"
        f"📊 *Overall Score:* *{score:.1f} / 100*\n"
        f"• Financial Score: *{fin_score:.1f} / 100* (Weight: 50%)\n"
        f"• Quality Score: *{qual_score:.1f} / 100* (Weight: 25%)\n"
        f"• Preference Score: *{pref_score:.1f} / 100* (Weight: 25%)\n\n"
        f"🟢 *Key Positive Drivers:*\n"
        f"{drivers_lines}\n\n"
        f"⚠️ *Deductions & Constraints:*\n"
        f"{deductions_lines}"
    )


def format_preferences() -> str:
    """Format active user search preferences from config/preferences.yaml into Markdown."""
    pref_areas = USER_PREFERENCES.get("soft_preferences", {}).get("preferred_neighborhoods", [])
    area_str = ", ".join([a.title() for a in pref_areas])

    return (
        "⚙️ *FindaHome Search Preferences*\n\n"
        f"• Min Bedrooms: *{MIN_BEDROOMS}*\n"
        f"• Max Council Tax Band: *Band {MAX_COUNCIL_TAX_BAND}*\n"
        f"• Min Floor Area: *{MIN_FLOOR_AREA_M2} m²*\n"
        f"• Max Cash Ceiling: *£{MAX_PURCHASE_CASH:,.0f}*\n"
        f"• Preferred Neighborhoods: *{area_str}*\n\n"
        "_Tip: Change settings using /setcash <amt>, /setbeds <num>, or /setareas <list>_"
    )


# --- COMMAND HANDLERS ---

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /start command."""
    if not await check_auth(update):
        return

    msg = (
        "🏠 *FindaHome Discovery Engine*\n\n"
        "Your automated Edinburgh property search assistant."
    )
    buttons = [
        [
            InlineKeyboardButton("📊 Status", callback_data="cmd:status"),
            InlineKeyboardButton("⭐ Candidates", callback_data="cmd:candidates")
        ],
        [
            InlineKeyboardButton("🆕 New", callback_data="cmd:new"),
            InlineKeyboardButton("🚀 Scan Now", callback_data="cmd:run")
        ],
        [
            InlineKeyboardButton("⚙️ Preferences", callback_data="cmd:preferences"),
            InlineKeyboardButton("🧹 Clean Stale", callback_data="cmd:cleanup")
        ]
    ]
    keyboard = InlineKeyboardMarkup(buttons)
    await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=keyboard)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /help command."""
    if not await check_auth(update):
        return

    msg = (
        "📋 *FindaHome Bot Commands:*\n\n"
        "• /start — Main menu & dashboard\n"
        "• /status — Engine status & database metrics\n"
        "• /stats — Edinburgh market intelligence\n"
        "• /candidates — Top candidate property matches\n"
        "• /new — Recently discovered listings\n"
        "• /property `<id>` — Full financial breakdown\n"
        "• /why `<id>` — Transparent score explanation\n"
        "• /search `<query>` — Search address/location\n"
        "• /run or /scan — Trigger live property scan\n"
        "• /cleanup `[days]` — Clean up stale listings\n"
        "• /preferences — Show search criteria\n"
        "• /setcash `<amount>` — Set cash required ceiling\n"
        "• /setbeds `<count>` — Set minimum bedrooms\n"
        "• /setareas `<areas>` — Set preferred neighborhoods"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /status command."""
    if not await check_auth(update):
        return

    stats = get_system_stats()
    msg = format_status(stats)
    await update.message.reply_text(msg, parse_mode="Markdown")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /stats command."""
    if not await check_auth(update):
        return

    stats = get_market_stats()
    msg = format_market_stats(stats)
    await update.message.reply_text(msg, parse_mode="Markdown")


async def candidates_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /candidates command."""
    if not await check_auth(update):
        return

    candidates = get_top_candidates(limit=5)
    if not candidates:
        await update.message.reply_text("No affordable candidate properties found yet. Run /run to scan new listings.")
        return

    for prop in candidates:
        text, keyboard = format_candidate_summary(dict(prop))
        await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def property_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /property <id> command."""
    if not await check_auth(update):
        return

    if not context.args:
        await update.message.reply_text("Please specify a property ID. Example: `/property 15`", parse_mode="Markdown")
        return

    try:
        pid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Invalid property ID. Must be an integer. Example: `/property 15`", parse_mode="Markdown")
        return

    prop = get_property_details(pid)
    if not prop:
        await update.message.reply_text(f"Property ID `{pid}` not found.", parse_mode="Markdown")
        return

    text, keyboard = format_property_details(dict(prop))
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def why_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /why <id> command."""
    if not await check_auth(update):
        return

    if not context.args:
        await update.message.reply_text("Please specify a property ID. Example: `/why 15`", parse_mode="Markdown")
        return

    try:
        pid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Invalid property ID. Must be an integer. Example: `/why 15`", parse_mode="Markdown")
        return

    prop = get_property_details(pid)
    if not prop:
        await update.message.reply_text(f"Property ID `{pid}` not found.", parse_mode="Markdown")
        return

    text = format_why_rationale(dict(prop))
    await update.message.reply_text(text, parse_mode="Markdown")


async def new_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /new command."""
    if not await check_auth(update):
        return

    listings = get_new_listings(limit=5)
    if not listings:
        await update.message.reply_text("No recent property listings found.")
        return

    for prop in listings:
        text, keyboard = format_candidate_summary(dict(prop))
        await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /search <query> command."""
    if not await check_auth(update):
        return

    if not context.args:
        await update.message.reply_text("Please specify a search query. Example: `/search Marchmont`", parse_mode="Markdown")
        return

    query_str = " ".join(context.args)
    results = search_properties(query_str, limit=5)
    if not results:
        await update.message.reply_text(f"No properties found matching `{query_str}`.", parse_mode="Markdown")
        return

    for prop in results:
        text, keyboard = format_candidate_summary(dict(prop))
        await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def preferences_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /preferences command."""
    if not await check_auth(update):
        return

    text = format_preferences()
    await update.message.reply_text(text, parse_mode="Markdown")


async def setcash_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /setcash <amount> command."""
    if not await check_auth(update):
        return

    if not context.args:
        await update.message.reply_text("Specify amount. Example: `/setcash 21000`", parse_mode="Markdown")
        return

    try:
        amt = float(context.args[0])
        # Read current preferences YAML
        with open(PREFERENCES_YAML_PATH, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        if "budget" not in data:
            data["budget"] = {}
        data["budget"]["maximum_cash_required"] = amt

        with open(PREFERENCES_YAML_PATH, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)

        await update.message.reply_text(f"✅ Cash ceiling updated to *£{amt:,.2f}* in `config/preferences.yaml`.", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Error updating cash ceiling: `{e}`", parse_mode="Markdown")


async def setbeds_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /setbeds <count> command."""
    if not await check_auth(update):
        return

    if not context.args:
        await update.message.reply_text("Specify bedroom count. Example: `/setbeds 2`", parse_mode="Markdown")
        return

    try:
        beds = int(context.args[0])
        with open(PREFERENCES_YAML_PATH, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        if "property" not in data:
            data["property"] = {}
        data["property"]["minimum_bedrooms"] = beds

        with open(PREFERENCES_YAML_PATH, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)

        await update.message.reply_text(f"✅ Minimum bedrooms updated to *{beds}*.", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Error updating minimum bedrooms: `{e}`", parse_mode="Markdown")


async def cleanup_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /cleanup command (Cleans up stale listings)."""
    if not await check_auth(update):
        return

    days = 7
    if context.args:
        try:
            days = int(context.args[0])
        except ValueError:
            pass

    count = cleanup_stale_listings(days_threshold=days)
    await update.message.reply_text(f"🧹 Cleaned up *{count}* stale listings not seen in the last {days} days.", parse_mode="Markdown")


async def run_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for /run or /scan command (Triggers async pipeline run)."""
    if not await check_auth(update):
        return

    if PIPELINE_LOCK.locked():
        await update.message.reply_text("⏳ A property scan pipeline is already running. Please wait for completion.")
        return

    await update.message.reply_text("🚀 Triggering property scraping and analysis pipeline (max 3 pages)...")

    async with PIPELINE_LOCK:
        try:
            results = await asyncio.to_thread(run_pipeline, max_pages=3)
            await update.message.reply_text("✅ Pipeline scan completed successfully!")
        except Exception as e:
            logger.error(f"Error executing pipeline from bot: {e}", exc_info=True)
            await update.message.reply_text(f"❌ Pipeline run failed: `{str(e)}`", parse_mode="Markdown")


async def callback_query_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler for inline button callbacks."""
    query = update.callback_query
    await query.answer()

    if not await check_auth(update):
        return

    data = query.data or ""
    if data == "cmd:status":
        stats = get_system_stats()
        msg = format_status(stats)
        await query.message.reply_text(msg, parse_mode="Markdown")
    elif data == "cmd:stats":
        stats = get_market_stats()
        msg = format_market_stats(stats)
        await query.message.reply_text(msg, parse_mode="Markdown")
    elif data == "cmd:candidates":
        candidates = get_top_candidates(limit=5)
        if not candidates:
            await query.message.reply_text("No candidate properties found yet. Run /run to scan.")
            return
        for prop in candidates:
            text, keyboard = format_candidate_summary(dict(prop))
            await query.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)
    elif data == "cmd:new":
        listings = get_new_listings(limit=5)
        if not listings:
            await query.message.reply_text("No recent property listings found.")
            return
        for prop in listings:
            text, keyboard = format_candidate_summary(dict(prop))
            await query.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)
    elif data == "cmd:preferences":
        text = format_preferences()
        await query.message.reply_text(text, parse_mode="Markdown")
    elif data == "cmd:cleanup":
        count = cleanup_stale_listings(days_threshold=7)
        await query.message.reply_text(f"🧹 Cleaned up *{count}* stale listings (>7 days old).", parse_mode="Markdown")
    elif data == "cmd:run":
        if PIPELINE_LOCK.locked():
            await query.message.reply_text("⏳ Scan pipeline already running.")
            return
        await query.message.reply_text("🚀 Triggering scan...")
        async with PIPELINE_LOCK:
            try:
                await asyncio.to_thread(run_pipeline, max_pages=3)
                await query.message.reply_text("✅ Scan completed successfully!")
            except Exception as e:
                await query.message.reply_text(f"❌ Scan failed: `{e}`", parse_mode="Markdown")
    elif data.startswith("details:"):
        try:
            pid = int(data.split(":")[1])
            prop = get_property_details(pid)
            if prop:
                text, keyboard = format_property_details(dict(prop))
                await query.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)
            else:
                await query.message.reply_text(f"Property ID `{pid}` not found.", parse_mode="Markdown")
        except Exception as e:
            logger.error(f"Error handling details callback: {e}")
    elif data.startswith("why:"):
        try:
            pid = int(data.split(":")[1])
            prop = get_property_details(pid)
            if prop:
                text = format_why_rationale(dict(prop))
                await query.message.reply_text(text, parse_mode="Markdown")
            else:
                await query.message.reply_text(f"Property ID `{pid}` not found.", parse_mode="Markdown")
        except Exception as e:
            logger.error(f"Error handling why callback: {e}")


def validate_config() -> bool:
    """Validate credentials and configuration settings."""
    if not TELEGRAM_BOT_TOKEN or TELEGRAM_BOT_TOKEN == "your_telegram_bot_token_here":
        logger.error("TELEGRAM_BOT_TOKEN is missing or set to placeholder!")
        return False
    logger.info("Config validation passed: TELEGRAM_BOT_TOKEN is set.")
    if TELEGRAM_CHAT_ID and TELEGRAM_CHAT_ID != "your_telegram_chat_id_here":
        logger.info(f"Chat authorization locked to TELEGRAM_CHAT_ID: {TELEGRAM_CHAT_ID}")
    else:
        logger.info("TELEGRAM_CHAT_ID not locked; open access mode.")
    return True


def run_bot():
    """Start the interactive Telegram bot polling loop."""
    if not validate_config():
        sys.exit(1)

    logger.info("Starting FindaHome Telegram Bot long polling daemon...")
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("candidates", candidates_command))
    app.add_handler(CommandHandler("property", property_command))
    app.add_handler(CommandHandler("why", why_command))
    app.add_handler(CommandHandler("new", new_command))
    app.add_handler(CommandHandler("search", search_command))
    app.add_handler(CommandHandler("preferences", preferences_command))
    app.add_handler(CommandHandler("setcash", setcash_command))
    app.add_handler(CommandHandler("setbeds", setbeds_command))
    app.add_handler(CommandHandler("cleanup", cleanup_command_handler))
    app.add_handler(CommandHandler("run", run_command_handler))
    app.add_handler(CommandHandler("scan", run_command_handler))
    app.add_handler(CallbackQueryHandler(callback_query_handler))

    logger.info("Bot handlers registered. Starting polling loop...")
    app.run_polling()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FindaHome Telegram Bot")
    parser.add_argument("--check-config", action="store_true", help="Validate token and configuration without starting daemon")
    args = parser.parse_args()

    if args.check_config:
        if validate_config():
            print("[Config Check] Telegram Bot configuration OK.")
            sys.exit(0)
        else:
            print("[Config Check] FAILED: Missing or invalid configuration.")
            sys.exit(1)

    run_bot()
