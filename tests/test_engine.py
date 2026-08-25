"""
Automated Test Suite for WhatsApp Lead Bot.
Tests:
- CRM SQLite persistence & lead scoring
- Conversational state machine qualification progression
- Global intents & FAQs (Pricing, Location, Human Handover)
- Meta WhatsApp Cloud API webhook receiver & challenge verification
- Twilio WhatsApp webhook receiver
- Excel & CSV export generation
"""

import sys
import os
import shutil
import tempfile
from pathlib import Path

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from fastapi.testclient import TestClient
from src.models import InquiryMessage, LeadStage, IndustryType
from src.storage import CRMStorage
from src.bot_engine import BotEngine
from main import create_app


def test_storage_and_lead_scoring():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_leads.db"
        storage = CRMStorage(db_path=db_path)

        # Create lead
        lead = storage.get_or_create_lead("+919876500001", name="Vikram Rathore")
        assert lead.phone == "+919876500001"
        assert lead.name == "Vikram Rathore"
        assert lead.stage == LeadStage.NEW

        # Update lead
        lead.industry = IndustryType.REAL_ESTATE
        lead.service_needed = "3BHK Villa"
        lead.budget_bracket = "₹1.5 Cr - ₹2.5 Cr"
        lead.timeline = "Immediate (1-7 Days)"
        lead.city = "Bangalore"
        lead.email = "vikram@example.com"
        lead.stage = LeadStage.QUALIFIED
        lead.lead_score = 85
        lead.tags = ["🔥 Hot Lead", "💰 High Ticket"]
        storage.save_lead(lead)

        fetched = storage.get_lead("+919876500001")
        assert fetched is not None
        assert fetched.service_needed == "3BHK Villa"
        assert fetched.lead_score == 85
        assert "🔥 Hot Lead" in fetched.tags

        # Test metrics
        metrics = storage.get_dashboard_metrics()
        assert metrics["total_leads"] == 1
        assert metrics["qualified_leads"] == 1

        # Test exports
        excel_path = str(Path(tmpdir) / "test_export.xlsx")
        csv_path = str(Path(tmpdir) / "test_export.csv")
        
        exported_xlsx = storage.export_to_excel(excel_path)
        assert os.path.exists(exported_xlsx)
        assert os.path.getsize(exported_xlsx) > 0

        exported_csv = storage.export_to_csv(csv_path)
        assert os.path.exists(exported_csv)
        assert os.path.getsize(exported_csv) > 0
        print("✅ Storage, Scoring & Styled Exports Test Passed!")


def test_bot_engine_qualification_flow():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_leads.db"
        storage = CRMStorage(db_path=db_path)
        engine = BotEngine(storage=storage)
        phone = "+919876500002"

        # 1. Greeting
        r1 = engine.process_message(InquiryMessage(sender_id=phone, text="Hi", sender_name="Pooja Hegde"))
        assert "Welcome" in r1.text or "Namaste" in r1.text
        assert len(r1.quick_replies) > 0

        # 2. Select Service
        r2 = engine.process_message(InquiryMessage(sender_id=phone, text="🏠 Real Estate & Properties"))
        assert "property" in r2.text.lower() or "what type" in r2.text.lower()

        # 3. Requirement Details
        r3 = engine.process_message(InquiryMessage(sender_id=phone, text="Looking for a 3BHK luxury gated villa with garden"))
        assert "planning to get started" in r3.text.lower() or "when" in r3.text.lower()

        # 4. Timeline
        r4 = engine.process_message(InquiryMessage(sender_id=phone, text="⚡ Immediately (1-7 Days)"))
        assert "budget" in r4.text.lower()

        # 5. Budget
        r5 = engine.process_message(InquiryMessage(sender_id=phone, text="💰 ₹1 Crore – ₹2.5 Crores"))
        assert "city" in r5.text.lower() or "email" in r5.text.lower()

        # 6. City & Email
        r6 = engine.process_message(InquiryMessage(sender_id=phone, text="Bangalore, email is pooja@hegde.com"))
        assert "schedule" in r6.text.lower() or "discovery call" in r6.text.lower()
        
        # 7. Slot Booking
        r7 = engine.process_message(InquiryMessage(sender_id=phone, text="🕒 Today at 4:00 PM"))
        assert "confirmed" in r7.text.lower()
        assert "BK-" in r7.text

        lead = storage.get_lead(phone)
        assert lead.stage == LeadStage.SLOT_BOOKED
        assert lead.lead_score >= 80
        assert lead.city == "Bangalore"
        assert lead.email == "pooja@hegde.com"
        print("✅ Conversational Qualification Funnel Test Passed!")


def test_faq_and_global_intents():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_leads.db"
        storage = CRMStorage(db_path=db_path)
        engine = BotEngine(storage=storage)
        phone = "+919876500003"

        # Pricing FAQ
        r_pricing = engine.process_message(InquiryMessage(sender_id=phone, text="What is the pricing for whatsapp bot?"))
        assert "₹14,999" in r_pricing.text
        assert "₹24,999" in r_pricing.text

        # Location FAQ
        r_loc = engine.process_message(InquiryMessage(sender_id=phone, text="Where is your office address?"))
        assert "Office" in r_loc.text or "Bangalore" in r_loc.text

        # Human Handover
        r_human = engine.process_message(InquiryMessage(sender_id=phone, text="I want to talk to a human agent"))
        assert "Senior Advisor" in r_human.text or "callback" in r_human.text

        # Portfolio
        r_port = engine.process_message(InquiryMessage(sender_id=phone, text="Show me past results or case studies"))
        assert "Results" in r_port.text or "Real Estate" in r_port.text
        print("✅ FAQ, Pricing & Human Handover Intents Test Passed!")


def test_api_and_webhooks():
    app = create_app()
    client = TestClient(app)

    # 1. Meta Webhook Verification (Challenge GET)
    resp = client.get("/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=leadbot_verify_secret_2026&hub.challenge=test_challenge_code_123")
    assert resp.status_code == 200
    assert resp.text == "test_challenge_code_123"

    # 2. Meta Inbound Webhook POST
    meta_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "100293848123",
                "changes": [
                    {
                        "value": {
                            "messaging_product": "whatsapp",
                            "contacts": [{"profile": {"name": "Siddharth Mehra"}, "wa_id": "919900112233"}],
                            "messages": [
                                {
                                    "from": "919900112233",
                                    "id": "wamid.12345",
                                    "timestamp": "1756182000",
                                    "text": {"body": "Hi, need automation for clinic"},
                                    "type": "text"
                                }
                            ]
                        },
                        "field": "messages"
                    }
                ]
            }
        ]
    }
    resp = client.post("/webhook/whatsapp", json=meta_payload)
    assert resp.status_code == 200
    assert resp.json()["status"] == "success"

    # 3. Twilio Webhook POST
    twilio_data = {
        "From": "whatsapp:+919900112233",
        "Body": "What is the cost?",
        "ProfileName": "Siddharth Mehra"
    }
    resp_tw = client.post("/webhook/twilio", data=twilio_data)
    assert resp_tw.status_code == 200
    assert "<Response>" in resp_tw.text

    # 4. REST API leads query
    resp_leads = client.get("/api/leads")
    assert resp_leads.status_code == 200
    leads_list = resp_leads.json()
    assert len(leads_list) > 0

    # 5. REST API metrics query
    resp_metrics = client.get("/api/metrics")
    assert resp_metrics.status_code == 200
    assert "total_leads" in resp_metrics.json()

    print("✅ Webhook Endpoints & REST API Test Passed!")


if __name__ == "__main__":
    test_storage_and_lead_scoring()
    test_bot_engine_qualification_flow()
    test_faq_and_global_intents()
    test_api_and_webhooks()
    print("\n🎉 ALL TESTS PASSED SUCCESSFULLY!")
