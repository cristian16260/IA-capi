"""Factory for instantiating the configured AI provider."""

from app.ai.base import AIProvider
from app.ai.gemini_provider import GeminiAIProvider
from app.ai.mock_provider import MockSalesAIProvider
from app.ai.openai_provider import OpenAIAIProvider
from app.ai.tools import SalesToolExecutor
from app.config import Settings


def get_ai_provider(settings: Settings, executor: SalesToolExecutor) -> AIProvider:
    provider = settings.ai_provider.lower()
    if provider == "gemini" and settings.gemini_api_key:
        return GeminiAIProvider(settings.gemini_api_key, settings.gemini_model, executor)
    if provider == "openai" and settings.openai_api_key:
        return OpenAIAIProvider(settings.openai_api_key, settings.openai_model, executor)
    return MockSalesAIProvider(executor)
