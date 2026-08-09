import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.bot import (
    is_authorized_chat,
    validate_config,
    start_command,
    help_command,
    status_command,
    stats_command,
    candidates_command,
    property_command,
    why_command,
    new_command,
    search_command,
    preferences_command,
    run_command_handler,
    format_status,
    format_market_stats,
    format_candidate_summary,
    format_property_details,
    format_why_rationale,
    format_preferences,
    callback_query_handler
)


def test_validate_config():
    with patch("src.bot.TELEGRAM_BOT_TOKEN", "8880582554:AAGrwyH4v110Hgv8IQ2ShHqna2DGJVcokuM"):
        assert validate_config() is True

    with patch("src.bot.TELEGRAM_BOT_TOKEN", ""):
        assert validate_config() is False


def test_is_authorized_chat():
    with patch("src.bot.TELEGRAM_CHAT_ID", "8824965565"):
        assert is_authorized_chat(8824965565) is True
        assert is_authorized_chat(9999999999) is False

    with patch("src.bot.TELEGRAM_CHAT_ID", ""):
        assert is_authorized_chat(9999999999) is True


def test_formatters():
    stats = {
        "total_properties": 10,
        "active_properties": 8,
        "affordable_count": 3,
        "near_limit_count": 1,
        "unaffordable_count": 4,
        "disqualified_properties": 2,
        "notifications_count": 5,
        "last_seen": "2026-08-09T14:00:00"
    }
    fmt_stat = format_status(stats)
    assert "FindaHome Engine Status" in fmt_stat

    mkt = {
        "avg_asking_price": 250000.0,
        "avg_hr_valuation": 255000.0,
        "avg_valuation_premium": 2.0,
        "avg_price_per_m2": 3200.0,
        "tax_band_counts": {"B": 2, "C": 5}
    }
    fmt_mkt = format_market_stats(mkt)
    assert "Edinburgh Market Intelligence" in fmt_mkt

    prop = {
        "id": 15,
        "property_id": 15,
        "title": "2 Bed Marchmont Flat",
        "address": "15 Marchmont Rd",
        "url": "https://espc.com/15",
        "listing_price": 190000,
        "hr_valuation": 195000,
        "estimated_offer": 204750,
        "mortgage_amount": 185250,
        "cash_to_purchase": 19500,
        "lbtt": 95,
        "legal_fee": 1800,
        "cash_required": 21395,
        "affordability_state": "NEAR_LIMIT",
        "score": 87.5,
        "financial_score": 85.0,
        "quality_score": 88.0,
        "preference_score": 90.0,
        "bedrooms": 2,
        "floor_area_m2": 72.5,
        "price_per_m2": 2621,
        "council_tax_band": "C",
        "epc_rating": "C",
        "garden_type": "shared",
        "aspect": "south",
        "heating_type": "gas"
    }

    card_text, card_kb = format_candidate_summary(prop)
    assert "2 Bed Marchmont Flat" in card_text
    assert card_kb is not None

    det_text, det_kb = format_property_details(prop)
    assert "Financial Breakdown:" in det_text
    assert "£21,395" in det_text

    why_text = format_why_rationale(prop)
    assert "Score Rationale" in why_text
    assert "Financial Score: *85.0 / 100*" in why_text

    pref_text = format_preferences()
    assert "FindaHome Search Preferences" in pref_text


def test_candidates_command():
    async def _test():
        update = MagicMock()
        update.effective_chat.id = 8824965565
        update.message.reply_text = AsyncMock()
        context = MagicMock()

        dummy_cand = [{
            "id": 1,
            "property_id": 1,
            "title": "Test Flat",
            "listing_price": 180000,
            "hr_valuation": 185000,
            "score": 85.0,
            "cash_required": 19000,
            "affordability_state": "AFFORDABLE"
        }]

        with patch("src.bot.is_authorized_chat", return_value=True), \
             patch("src.bot.get_top_candidates", return_value=dummy_cand):
            await candidates_command(update, context)
            update.message.reply_text.assert_called_once()
            args, kwargs = update.message.reply_text.call_args
            assert "Test Flat" in args[0]

    asyncio.run(_test())


def test_property_command():
    async def _test():
        update = MagicMock()
        update.effective_chat.id = 8824965565
        update.message.reply_text = AsyncMock()
        context = MagicMock()
        context.args = ["15"]

        dummy_prop = {
            "id": 15,
            "property_id": 15,
            "title": "2 Bed Marchmont Flat",
            "listing_price": 190000,
            "hr_valuation": 195000,
            "score": 87.5,
            "cash_required": 21395,
            "affordability_state": "NEAR_LIMIT"
        }

        with patch("src.bot.is_authorized_chat", return_value=True), \
             patch("src.bot.get_property_details", return_value=dummy_prop):
            await property_command(update, context)
            update.message.reply_text.assert_called_once()
            args, kwargs = update.message.reply_text.call_args
            assert "2 Bed Marchmont Flat" in args[0]

    asyncio.run(_test())


def test_why_command():
    async def _test():
        update = MagicMock()
        update.effective_chat.id = 8824965565
        update.message.reply_text = AsyncMock()
        context = MagicMock()
        context.args = ["15"]

        dummy_prop = {
            "id": 15,
            "property_id": 15,
            "title": "2 Bed Marchmont Flat",
            "score": 87.5,
            "financial_score": 85.0,
            "quality_score": 88.0,
            "preference_score": 90.0
        }

        with patch("src.bot.is_authorized_chat", return_value=True), \
             patch("src.bot.get_property_details", return_value=dummy_prop):
            await why_command(update, context)
            update.message.reply_text.assert_called_once()
            args, kwargs = update.message.reply_text.call_args
            assert "Score Rationale" in args[0]

    asyncio.run(_test())


def test_search_command():
    async def _test():
        update = MagicMock()
        update.effective_chat.id = 8824965565
        update.message.reply_text = AsyncMock()
        context = MagicMock()
        context.args = ["Marchmont"]

        dummy_res = [{
            "id": 15,
            "property_id": 15,
            "title": "2 Bed Marchmont Flat",
            "listing_price": 190000,
            "hr_valuation": 195000,
            "score": 87.5,
            "cash_required": 21395
        }]

        with patch("src.bot.is_authorized_chat", return_value=True), \
             patch("src.bot.search_properties", return_value=dummy_res):
            await search_command(update, context)
            update.message.reply_text.assert_called_once()
            args, kwargs = update.message.reply_text.call_args
            assert "2 Bed Marchmont Flat" in args[0]

    asyncio.run(_test())


def test_callback_query_details_and_why():
    async def _test():
        update = MagicMock()
        update.effective_chat.id = 8824965565
        update.callback_query.answer = AsyncMock()
        update.callback_query.message.reply_text = AsyncMock()
        update.callback_query.data = "details:15"
        context = MagicMock()

        dummy_prop = {
            "id": 15,
            "property_id": 15,
            "title": "2 Bed Marchmont Flat",
            "listing_price": 190000,
            "hr_valuation": 195000,
            "score": 87.5,
            "cash_required": 21395
        }

        with patch("src.bot.is_authorized_chat", return_value=True), \
             patch("src.bot.get_property_details", return_value=dummy_prop):
            await callback_query_handler(update, context)
            update.callback_query.answer.assert_called_once()
            update.callback_query.message.reply_text.assert_called_once()
            args, kwargs = update.callback_query.message.reply_text.call_args
            assert "Financial Breakdown:" in args[0]

    asyncio.run(_test())
