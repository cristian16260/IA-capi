"""Decoupled AI provider layer (Mock, Gemini, OpenAI)."""

from app.ai.base import AIProvider
from app.ai.factory import get_ai_provider

__all__ = ["AIProvider", "get_ai_provider"]
