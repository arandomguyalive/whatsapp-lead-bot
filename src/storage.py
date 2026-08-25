"""
Storage engine for WhatsApp Lead Bot.
Handles SQLite database persistence, CRM operations, chat logs, booking management,
and 1-click styled Excel/CSV exports for Indian and Global SMBs.
"""

import json
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from src.config import DATABASE_PATH, EXPORTS_DIR
from src.models import (
    LeadProfile,
    LeadStage,
    IndustryType,
    BookingRequest,
    ChatMessageRecord,
    CRMRecord,
)


class CRMStorage:
    def __init__(self, db_path: Path = DATABASE_PATH):
        self.db_path = db_path
        self.init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        """Initialize database schema with tables and indexes."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Leads Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                lead_id TEXT PRIMARY KEY,
                phone TEXT UNIQUE NOT NULL,
                name TEXT,
                business_name TEXT,
                industry TEXT DEFAULT 'GENERAL_SMB',
                service_needed TEXT,
                budget_bracket TEXT,
                timeline TEXT,
                city TEXT,
                email TEXT,
                stage TEXT DEFAULT 'NEW',
                lead_score INTEGER DEFAULT 10,
                notes TEXT DEFAULT '',
                tags TEXT DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_message_at TEXT NOT NULL,
                conversation_state TEXT DEFAULT '{}'
            )
            """)

            # Messages Table (Full Audit Trail)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone TEXT NOT NULL,
                sender TEXT NOT NULL,
                text TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                metadata TEXT DEFAULT '{}'
            )
            """)

            # Bookings Table (Discovery Calls & Appointments)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                booking_id TEXT PRIMARY KEY,
                lead_id TEXT NOT NULL,
                phone TEXT NOT NULL,
                lead_name TEXT,
                preferred_date TEXT NOT NULL,
                slot_time TEXT NOT NULL,
                topic TEXT NOT NULL,
                confirmed INTEGER DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """)

            # Create Indexes for fast lookup
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_phone ON leads(phone);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_stage ON leads(stage);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_score ON leads(lead_score);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_phone ON messages(phone);")
            conn.commit()

    def get_lead(self, phone: str) -> Optional[LeadProfile]:
        """Fetch lead by phone number."""
        clean_phone = phone.strip().replace(" ", "").replace("-", "")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM leads WHERE phone = ?", (clean_phone,))
            row = cursor.fetchone()
            if not row:
                return None
            return self._row_to_lead(row)

    def get_or_create_lead(self, phone: str, name: Optional[str] = None) -> LeadProfile:
        """Fetch existing lead or create a new lead record."""
        clean_phone = phone.strip().replace(" ", "").replace("-", "")
        lead = self.get_lead(clean_phone)
        if lead:
            if name and not lead.name:
                lead.name = name
                self.save_lead(lead)
            return lead

        now = datetime.now()
        new_lead = LeadProfile(
            lead_id=f"lead_{uuid.uuid4().hex[:8]}",
            phone=clean_phone,
            name=name,
            stage=LeadStage.NEW,
            lead_score=15 if name else 10,
            tags=["New Inbound"],
            created_at=now,
            updated_at=now,
            last_message_at=now,
            conversation_state={"current_step": "GREETING", "step_history": []},
        )
        self.save_lead(new_lead)
        return new_lead

    def save_lead(self, lead: LeadProfile):
        """Save or update a lead profile."""
        lead.updated_at = datetime.now()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO leads (
                lead_id, phone, name, business_name, industry, service_needed,
                budget_bracket, timeline, city, email, stage, lead_score,
                notes, tags, created_at, updated_at, last_message_at, conversation_state
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(phone) DO UPDATE SET
                name = excluded.name,
                business_name = excluded.business_name,
                industry = excluded.industry,
                service_needed = excluded.service_needed,
                budget_bracket = excluded.budget_bracket,
                timeline = excluded.timeline,
                city = excluded.city,
                email = excluded.email,
                stage = excluded.stage,
                lead_score = excluded.lead_score,
                notes = excluded.notes,
                tags = excluded.tags,
                updated_at = excluded.updated_at,
                last_message_at = excluded.last_message_at,
                conversation_state = excluded.conversation_state
            """, (
                lead.lead_id,
                lead.phone,
                lead.name,
                lead.business_name,
                lead.industry.value if isinstance(lead.industry, IndustryType) else str(lead.industry),
                lead.service_needed,
                lead.budget_bracket,
                lead.timeline,
                lead.city,
                lead.email,
                lead.stage.value if isinstance(lead.stage, LeadStage) else str(lead.stage),
                lead.lead_score,
                lead.notes or "",
                json.dumps(lead.tags or []),
                lead.created_at.isoformat(),
                lead.updated_at.isoformat(),
                lead.last_message_at.isoformat(),
                json.dumps(lead.conversation_state or {}),
            ))
            conn.commit()

    def record_message(self, phone: str, sender: str, text: str, metadata: Optional[Dict[str, Any]] = None):
        """Log incoming or outgoing message."""
        clean_phone = phone.strip().replace(" ", "").replace("-", "")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO messages (phone, sender, text, timestamp, metadata)
            VALUES (?, ?, ?, ?, ?)
            """, (
                clean_phone,
                sender,
                text,
                datetime.now().isoformat(),
                json.dumps(metadata or {})
            ))
            cursor.execute("UPDATE leads SET last_message_at = ? WHERE phone = ?", (
                datetime.now().isoformat(),
                clean_phone
            ))
            conn.commit()

    def get_chat_history(self, phone: str, limit: int = 50) -> List[ChatMessageRecord]:
        """Fetch chat message history for a phone number."""
        clean_phone = phone.strip().replace(" ", "").replace("-", "")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT id, phone, sender, text, timestamp, metadata
            FROM messages
            WHERE phone = ?
            ORDER BY id ASC
            LIMIT ?
            """, (clean_phone, limit))
            rows = cursor.fetchall()
            
            history = []
            for r in rows:
                meta = {}
                try:
                    meta = json.loads(r["metadata"]) if r["metadata"] else {}
                except Exception:
                    pass
                history.append(ChatMessageRecord(
                    id=r["id"],
                    phone=r["phone"],
                    sender=r["sender"],
                    text=r["text"],
                    timestamp=datetime.fromisoformat(r["timestamp"]),
                    metadata=meta
                ))
            return history

    def create_booking(self, booking: BookingRequest):
        """Save slot booking in database."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO bookings (
                booking_id, lead_id, phone, lead_name, preferred_date,
                slot_time, topic, confirmed, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(booking_id) DO UPDATE SET
                preferred_date = excluded.preferred_date,
                slot_time = excluded.slot_time,
                topic = excluded.topic,
                confirmed = excluded.confirmed
            """, (
                booking.booking_id,
                booking.lead_id,
                booking.phone,
                booking.lead_name,
                booking.preferred_date,
                booking.slot_time,
                booking.topic,
                1 if booking.confirmed else 0,
                booking.created_at.isoformat()
            ))
            conn.commit()

    def get_all_leads(
        self,
        stage: Optional[str] = None,
        min_score: Optional[int] = None,
        search: Optional[str] = None
    ) -> List[LeadProfile]:
        """Query leads with optional filtering."""
        query = "SELECT * FROM leads WHERE 1=1"
        params: List[Any] = []

        if stage:
            query += " AND stage = ?"
            params.append(stage)
        if min_score is not None:
            query += " AND lead_score >= ?"
            params.append(min_score)
        if search:
            query += " AND (name LIKE ? OR phone LIKE ? OR city LIKE ? OR service_needed LIKE ?)"
            s_param = f"%{search}%"
            params.extend([s_param, s_param, s_param, s_param])

        query += " ORDER BY last_message_at DESC"

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()
            return [self._row_to_lead(r) for r in rows]

    def get_dashboard_metrics(self) -> Dict[str, Any]:
        """Aggregate high-level CRM metrics for dashboard/simulator."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Total leads count
            cursor.execute("SELECT COUNT(*) FROM leads")
            total_leads = cursor.fetchone()[0]

            # Hot / Qualified leads (score >= 70 or stage in QUALIFIED/SLOT_BOOKED)
            cursor.execute("SELECT COUNT(*) FROM leads WHERE lead_score >= 70 OR stage IN ('QUALIFIED', 'SLOT_BOOKED')")
            qualified_leads = cursor.fetchone()[0]

            # Slot Bookings
            cursor.execute("SELECT COUNT(*) FROM bookings")
            total_bookings = cursor.fetchone()[0]

            # Stage Breakdown
            cursor.execute("SELECT stage, COUNT(*) as count FROM leads GROUP BY stage")
            stage_counts = {r["stage"]: r["count"] for r in cursor.fetchall()}

            # Industry Breakdown
            cursor.execute("SELECT industry, COUNT(*) as count FROM leads GROUP BY industry")
            industry_counts = {r["industry"]: r["count"] for r in cursor.fetchall()}

            # Total Messages
            cursor.execute("SELECT COUNT(*) FROM messages")
            total_messages = cursor.fetchone()[0]

            conversion_rate = round((qualified_leads / total_leads * 100), 1) if total_leads > 0 else 0.0

            return {
                "total_leads": total_leads,
                "qualified_leads": qualified_leads,
                "total_bookings": total_bookings,
                "total_messages": total_messages,
                "conversion_rate_pct": conversion_rate,
                "stage_breakdown": stage_counts,
                "industry_breakdown": industry_counts,
            }

    def reset_lead_session(self, phone: str):
        """Clears state & history for a phone number (useful for testing simulator)."""
        clean_phone = phone.strip().replace(" ", "").replace("-", "")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM messages WHERE phone = ?", (clean_phone,))
            cursor.execute("DELETE FROM bookings WHERE phone = ?", (clean_phone,))
            cursor.execute("DELETE FROM leads WHERE phone = ?", (clean_phone,))
            conn.commit()

    def export_to_excel(self, filepath: Optional[str] = None) -> str:
        """
        Exports all CRM leads into an executive, highly-styled Excel workbook (.xlsx).
        Features:
        - Multi-sheet workbook (Leads CRM + Executive Summary Dashboard)
        - Professional emerald/navy branding
        - Color-coded Lead Score & Stage badges
        - Currency & phone formatting
        - Column auto-width sizing
        """
        if not filepath:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = str(EXPORTS_DIR / f"whatsapp_leads_crm_{timestamp}.xlsx")

        leads = self.get_all_leads()
        metrics = self.get_dashboard_metrics()

        # Create Workbook
        wb = openpyxl.Workbook()
        
        # Sheet 1: Executive Dashboard
        ws_dash = wb.active
        ws_dash.title = "Executive Summary"
        ws_dash.views.sheetView[0].showGridLines = True

        # Sheet 2: Leads Database
        ws_leads = wb.create_sheet(title="All Qualified Leads")
        ws_leads.views.sheetView[0].showGridLines = True

        # Styling Palette
        brand_dark = "0F172A"       # Slate 900
        brand_primary = "047857"    # Emerald 700
        brand_accent = "10B981"     # Emerald 500
        brand_light = "ECFDF5"      # Emerald 50
        border_gray = "CBD5E1"      # Slate 300

        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color=brand_primary, end_color=brand_primary, fill_type="solid")
        title_font = Font(name="Calibri", size=16, bold=True, color=brand_dark)
        subtitle_font = Font(name="Calibri", size=10, italic=True, color="475569")
        kpi_value_font = Font(name="Calibri", size=20, bold=True, color=brand_primary)
        kpi_title_font = Font(name="Calibri", size=10, bold=True, color="64748B")
        
        thin_border = Border(
            left=Side(style='thin', color=border_gray),
            right=Side(style='thin', color=border_gray),
            top=Side(style='thin', color=border_gray),
            bottom=Side(style='thin', color=border_gray)
        )

        # ---------------- DASHBOARD SHEET ----------------
        ws_dash.merge_cells("A1:F1")
        ws_dash["A1"] = "🚀 WhatsApp Lead & Business Automation Engine — CRM Overview"
        ws_dash["A1"].font = title_font
        ws_dash["A1"].alignment = Alignment(vertical="center")
        
        ws_dash.merge_cells("A2:F2")
        ws_dash["A2"] = f"Generated on: {datetime.now().strftime('%d %B %Y, %I:%M %p')} | Client: All Active Channels"
        ws_dash["A2"].font = subtitle_font

        # KPI Cards (Row 4-5)
        kpis = [
            ("Total Inbound Leads", str(metrics["total_leads"]), "A"),
            ("High-Intent / Qualified", str(metrics["qualified_leads"]), "B"),
            ("Conversion Rate", f"{metrics['conversion_rate_pct']}%", "C"),
            ("Bookings / Visits", str(metrics["total_bookings"]), "D"),
            ("Total Interactions", str(metrics["total_messages"]), "E"),
        ]

        for title, val, col in kpis:
            col_idx = ord(col) - ord('A') + 1
            cell_title = ws_dash.cell(row=4, column=col_idx, value=title.upper())
            cell_title.font = kpi_title_font
            cell_title.alignment = Alignment(horizontal="center", vertical="center")
            cell_title.fill = PatternFill(start_color=brand_light, end_color=brand_light, fill_type="solid")
            cell_title.border = thin_border

            cell_val = ws_dash.cell(row=5, column=col_idx, value=val)
            cell_val.font = kpi_value_font
            cell_val.alignment = Alignment(horizontal="center", vertical="center")
            cell_val.fill = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
            cell_val.border = thin_border

        # Pipeline Stage Breakdown Table (Row 7)
        ws_dash.cell(row=7, column=1, value="Pipeline Stage Breakdown").font = Font(name="Calibri", size=12, bold=True, color=brand_dark)
        ws_dash.cell(row=8, column=1, value="Stage").font = header_font
        ws_dash.cell(row=8, column=1).fill = header_fill
        ws_dash.cell(row=8, column=2, value="Lead Count").font = header_font
        ws_dash.cell(row=8, column=2).fill = header_fill
        ws_dash.cell(row=8, column=3, value="Percentage").font = header_font
        ws_dash.cell(row=8, column=3).fill = header_fill

        curr_row = 9
        for stage_name, count in metrics["stage_breakdown"].items():
            pct = round(count / metrics["total_leads"] * 100, 1) if metrics["total_leads"] > 0 else 0
            ws_dash.cell(row=curr_row, column=1, value=stage_name).border = thin_border
            ws_dash.cell(row=curr_row, column=2, value=count).border = thin_border
            ws_dash.cell(row=curr_row, column=3, value=f"{pct}%").border = thin_border
            curr_row += 1

        # ---------------- LEADS DATABASE SHEET ----------------
        headers = [
            "Lead ID", "Phone Number", "Client Name", "Industry", "Service / Inquiry",
            "Budget Bracket", "Timeline", "City / Location", "Email", "Stage",
            "Lead Score", "Tags", "Notes", "Captured At", "Last Interaction"
        ]

        # Write Headers
        for col_num, header in enumerate(headers, 1):
            cell = ws_leads.cell(row=1, column=col_num, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border
        
        ws_leads.row_dimensions[1].height = 28

        # Write Lead Rows
        for row_num, lead in enumerate(leads, 2):
            score = lead.lead_score
            # Score badge color fill
            if score >= 75:
                score_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid") # Light Green
                score_color = "15803D"
            elif score >= 45:
                score_fill = PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid") # Light Yellow
                score_color = "A16207"
            else:
                score_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid") # Light Gray
                score_color = "64748B"

            row_data = [
                lead.lead_id,
                lead.phone,
                lead.name or "Unknown Client",
                lead.industry.value if isinstance(lead.industry, IndustryType) else str(lead.industry),
                lead.service_needed or "General Inquiry",
                lead.budget_bracket or "Not Disclosed",
                lead.timeline or "Flexible",
                lead.city or "Not Provided",
                lead.email or "—",
                lead.stage.value if isinstance(lead.stage, LeadStage) else str(lead.stage),
                lead.lead_score,
                ", ".join(lead.tags or []),
                lead.notes or "",
                lead.created_at.strftime("%Y-%m-%d %H:%M"),
                lead.last_message_at.strftime("%Y-%m-%d %H:%M"),
            ]

            is_even = (row_num % 2 == 0)
            zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid") if is_even else PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")

            for col_num, val in enumerate(row_data, 1):
                cell = ws_leads.cell(row=row_num, column=col_num, value=val)
                cell.border = thin_border
                cell.font = Font(name="Calibri", size=10)
                cell.alignment = Alignment(vertical="center")
                
                # Custom column styling
                if col_num == 11: # Lead Score
                    cell.fill = score_fill
                    cell.font = Font(name="Calibri", size=10, bold=True, color=score_color)
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                elif col_num in (1, 2, 10):
                    cell.fill = zebra_fill
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.fill = zebra_fill

            ws_leads.row_dimensions[row_num].height = 22

        # Auto-fit Column Widths for both sheets
        for sheet in [ws_dash, ws_leads]:
            for col in sheet.columns:
                max_len = 0
                col_letter = get_column_letter(col[0].column)
                for cell in col:
                    val_str = str(cell.value or "")
                    if cell.row == 1 and sheet == ws_dash:
                        continue
                    max_len = max(max_len, len(val_str))
                sheet.column_dimensions[col_letter].width = max(max_len + 4, 12)

        wb.save(filepath)
        return filepath

    def export_to_csv(self, filepath: Optional[str] = None) -> str:
        """Exports CRM leads to a clean UTF-8 CSV ready for Google Sheets or CRM import."""
        if not filepath:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = str(EXPORTS_DIR / f"whatsapp_leads_crm_{timestamp}.csv")

        leads = self.get_all_leads()
        rows = []
        for l in leads:
            rows.append({
                "Lead ID": l.lead_id,
                "Phone": l.phone,
                "Client Name": l.name or "",
                "Industry": l.industry.value if isinstance(l.industry, IndustryType) else str(l.industry),
                "Service Inquiry": l.service_needed or "",
                "Budget Bracket": l.budget_bracket or "",
                "Timeline": l.timeline or "",
                "City": l.city or "",
                "Email": l.email or "",
                "Stage": l.stage.value if isinstance(l.stage, LeadStage) else str(l.stage),
                "Lead Score": l.lead_score,
                "Tags": "; ".join(l.tags or []),
                "Notes": l.notes or "",
                "Created Date": l.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                "Last Active": l.last_message_at.strftime("%Y-%m-%d %H:%M:%S"),
            })

        df = pd.DataFrame(rows)
        df.to_csv(filepath, index=False, encoding="utf-8-sig")
        return filepath

    def _row_to_lead(self, row: sqlite3.Row) -> LeadProfile:
        tags = []
        try:
            tags = json.loads(row["tags"]) if row["tags"] else []
        except Exception:
            pass

        state = {}
        try:
            state = json.loads(row["conversation_state"]) if row["conversation_state"] else {}
        except Exception:
            pass

        return LeadProfile(
            lead_id=row["lead_id"],
            phone=row["phone"],
            name=row["name"],
            business_name=row["business_name"],
            industry=IndustryType(row["industry"]) if row["industry"] in [i.value for i in IndustryType] else IndustryType.GENERAL_SMB,
            service_needed=row["service_needed"],
            budget_bracket=row["budget_bracket"],
            timeline=row["timeline"],
            city=row["city"],
            email=row["email"],
            stage=LeadStage(row["stage"]) if row["stage"] in [s.value for s in LeadStage] else LeadStage.NEW,
            lead_score=row["lead_score"] or 10,
            notes=row["notes"] or "",
            tags=tags,
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            last_message_at=datetime.fromisoformat(row["last_message_at"]),
            conversation_state=state,
        )

    def seed_sample_leads(self):
        """Pre-populates realistic sample leads for Indian SMBs across Real Estate, Healthcare, Coaching, D2C."""
        sample_data = [
            {
                "lead_id": "lead_ind_001",
                "phone": "+919876543210",
                "name": "Rajesh Kumar",
                "business_name": "Kumar Logistics",
                "industry": IndustryType.REAL_ESTATE,
                "service_needed": "3BHK Luxury Villa / Gated Community",
                "budget_bracket": "₹1.5 Cr - ₹2.2 Cr",
                "timeline": "Immediate (Within 15 days)",
                "city": "Bangalore (Whitefield)",
                "email": "rajesh.kumar@gmail.com",
                "stage": LeadStage.SLOT_BOOKED,
                "lead_score": 95,
                "tags": ["🔥 Hot Lead", "💰 High Ticket", "📅 Site Visit Booked"],
                "notes": "Booked site visit for Saturday 11:00 AM. Interested in corner plot villa with EV charger point.",
            },
            {
                "lead_id": "lead_ind_002",
                "phone": "+919812345678",
                "name": "Dr. Priya Sharma",
                "business_name": "Aesthetic Dental Care",
                "industry": IndustryType.HEALTHCARE_CLINIC,
                "service_needed": "Invisible Aligners & Smile Designing",
                "budget_bracket": "₹45,000 - ₹85,000",
                "timeline": "This weekend",
                "city": "South Delhi",
                "email": "priya.sharma91@yahoo.com",
                "stage": LeadStage.QUALIFIED,
                "lead_score": 85,
                "tags": ["🔥 Hot Lead", "🦷 Dental Patient", "💬 WhatsApp Qualified"],
                "notes": "Seeking 3D scan slot. Requested pricing breakdown for Damon Braces vs Aligners.",
            },
            {
                "lead_id": "lead_ind_003",
                "phone": "+919701122334",
                "name": "Amit Verma",
                "business_name": None,
                "industry": IndustryType.COACHING_EDTECH,
                "service_needed": "UPSC GS Foundation & Mentorship Batch",
                "budget_bracket": "₹65,000 - ₹1,20,000",
                "timeline": "Next 1 Month",
                "city": "Hyderabad",
                "email": "amit.verma.upsc@gmail.com",
                "stage": LeadStage.QUALIFIED,
                "lead_score": 80,
                "tags": ["📚 Aspirant", "🎯 2027 Target", "📞 Callback Requested"],
                "notes": "Looking for offline + online hybrid batch. Requested syllabus PDF and faculty profile.",
            },
            {
                "lead_id": "lead_ind_004",
                "phone": "+919988776655",
                "name": "Neha Singh",
                "business_name": "Glamour Threads Boutique",
                "industry": IndustryType.D2C_ECOMMERCE,
                "service_needed": "Custom Bridal Lehenga & Bulk Reselling",
                "budget_bracket": "₹35,000 - ₹50,000",
                "timeline": "Within 3 weeks",
                "city": "Jaipur",
                "email": "neha.designer@outlook.com",
                "stage": LeadStage.ENGAGED,
                "lead_score": 65,
                "tags": ["👗 D2C Inquirer", "📦 Catalog Sent"],
                "notes": "Browsed digital lookbook. Inquiring about customization turnaround time.",
            },
            {
                "lead_id": "lead_ind_005",
                "phone": "+919123456789",
                "name": "Vikram Malhotra",
                "business_name": "Malhotra Digital Studio",
                "industry": IndustryType.B2B_SERVICES,
                "service_needed": "WhatsApp Automation & Lead CRM Setup",
                "budget_bracket": "₹25,000 - ₹35,000",
                "timeline": "Immediate",
                "city": "Mumbai",
                "email": "vikram@malhotrastudio.in",
                "stage": LeadStage.SLOT_BOOKED,
                "lead_score": 90,
                "tags": ["🤖 Agency Client", "🚀 Fast Closing", "💼 B2B"],
                "notes": "Scheduled discovery zoom demo for tomorrow 4:00 PM. Needs multi-agent WhatsApp inbox.",
            }
        ]

        now = datetime.now()
        for d in sample_data:
            lead = LeadProfile(
                lead_id=d["lead_id"],
                phone=d["phone"],
                name=d["name"],
                business_name=d["business_name"],
                industry=d["industry"],
                service_needed=d["service_needed"],
                budget_bracket=d["budget_bracket"],
                timeline=d["timeline"],
                city=d["city"],
                email=d["email"],
                stage=d["stage"],
                lead_score=d["lead_score"],
                notes=d["notes"],
                tags=d["tags"],
                created_at=now - timedelta(days=2),
                updated_at=now - timedelta(hours=3),
                last_message_at=now - timedelta(minutes=45),
                conversation_state={"current_step": "COMPLETED", "step_history": ["GREETING", "NEED", "TIMELINE", "BUDGET", "BOOKING"]},
            )
            self.save_lead(lead)
            
            # Record booking if applicable
            if d["stage"] == LeadStage.SLOT_BOOKED:
                booking = BookingRequest(
                    booking_id=f"book_{uuid.uuid4().hex[:6]}",
                    lead_id=lead.lead_id,
                    phone=lead.phone,
                    lead_name=lead.name,
                    preferred_date="Tomorrow",
                    slot_time="11:00 AM" if "Saturday" in lead.notes else "4:00 PM",
                    topic=lead.service_needed or "Consultation Call",
                    confirmed=True,
                    created_at=now - timedelta(hours=4)
                )
                self.create_booking(booking)
