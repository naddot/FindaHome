# 🧭 FindaHome Engine Walkthrough & Deep-Dive Guide

Welcome to the comprehensive walkthrough for the **Automated Edinburgh Property Discovery Engine (v3.3)**. This document provides a complete end-to-end breakdown of how the system operates, how listing data is processed across the 4-layer decoupled architecture, and how to use both the CLI and Telegram interfaces.

---

## 📐 1. Architecture & Data Flow

The engine strictly decouples market observations from subjective evaluations across 4 distinct layers:

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                       STAGE 1: ESPC LISTING SCRAPING                    │
│ Scrapes active properties, updates price history & facts (Layer 1)      │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                   STAGE 2: PRE-HOME REPORT HARD GATES                   │
│ Cheap pre-filters (bedrooms, council tax, floor level without garden)   │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │ (Pass)
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│               STAGE 3: PDF DOWNLOAD & GEMINI EXTRACTION                 │
│ Downloads Home Report PDF, uses Gemini Flash to extract valuation & EPC │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │ (Layer 2: home_reports)
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                 STAGE 4: SCOTTISH FTB FINANCIAL CALCULUS                │
│ Models Deposit, Offer Premium (+5%), Legal Fee, and FTB LBTT Tax        │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │ (Layer 2: financial_evaluations)
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│               STAGE 5: DECISION SCORES MATRIX & FIT SCORE               │
│ Calculates Financial, Quality, Preference, & Clamped Overall Scores     │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │ (Layer 3: property_evaluations)
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                 STAGE 6: IDEMPOTENT TELEGRAM NOTIFICATION               │
│ Sends high-yield alert card to Telegram & records delivery (Layer 4)   │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 💷 2. Financial Model & Scottish LBTT Calculus

The engine models the true cash required for a First Time Buyer (FTB) in Scotland:

$$\text{Total Cash Required} = \text{Deposit} + \text{Cash Premium} + \text{Legal Fees} + \text{LBTT Tax}$$

Where:
* **Mortgage Amount** = $\min(0.95 \times \text{HR Valuation}, \text{Simulated Offer})$
* **Deposit** = $\text{HR Valuation} - \text{Mortgage Amount}$ (default 5% of valuation)
* **Simulated Offer** = $\text{Listing Price} \times 1.05$ (+5% over asking)
* **Cash Premium** = $\max(0, \text{Simulated Offer} - \text{HR Valuation})$
* **Scottish FTB LBTT Tax**:
  * Up to £200,000: **0%** (FTB nil-rate band)
  * £200,000 – £250,000: **2%**
  * £250,000 – £325,000: **5%**
  * £325,000 – £750,000: **10%**
  * Over £750,000: **12%**

### Affordability Categorization
* 🟢 **`AFFORDABLE`**: Cash required $\le$ `MAX_PURCHASE_CASH` (default £21,000).
* 🟡 **`NEAR_LIMIT`**: Cash required is within `NEAR_LIMIT_BUFFER` (£21,000 – £23,000).
* 🔴 **`UNAFFORDABLE`**: Cash required exceeds £23,000.

---

## 🖥️ 3. Command-Line Interface (`./property-engine`)

### Checking Operational Dashboard
```bash
./property-engine status
```
Shows active properties, candidate counts, database status, and API connection health.

### Viewing Top Candidate Matches
```bash
./property-engine candidates --limit 5
```
Displays candidate cards complete with prices, cash required, scores breakdown, and positive highlights.

### Inspecting Single Property Deep-Dive
```bash
./property-engine show 28
```
Outputs full cash flow breakdown, property specs, Home Report valuation, EPC, and caveats.

### Transparent Rationale Explanation
```bash
./property-engine explain 28
```
Breaks down the exact mathematical formula and gate evaluations step-by-step.

### Validating Configuration & Credentials
```bash
./property-engine config check
```
Verifies `.env` credentials, SQLite database file, and YAML schema.

### Interactive First-Run Setup
```bash
./property-engine setup
```
Guides you through setting up bedrooms, cash limits, and preferred neighborhoods.

### Stale Listing Cleanup
```bash
./property-engine cleanup --days 7
```
Marks properties inactive if they haven't been seen in scraping runs for over 7 days.

---

## 📱 4. Interactive Telegram Bot

Run `./property-engine bot` to start the daemon.

### Key Bot Commands
* `/start` — Interactive menu dashboard.
* `/status` — Real-time engine & database metrics.
* `/candidates` — High-yield candidates list with inline action buttons (`📄 Details`, `❓ Why`).
* `/property <id>` — Cash breakdown for a specific property ID.
* `/why <id>` — Transparent score explanation and key positive drivers.
* `/run` or `/scan` — Trigger a fresh discovery scan directly from chat.
* `/setcash <amount>` — Live update of cash required limit (e.g. `/setcash 21000`).
* `/setbeds <count>` — Live update of minimum bedrooms (e.g. `/setbeds 2`).
* `/cleanup` — Trigger stale listing cleanup.

---

## ⚙️ 5. Customizing Criteria (`config/preferences.yaml`)

Edit `config/preferences.yaml` to update search preferences:

```yaml
# WHAT I'M LOOKING FOR
property:
  minimum_bedrooms: 2
  minimum_floor_area_m2: 45.0
  excluded_types:
    - studio

location:
  preferred_neighborhoods:
    - marchmont
    - bruntsfield
    - trinity
    - leith
    - morningside
    - stockbridge
    - portobello

# DEALBREAKERS
dealbreakers:
  maximum_council_tax_band: D
  ground_floor_requires_garden: true

# MONEY
budget:
  maximum_cash_required: 21000.0
  near_limit_buffer: 2000.0
  offer_premium_percent: 5.0
  mortgage_ltv: 0.95
  legal_fee: 1800.0
```
