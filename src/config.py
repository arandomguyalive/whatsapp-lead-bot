"""
Configuration management for WhatsApp Lead Bot.
Loads environment variables and sets sensible defaults for Indian & Global SMBs.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env file
load_dotenv(BASE_DIR / ".env")

# Server Config
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8050"))
DEBUG = os.getenv("DEBUG", "True").lower() in ("true", "1", "t")

# Business Details
BUSINESS_NAME = os.getenv("BUSINESS_NAME", "Apex Business & Growth Solutions")
BUSINESS_PHONE = os.getenv("BUSINESS_PHONE", "+91 98765 43210")
BUSINESS_EMAIL = os.getenv("BUSINESS_EMAIL", "contact@apexsolutions.in")
BUSINESS_CITY = os.getenv("BUSINESS_CITY", "Bangalore, India")
BUSINESS_CURRENCY = os.getenv("BUSINESS_CURRENCY", "INR")

# Meta WhatsApp Cloud API
WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "leadbot_verify_secret_2026")
WHATSAPP_API_TOKEN = os.getenv("WHATSAPP_API_TOKEN", "")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
WHATSAPP_VERSION = os.getenv("WHATSAPP_VERSION", "v20.0")

# Twilio
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_WHATSAPP_NUMBER = os.getenv("TWILIO_WHATSAPP_NUMBER", "")

# Storage
DATABASE_PATH = BASE_DIR / os.getenv("DATABASE_PATH", "data/leads.db")
EXPORTS_DIR = BASE_DIR / os.getenv("EXPORTS_DIR", "data/exports")

# Ensure directories exist
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
