"""Google Gemini API provider (ready to activate by setting GEMINI_API_KEY and AI_PROVIDER=gemini)."""

import asyncio
import logging
import time
from typing import Any

from google import genai
from google.genai import types
import httpx

from app.ai.base import AIProvider
from app.ai.tools import SalesToolExecutor
from app.models import AvatarAnimationState, ChatResponse, Product, ToolActionLog


logger = logging.getLogger("uvicorn.error")
KEEP_ALIVE_SECONDS = 200


class GeminiAIProvider(AIProvider):
    """Conversational sales agent powered by Gemini Function Calling."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model: str, executor: SalesToolExecutor) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY es obligatoria para usar AI_PROVIDER=gemini.")
        # By default idle connections close after 5 s, and reopening one costs about half a
        # second on every message of a normal conversation
        self.client = genai.Client(
            api_key=api_key,
            http_options={
                "async_client_args": {"limits": httpx.Limits(keepalive_expiry=KEEP_ALIVE_SECONDS)}
            },
        )
        self._last_used = float("-inf")
        self._warming: asyncio.Task[None] | None = None
        self.model = model
        self.executor = executor
        self._histories: dict[str, list[types.Content]] = {}

    def warm_up(self) -> None:
        """Open the connection when a customer arrives. Reading model info is not billed."""
        if time.monotonic() - self._last_used < KEEP_ALIVE_SECONDS:
            return
        self._last_used = time.monotonic()
        self._warming = asyncio.create_task(self._connect())

    async def _connect(self) -> None:
        try:
            await self.client.aio.models.get(model=self.model)
        except Exception as exc:
            logger.warning("Could not reach Gemini: %s", exc)

    def _gemini_tools(self) -> list[types.Tool]:
        declarations = [
            types.FunctionDeclaration(
                name=tool["name"],
                description=tool["description"],
                parameters=tool["parameters"],
            )
            for tool in self.executor.tool_definitions()
        ]
        return [types.Tool(function_declarations=declarations)]

    async def generate_reply(self, session_id: str, user_message: str) -> ChatResponse:
        self._last_used = time.monotonic()
        # Work on a copy: if the API fails midway, the saved conversation stays valid
        history = list(self._histories.get(session_id, []))
        history.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

        action_logs: list[ToolActionLog] = []
        referenced: list[Product] = []

        config = types.GenerateContentConfig(
            system_instruction=self.executor.system_prompt(),
            tools=self._gemini_tools(),
            temperature=0.2,
        )

        reply_text = "No pude generar una respuesta en este momento."
        for _ in range(6):
            response = await self.client.aio.models.generate_content(
                model=self.model,
                contents=history,
                config=config,
            )
            candidate_content = response.candidates[0].content if response.candidates else None
            if candidate_content is None or not candidate_content.parts:
                history.append(types.Content(role="model", parts=[types.Part.from_text(text=reply_text)]))
                break
            history.append(candidate_content)

            function_calls = response.function_calls or []
            if not function_calls:
                reply_text = response.text or reply_text
                break

            tool_parts: list[types.Part] = []
            confirmed = False
            for fc in function_calls:
                args: dict[str, Any] = dict(fc.args or {})
                result = self.executor.execute(session_id, fc.name, args, action_logs, referenced)
                confirmed = confirmed or (fc.name == "confirmar_pedido" and bool(result["ok"]))
                tool_parts.append(
                    types.Part.from_function_response(
                        name=fc.name,
                        response=result,
                    )
                )
            history.append(types.Content(role="user", parts=tool_parts))
            if confirmed:
                reply_text = self.executor.confirmation_reply(session_id)
                history.append(types.Content(role="model", parts=[types.Part.from_text(text=reply_text)]))
                break

        # Keep bounded history, starting at a customer message: Gemini rejects a history
        # that begins with a tool result whose call was cut off
        start = max(0, len(history) - 24)
        while start < len(history) and not (
            history[start].role == "user" and history[start].parts and history[start].parts[0].text
        ):
            start += 1
        self._histories[session_id] = history[start:]
        cart = self.executor.cart.get_summary(session_id)
        avatar_state: AvatarAnimationState = (
            "happy"
            if any(log.tool in ("agregar_al_carrito", "confirmar_pedido") for log in action_logs)
            else "talking"
        )
        return ChatResponse(
            session_id=session_id,
            reply_text=reply_text,
            avatar_state=avatar_state,
            cart=cart,
            referenced_products=self.executor.products_mentioned(reply_text, referenced),
            tool_actions=action_logs,
            provider_used=self.provider_name,
        )
