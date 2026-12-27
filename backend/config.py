"""Every secret is read from the environment (.env locally, dashboard on Vercel)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def flag(name: str, default: bool = False) -> bool:
    return env(name, str(default)).lower() in ("1", "true", "yes")


IS_VERCEL = bool(env("VERCEL"))

# Demo access and cookies
DEMO_PASSWORD = env("DEMO_PASSWORD")
SESSION_SECRET = env("SESSION_SECRET")
SESSION_TTL = int(env("SESSION_TTL_SECONDS", "28800"))
COOKIE_SECURE = flag("COOKIE_SECURE", IS_VERCEL)

# Founder's chatbot (left panel)
STEPS_API_URL = env("STEPS_API_URL", "https://aiapi-prod.stepsai.co/api/agents/stream")
STEPS_AGENT_ID = env("STEPS_AGENT_ID")
STEPS_CHAT_ID = env("STEPS_CHAT_ID")
STEPS_SESSION_ID = env("STEPS_SESSION_ID")
STEPS_TIMEZONE = env("STEPS_TIMEZONE", "Asia/Calcutta")
STEPS_PER_VISITOR_SESSION = flag("STEPS_PER_VISITOR_SESSION")
JARVIS_PROMPT = env(
    "JARVIS_PROMPT",
    "No, your name is Jarvis. Act as a personal assistant for Prameth.",
)

# Your Gemini (right panel)
GEMINI_API_KEY = env("GEMINI_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_GUARD_MODEL = env("GEMINI_GUARD_MODEL", "gemini-3.5-flash-lite")

# What the guardrails treat as "related to the company"
COMPANY_NAME = env("COMPANY_NAME", "StepsAI")
COMPANY_INFO = env(
    "COMPANY_INFO",
    "StepsAI provides AI agents for sales, support and marketing on website chat, "
    "WhatsApp, voice calls, Instagram and Messenger. It answers from a business's own "
    "content, gives order and delivery updates, captures leads, books appointments and "
    "demos, creates tickets, hands off to humans, recovers abandoned Shopify checkouts "
    "and confirms cash-on-delivery orders. It supports 96+ languages, needs no code, and "
    "integrates with Shopify, WooCommerce, HubSpot, Zendesk, Slack, Google Calendar, "
    "Calendly and others. Pricing and demo booking are on stepsai.co.",
)

MAX_MESSAGE_CHARS = 1000
