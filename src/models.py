"""
Data models and schemas for WhatsApp Lead Bot.
Supports lead qualification stages, message interactions, CRM storage, and booking workflows.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LeadStage(str, Enum):
    NEW = "NEW"                     # Just said hi / initiated
    ENGAGED = "ENGAGED"             # Identified intent / selected industry
    QUALIFYING = "QUALIFYING"       # Answering questions (budget, timeline)
    QUALIFIED = "QUALIFIED"         # High-intent lead qualified
    SLOT_BOOKED = "SLOT_BOOKED"     # Scheduled a demo / appointment / consultation
    FOLLOW_UP = "FOLLOW_UP"         # Requested later contact / incomplete answers
    COLD = "COLD"                   # Out of budget or irrelevant
    LOST = "LOST"                   # Dropped out or unsubscribed


class IndustryType(str, Enum):
    REAL_ESTATE = "REAL_ESTATE"         # Properties, Plots, Villas, Commercial
    HEALTHCARE_CLINIC = "HEALTHCARE"   # Dental, Dermatology, OPD, Wellness
    COACHING_EDTECH = "COACHING"       # UPSC/JEE, Skill Courses, Tuition
    D2C_ECOMMERCE = "D2C_RETAIL"       # Fashion, Jewelry, Electronics, FMCG
    B2B_SERVICES = "B2B_SERVICES"       # Marketing, IT, CA/Legal, Logistics
    GENERAL_SMB = "GENERAL_SMB"         # Local Services, Salon, Events, Gym


class QuickReplyButton(BaseModel):
    id: str
    title: str


class InquiryMessage(BaseModel):
    sender_id: str                      # Phone number or session UUID
    sender_name: Optional[str] = None
    text: str
    timestamp: datetime = Field(default_factory=datetime.now)
    source: str = "whatsapp"            # whatsapp | simulator | twilio | web
    raw_payload: Optional[Dict[str, Any]] = None


class BotResponse(BaseModel):
    recipient_id: str
    text: str
    quick_replies: List[QuickReplyButton] = Field(default_factory=list)
    action_taken: Optional[str] = None
    lead_stage: Optional[LeadStage] = None
    lead_score: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class BookingRequest(BaseModel):
    booking_id: str
    lead_id: str
    phone: str
    lead_name: Optional[str] = "Valued Client"
    preferred_date: str                 # e.g., "Tomorrow" or "2026-08-27"
    slot_time: str                      # e.g., "11:00 AM"
    topic: str                          # e.g., "3BHK Villa Site Visit & Pricing Discussion"
    confirmed: bool = True
    created_at: datetime = Field(default_factory=datetime.now)


class LeadProfile(BaseModel):
    lead_id: str
    phone: str
    name: Optional[str] = None
    business_name: Optional[str] = None
    industry: IndustryType = IndustryType.GENERAL_SMB
    service_needed: Optional[str] = None
    budget_bracket: Optional[str] = None
    timeline: Optional[str] = None
    city: Optional[str] = None
    email: Optional[str] = None
    stage: LeadStage = LeadStage.NEW
    lead_score: int = 10                # 0 to 100
    notes: Optional[str] = ""
    tags: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    last_message_at: datetime = Field(default_factory=datetime.now)
    conversation_state: Dict[str, Any] = Field(default_factory=dict)


class CRMRecord(BaseModel):
    lead_id: str
    phone: str
    name: str
    industry: str
    service_needed: str
    budget_bracket: str
    timeline: str
    city: str
    email: str
    stage: str
    lead_score: int
    tags: str
    notes: str
    created_at: str
    last_message_at: str


class ChatMessageRecord(BaseModel):
    id: Optional[int] = None
    phone: str
    sender: str                         # "user" or "bot"
    text: str
    timestamp: datetime = Field(default_factory=datetime.now)
    metadata: Dict[str, Any] = Field(default_factory=dict)
