"""
WebSocket and Web Simulator Server for WhatsApp Lead Bot.
Provides:
1. Real-time bi-directional WebSocket connection for instant chat simulation with realistic typing delay.
2. Live CRM synchronization emitting lead state, score, tags, and booking updates.
3. Fast HTML rendering for browser-based interactive WhatsApp phone interface.
"""

import asyncio
import json
from pathlib import Path
from typing import Dict, Set
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from src.config import BASE_DIR, BUSINESS_NAME, BUSINESS_PHONE
from src.models import InquiryMessage, BotResponse
from src.storage import CRMStorage
from src.bot_engine import BotEngine

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
storage = CRMStorage()
bot_engine = BotEngine(storage=storage)


class ConnectionManager:
    """Manages active WebSocket connections for live simulator clients."""
    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = {}

    async def connect(self, phone: str, websocket: WebSocket):
        await websocket.accept()
        if phone not in self.active_connections:
            self.active_connections[phone] = set()
        self.active_connections[phone].add(websocket)

    def disconnect(self, phone: str, websocket: WebSocket):
        if phone in self.active_connections:
            self.active_connections[phone].discard(websocket)
            if not self.active_connections[phone]:
                del self.active_connections[phone]

    async def send_personal_message(self, message: dict, websocket: WebSocket):
        await websocket.send_text(json.dumps(message))

    async def broadcast_to_phone(self, phone: str, message: dict):
        if phone in self.active_connections:
            for connection in list(self.active_connections[phone]):
                try:
                    await connection.send_text(json.dumps(message))
                except Exception:
                    pass


manager = ConnectionManager()


@router.get("/", response_class=HTMLResponse)
async def get_simulator_page(request: Request):
    """Renders the interactive WhatsApp Web Simulator page."""
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "business_name": BUSINESS_NAME,
            "business_phone": BUSINESS_PHONE,
        }
    )


@router.websocket("/ws/chat/{phone}")
async def websocket_chat_endpoint(websocket: WebSocket, phone: str):
    """
    WebSocket endpoint handling real-time chat with the WhatsApp Lead Bot.
    Simulates typing status, provides instant response with quick replies, and pushes updated CRM lead state.
    """
    clean_phone = phone.strip().replace(" ", "").replace("-", "")
    await manager.connect(clean_phone, websocket)

    try:
        # Fetch or create lead
        lead = storage.get_or_create_lead(clean_phone)
        history = storage.get_chat_history(clean_phone)

        # Send initial sync payload
        init_payload = {
            "type": "init_sync",
            "lead": lead.model_dump(mode="json"),
            "history": [h.model_dump(mode="json") for h in history],
        }
        await manager.send_personal_message(init_payload, websocket)

        # If it's a completely new session with no messages, send welcome greeting automatically
        if not history:
            # Short delay for realistic feel
            await asyncio.sleep(0.3)
            # Send typing indicator
            await manager.send_personal_message({"type": "typing", "status": True}, websocket)
            await asyncio.sleep(0.6)
            await manager.send_personal_message({"type": "typing", "status": False}, websocket)

            greeting_resp = bot_engine.process_message(InquiryMessage(
                sender_id=clean_phone,
                sender_name=lead.name,
                text="Hi",
                source="simulator_auto"
            ))
            
            refreshed_lead = storage.get_lead(clean_phone)
            await manager.send_personal_message({
                "type": "bot_response",
                "response": greeting_resp.model_dump(mode="json"),
                "lead": refreshed_lead.model_dump(mode="json") if refreshed_lead else lead.model_dump(mode="json"),
            }, websocket)

        # Listen for messages
        while True:
            data_text = await websocket.receive_text()
            try:
                data = json.loads(data_text)
            except Exception:
                data = {"text": data_text}

            msg_text = data.get("text", "").strip()
            sender_name = data.get("name", None)

            if not msg_text:
                continue

            # Echo user message confirmation
            user_msg_event = {
                "type": "user_message",
                "text": msg_text,
                "timestamp": asyncio.get_event_loop().time(),
            }
            await manager.send_personal_message(user_msg_event, websocket)

            # Send typing status
            await manager.send_personal_message({"type": "typing", "status": True}, websocket)
            
            # Realistic typing delay (400ms - 800ms)
            await asyncio.sleep(0.6)
            
            # Turn off typing
            await manager.send_personal_message({"type": "typing", "status": False}, websocket)

            # Process through bot state engine
            inbound = InquiryMessage(
                sender_id=clean_phone,
                sender_name=sender_name,
                text=msg_text,
                source="simulator",
            )
            bot_reply = bot_engine.process_message(inbound)
            refreshed_lead = storage.get_lead(clean_phone)

            # Push response to client
            await manager.send_personal_message({
                "type": "bot_response",
                "response": bot_reply.model_dump(mode="json"),
                "lead": refreshed_lead.model_dump(mode="json") if refreshed_lead else None,
            }, websocket)

    except WebSocketDisconnect:
        manager.disconnect(clean_phone, websocket)
    except Exception as e:
        manager.disconnect(clean_phone, websocket)
