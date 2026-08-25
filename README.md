# 📱 WhatsApp Business & Lead Automation Engine (`whatsapp-lead-bot`)

> **High-Converting Conversational Lead Qualification, Meta Cloud API Webhook, SQLite CRM & Interactive Live Web Simulator for Indian & Global SMBs.**

[![FastAPI](https://img.shields.io/badge/FastAPI-0.141+-009688.svg?style=flat&logo=fastapi)](https://fastapi.tiangolo.com)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-3776AB.svg?style=flat&logo=python)](https://python.org)
[![Meta Cloud API](https://img.shields.io/badge/Meta_WhatsApp-Cloud_API_Ready-25D366.svg?style=flat&logo=whatsapp)](https://developers.facebook.com/docs/whatsapp/cloud-api)
[![Twilio Ready](https://img.shields.io/badge/Twilio-WhatsApp_Webhook-F22F46.svg?style=flat&logo=twilio)](https://www.twilio.com/whatsapp)
[![Excel Styled](https://img.shields.io/badge/CRM_Export-OpenPyXL_Styled_.xlsx-107C41.svg?style=flat&logo=microsoftexcel)](https://openpyxl.readthedocs.io)

---

## 🌟 Overview & Value Proposition

**`whatsapp-lead-bot`** is an enterprise-grade, lightweight WhatsApp Business automation engine built with **FastAPI**, **Pydantic**, **SQLite**, and **WebSockets**.

In competitive markets (Real Estate, Healthcare Clinics, Coaching Centers, D2C, and B2B Agencies), **80% of inbound leads drop off if not contacted within the first 5 minutes**. This engine automates:
1. **Instant 24/7 Greeting & Intent Recognition** (English + Hinglish).
2. **5-Step Interactive Lead Qualification** (Service Need → Specific Requirement → Timeline → Budget Bracket → City & Email).
3. **Dynamic Lead Scoring (0–100)** with automatic badge tagging (`🔥 Hot Lead`, `💰 High Ticket`, `⚡ Urgent Timeline`).
4. **Automated Slot Booking** with unique reference IDs (`BK-XXXXXX`).
5. **1-Click Executive Excel Export (`.xlsx`)** with branded KPI summaries, zebra striping, and Google Sheets CSV sync.
6. **Live Interactive Web Simulator** (`http://localhost:8050`) featuring an animated WhatsApp smartphone UI, real-time typing indicators, quick reply pills, audio chimes, and a live CRM Inspector.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    subgraph InboundChannels["Inbound Channels"]
        A1["📱 WhatsApp User (Meta Cloud API)"] -->|POST /webhook/whatsapp| WH["FastAPI Webhook Receiver"]
        A2["⚡ Twilio Sandbox / Number"] -->|POST /webhook/twilio| WH
        A3["💻 Interactive Web Simulator (Browser)"] -->|WebSocket /ws/chat/{phone}| SIM["Simulator Engine"]
        A4["⌨️ Terminal Interactive CLI"] -->|--simulate-chat| CLI["CLI Runner"]
    end

    subgraph BotCore["Conversational State Engine (src/bot_engine.py)"]
        WH --> ENGINE["BotEngine State Machine"]
        SIM --> ENGINE
        CLI --> ENGINE
        
        ENGINE --> INTENT["Global Intent & FAQ Parser\n• Pricing Breakdown\n• Office Location\n• Portfolio Proof\n• Human Agent Escalation"]
        ENGINE --> FUNNEL["Qualification Funnel\n1. Greeting & Name\n2. Service Category\n3. Timeline Intent\n4. Budget Bracket\n5. Slot Scheduler"]
        ENGINE --> SCORING["Lead Scoring Algorithm\n(0-100 Score & Tagging)"]
    end

    subgraph StorageCRM["Persistence & Sync (src/storage.py)"]
        SCORING --> DB[("SQLite Database\n(leads, messages, bookings)")]
        DB --> EXCEL["📊 Styled Excel (.xlsx)\nExecutive Dashboard + Badges"]
        DB --> CSV["📋 Google Sheets CSV"]
        DB --> API["🚀 REST API (/api/leads, /api/metrics)"]
    end

    subgraph Outbound["Outbound Delivery"]
        ENGINE -->|Meta Graph API| META_OUT["WhatsApp Cloud Message"]
        ENGINE -->|TwiML Response| TWILIO_OUT["Twilio XML Response"]
        ENGINE -->|WS Event| BROWSER["Live Browser WhatsApp Bubble"]
    end
```

---

## ⚡ Quickstart Guide

### 1. Installation (Using `uv`)

```bash
# Clone the repository
git clone https://github.com/arandomguyalive/whatsapp-lead-bot.git
cd whatsapp-lead-bot

# Install dependencies and sync virtual environment
uv sync
```

### 2. Configure Environment (`.env`)

Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

Configuration parameters:
```env
# Server
HOST=0.0.0.0
PORT=8050

# Business Details
BUSINESS_NAME=Apex Business & Growth Solutions
BUSINESS_PHONE=+91 98765 43210
BUSINESS_CITY=Bangalore, India

# Meta WhatsApp Cloud API (Optional for live production)
WHATSAPP_VERIFY_TOKEN=leadbot_verify_secret_2026
WHATSAPP_API_TOKEN=your_meta_token_here
WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id_here

# Twilio (Optional)
TWILIO_ACCOUNT_SID=your_twilio_sid
TWILIO_AUTH_TOKEN=your_twilio_auth_token
```

---

## 🖥️ Running Modes

### 1. Launch Web Server & Interactive Simulator (Port 8050)
```bash
uv run python main.py --serve
```
Open **[http://localhost:8050](http://localhost:8050)** in your browser to experience:
- 📱 **Animated WhatsApp Phone UI** with realistic typing indicators, audio chimes, and double blue checkmarks.
- ⚡ **Preset Persona Buttons** (Real Estate Buyer, Dental Patient, UPSC Aspirant, D2C Shopper).
- 📊 **Live Lead Inspector** showing the real-time 0–100 score gauge, extracted attributes, and funnel progress.
- 📁 **1-Click Export Buttons** for styled Excel `.xlsx` and Google Sheets CSV.
- 🛠️ **Meta Webhook Simulator** testbench.

### 2. Interactive Terminal CLI Chat
```bash
uv run python main.py --simulate-chat --name "Rajesh Kumar" --phone "+919876543210"
```
Simulate customer interactions directly from your terminal with rich tables, color badges, and qualification inspector tables!

### 3. Seed Realistic Demo Indian SMB Leads
```bash
uv run python main.py --seed-demo
```
Pre-populates 5 high-converting leads across Real Estate, Dental Clinics, UPSC Coaching, D2C Fashion, and B2B SaaS.

### 4. Export CRM Database to Styled Excel
```bash
uv run python main.py --export-excel
```
Generates an executive-styled `.xlsx` workbook featuring:
- **Executive Summary Dashboard** with KPI cards (Total Leads, Conversion %, Total Bookings) and pipeline breakdown.
- **Qualified Leads Database** with emerald branding, zebra row striping, score badges (Green ≥ 75, Yellow ≥ 45, Gray < 45), and auto-fitted columns.

---

## 🌐 Meta WhatsApp Cloud API Webhook Setup

1. Go to [Meta for Developers](https://developers.facebook.com/) → Your App → **WhatsApp** → **Configuration**.
2. Set **Callback URL**: `https://your-domain.com/webhook/whatsapp` (use ngrok/Cloudflare tunnel for local testing).
3. Set **Verify Token**: `leadbot_verify_secret_2026` (or the value set in `.env`).
4. Click **Verify and Save**.
5. Subscribe to **`messages`** webhook field.

---

## 💼 Indian SMB Sales Pitch & Agency Playbook (₹15,000 – ₹35,000 Packages)

Freelancers, agencies, and developers can package and sell this engine to local Indian businesses with high profit margins:

### 📦 Pricing Packages for SMB Clients

| Package Tier | Setup Fee (One-Time) | Monthly Retainer | Best Suited For | Key Deliverables |
|---|---|---|---|---|
| **Starter Lead Bot** | **₹14,999** ($199) | ₹2,999 / mo | Local Clinics, Salons, Gyms | 24/7 Inbound Greeting, Basic Qualification, Google Sheets Sync, Meta Cloud API Setup |
| **Growth Suite 🔥** | **₹24,999** ($349) | ₹4,999 / mo | Real Estate Brokers, Coaching Centers, Dental Clinics | 5-Step Funnel, Auto-Slot Booking, Lead Scoring (0-100), Styled Excel Reports, WhatsApp Catalog |
| **Enterprise CRM** | **₹34,999** ($499) | ₹8,999 / mo | Real Estate Builders, Multi-Branch Clinics, D2C Brands | Zoho / HubSpot CRM Sync, Priority Callback routing, Multi-Agent Web Simulator, Custom Analytics |

---

### 🎯 Industry-Specific Pitch Scripts

#### 1. 🏠 Real Estate Builders & Property Consultants
> *"Namaste [Builder Name] Ji, when buyers click on your Facebook/Google ads for your 2BHK/3BHK project, 70% of them never answer the callback. Our WhatsApp Engine engages them in under 2 seconds, captures their budget (e.g. ₹80L vs ₹1.8Cr), preferred location, and books an instant site visit directly into your calendar. Last month, a Bangalore developer increased their site-visit rate by 4.2x with zero extra ad spend."*

#### 2. 🩺 Dental, Dermatology & Aesthetic Clinics
> *"Doctor, your reception staff often misses patient WhatsApp inquiries during peak OPD hours. Our automated assistant answers patient queries (Pricing, Invisible Aligners, Hair PRPs), captures symptom details, and books consultation slots 24/7 without disturbing your staff. Let's set up a 14-day live trial."*

#### 3. 📚 UPSC, JEE/NEET & Skill Coaching Centers
> *"Director Sir, students asking for syllabus PDFs and fee structures on WhatsApp usually compare 5 other institutes. Our bot instantly delivers the syllabus brochure, captures their target exam year (2026/2027), and schedules a free counseling callback with your academic counselor before competitors even open their chat."*

#### 4. 👗 D2C & Local Retail Boutiques
> *"Hi [Store Owner], reduce COD returns and shopping cart abandonment! Our WhatsApp engine shares lookbooks, answers sizing questions, and confirms order details automatically, generating higher sales with lower customer acquisition costs."*

---

## 🧪 Automated Testing

Run the end-to-end automated test suite:
```bash
uv run python tests/test_engine.py
```
Coverage includes:
- ✅ SQLite CRM persistence, indexes, and lead score calculator
- ✅ Complete qualification state machine transitions
- ✅ FAQ & Global Intent interceptors (Pricing, Location, Portfolio, Human Handover)
- ✅ Meta WhatsApp Cloud API verification challenge & JSON webhook parsing
- ✅ Twilio TwiML webhook responses
- ✅ Styled openpyxl Excel & CSV exports

---

## 📁 Project Structure

```
whatsapp-lead-bot/
├── .env.example               # Environment template
├── .gitignore                 # Git ignore rules
├── pyproject.toml             # uv package manifest
├── README.md                  # Comprehensive documentation & SMB sales pitch
├── main.py                    # Multi-mode CLI (--serve, --simulate-chat, --export-excel)
├── src/
│   ├── __init__.py            # Package descriptor
│   ├── config.py              # Configuration & env management
│   ├── models.py              # Pydantic models (LeadProfile, BotResponse, Booking)
│   ├── bot_engine.py          # Conversational state machine & lead scoring engine
│   ├── storage.py             # SQLite CRM persistence & styled Excel/CSV exports
│   ├── webhook.py             # Meta Cloud API & Twilio webhook router + REST API
│   └── simulator.py           # WebSocket real-time simulator backend
├── templates/
│   └── index.html             # Animated WhatsApp Phone Web Simulator & CRM Dashboard
├── static/
│   ├── css/
│   │   └── style.css          # WhatsApp wallpaper, bubbles, typing dots & badges
│   └── js/
│       └── app.js             # WebSocket client, sound effects, CRM live updates
├── data/
│   ├── leads.db               # SQLite database
│   └── exports/               # Generated Excel (.xlsx) and CSV files
└── tests/
    └── test_engine.py         # Automated test suite
```

---

## 📄 License
MIT License. Built for SMBs, agencies, and automation consultants worldwide.
