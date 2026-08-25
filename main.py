"""
WhatsApp Business & Lead Automation Engine — Main Application Entry Point
Supports:
  1. --serve          : Runs FastAPI web server & interactive WhatsApp simulator at http://localhost:8050
  2. --simulate-chat  : Runs an interactive, rich terminal chat session with live CRM qualification inspection
  3. --export-excel   : Exports all leads to a styled executive Excel workbook (.xlsx)
  4. --export-csv     : Exports all leads to a clean CSV file
  5. --seed-demo      : Pre-populates realistic Indian SMB leads (Real Estate, Healthcare, EdTech, D2C)
"""

import argparse
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.prompt import Prompt

from src.config import HOST, PORT, BUSINESS_NAME, BUSINESS_PHONE, BASE_DIR
from src.models import InquiryMessage
from src.storage import CRMStorage
from src.bot_engine import BotEngine
from src.webhook import router as webhook_router
from src.simulator import router as simulator_router

console = Console()


def create_app() -> FastAPI:
    """Creates and configures the FastAPI application."""
    app = FastAPI(
        title="WhatsApp Business & Lead Automation Engine",
        description="Conversational Lead Qualification, Meta Cloud API Webhook, CRM Persistence & Live Simulator",
        version="1.0.0",
    )

    # Mount static assets
    static_dir = BASE_DIR / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # Include routers
    app.include_router(simulator_router)
    app.include_router(webhook_router)

    return app


def run_server(host: str = HOST, port: int = PORT):
    """Starts the Uvicorn web server."""
    console.print(Panel.fit(
        f"[bold green]🚀 WhatsApp Lead Automation Engine is starting![/bold green]\n\n"
        f"📱 [bold white]Web Simulator:[/bold white] [cyan underline]http://localhost:{port}[/cyan underline]\n"
        f"🔗 [bold white]Meta Webhook:[/bold white]   [cyan underline]http://localhost:{port}/webhook/whatsapp[/cyan underline]\n"
        f"⚡ [bold white]Twilio Webhook:[/bold white] [cyan underline]http://localhost:{port}/webhook/twilio[/cyan underline]\n"
        f"📊 [bold white]REST API Docs:[/bold white]  [cyan underline]http://localhost:{port}/docs[/cyan underline]\n"
        f"🏢 [bold yellow]Business Mode:[/bold yellow]  {BUSINESS_NAME} ({BUSINESS_PHONE})",
        title="[bold emerald]Apex Lead Engine[/bold emerald]",
        border_style="emerald"
    ))
    uvicorn.run("main:create_app", host=host, port=port, factory=True, reload=False)


def run_cli_chat_simulator(phone: str = "+919876543210", name: str = "Praveen Nair"):
    """
    Interactive terminal CLI chat with the lead qualification engine.
    Renders rich tables, colored bot bubbles, quick reply buttons, and live lead scores!
    """
    storage = CRMStorage()
    engine = BotEngine(storage=storage)

    console.clear()
    console.print(Panel(
        f"[bold green]WhatsApp Business Interactive Lead Simulator[/bold green]\n"
        f"Simulating WhatsApp incoming chat for: [bold cyan]{name}[/bold cyan] ([yellow]{phone}[/yellow])\n"
        f"[dim]Type 'exit', 'quit', or 'reset' to control the session.[/dim]",
        border_style="green"
    ))

    # Send initial greeting
    greeting_resp = engine.process_message(InquiryMessage(
        sender_id=phone,
        sender_name=name,
        text="Hi",
        source="cli_simulator"
    ))
    _print_bot_cli_response(greeting_resp, storage.get_lead(phone))

    while True:
        try:
            user_input = Prompt.ask("\n[bold green]📱 You (WhatsApp Client)[/bold green]")
            if not user_input.strip():
                continue
            if user_input.lower() in ("exit", "quit"):
                console.print("[yellow]Exiting chat simulator. CRM data persisted.[/yellow]")
                break
            if user_input.lower() == "reset":
                storage.reset_lead_session(phone)
                console.print("[red]Session reset. Starting fresh...[/red]")
                greeting_resp = engine.process_message(InquiryMessage(
                    sender_id=phone,
                    sender_name=name,
                    text="Hi",
                    source="cli_simulator"
                ))
                _print_bot_cli_response(greeting_resp, storage.get_lead(phone))
                continue

            # Process message
            response = engine.process_message(InquiryMessage(
                sender_id=phone,
                sender_name=name,
                text=user_input,
                source="cli_simulator"
            ))
            lead = storage.get_lead(phone)
            _print_bot_cli_response(response, lead)

        except (KeyboardInterrupt, EOFError):
            console.print("\n[yellow]Chat ended by user.[/yellow]")
            break


def _print_bot_cli_response(response, lead):
    """Renders formatted bot response and lead inspector table in terminal."""
    # Bot message panel
    console.print(Panel(
        f"{response.text}",
        title="[bold green]🤖 WhatsApp Business Bot[/bold green]",
        border_style="green",
        subtitle=f"[dim]Stage: {response.lead_stage or 'NEW'} | Score: {response.lead_score or 10}/100[/dim]"
    ))

    # Quick Replies
    if response.quick_replies:
        quick_str = "  ".join([f"[bold black on white] {qr.title} [/bold black on white]" for qr in response.quick_replies])
        console.print(f"[dim]Quick Reply Options:[/dim] {quick_str}")

    # Lead Inspector Summary Table
    if lead:
        table = Table(title="Live CRM Lead Attributes", show_header=True, header_style="bold cyan", border_style="dim")
        table.add_column("Attribute", style="bold white", width=18)
        table.add_column("Value", style="yellow")

        table.add_row("Client Name", lead.name or "Pending")
        table.add_row("Phone", lead.phone)
        table.add_row("Industry", str(lead.industry))
        table.add_row("Service Needed", lead.service_needed or "Pending")
        table.add_row("Budget Bracket", lead.budget_bracket or "Pending")
        table.add_row("Timeline", lead.timeline or "Pending")
        table.add_row("City / Location", lead.city or "Pending")
        table.add_row("Lead Stage", f"[bold green]{lead.stage}[/bold green]")
        table.add_row("Lead Score", f"[bold yellow]{lead.lead_score} / 100[/bold yellow]")
        table.add_row("Tags", ", ".join(lead.tags or []))
        console.print(table)


def export_excel(output_path: str = None):
    """Exports CRM leads to styled Excel workbook."""
    storage = CRMStorage()
    path = storage.export_to_excel(output_path)
    console.print(f"[bold green]✅ Styled Excel CRM Workbook successfully exported to:[/bold green] [cyan]{path}[/cyan]")


def export_csv(output_path: str = None):
    """Exports CRM leads to CSV file."""
    storage = CRMStorage()
    path = storage.export_to_csv(output_path)
    console.print(f"[bold green]✅ Google Sheets CSV successfully exported to:[/bold green] [cyan]{path}[/cyan]")


def seed_demo_data():
    """Seeds sample Indian SMB leads."""
    storage = CRMStorage()
    storage.seed_sample_leads()
    console.print("[bold green]✅ Successfully seeded 5 realistic Indian SMB leads (Real Estate, Dental, EdTech, D2C, B2B) into SQLite CRM database.[/bold green]")


def main():
    parser = argparse.ArgumentParser(description="WhatsApp Business & Lead Automation Engine")
    parser.add_argument("--serve", action="store_true", help="Start FastAPI web server and simulator at http://localhost:8050")
    parser.add_argument("--simulate-chat", action="store_true", help="Run interactive terminal CLI chat session")
    parser.add_argument("--export-excel", nargs="?", const="default", help="Export CRM leads to styled Excel (.xlsx)")
    parser.add_argument("--export-csv", nargs="?", const="default", help="Export CRM leads to CSV (.csv)")
    parser.add_argument("--seed-demo", action="store_true", help="Seed sample leads for testing")
    parser.add_argument("--phone", default="+919876543210", help="Phone number for CLI simulation")
    parser.add_argument("--name", default="Rajesh Kumar", help="Client name for CLI simulation")
    parser.add_argument("--port", type=int, default=PORT, help=f"Server port (default: {PORT})")
    parser.add_argument("--host", default=HOST, help=f"Server host (default: {HOST})")

    args = parser.parse_args()

    # Seed demo data if requested
    if args.seed_demo:
        seed_demo_data()

    # Export Excel
    if args.export_excel:
        path = None if args.export_excel == "default" else args.export_excel
        export_excel(path)
        return

    # Export CSV
    if args.export_csv:
        path = None if args.export_csv == "default" else args.export_csv
        export_csv(path)
        return

    # Terminal CLI Simulator
    if args.simulate_chat:
        run_cli_chat_simulator(phone=args.phone, name=args.name)
        return

    # Server mode (default if --serve or no specific mode)
    if args.serve or len(sys.argv) == 1:
        run_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
