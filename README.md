# 🏠 FindaHome: Automated Edinburgh Property Engine v3.3

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![SQLite](https://img.shields.io/badge/Database-SQLite-lightgrey.svg)](https://www.sqlite.org/)
[![Google Gemini](https://img.shields.io/badge/AI-Gemini%20Flash-orange.svg)](https://ai.google.dev/)
[![Telegram Bot API](https://img.shields.io/badge/Bot-Telegram%20API-blue.svg)](https://core.telegram.org/bots/api)

> **"I tell it what I want once, then it quietly watches Edinburgh for me."**

**FindaHome** is a headless, automated property discovery and intelligence engine built for the Scottish real estate market (specifically Edinburgh). It scrapes listings, downloads Home Report PDFs, uses Google Gemini to extract exact property valuations and EPC ratings, models exact First Time Buyer (FTB) cash requirements using Scottish tax law, and delivers high-yield notifications straight to your phone via Telegram or terminal CLI.

For a detailed architectural deep-dive and usage walkthrough, see [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md).

---

## 🌟 Key Features

* 💷 **Deterministic Scottish FTB Financial Engine**:
  Models exact cash required for First Time Buyers under Scottish property purchasing conventions:
  $$\text{Total Cash Required} = \text{Deposit (5\% of Valuation)} + \text{Cash Premium (Simulated Offer - Valuation)} + \text{Legal Fees} + \text{Scottish LBTT Tax}$$
  * Strictly enforces configurable cash ceilings (e.g. **£21,000** total cash required).
  * Implements exact Scottish Land and Buildings Transaction Tax (LBTT) First Time Buyer nil-rate bands (£200,000) and progressive tax brackets.
* 📑 **AI-Powered Home Report Extraction**:
  Downloads Home Report PDFs and extracts exact single-figure valuation, report date, and EPC rating using a focused Google Gemini Flash prompt with deterministic regex fallback.
* 📐 **4-Layer Decoupled Data Architecture**:
  * **Layer 1 (Canonical Market Records)**: Factual property observations (`properties`).
  * **Layer 2 (Objective Evaluations)**: Independent Home Reports (`home_reports`) and financial calculations (`financial_evaluations`).
  * **Layer 3 (Personal Fit & Scoring)**: Soft preference scoring (`preference_evaluations`) and overall decision scoring (`property_evaluations`).
  * **Layer 4 (Idempotent Delivery)**: Notification audit log (`notifications`) preventing spam.
* 🧮 **Continuous Mathematical Scoring & Renormalization**:
  * Continuous piece-wise linear financial scoring with asymptotic decay above budget limits.
  * Component weight renormalization for incomplete listings missing floor area or valuation data.
  * Guaranteed score clamping strictly within $[0.0, 100.0]$.
* 🖥️ **Human-First CLI (`./property-engine`)**:
  Rich, ANSI-formatted terminal interface providing clear operational dashboards, candidate summary cards, transparent score explanations, and environment validation.
* 📱 **Interactive Telegram Bot**:
  Real-time push notifications for new affordable candidate matches with 10-second summary cards, inline details inspection, and live preference tuning commands (`/setcash`, `/setbeds`).

---

## 🏗️ Architecture

```mermaid
flowchart TD
    A[ESPC Scraper] -->|Raw Listings| B[(Layer 1: properties)]
    B -->|Pre-HR Gate| C{Cheap Hard Filters}
    C -->|Pass| D[Home Report Downloader]
    C -->|Fail| X[Pre-HR Disqualified]
    D -->|PDF| E[Gemini Flash LLM Extractor]
    E -->|Valuation & EPC| F[(Layer 2: home_reports)]
    F --> G[Scottish FTB Financial Model]
    G --> H[(Layer 2: financial_evaluations)]
    H --> I[Quality & Preference Scoring Engine]
    I --> J[(Layer 3: property_evaluations)]
    J --> K{Affordability Check}
    K -->|Affordable / Near Limit| L[(Layer 4: notifications)]
    L --> M[Telegram Bot Push Alert]
    L --> N[CLI Candidate Dashboard]
```

---

## 🚀 Quickstart Guide

### 1. Prerequisites
* Linux / macOS environment
* Python 3.10+
* Google Gemini API Key ([Get one here](https://aistudio.google.com/))
* Telegram Bot Token & Chat ID (Optional, via [@BotFather](https://t.me/BotFather))

### 2. Installation

```bash
# Clone the repository
git clone https://github.com/naddot/FindaHome.git
cd FindaHome

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Environment Configuration

Copy `.env.example` to `.env` and fill in your API credentials:

```bash
cp .env.example .env
```

Edit `.env`:
```env
GEMINI_API_KEY=your_gemini_api_key_here
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
TELEGRAM_CHAT_ID=your_telegram_chat_id_here
```

### 4. House-Hunting Brief Setup

Initialize your personal preferences interactively or edit `config/preferences.yaml`:

```bash
./property-engine setup
```

Validate your configuration:

```bash
./property-engine config check
```

---

## 💻 CLI Usage (`./property-engine`)

The `./property-engine` executable provides a zero-friction CLI interface:

| Command | Description |
| :--- | :--- |
| `./property-engine status` | Display operational dashboard, database metrics, and API health. |
| `./property-engine candidates` | View high-yield card summaries of top affordable candidate properties. |
| `./property-engine show <id>` | Inspect detailed single property report with cash flow breakdown. |
| `./property-engine explain <id>` | View transparent step-by-step score calculation & hard gate reasoning. |
| `./property-engine config check` | Validate credentials, database, and preference YAML criteria. |
| `./property-engine scan` | Trigger headless property discovery scan (`--dry-run` available). |
| `./property-engine cleanup` | Mark stale listings inactive (not observed in last 7 days). |
| `./property-engine bot` | Start interactive Telegram daemon. |

### Example CLI Output: Operational Dashboard
```text
🏠 Edinburgh Property Discovery Engine v3.3
────────────────────────────────────────────────────────

📊 OPERATIONAL DASHBOARD
────────────────────────────────────────────────────────
  Last Scan Time:      2026-08-09T13:33:58+00:00
  Listings Checked:    39
  Active Listings:     39
  Disqualified:        3
  Affordable Matches:  4 🟢
  Near Limit Matches:  2 🟡
  Notifications Sent:  5 📩
────────────────────────────────────────────────────────
🔧 INFRASTRUCTURE STATUS
  Database SQLite:     Healthy ✅
  Telegram Bot API:    Connected ✅
  Gemini Flash API:    Connected ✅
```

---

## 📱 Telegram Bot Commands

When running `./property-engine bot`, interact directly with your discovery engine from Telegram:

| Telegram Command | Action |
| :--- | :--- |
| `/start` | Welcome menu and dashboard buttons. |
| `/status` | View database statistics and engine status. |
| `/candidates` | Top candidate matches with interactive detail buttons. |
| `/property <id>` | Full cash flow breakdown for a property. |
| `/why <id>` | Transparent score breakdown and key positive drivers. |
| `/run` or `/scan` | Trigger live property discovery scan. |
| `/cleanup` | Clean up stale property listings. |
| `/setcash <amount>` | Set maximum cash ceiling (e.g. `/setcash 21000`). |
| `/setbeds <count>` | Set minimum bedroom requirement (e.g. `/setbeds 2`). |

---

## 🧪 Testing

Run the comprehensive unit test suite:

```bash
PYTHONPATH=. ./venv/bin/pytest
```

---

## 🔒 Security & Privacy

* **Zero Hardcoded Credentials**: API tokens and sensitive parameters are managed exclusively via environment variables (`.env`) or local configuration files (`config/preferences.yaml`).
* **Git Security**: `.gitignore` is configured to prevent committing `.env`, SQLite databases (`*.db`), temporary PDF downloads (`temp_pdfs/`), or virtual environments.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
