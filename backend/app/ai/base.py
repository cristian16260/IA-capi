"""Base contract for conversational AI providers."""

from abc import ABC, abstractmethod

from app.models import ChatResponse


class AIProvider(ABC):
    """Unified interface so Mock, Gemini, and OpenAI providers are interchangeable."""

    provider_name: str = "base"

    def warm_up(self) -> None:
        """Optional hook to get ready when a customer opens the page."""

    @abstractmethod
    async def generate_reply(self, session_id: str, user_message: str) -> ChatResponse:
        """Process a customer turn, execute catalog/cart tools, and return structured reply."""
