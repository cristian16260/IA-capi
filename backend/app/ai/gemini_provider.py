"""Google Gemini API provider (ready to activate by setting GEMINI_API_KEY and AI_PROVIDER=gemini)."""

from typing import Any

from google import genai
from google.genai import types

from app.ai.base import AIProvider
from app.ai.tools import SALES_SYSTEM_PROMPT, TOOL_DEFINITIONS, SalesToolExecutor
from app.models import AvatarAnimationState, ChatResponse, Product, ToolActionLog


class GeminiAIProvider(AIProvider):
    """Conversational sales agent powered by Gemini Function Calling."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model: str, executor: SalesToolExecutor) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY es obligatoria para usar AI_PROVIDER=gemini.")
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.executor = executor
        self._histories: dict[str, list[types.Content]] = {}

    def _gemini_tools(self) -> list[types.Tool]:
        declarations = [
            types.FunctionDeclaration(
                name=tool["name"],
                description=tool["description"],
                parameters=tool["parameters"],
            )
            for tool in TOOL_DEFINITIONS
        ]
        return [types.Tool(function_declarations=declarations)]

    async def generate_reply(self, session_id: str, user_message: str) -> ChatResponse:
        # Work on a copy: if the API fails midway, the saved conversation stays valid
        history = list(self._histories.get(session_id, []))
        history.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

        action_logs: list[ToolActionLog] = []
        referenced: list[Product] = []

        config = types.GenerateContentConfig(
            system_instruction=SALES_SYSTEM_PROMPT,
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
            for fc in function_calls:
                args: dict[str, Any] = dict(fc.args or {})
                result = self.executor.execute(session_id, fc.name, args, action_logs, referenced)
                tool_parts.append(
                    types.Part.from_function_response(
                        name=fc.name,
                        response=result,
                    )
                )
            history.append(types.Content(role="user", parts=tool_parts))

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
            referenced_products=referenced,
            tool_actions=action_logs,
            provider_used=self.provider_name,
        )
