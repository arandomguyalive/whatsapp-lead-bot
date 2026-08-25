"""
Conversational State Machine and Lead Qualification Engine.
Tailored for Indian & Global SMBs across Real Estate, Healthcare, Coaching, D2C, and B2B.
Features:
- Multi-step qualification funnel (Name -> Service -> Requirement -> Timeline -> Budget -> City -> Booking)
- Real-time Lead Scoring (0-100) & Automatic Tagging
- FAQ & Knowledge Base intent recognition (Pricing, Portfolio, Address, Human Handover)
- Hinglish & Conversational English NLP parser
- Instant Slot Booking & Calendar Scheduler
"""

import re
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any

from src.config import (
    BUSINESS_NAME,
    BUSINESS_PHONE,
    BUSINESS_EMAIL,
    BUSINESS_CITY,
    BUSINESS_CURRENCY,
)
from src.models import (
    LeadProfile,
    LeadStage,
    IndustryType,
    InquiryMessage,
    BotResponse,
    QuickReplyButton,
    BookingRequest,
)
from src.storage import CRMStorage


class BotEngine:
    def __init__(self, storage: Optional[CRMStorage] = None):
        self.storage = storage or CRMStorage()

    # -------------------------------------------------------------
    # Main Entry Point: Process Inbound Message
    # -------------------------------------------------------------
    def process_message(self, message: InquiryMessage) -> BotResponse:
        """Process incoming user message through state machine, FAQ parser, and entity extractor."""
        clean_phone = message.sender_id.strip().replace(" ", "").replace("-", "")
        lead = self.storage.get_or_create_lead(clean_phone, name=message.sender_name)

        # Log incoming user message
        self.storage.record_message(
            phone=clean_phone,
            sender="user",
            text=message.text,
            metadata={"source": message.source, "timestamp": message.timestamp.isoformat()}
        )

        user_text = message.text.strip()
        lower_text = user_text.lower()

        # 1. Global Intercepts (Reset, Human Handover, FAQ, Pricing, Portfolio)
        intercept_response = self._handle_global_intents(lead, user_text, lower_text)
        if intercept_response:
            self._finalize_and_log_response(lead, intercept_response)
            return intercept_response

        # 2. Extract Entities from message (Name, Email, City, Budget, Timeline)
        self._extract_entities(lead, user_text, lower_text)

        # 3. State Machine Flow Execution
        state = lead.conversation_state or {}
        current_step = state.get("current_step", "GREETING")

        response = self._run_state_step(lead, current_step, user_text, lower_text)
        
        # 4. Calculate Lead Score & Update CRM
        self._update_lead_scoring(lead)
        self.storage.save_lead(lead)

        # 5. Log Bot Response
        self._finalize_and_log_response(lead, response)
        return response

    # -------------------------------------------------------------
    # Global Intents & FAQ Handler
    # -------------------------------------------------------------
    def _handle_global_intents(self, lead: LeadProfile, text: str, lower: str) -> Optional[BotResponse]:
        """Handles interrupts like 'Reset', 'Pricing', 'Office Location', 'Human Agent'."""
        
        # Reset / Restart conversation
        if any(w in lower for w in ["restart", "reset", "menu", "start over", "shuru", "main menu"]):
            lead.conversation_state = {"current_step": "GREETING", "step_history": []}
            lead.stage = LeadStage.NEW
            self.storage.save_lead(lead)
            return self._build_greeting_response(lead)

        # Human Agent Request
        if any(w in lower for w in ["human", "agent", "call me", "representative", "manager", "support", "bhaiya call", "executive"]):
            lead.tags = list(set(lead.tags + ["🔥 Human Handover Requested"]))
            lead.stage = LeadStage.FOLLOW_UP
            lead.lead_score = max(lead.lead_score, 75)
            self.storage.save_lead(lead)
            return BotResponse(
                recipient_id=lead.phone,
                text=(
                    f"🤝 *Understood! Our Senior Advisor is on it.*\n\n"
                    f"I have flagged your profile for an immediate priority callback from {BUSINESS_NAME}.\n"
                    f"📞 An executive will reach out to *{lead.phone}* within 15–30 minutes.\n\n"
                    f"Meanwhile, feel free to explore options or schedule a direct calendar slot below 👇"
                ),
                quick_replies=[
                    QuickReplyButton(id="book_slot", title="📅 Schedule Exact Slot"),
                    QuickReplyButton(id="view_packages", title="💰 View Packages"),
                    QuickReplyButton(id="main_menu", title="🏠 Main Menu"),
                ],
                action_taken="HUMAN_HANDOVER_REQUESTED",
                lead_stage=lead.stage,
                lead_score=lead.lead_score,
            )

        # Pricing Inquiries
        if any(w in lower for w in ["price", "pricing", "cost", "charge", "package", "fees", "kitna lagega", "kya rate", "rate"]):
            lead.tags = list(set(lead.tags + ["💰 Pricing Inquirer"]))
            lead.lead_score = max(lead.lead_score, 60)
            self.storage.save_lead(lead)
            
            pricing_text = (
                f"💎 *{BUSINESS_NAME} — Standard Pricing & Packages*\n\n"
                f"We offer tailored packages designed for maximum ROI:\n\n"
                f"1️⃣ *Starter Automation Package* — *₹14,999 / $199*\n"
                f"   • 24/7 WhatsApp Lead Capture & Auto-Qualify Bot\n"
                f"   • Meta Cloud API & Twilio Setup\n"
                f"   • Google Sheets / Excel 1-Click Sync\n\n"
                f"2️⃣ *Growth & Conversion Engine* — *₹24,999 / $349* *(Most Popular 🔥)*\n"
                f"   • Everything in Starter +\n"
                f"   • Automated Calendar & Discovery Call Booking\n"
                f"   • Rich Media Catalogs, PDF Brochures & Multi-Industry Flows\n"
                f"   • Real-Time Lead Scoring & SMS/Email Alerts\n\n"
                f"3️⃣ *Enterprise CRM Automation* — *₹34,999 / $499*\n"
                f"   • Custom CRM Integration (Zoho, HubSpot, Salesforce)\n"
                f"   • Multi-Agent Live Chat Handover & Analytics Dashboard\n"
                f"   • Dedicated Account Manager & SLAs\n\n"
                f"💡 *Would you like to book a quick 15-min live demo to see it in action?*"
            )
            return BotResponse(
                recipient_id=lead.phone,
                text=pricing_text,
                quick_replies=[
                    QuickReplyButton(id="book_slot", title="📅 Book 15-Min Demo"),
                    QuickReplyButton(id="ask_questions", title="💬 Ask a Question"),
                    QuickReplyButton(id="main_menu", title="🏠 Back to Services"),
                ],
                action_taken="PRICING_INFO_DELIVERED",
                lead_stage=lead.stage,
                lead_score=lead.lead_score,
            )

        # Office / Address Inquiries
        if any(w in lower for w in ["address", "office", "location", "kahan hai", "where are you", "branch", "visit office"]):
            return BotResponse(
                recipient_id=lead.phone,
                text=(
                    f"📍 *Our Office & Consultation Hub:*\n\n"
                    f"🏢 *{BUSINESS_NAME}*\n"
                    f"📌 4th Floor, Tech Hub Tower, Outer Ring Road, {BUSINESS_CITY}\n"
                    f"📞 Phone: {BUSINESS_PHONE}\n"
                    f"✉️ Email: {BUSINESS_EMAIL}\n"
                    f"⏰ Visiting Hours: Monday to Saturday (10:00 AM – 7:00 PM IST)\n\n"
                    f"Would you like us to send you location directions or book an in-person meeting?"
                ),
                quick_replies=[
                    QuickReplyButton(id="book_slot", title="📅 Book In-Person Visit"),
                    QuickReplyButton(id="main_menu", title="🏠 Main Menu"),
                ],
                action_taken="LOCATION_INFO_DELIVERED",
                lead_stage=lead.stage,
                lead_score=lead.lead_score,
            )

        # Portfolio & Case Studies
        if any(w in lower for w in ["portfolio", "case study", "past work", "results", "clients", "proof", "example", "reviews"]):
            return BotResponse(
                recipient_id=lead.phone,
                text=(
                    f"🌟 *Client Success Highlights & Results*\n\n"
                    f"🚀 *Real Estate Builder (Bangalore):* 4.2x increase in site-visit bookings within 14 days.\n"
                    f"🦷 *Multi-Specialty Dental Clinic (Delhi):* 180+ automated patient appointments/month.\n"
                    f"📚 *UPSC & EdTech Institute (Hyderabad):* 92% instant inquiry response rate & 35% higher counseling conversion.\n"
                    f"👗 *D2C Fashion Boutique (Jaipur):* Automated WhatsApp catalog orders with ₹4.8 Lakhs GMV in 30 days.\n\n"
                    f"👉 Let's set up a custom automated engine for your business!"
                ),
                quick_replies=[
                    QuickReplyButton(id="book_slot", title="📅 Get Free Strategy Session"),
                    QuickReplyButton(id="view_packages", title="💰 View Packages"),
                ],
                action_taken="PORTFOLIO_INFO_DELIVERED",
                lead_stage=lead.stage,
                lead_score=lead.lead_score,
            )

        return None

    # -------------------------------------------------------------
    # State Machine Flow Engine
    # -------------------------------------------------------------
    def _run_state_step(self, lead: LeadProfile, step: str, text: str, lower: str) -> BotResponse:
        """Executes the qualification step machine."""

        # ---------------- STEP 1: GREETING ----------------
        if step == "GREETING":
            return self._step_greeting(lead, text, lower)

        # ---------------- STEP 2: SELECT INDUSTRY & SERVICE ----------------
        elif step == "SELECT_SERVICE":
            return self._step_select_service(lead, text, lower)

        # ---------------- STEP 3: CAPTURE NAME (If missing) ----------------
        elif step == "CAPTURE_NAME":
            return self._step_capture_name(lead, text, lower)

        # ---------------- STEP 4: REQUIREMENT SPECIFICS ----------------
        elif step == "ASK_REQUIREMENT":
            return self._step_ask_requirement(lead, text, lower)

        # ---------------- STEP 5: TIMELINE QUALIFICATION ----------------
        elif step == "ASK_TIMELINE":
            return self._step_ask_timeline(lead, text, lower)

        # ---------------- STEP 6: BUDGET BRACKET ----------------
        elif step == "ASK_BUDGET":
            return self._step_ask_budget(lead, text, lower)

        # ---------------- STEP 7: CITY & CONTACT ----------------
        elif step == "ASK_CITY_EMAIL":
            return self._step_ask_city_email(lead, text, lower)

        # ---------------- STEP 8: SLOT BOOKING / APPOINTMENT ----------------
        elif step == "OFFER_BOOKING":
            return self._step_offer_booking(lead, text, lower)

        # ---------------- STEP 9: COMPLETED / POST-QUALIFICATION ----------------
        elif step == "COMPLETED":
            return self._step_completed(lead, text, lower)

        # Default fallback: re-orient user
        return self._build_greeting_response(lead)

    # -------------------------------------------------------------
    # Individual Step Handlers
    # -------------------------------------------------------------
    def _step_greeting(self, lead: LeadProfile, text: str, lower: str) -> BotResponse:
        """Handles initial greeting and presents industry/service options."""
        # If user directly specified an industry/service in the first greeting message
        if self._matches_industry_or_service(lead, text, lower):
            lead.conversation_state["current_step"] = "ASK_REQUIREMENT"
            lead.stage = LeadStage.ENGAGED
            return self._build_requirement_question(lead)

        return self._build_greeting_response(lead)

    def _step_select_service(self, lead: LeadProfile, text: str, lower: str) -> BotResponse:
        """Processes industry selection and advances to requirement or name."""
        self._matches_industry_or_service(lead, text, lower)
        
        if not lead.name or lead.name == "Valued Client":
            lead.conversation_state["current_step"] = "CAPTURE_NAME"
            return BotResponse(
                recipient_id=lead.phone,
                text=(
                    f"👍 Great choice! We specialize in *{lead.service_needed or 'this domain'}*.\n\n"
                    f"May I know your *Full Name* so our team can address you properly?"
                ),
                quick_replies=[],
                action_taken="ASKED_NAME",
                lead_stage=LeadStage.ENGAGED,
            )
        
        lead.conversation_state["current_step"] = "ASK_REQUIREMENT"
        return self._build_requirement_question(lead)

    def _step_capture_name(self, lead: LeadProfile, text: str, lower: str) -> BotResponse:
        """Captures client name and moves to specific requirement question."""
        extracted_name = self._clean_name(text)
        lead.name = extracted_name
        lead.stage = LeadStage.ENGAGED
        lead.conversation_state["current_step"] = "ASK_REQUIREMENT"

        return self._build_requirement_question(lead)

    def _step_ask_requirement(self, lead: LeadProfile, text: str, lower: str) -> BotResponse:
        """Captures specific requirement details and asks for timeline."""
        lead.notes = f"Requirement Details: {text}"
        lead.stage = LeadStage.QUALIFYING
        lead.conversation_state["current_step"] = "ASK_TIMELINE"

        return BotResponse(
            recipient_id=lead.phone,
            text=(
                f"Got it, {lead.name or 'there'}! 📝 I've noted your requirement:\n"
                f"*\"{text}\"*\n\n"
                f"⏰ *When are you planning to get started or make a decision?*"
            ),
            quick_replies=[
                QuickReplyButton(id="time_immediate", title="⚡ Immediately (1-7 Days)"),
                QuickReplyButton(id="time_month", title="🗓️ Within 1 Month"),
                QuickReplyButton(id="time_quarter", title="⏳ 1 to 3 Months"),
                QuickReplyButton(id="time_exploring", title="🔍 Just Exploring"),
            ],
            action_taken="ASKED_TIMELINE",
            lead_stage=LeadStage.QUALIFYING,
        )

    def _step_ask_timeline(self, lead: LeadProfile, text: str, lower: str) -> BotResponse:
        """Captures timeline and moves to budget bracket."""
        if "immediate" in lower or "1-7" in lower or "jaldi" in lower or "asap" in lower:
            lead.timeline = "Immediate (1-7 Days)"
            lead.lead_score += 25
            lead.tags = list(set(lead.tags + ["⚡ Urgent Timeline"]))
        elif "1 month" in lower or "month" in lower:
            lead.timeline = "Within 1 Month"
            lead.lead_score += 15
        elif "3 month" in lower or "quarter" in lower:
            lead.timeline = "1 to 3 Months"
            lead.lead_score += 10
        else:
            lead.timeline = text[:50]
            lead.lead_score += 5

        lead.conversation_state["current_step"] = "ASK_BUDGET"

        # Industry-specific budget options
        budget_options = self._get_budget_options_for_industry(lead.industry)

        return BotResponse(
            recipient_id=lead.phone,
            text=(
                f"Understood! 🎯 Timeline: *{lead.timeline}*.\n\n"
                f"💵 *What estimated budget bracket have you allocated for this?*\n"
                f"_(This helps us suggest the best matching package or option)_"
            ),
            quick_replies=budget_options,
            action_taken="ASKED_BUDGET",
            lead_stage=LeadStage.QUALIFYING,
        )

    def _step_ask_budget(self, lead: LeadProfile, text: str, lower: str) -> BotResponse:
        """Captures budget and moves to City/Email qualification."""
        lead.budget_bracket = text
        
        # Budget scoring
        if any(h in lower for h in ["1 cr", "50k", "1l", "1.5 cr", "2.5 cr", "35k", "high", "tier 1"]):
            lead.lead_score += 25
            lead.tags = list(set(lead.tags + ["💰 High Budget"]))
        else:
            lead.lead_score += 15

        lead.conversation_state["current_step"] = "ASK_CITY_EMAIL"

        return BotResponse(
            recipient_id=lead.phone,
            text=(
                f"Perfect. Budget noted: *{lead.budget_bracket}* 💼\n\n"
                f"📍 Could you share your *City / Preferred Location* and your *Email ID*?\n"
                f"_(We'll send the detailed proposal and brochure immediately)_"
            ),
            quick_replies=[
                QuickReplyButton(id="city_blr", title="🏙️ Bangalore"),
                QuickReplyButton(id="city_delhi", title="🏛️ Delhi NCR"),
                QuickReplyButton(id="city_mumbai", title="🌊 Mumbai"),
                QuickReplyButton(id="city_hyd", title="💎 Hyderabad"),
            ],
            action_taken="ASKED_CITY_EMAIL",
            lead_stage=LeadStage.QUALIFIED,
        )

    def _step_ask_city_email(self, lead: LeadProfile, text: str, lower: str) -> BotResponse:
        """Captures city/email and offers immediate slot booking."""
        self._extract_entities(lead, text, lower)
        if not lead.city:
            lead.city = text[:40]

        lead.stage = LeadStage.QUALIFIED
        lead.conversation_state["current_step"] = "OFFER_BOOKING"

        return BotResponse(
            recipient_id=lead.phone,
            text=(
                f"🎉 *Thank you, {lead.name or 'Partner'}! You're all set.*\n\n"
                f"📊 *Your Lead Summary:*\n"
                f"• 👤 Name: *{lead.name or 'Valued Client'}*\n"
                f"• 🎯 Requirement: *{lead.service_needed or 'Service Inquiry'}*\n"
                f"• 💵 Budget: *{lead.budget_bracket or 'Standard'}*\n"
                f"• ⏰ Timeline: *{lead.timeline or 'Immediate'}*\n"
                f"• 📍 City: *{lead.city or 'India'}*\n\n"
                f"📅 *Would you like to schedule a 15-Minute Free Discovery Call / Site Visit?*"
            ),
            quick_replies=[
                QuickReplyButton(id="slot_today_4pm", title="🕒 Today at 4:00 PM"),
                QuickReplyButton(id="slot_tmrw_11am", title="☀️ Tomorrow at 11:00 AM"),
                QuickReplyButton(id="slot_tmrw_3pm", title="☕ Tomorrow at 3:30 PM"),
                QuickReplyButton(id="callback_only", title="📞 Request Call Back"),
            ],
            action_taken="OFFERED_BOOKING_SLOTS",
            lead_stage=LeadStage.QUALIFIED,
        )

    def _step_offer_booking(self, lead: LeadProfile, text: str, lower: str) -> BotResponse:
        """Confirms appointment booking or sets up callback."""
        slot_selected = "Tomorrow at 11:00 AM"
        if "today" in lower or "4:00" in lower or "4pm" in lower:
            slot_selected = "Today at 4:00 PM IST"
        elif "11:00" in lower or "11am" in lower or "morning" in lower:
            slot_selected = "Tomorrow at 11:00 AM IST"
        elif "3:30" in lower or "3pm" in lower or "afternoon" in lower:
            slot_selected = "Tomorrow at 3:30 PM IST"
        elif "call back" in lower or "callback" in lower:
            slot_selected = "Priority Callback within 1 Hour"

        booking_id = f"BK-{uuid.uuid4().hex[:6].upper()}"
        booking = BookingRequest(
            booking_id=booking_id,
            lead_id=lead.lead_id,
            phone=lead.phone,
            lead_name=lead.name or "Valued Client",
            preferred_date="Scheduled",
            slot_time=slot_selected,
            topic=lead.service_needed or "Business Automation & Growth Consultation",
            confirmed=True,
            created_at=datetime.now(),
        )
        self.storage.create_booking(booking)

        lead.stage = LeadStage.SLOT_BOOKED
        lead.lead_score = min(lead.lead_score + 25, 100)
        lead.tags = list(set(lead.tags + ["📅 Slot Confirmed", "🔥 High-Intent Lead"]))
        lead.conversation_state["current_step"] = "COMPLETED"
        lead.conversation_state["confirmed_booking_id"] = booking_id
        lead.conversation_state["confirmed_slot"] = slot_selected

        return BotResponse(
            recipient_id=lead.phone,
            text=(
                f"✅ *CONFIRMED! Booking Reference: #{booking_id}*\n\n"
                f"👤 Name: *{lead.name or 'Valued Client'}*\n"
                f"📅 Slot: *{slot_selected}*\n"
                f"💼 Topic: *{lead.service_needed or 'Discovery Session'}*\n"
                f"📱 Confirmed on: *{lead.phone}*\n\n"
                f"Our Lead Specialist will connect with you at the scheduled time with the tailored blueprint.\n\n"
                f"Need anything else right now?"
            ),
            quick_replies=[
                QuickReplyButton(id="view_packages", title="💰 View Pricing"),
                QuickReplyButton(id="talk_human", title="👨‍💼 Talk to Agent Now"),
                QuickReplyButton(id="restart_bot", title="🔄 Main Menu"),
            ],
            action_taken="BOOKING_CONFIRMED",
            lead_stage=LeadStage.SLOT_BOOKED,
            lead_score=lead.lead_score,
            metadata={"booking_id": booking_id, "slot": slot_selected},
        )

    def _step_completed(self, lead: LeadProfile, text: str, lower: str) -> BotResponse:
        """Handles any message from already-qualified lead."""
        return BotResponse(
            recipient_id=lead.phone,
            text=(
                f"Hello {lead.name or 'again'}! 👋 Your consultation is confirmed.\n\n"
                f"If you have additional documents or requirements to add to your file, feel free to text them here.\n"
                f"To restart the assistant or change options, click below 👇"
            ),
            quick_replies=[
                QuickReplyButton(id="view_packages", title="💰 View Packages"),
                QuickReplyButton(id="talk_human", title="📞 Call Executive"),
                QuickReplyButton(id="restart_bot", title="🔄 Main Menu"),
            ],
            action_taken="POST_QUALIFICATION_SUPPORT",
            lead_stage=lead.stage,
            lead_score=lead.lead_score,
        )

    # -------------------------------------------------------------
    # Helper & Builder Methods
    # -------------------------------------------------------------
    def _build_greeting_response(self, lead: LeadProfile) -> BotResponse:
        """Constructs the standard warm welcoming message."""
        lead.conversation_state["current_step"] = "SELECT_SERVICE"
        self.storage.save_lead(lead)

        greeting_name = f", {lead.name}" if (lead.name and lead.name != "Valued Client") else ""
        return BotResponse(
            recipient_id=lead.phone,
            text=(
                f"🙏 *Namaste & Welcome{greeting_name}!* \n"
                f"Welcome to *{BUSINESS_NAME}* 🚀\n\n"
                f"I am your 24/7 AI Lead & Growth Assistant. How can we help scale your business today?\n\n"
                f"Please choose an option below or type your requirement:"
            ),
            quick_replies=[
                QuickReplyButton(id="serv_realestate", title="🏠 Real Estate & Properties"),
                QuickReplyButton(id="serv_health", title="🩺 Clinic / Doctor Booking"),
                QuickReplyButton(id="serv_edtech", title="📚 Coaching & Admissions"),
                QuickReplyButton(id="serv_d2c", title="👗 D2C & Retail Catalog"),
                QuickReplyButton(id="serv_b2b", title="🤖 WhatsApp Automation Engine"),
            ],
            action_taken="SENT_GREETING",
            lead_stage=LeadStage.NEW,
            lead_score=lead.lead_score,
        )

    def _build_requirement_question(self, lead: LeadProfile) -> BotResponse:
        """Builds tailored requirement question based on industry."""
        ind = lead.industry
        if ind == IndustryType.REAL_ESTATE:
            q_text = "🏡 *What type of property are you looking for?* (e.g. 2BHK/3BHK Villa, Gated Community Plot, Commercial Office)"
            quick = [
                QuickReplyButton(id="re_villa", title="🏡 3BHK Luxury Villa"),
                QuickReplyButton(id="re_apt", title="🏢 Premium 2/3BHK Flat"),
                QuickReplyButton(id="re_plot", title="📐 Gated Layout Plot"),
                QuickReplyButton(id="re_comm", title="🏬 Commercial Space"),
            ]
        elif ind == IndustryType.HEALTHCARE_CLINIC:
            q_text = "🩺 *What treatment or consultation do you need?* (e.g. Dental Braces, Hair/Skin Consultation, General OPD)"
            quick = [
                QuickReplyButton(id="hc_dental", title="🦷 Dental Aligners / Braces"),
                QuickReplyButton(id="hc_derma", title="✨ Skin & Hair Aesthetics"),
                QuickReplyButton(id="hc_opd", title="👨‍⚕️ Senior Doctor Consultation"),
            ]
        elif ind == IndustryType.COACHING_EDTECH:
            q_text = "📚 *Which course or exam program are you preparing for?* (e.g. UPSC, JEE/NEET, Full Stack AI, Digital Marketing)"
            quick = [
                QuickReplyButton(id="ed_upsc", title="🏛️ UPSC GS Foundation"),
                QuickReplyButton(id="ed_neet", title="🔬 JEE / NEET Mentorship"),
                QuickReplyButton(id="ed_coding", title="💻 Full Stack AI & Web"),
            ]
        elif ind == IndustryType.D2C_ECOMMERCE:
            q_text = "🛍️ *Which collection would you like to view?*"
            quick = [
                QuickReplyButton(id="d2c_bridal", title="👗 Bridal & Festive Wear"),
                QuickReplyButton(id="d2c_catalog", title="📦 New Season Catalog"),
                QuickReplyButton(id="d2c_bulk", title="💼 Bulk Wholesale Orders"),
            ]
        else: # B2B / General
            q_text = "🤖 *Which automation solution do you want for your business?*"
            quick = [
                QuickReplyButton(id="b2b_leads", title="🎯 WhatsApp Lead Capture Bot"),
                QuickReplyButton(id="b2b_crm", title="📊 CRM & Sheets Auto-Sync"),
                QuickReplyButton(id="b2b_full", title="🚀 Full Automation (₹24,999)"),
            ]

        return BotResponse(
            recipient_id=lead.phone,
            text=q_text,
            quick_replies=quick,
            action_taken="ASKED_REQUIREMENT",
            lead_stage=LeadStage.ENGAGED,
        )

    def _matches_industry_or_service(self, lead: LeadProfile, text: str, lower: str) -> bool:
        """Determines if text matches one of the industry categories."""
        # Common greeting words should not match as a service
        if lower.strip("!., ") in ["hi", "hello", "hey", "namaste", "start", "good morning", "good evening", "hola", "sup"]:
            return False

        if any(w in lower for w in ["real estate", "property", "villa", "flat", "plot", "apartment", "gated"]):
            lead.industry = IndustryType.REAL_ESTATE
            lead.service_needed = "Real Estate & Property Investment"
            lead.lead_score += 15
            lead.tags = list(set(lead.tags + ["🏠 Real Estate Lead"]))
            return True
        elif any(w in lower for w in ["clinic", "doctor", "health", "dental", "skin", "opd", "teeth", "appointment"]):
            lead.industry = IndustryType.HEALTHCARE_CLINIC
            lead.service_needed = "Healthcare & Clinic Appointment"
            lead.lead_score += 15
            lead.tags = list(set(lead.tags + ["🩺 Healthcare Lead"]))
            return True
        elif any(w in lower for w in ["coaching", "edtech", "course", "upsc", "jee", "neet", "tuition", "admission", "study"]):
            lead.industry = IndustryType.COACHING_EDTECH
            lead.service_needed = "Coaching & Course Admission"
            lead.lead_score += 15
            lead.tags = list(set(lead.tags + ["📚 EdTech Lead"]))
            return True
        elif any(w in lower for w in ["d2c", "retail", "clothing", "dress", "fashion", "order", "catalog", "jewelry", "shop"]):
            lead.industry = IndustryType.D2C_ECOMMERCE
            lead.service_needed = "D2C Retail & Catalog Order"
            lead.lead_score += 15
            lead.tags = list(set(lead.tags + ["👗 D2C Retail Lead"]))
            return True
        elif any(w in lower for w in ["automation", "b2b", "crm", "software", "marketing", "bot", "lead capture", "package"]):
            lead.industry = IndustryType.B2B_SERVICES
            lead.service_needed = "WhatsApp Business Automation Engine"
            lead.lead_score += 20
            lead.tags = list(set(lead.tags + ["🤖 Automation Lead"]))
            return True
        
        # If user is in SELECT_SERVICE step, accept whatever custom text they typed
        if lead.conversation_state.get("current_step") == "SELECT_SERVICE":
            lead.industry = IndustryType.GENERAL_SMB
            lead.service_needed = text[:50]
            return True

        return False

    def _get_budget_options_for_industry(self, industry: IndustryType) -> List[QuickReplyButton]:
        """Provides realistic budget tiers per industry."""
        if industry == IndustryType.REAL_ESTATE:
            return [
                QuickReplyButton(id="b_re_1", title="💰 ₹60 Lakhs – ₹1 Crore"),
                QuickReplyButton(id="b_re_2", title="💰 ₹1 Crore – ₹2.5 Crores"),
                QuickReplyButton(id="b_re_3", title="💰 ₹2.5 Crores+"),
            ]
        elif industry == IndustryType.HEALTHCARE_CLINIC:
            return [
                QuickReplyButton(id="b_hc_1", title="💊 Standard Consultation (₹1k-₹5k)"),
                QuickReplyButton(id="b_hc_2", title="✨ Treatment Package (₹25k-₹60k)"),
                QuickReplyButton(id="b_hc_3", title="💎 Premium Care (₹60k+)"),
            ]
        elif industry == IndustryType.COACHING_EDTECH:
            return [
                QuickReplyButton(id="b_ed_1", title="🎓 ₹15,000 – ₹35,000"),
                QuickReplyButton(id="b_ed_2", title="🎓 ₹35,000 – ₹75,000"),
                QuickReplyButton(id="b_ed_3", title="🎓 ₹75,000 – ₹1.5 Lakhs"),
            ]
        elif industry == IndustryType.D2C_ECOMMERCE:
            return [
                QuickReplyButton(id="b_d2c_1", title="🛍️ Under ₹5,000"),
                QuickReplyButton(id="b_d2c_2", title="👗 ₹5,000 – ₹25,000"),
                QuickReplyButton(id="b_d2c_3", title="👑 ₹25,000+ (Bridal / Bulk)"),
            ]
        else: # B2B & Automation
            return [
                QuickReplyButton(id="b_b2b_1", title="🚀 Starter Bot (₹14,999)"),
                QuickReplyButton(id="b_b2b_2", title="🔥 Growth Suite (₹24,999)"),
                QuickReplyButton(id="b_b2b_3", title="💎 Enterprise CRM (₹34,999)"),
            ]

    def _clean_name(self, text: str) -> str:
        """Extracts and cleans user's name from sentences."""
        cleaned = text.strip()
        # Remove common intro phrases
        for prefix in [
            "my name is", "mera naam", "i am", "this is", "iam", "myself", "naam hai", "here is"
        ]:
            if cleaned.lower().startswith(prefix):
                cleaned = cleaned[len(prefix):].strip(" :,-")
        
        # Take first 3 words max
        words = [w.capitalize() for w in cleaned.split() if len(w) > 1][:3]
        return " ".join(words) if words else "Valued Client"

    def _extract_entities(self, lead: LeadProfile, text: str, lower: str):
        """Extracts email, phone, city patterns from incoming text."""
        # Email Extraction
        email_match = re.search(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', text)
        if email_match and not lead.email:
            lead.email = email_match.group(0)
            lead.lead_score += 15

        # City Extraction
        known_cities = [
            "bangalore", "bengaluru", "mumbai", "delhi", "noida", "gurgaon", "hyderabad",
            "pune", "chennai", "kolkata", "ahmedabad", "jaipur", "surat", "chandigarh", "lucknow", "dubai", "london", "singapore"
        ]
        for c in known_cities:
            if c in lower and not lead.city:
                lead.city = c.capitalize()
                lead.lead_score += 10
                break

    def _update_lead_scoring(self, lead: LeadProfile):
        """Computes comprehensive lead score (0-100) and badges."""
        score = 10
        if lead.name and lead.name != "Valued Client":
            score += 15
        if lead.service_needed:
            score += 15
        if lead.timeline:
            score += 15
        if lead.budget_bracket:
            score += 15
        if lead.city:
            score += 10
        if lead.email:
            score += 10
        if lead.stage == LeadStage.SLOT_BOOKED:
            score += 20
        elif lead.stage == LeadStage.QUALIFIED:
            score += 10

        lead.lead_score = min(max(score, 10), 100)

        # Add tag badges
        if lead.lead_score >= 80 and "🔥 Hot Lead" not in lead.tags:
            lead.tags.append("🔥 Hot Lead")

    def _finalize_and_log_response(self, lead: LeadProfile, response: BotResponse):
        """Stores the outgoing message in storage message history."""
        self.storage.record_message(
            phone=lead.phone,
            sender="bot",
            text=response.text,
            metadata={
                "action": response.action_taken,
                "stage": response.lead_stage.value if response.lead_stage else str(lead.stage),
                "score": response.lead_score or lead.lead_score,
                "quick_replies": [qr.title for qr in response.quick_replies],
            }
        )
