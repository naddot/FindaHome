import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from config import (
    DB_PATH,
    FINANCIAL_CONFIG_HASH, FINANCIAL_CONFIG_SNAPSHOT,
    PREFERENCE_CONFIG_HASH, PREFERENCE_CONFIG_SNAPSHOT,
    SCORE_CONFIG_HASH, SCORE_CONFIG_SNAPSHOT
)


def hash_url(url: str) -> str:
    """Generate SHA256 hash of a property URL for canonical deduplication."""
    clean_url = url.split("?")[0].rstrip("/").strip().lower()
    return hashlib.sha256(clean_url.encode("utf-8")).hexdigest()


def get_connection(db_path=None) -> sqlite3.Connection:
    target_path = db_path or DB_PATH
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path=None) -> None:
    """Initialize the final production v3.2 4-layer multi-table SQLite database schema."""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    # 1. Properties Table (Canonical Property Record - Factual Observations Only)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS properties (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url_hash TEXT UNIQUE NOT NULL,
            url TEXT NOT NULL,
            title TEXT,
            address TEXT,
            listing_price INTEGER,
            listing_price_text TEXT,
            price_type TEXT NOT NULL DEFAULT 'unknown',
            bedrooms INTEGER,
            property_type TEXT NOT NULL DEFAULT 'unknown',
            floor_level TEXT NOT NULL DEFAULT 'unknown',
            floor_area_m2 REAL,
            council_tax_band TEXT NOT NULL DEFAULT 'unknown',
            garden_type TEXT NOT NULL DEFAULT 'unknown',
            glazing_type TEXT NOT NULL DEFAULT 'unknown',
            aspect TEXT NOT NULL DEFAULT 'unknown',
            heating_type TEXT NOT NULL DEFAULT 'unknown',
            neighborhood_raw TEXT,
            neighborhood_canonical TEXT,
            aspect_source TEXT NOT NULL DEFAULT 'unknown',
            garden_source TEXT NOT NULL DEFAULT 'unknown',
            heating_source TEXT NOT NULL DEFAULT 'unknown',
            glazing_source TEXT NOT NULL DEFAULT 'unknown',
            council_tax_source TEXT NOT NULL DEFAULT 'unknown',
            listing_status TEXT NOT NULL DEFAULT 'active',
            processing_status TEXT NOT NULL DEFAULT 'discovered',
            facts_extracted_at TEXT,
            listing_first_seen TEXT NOT NULL,
            listing_last_seen TEXT NOT NULL
        )
    """)

    # Migration checks for properties table if existing DB
    cursor.execute("PRAGMA table_info(properties)")
    cols = [col["name"] for col in cursor.fetchall()]
    for col_name in ["floor_level", "neighborhood_raw", "neighborhood_canonical",
                     "aspect_source", "garden_source", "heating_source", "glazing_source", "council_tax_source",
                     "facts_extracted_at"]:
        if col_name not in cols:
            cursor.execute(f"ALTER TABLE properties ADD COLUMN {col_name} TEXT")

    # 2. Preference Evaluations Table (Personalization Layer)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS preference_evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            property_id INTEGER NOT NULL,
            hard_pref_match TEXT NOT NULL DEFAULT 'MATCH',
            disqualification_reasons TEXT,
            missing_fields TEXT,
            preference_score REAL NOT NULL DEFAULT 0.0,
            preference_breakdown TEXT,
            preference_config_hash TEXT,
            preference_config_snapshot TEXT,
            evaluated_at TEXT NOT NULL,
            FOREIGN KEY (property_id) REFERENCES properties (id) ON DELETE CASCADE
        )
    """)

    cursor.execute("PRAGMA table_info(preference_evaluations)")
    pref_cols = [col["name"] for col in cursor.fetchall()]
    if "missing_fields" not in pref_cols:
        cursor.execute("ALTER TABLE preference_evaluations ADD COLUMN missing_fields TEXT")
    if "preference_config_snapshot" not in pref_cols:
        cursor.execute("ALTER TABLE preference_evaluations ADD COLUMN preference_config_snapshot TEXT")

    # 3. Price History Table (Longitudinal Price Tracking)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            property_id INTEGER NOT NULL,
            price INTEGER,
            price_text TEXT,
            price_type TEXT NOT NULL DEFAULT 'unknown',
            observed_at TEXT NOT NULL,
            FOREIGN KEY (property_id) REFERENCES properties (id) ON DELETE CASCADE
        )
    """)

    # 4. Home Reports Table (Report Snapshot Data)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS home_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            property_id INTEGER NOT NULL,
            report_url TEXT,
            report_date TEXT,
            valuation INTEGER,
            epc_rating TEXT,
            extracted_at TEXT NOT NULL,
            parser_version TEXT NOT NULL DEFAULT '1.2',
            raw_text_hash TEXT,
            valuation_source TEXT NOT NULL DEFAULT 'regex',
            FOREIGN KEY (property_id) REFERENCES properties (id) ON DELETE CASCADE
        )
    """)

    # 5. Financial Evaluations Table (Objective Affordability Model)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS financial_evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            property_id INTEGER NOT NULL,
            home_report_id INTEGER,
            estimated_offer REAL,
            mortgage_amount REAL,
            mortgage_ltv REAL,
            cash_to_purchase REAL,
            lbtt REAL,
            legal_fee REAL,
            cash_required REAL,
            valuation_to_listing_ratio REAL,
            valuation_premium_percent REAL,
            offer_to_valuation_ratio REAL,
            price_per_m2 REAL,
            valuation_per_m2 REAL,
            affordability_state TEXT NOT NULL DEFAULT 'UNAFFORDABLE',
            data_quality TEXT NOT NULL DEFAULT 'MEDIUM',
            financial_score REAL NOT NULL DEFAULT 0.0,
            financial_config_hash TEXT,
            financial_config_snapshot TEXT,
            offer_premium_percent REAL,
            ltv_limit REAL,
            cash_ceiling REAL,
            evaluated_at TEXT NOT NULL,
            FOREIGN KEY (property_id) REFERENCES properties (id) ON DELETE CASCADE,
            FOREIGN KEY (home_report_id) REFERENCES home_reports (id) ON DELETE SET NULL
        )
    """)

    cursor.execute("PRAGMA table_info(financial_evaluations)")
    fin_cols = [col["name"] for col in cursor.fetchall()]
    if "financial_score" not in fin_cols:
        cursor.execute("ALTER TABLE financial_evaluations ADD COLUMN financial_score REAL NOT NULL DEFAULT 0.0")
    if "financial_config_hash" not in fin_cols:
        cursor.execute("ALTER TABLE financial_evaluations ADD COLUMN financial_config_hash TEXT")
    if "financial_config_snapshot" not in fin_cols:
        cursor.execute("ALTER TABLE financial_evaluations ADD COLUMN financial_config_snapshot TEXT")

    # 6. Property Evaluations Table (Objective Quality & Overall Decision Layer)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS property_evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            property_id INTEGER NOT NULL,
            home_report_id INTEGER,
            financial_evaluation_id INTEGER,
            preference_evaluation_id INTEGER,
            quality_score REAL NOT NULL DEFAULT 0.0,
            quality_breakdown TEXT,
            overall_score REAL NOT NULL DEFAULT 0.0,
            score_breakdown TEXT,
            score_config_hash TEXT,
            score_config_snapshot TEXT,
            evaluated_at TEXT NOT NULL,
            FOREIGN KEY (property_id) REFERENCES properties (id) ON DELETE CASCADE,
            FOREIGN KEY (home_report_id) REFERENCES home_reports (id) ON DELETE SET NULL,
            FOREIGN KEY (financial_evaluation_id) REFERENCES financial_evaluations (id) ON DELETE SET NULL,
            FOREIGN KEY (preference_evaluation_id) REFERENCES preference_evaluations (id) ON DELETE SET NULL
        )
    """)

    cursor.execute("PRAGMA table_info(property_evaluations)")
    pe_cols = [col["name"] for col in cursor.fetchall()]
    if "financial_evaluation_id" not in pe_cols:
        cursor.execute("ALTER TABLE property_evaluations ADD COLUMN financial_evaluation_id INTEGER")
    if "preference_evaluation_id" not in pe_cols:
        cursor.execute("ALTER TABLE property_evaluations ADD COLUMN preference_evaluation_id INTEGER")

    # 7. Notifications Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            property_id INTEGER NOT NULL,
            notification_type TEXT NOT NULL,
            sent_at TEXT NOT NULL,
            telegram_message_id TEXT,
            FOREIGN KEY (property_id) REFERENCES properties (id) ON DELETE CASCADE
        )
    """)

    # Production Indexes
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_price_history_property ON price_history(property_id, observed_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_home_reports_property ON home_reports(property_id, report_date)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_financial_evaluations_property ON financial_evaluations(property_id, evaluated_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_property_evaluations_property ON property_evaluations(property_id, evaluated_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_preference_evaluations_property ON preference_evaluations(property_id, evaluated_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notifications_property ON notifications(property_id, notification_type)")

    conn.commit()
    conn.close()


def save_or_update_property(prop_dict: Dict[str, Any], db_path=None) -> Dict[str, Any]:
    url = prop_dict["url"]
    u_hash = prop_dict.get("url_hash") or hash_url(url)
    now = datetime.now(timezone.utc).isoformat()

    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("SELECT id, listing_price, listing_price_text, price_type, floor_area_m2 FROM properties WHERE url_hash = ?", (u_hash,))
    row = cursor.fetchone()

    new_price = prop_dict.get("listing_price")
    new_price_text = prop_dict.get("listing_price_text", "")
    new_price_type = prop_dict.get("price_type", "unknown")
    floor_area = prop_dict.get("floor_area_m2")

    if row:
        prop_id = row["id"]
        old_price = row["listing_price"]
        price_dropped = (old_price is not None and new_price is not None and new_price < old_price)
        existing_area = row["floor_area_m2"]
        final_area = floor_area if floor_area is not None else existing_area

        cursor.execute("""
            UPDATE properties
            SET listing_last_seen = ?,
                listing_price = ?,
                listing_price_text = ?,
                price_type = ?,
                bedrooms = ?,
                property_type = ?,
                floor_level = ?,
                floor_area_m2 = ?,
                neighborhood_raw = COALESCE(?, neighborhood_raw),
                neighborhood_canonical = COALESCE(?, neighborhood_canonical),
                aspect_source = COALESCE(?, aspect_source),
                garden_source = COALESCE(?, garden_source),
                heating_source = COALESCE(?, heating_source),
                glazing_source = COALESCE(?, glazing_source),
                council_tax_source = COALESCE(?, council_tax_source),
                facts_extracted_at = ?,
                listing_status = 'active'
            WHERE id = ?
        """, (
            now,
            new_price,
            new_price_text,
            new_price_type,
            prop_dict.get("bedrooms"),
            prop_dict.get("property_type", "unknown"),
            prop_dict.get("floor_level", "unknown"),
            final_area,
            prop_dict.get("neighborhood_raw"),
            prop_dict.get("neighborhood_canonical"),
            prop_dict.get("aspect_source"),
            prop_dict.get("garden_source"),
            prop_dict.get("heating_source"),
            prop_dict.get("glazing_source"),
            prop_dict.get("council_tax_source"),
            now,
            prop_id
        ))

        cursor.execute("SELECT price, price_type FROM price_history WHERE property_id = ? ORDER BY id DESC LIMIT 1", (prop_id,))
        last_hist = cursor.fetchone()

        if not last_hist or last_hist["price"] != new_price or last_hist["price_type"] != new_price_type:
            cursor.execute("""
                INSERT INTO price_history (property_id, price, price_text, price_type, observed_at)
                VALUES (?, ?, ?, ?, ?)
            """, (prop_id, new_price, new_price_text, new_price_type, now))

        conn.commit()
        conn.close()
        return {"property_id": prop_id, "is_new": False, "price_dropped": price_dropped, "old_price": old_price}
    else:
        cursor.execute("""
            INSERT INTO properties (
                url_hash, url, title, address, listing_price, listing_price_text,
                price_type, bedrooms, property_type, floor_level, floor_area_m2, council_tax_band,
                garden_type, glazing_type, aspect, heating_type,
                neighborhood_raw, neighborhood_canonical,
                aspect_source, garden_source, heating_source, glazing_source, council_tax_source,
                listing_status, processing_status, facts_extracted_at, listing_first_seen, listing_last_seen
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', 'discovered', ?, ?, ?)
        """, (
            u_hash,
            url,
            prop_dict.get("title", ""),
            prop_dict.get("address", ""),
            new_price,
            new_price_text,
            new_price_type,
            prop_dict.get("bedrooms"),
            prop_dict.get("property_type", "unknown"),
            prop_dict.get("floor_level", "unknown"),
            floor_area,
            prop_dict.get("council_tax_band", "unknown"),
            prop_dict.get("garden_type", "unknown"),
            prop_dict.get("glazing_type", "unknown"),
            prop_dict.get("aspect", "unknown"),
            prop_dict.get("heating_type", "unknown"),
            prop_dict.get("neighborhood_raw", "unknown"),
            prop_dict.get("neighborhood_canonical", "unknown"),
            prop_dict.get("aspect_source", "unknown"),
            prop_dict.get("garden_source", "unknown"),
            prop_dict.get("heating_source", "unknown"),
            prop_dict.get("glazing_source", "unknown"),
            prop_dict.get("council_tax_source", "unknown"),
            now,
            now,
            now
        ))
        prop_id = cursor.lastrowid

        cursor.execute("""
            INSERT INTO price_history (property_id, price, price_text, price_type, observed_at)
            VALUES (?, ?, ?, ?, ?)
        """, (prop_id, new_price, new_price_text, new_price_type, now))

        conn.commit()
        conn.close()
        return {"property_id": prop_id, "is_new": True, "price_dropped": False, "old_price": None}


def save_preference_evaluation(pref_eval_dict: Dict[str, Any], db_path=None) -> int:
    """Save versioned preference evaluation into preference_evaluations table."""
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection(db_path)
    cursor = conn.cursor()

    breakdown_json = json.dumps(pref_eval_dict.get("preference_breakdown", {}))
    missing_json = json.dumps(pref_eval_dict.get("missing_fields", []))

    cursor.execute("""
        INSERT INTO preference_evaluations (
            property_id, hard_pref_match, disqualification_reasons, missing_fields,
            preference_score, preference_breakdown, preference_config_hash, preference_config_snapshot, evaluated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        pref_eval_dict["property_id"],
        pref_eval_dict.get("hard_pref_match", "MATCH"),
        pref_eval_dict.get("disqualification_reasons", ""),
        missing_json,
        pref_eval_dict.get("preference_score", 0.0),
        breakdown_json,
        pref_eval_dict.get("preference_config_hash", PREFERENCE_CONFIG_HASH),
        pref_eval_dict.get("preference_config_snapshot", PREFERENCE_CONFIG_SNAPSHOT),
        now
    ))
    pe_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return pe_id


def save_home_report(hr_dict: Dict[str, Any], db_path=None) -> int:
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO home_reports (
            property_id, report_url, report_date, valuation, epc_rating,
            extracted_at, parser_version, raw_text_hash, valuation_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        hr_dict["property_id"],
        hr_dict.get("report_url", ""),
        hr_dict.get("report_date", ""),
        hr_dict.get("valuation", 0),
        hr_dict.get("epc_rating", "Unknown"),
        now,
        hr_dict.get("parser_version", "1.2"),
        hr_dict.get("raw_text_hash", ""),
        hr_dict.get("valuation_source", "regex")
    ))
    hr_id = cursor.lastrowid
    conn.commit()
    conn.close()

    # Update extracted facts back to properties table
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE properties
        SET floor_area_m2 = COALESCE(?, floor_area_m2),
            council_tax_band = COALESCE(?, council_tax_band),
            garden_type = COALESCE(?, garden_type),
            glazing_type = COALESCE(?, glazing_type),
            aspect = COALESCE(?, aspect),
            heating_type = COALESCE(?, heating_type),
            aspect_source = COALESCE(?, aspect_source),
            garden_source = COALESCE(?, garden_source),
            heating_source = COALESCE(?, heating_source),
            glazing_source = COALESCE(?, glazing_source),
            council_tax_source = COALESCE(?, council_tax_source),
            facts_extracted_at = ?
        WHERE id = ?
    """, (
        hr_dict.get("floor_area_m2"),
        hr_dict.get("council_tax_band"),
        hr_dict.get("garden_type"),
        hr_dict.get("glazing_type"),
        hr_dict.get("aspect"),
        hr_dict.get("heating_type"),
        hr_dict.get("aspect_source"),
        hr_dict.get("garden_source"),
        hr_dict.get("heating_source"),
        hr_dict.get("glazing_source"),
        hr_dict.get("council_tax_source"),
        now,
        hr_dict["property_id"]
    ))
    conn.commit()
    conn.close()

    return hr_id


def save_financial_evaluation(fin_dict: Dict[str, Any], db_path=None) -> int:
    """Save objective financial evaluation into financial_evaluations table."""
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO financial_evaluations (
            property_id, home_report_id, estimated_offer, mortgage_amount, mortgage_ltv,
            cash_to_purchase, lbtt, legal_fee, cash_required, valuation_to_listing_ratio,
            valuation_premium_percent, offer_to_valuation_ratio, price_per_m2, valuation_per_m2,
            affordability_state, data_quality, financial_score, financial_config_hash, financial_config_snapshot,
            offer_premium_percent, ltv_limit, cash_ceiling, evaluated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        fin_dict["property_id"],
        fin_dict.get("home_report_id"),
        fin_dict["estimated_offer"],
        fin_dict["mortgage_amount"],
        fin_dict.get("mortgage_ltv", 0.95),
        fin_dict.get("cash_to_purchase", 0.0),
        fin_dict.get("lbtt", 0.0),
        fin_dict.get("legal_fee", 1800.0),
        fin_dict["cash_required"],
        fin_dict.get("valuation_to_listing_ratio"),
        fin_dict.get("valuation_premium_percent"),
        fin_dict.get("offer_to_valuation_ratio"),
        fin_dict.get("price_per_m2"),
        fin_dict.get("valuation_per_m2"),
        fin_dict["affordability_state"],
        fin_dict.get("data_quality", "MEDIUM"),
        fin_dict.get("financial_score", 0.0),
        fin_dict.get("financial_config_hash", FINANCIAL_CONFIG_HASH),
        fin_dict.get("financial_config_snapshot", FINANCIAL_CONFIG_SNAPSHOT),
        fin_dict.get("offer_premium_percent", 5.0),
        fin_dict.get("ltv_limit", 0.95),
        fin_dict.get("cash_ceiling", 21000.0),
        now
    ))
    eval_id = cursor.lastrowid

    cursor.execute("""
        UPDATE properties
        SET processing_status = 'processed'
        WHERE id = ?
    """, (fin_dict["property_id"],))

    conn.commit()
    conn.close()
    return eval_id


def save_property_evaluation(prop_eval_dict: Dict[str, Any], db_path=None) -> int:
    """Save objective quality score & overall decision into property_evaluations table."""
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection(db_path)
    cursor = conn.cursor()

    q_breakdown_json = json.dumps(prop_eval_dict.get("quality_breakdown", {}))
    s_breakdown_json = json.dumps(prop_eval_dict.get("score_breakdown", {}))

    cursor.execute("""
        INSERT INTO property_evaluations (
            property_id, home_report_id, financial_evaluation_id, preference_evaluation_id,
            quality_score, quality_breakdown, overall_score, score_breakdown, score_config_hash, score_config_snapshot, evaluated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        prop_eval_dict["property_id"],
        prop_eval_dict.get("home_report_id"),
        prop_eval_dict.get("financial_evaluation_id"),
        prop_eval_dict.get("preference_evaluation_id"),
        prop_eval_dict.get("quality_score", 0.0),
        q_breakdown_json,
        prop_eval_dict.get("overall_score", 0.0),
        s_breakdown_json,
        prop_eval_dict.get("score_config_hash", SCORE_CONFIG_HASH),
        prop_eval_dict.get("score_config_snapshot", SCORE_CONFIG_SNAPSHOT),
        now
    ))
    pe_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return pe_id


def record_notification(property_id: int, notification_type: str, telegram_message_id: str = None, db_path=None) -> int:
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO notifications (property_id, notification_type, sent_at, telegram_message_id)
        VALUES (?, ?, ?, ?)
    """, (property_id, notification_type, now, telegram_message_id))
    notif_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return notif_id


def has_been_notified(property_id: int, notification_type: str, db_path=None) -> bool:
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 1 FROM notifications
        WHERE property_id = ? AND notification_type = ?
    """, (property_id, notification_type))
    row = cursor.fetchone()
    conn.close()
    return row is not None


def get_pending_properties(db_path=None) -> List[sqlite3.Row]:
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT p.*
        FROM properties p
        LEFT JOIN home_reports hr ON p.id = hr.property_id
        WHERE hr.id IS NULL OR p.processing_status = 'discovered'
    """)
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_unnotified_candidates(notification_type: str = "new_candidate", db_path=None) -> List[sqlite3.Row]:
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            p.id AS property_id,
            p.url,
            p.title,
            p.address,
            p.listing_price,
            p.listing_price_text,
            p.price_type,
            p.bedrooms,
            p.property_type,
            p.floor_level,
            p.floor_area_m2,
            p.council_tax_band,
            p.garden_type,
            p.glazing_type,
            p.aspect,
            p.heating_type,
            p.neighborhood_raw,
            p.neighborhood_canonical,
            pe.id AS preference_evaluation_id,
            pe.hard_pref_match,
            pe.disqualification_reasons,
            pe.missing_fields,
            pe.preference_score,
            pe.preference_breakdown,
            hr.id AS home_report_id,
            hr.report_url,
            hr.report_date,
            hr.valuation AS hr_valuation,
            hr.epc_rating,
            hr.valuation_source,
            fe.id AS financial_evaluation_id,
            fe.estimated_offer,
            fe.mortgage_amount,
            fe.mortgage_ltv,
            fe.cash_to_purchase,
            fe.cash_required,
            fe.lbtt,
            fe.legal_fee,
            fe.valuation_to_listing_ratio,
            fe.valuation_premium_percent,
            fe.offer_to_valuation_ratio,
            fe.price_per_m2,
            fe.valuation_per_m2,
            fe.affordability_state,
            fe.data_quality,
            fe.financial_score,
            pev.id AS property_evaluation_id,
            pev.quality_score,
            pev.overall_score AS score,
            pev.score_breakdown
        FROM properties p
        JOIN home_reports hr ON p.id = hr.property_id
        JOIN financial_evaluations fe ON p.id = fe.property_id AND fe.home_report_id = hr.id
        JOIN property_evaluations pev ON p.id = pev.property_id AND (pev.home_report_id IS NULL OR pev.home_report_id = hr.id) AND (pev.financial_evaluation_id IS NULL OR pev.financial_evaluation_id = fe.id)
        JOIN preference_evaluations pe ON p.id = pe.property_id AND (pev.preference_evaluation_id IS NULL OR pev.preference_evaluation_id = pe.id)
        LEFT JOIN notifications n ON p.id = n.property_id AND n.notification_type = ?
        WHERE fe.affordability_state IN ('AFFORDABLE', 'NEAR_LIMIT')
          AND pe.hard_pref_match = 'MATCH'
          AND n.id IS NULL
    """, (notification_type,))
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_system_stats(db_path=None) -> Dict[str, Any]:
    """Retrieve system operational statistics for Telegram dashboard."""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM properties")
    total_props = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM properties WHERE listing_status = 'active'")
    active_props = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM properties WHERE processing_status = 'discovered'")
    pending_props = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM preference_evaluations WHERE hard_pref_match = 'DISQUALIFIED'")
    disqualified_props = cursor.fetchone()[0]

    cursor.execute("""
        SELECT
            SUM(CASE WHEN fe.affordability_state = 'AFFORDABLE' THEN 1 ELSE 0 END) as affordable,
            SUM(CASE WHEN fe.affordability_state = 'NEAR_LIMIT' THEN 1 ELSE 0 END) as near_limit,
            SUM(CASE WHEN fe.affordability_state = 'UNAFFORDABLE' THEN 1 ELSE 0 END) as unaffordable
        FROM financial_evaluations fe
        LEFT JOIN preference_evaluations pe ON fe.property_id = pe.property_id
        WHERE pe.hard_pref_match IS NULL OR pe.hard_pref_match = 'MATCH'
    """)
    aff_row = cursor.fetchone()
    affordable_count = (aff_row["affordable"] or 0) if aff_row else 0
    near_limit_count = (aff_row["near_limit"] or 0) if aff_row else 0
    unaffordable_count = (aff_row["unaffordable"] or 0) if aff_row else 0

    cursor.execute("SELECT COUNT(*) FROM notifications")
    notifications_count = cursor.fetchone()[0]

    cursor.execute("SELECT MAX(listing_last_seen) FROM properties")
    last_seen = cursor.fetchone()[0] or "N/A"

    conn.close()
    return {
        "total_properties": total_props,
        "active_properties": active_props,
        "pending_properties": pending_props,
        "disqualified_properties": disqualified_props,
        "affordable_count": affordable_count,
        "near_limit_count": near_limit_count,
        "unaffordable_count": unaffordable_count,
        "notifications_sent": notifications_count,
        "last_updated": last_seen
    }


def get_top_candidates(limit: int = 10, db_path=None) -> List[sqlite3.Row]:
    """Retrieve top-scoring candidate properties for Telegram /candidates command."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            p.id AS property_id,
            p.url,
            p.title,
            p.address,
            p.listing_price,
            p.listing_price_text,
            p.price_type,
            p.bedrooms,
            p.property_type,
            p.floor_area_m2,
            p.council_tax_band,
            p.garden_type,
            p.glazing_type,
            p.aspect,
            p.heating_type,
            p.neighborhood_raw,
            p.neighborhood_canonical,
            pe.hard_pref_match,
            pe.disqualification_reasons,
            pe.preference_score,
            hr.report_date,
            hr.valuation AS hr_valuation,
            hr.epc_rating,
            hr.valuation_source,
            fe.estimated_offer,
            fe.mortgage_amount,
            fe.mortgage_ltv,
            fe.cash_to_purchase,
            fe.cash_required,
            fe.lbtt,
            fe.legal_fee,
            fe.valuation_premium_percent,
            fe.price_per_m2,
            fe.affordability_state,
            fe.data_quality,
            fe.financial_score,
            pev.quality_score,
            pev.overall_score AS score,
            pev.score_breakdown
        FROM properties p
        JOIN home_reports hr ON p.id = hr.property_id
        JOIN financial_evaluations fe ON p.id = fe.property_id AND fe.home_report_id = hr.id
        LEFT JOIN property_evaluations pev ON p.id = pev.property_id AND pev.home_report_id = hr.id AND pev.financial_evaluation_id = fe.id
        LEFT JOIN preference_evaluations pe ON p.id = pe.property_id AND (pev.preference_evaluation_id = pe.id OR pev.id IS NULL)
        WHERE (pe.hard_pref_match IS NULL OR pe.hard_pref_match = 'MATCH')
          AND fe.affordability_state IN ('AFFORDABLE', 'NEAR_LIMIT')
        ORDER BY COALESCE(pev.overall_score, 0.0) DESC, fe.cash_required ASC
        LIMIT ?
    """, (limit,))
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_new_listings(limit: int = 10, db_path=None) -> List[sqlite3.Row]:
    """Retrieve properties discovered recently for Telegram /new command."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            p.id AS property_id,
            p.url,
            p.title,
            p.address,
            p.listing_price,
            p.listing_price_text,
            p.bedrooms,
            p.floor_area_m2,
            p.listing_first_seen,
            pe.hard_pref_match,
            hr.valuation AS hr_valuation,
            hr.epc_rating,
            fe.cash_required,
            fe.affordability_state,
            fe.financial_score,
            pev.quality_score,
            pev.overall_score AS score
        FROM properties p
        LEFT JOIN home_reports hr ON p.id = hr.property_id
        LEFT JOIN financial_evaluations fe ON p.id = fe.property_id AND (hr.id IS NULL OR fe.home_report_id = hr.id)
        LEFT JOIN property_evaluations pev ON p.id = pev.property_id AND (hr.id IS NULL OR pev.home_report_id = hr.id)
        LEFT JOIN preference_evaluations pe ON p.id = pe.property_id
        ORDER BY p.id DESC
        LIMIT ?
    """, (limit,))
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_property_details(property_id: int, db_path=None) -> Optional[sqlite3.Row]:
    """Retrieve full combined details for a single property by ID for Telegram /property command."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            p.id AS property_id,
            p.url,
            p.title,
            p.address,
            p.listing_price,
            p.listing_price_text,
            p.price_type,
            p.bedrooms,
            p.property_type,
            p.floor_level,
            p.floor_area_m2,
            p.council_tax_band,
            p.garden_type,
            p.glazing_type,
            p.aspect,
            p.heating_type,
            p.neighborhood_raw,
            p.neighborhood_canonical,
            p.aspect_source,
            p.garden_source,
            p.heating_source,
            p.glazing_source,
            p.council_tax_source,
            p.facts_extracted_at,
            p.listing_status,
            p.listing_first_seen,
            p.listing_last_seen,
            pe.id AS preference_evaluation_id,
            pe.hard_pref_match,
            pe.disqualification_reasons,
            pe.missing_fields,
            pe.preference_score,
            pe.preference_breakdown,
            hr.report_date,
            hr.valuation AS hr_valuation,
            hr.epc_rating,
            hr.valuation_source,
            fe.id AS financial_evaluation_id,
            fe.estimated_offer,
            fe.mortgage_amount,
            fe.mortgage_ltv,
            fe.cash_to_purchase,
            fe.cash_required,
            fe.lbtt,
            fe.legal_fee,
            fe.valuation_premium_percent,
            fe.price_per_m2,
            fe.affordability_state,
            fe.data_quality,
            fe.financial_score,
            pev.id AS property_evaluation_id,
            pev.quality_score,
            pev.overall_score AS score,
            pev.score_breakdown
        FROM properties p
        LEFT JOIN home_reports hr ON p.id = hr.property_id
        LEFT JOIN financial_evaluations fe ON p.id = fe.property_id AND (hr.id IS NULL OR fe.home_report_id = hr.id)
        LEFT JOIN property_evaluations pev ON p.id = pev.property_id AND (hr.id IS NULL OR pev.home_report_id = hr.id) AND (fe.id IS NULL OR pev.financial_evaluation_id = fe.id)
        LEFT JOIN preference_evaluations pe ON p.id = pe.property_id AND (pev.preference_evaluation_id = pe.id OR pev.id IS NULL)
        WHERE p.id = ?
        ORDER BY fe.id DESC
        LIMIT 1
    """, (property_id,))
    row = cursor.fetchone()
    conn.close()
    return row


def search_properties(query_str: str, limit: int = 5, db_path=None) -> List[sqlite3.Row]:
    """Search properties matching address, title or location for Telegram /search command."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    pattern = f"%{query_str.strip()}%"
    cursor.execute("""
        SELECT
            p.id AS property_id,
            p.url,
            p.title,
            p.address,
            p.listing_price,
            p.listing_price_text,
            p.bedrooms,
            p.floor_area_m2,
            p.neighborhood_raw,
            p.neighborhood_canonical,
            pe.hard_pref_match,
            pe.disqualification_reasons,
            hr.valuation AS hr_valuation,
            hr.epc_rating,
            fe.cash_required,
            fe.affordability_state,
            fe.financial_score,
            pev.quality_score,
            pev.overall_score AS score
        FROM properties p
        LEFT JOIN home_reports hr ON p.id = hr.property_id
        LEFT JOIN financial_evaluations fe ON p.id = fe.property_id AND (hr.id IS NULL OR fe.home_report_id = hr.id)
        LEFT JOIN property_evaluations pev ON p.id = pev.property_id AND (hr.id IS NULL OR pev.home_report_id = hr.id)
        LEFT JOIN preference_evaluations pe ON p.id = pe.property_id
        WHERE p.title LIKE ? OR p.address LIKE ? OR p.url LIKE ?
        ORDER BY p.id DESC
        LIMIT ?
    """, (pattern, pattern, pattern, limit))
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_market_stats(db_path=None) -> Dict[str, Any]:
    """Aggregate Edinburgh market intelligence metrics for Telegram /stats command."""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            AVG(p.listing_price) as avg_asking_price,
            AVG(hr.valuation) as avg_hr_valuation,
            AVG(fe.price_per_m2) as avg_price_per_m2,
            AVG(fe.valuation_premium_percent) as avg_valuation_premium
        FROM properties p
        JOIN home_reports hr ON p.id = hr.property_id
        JOIN financial_evaluations fe ON p.id = fe.property_id
        WHERE p.listing_price IS NOT NULL AND hr.valuation > 0
    """)
    agg = cursor.fetchone()

    cursor.execute("""
        SELECT council_tax_band, COUNT(*) as count
        FROM properties
        WHERE council_tax_band IS NOT NULL AND council_tax_band != 'unknown'
        GROUP BY council_tax_band
        ORDER BY council_tax_band
    """)
    tax_bands = {row["council_tax_band"]: row["count"] for row in cursor.fetchall()}

    conn.close()
    return {
        "avg_asking_price": agg["avg_asking_price"] if agg and agg["avg_asking_price"] else 0.0,
        "avg_hr_valuation": agg["avg_hr_valuation"] if agg and agg["avg_hr_valuation"] else 0.0,
        "avg_price_per_m2": agg["avg_price_per_m2"] if agg and agg["avg_price_per_m2"] else 0.0,
        "avg_valuation_premium": agg["avg_valuation_premium"] if agg and agg["avg_valuation_premium"] else 0.0,
        "tax_band_counts": tax_bands
    }


def cleanup_stale_listings(days_threshold: int = 7, db_path=None) -> int:
    """
    Mark active properties as 'stale' if they have not been observed in the last N days.
    Returns count of cleaned properties.
    """
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE properties
        SET listing_status = 'stale'
        WHERE listing_status = 'active'
          AND (julianday('now') - julianday(listing_last_seen)) > ?
    """, (days_threshold,))
    count = cursor.rowcount
    conn.commit()
    conn.close()
    return count
