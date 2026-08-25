"""
FastAPI Webhook and REST API Endpoints.
Supports:
1. Meta WhatsApp Cloud API Webhook (Verification + Inbound Message Parser)
2. Twilio WhatsApp Inbound Webhook (TwiML generator)
3. Full REST API for CRM Dashboard, Lead Inspection, Exports, and Webhook Testing
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Request, Response, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse, PlainTextResponse, JSONResponse
import httpx

from src.config import (
    WHATSAPP_VERIFY_TOKEN,
    WHATSAPP_API_TOKEN,
    WHATSAPP_PHONE_NUMBER_ID,
    WHATSAPP_VERSION,
)
from src.models import (
    InquiryMessage,
    BotResponse,
    LeadStage,
)
from src.storage import CRMStorage
from src.bot_engine import BotEngine

router = APIRouter()
storage = CRMStorage()
bot_engine = BotEngine(storage=storage)


# =================================================================
# 1. META WHATSAPP CLOUD API WEBHOOKS
# =================================================================

@router.get("/webhook/whatsapp")
async def verify_meta_webhook(request: Request):
    """
    Verification endpoint for Meta WhatsApp Cloud API.
    Meta sends GET request with hub.mode, hub.verify_token, hub.challenge.
    """
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode == "subscribe" and token == WHATSAPP_VERIFY_TOKEN:
        return PlainTextResponse(content=challenge, status_code=200)
    
    raise HTTPException(status_code=403, detail="Verification token mismatch")


@router.post("/webhook/whatsapp")
async def handle_meta_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Webhook handler for Meta WhatsApp Cloud API.
    Processes incoming messages, interactive button replies, and status updates.
    """
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    # Verify if payload contains WhatsApp entry
    entry_list = payload.get("entry", [])
    if not entry_list:
        return {"status": "ignored", "reason": "No entry found"}

    for entry in entry_list:
        changes = entry.get("changes", [])
        for change in changes:
            value = change.get("value", {})
            messages = value.get("messages", [])
            contacts = value.get("contacts", [])

            if not messages:
                continue

            contact_name = None
            if contacts:
                contact_name = contacts[0].get("profile", {}).get("name")

            for msg in messages:
                msg_from = msg.get("from")
                msg_type = msg.get("type")
                msg_text = ""

                # Extract text based on message type
                if msg_type == "text":
                    msg_text = msg.get("text", {}).get("body", "")
                elif msg_type == "interactive":
                    interactive = msg.get("interactive", {})
                    if interactive.get("type") == "button_reply":
                        msg_text = interactive.get("button_reply", {}).get("title", "")
                    elif interactive.get("type") == "list_reply":
                        msg_text = interactive.get("list_reply", {}).get("title", "")
                elif msg_type == "button":
                    msg_text = msg.get("button", {}).get("text", "")

                if msg_from and msg_text:
                    inbound = InquiryMessage(
                        sender_id=f"+{msg_from}" if not msg_from.startswith("+") else msg_from,
                        sender_name=contact_name,
                        text=msg_text,
                        source="meta_whatsapp",
                        raw_payload=msg,
                    )
                    # Process through bot state engine
                    bot_reply = bot_engine.process_message(inbound)

                    # If Meta API token is configured, send reply back via Graph API in background
                    if WHATSAPP_API_TOKEN and WHATSAPP_PHONE_NUMBER_ID:
                        background_tasks.add_task(
                            send_meta_whatsapp_message,
                            to_phone=msg_from,
                            response=bot_reply
                        )

    return {"status": "success", "processed_at": datetime.now().isoformat()}


async def send_meta_whatsapp_message(to_phone: str, response: BotResponse):
    """Sends outbound message via Meta WhatsApp Graph API."""
    url = f"https://graph.facebook.com/{WHATSAPP_VERSION}/{WHATSAPP_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_API_TOKEN}",
        "Content-Type": "application/json"
    }

    clean_to = to_phone.replace("+", "").replace(" ", "")

    # If quick replies exist, send interactive button message (up to 3 buttons supported by Meta)
    if response.quick_replies and len(response.quick_replies) <= 3:
        buttons = []
        for qr in response.quick_replies:
            buttons.append({
                "type": "reply",
                "reply": {
                    "id": qr.id[:256],
                    "title": qr.title[:20]  # Meta limit is 20 chars
                }
            })
        body = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_to,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": response.text},
                "action": {"buttons": buttons}
            }
        }
    else:
        # Standard text message
        body = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_to,
            "type": "text",
            "text": {"body": response.text, "preview_url": True}
        }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, headers=headers, json=body)
            return resp.status_code == 200
    except Exception as err:
        print(f"[Meta API Error] Failed to send message to {clean_to}: {err}")
        return False


# =================================================================
# 2. TWILIO WHATSAPP WEBHOOK
# =================================================================

@router.post("/webhook/twilio")
async def handle_twilio_webhook(request: Request):
    """
    Twilio WhatsApp Webhook.
    Receives application/x-www-form-urlencoded POST and returns TwiML response.
    """
    form_data = await request.form()
    sender = form_data.get("From", "")       # e.g., "whatsapp:+919876543210"
    body = form_data.get("Body", "")
    profile_name = form_data.get("ProfileName", None)

    clean_phone = sender.replace("whatsapp:", "").strip()

    if clean_phone and body:
        inbound = InquiryMessage(
            sender_id=clean_phone,
            sender_name=profile_name,
            text=body,
            source="twilio",
            raw_payload=dict(form_data),
        )
        bot_reply = bot_engine.process_message(inbound)

        # Build TwiML XML
        twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Message>{bot_reply.text}</Message>
</Response>"""
        return Response(content=twiml, media_type="application/xml")

    return Response(content="<Response></Response>", media_type="application/xml")


# =================================================================
# 3. REST API FOR CRM & SIMULATOR
# =================================================================

@router.post("/api/chat", response_model=BotResponse)
async def api_chat(payload: Dict[str, Any]):
    """
    Direct REST API endpoint to send a message to the bot engine.
    Used by the interactive Web Simulator and test benches.
    """
    phone = payload.get("phone", "+919876543210")
    name = payload.get("name", None)
    text = payload.get("text", "")

    if not text:
        raise HTTPException(status_code=400, detail="Message text is required")

    inbound = InquiryMessage(
        sender_id=phone,
        sender_name=name,
        text=text,
        source="simulator",
    )
    response = bot_engine.process_message(inbound)
    return response


@router.get("/api/leads")
async def api_get_leads(
    stage: Optional[str] = None,
    min_score: Optional[int] = None,
    search: Optional[str] = None,
):
    """Returns list of leads from CRM with optional filters."""
    leads = storage.get_all_leads(stage=stage, min_score=min_score, search=search)
    return [l.model_dump() for l in leads]


@router.get("/api/leads/{phone}")
async def api_get_lead_detail(phone: str):
    """Returns detailed lead profile, chat message history, and bookings."""
    clean_phone = phone.strip().replace(" ", "").replace("-", "")
    lead = storage.get_lead(clean_phone)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    history = storage.get_chat_history(clean_phone)
    return {
        "lead": lead.model_dump(),
        "history": [h.model_dump() for h in history],
    }


@router.get("/api/metrics")
async def api_get_metrics():
    """Returns real-time dashboard stats and conversion funnel metrics."""
    return storage.get_dashboard_metrics()


@router.get("/api/export/excel")
async def api_export_excel():
    """Generates and downloads styled Excel CRM workbook (.xlsx)."""
    filepath = storage.export_to_excel()
    return FileResponse(
        path=filepath,
        filename=f"whatsapp_crm_leads_{datetime.now().strftime('%Y%m%d')}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/api/export/csv")
async def api_export_csv():
    """Generates and downloads CSV file for Google Sheets / Zoho import."""
    filepath = storage.export_to_csv()
    return FileResponse(
        path=filepath,
        filename=f"whatsapp_crm_leads_{datetime.now().strftime('%Y%m%d')}.csv",
        media_type="text/csv",
    )


@router.post("/api/reset/{phone}")
async def api_reset_phone(phone: str):
    """Resets session, chat logs, and bookings for a specific phone number."""
    storage.reset_lead_session(phone)
    return {"status": "reset_complete", "phone": phone}


@router.post("/api/seed-sample")
async def api_seed_sample_data():
    """Seeds sample Indian SMB leads into CRM database."""
    storage.seed_sample_leads()
    return {"status": "seeded", "message": "5 realistic SMB leads populated in CRM"}
